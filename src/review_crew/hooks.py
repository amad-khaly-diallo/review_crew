import json
from datetime import UTC, datetime
from pathlib import Path

from claude_agent_sdk import HookContext, HookInput, HookJSONOutput

from review_crew.config import is_ignored


def deny(reason: str) -> HookJSONOutput:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }

def make_block_sensitive_reads(root: Path, ignore: list[str] | None = None):
    """Build a PreToolUse hook that only allows reads inside `root`."""
    root = root.resolve()

    async def block_sensitive_reads(
        input_data: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if input_data["hook_event_name"] != "PreToolUse":
            return {}
        tool_input = input_data["tool_input"]
        # Read gives "file_path", Grep and Glob give "path" (may be missing)
        raw_path = tool_input.get("file_path") or tool_input.get("path")
        if raw_path is None:
            return {}

        path = Path(raw_path)
        if not path.is_absolute():
            path = root / path  # relative paths start from the reviewed folder (cwd)
        path = path.resolve()  # removes ".." and follows symlinks

        if not path.is_relative_to(root):
            return deny("Access outside the reviewed folder is not allowed.")
        # Check every part, so files inside .venv/ are blocked too
        parts = path.relative_to(root).parts
        if any(part.startswith(".env") for part in parts):
            return deny("Reading .env files is not allowed.")
        if any(part.startswith(".venv") for part in parts):
            return deny("Reading .venv files is not allowed.")
        if is_ignored(path.relative_to(root), ignore or []):
            return deny("This path is ignored by the project configuration.")
        return {}

    return block_sensitive_reads


async def keep_subagents_in_foreground(
    input_data: HookInput, tool_use_id: str | None, context: HookContext
) -> HookJSONOutput:
    """Refuse background subagents: the lead could answer before their reports arrive."""
    if input_data["hook_event_name"] != "PreToolUse":
        return {}
    if input_data["tool_input"].get("run_in_background"):
        return deny("Run subagents in the foreground: their reports are needed before the final report.")
    return {}


AUDIT_FILE = Path(__file__).resolve().parents[2] / "audit.jsonl"


async def log_tool_use(
    input_data: HookInput, tool_use_id: str | None, context: HookContext
) -> HookJSONOutput:
    if input_data["hook_event_name"] != "PostToolUse":
        return {}
    entry = {
        "time": datetime.now(UTC).isoformat(),
        "agent": input_data.get("agent_type", "lead"),
        "tool": input_data["tool_name"],
        "input": input_data["tool_input"],
        "response_size": len(str(input_data["tool_response"])),
    }
    with AUDIT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {}