import asyncio
import sys

import pytest
import run
from claude_agent_sdk import ResultMessage

from review_crew.options import solo_options, team_options

CASES = {name: run.load_case(name) for name in run.case_names()}
BUGS = [pytest.param(name, bug, id=f"{name}-{bug['id']}") for name, case in CASES.items() for bug in case["bugs"]]


@pytest.mark.parametrize(("case", "bug"), BUGS)
def test_every_expected_bug_is_in_the_code(case, bug):
    source = (run.CASES_DIR / case / "project" / bug["file"]).read_text(encoding="utf-8")
    assert source.count(bug["snippet"]) == 1


@pytest.mark.parametrize(("case", "bug"), BUGS)
def test_missing_tests_are_really_missing(case, bug):
    for path in (run.CASES_DIR / case / "project" / "tests").glob("*.py"):
        for word in bug.get("untested", []):
            assert word not in path.read_text(encoding="utf-8")


def test_every_behaviour_bug_has_a_proof():
    for name, case in CASES.items():
        for bug in case["bugs"]:
            if bug["category"] != "tests":
                proofs = (run.CASES_DIR / name / "proofs" / "test_bugs.py").read_text(encoding="utf-8")
                assert f"def test_{bug['id'].replace('-', '_')}(" in proofs


def test_there_is_one_case_of_each_role():
    assert sorted(case["role"] for case in CASES.values()) == ["clean", "holdout", "tuning"]


def test_nothing_is_paid_without_yes(monkeypatch, tmp_path, capsys):
    async def forbidden(*args):
        raise AssertionError("a review was started")

    monkeypatch.setattr(run, "run_all", forbidden)
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run.py"])
    assert run.main() == 0
    assert "9 reviews to run" in capsys.readouterr().out


def finding(file, category, problem):
    return {"severity": "high", "category": category, "file": file, "problem": problem, "fix": ""}


BUG = {"id": "sqli", "category": "security", "file": "db.py", "keywords": ["injection"]}
CASE = {"role": "tuning", "bugs": [BUG]}


def record(report, **changes):
    values = {"config": "team", "case": "shop", "status": "success", "cost_usd": 0.2, "duration_s": 60}
    return values | {"report": report} | changes


def test_repeated_findings_count_once_and_are_not_noise():
    report = {
        "summary": "",
        "findings": [
            finding("db.py", "security", "Injection SQL"),
            finding("db.py", "security", "Injection possible"),
            finding("db.py", "quality", "Nom flou"),
        ],
    }
    assert run.measure(record(report), [BUG]) == ({"sqli"}, 0, 1)


def test_summary_counts_a_review_without_report_as_a_miss():
    good = {"summary": "", "findings": [finding("db.py", "security", "Injection SQL"), finding("a.py", "quality", "x")]}
    records = [record(good), record(None, status="error_max_turns", cost_usd=0.4)]
    table = run.summarize(records, {"shop": CASE})
    assert "| team | shop (tuning) | 2 | 1 | 0.5/1 (0-1) | 0.0 | 1.0 | 0.30 $ | 60 s |" in table
    assert "`sqli` trouvé 1 fois sur 2" in table


def result(**changes):
    values = {
        "subtype": "success", "duration_ms": 1500, "duration_api_ms": 1, "is_error": False,
        "num_turns": 3, "session_id": "s", "total_cost_usd": 0.1, "structured_output": {"summary": "", "findings": []},
    }  # fmt: skip
    return ResultMessage(**(values | changes))


def test_records():
    assert run.to_record(result())["report"] == {"summary": "", "findings": []}
    assert run.to_record(result(structured_output=None))["status"] == "invalid_report"
    stopped = run.to_record(result(is_error=True, subtype="error_max_budget_usd"))
    assert (stopped["status"], stopped["report"]) == ("error_max_budget_usd", None)
    with pytest.raises(RuntimeError, match="529"):
        run.to_record(result(is_error=True, api_error_status=529))


@pytest.fixture
def fake_reviews(monkeypatch, tmp_path):
    async def fake_review(config, project):
        if project.name == "billing":
            raise RuntimeError("API error 529")
        return run.to_record(result())

    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(run, "install_case", lambda name, folder: folder / name)
    monkeypatch.setattr(run, "review", fake_review)
    return tmp_path


def test_a_failed_review_is_retried_later_and_does_not_stop_the_others(fake_reviews):
    todo = [("team", "billing", 1), ("team", "inventory", 1)]
    assert asyncio.run(run.run_all(todo, jobs=2)) == 1
    assert [path.name for path in fake_reviews.glob("*/*.json")] == ["inventory-1.json"]
    assert run.load_results()[0]["case"] == "inventory"


def test_options_of_each_configuration(tmp_path):
    team, solo = team_options(tmp_path), solo_options(tmp_path)
    assert team.setting_sources == [] and solo.setting_sources == []
    assert "Agent" not in solo.allowed_tools and "Agent" in solo.disallowed_tools
    assert solo.agents is None
    for options in (team, solo):
        assert "mcp__review__run_tests" not in options.allowed_tools
        assert "Bash" in options.disallowed_tools

    stronger = run.CONFIGS["team-sonnet-quality"](tmp_path)
    assert stronger.agents["quality_reviewer"].model == "sonnet"
    assert team.agents["quality_reviewer"].model == "haiku"


def test_verified_reviews_keep_the_report_before_the_verifier(monkeypatch, tmp_path):
    from review_crew.report import Report
    from review_crew.verify import Verification

    sqli = finding("db.py", "security", "injection SQL")
    noise = finding("x.py", "quality", "nom flou")
    team_report = {"summary": "", "findings": [sqli, noise]}

    async def fake_verify(report, project):
        kept = Report.model_validate({"summary": "", "findings": [sqli]})
        return Verification(kept, [(report.findings[1], "faux")], cost_usd=0.05)

    monkeypatch.setattr(run, "verify", fake_verify)
    verified = asyncio.run(run.add_verification(record(team_report), tmp_path))
    assert verified["cost_usd"] == pytest.approx(0.25)
    assert verified["rejected"][0]["reason"] == "faux"

    (tmp_path / "team-verified").mkdir()
    saved = verified | {"config": "team-verified", "run": 1}
    (tmp_path / "team-verified" / "shop-1.json").write_text(run.json.dumps(saved), encoding="utf-8")
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path)
    records = {r["config"]: r for r in run.load_results()}
    assert records["team-verified (avant)"]["cost_usd"] == 0.2
    assert [run.measure(records[c], [BUG])[2] for c in ("team-verified (avant)", "team-verified")] == [1, 0]


def test_a_verifier_without_answer_is_not_saved(monkeypatch, tmp_path):
    from review_crew.verify import Verification

    async def broken_verify(report, project):
        return Verification(report, ok=False)

    monkeypatch.setattr(run, "verify", broken_verify)
    with pytest.raises(RuntimeError, match="verifier"):
        asyncio.run(run.add_verification(record({"summary": "", "findings": []}), tmp_path))
