import asyncio

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, AssistantMessage, HookMatcher, query, TextBlock

from review_crew.tools import review_server
from review_crew.sub_agents import AGENTS, LEAD_PROMPT
from review_crew.hooks import block_sensitive_reads, log_tool_use

SANDBOX = Path(__file__).parents[2] / "sandbox"

async def run_agent():
    options = ClaudeAgentOptions(
        model="haiku",
        cwd=SANDBOX,
        allowed_tools=["Read", "Grep", "Glob", "Agent", "mcp__review__scan_secrets", "mcp__review__run_tests"],
        disallowed_tools=["Bash"],
        permission_mode="dontAsk",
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
    
    async for message in query(prompt=LEAD_PROMPT, options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text)
        
    

def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
