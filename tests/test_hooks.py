import asyncio
import json

import pytest

from review_crew import hooks


def decide(root, tool_input):
    """Run the PreToolUse hook and return "deny" or None."""
    hook = hooks.make_block_sensitive_reads(root)
    data = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": tool_input}
    result = asyncio.run(hook(data, None, None))
    return result.get("hookSpecificOutput", {}).get("permissionDecision")


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.example",
        "config/.env",
        ".venv",
        ".venv/lib/site.py",
        "../outside.py",
        "src/../../outside.py",
        "/etc/passwd",
    ],
)
@pytest.mark.parametrize("key", ["file_path", "path"])
def test_sensitive_paths_are_denied(tmp_path, key, path):
    assert decide(tmp_path, {key: path}) == "deny"


@pytest.mark.parametrize("path", ["main.py", "routers/courts.py", "environment.py", "."])
def test_project_paths_are_allowed(tmp_path, path):
    assert decide(tmp_path, {"file_path": path}) is None
    assert decide(tmp_path, {"file_path": str(tmp_path / path)}) is None


def test_symlink_leaving_the_project_is_denied(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "secret.txt").write_text("x")
    (root / "link.txt").symlink_to(tmp_path / "secret.txt")
    assert decide(root, {"file_path": "link.txt"}) == "deny"


def test_audit_log_stores_the_size_but_not_the_response(tmp_path, monkeypatch):
    audit_file = tmp_path / "audit.jsonl"
    monkeypatch.setattr(hooks, "AUDIT_FILE", audit_file)
    data = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": "main.py"},
        "tool_response": "private content",
    }
    asyncio.run(hooks.log_tool_use(data, None, None))

    line = audit_file.read_text(encoding="utf-8")
    entry = json.loads(line)
    assert entry["agent"] == "lead"
    assert entry["response_size"] == len("private content")
    assert "private content" not in line


def test_ignored_paths_are_denied(tmp_path):
    hook = hooks.make_block_sensitive_reads(tmp_path, ["migrations"])
    for path, denied in [("migrations/1.py", True), ("migrations.py", False)]:
        data = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": path}}
        assert bool(asyncio.run(hook(data, None, None))) is denied


@pytest.mark.parametrize(("background", "expected"), [(True, "deny"), (False, None), (None, None)])
def test_subagents_must_run_in_the_foreground(background, expected):
    tool_input = {"subagent_type": "test_reviewer", "prompt": "Review"}
    if background is not None:
        tool_input["run_in_background"] = background
    data = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": tool_input}
    result = asyncio.run(hooks.keep_subagents_in_foreground(data, None, None))
    assert result.get("hookSpecificOutput", {}).get("permissionDecision") == expected
