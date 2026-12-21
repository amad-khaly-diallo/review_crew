from dataclasses import replace
from pathlib import Path

from claude_agent_sdk import CanUseTool, ClaudeAgentOptions, HookMatcher

from review_crew.hooks import log_tool_use, make_block_sensitive_reads
from review_crew.permissions import ask_before_running
from review_crew.report import Report
from review_crew.sub_agents import AGENTS, LEAD_PROMPT, SOLO_PROMPT
from review_crew.tools import make_review_server

MAX_BUDGET_USD = 0.60


def team_options(
    target: Path,
    can_use_tool: CanUseTool = ask_before_running,
    resume: str | None = None,
    quality_model: str | None = None,
) -> ClaudeAgentOptions:
    """Options of the normal review: a lead and its three subagents."""
    agents = dict(AGENTS)
    if quality_model:
        agents["quality_reviewer"] = replace(agents["quality_reviewer"], model=quality_model)

    return ClaudeAgentOptions(
        system_prompt=LEAD_PROMPT,
        model="haiku",
        cwd=target,
        # Ignore the settings of the user and of the reviewed project: the first would
        # change the results from one machine to another, the second can run hooks.
        setting_sources=[],
        allowed_tools=["Read", "Grep", "Glob", "Agent", "mcp__review__scan_secrets"],
        disallowed_tools=["Bash", "Write", "Edit", "NotebookEdit"],
        permission_mode="default",
        can_use_tool=can_use_tool,
        output_format={"type": "json_schema", "schema": Report.model_json_schema()},
        max_turns=10,
        max_budget_usd=MAX_BUDGET_USD,
        mcp_servers={"review": make_review_server(target)},
        agents=agents,
        resume=resume,
        hooks={
            "PreToolUse": [HookMatcher(matcher="Read|Grep|Glob", hooks=[make_block_sensitive_reads(target)])],
            "PostToolUse": [HookMatcher(hooks=[log_tool_use])],
        },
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
