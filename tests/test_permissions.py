import asyncio

import pytest
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

from review_crew.permissions import ask_before_running


def ask(tool_name):
    return asyncio.run(ask_before_running(tool_name, {}, None))


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("y", PermissionResultAllow),
        (" Y ", PermissionResultAllow),
        ("", PermissionResultDeny),
        ("n", PermissionResultDeny),
        ("yes", PermissionResultDeny),
    ],
)
def test_run_tests_follows_the_human_answer(monkeypatch, answer, expected):
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    assert isinstance(ask("mcp__review__run_tests"), expected)


def test_structured_output_is_allowed_without_asking():
    assert isinstance(ask("StructuredOutput"), PermissionResultAllow)


@pytest.mark.parametrize("tool_name", ["Bash", "Write", "SomethingNew"])
def test_other_tools_are_denied(tool_name):
    assert isinstance(ask(tool_name), PermissionResultDeny)
