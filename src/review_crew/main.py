import asyncio

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, AssistantMessage, HookMatcher, ResultMessage, query, TextBlock

from review_crew.tools import review_server
from review_crew.sub_agents import AGENTS, LEAD_PROMPT
from review_crew.hooks import block_sensitive_reads, log_tool_use
from review_crew.permissions import ask_before_running
from review_crew.report import Report


SANDBOX = Path(__file__).parents[2] / "sandbox"

async def run_agent():
    options = ClaudeAgentOptions(
        system_prompt=LEAD_PROMPT,
        model="haiku",
        cwd=SANDBOX,
        allowed_tools=["Read", "Grep", "Glob", "Agent", "mcp__review__scan_secrets"],
        disallowed_tools=["Bash", "Write", "Edit", "NotebookEdit"],
        permission_mode="default",
        can_use_tool=ask_before_running,
        output_format={"type": "json_schema", "schema": Report.model_json_schema()},
        max_turns=10,
        max_budget_usd=0.60,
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
    
    async for message in query(
            prompt=prompt_stream("Review the project. The test_reviewer must run the test suite with run_tests."),
            options=options
        ):
        
        SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        
        if isinstance(message, ResultMessage):
            if message.is_error or not message.structured_output:
                print("No structured report received:", message.subtype)
            else:
                report = Report.model_validate(message.structured_output)
                print(report.summary)
                for finding in sorted(report.findings, key=lambda f: SEVERITY_ORDER[f.severity]):
                    location = f"{finding.file}:{finding.line}" if finding.line else finding.file
                    print(f"[{finding.severity}] ({finding.category}) {location}\n  {finding.problem}\n  Fix: {finding.fix}")
        

async def prompt_stream(text: str):
    yield {
        "type": "user",
        "message": {"role": "user", "content": text}
    }

def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
