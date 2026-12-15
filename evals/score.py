import json
import sys
from pathlib import Path

from review_crew.report import Report

EXPECTED_FILE = Path(__file__).resolve().parent / "expected.json"


def is_found(bug: dict, report: Report) -> bool:
    for finding in report.findings:
        same_file = finding.file.endswith(bug["file"])
        same_category = finding.category == bug["category"]
        text = f"{finding.problem} {finding.fix}".lower()
        has_keyword = any(keyword.lower() in text for keyword in bug["keywords"])
        if same_file and same_category and has_keyword:
            return True
    return False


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