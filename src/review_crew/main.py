import asyncio

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, AssistantMessage, HookMatcher, query, TextBlock

from review_crew.tools import review_server
from review_crew.sub_agents import AGENTS, LEAD_PROMPT
from review_crew.hooks import block_sensitive_reads, log_tool_use
from review_crew.permissions import ask_before_running

SANDBOX = Path(__file__).parents[2] / "sandbox"

async def run_agent():
    options = ClaudeAgentOptions(
        model="haiku",
        cwd=SANDBOX,
        allowed_tools=["Read", "Grep", "Glob", "Agent", "mcp__review__scan_secrets"],
        disallowed_tools=["Bash", "Write", "Edit", "NotebookEdit"],
        permission_mode="default",
        can_use_tool=ask_before_running,
        max_turns=5,
        max_budget_usd=0.30,
        mcp_servers={"review": review_server},
        agents=AGENTS,
        hooks={
            "PreToolUse": [
                HookMatcher(matcher="Read|Grep|Glob", hooks=[block_sensitive_reads])
            ],
            "PostToolUse": [
                HookMatcher(hooks=[log_tool_use])
            ]
        }
    )
    
    async for message in query(prompt=prompt_stream("Use the test_reviewer agent and wait for its report."), options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text)
        

async def prompt_stream(text: str):
    yield {
        "type": "user",
        "message": {"role": "user", "content": text}
    }

def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
