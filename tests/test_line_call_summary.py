"""Execution summaries for line annotation calls."""

from pydantic import ValidationError
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gcn_circular_parser import llm
from gcn_circular_parser.segmenter import Line


@pytest.fixture
def call(monkeypatch):
    """Provide a raw response without making network requests."""
    raw = MagicMock()
    raw.http_response.json.return_value = {
        "id": "response-1",
        "usage": {
            "input_tokens": 10,
            "output_tokens": 5,
            "input_tokens_details": {"cached_tokens": 2},
            "output_tokens_details": {"reasoning_tokens": 3},
        },
    }
    raw.parse.return_value = SimpleNamespace(
        status="completed",
        output_parsed=llm._LineAnnotations(
            body=[
                llm._LineAnnotation(id=0, kind="other"),
            ]
        ),
    )
    sdk = MagicMock()
    sdk.__enter__.return_value = sdk
    sdk.responses.with_raw_response.parse.return_value = raw
    monkeypatch.setattr(llm, "OpenAI", MagicMock(return_value=sdk))
    summaries = []

    def invoke():
        return llm.annotate_lines(
            [Line(id=0, value="Original text")],
            client=llm.Client(base_url="https://example.invalid", api_key="test"),
            settings=llm.RequestSettings("test", "", None, None, None, None),
            on_call=summaries.append,
        )

    return SimpleNamespace(raw=raw, sdk=sdk, summaries=summaries, invoke=invoke)


def test_success_records_usage_and_elapsed_time(call, monkeypatch):
    """A successful call reports usage and time through validation."""
    times = iter([10.0, 12.5])
    monkeypatch.setattr(llm, "perf_counter", lambda: next(times))

    result = call.invoke()

    assert result[0].value == "Original text"
    (summary,) = call.summaries
    assert summary.success
    assert summary.response_id == "response-1"
    assert summary.elapsed_seconds == 2.5
    assert summary.usage == llm.TokenUsage(input=10, output=5, cached_input=2, reasoning=3)


def test_parse_failure_preserves_usage_and_original_error(call):
    """Invalid structured output still reports its token usage."""
    error = ValueError("Invalid output")
    call.raw.parse.side_effect = error

    with pytest.raises(ValueError) as caught:
        call.invoke()

    assert caught.value is error
    (summary,) = call.summaries
    assert not summary.success
    assert summary.usage.input == 10


def test_request_failure_reports_unknown_usage(call):
    """A failed request emits a summary without response metadata."""
    call.sdk.responses.with_raw_response.parse.side_effect = RuntimeError("Request failed")

    with pytest.raises(RuntimeError, match="Request failed"):
        call.invoke()

    (summary,) = call.summaries
    assert not summary.success
    assert summary.response_id is None
    assert summary.usage is None


@pytest.mark.parametrize("body", [None, [], [0, 0], [1]])
def test_invalid_annotations_report_failure(call, body):
    """Absent, missing, duplicate, or unexpected annotations fail validation."""
    try:
        call.raw.parse.return_value.output_parsed = (
            None
            if body is None
            else llm._LineAnnotations(body=[llm._LineAnnotation(id=id, kind="other") for id in body])
        )
    except ValidationError as error:
        call.raw.parse.side_effect = error

    with pytest.raises(llm.ModelOutputError):
        call.invoke()

    (summary,) = call.summaries
    assert not summary.success


def test_incomplete_response_reports_failure(call):
    """An incomplete response fails even with usable parsed annotations."""
    call.raw.parse.return_value.status = "incomplete"

    with pytest.raises(llm.ModelOutputError, match="incomplete"):
        call.invoke()

    (summary,) = call.summaries
    assert not summary.success


@pytest.mark.parametrize("usage", [None, {}, {"input_tokens_details": None}])
def test_missing_usage_counts_remain_unknown(call, usage):
    """Missing usage metadata does not prevent a successful annotation."""
    call.raw.http_response.json.return_value["usage"] = usage

    call.invoke()

    (summary,) = call.summaries
    assert summary.success
    assert summary.usage == (None if usage is None else llm.TokenUsage())
