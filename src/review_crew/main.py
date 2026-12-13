import asyncio

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, AssistantMessage, query, TextBlock

from review_crew.tools import review_server

SANDBOX = Path(__file__).parents[2] / "sandbox"

async def run_agent():
    options = ClaudeAgentOptions(
        model="haiku",
        cwd=SANDBOX,
        allowed_tools=["Read", "Grep", "Glob", "mcp__review__scan_secrets"],
        disallowed_tools=["Bash"],
        permission_mode="dontAsk",
        max_turns=5,
        max_budget_usd=0.10,
        mcp_servers={"review": review_server},

    )
    
    async for message in query(prompt="Use the scan_secrets tool and tell me what it found.", options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text)
        
    

def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
