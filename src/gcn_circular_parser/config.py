"""Parser configuration and explicit credential lookup."""

import os
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, field_validator, model_validator

type Api = Literal["responses", "decisions"]


class RequestSettings(BaseModel):
    """API selection and complete provider parameters for one attempt."""

    model_config = ConfigDict(extra="forbid")

    api: Api
    settings: dict[str, JsonValue]

    @field_validator("settings")
    @classmethod
    def validate_model(cls, settings: dict[str, JsonValue]) -> dict[str, JsonValue]:
        """Require a model name without changing provider parameters."""
        model = settings.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("A nonempty model string is required")
        return settings


class Configuration(BaseModel):
    """Connection and ordered attempts for each parsing stage.

    API URLs map API names to their roots. Each attempt contains complete
    provider parameters and a required `api` selector. Later attempts do not
    inherit earlier settings. Omitted or null stages are unavailable to the
    parser.
    """

    model_config = ConfigDict(extra="forbid")

    api_urls: dict[Api, HttpUrl]
    lines: list[RequestSettings] | None = Field(default=None, min_length=1)
    quantities: list[RequestSettings] | None = Field(default=None, min_length=1)
    claims: list[RequestSettings] | None = Field(default=None, min_length=1)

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

    @model_validator(mode="after")
    def validate_api_urls(self) -> Self:
        """Check API routing before starting any model calls."""
        for stage in ("lines", "quantities", "claims"):
            for attempt in getattr(self, stage) or []:
                api = attempt.api
                if api == "decisions" and stage != "lines":
                    raise ValueError("Decisions is only supported for lines")
                if api not in self.api_urls:
                    raise ValueError(f"No connection configured for {api!r}")
        return self


def get_api_key() -> str:
    """Read the API key from LLM_API_KEY, with a setup hint if missing."""
    value = os.getenv("LLM_API_KEY", "").strip()
    if not value:
        raise ValueError("No API key provided. Pass api_key to Parser or set it with " "export LLM_API_KEY='your-key'.")
    return value
