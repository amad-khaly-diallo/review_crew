import pytest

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
