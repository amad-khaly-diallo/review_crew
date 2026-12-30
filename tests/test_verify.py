import asyncio
import json

from review_crew import verify
from review_crew.options import verifier_options
from review_crew.report import Finding, Report, Verdict


def finding(file: str) -> Finding:
    return Finding(severity="medium", category="quality", file=file, line=1, problem="p", fix="f", evidence="x = 1")


REPORT = Report(summary="s", findings=[finding("a.py"), finding("b.py"), finding("c.py")])


def test_rejected_findings_are_dropped_and_the_others_kept():
    verdicts = [Verdict(index=0, keep=True, reason="ok"), Verdict(index=1, keep=False, reason="faux")]
    kept, rejected = verify.apply_verdicts(REPORT, verdicts)
    assert [f.file for f in kept.findings] == ["a.py", "c.py"]  # c.py has no verdict: kept
    assert [(f.file, reason) for f, reason in rejected] == [("b.py", "faux")]
    assert kept.summary == "s"


def test_unknown_indexes_are_ignored():
    kept, rejected = verify.apply_verdicts(REPORT, [Verdict(index=7, keep=False, reason="?")])
    assert kept == REPORT
    assert rejected == []


def test_question_lists_each_finding_with_its_index_and_evidence():
    question = verify.verification_question(REPORT)
    findings = json.loads(question.split("\n", 1)[1])
    assert [f["index"] for f in findings] == [0, 1, 2]
    assert findings[0]["evidence"] == "x = 1"
    assert "fix" not in findings[0]


def test_an_empty_report_costs_nothing(monkeypatch):
    def no_client(*args, **kwargs):
        raise AssertionError("no API call expected")

    monkeypatch.setattr(verify, "ClaudeSDKClient", no_client)
    empty = Report(summary="s", findings=[])
    assert asyncio.run(verify.verify(empty, None)).report == empty


def test_verifier_stays_read_only(tmp_path):
    options = verifier_options(tmp_path)
    assert set(options.allowed_tools) == {"Read", "Grep", "Glob"}
    assert {"Bash", "Write", "Edit", "Agent", "Read(**/.env*)"} <= set(options.disallowed_tools)
    assert options.hooks["PreToolUse"]
    assert options.setting_sources == []


def test_old_reports_without_proof_still_load():
    old = {"severity": "low", "category": "tests", "file": "a.py", "problem": "p", "fix": "f"}
    assert Finding.model_validate(old).confidence == "medium"
    assert {"evidence", "confidence"} <= set(Report.model_json_schema()["$defs"]["Finding"]["required"])
