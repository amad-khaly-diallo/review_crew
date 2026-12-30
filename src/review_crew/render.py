from review_crew.report import Finding, Report

# From the most to the least severe
SEVERITIES = ["critical", "high", "medium", "low"]
COMMENT_MARKER = "<!-- review-crew -->"
MAX_COMMENT_CHARS = 60_000  # GitHub refuses comments above 65,536 characters


def sorted_findings(report: Report) -> list[Finding]:
    return sorted(report.findings, key=lambda finding: SEVERITIES.index(finding.severity))


def reaches(report: Report, threshold: str) -> bool:
    """Tell whether a finding is at least as severe as `threshold`."""
    blocking = SEVERITIES[: SEVERITIES.index(threshold) + 1]
    return any(finding.severity in blocking for finding in report.findings)


def location(finding: Finding) -> str:
    return f"{finding.file}:{finding.line}" if finding.line else finding.file


def to_text(report: Report) -> str:
    lines = [report.summary]
    for finding in sorted_findings(report):
        lines.append(
            f"[{finding.severity}] ({finding.category}) {location(finding)}\n  {finding.problem}\n  Fix: {finding.fix}"
        )
    return "\n".join(lines)


def escape(text: str) -> str:
    """Make agent text safe in a GitHub comment: no HTML, no link, and no "@router" notifying a stranger."""
    parts = " ".join(text.split()).split("`")
    if len(parts) % 2 == 0:  # one backtick is not closed: replace them all
        parts = ["'".join(parts)]
    for index in range(0, len(parts), 2):  # odd parts are inside backticks
        parts[index] = parts[index].replace("<", "&lt;").replace("[", "\\[").replace("@", "@\u200b")
    return "`".join(parts)


def to_markdown(report: Report, rejected: int = 0) -> str:
    lines = [COMMENT_MARKER, "## review-crew", "", escape(report.summary), ""]
    if not report.findings:
        lines.append("Aucun problème signalé.")
    if rejected:
        lines += [f"_{rejected} problème(s) écarté(s) par le vérificateur, faute de preuve dans le code._", ""]
    for finding in sorted_findings(report):
        place = location(finding).replace("`", "")
        lines.append(f"- **{finding.severity}** ({finding.category}) `{place}` : {escape(finding.problem)}")
        lines.append(f"  - Correction : {escape(finding.fix)}")
    text = "\n".join(lines) + "\n"
    if len(text) > MAX_COMMENT_CHARS:
        text = text[:MAX_COMMENT_CHARS].rsplit("\n", 1)[0] + "\n\n(rapport tronqué)\n"
    return text
