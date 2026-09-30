"""Read LLM configuration from the environment when requested."""

import os

LLM_REQUIRED_SETTINGS = ("LLM_API_KEY", "LLM_BASE_URL", "LINES_LLM_MODEL", "QUANTITIES_LLM_MODEL")


def _optional(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _required(name: str) -> str:
    value = _optional(name)
    if value is None:
        raise ValueError(f"Missing LLM configuration: {name}")
    return value


def missing_llm_settings() -> list[str]:
    """Return required setting names that are absent or blank."""
    return [name for name in LLM_REQUIRED_SETTINGS if _optional(name) is None]


def get_api_key() -> str:
    """Return the required API key."""
    return _required("LLM_API_KEY")


def get_base_url() -> str:
    """Return the required API base URL."""
    return _required("LLM_BASE_URL")


def get_lines_model() -> str:
    """Return the required line annotation model."""
    return _required("LINES_LLM_MODEL")


def get_quantities_model() -> str:
    """Return the required quantity extraction model."""
    return _required("QUANTITIES_LLM_MODEL")


def get_repair_model() -> str | None:
    """Return the optional repair model."""
    return _optional("REPAIR_LLM_MODEL")


def get_service_tier() -> str | None:
    """Return the optional service tier."""
    return _optional("LLM_SERVICE_TIER")
