import asyncio
from typing import Any

from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny


async def ask_before_running(
    tool_name: str, input_data: dict[str, Any], context: Any
) -> PermissionResultAllow | PermissionResultDeny:
    if tool_name == "mcp__review__run_tests":
        # input() blocks, so run it in a thread to keep the event loop free
        answer = await asyncio.to_thread(input, "\nAn agent wants to run the tests. Allow? [y/N] ")
        if answer.strip().lower() == "y":
            return PermissionResultAllow()
        return PermissionResultDeny(message="The user refused to run the tests.")
    if tool_name == "StructuredOutput":
        return PermissionResultAllow()
    return PermissionResultDeny(message=f"Tool {tool_name} is not allowed.")


async def allow_tests(
    tool_name: str, input_data: dict[str, Any], context: Any
) -> PermissionResultAllow | PermissionResultDeny:
    """Run the tests without asking. Only for projects whose code you trust."""
    if tool_name in ("mcp__review__run_tests", "StructuredOutput"):
        return PermissionResultAllow()
    return PermissionResultDeny(message=f"Tool {tool_name} is not allowed.")


async def refuse_tests(
    tool_name: str, input_data: dict[str, Any], context: Any
) -> PermissionResultAllow | PermissionResultDeny:
    """Never run the tests, and never ask."""
    if tool_name == "StructuredOutput":
        return PermissionResultAllow()
    return PermissionResultDeny(message=f"Tool {tool_name} is not allowed.")
