import json

import pytest
from claude_agent_sdk import ResultMessage

from review_crew import main, verify
from review_crew.changes import Changes
from review_crew.config import ProjectConfig
from review_crew.permissions import allow_tests, ask_before_running, refuse_tests
from review_crew.report import Finding, Report

HIGH = Finding(severity="high", category="security", file="a.py", problem="Injection", fix="Paramétrer")


@pytest.fixture
def agent(monkeypatch):
    """Replace the paid review and record how it was called."""
    calls = {"report": Report(summary="ok", findings=[HIGH])}

    async def fake(options, question, changes, interactive, verifier=None):
        calls.update(options=options, question=question, interactive=interactive, verifier=verifier)
        return calls["report"], 0

    monkeypatch.setattr(main, "run_agent", fake)
    return calls


@pytest.mark.parametrize(
    ("args", "code"), [(["--ci"], 1), (["--ci", "--fail-on", "critical"], 0), ([], 0), (["--ci", "--fail-on", "low"], 1)]
)
def test_exit_code(agent, tmp_path, args, code):
    assert main.run([str(tmp_path), *args]) == code


def test_ci_fails_without_a_report(agent, tmp_path):
    agent["report"] = None
    assert main.run([str(tmp_path), "--ci"]) == 2


@pytest.mark.parametrize(
    ("args", "permission", "interactive"),
    [
        ([], ask_before_running, True),
        (["--allow-tests"], allow_tests, True),
        (["--ci"], refuse_tests, False),
        (["--ci", "--allow-tests"], allow_tests, False),
    ],
)
def test_tests_only_run_with_an_agreement(agent, tmp_path, args, permission, interactive):
    main.run([str(tmp_path), *args])
    assert agent["options"].can_use_tool is permission
    assert agent["interactive"] is interactive
    assert ("not allowed this time" in agent["question"]) is (permission is refuse_tests)


def test_diff_mode_gives_the_diff_tool_to_every_agent(agent, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "read_changes", lambda *args: Changes("main", ["a.py"], "diff"))
    monkeypatch.setattr(main, "load_config", lambda *args: ProjectConfig())
    main.run([str(tmp_path), "--ci", "--diff", "main"])
    assert "- a.py" in agent["question"]
    for reviewer in agent["options"].agents.values():
        assert "mcp__review__get_diff" in reviewer.tools


def test_no_change_costs_nothing(agent, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "read_changes", lambda *args: Changes("main", [], ""))
    monkeypatch.setattr(main, "load_config", lambda *args: ProjectConfig())
    comment = tmp_path / "comment.md"
    assert main.run([str(tmp_path), "--ci", "--diff", "main", "--markdown", str(comment)]) == 0
    assert "options" not in agent
    assert "Aucun fichier" in comment.read_text()


def test_resume_does_not_start_a_review(agent, tmp_path):
    main.run([str(tmp_path), "--resume", "abc"])
    assert agent["question"] is None
    assert agent["options"].resume == "abc"


@pytest.mark.parametrize("args", [["--resume", "abc", "--ci"], ["--fail-on", "low"]])
def test_wrong_combinations(agent, tmp_path, args):
    with pytest.raises(SystemExit):
        main.run([str(tmp_path), *args])


def test_problems_are_reported_without_a_traceback(agent, tmp_path, capsys):
    (tmp_path / ".review-crew.toml").write_text("budget = 1")
    assert main.run([str(tmp_path)]) == 2
    assert ".review-crew.toml" in capsys.readouterr().err


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Replace the SDK client. The test chooses the result message."""
    values = {"subtype": "success", "duration_ms": 1, "duration_api_ms": 1, "is_error": False, "num_turns": 1}

    class FakeClient:
        def __init__(self, options):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def query(self, question):
            pass

        async def receive_response(self):
            yield ResultMessage(**values, session_id="abc")

    monkeypatch.setattr(main, "ClaudeSDKClient", FakeClient)
    # The verifier gets the same answer, which holds no verdict: it keeps the report as it is
    monkeypatch.setattr(verify, "ClaudeSDKClient", FakeClient)
    monkeypatch.setattr(main, "REPORTS_DIR", tmp_path / "reports")
    return values


def test_a_whole_ci_review(client, tmp_path, monkeypatch, capsys):
    other = HIGH.model_copy(update={"file": "other.py"})
    client["structured_output"] = Report(summary="ok", findings=[HIGH, other]).model_dump()
    monkeypatch.setattr(main, "read_changes", lambda *args: Changes("main", ["a.py"], "diff"))
    monkeypatch.setattr(main, "load_config", lambda *args: ProjectConfig())
    comment = tmp_path / "comment.md"

    assert main.run([str(tmp_path), "--ci", "--diff", "main", "--markdown", str(comment)]) == 1

    assert "other.py" not in capsys.readouterr().out
    assert "`a.py`" in comment.read_text(encoding="utf-8")
    [saved] = (tmp_path / "reports").glob("report-*.json")
    assert len(json.loads(saved.read_text(encoding="utf-8"))["findings"]) == 2


@pytest.mark.parametrize(
    "changes",
    [{"is_error": True, "subtype": "error_max_turns"}, {"structured_output": None}, {"structured_output": {"a": 1}}],
)
def test_a_review_without_a_valid_report_fails(client, tmp_path, changes):
    client.update(changes)
    assert main.run([str(tmp_path), "--ci"]) == 2


def test_verifier_runs_unless_turned_off(agent, tmp_path):
    main.run([str(tmp_path), "--ci"])
    assert agent["verifier"] is not None
    main.run([str(tmp_path), "--ci", "--no-verify"])
    assert agent["verifier"] is None
    (tmp_path / ".review-crew.toml").write_text("verify = false\n", encoding="utf-8")
    main.run([str(tmp_path), "--ci"])
    assert agent["verifier"] is None
