"""Parser configuration and explicit credential lookup."""

import os
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, field_validator


class Connection(BaseModel):
    """Connection settings shared by all model calls."""

    model_config = ConfigDict(extra="forbid")

    base_url: HttpUrl


class Configuration(BaseModel):
    """Connection and ordered attempts for each parsing stage.

    Each attempt contains complete request parameters. Later attempts provide
    fallbacks without inheriting settings from earlier attempts. Omitted or
    null stages are unavailable to the parser.
    """

    model_config = ConfigDict(extra="forbid")

    connection: Connection
    lines: list[dict[str, JsonValue]] | None = Field(default=None, min_length=1)
    quantities: list[dict[str, JsonValue]] | None = Field(default=None, min_length=1)
    claims: list[dict[str, JsonValue]] | None = Field(default=None, min_length=1)

    @classmethod
    def load(cls, path: Path | str) -> Self:
        """Load and validate a JSON configuration file.

        Args:
            path: Configuration file to read.

        Returns:
            The validated configuration.

        Raises:
            OSError: The file cannot be read.
            ValueError: The file is not a valid configuration.
        """

        return cls.model_validate_json(Path(path).read_bytes())

    @field_validator("lines", "quantities", "claims")
    @classmethod
    def validate_models(cls, attempts: list[dict[str, JsonValue]] | None) -> list[dict[str, JsonValue]] | None:
        """Require a model name while preserving all request parameters."""
        if attempts is None:
            return None
        for index, settings in enumerate(attempts):
            model = settings.get("model")
            if not isinstance(model, str) or not model.strip():
                raise ValueError(f"Attempt {index + 1} requires a nonempty model string")
        return attempts


def _optional(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _required(name: str) -> str:
    value = _optional(name)
    if value is None:
        raise ValueError(f"Missing LLM configuration: {name}")
    return value


def get_api_key() -> str:
    """Return the required API key."""
    return _required("LLM_API_KEY")
