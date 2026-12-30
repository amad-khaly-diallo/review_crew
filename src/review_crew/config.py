import tomllib
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from review_crew.changes import read_file_at

CONFIG_FILE = ".review-crew.toml"


class ConfigError(Exception):
    """The configuration file of the reviewed project cannot be used."""


class Models(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lead: str = "haiku"
    security_reviewer: str = "haiku"
    test_reviewer: str = "haiku"
    quality_reviewer: str = "haiku"
    verifier: str = "haiku"


class ProjectConfig(BaseModel):
    """Content of .review-crew.toml. Every setting is optional."""

    model_config = ConfigDict(extra="forbid")
    budget_usd: float = Field(default=0.60, gt=0)
    test_timeout_s: int = Field(default=30, gt=0)
    ignore: list[str] = []
    models: Models = Models()
    test_env: dict[str, str] = {}
    verify: bool = True  # measured in evals/results/team-verified

    @field_validator("ignore")
    @classmethod
    def paths_stay_in_the_project(cls, paths: list[str]) -> list[str]:
        cleaned = [PurePosixPath(path) for path in paths]
        if any(path.is_absolute() or ".." in path.parts or not path.parts for path in cleaned):
            raise ValueError("use folders or files relative to the project")
        return [str(path) for path in cleaned]


def load_config(root: Path, base: str | None = None) -> ProjectConfig:
    """Read the configuration of a project.

    With `base`, read it from that branch: otherwise a pull request could change the
    configuration to hide its own files from the review.
    """
    try:
        if base is not None:
            text = read_file_at(root, base, CONFIG_FILE)
        else:
            path = root / CONFIG_FILE
            text = path.read_text(encoding="utf-8") if path.is_file() else None
        return ProjectConfig.model_validate(tomllib.loads(text or ""))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise ConfigError(f"{CONFIG_FILE}: {error}") from error


def is_ignored(relative_path: Path, ignore: list[str]) -> bool:
    return any(relative_path.is_relative_to(entry) for entry in ignore)
