import warnings
from dataclasses import replace
from pathlib import Path

from claude_agent_sdk import CanUseTool, CanUseToolShadowedWarning, ClaudeAgentOptions, HookMatcher

from review_crew.changes import Changes
from review_crew.config import ProjectConfig
from review_crew.hooks import keep_subagents_in_foreground, log_tool_use, make_block_sensitive_reads
from review_crew.permissions import ask_before_running, refuse_tests
from review_crew.report import Report, Verdicts
from review_crew.sub_agents import AGENTS, LEAD_PROMPT, SOLO_PROMPT, VERIFIER_PROMPT
from review_crew.tools import make_review_server

GET_DIFF = "mcp__review__get_diff"

# Read, Grep and Glob are allowed on purpose: the PreToolUse hook checks them, can_use_tool only guards run_tests
warnings.filterwarnings("ignore", category=CanUseToolShadowedWarning)


def team_options(
    target: Path,
    can_use_tool: CanUseTool = ask_before_running,
    resume: str | None = None,
    config: ProjectConfig | None = None,
    changes: Changes | None = None,
) -> ClaudeAgentOptions:
    """Options of the normal review: a lead and its three subagents."""
    config = config or ProjectConfig()
    # Only known in diff mode, so that a full review keeps the prompts measured by the evals
    diff_tools = [GET_DIFF] if changes else []
    agents = {
        name: replace(agent, model=getattr(config.models, name), tools=[*agent.tools, *diff_tools])
        for name, agent in AGENTS.items()
    }

    return ClaudeAgentOptions(
        system_prompt=LEAD_PROMPT,
        model=config.models.lead,
        cwd=target,
        # Ignore the settings of the user and of the reviewed project: the first would
        # change the results from one machine to another, the second can run hooks.
        setting_sources=[],
        allowed_tools=["Read", "Grep", "Glob", "Agent", "mcp__review__scan_secrets", *diff_tools],
        disallowed_tools=forbidden_tools(config),
        permission_mode="default",
        can_use_tool=can_use_tool,
        output_format={"type": "json_schema", "schema": Report.model_json_schema()},
        max_turns=10,
        max_budget_usd=config.budget_usd,
        mcp_servers={"review": make_review_server(target, config, changes)},
        agents=agents,
        resume=resume,
        hooks={
            "PreToolUse": [
                read_guard(target, config),
                HookMatcher(matcher="Agent", hooks=[keep_subagents_in_foreground]),
            ],
            "PostToolUse": [HookMatcher(hooks=[log_tool_use])],
        },
    )


def forbidden_tools(config: ProjectConfig) -> list[str]:
    # The hook checks the requested path. These rules also hide the files from a Grep or a Glob on a whole folder.
    hidden = ["**/.env*", "**/.venv/**", *config.ignore, *(f"{path}/**" for path in config.ignore)]
    return ["Bash", "Write", "Edit", "NotebookEdit", *(f"Read({pattern})" for pattern in hidden)]


def read_guard(target: Path, config: ProjectConfig) -> HookMatcher:
    return HookMatcher(matcher="Read|Grep|Glob", hooks=[make_block_sensitive_reads(target, config.ignore)])


def verifier_options(target: Path, config: ProjectConfig | None = None) -> ClaudeAgentOptions:
    """A second pass that rereads the code of each finding. Same read-only limits as the review."""
    config = config or ProjectConfig()
    return ClaudeAgentOptions(
        system_prompt=VERIFIER_PROMPT,
        model=config.models.verifier,
        cwd=target,
        setting_sources=[],
        allowed_tools=["Read", "Grep", "Glob"],
        disallowed_tools=[*forbidden_tools(config), "Agent"],
        permission_mode="default",
        can_use_tool=refuse_tests,
        output_format={"type": "json_schema", "schema": Verdicts.model_json_schema()},
        # One Read per finding at worst, and a report can hold about 30 of them
        max_turns=40,
        max_budget_usd=config.budget_usd,
        hooks={"PreToolUse": [read_guard(target, config)], "PostToolUse": [HookMatcher(hooks=[log_tool_use])]},
    )


def solo_options(target: Path, can_use_tool: CanUseTool = ask_before_running) -> ClaudeAgentOptions:
    """One agent doing the whole review, to compare with the team. Same model, tools and budget."""
    team = team_options(target, can_use_tool)
    return replace(
        team,
        system_prompt=SOLO_PROMPT,
        agents=None,
        allowed_tools=[name for name in team.allowed_tools if name != "Agent"],
        disallowed_tools=[*team.disallowed_tools, "Agent"],
        # The team's 10 turns only count the lead, not the subagents. A single agent needs more.
        max_turns=40,
    )


def review_question(changes: Changes | None = None, run_tests: bool = True) -> str:
    """First message sent to the lead."""
    tests = (
        "The test_reviewer must run the test suite with run_tests."
        if run_tests
        else "Running the tests is not allowed this time: tell the test_reviewer not to call run_tests."
    )
    if changes is None:
        return f"Review the project. {tests}"
    files = "\n".join(f"- {name}" for name in changes.files)
    return (
        f"Review only the changes of this branch since {changes.base}. {tests} "
        f"Tell each subagent to call {GET_DIFF} first, to read the changed files for context, "
        "and to report only problems that these changes introduce or leave in the lines they touch. "
        f"Changed files:\n{files}"
    )
