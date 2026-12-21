import pytest
from score import is_found, is_misfiled

from review_crew.report import Finding, Report

BUG = {"id": "sqli", "category": "security", "file": "routers/courts.py", "keywords": ["injection SQL"]}


def report(**changes):
    values = {
        "severity": "high",
        "category": "security",
        "file": "app/routers/courts.py",
        "problem": "Risque d'Injection sql",
        "fix": "Paramétrer la requête",
    }
    return Report(summary="", findings=[Finding(**(values | changes))])


def test_matching_finding_counts():
    assert is_found(BUG, report())


def test_keyword_in_the_fix_counts():
    assert is_found(BUG, report(problem="Requête fragile", fix="Éviter l'injection SQL"))


@pytest.mark.parametrize("changes", [{"file": "main.py"}, {"category": "quality"}, {"problem": "Nom flou"}])
def test_any_mismatch_does_not_count(changes):
    assert not is_found(BUG, report(**changes))


def test_empty_report_finds_nothing():
    assert not is_found(BUG, Report(summary="", findings=[]))


def test_a_misfiled_bug_needs_the_stricter_pattern():
    bug = {**BUG, "id": "untested", "category": "tests", "elsewhere": r"refund.*\btest", "keywords": ["refund"]}
    described = report(problem="refund n'apparaît dans aucun test")
    assert is_found(bug, described)
    assert is_misfiled(bug, described)
    assert not is_found(bug, report(problem="refund ne vérifie pas le rôle", fix="Ajouter un test"))


def test_a_bug_in_its_own_category_is_not_misfiled():
    assert not is_misfiled(BUG, report())
    assert not is_misfiled(BUG, Report(summary="", findings=[]))
