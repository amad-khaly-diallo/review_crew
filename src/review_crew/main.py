import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import partial
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, TextBlock
from pydantic import ValidationError

from review_crew.changes import Changes, DiffError, keep_changed_files, read_changes
from review_crew.config import ConfigError, load_config
from review_crew.options import review_question, team_options
from review_crew.permissions import allow_tests, ask_before_running, refuse_tests
from review_crew.render import SEVERITIES, reaches, to_markdown, to_text
from review_crew.report import Report
from review_crew.verify import Verification, verify

REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"

EXIT_OK = 0
EXIT_BLOCKING_FINDING = 1
EXIT_ERROR = 2  # no report, or a wrong option, file or branch (argparse uses 2 too)


async def run_review(client: ClaudeSDKClient, question: str) -> Report | None:
    """Ask for a review, save its report and return it."""
    await client.query(question)
    report = None
    async for message in client.receive_response():
        if not isinstance(message, ResultMessage):
            continue
        REPORTS_DIR.mkdir(exist_ok=True)
        (REPORTS_DIR / "last-session.txt").write_text(message.session_id, encoding="utf-8")
        if message.is_error or not message.structured_output:
            print("No structured report received:", message.subtype, file=sys.stderr)
            continue
        try:
            report = Report.model_validate(message.structured_output)
        except ValidationError as error:
            print("Invalid report received:", error, file=sys.stderr)
            continue
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        (REPORTS_DIR / f"report-{stamp}.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        if message.total_cost_usd is not None:
            print(f"Cost: ${message.total_cost_usd:.3f}", file=sys.stderr)
    return report


async def answer_questions(client: ClaudeSDKClient) -> None:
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


async def run_agent(
    options: ClaudeAgentOptions,
    question: str | None,
    changes: Changes | None,
    interactive: bool,
    verifier: Callable[[Report], Awaitable[Verification]] | None = None,
) -> tuple[Report | None, int]:
    """Run a review, unless `question` is None, then answer the user's questions if `interactive`.

    Return the report and how many findings the verifier rejected.
    """
    report, rejected = None, 0
    async with ClaudeSDKClient(options=options) as client:
        if question is not None:
            report = await run_review(client, question)
            if report and changes:
                total = len(report.findings)
                report = keep_changed_files(report, changes)
                if len(report.findings) < total:
                    print(f"{total - len(report.findings)} findings outside the changes dropped.", file=sys.stderr)
            if report and verifier:
                verification = await verifier(report)
                report, rejected = verification.report, len(verification.rejected)
                for finding, reason in verification.rejected:
                    print(f"Rejected by the verifier: {finding.file}:{finding.line} {reason}", file=sys.stderr)
                if verification.cost_usd is not None:
                    print(f"Verifier cost: ${verification.cost_usd:.3f}", file=sys.stderr)
            if report:
                print(to_text(report))
        if interactive:
            await answer_questions(client)
    return report, rejected


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="review-crew",
        description="Review a project with a team of read-only Claude agents.",
    )
    parser.add_argument("path", help="folder to review, for example ./sandbox")
    parser.add_argument(
        "--resume", metavar="SESSION_ID", help="reopen a previous session instead of running a new review"
    )
    parser.add_argument("--diff", metavar="BASE", help="review only the changes since this branch, for example main")
    parser.add_argument("--ci", action="store_true", help="never ask anything, and exit with 1 on a blocking finding")
    parser.add_argument("--fail-on", choices=SEVERITIES, help="lowest blocking severity with --ci (default: high)")
    parser.add_argument(
        "--allow-tests", action="store_true", help="run the project's tests without asking: only for code you trust"
    )
    parser.add_argument(
        "--no-verify", action="store_true", help="skip the verifier that rereads the code of each finding"
    )
    parser.add_argument("--markdown", metavar="FILE", type=Path, help="also write the report as a GitHub comment")
    args = parser.parse_args(argv)
    if args.resume and (args.diff is not None or args.ci or args.markdown):
        parser.error("--resume only reopens a conversation: it cannot be used with --diff, --ci or --markdown")
    if args.fail_on and not args.ci:
        parser.error("--fail-on needs --ci")
    args.target = Path(args.path).resolve()
    if not args.target.is_dir():
        parser.error(f"{args.target} is not a folder")
    return args


def run(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        config = load_config(args.target, args.diff)
        changes = read_changes(args.target, args.diff, config.ignore) if args.diff is not None else None
    except (ConfigError, DiffError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_ERROR

    rejected = 0
    if changes and not changes.files:
        report = Report(summary=f"Aucun fichier à relire depuis {changes.base}.", findings=[])
        print(report.summary)
    else:
        can_run_tests = args.allow_tests or not args.ci
        if args.allow_tests:
            permission = allow_tests
        else:
            permission = ask_before_running if can_run_tests else refuse_tests
        options = team_options(args.target, permission, args.resume, config, changes)
        question = None if args.resume else review_question(changes, run_tests=can_run_tests)
        verifier = partial(verify, target=args.target, config=config) if config.verify and not args.no_verify else None
        report, rejected = asyncio.run(run_agent(options, question, changes, not args.ci, verifier))

    if report and args.markdown:
        args.markdown.write_text(to_markdown(report, rejected), encoding="utf-8")
    if not args.ci:
        return EXIT_OK
    if report is None:
        return EXIT_ERROR
    return EXIT_BLOCKING_FINDING if reaches(report, args.fail_on or "high") else EXIT_OK


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
