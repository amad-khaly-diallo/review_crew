import asyncio

import pytest
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

from review_crew.permissions import allow_tests, ask_before_running, refuse_tests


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


@pytest.mark.parametrize(("callback", "tests_allowed"), [(allow_tests, True), (refuse_tests, False)])
def test_ci_callbacks_never_ask(monkeypatch, callback, tests_allowed):
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("asked a question"))
    for tool_name, allowed in [("mcp__review__run_tests", tests_allowed), ("StructuredOutput", True), ("Bash", False)]:
        assert isinstance(asyncio.run(callback(tool_name, {}, None)), PermissionResultAllow) is allowed
