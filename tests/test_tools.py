import asyncio
import subprocess

import pytest

from review_crew import tools
from review_crew.changes import Changes
from review_crew.config import ProjectConfig
from review_crew.tools import find_secrets


@pytest.mark.parametrize(
    "line",
    ['ADMIN_PASSWORD = "hunter2"', "api_key = 'abc'", 'db.token: str = "abc"'],
)
def test_literal_secrets_are_found(tmp_path, line):
    (tmp_path / "config.py").write_text(f"import os\n{line}\n")
    assert find_secrets(tmp_path) == [{"file": "config.py", "line": 2, "text": line}]


@pytest.mark.parametrize(
    "line",
    ['password = os.environ["PASSWORD"]', 'password = ""', 'if password == "x":', 'name = "bob"'],
)
def test_other_lines_are_ignored(tmp_path, line):
    (tmp_path / "config.py").write_text(line)
    assert find_secrets(tmp_path) == []


def test_venv_is_skipped(tmp_path):
    package = tmp_path / ".venv" / "lib"
    package.mkdir(parents=True)
    (package / "x.py").write_text('password = "abc"')
    assert find_secrets(tmp_path) == []


def test_non_utf8_file_does_not_stop_the_scan(tmp_path):
    (tmp_path / "latin.py").write_bytes('# caf\xe9\npassword = "abc"\n'.encode("latin-1"))
    assert [f["line"] for f in find_secrets(tmp_path)] == [2]


def test_ignored_folder_is_skipped(tmp_path):
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "x.py").write_text('password = "abc"')
    assert find_secrets(tmp_path, ["migrations"]) == []


@pytest.fixture
def call_tool(monkeypatch, tmp_path):
    """Build the MCP server and return a function calling one of its tools."""

    def call(name, **options):
        built = {}
        monkeypatch.setattr(
            tools, "create_sdk_mcp_server", lambda name, tools: built.update({t.name: t for t in tools})
        )
        tools.make_review_server(tmp_path, **options)
        return asyncio.run(built[name].handler({}))

    return call


def test_get_diff(call_tool):
    result = call_tool("get_diff", changes=Changes("main", ["a.py"], "+x = 2"))
    assert result["content"][0]["text"] == "+x = 2"


@pytest.mark.parametrize(("code", "is_error"), [(0, False), (1, False), (4, True)])
def test_run_tests(call_tool, monkeypatch, code, is_error):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "private")
    seen = {}

    def fake_run(command, **options):
        seen.update(options)
        return subprocess.CompletedProcess(command, code, "output", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = call_tool("run_tests", config=ProjectConfig(test_timeout_s=5, test_env={"DATABASE_URL": "mine"}))
    assert result.get("is_error", False) is is_error
    assert f"exit code: {code}" in result["content"][0]["text"]
    assert seen["timeout"] == 5
    assert seen["env"]["DATABASE_URL"] == "mine"
    assert "ANTHROPIC_API_KEY" not in seen["env"]
