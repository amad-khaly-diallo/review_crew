import json
import re
import sys
from pathlib import Path

from review_crew.report import Finding, Report

EXPECTED_FILE = Path(__file__).resolve().parent / "expected.json"


def matches(bug: dict, finding: Finding) -> bool:
    """Tell whether a finding describes an expected bug.

    In the expected category, one keyword is enough. In another category the same words
    often describe another problem, so the stricter `elsewhere` pattern of the bug must match.
    """
    if not finding.file.endswith(bug["file"]):
        return False
    if finding.category == bug["category"]:
        text = f"{finding.problem} {finding.fix}".lower()
        return any(keyword.lower() in text for keyword in bug["keywords"])
    pattern = bug.get("elsewhere")
    return pattern is not None and re.search(pattern, finding.problem, re.IGNORECASE | re.DOTALL) is not None


def is_found(bug: dict, report: Report) -> bool:
    return any(matches(bug, finding) for finding in report.findings)


def is_misfiled(bug: dict, report: Report) -> bool:
    """Tell whether a bug was found, but only in the wrong category."""
    categories = {finding.category for finding in report.findings if matches(bug, finding)}
    return bool(categories) and bug["category"] not in categories


def main() -> None:
    report_path = Path(sys.argv[1])
    report = Report.model_validate_json(report_path.read_text(encoding="utf-8"))
    bugs = json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))
    found = 0
    for bug in bugs:
        ok = is_found(bug, report)
        if ok:
            found += 1
        print(f"[{'OK' if ok else 'MISSED'}] {bug['id']}")
    print(f"Score: {found}/{len(bugs)}")


if __name__ == "__main__":
    main()
