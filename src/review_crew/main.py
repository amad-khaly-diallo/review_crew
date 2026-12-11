import asyncio

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, AssistantMessage, query, TextBlock

SANDBOX = Path(__file__).parents[2] / "sandbox"

async def run_agent():
    options = ClaudeAgentOptions(
        model="haiku",
        cwd=SANDBOX,
        allowed_tools=["Read", "Grep", "Glob"],
        disallowed_tools=["Bash"],
        permission_mode="dontAsk",
        max_turns=5,
        max_budget_usd=0.10,
    )
    
    async for message in query(prompt="List the main files of this project and say in one line what each does.", options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text)
        
    

def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
