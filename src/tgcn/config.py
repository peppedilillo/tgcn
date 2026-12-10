"""Parser configuration and credentials."""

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

from ._repr import Pretty

type Api = Literal["responses", "decisions"]
"""APIs supported by the parser."""


class MissingAPIKeyError(ValueError):
    """No API key was supplied to the parser or set in the environment."""


class RequestSettings(Pretty, BaseModel):
    """Settings for one attempt to call a model."""

    model_config = ConfigDict(extra="forbid")

    api: Api
    """API to use for this attempt."""

    model: str = Field(min_length=1, pattern=r"\S")
    """Model identifier accepted by the provider."""

    parameters: dict[str, JsonValue]
    """Extra request parameters for the provider."""


class Configuration(Pretty, BaseModel):
    """Provider connections and model settings for parsing circulars.

    The parser tries each stage's settings in order. Use `None` for an
    unconfigured stage.
    """

    model_config = ConfigDict(extra="forbid")

    api_urls: dict[Api, HttpUrl]
    """Provider URLs keyed by API. Use the API root for Responses and the full
    endpoint URL for Decisions.
    """

    lines: list[RequestSettings] | None = Field(default=None, min_length=1)
    """Attempts for annotating the circular's body lines."""

    quantities: list[RequestSettings] | None = Field(default=None, min_length=1)
    """Attempts for extracting quantities."""

    claims: list[RequestSettings] | None = Field(default=None, min_length=1)
    """Attempts for extracting claims."""

    @classmethod
    def default(cls) -> Self:
        """Load the default configuration.

        The defaults were tuned for high precision and recall and use models
        that can be expensive to run.

        Returns:
            A fresh configuration instance.
        """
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
            pydantic.ValidationError: The file contains malformed JSON or
                invalid settings.
        """

        return cls.model_validate_json(Path(path).read_bytes())

    @model_validator(mode="after")
    def _validate_api(self) -> Self:
        """Check the API and provider URL for each configured attempt."""
        for stage in ("lines", "quantities", "claims"):
            for attempt in getattr(self, stage) or []:
                if attempt.api == "decisions" and stage != "lines":
                    raise ValueError("Decisions is only supported for lines")
                if attempt.api not in self.api_urls:
                    raise ValueError(f"No connection configured for {attempt.api!r}")
        return self


def get_api_key() -> str:
    """Read the API key from `LLM_API_KEY`.

    Returns:
        The API key with surrounding whitespace removed.

    Raises:
        MissingAPIKeyError: `LLM_API_KEY` is unset or blank.
    """
    value = os.getenv("LLM_API_KEY", "").strip()
    if not value:
        raise MissingAPIKeyError(
            "No API key provided. Pass api_key to Parser or set it with " "export LLM_API_KEY='your-key'."
        )
    return value
