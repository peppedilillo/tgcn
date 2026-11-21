"""Synthetic model configuration for offline tests."""

from datetime import UTC, datetime

from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import Client

COMPLETED_AT = datetime(2026, 1, 1, tzinfo=UTC)
CLIENT = Client("https://example.invalid/v1", "test-key")
SETTINGS = RequestSettings(api="responses", model="test-model", parameters={})


def configuration_data():
    """Return independent settings for the two parsing stages."""
    return {
        "api_urls": {"responses": "https://llm.example/v1"},
        "lines": [{"api": "responses", "model": "line-model", "parameters": {}}],
        "quantities": [{"api": "responses", "model": "quantity-model", "parameters": {}}],
    }


def command_args(command, arguments, config_path):
    """Supply configuration to commands that perform model work."""
    if not any(parameter.name == "config_path" for parameter in command.params):
        return arguments
    return ["--config", str(config_path), *arguments]
