"""Execution summaries for line annotation calls."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from pydantic import ValidationError
import pytest

from gcn_circular_parser import llm
from gcn_circular_parser.config import RequestSettings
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
        return llm.annotate_lines_responses(
            [Line(id=0, value="Original text")],
            client=llm.Client(url="https://example.invalid/v1", api_key="test"),
            settings=RequestSettings(api="responses", model="test", parameters={}),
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
    assert summary.stage == "lines"
    assert summary.response_id == "response-1"
    assert summary.elapsed_seconds == 2.5
    assert summary.usage == llm.TokenUsage(input=10, output=5, cached_input=2, reasoning=3)
    assert summary.error is None


def test_parse_failure_preserves_usage_and_original_error(call):
    """Invalid structured output still reports its token usage."""
    error = ValueError("Invalid output")
    call.raw.parse.side_effect = error

    with pytest.raises(ValueError) as caught:
        call.invoke()

    assert caught.value is error
    (summary,) = call.summaries
    assert not summary.success
    assert summary.stage == "lines"
    assert summary.usage.input == 10


def test_request_failure_reports_unknown_usage(call):
    """A failed request emits a summary without response metadata."""
    call.sdk.responses.with_raw_response.parse.side_effect = RuntimeError("Request failed")

    with pytest.raises(RuntimeError, match="Request failed"):
        call.invoke()

    (summary,) = call.summaries
    assert not summary.success
    assert summary.stage == "lines"
    assert summary.response_id is None
    assert summary.usage is None
    assert summary.error == llm.ErrorInfo(
        phase=llm.CallPhase.REQUEST,
        type="RuntimeError",
        message="RuntimeError: Request failed",
    )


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
    assert summary.stage == "lines"


def test_processing_failure_records_error_info(call):
    """Post-parse annotation validation identifies its failure phase."""
    call.raw.parse.return_value.output_parsed = llm._LineAnnotations(body=[llm._LineAnnotation(id=1, kind="other")])

    with pytest.raises(llm.ModelOutputError, match="did not annotate every"):
        call.invoke()

    (summary,) = call.summaries
    assert summary.error == llm.ErrorInfo(
        phase=llm.CallPhase.PROCESSING,
        type="ModelOutputError",
        message="ModelOutputError: The line annotation model did not annotate every circular line exactly once",
    )


def test_incomplete_response_reports_failure(call):
    """Incomplete metadata fails before parsing when optional details are absent."""
    call.raw.http_response.json.return_value["status"] = "incomplete"

    with pytest.raises(llm.ModelOutputError, match="incomplete"):
        call.invoke()

    call.raw.parse.assert_not_called()
    (summary,) = call.summaries
    assert not summary.success
    assert summary.stage == "lines"


@pytest.mark.parametrize(
    ("status", "details"),
    [
        ("incomplete", {"incomplete_details": {"reason": "max_output_tokens"}}),
        ("failed", {"error": {"code": "server_error", "message": "Generation failed"}}),
    ],
)
def test_response_failure_precedes_parsing(call, status, details):
    """Provider failure details survive even when the output cannot parse."""
    call.raw.http_response.json.return_value.update(status=status, **details)
    call.raw.parse.side_effect = ValueError("Truncated JSON")

    with pytest.raises(llm.ModelOutputError) as caught:
        call.invoke()

    assert status in str(caught.value)
    assert str(next(iter(details.values()))) in str(caught.value)
    call.raw.parse.assert_not_called()
    (summary,) = call.summaries
    assert summary.error.phase == llm.CallPhase.RESPONSE
    assert str(caught.value) in summary.error.message
    assert summary.usage.input == 10


def test_schema_failure_preserves_cause(call):
    """Schema diagnostics retain the original validation exception."""
    with pytest.raises(ValidationError) as validation:
        llm._LineAnnotations.model_validate({})
    call.raw.parse.side_effect = validation.value

    with pytest.raises(llm.ModelOutputError) as caught:
        call.invoke()

    assert caught.value.__cause__ is validation.value
    (summary,) = call.summaries
    assert f"Caused by ValidationError: {validation.value}" in summary.error.message


def test_refusal_reports_explanation(call):
    """A refusal explains why a completed response has no parsed output."""
    call.raw.parse.return_value.output_parsed = None
    call.raw.http_response.json.return_value.update(
        status="completed",
        output=[
            {"type": "reasoning", "summary": []},
            {"type": "message", "content": [{"type": "refusal", "refusal": "Cannot fulfill this request"}]},
        ],
    )

    with pytest.raises(llm.ModelOutputError, match="Cannot fulfill this request"):
        call.invoke()

    (summary,) = call.summaries
    assert "Cannot fulfill this request" in summary.error.message


@pytest.mark.parametrize("usage", [None, {}, {"input_tokens_details": None}])
def test_missing_usage_counts_remain_unknown(call, usage):
    """Missing usage metadata does not prevent a successful annotation."""
    call.raw.http_response.json.return_value["usage"] = usage

    call.invoke()

    (summary,) = call.summaries
    assert summary.success
    assert summary.usage == (None if usage is None else llm.TokenUsage())
