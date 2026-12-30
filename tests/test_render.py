import pytest

from review_crew import render
from review_crew.report import Finding, Report


def report(*severities, problem="Problème"):
    findings = [
        Finding(severity=severity, category="quality", file=f"{severity}.py", line=3, problem=problem, fix="Corriger")
        for severity in severities
    ]
    return Report(summary="Résumé", findings=findings)


def test_most_severe_first():
    text = render.to_markdown(report("low", "critical", "medium"))
    assert text.index("critical.py:3") < text.index("medium.py:3") < text.index("low.py:3")
    assert text.startswith(render.COMMENT_MARKER)


@pytest.mark.parametrize(
    ("severity", "threshold", "expected"),
    [("critical", "high", True), ("high", "high", True), ("medium", "high", False), ("low", "low", True)],
)
def test_reaches(severity, threshold, expected):
    assert render.reaches(report(severity), threshold) is expected


def test_empty_report():
    assert not render.reaches(report(), "low")
    assert "Aucun problème" in render.to_markdown(report())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@router <img>", "@\u200brouter &lt;img>"),
        ("`@router <b>` et @bob", "`@router <b>` et @\u200bbob"),
        ("ouvert ` @bob", "ouvert ' @\u200bbob"),
        ("![x](http://a.b)", "!\\[x](http://a.b)"),
        ("deux\nlignes", "deux lignes"),
    ],
)
def test_agent_text_is_harmless_in_a_comment(text, expected):
    assert render.escape(text) == expected


def test_long_comment_is_truncated(monkeypatch):
    monkeypatch.setattr(render, "MAX_COMMENT_CHARS", 200)
    text = render.to_markdown(report("high", "low", "low", problem="x" * 90))
    assert len(text) < 250
    assert "tronqué" in text


def test_text_report():
    lines = render.to_text(report("low", "high")).splitlines()
    assert lines[:2] == ["Résumé", "[high] (quality) high.py:3"]
    assert lines[3] == "  Fix: Corriger"


def test_markdown_tells_how_many_findings_the_verifier_rejected():
    assert "2 problème(s) écarté(s)" in render.to_markdown(report("low"), rejected=2)
    assert "écarté" not in render.to_markdown(report("low"))
