from typing import Literal

from pydantic import BaseModel


class Finding(BaseModel):
    severity: Literal["critical", "high", "medium", "low"]
    category: Literal["security", "tests", "quality"]
    file: str
    line: int | None = None
    problem: str
    fix: str


class Report(BaseModel):
    summary: str
    findings: list[Finding]