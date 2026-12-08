"""Parser construction and fallback attempts."""

from datetime import datetime
from datetime import timedelta
from datetime import UTC
from decimal import Decimal
import json
import traceback
from types import SimpleNamespace
from unittest.mock import Mock

from _llm_samples import COMPLETED_AT
from _llm_samples import configuration_data
from _reported_samples import event_time
from _reported_samples import magnitude
import pytest

from tgcn import __version__
from tgcn import __version_parser__
from tgcn import circulars
from tgcn import claims
from tgcn import llm
from tgcn import normalized
from tgcn import parser as parser_module
from tgcn import reported
from tgcn import TypedCircular
from tgcn.config import Configuration
from tgcn.config import RequestSettings
from tgcn.instruments import Instrument
from tgcn.parser import Parser
from tgcn.segmenter import AnnotatedLine
from tgcn.segmenter import Segment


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
    configuration.lines = [
        RequestSettings(api="responses", model=name, parameters={}) for name in ("primary", "fallback")
    ]
    parser = Parser(configuration, "made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )

    def annotate(circular, *, client, settings, on_call):
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage="lines",
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid annotation")
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    operation = Mock(side_effect=annotate)
    monkeypatch.setattr(parser_module, "annotate_lines_responses", operation)
    error = RuntimeError("Could not report call")
    callback = Mock(side_effect=error)

    with pytest.raises(RuntimeError) as caught:
        parser._annotate_lines(circular, on_call=callback)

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
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    annotate = Mock(return_value=lines)
    monkeypatch.setattr(parser_module, "annotate_lines_responses", annotate)
    summaries = []
    result = lines if stage == "lines" else []

    def attempt(*args, client, settings, on_call):
        success = operation.call_count > 1
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage=stage,
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid model output")
        return result

    operation = Mock(side_effect=attempt)
    method_name = "_annotate_lines" if stage == "lines" else "_extract_quantities"
    operation_name = "annotate_lines_responses" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(parser_module, operation_name, operation)

    assert getattr(parser, method_name)(circular, on_call=summaries.append) is result

    assert operation.call_count == 2
    first, repair = operation.call_args_list
    assert first.kwargs["settings"] is attempts[0]
    assert repair.kwargs["settings"] is attempts[1]
    assert first.args[0] is repair.args[0] is circular
    assert (
        first.kwargs["client"]
        == repair.kwargs["client"]
        == llm.Client(
            str(configuration.api_urls["responses"]),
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
    attempts = [
        RequestSettings(api="responses", model=name, parameters={}) for name in ("primary", "fallback", "last-resort")
    ]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    monkeypatch.setattr(
        parser_module,
        "annotate_lines_responses",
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
                completed_at=COMPLETED_AT,
                stage=stage,
                success=False,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        raise errors[operation.call_count - 1]

    operation = Mock(side_effect=fail)
    method_name = "_annotate_lines" if stage == "lines" else "_extract_quantities"
    operation_name = "annotate_lines_responses" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(parser_module, operation_name, operation)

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
    attempts = [
        RequestSettings(api="responses", model=name, parameters={}) for name in ("primary", "fallback", "last-resort")
    ]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    monkeypatch.setattr(parser_module, "annotate_lines_responses", Mock(return_value=lines))
    result = lines if stage == "lines" else []
    summaries = []

    def attempt(*args, client, settings, on_call):
        if operation.call_count > successful_attempt:
            pytest.fail("No attempt should run after success")
        success = operation.call_count == successful_attempt
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage=stage,
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid model output")
        return result

    operation = Mock(side_effect=attempt)
    method_name = "_annotate_lines" if stage == "lines" else "_extract_quantities"
    operation_name = "annotate_lines_responses" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(parser_module, operation_name, operation)

    assert getattr(parser, method_name)(circular, on_call=summaries.append) is result

    assert operation.call_count == successful_attempt
    assert [call.kwargs["settings"] for call in operation.call_args_list] == [
        attempt for attempt in attempts[:successful_attempt]
    ]
    assert [summary.success for summary in summaries] == [False] * (successful_attempt - 1) + [True]


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_error_before_call_does_not_attempt_repair(configuration_json, monkeypatch, stage):
    """An error without a call summary propagates without using a fallback."""
    configuration = Configuration.model_validate_json(configuration_json)
    attempts = [RequestSettings(api="responses", model=name, parameters={}) for name in ("primary", "repair")]
    setattr(configuration, stage, attempts)
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    monkeypatch.setattr(
        parser_module,
        "annotate_lines_responses",
        Mock(
            return_value=[
                AnnotatedLine(id=0, value=circular.body, kind="other"),
            ]
        ),
    )
    error = ValueError("Invalid input before calling the model")
    operation = Mock(side_effect=error)
    method_name = "_annotate_lines" if stage == "lines" else "_extract_quantities"
    operation_name = "annotate_lines_responses" if stage == "lines" else "extract_quantities"
    monkeypatch.setattr(parser_module, operation_name, operation)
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
    configuration.lines = [
        RequestSettings(api="responses", model=name, parameters={}) for name in ("primary", "repair")
    ]
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )

    def fail_annotation(source, *, client, settings, on_call):
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage="lines",
                success=False,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        raise llm.ModelOutputError("Line annotation failed")

    annotate = Mock(side_effect=fail_annotation)
    extract = Mock()
    monkeypatch.setattr(parser_module, "annotate_lines_responses", annotate)
    monkeypatch.setattr(parser_module, "extract_quantities", extract)

    with pytest.raises(llm.ModelOutputError, match="Line annotation failed"):
        parser._extract_quantities(circular)

    assert annotate.call_count == len(configuration.lines)
    extract.assert_not_called()


@pytest.mark.parametrize(
    "segments",
    [
        pytest.param([Segment(reference=(0, 0), id=7, value="Some text.", kind="other")], id="supplied-segments"),
        pytest.param([], id="empty-segments"),
    ],
)
def test_supplied_segments_skip_annotation_and_segmentation(configuration_json, monkeypatch, segments):
    """Supplied segments need no annotation configuration, even when empty."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.lines = None
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    annotate = Mock(side_effect=AssertionError("Annotation must be skipped"))
    segment = Mock(side_effect=AssertionError("Segmentation must be skipped"))
    extract = Mock(return_value=[])
    monkeypatch.setattr(parser_module, "annotate_lines_responses", annotate)
    monkeypatch.setattr(parser_module, "segment_lines", segment)
    monkeypatch.setattr(parser_module, "extract_quantities", extract)

    assert parser._extract_quantities(circular, segments=segments) is extract.return_value

    annotate.assert_not_called()
    segment.assert_not_called()
    extract.assert_called_once()
    assert extract.call_args.args[0] is circular
    assert extract.call_args.args[1] is segments


@pytest.mark.parametrize(
    "method_name, missing_stage, kwargs, message",
    [
        pytest.param("_annotate_lines", "lines", {}, "Line annotation is not configured", id="annotation-needs-lines"),
        pytest.param(
            "_extract_quantities",
            "lines",
            {},
            "Line annotation is not configured",
            id="automatic-extraction-needs-lines",
        ),
        pytest.param(
            "_extract_quantities",
            "quantities",
            {},
            "Quantity extraction is not configured",
            id="automatic-extraction-needs-quantities-before-annotation",
        ),
        pytest.param(
            "_extract_quantities",
            "quantities",
            {"segments": []},
            "Quantity extraction is not configured",
            id="supplied-segments-need-quantities",
        ),
        pytest.param(
            "_extract_claims",
            "claims",
            {},
            "Claims extraction is not configured",
            id="claims-required-before-earlier-stages",
        ),
        pytest.param(
            "_extract_claims",
            "claims",
            {"segments": [], "quantities": []},
            "Claims extraction is not configured",
            id="supplied-inputs-need-claims",
        ),
        pytest.param(
            "_extract_claims",
            "quantities",
            {},
            "Quantity extraction is not configured",
            id="claims-need-quantities-before-annotation",
        ),
        pytest.param(
            "_extract_claims",
            "quantities",
            {"segments": []},
            "Quantity extraction is not configured",
            id="claims-with-segments-need-quantities",
        ),
        pytest.param(
            "_extract_claims",
            "lines",
            {},
            "Line annotation is not configured",
            id="claims-need-lines-for-missing-segments",
        ),
        pytest.param(
            "_extract_claims",
            "lines",
            {"quantities": []},
            "Line annotation is not configured",
            id="claims-with-quantities-still-need-lines",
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
    data["claims"] = [{"api": "responses", "model": "claim-model", "parameters": {}}]
    del data[missing_stage]
    parser = Parser(configuration=Configuration.model_validate(data), api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    annotate = Mock(side_effect=AssertionError("No annotation should start"))
    extract = Mock(side_effect=AssertionError("No extraction should start"))
    extract_claims = Mock(side_effect=AssertionError("No claims extraction should start"))
    segment = Mock(side_effect=AssertionError("No segmentation should start"))
    monkeypatch.setattr(parser_module, "annotate_lines_responses", annotate)
    monkeypatch.setattr(parser_module, "extract_quantities", extract)
    monkeypatch.setattr(parser_module, "extract_claims", extract_claims)
    monkeypatch.setattr(parser_module, "segment_lines", segment)
    on_call = Mock()

    with pytest.raises(ValueError, match=message):
        getattr(parser, method_name)(circular, on_call=on_call, **kwargs)

    annotate.assert_not_called()
    extract.assert_not_called()
    extract_claims.assert_not_called()
    segment.assert_not_called()
    on_call.assert_not_called()


@pytest.fixture
def claims_pipeline(monkeypatch):
    """Provide independent stage mocks and representative intermediate inputs."""
    data = configuration_data() | {
        "claims": [
            {"api": "responses", "model": "claim-model", "parameters": {}},
            {"api": "responses", "model": "fallback", "parameters": {}},
        ]
    }
    parser = Parser(Configuration.model_validate(data), "made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Magnitude 20.1.",
    )
    stages = SimpleNamespace(
        annotate=Mock(return_value=[AnnotatedLine(id=0, value=circular.body, kind="other")]),
        segment=Mock(
            return_value=[Segment(reference=(0, len(circular.body)), id=0, value=circular.body, kind="other")]
        ),
        quantities=Mock(return_value=[magnitude(0)]),
        claims=Mock(return_value=[]),
    )
    monkeypatch.setattr(parser_module, "annotate_lines_responses", stages.annotate)
    monkeypatch.setattr(parser_module, "segment_lines", stages.segment)
    monkeypatch.setattr(parser_module, "extract_quantities", stages.quantities)
    monkeypatch.setattr(parser_module, "extract_claims", stages.claims)
    return parser, circular, stages


@pytest.mark.parametrize("empty", [False, True], ids=["supplied-segments", "empty-segments"])
def test_claims_supplied_segments_bypass_annotation_and_segmentation(claims_pipeline, empty):
    """Supplied segments work without annotation configuration, including []."""
    parser, circular, stages = claims_pipeline
    parser.configuration.lines = None
    segments = [] if empty else stages.segment.return_value

    assert parser._extract_claims(circular, segments=segments) is stages.claims.return_value

    stages.annotate.assert_not_called()
    stages.segment.assert_not_called()
    stages.quantities.assert_called_once()
    assert stages.quantities.call_args.args[1] is segments
    assert stages.claims.call_args.args[1] is segments


@pytest.mark.parametrize("empty", [False, True], ids=["supplied-quantities", "empty-quantities"])
def test_claims_supplied_quantities_bypass_quantity_extraction(claims_pipeline, empty):
    """Supplied quantities work without their stage configuration, including []."""
    parser, circular, stages = claims_pipeline
    parser.configuration.quantities = None
    quantities = [] if empty else stages.quantities.return_value

    assert (
        parser._extract_claims(circular, segments=stages.segment.return_value, quantities=quantities)
        is stages.claims.return_value
    )

    stages.quantities.assert_not_called()
    assert stages.claims.call_args.args[2] is quantities


def test_claims_supplied_quantities_still_compute_missing_segments(claims_pipeline):
    """Quantity input bypasses its own stage while missing segments are built."""
    parser, circular, stages = claims_pipeline
    parser.configuration.quantities = None
    quantities = stages.quantities.return_value

    parser._extract_claims(circular, quantities=quantities)

    stages.annotate.assert_called_once()
    stages.segment.assert_called_once_with(circular.body, stages.annotate.return_value)
    stages.quantities.assert_not_called()
    assert stages.claims.call_args.args[1] is stages.segment.return_value
    assert stages.claims.call_args.args[2] is quantities


@pytest.mark.parametrize(
    "supply_segments, supply_quantities",
    [
        pytest.param(False, False, id="compute-both"),
        pytest.param(True, False, id="compute-quantities"),
        pytest.param(False, True, id="compute-segments"),
    ],
)
def test_claim_retries_reuse_inputs_computed_once(claims_pipeline, supply_segments, supply_quantities):
    """A claims retry reuses inputs without repeating required earlier stages."""
    parser, circular, stages = claims_pipeline
    segments = stages.segment.return_value
    quantities = stages.quantities.return_value
    kwargs = {}
    if supply_segments:
        kwargs["segments"] = segments
    if supply_quantities:
        kwargs["quantities"] = quantities

    def attempt(*args, client, settings, on_call):
        success = stages.claims.call_count == 2
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage="claims",
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise llm.ModelOutputError("Invalid claims output")
        return stages.claims.return_value

    stages.claims.side_effect = attempt

    assert parser._extract_claims(circular, **kwargs) is stages.claims.return_value

    assert stages.annotate.call_count == stages.segment.call_count == int(not supply_segments)
    assert stages.quantities.call_count == int(not supply_quantities)
    if not supply_segments:
        stages.segment.assert_called_once_with(circular.body, stages.annotate.return_value)
    if not supply_quantities:
        assert stages.quantities.call_args.args[1] is segments
    assert stages.claims.call_count == 2
    first, retry = stages.claims.call_args_list
    assert first.args[0] is retry.args[0] is circular
    assert first.args[1] is retry.args[1] is segments
    assert first.args[2] is retry.args[2] is quantities


@pytest.mark.parametrize("supply_segments", [False, True], ids=["compute-segments", "supplied-segments"])
@pytest.mark.parametrize("supply_quantities", [False, True], ids=["compute-quantities", "supplied-quantities"])
def test_claim_callbacks_cover_executed_stages_and_retries(claims_pipeline, supply_segments, supply_quantities):
    """Callbacks receive each executed model stage and both claims attempts."""
    parser, circular, stages = claims_pipeline
    summaries = []
    expected = []

    def report(operation):
        def invoke(*args, client, settings, on_call):
            success = operation is not stages.claims or operation.call_count == 2
            summary = llm.Meta(
                completed_at=COMPLETED_AT,
                stage=(
                    "lines"
                    if operation is stages.annotate
                    else "quantities" if operation is stages.quantities else "claims"
                ),
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=client.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
            expected.append(summary)
            on_call(summary)
            if not success:
                raise llm.ModelOutputError("Invalid claims output")
            return operation.return_value

        return invoke

    for operation in (stages.annotate, stages.quantities, stages.claims):
        operation.side_effect = report(operation)
    kwargs = {}
    if supply_segments:
        kwargs["segments"] = stages.segment.return_value
    if supply_quantities:
        kwargs["quantities"] = stages.quantities.return_value

    parser._extract_claims(circular, on_call=summaries.append, **kwargs)

    assert stages.annotate.call_count == int(not supply_segments)
    assert stages.quantities.call_count == int(not supply_quantities)
    assert stages.claims.call_count == 2
    assert len(summaries) == 2 + int(not supply_segments) + int(not supply_quantities)
    assert all(actual is emitted for actual, emitted in zip(summaries, expected, strict=True))
    assert [summary.success for summary in summaries] == [True] * (len(summaries) - 2) + [False, True]


def test_annotation_does_not_require_quantity_configuration(configuration_json, monkeypatch):
    """An annotation-only configuration supports line annotation."""
    configuration = Configuration.model_validate_json(configuration_json)
    configuration.quantities = None
    parser = Parser(configuration=configuration, api_key="made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="Some text.",
    )
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    annotate = Mock(return_value=lines)
    monkeypatch.setattr(parser_module, "annotate_lines_responses", annotate)

    assert parser._annotate_lines(circular) is lines
    annotate.assert_called_once()


def test_parse_stamps_product_versions(claims_pipeline):
    parser, circular, _ = claims_pipeline
    product = json.loads(parser.parse(circular).to_json())

    assert product["info"]["circularId"] == circular.circularId
    assert product["info"]["version"] == __version__
    assert product["info"]["version_parser"] == __version_parser__


def test_parse_assigns_a_fresh_uuid4(claims_pipeline):
    """Parsing the same circular twice creates typed circulars with distinct IDs."""
    parser, circular, _ = claims_pipeline

    first = parser.parse(circular).info.id
    second = parser.parse(circular).info.id

    assert first.version == second.version == 4
    assert first != second


def test_parse_records_completion_after_normalization(claims_pipeline, monkeypatch):
    """The completion timestamp includes the time spent normalizing claims."""
    parser, circular, _ = claims_pipeline
    clock = Mock()
    clock.now.return_value = COMPLETED_AT - timedelta(seconds=1)
    normalize_claims = normalized.normalize_claims

    def finish_normalization(*args, **kwargs):
        result = normalize_claims(*args, **kwargs)
        clock.now.return_value = COMPLETED_AT
        return result

    monkeypatch.setattr(parser_module, "datetime", clock)
    monkeypatch.setattr(normalized, "normalize_claims", finish_normalization)

    tcircular = parser.parse(circular)

    assert tcircular.info.completed_at == COMPLETED_AT
    clock.now.assert_called_once_with(UTC)


@pytest.mark.parametrize("version", [0, 2, None])
def test_parse_preserves_circular_version(claims_pipeline, version):
    """A typed circular's provenance retains the source circular's revision when supplied."""
    parser, circular, _ = claims_pipeline
    circular = circular.model_copy(update={"version": version})

    assert parser.parse(circular).info.circular_version == version


def test_parse_leaves_missing_circular_version_unknown(claims_pipeline):
    """A circular without a revision produces no inferred version."""
    parser, circular, _ = claims_pipeline

    assert parser.parse(circular).info.circular_version is None


def test_parse_records_event_id(claims_pipeline):
    """A typed circular's provenance names the event the source circular is about."""
    parser, circular, _ = claims_pipeline
    circular = circular.model_copy(update={"eventId": "GRB 260101A"})

    assert parser.parse(circular).info.eventId == "GRB 260101A"


def test_parse_leaves_missing_event_id_unknown(claims_pipeline):
    """A circular without an event ID produces no event ID."""
    parser, circular, _ = claims_pipeline

    assert parser.parse(circular).info.eventId is None


def test_parse_runs_pipeline_and_normalizes_measurements(claims_pipeline):
    """Parsing runs each stage and returns normalized upper limits."""
    parser, circular, stages = claims_pipeline
    quantity = magnitude(0, is_upper_limit=True)
    stages.quantities.return_value = [quantity]
    stages.claims.return_value = [
        claims.Claim[reported.Quantity](subject=claims.Subject(id="s.burst"), propositions=[], quantities=[quantity])
    ]
    tcircular = parser.parse(circular)
    assert isinstance(tcircular, TypedCircular)
    (result,) = tcircular.claims
    assert tcircular.view().subject("s.burst").magnitudes == list(result.quantities)

    for operation in (stages.annotate, stages.segment, stages.quantities, stages.claims):
        operation.assert_called_once()
    assert isinstance(result, claims.Claim[normalized.Quantity])
    assert isinstance(result.quantities[0], normalized.UpperLimit)
    assert result.quantities[0] == normalized.normalize(quantity, segments=stages.segment.return_value)
    assert result.quantities[0].references == ((0, len(circular.body)),)
    assert stages.claims.return_value[0].quantities[0] is quantity


def test_parse_rejects_quantity_provenance_missing_from_segments(claims_pipeline):
    parser, circular, stages = claims_pipeline
    quantity = magnitude(99)
    stages.quantities.return_value = [quantity]
    stages.claims.return_value = [
        claims.Claim[reported.Quantity](subject=claims.Subject(id="s.burst"), propositions=[], quantities=[quantity])
    ]

    with pytest.raises(ValueError, match="unknown segment IDs: \\[99\\]"):
        parser.parse(circular)


def test_parse_omits_tables_and_prunes_claims(monkeypatch):
    """The full pipeline filters extraction input and output, preserving summaries."""
    configuration = Configuration.model_validate(
        configuration_data() | {"claims": [{"api": "responses", "model": "claims", "parameters": {}}]}
    )
    parser = Parser(configuration, "made-up-api-key")
    circular = circulars.Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="See GCN 123.",
    )
    table = Segment(reference=(0, 0), id=3, value="\n".join(["row"] * 26), kind="table")
    prose = Segment(reference=(0, 0), id=7, value="See GCN 123.", kind="other")
    pruned = claims.Claim[str](subject=claims.Subject(id="s.pruned"), propositions=[], quantities=[])
    root = claims.Claim[str](subject=claims.Subject(id="s.root", citations=[123]), propositions=[], quantities=[])
    monkeypatch.setattr(parser_module, "annotate_lines_responses", lambda *args, **kwargs: [])
    monkeypatch.setattr(parser_module, "segment_lines", lambda body, lines: [table, prose])
    summaries = []

    def extract_quantities(segments, *, settings, on_call, **kwargs):
        assert segments == [prose]
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage="quantities",
                success=True,
                elapsed_seconds=0.1,
                response_id=None,
                url="https://example.invalid",
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        return []

    def call_responses(*, process_output, settings, on_call, **kwargs):
        result = process_output(llm._Claims(claims=[pruned, root]))
        on_call(
            llm.Meta(
                completed_at=COMPLETED_AT,
                stage="claims",
                success=True,
                elapsed_seconds=0.1,
                response_id=None,
                url="https://example.invalid",
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        return result

    monkeypatch.setattr(llm, "extract_quantities", extract_quantities)
    monkeypatch.setattr(llm, "_call_responses", call_responses)

    tcircular = parser.parse(circular, on_call=summaries.append)

    assert [claim.subject.id for claim in tcircular.claims] == ["s.root"]
    assert [summary.success for summary in summaries] == [True, True]


def test_parse_preserves_claims_without_measurements(claims_pipeline):
    """Classification-only claims retain their subject, aliases, and propositions."""
    parser, circular, stages = claims_pipeline
    original = claims.Claim[reported.Quantity](
        subject=claims.Subject(id="s.star", aliases=["Catalog star"], citations=[12345]),
        propositions=[claims.Proposition(statement=claims.Classification(name=claims.SciClass.STAR))],
    )
    stages.claims.return_value = [original]

    (result,) = parser.parse(circular).claims

    assert result.subject == original.subject
    assert result.subject.aliases == original.subject.aliases
    assert result.subject.citations == original.subject.citations
    assert result.propositions == original.propositions
    assert result.quantities == ()


def test_parse_resolves_year_using_publication_date(claims_pipeline):
    """A two-digit year is resolved relative to the circular's UTC year."""
    parser, circular, stages = claims_pipeline
    quantity = event_time(0)
    quantity.value.date.year.text = "26"
    stages.claims.return_value = [
        claims.Claim[reported.Quantity](subject=claims.Subject(id="s.burst"), propositions=[], quantities=[quantity])
    ]

    (result,) = parser.parse(circular).claims

    assert isinstance(result.quantities[0], normalized.DetectionTime)
    assert result.quantities[0].value.year == 2026
    assert result.quantities[0].value.timezone == UTC


def test_parse_propagates_normalization_diagnostic(claims_pipeline):
    """Unusable quantities are not silently dropped from parsed claims."""
    parser, circular, stages = claims_pipeline
    quantity = event_time(0)
    quantity.value.date.year.text = "123"
    stages.claims.return_value = [
        claims.Claim[reported.Quantity](subject=claims.Subject(id="s.burst"), propositions=[], quantities=[quantity])
    ]

    with pytest.raises(ValueError, match="two- or four-digit year"):
        parser.parse(circular)


def test_parse_returns_empty_view_without_claims(claims_pipeline):
    """An empty extraction still supports the query interface."""
    parser, circular, stages = claims_pipeline
    stages.claims.return_value = []

    tcircular = parser.parse(circular)

    assert isinstance(tcircular, TypedCircular)
    assert tcircular.claims == ()
    assert tcircular.view().subject("missing").quantities == []


@pytest.mark.parametrize("changed_field", ["instruments", "value", "uncertainty", "time"])
def test_parse_does_not_retain_mutable_reported_values(claims_pipeline, changed_field):
    """Reported lists and nested tokens can change without altering the typed circular."""
    parser, circular, stages = claims_pipeline
    quantity = magnitude(0, is_upper_limit=True)
    quantity.instruments = [Instrument.SWIFT_BAT]
    quantity.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric", magnitude=reported.UnsignedNumericToken(text="0.2", segment_id=0)
    )
    quantity.time = event_time(0).value
    original = claims.Claim[reported.Quantity](
        subject=claims.Subject(id="source"), propositions=[], quantities=[quantity]
    )
    stages.claims.return_value = [original]

    tcircular = parser.parse(circular)

    if changed_field == "instruments":
        quantity.instruments.clear()
    elif changed_field == "value":
        quantity.value.text = "99"
    elif changed_field == "uncertainty":
        quantity.uncertainty.magnitude.text = "99"
    else:
        quantity.time.clock.minute.text = "59"

    result = tcircular.view().quantities[0].quantity
    assert result.instruments == (Instrument.SWIFT_BAT,)
    assert result.value == Decimal("20.1")
    assert (result.err_lower, result.err_upper) == (Decimal("0.2"), Decimal("0.2"))
    assert result.time.minute == 4
    assert result.time.timezone is UTC
    assert tcircular.claims[0].subject is original.subject


@pytest.mark.parametrize("arguments", [{}, {"api_key": None}, {"api_key": ""}, {"api_key": "  "}])
def test_parser_reads_environment_key_when_not_provided(configuration_json, monkeypatch, arguments):
    """Missing or blank credentials fall back to the environment."""
    monkeypatch.setenv("LLM_API_KEY", "  environment-key  ")
    configuration = Configuration.model_validate_json(configuration_json)

    parser = Parser(configuration, **arguments)

    assert parser.api_key == "environment-key"
    assert "environment-key" not in repr(parser)


def test_explicit_api_key_takes_precedence_over_environment(configuration_json, monkeypatch):
    """An explicit credential overrides the environment."""
    monkeypatch.setenv("LLM_API_KEY", "environment-key")
    configuration = Configuration.model_validate_json(configuration_json)

    parser = Parser(configuration, api_key="explicit-key")

    assert parser.api_key == "explicit-key"
    assert "explicit-key" not in repr(parser)


@pytest.mark.parametrize("environment", [None, "", "  "])
def test_missing_api_key_explains_setup(configuration_json, monkeypatch, environment):
    """Construction fails early with both supported credential setup options."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    if environment is not None:
        monkeypatch.setenv("LLM_API_KEY", environment)
    configuration = Configuration.model_validate_json(configuration_json)

    with pytest.raises(ValueError) as caught:
        Parser(configuration)

    assert str(caught.value) == (
        "No API key provided. Pass api_key to Parser or set it with " "export LLM_API_KEY='your-key'."
    )
