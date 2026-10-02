"""Synthetic model configuration for offline tests."""

from gcn_circular_parser.llm import Client

CLIENT = Client("https://example.invalid", "test-key")
SETTINGS = {"model": "test-model"}


def configuration_data():
    """Return independent settings for the two parsing stages."""
    return {
        "connection": {"base_url": "https://llm.example/v1"},
        "lines": [{"model": "line-model"}],
        "quantities": [{"model": "quantity-model"}],
    }


def command_args(command, arguments, config_path):
    """Supply configuration to commands that perform model work."""
    if not any(parameter.name == "config_path" for parameter in command.params):
        return arguments
    return ["--config", str(config_path), *arguments]
