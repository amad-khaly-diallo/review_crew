import subprocess
from dataclasses import dataclass
from pathlib import Path

from review_crew.report import Report

MAX_DIFF_CHARS = 60_000
# Secrets must not reach the agents, and lock files are only noise
EXCLUDED = [":(exclude,glob)**/.env*", ":(exclude,glob)**/*.lock"]


class DiffError(Exception):
    """The changes cannot be read from git."""


@dataclass(frozen=True)
class Changes:
    base: str
    files: list[str]
    diff: str


def git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
        )
    except OSError as error:
        raise DiffError(f"could not start git: {error}") from error
    if result.returncode != 0:
        raise DiffError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout


def resolve_commit(root: Path, base: str) -> str:
    git(root, "rev-parse", "--git-dir")  # a clear message when the folder is not in a git repository
    try:
        return git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}").strip()
    except DiffError as error:
        raise DiffError(f"unknown branch or commit: {base}") from error


def read_file_at(root: Path, base: str, name: str) -> str | None:
    """Return the content that a file of `root` has in `base`, or None if it does not exist there."""
    commit = resolve_commit(root, base)
    if not git(root, "ls-tree", "--name-only", commit, "--", name):
        return None
    return git(root, "show", f"{commit}:./{name}")


def read_changes(root: Path, base: str, ignore: list[str]) -> Changes:
    """Read what changed in `root` since it left `base`, uncommitted changes to tracked files included."""
    commit = resolve_commit(root, base)
    # The reviewed repository must not be able to run its own diff programs
    command = ["diff", "--merge-base", "--relative", "--no-ext-diff", "--no-textconv"]
    paths = ["--", ".", *EXCLUDED, *(f":(exclude,literal){path}" for path in ignore)]
    names = git(root, *command, "--name-only", "--diff-filter=d", "-z", commit, *paths)
    diff = git(root, *command, commit, *paths)
    if len(diff) > MAX_DIFF_CHARS:
        diff = diff[:MAX_DIFF_CHARS] + "\n[diff truncated: read the other changed files directly]"
    return Changes(base=base, files=[name for name in names.split("\0") if name], diff=diff)


def keep_changed_files(report: Report, changes: Changes) -> Report:
    """Drop the findings about files that the branch did not touch."""
    kept = [
        finding
        for finding in report.findings
        if any(finding.file == name or finding.file.endswith(f"/{name}") for name in changes.files)
    ]
    return report.model_copy(update={"findings": kept})
