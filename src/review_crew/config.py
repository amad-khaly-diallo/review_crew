import tomllib
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

CONFIG_FILE = ".review-crew.toml"


class ConfigError(Exception):
    """The configuration file of the reviewed project cannot be used."""


class Models(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lead: str = "haiku"
    security_reviewer: str = "haiku"
    test_reviewer: str = "haiku"
    quality_reviewer: str = "haiku"


class ProjectConfig(BaseModel):
    """Content of .review-crew.toml. Every setting is optional."""

    model_config = ConfigDict(extra="forbid")
    budget_usd: float = Field(default=0.60, gt=0)
    test_timeout_s: int = Field(default=30, gt=0)
    ignore: list[str] = []
    models: Models = Models()
    test_env: dict[str, str] = {}

    @field_validator("ignore")
    @classmethod
    def paths_stay_in_the_project(cls, paths: list[str]) -> list[str]:
        cleaned = [PurePosixPath(path) for path in paths]
        if any(path.is_absolute() or ".." in path.parts or not path.parts for path in cleaned):
            raise ValueError("use folders or files relative to the project")
        return [str(path) for path in cleaned]


def load_config(root: Path) -> ProjectConfig:
    path = root / CONFIG_FILE
    if not path.is_file():
        return ProjectConfig()
    try:
        return ProjectConfig.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, ValidationError) as error:
        raise ConfigError(f"{CONFIG_FILE}: {error}") from error


def is_ignored(relative_path: Path, ignore: list[str]) -> bool:
    return any(relative_path.is_relative_to(entry) for entry in ignore)
