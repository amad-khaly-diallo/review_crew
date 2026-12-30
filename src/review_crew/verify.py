"""Second pass: a verifier rereads the code of each finding and rejects those it cannot confirm."""

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from claude_agent_sdk import ClaudeSDKClient, ResultMessage
from pydantic import ValidationError

from review_crew.config import ProjectConfig
from review_crew.options import verifier_options
from review_crew.report import Finding, Report, Verdict, Verdicts


@dataclass
class Verification:
    report: Report
    rejected: list[tuple[Finding, str]] = field(default_factory=list)
    cost_usd: float | None = None
    ok: bool = True  # False when the verifier gave no usable answer: the report is then unchanged


def apply_verdicts(report: Report, verdicts: list[Verdict]) -> tuple[Report, list[tuple[Finding, str]]]:
    """Drop the findings the verifier rejected. A finding without a verdict is kept."""
    rejected_reasons = {verdict.index: verdict.reason for verdict in verdicts if not verdict.keep}
    kept, rejected = [], []
    for index, finding in enumerate(report.findings):
        if index in rejected_reasons:
            rejected.append((finding, rejected_reasons[index]))
        else:
            kept.append(finding)
    return report.model_copy(update={"findings": kept}), rejected


def verification_question(report: Report) -> str:
    findings = [
        {"index": index, **finding.model_dump(include={"category", "file", "line", "problem", "evidence"})}
        for index, finding in enumerate(report.findings)
    ]
    return "Check these findings:\n" + json.dumps(findings, ensure_ascii=False, indent=1)


async def verify(report: Report, target: Path, config: ProjectConfig | None = None) -> Verification:
    if not report.findings:
        return Verification(report)
    async with ClaudeSDKClient(options=verifier_options(target, config)) as client:
        await client.query(verification_question(report))
        async for message in client.receive_response():
            if not isinstance(message, ResultMessage):
                continue
            try:
                if message.is_error:
                    raise ValueError(message.subtype)
                verdicts = Verdicts.model_validate(message.structured_output).verdicts
            except (ValidationError, ValueError) as error:
                print(f"Verifier gave no usable answer ({error}): report kept as it is.", file=sys.stderr)
                return Verification(report, cost_usd=message.total_cost_usd, ok=False)
            kept, rejected = apply_verdicts(report, verdicts)
            return Verification(kept, rejected, message.total_cost_usd)
    return Verification(report, ok=False)
