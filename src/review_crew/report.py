from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def require_proof(schema: dict) -> None:
    # The defaults only keep the older reports readable: the agents must fill both fields
    schema["required"] = [*schema["required"], "evidence", "confidence"]


class Finding(BaseModel):
    model_config = ConfigDict(json_schema_extra=require_proof)

    severity: Literal["critical", "high", "medium", "low"]
    category: Literal["security", "tests", "quality"]
    file: str
    line: int | None = None
    problem: str
    fix: str
    evidence: str = Field(default="", description="Up to 3 lines of the code that show the problem, copied exactly")
    confidence: Literal["high", "medium", "low"] = "medium"


class Report(BaseModel):
    summary: str
    findings: list[Finding]


class Verdict(BaseModel):
    index: int
    keep: bool
    reason: str


class Verdicts(BaseModel):
    verdicts: list[Verdict]
