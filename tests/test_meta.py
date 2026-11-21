"""Serialization of model call metadata."""

import json

from _llm_samples import COMPLETED_AT
from pydantic import ValidationError
import pytest

from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import CallPhase
from gcn_circular_parser.llm import ErrorInfo
from gcn_circular_parser.llm import Meta
from gcn_circular_parser.llm import TokenUsage


@pytest.fixture
def meta():
    """Return a call with nested provider parameters and partial usage."""
    return Meta(
        completed_at=COMPLETED_AT,
        stage="lines",
        success=True,
        elapsed_seconds=0.5,
        response_id="response-1",
        url="https://example.invalid/v1",
        settings=RequestSettings(
            api="responses",
            model="test",
            parameters={"provider": {"order": ["example"], "optional": None}},
        ),
        usage=TokenUsage(input=10, output=0),
        version="test",
        version_parser="test",
    )


def test_serializes_nested_settings(meta):
    """Call metadata can be embedded directly in a JSON result envelope."""
    record = json.loads(json.dumps({"meta": [meta.model_dump(mode="json")]}))

    assert record["meta"][0]["settings"] == {
        "api": "responses",
        "model": "test",
        "parameters": {"provider": {"order": ["example"], "optional": None}},
    }


def test_serializes_configured_url(meta):
    """Call metadata uses a neutral URL field for either API."""
    record = json.loads(meta.model_dump_json())

    assert record["url"] == meta.url
    assert "base_url" not in record


def test_serializes_unknown_token_counts_as_null(meta):
    """Unknown counts remain distinct from measured zeros."""
    assert json.loads(meta.model_dump_json())["usage"] == {
        "input": 10,
        "output": 0,
        "cached_input": None,
        "cache_writes": None,
        "reasoning": None,
    }


def test_failed_call_serializes_error_and_missing_response(meta):
    """A request failure retains its error without inventing response data."""
    failed = meta.model_copy(
        update={
            "success": False,
            "response_id": None,
            "usage": None,
            "error": ErrorInfo(phase=CallPhase.REQUEST, type="RuntimeError", message="Request failed"),
        }
    )

    record = failed.model_dump(mode="json")

    assert record["error"] == {"phase": "request", "type": "RuntimeError", "message": "Request failed"}
    assert record["usage"] is None
    assert record["response_id"] is None


@pytest.mark.parametrize("child", ["meta", "usage", "error"])
def test_metadata_fields_are_frozen(meta, child):
    """Metadata retains its protection against field reassignment."""
    error = ErrorInfo(phase=CallPhase.REQUEST, type="RuntimeError", message="Failed")
    instance, field, value = {
        "meta": (meta, "success", False),
        "usage": (meta.usage, "input", 20),
        "error": (error, "message", "Changed"),
    }[child]

    with pytest.raises(ValidationError, match="frozen"):
        setattr(instance, field, value)
