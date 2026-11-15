"""Parser configuration and explicit credential lookup."""

from importlib.resources import files
import os
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import HttpUrl
from pydantic import JsonValue
from pydantic import model_validator

type Api = Literal["responses", "decisions"]


class MissingAPIKeyError(ValueError):
    """No API key was supplied to the parser or set in the environment."""


class RequestSettings(BaseModel):
    """API selection and complete provider parameters for one attempt."""

    model_config = ConfigDict(extra="forbid")

    api: Api
    model: str = Field(min_length=1, pattern=r"\S")
    parameters: dict[str, JsonValue]


class Configuration(BaseModel):
    """Connection and ordered attempts for each parsing stage.

    API URLs map Responses to an API root and Decisions to a full endpoint.
    Each attempt contains complete provider parameters and a required `api`
    selector. Later attempts do not inherit earlier settings. Omitted or null
    stages are unavailable to the parser.
    """

    model_config = ConfigDict(extra="forbid")
    api_urls: dict[Api, HttpUrl]
    lines: list[RequestSettings] | None = Field(default=None, min_length=1)
    quantities: list[RequestSettings] | None = Field(default=None, min_length=1)
    claims: list[RequestSettings] | None = Field(default=None, min_length=1)

    @classmethod
    def default(cls) -> Self:
        """Load a fresh copy of the bundled configuration."""
        return cls.model_validate_json(files(__package__).joinpath("config_default.json").read_bytes())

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
    def validate_api(self) -> Self:
        """Check API routing before starting any model calls."""
        for stage in ("lines", "quantities", "claims"):
            for attempt in getattr(self, stage) or []:
                if attempt.api == "decisions" and stage != "lines":
                    raise ValueError("Decisions is only supported for lines")
                if attempt.api not in self.api_urls:
                    raise ValueError(f"No connection configured for {attempt.api!r}")
        return self


def get_api_key() -> str:
    """Read the API key from LLM_API_KEY, with a setup hint if missing."""
    value = os.getenv("LLM_API_KEY", "").strip()
    if not value:
        raise MissingAPIKeyError(
            "No API key provided. Pass api_key to Parser or set it with "
            "export LLM_API_KEY='your-key'."
        )
    return value
