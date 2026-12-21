"""Measure the reviews on the projects of evals/cases.

    uv run python evals/run.py --check             check that every planted bug is real (free)
    uv run python evals/run.py                     show what would run and its maximum cost (free)
    uv run python evals/run.py --yes               run the reviews (paid API calls)
    uv run python evals/run.py --summary           print the results table (free)
"""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from functools import partial
from pathlib import Path
from statistics import mean

from claude_agent_sdk import ClaudeSDKClient, PermissionResultAllow, PermissionResultDeny, ResultMessage
from pydantic import ValidationError
from score import is_found, is_misfiled, matches

from review_crew.options import MAX_BUDGET_USD, solo_options, team_options
from review_crew.report import Report

CASES_DIR = Path(__file__).resolve().parent / "cases"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
REVIEW_TIMEOUT_S = 15 * 60

CONFIGS = {
    "team": team_options,
    "solo": solo_options,
    "team-sonnet-quality": partial(team_options, quality_model="sonnet"),
}
QUESTIONS = {"solo": "Review the project. Run the test suite with run_tests."}
TEAM_QUESTION = "Review the project. The test_reviewer must run the test suite with run_tests."

# The variables that the run_tests tool gives to the reviewed project
TEST_ENV = {"JWT_SECRET_KEY": "test-secret", "DATABASE_URL": "sqlite:///./test.db"}


def case_names() -> list[str]:
    return sorted(path.parent.name for path in CASES_DIR.glob("*/expected.json"))


def load_case(name: str) -> dict:
    return json.loads((CASES_DIR / name / "expected.json").read_text(encoding="utf-8"))


def install_case(name: str, folder: Path) -> Path:
    """Copy a project out of this repo, so that the agents cannot see the expected bugs."""
    project = folder / name
    ignored = shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache")
    shutil.copytree(CASES_DIR / name / "project", project, ignore=ignored)
    env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    subprocess.run(["uv", "sync", "--locked", "--quiet"], cwd=project, env=env, check=True)
    return project


# --- Free check of the cases -------------------------------------------------


def check_case(name: str) -> str | None:
    """Run the tests of a project, then the proofs of its bugs. Return the problem, if any."""
    with tempfile.TemporaryDirectory() as folder:
        project = install_case(name, Path(folder))
        steps = ["tests"]
        proofs = CASES_DIR / name / "proofs"
        if proofs.is_dir():
            # Next to the tests, to share their conftest.py
            for proof in proofs.glob("test_*.py"):
                shutil.copy(proof, project / "tests" / f"test_proof_{proof.name}")
            steps = ["tests --ignore-glob=*test_proof_*", "tests -k test_proof_"]
        for step in steps:
            result = subprocess.run(
                [project / ".venv/bin/python", "-m", "pytest", "-q", "--disable-warnings", "--tb=short", *step.split()],
                cwd=project,
                env={"PATH": os.environ["PATH"], **TEST_ENV},
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if result.returncode != 0:
                return f"pytest {step}\n{result.stdout}{result.stderr}"
    return None


async def check(cases: list[str]) -> int:
    problems = await asyncio.gather(*(asyncio.to_thread(check_case, name) for name in cases))
    for name, problem in zip(cases, problems, strict=True):
        print(f"[{'FAILED' if problem else 'OK'}] {name}")
        if problem:
            print(problem)
    return 1 if any(problems) else 0


# --- Paid reviews ------------------------------------------------------------


async def allow_tests(tool_name, input_data, context):
    """No human prompt here: the projects are ours, so running their tests is safe."""
    if tool_name in ("mcp__review__run_tests", "StructuredOutput"):
        return PermissionResultAllow()
    return PermissionResultDeny(message=f"Tool {tool_name} is not allowed.")


async def review(config: str, project: Path) -> dict:
    """Run one review and return its cost, duration, status and report."""
    async with ClaudeSDKClient(options=CONFIGS[config](project, allow_tests)) as client:
        await client.query(QUESTIONS.get(config, TEAM_QUESTION))
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                return to_record(message)
    raise RuntimeError("the review ended without a result")


def to_record(message: ResultMessage) -> dict:
    if message.api_error_status is not None:
        raise RuntimeError(f"API error {message.api_error_status}")
    status, report = message.subtype, None
    if not message.is_error:
        try:
            report = Report.model_validate(message.structured_output).model_dump()
        except ValidationError:
            status = "invalid_report"
    return {
        "status": status,
        "cost_usd": message.total_cost_usd,
        "duration_s": round(message.duration_ms / 1000),
        "turns": message.num_turns,
        "report": report,
    }


async def run_one(config: str, case: str, run: int, slots: asyncio.Semaphore) -> bool:
    label = f"{config}/{case}-{run}"
    async with slots:
        try:
            with tempfile.TemporaryDirectory() as folder:
                project = await asyncio.to_thread(install_case, case, Path(folder))
                async with asyncio.timeout(REVIEW_TIMEOUT_S):
                    record = await review(config, project)
        except Exception as error:  # noqa: BLE001 - one broken review must not lose the others
            print(f"[ERROR] {label}: {error!r} (not saved, run the command again to retry)")
            return False
    path = result_path(config, case, run)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"config": config, "case": case, "run": run, **record}
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[{record['status']}] {label}: {record['duration_s']} s, ${record['cost_usd'] or 0:.2f}")
    return True


def result_path(config: str, case: str, run: int) -> Path:
    return RESULTS_DIR / config / f"{case}-{run}.json"


async def run_all(todo: list[tuple[str, str, int]], jobs: int) -> int:
    slots = asyncio.Semaphore(jobs)
    done = await asyncio.gather(*(run_one(*item, slots) for item in todo))
    return 0 if all(done) else 1


# --- Results -----------------------------------------------------------------


def measure(record: dict, bugs: list[dict]) -> tuple[set[str], int, int]:
    """Return the ids of the bugs found, how many are misfiled, and how many findings match no bug."""
    if record["report"] is None:
        return set(), 0, 0
    report = Report.model_validate(record["report"])
    found = {bug["id"] for bug in bugs if is_found(bug, report)}
    misfiled = sum(is_misfiled(bug, report) for bug in bugs)
    unlisted = sum(not any(matches(bug, finding) for bug in bugs) for finding in report.findings)
    return found, misfiled, unlisted


def summarize(records: list[dict], cases: dict[str, dict]) -> str:
    groups = defaultdict(list)
    for record in records:
        groups[record["config"], record["case"]].append(record)

    header = (
        "| Configuration | Projet | Relectures | Sans rapport | Bugs trouvés (moyenne, min-max) "
        "| Mal classés | Findings hors liste | Coût moyen | Durée moyenne |"
    )
    lines = [header, "|---|---|---|---|---|---|---|---|---|"]
    details = []
    for (config, case), group in sorted(groups.items()):
        bugs = cases[case]["bugs"]
        measures = [measure(record, bugs) for record in group]
        counts = [len(found) for found, _, _ in measures]
        failed = sum(record["report"] is None for record in group)
        # A review without a report finds no bug, but it must not lower the noise
        noise = [count for record, (_, _, count) in zip(group, measures, strict=True) if record["report"]]
        recall = f"{mean(counts):.1f}/{len(bugs)} ({min(counts)}-{max(counts)})" if bugs else "aucun bug planté"
        costs = [record["cost_usd"] for record in group if record["cost_usd"] is not None]
        lines.append(
            f"| {config} | {case} ({cases[case]['role']}) | {len(group)} | {failed} | {recall} | {mean(count for _, count, _ in measures):.1f} "
            f"| {f'{mean(noise):.1f}' if noise else '-'} | {f'{mean(costs):.2f} $' if costs else '-'} "
            f"| {mean(record['duration_s'] for record in group):.0f} s |"
        )
        for bug in bugs:
            hits = sum(bug["id"] in found for found, _, _ in measures)
            if hits < len(group):
                details.append(f"- {config}, {case} : `{bug['id']}` trouvé {hits} fois sur {len(group)}")
    if details:
        lines += ["", "Bugs manqués au moins une fois :", "", *details]
    return "\n".join(lines)


def load_results() -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(RESULTS_DIR.glob("*/*.json"))]


# --- Command line ------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="check the cases, without any API call")
    action.add_argument("--summary", action="store_true", help="print the table of the saved results")
    action.add_argument("--yes", action="store_true", help="really run the reviews: this costs money")
    parser.add_argument("--configs", nargs="+", choices=CONFIGS, default=["team"])
    parser.add_argument("--cases", nargs="+", choices=case_names(), default=case_names())
    parser.add_argument("--runs", type=int, default=3, help="reviews per case and configuration (default: 3)")
    parser.add_argument("--jobs", type=int, default=3, help="reviews running at the same time (default: 3)")
    args = parser.parse_args()
    if args.runs < 1 or args.jobs < 1:
        parser.error("--runs and --jobs must be at least 1")

    if args.check:
        return asyncio.run(check(args.cases))
    if args.summary:
        records = load_results()
        print(summarize(records, {name: load_case(name) for name in case_names()}) if records else "No result yet.")
        return 0

    planned = [(cfg, case, run) for cfg in args.configs for case in args.cases for run in range(1, args.runs + 1)]
    todo = [item for item in planned if not result_path(*item).exists()]
    print(f"{len(todo)} reviews to run, {len(planned) - len(todo)} already saved.")
    print(f"Maximum cost: about ${len(todo) * MAX_BUDGET_USD:.2f} (${MAX_BUDGET_USD:.2f} per review).")
    if not args.yes:
        print("Nothing was run. Add --yes to start.")
        return 0
    return asyncio.run(run_all(todo, args.jobs))


if __name__ == "__main__":
    sys.exit(main())
