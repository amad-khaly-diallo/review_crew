import subprocess

import pytest

from review_crew import changes
from review_crew.changes import Changes, DiffError, keep_changed_files, read_changes
from review_crew.config import load_config
from review_crew.report import Finding, Report


def git(folder, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=folder, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """A branch that changes, adds and deletes files, while main moved on."""
    git(tmp_path, "init", "-b", "main")
    for name in ["kept.py", "changed.py", "deleted.py"]:
        (tmp_path / name).write_text("x = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "start")
    git(tmp_path, "switch", "-c", "work")
    (tmp_path / "changed.py").write_text("x = 2\n")
    (tmp_path / "deleted.py").unlink()
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "é new.py").write_text("y = 1\n")
    (tmp_path / ".env").write_text("KEY=private\n")
    (tmp_path / "app" / ".env.local").write_text("KEY=private\n")
    (tmp_path / "uv.lock").write_text("noise\n")
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "1.py").write_text("noise\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-m", "work")
    git(tmp_path, "switch", "main")
    (tmp_path / "kept.py").write_text("x = 3\n")
    git(tmp_path, "commit", "-am", "main moves on")
    git(tmp_path, "switch", "work")
    return tmp_path


def test_only_the_changes_of_the_branch_are_read(repo):
    result = read_changes(repo, "main", ["migrations"])
    assert sorted(result.files) == ["app/é new.py", "changed.py"]
    assert "+x = 2" in result.diff
    assert "deleted.py" in result.diff
    for hidden in ["private", "noise", "kept.py"]:
        assert hidden not in result.diff


def test_uncommitted_changes_are_included(repo):
    (repo / "kept.py").write_text("x = 9\n")
    assert "kept.py" in read_changes(repo, "main", []).files


def test_paths_are_relative_to_a_subfolder(repo):
    assert read_changes(repo / "app", "main", []).files == ["é new.py"]


def test_no_change(repo):
    assert read_changes(repo, "work", []).files == []


@pytest.mark.parametrize("base", ["missing", "--output=stolen.txt"])
def test_wrong_base(repo, base):
    with pytest.raises(DiffError, match="unknown branch"):
        read_changes(repo, base, [])
    assert not (repo / "stolen.txt").exists()


def test_folder_without_git(tmp_path):
    with pytest.raises(DiffError, match="not a git repository"):
        read_changes(tmp_path, "main", [])


def test_the_reviewed_repo_cannot_run_its_own_diff_program(repo):
    git(repo, "config", "diff.external", "touch hacked; true")
    assert "+x = 2" in read_changes(repo, "main", []).diff
    assert not (repo / "hacked").exists()


def test_long_diff_is_truncated(repo, monkeypatch):
    monkeypatch.setattr(changes, "MAX_DIFF_CHARS", 50)
    assert "[diff truncated" in read_changes(repo, "main", []).diff


def test_findings_outside_the_changes_are_dropped():
    def finding(file):
        return Finding(severity="low", category="quality", file=file, problem="", fix="")

    report = Report(summary="", findings=[finding(f) for f in ["a.py", "/tmp/shop/a.py", "ba.py", "b.py"]])
    kept = keep_changed_files(report, Changes(base="main", files=["a.py"], diff=""))
    assert [f.file for f in kept.findings] == ["a.py", "/tmp/shop/a.py"]


def test_a_branch_cannot_change_the_configuration_of_its_own_review(repo):
    (repo / ".review-crew.toml").write_text('ignore = ["changed.py"]')
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "hide my file")
    assert load_config(repo).ignore == ["changed.py"]
    assert load_config(repo, "main").ignore == []
    assert load_config(repo, "work").ignore == ["changed.py"]
