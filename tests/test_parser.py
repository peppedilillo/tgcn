"""Parser construction and fallback attempts."""

from datetime import UTC, datetime
import traceback
from unittest.mock import Mock

import pytest

from gcn_circular_parser import circulars, llm, segmenter
from gcn_circular_parser.config import Configuration
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import AnnotatedLine, Segment


def test_creates_parser_from_configuration_fixture(configuration_json):
    """A parser accepts a loaded configuration and an explicit API key."""
    configuration = Configuration.model_validate_json(configuration_json)

    parser = Parser(configuration=configuration, api_key="made-up-api-key")

    assert parser.configuration is configuration
    assert parser.api_key == "made-up-api-key"


@pytest.mark.parametrize("success", [False, True])
def test_callback_error_stops_attempts(configuration_json, monkeypatch, success):
    """Reporting errors propagate even when a failed model call could retry."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.lines = [{"model": "primary"}, {"model": "fallback"}]
    parser = Parser(configuration, "made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )

    def annotate(circular, *, client, settings, on_call):
        on_call(llm.Meta(success, 0.1, None, client.base_url, settings, None))
        if not success:
            raise llm.ModelOutputError("Invalid annotation")
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    operation = Mock(side_effect=annotate)
    monkeypatch.setattr(circulars, "annotate_lines", operation)
    error = RuntimeError("Could not report call")
    callback = Mock(side_effect=error)

    with pytest.raises(RuntimeError) as caught:
        parser.annotate_lines(circular, on_call=callback)

    assert caught.value is error
    operation.assert_called_once()
    callback.assert_called_once()


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_model_output_error_uses_configured_fallback(configuration_json, monkeypatch, stage):
    """A failed model output is repaired using the next complete settings."""
    configuration = Configuration.model_validate_json(configuration_json)
    # Both saved configurations define quantity fallbacks; exercise them in
    # either stage without depending on particular models or tuning values.
    attempts = configuration.quantities
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    annotate = Mock(return_value=lines)
    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    summaries = []
    result = lines if stage == "lines" else []

    def attempt(*args, client, settings, on_call):
        success = operation.call_count > 1
        on_call(
            llm.Meta(
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                base_url=client.base_url,
                settings=settings,
                usage=None,
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid model output")
        return result

    operation = Mock(side_effect=attempt)
    method_name = "annotate_lines" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(circulars, method_name, operation)

    assert getattr(parser, method_name)(circular, on_call=summaries.append) is result

    assert operation.call_count == 2
    first, repair = operation.call_args_list
    assert first.kwargs["settings"] == attempts[0]
    assert repair.kwargs["settings"] == attempts[1]
    assert first.args[0] is repair.args[0] is circular
    assert (
        first.kwargs["client"]
        == repair.kwargs["client"]
        == llm.Client(
            str(configuration.connection.base_url),
            "made-up-api-key",
        )
    )
    assert [summary.success for summary in summaries] == [False, True]
    if stage == "quantities":
        annotate.assert_called_once()
        assert first.args[1] is repair.args[1]


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_exhausted_attempts_preserve_every_error_in_traceback(configuration_json, monkeypatch, stage):
    """The final failure retains tracebacks from primary and fallback calls."""
    configuration = Configuration.model_validate_json(configuration_json)
    # Three failures exercise chaining through an intermediate fallback too.
    attempts = [{"model": name} for name in ("primary", "fallback", "last-resort")]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    monkeypatch.setattr(
        circulars,
        "annotate_lines",
        Mock(
            return_value=[
                AnnotatedLine(id=0, value=circular.body, kind="other"),
            ]
        ),
    )
    errors = [llm.ModelOutputError(f"Attempt {index} returned invalid output") for index in range(1, 4)]

    def fail(*args, client, settings, on_call):
        on_call(
            llm.Meta(
                success=False,
                elapsed_seconds=0.1,
                response_id=None,
                base_url=client.base_url,
                settings=settings,
                usage=None,
            )
        )
        raise errors[operation.call_count - 1]

    operation = Mock(side_effect=fail)
    method_name = "annotate_lines" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(circulars, method_name, operation)

    with pytest.raises(llm.ModelOutputError) as caught:
        getattr(parser, method_name)(circular)

    assert operation.call_count == len(attempts)
    assert caught.value is errors[-1]
    assert caught.value.__cause__ is errors[1]
    assert caught.value.__cause__.__cause__ is errors[0]
    formatted = "".join(traceback.format_exception(caught.value))
    for error in errors:
        assert f"ModelOutputError: {error}" in formatted
        assert error.__traceback__ is not None


@pytest.mark.parametrize("stage", ["lines", "quantities"])
@pytest.mark.parametrize("successful_attempt", [1, 2], ids=["primary-success", "fallback-success"])
def test_success_stops_remaining_attempts(configuration_json, monkeypatch, stage, successful_attempt):
    """Success returns immediately, leaving later configured attempts unused."""
    configuration = Configuration.model_validate_json(configuration_json)
    attempts = [{"model": name} for name in ("primary", "fallback", "last-resort")]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    monkeypatch.setattr(circulars, "annotate_lines", Mock(return_value=lines))
    result = lines if stage == "lines" else []
    summaries = []

    def attempt(*args, client, settings, on_call):
        if operation.call_count > successful_attempt:
            pytest.fail("No attempt should run after success")
        success = operation.call_count == successful_attempt
        on_call(
            llm.Meta(
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                base_url=client.base_url,
                settings=settings,
                usage=None,
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid model output")
        return result

    operation = Mock(side_effect=attempt)
    method_name = "annotate_lines" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(circulars, method_name, operation)

    assert getattr(parser, method_name)(circular, on_call=summaries.append) is result

    assert operation.call_count == successful_attempt
    assert [call.kwargs["settings"] for call in operation.call_args_list] == attempts[:successful_attempt]
    assert [summary.success for summary in summaries] == [False] * (successful_attempt - 1) + [True]


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_error_before_call_does_not_attempt_repair(configuration_json, monkeypatch, stage):
    """An error without a call summary propagates without using a fallback."""
    configuration = Configuration.model_validate_json(configuration_json)
    attempts = [{"model": "primary"}, {"model": "repair"}]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    monkeypatch.setattr(
        circulars,
        "annotate_lines",
        Mock(
            return_value=[
                AnnotatedLine(id=0, value=circular.body, kind="other"),
            ]
        ),
    )
    error = ValueError("Invalid input before calling the model")
    operation = Mock(side_effect=error)
    method_name = "annotate_lines" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(circulars, method_name, operation)
    on_call = Mock()

    with pytest.raises(ValueError) as caught:
        getattr(parser, method_name)(circular, on_call=on_call)

    assert caught.value is error
    operation.assert_called_once()
    assert operation.call_args.kwargs["settings"] == attempts[0]
    on_call.assert_not_called()


def test_failed_annotation_prevents_quantity_extraction(configuration_json, monkeypatch):
    """Exhausted line attempts stop parsing before quantity extraction."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.lines = [{"model": "primary"}, {"model": "repair"}]
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )

    def fail_annotation(source, *, client, settings, on_call):
        on_call(
            llm.Meta(
                success=False,
                elapsed_seconds=0.1,
                response_id=None,
                base_url=client.base_url,
                settings=settings,
                usage=None,
            )
        )
        raise llm.ModelOutputError("Line annotation failed")

    annotate = Mock(side_effect=fail_annotation)
    extract = Mock()
    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)

    with pytest.raises(llm.ModelOutputError, match="Line annotation failed"):
        parser.extract_quantities(circular)

    assert annotate.call_count == len(configuration.lines)
    extract.assert_not_called()


@pytest.mark.parametrize(
    "segments",
    [
        pytest.param([Segment(id=7, value="Some text.", kind="other")], id="supplied-segments"),
        pytest.param([], id="empty-segments"),
    ],
)
def test_supplied_segments_skip_annotation_and_segmentation(configuration_json, monkeypatch, segments):
    """Supplied segments need no annotation configuration, even when empty."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.lines = None
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    annotate = Mock(side_effect=AssertionError("Annotation must be skipped"))
    segment = Mock(side_effect=AssertionError("Segmentation must be skipped"))
    extract = Mock(return_value=[])
    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(segmenter, "segment_lines", segment)
    monkeypatch.setattr(circulars, "extract_quantities", extract)

    assert parser.extract_quantities(circular, segments=segments) is extract.return_value

    annotate.assert_not_called()
    segment.assert_not_called()
    extract.assert_called_once()
    assert extract.call_args.args[0] is circular
    assert extract.call_args.args[1] is segments


@pytest.mark.parametrize(
    "method_name, missing_stage, kwargs, message",
    [
        pytest.param("annotate_lines", "lines", {}, "Line annotation is not configured", id="annotation-needs-lines"),
        pytest.param(
            "extract_quantities",
            "lines",
            {},
            "Line annotation is not configured",
            id="automatic-extraction-needs-lines",
        ),
        pytest.param(
            "extract_quantities",
            "quantities",
            {},
            "Quantity extraction is not configured",
            id="automatic-extraction-needs-quantities-before-annotation",
        ),
        pytest.param(
            "extract_quantities",
            "quantities",
            {"segments": []},
            "Quantity extraction is not configured",
            id="supplied-segments-need-quantities",
        ),
    ],
)
def test_missing_stage_fails_before_any_calls(
    configuration_json,
    monkeypatch,
    method_name,
    missing_stage,
    kwargs,
    message,
):
    """Unsupported operations fail before model work or callbacks begin."""
    data = Configuration.model_validate_json(configuration_json).model_dump(mode="json")
    del data[missing_stage]
    parser = Parser(configuration=Configuration.model_validate(data), api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    annotate = Mock(side_effect=AssertionError("No annotation should start"))
    extract = Mock(side_effect=AssertionError("No extraction should start"))
    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    on_call = Mock()

    with pytest.raises(ValueError, match=message):
        getattr(parser, method_name)(circular, on_call=on_call, **kwargs)

    annotate.assert_not_called()
    extract.assert_not_called()
    on_call.assert_not_called()


def test_annotation_does_not_require_quantity_configuration(configuration_json, monkeypatch):
    """An annotation-only configuration supports line annotation."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.quantities = None
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    annotate = Mock(return_value=lines)
    monkeypatch.setattr(circulars, "annotate_lines", annotate)

    assert parser.annotate_lines(circular) is lines
    annotate.assert_called_once()
