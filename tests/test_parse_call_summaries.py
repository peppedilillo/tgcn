"""Call summaries emitted during a full parser run."""

from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from _llm_samples import configuration_data
from pydantic import ValidationError
import pytest

from tgcn import __version__
from tgcn import __version_parser__
from tgcn import Circular
from tgcn import Configuration
from tgcn import llm
from tgcn import Parser
from tgcn import TypedCircular


def response(response_id, output):
    """Build a raw SDK response with known usage."""
    raw = MagicMock()
    raw.http_response.json.return_value = {
        "id": response_id,
        "usage": {
            "input_tokens": 10,
            "output_tokens": 5,
            "input_tokens_details": {"cached_tokens": 2},
            "output_tokens_details": {"reasoning_tokens": 3},
        },
    }
    raw.parse.return_value = SimpleNamespace(status="completed", output_parsed=output)
    return raw


@pytest.fixture
def call(monkeypatch):
    """Run all parser stages with only the provider replaced."""
    config = configuration_data()
    config["claims"] = [{"api": "responses", "model": "claim-model", "parameters": {}}]
    parser = Parser(Configuration.model_validate(config), "test")
    circular = Circular(circularId=1, subject="Test", createdOn=1767225600000, submitter="Test", body="Some text.")
    lines = response("line-id", llm._LineAnnotations(body=[llm._LineAnnotation(id=0, kind="other")]))
    quantities = response("quantity-id", llm._Quantities(quantities=[]))
    claims = response("claim-id", llm._Claims(claims=[]))
    sdk = MagicMock()
    sdk.__enter__.return_value = sdk
    request = sdk.responses.with_raw_response.parse
    request.side_effect = [lines, quantities, claims]
    monkeypatch.setattr(llm, "OpenAI", MagicMock(return_value=sdk))
    summaries = []

    def invoke(on_call=summaries.append):
        return parser.parse(circular, on_call=on_call)

    return SimpleNamespace(
        lines=lines,
        quantities=quantities,
        claims=claims,
        request=request,
        summaries=summaries,
        invoke=invoke,
        configuration=parser.configuration,
    )


def test_parse_reports_each_completed_stage(call, monkeypatch):
    """The callback receives one versioned summary per provider response."""
    monkeypatch.setattr(llm, "perf_counter", iter([0, 1, 2, 4, 5, 8]).__next__)
    call.invoke()

    assert [(s.stage, s.response_id, s.elapsed_seconds) for s in call.summaries] == [
        ("lines", "line-id", 1),
        ("quantities", "quantity-id", 2),
        ("claims", "claim-id", 3),
    ]
    for summary in call.summaries:
        assert summary.completed_at.utcoffset() == timedelta(0)
        assert summary.success
        assert summary.version == __version__
        assert summary.version_parser == __version_parser__
        assert summary.usage == llm.TokenUsage(input=10, output=5, cached_input=2, reasoning=3)
        assert summary.error is None


@pytest.mark.parametrize("observe", [False, True], ids=["no-callback", "callback"])
def test_tcircular_retains_failed_and_successful_attempts(call, observe):
    (primary,) = call.configuration.quantities
    primary = primary.model_copy(update={"parameters": {"provider": {"order": ["internal-route"]}}})
    fallback = primary.model_copy(update={"model": "fallback"})
    call.configuration.quantities = [primary, fallback]
    call.request.side_effect = [call.lines, RuntimeError("Request failed"), call.quantities, call.claims]

    tcircular = call.invoke(on_call=call.summaries.append if observe else None)

    assert [(record.stage, record.success) for record in tcircular.info.calls] == [
        ("lines", True),
        ("quantities", False),
        ("quantities", True),
        ("claims", True),
    ]
    assert tcircular.info.calls[1].model == primary.model
    assert tcircular.info.calls[2].model == fallback.model
    if observe:
        assert call.summaries[1].settings.parameters == primary.parameters
        assert "Request failed" in call.summaries[1].error.message
        exported = json.loads(tcircular.to_json())["info"]["calls"]
        for record, summary in zip(exported, call.summaries, strict=True):
            expected = summary.model_dump(mode="json", include={"stage", "success", "completed_at"})
            assert record == {**expected, "model": summary.settings.model}


def test_parse_failure_preserves_usage_and_original_error(call):
    """Invalid structured output still reports its token usage."""
    error = ValueError("Invalid output")
    call.quantities.parse.side_effect = error

    with pytest.raises(ValueError) as caught:
        call.invoke()

    assert caught.value is error
    line, summary = call.summaries
    assert line.success
    assert not summary.success
    assert summary.stage == "quantities"
    assert summary.usage.input == 10


def test_request_failure_reports_unknown_usage(call):
    """A failed request emits a summary without response metadata."""
    call.request.side_effect = [call.lines, call.quantities, RuntimeError("Request failed")]

    with pytest.raises(RuntimeError, match="Request failed"):
        call.invoke()

    assert [s.success for s in call.summaries] == [True, True, False]
    summary = call.summaries[-1]
    assert summary.stage == "claims"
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
        call.lines.parse.return_value.output_parsed = (
            None
            if body is None
            else llm._LineAnnotations(body=[llm._LineAnnotation(id=id, kind="other") for id in body])
        )
    except ValidationError as error:
        call.lines.parse.side_effect = error

    with pytest.raises(llm.ModelOutputError):
        call.invoke()

    (summary,) = call.summaries
    assert not summary.success
    assert summary.stage == "lines"


def test_processing_failure_records_error_info(call):
    """Post-parse annotation validation identifies its failure phase."""
    call.lines.parse.return_value.output_parsed = llm._LineAnnotations(body=[llm._LineAnnotation(id=1, kind="other")])

    with pytest.raises(llm.ModelOutputError, match="did not annotate every"):
        call.invoke()

    (summary,) = call.summaries
    assert summary.error == llm.ErrorInfo(
        phase=llm.CallPhase.PROCESSING,
        type="ModelOutputError",
        message="ModelOutputError: The line annotation model did not annotate every circular line exactly once",
    )


@pytest.mark.parametrize(
    ("status", "details"),
    [
        ("incomplete", {}),
        ("incomplete", {"incomplete_details": {"reason": "max_output_tokens"}}),
        ("failed", {"error": {"code": "server_error", "message": "Generation failed"}}),
    ],
)
def test_response_failure_precedes_parsing(call, status, details):
    """Provider failure details survive even when the output cannot parse."""
    call.claims.http_response.json.return_value.update(status=status, **details)
    call.claims.parse.side_effect = ValueError("Truncated JSON")

    with pytest.raises(llm.ModelOutputError) as caught:
        call.invoke()

    assert status in str(caught.value)
    for detail in details.values():
        assert str(detail) in str(caught.value)
    call.claims.parse.assert_not_called()
    summary = call.summaries[-1]
    assert summary.stage == "claims"
    assert not summary.success
    assert summary.error.phase == llm.CallPhase.RESPONSE
    assert str(caught.value) in summary.error.message
    assert summary.usage.input == 10


def test_schema_failure_preserves_cause(call):
    """Schema diagnostics retain the original validation exception."""
    with pytest.raises(ValidationError) as validation:
        llm._LineAnnotations.model_validate({})
    call.lines.parse.side_effect = validation.value

    with pytest.raises(llm.ModelOutputError) as caught:
        call.invoke()

    assert caught.value.__cause__ is validation.value
    (summary,) = call.summaries
    assert f"Caused by ValidationError: {validation.value}" in summary.error.message


def test_refusal_reports_explanation(call):
    """A refusal explains why a completed response has no parsed output."""
    call.lines.parse.return_value.output_parsed = None
    call.lines.http_response.json.return_value.update(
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
    call.lines.http_response.json.return_value["usage"] = usage

    call.invoke()

    summary = call.summaries[0]
    assert summary.success
    assert summary.usage == (None if usage is None else llm.TokenUsage())
