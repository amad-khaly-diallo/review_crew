import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
)

from review_crew.options import team_options
from review_crew.report import Report

REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"

async def run_agent(target: Path, resume_id: str | None = None):
    options = team_options(target, resume=resume_id)

    SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

    async with ClaudeSDKClient(options=options) as client:
        if resume_id is None:
            await client.query("Review the project. The test_reviewer must run the test suite with run_tests.")

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    (REPORTS_DIR / "last-session.txt").write_text(message.session_id, encoding="utf-8")
                    if message.is_error or not message.structured_output:
                        print("No structured report received:", message.subtype)
                    else:
                        report = Report.model_validate(message.structured_output)
                        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                        (REPORTS_DIR / f"report-{stamp}.json").write_text(
                            report.model_dump_json(indent=2), encoding="utf-8"
                        )
                        print(report.summary)
                        for finding in sorted(report.findings, key=lambda f: SEVERITY_ORDER[f.severity]):
                            location = f"{finding.file}:{finding.line}" if finding.line else finding.file
                            print(f"[{finding.severity}] ({finding.category}) {location}\n  {finding.problem}\n  Fix: {finding.fix}")

        while True:
            question = await asyncio.to_thread(input, "\nQuestion (empty to quit): ")
            if not question.strip():
                break

            await client.query(question)
            async for message in client.receive_response():
                if isinstance(message, AssistantMessage):
                    for block in message.content:
                        if isinstance(block, TextBlock):
                            print(block.text)
                elif isinstance(message, ResultMessage):
                    if message.structured_output:
                        print(message.structured_output.get("summary", ""))
                    elif message.is_error:
                        print("Error:", message.subtype)
                        



async def prompt_stream(text: str):
    yield {
        "type": "user",
        "message": {"role": "user", "content": text}
    }

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="review-crew",
        description="Review a project with a team of read-only Claude agents.",
    )
    parser.add_argument("path", help="folder to review, for example ./sandbox")
    parser.add_argument("--resume", metavar="SESSION_ID", help="reopen a previous session instead of running a new review")
    args = parser.parse_args()

    target = Path(args.path).resolve()
    if not target.is_dir():
        parser.error(f"{target} is not a folder")

    asyncio.run(run_agent(target, args.resume))


if __name__ == "__main__":
    main()
