"""Diagnostic messages for model call failures."""

import pytest

from gcn_circular_parser.llm import _error_message
from gcn_circular_parser.llm import ModelOutputError


@pytest.mark.parametrize(
    ("error", "expected"),
    [(ValueError("Invalid output"), "ValueError: Invalid output"), (TimeoutError(), "TimeoutError")],
)
def test_exception_message(error, expected):
    """An exception is identified even when its message is empty."""
    assert _error_message(error) == expected


def test_explicit_causes():
    """Wrapped failures retain every explicit cause and multiline details."""
    error = ModelOutputError("Invalid schema")
    error.__cause__ = ValueError("quantity.value\nField required")
    error.__cause__.__cause__ = TypeError("Expected a number")

    assert _error_message(error) == (
        "ModelOutputError: Invalid schema\n"
        "Caused by ValueError: quantity.value\nField required\n"
        "Caused by TypeError: Expected a number"
    )


def test_implicit_context_is_omitted():
    """Only explicitly chained causes are included in the diagnostic."""
    error = ValueError("Invalid output")
    error.__context__ = RuntimeError("Earlier failure")

    assert _error_message(error) == "ValueError: Invalid output"


def test_cyclic_causes():
    """A cycle in the cause chain does not repeat exceptions indefinitely."""
    error = ValueError("Invalid output")
    cause = RuntimeError("Request failed")
    error.__cause__ = cause
    cause.__cause__ = error

    assert _error_message(error) == "ValueError: Invalid output\nCaused by RuntimeError: Request failed"
