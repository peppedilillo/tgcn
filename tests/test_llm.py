"""Tests for LLM requests."""

from datetime import datetime
from datetime import UTC
from types import SimpleNamespace
from unittest.mock import Mock

from _reported_samples import event_time
from _reported_samples import magnitude
from _reported_samples import redshift
from pydantic import ValidationError
import pytest

from gcn_circular_parser import llm
from gcn_circular_parser.llm import _LineAnnotation
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import _Quantities
from gcn_circular_parser.llm import annotate_lines
from gcn_circular_parser.llm import extract_quantities
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Line
from gcn_circular_parser.segmenter import Segment

QUANTITY_CONTEXT = {
    "number": 12345,
    "subject": "A test circular",
    "date": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
    "submitter": "A Submitter",
}


def extract_test_quantities(segments):
    """Extract quantities with a representative circular header."""
    return extract_quantities(segments, **QUANTITY_CONTEXT)


@pytest.fixture(autouse=True)
def llm_models(monkeypatch):
    """Provide model names while tests replace live LLM requests."""
    monkeypatch.setenv("LINES_LLM_MODEL", "line-model")
    monkeypatch.setenv("QUANTITIES_LLM_MODEL", "quantity-model")
    monkeypatch.delenv("REPAIR_LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_SERVICE_TIER", raising=False)


class Responses:
    """Capture structured response requests and return configured results."""

    def __init__(self, *parsed):
        self.parsed = iter(parsed)
        self.request = None
        self.requests = []

    def parse(self, **request):
        """Return the next configured parsed response."""
        self.request = request
        self.requests.append(request)
        parsed = next(self.parsed)
        if isinstance(parsed, BaseException):
            raise parsed
        return SimpleNamespace(output_parsed=parsed)


def install_openai(monkeypatch, *parsed):
    """Install a fake LLM client factory and return its responses resource."""
    responses = Responses(*parsed)
    monkeypatch.setattr(
        llm,
        "get_client",
        lambda: SimpleNamespace(responses=responses),
    )
    return responses


@pytest.mark.parametrize(
    ("environment", "missing"),
    [
        ({}, "LLM_API_KEY, LLM_BASE_URL"),
        ({"LLM_API_KEY": "provider-key"}, "LLM_BASE_URL"),
        ({"LLM_BASE_URL": "https://llm.example/v1"}, "LLM_API_KEY"),
        ({"LLM_API_KEY": "  ", "LLM_BASE_URL": "https://llm.example/v1"}, "LLM_API_KEY"),
    ],
)
def test_get_client_rejects_missing_provider_settings(monkeypatch, environment, missing):
    """Absent or blank generic settings fail before client construction."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    openai = Mock()
    monkeypatch.setattr(llm, "OpenAI", openai)

    with pytest.raises(ValueError, match=f"Missing LLM configuration: {missing}"):
        llm.get_client()

    openai.assert_not_called()


def test_get_client_passes_configured_provider_settings(monkeypatch):
    """Configured generic settings are passed directly to the OpenAI client."""
    monkeypatch.setenv("LLM_API_KEY", "provider-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    openai = Mock()
    monkeypatch.setattr(llm, "OpenAI", openai)

    llm.get_client()

    openai.assert_called_once_with(api_key="provider-key", base_url="https://llm.example/v1")


@pytest.mark.parametrize(
    ("operation", "input_value", "parsed"),
    [
        (annotate_lines, [Line(id=0, value="A line")], _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")])),
        (extract_test_quantities, [Segment(id=0, value="A segment", kind="other")], _Quantities(quantities=[])),
    ],
)
def test_llm_operations_use_client_factory(monkeypatch, operation, input_value, parsed):
    """Each LLM operation obtains its request client through the factory."""
    responses = Responses(parsed)
    client_factory = Mock(return_value=SimpleNamespace(responses=responses))
    monkeypatch.setattr(llm, "get_client", client_factory)

    operation(input_value)

    client_factory.assert_called_once_with()


def test_requests_structured_line_annotations(monkeypatch):
    """Line annotation sends each line and returns structured output."""
    parsed = _LineAnnotations(
        body=[
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=1, kind="table"),
        ]
    )
    responses = install_openai(monkeypatch, parsed)
    lines = [
        Line(id=0, value="First"),
        Line(id=1, value="key | value"),
    ]

    annotations = annotate_lines(lines)

    assert annotations == [
        AnnotatedLine(id=0, value="First", kind="other"),
        AnnotatedLine(id=1, value="key | value", kind="table"),
    ]
    assert responses.request["input"] == '{"body":[{"id":0,"value":"First"},{"id":1,"value":"key | value"}]}'
    assert responses.request["text_format"] is _LineAnnotations


def test_rejects_a_response_without_parsed_annotations(monkeypatch):
    """An absent structured response cannot be used as annotations."""
    install_openai(monkeypatch, None)

    with pytest.raises(ValueError, match="no line annotations"):
        annotate_lines([])


def test_rejects_duplicate_input_line_ids():
    """Input line IDs must identify lines unambiguously."""
    lines = [Line(id=0, value="First"), Line(id=0, value="Second")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        annotate_lines(lines)


@pytest.mark.parametrize(
    "annotations",
    [
        [],
        [
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=0, kind="other"),
        ],
        [
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=2, kind="other"),
        ],
    ],
)
def test_rejects_incomplete_or_invalid_line_annotations(
    monkeypatch,
    annotations,
):
    """Every expected line must receive exactly one annotation."""
    install_openai(monkeypatch, _LineAnnotations(body=annotations))

    with pytest.raises(ValueError, match="every circular line"):
        annotate_lines([Line(id=0, value="First"), Line(id=1, value="Second")])


def test_requests_structured_quantities_from_segments(monkeypatch):
    """Quantity extraction sends header context and unannotated segment values."""
    quantity = event_time(1)
    responses = install_openai(monkeypatch, _Quantities(quantities=[quantity]))
    segments = [
        Segment(id=0, value="Authors report:", kind="authors"),
        Segment(id=1, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other"),
    ]

    assert extract_test_quantities(segments) == [quantity]
    assert responses.request["input"] == (
        '{"number":12345,"subject":"A test circular",'
        '"date":"2026-01-02T03:04:05Z","submitter":"A Submitter",'
        '"segments":[{"id":0,"value":"Authors report:"},'
        '{"id":1,"value":"The event triggered at 2026-01-02T03:04:05Z."}]}'
    )
    assert responses.request["text_format"] is _Quantities


def test_quantity_extraction_succeeds_without_repair(monkeypatch):
    """A usable first response makes one extraction attempt."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))

    assert extract_test_quantities([Segment(id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 1


def test_quantity_extraction_repairs_unusable_output(monkeypatch):
    """A repair attempt replaces unusable output with a valid extraction."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    quantity = magnitude(0)
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[quantity]),
    )

    result = extract_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert result == [quantity]
    assert len(responses.requests) == 2


def test_quantity_extraction_repairs_a_response_validation_error(monkeypatch):
    """A response validation error starts one repair attempt."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    with pytest.raises(ValidationError) as caught:
        _Quantities.model_validate({"quantities": [{}]})
    responses = install_openai(monkeypatch, caught.value, _Quantities(quantities=[]))

    assert extract_test_quantities([Segment(id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 2


def test_quantity_extraction_propagates_unusable_output_without_repair(monkeypatch):
    """A missing repair model preserves the first unusable-output error."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[magnitude(1)]))

    with pytest.raises(llm.QuantityExtractionError):
        extract_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert len(responses.requests) == 1


def test_quantity_extraction_stops_after_a_failed_repair(monkeypatch):
    """A failed repair is chained to the initial unusable-output error."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[magnitude(1)]),
    )

    with pytest.raises(llm.QuantityExtractionError) as caught:
        extract_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert isinstance(caught.value.__cause__, llm.QuantityExtractionError)
    assert len(responses.requests) == 2


def test_quantity_extraction_does_not_repair_nonresponse_errors(monkeypatch):
    """Unexpected failures bypass repair attempts."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    responses = install_openai(monkeypatch, RuntimeError("connection failed"))

    with pytest.raises(RuntimeError, match="connection failed"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])

    assert len(responses.requests) == 1


def test_empty_segments_do_not_make_a_quantity_request(monkeypatch):
    """Empty quantity input has a deterministic empty result."""
    monkeypatch.delenv("QUANTITIES_LLM_MODEL")
    monkeypatch.setattr(llm, "get_client", lambda: pytest.fail("A client should not be created"))

    assert extract_test_quantities([]) == []


def test_rejects_duplicate_segment_ids_before_repair(monkeypatch):
    """Invalid input fails before client setup or a repair attempt."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    monkeypatch.setattr(llm, "get_client", lambda: pytest.fail("A client should not be created"))
    segments = [Segment(id=0, value="First", kind="other"), Segment(id=0, value="Second", kind="other")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        extract_test_quantities(segments)


def test_rejects_a_token_source_outside_the_input(monkeypatch):
    """Every token source must identify a segment supplied to the model."""
    quantity = event_time(2)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(ValueError, match="token outside"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])


def test_rejects_a_token_absent_from_its_source_segment(monkeypatch):
    """A token's exact text must occur in its claimed source segment."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(ValueError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="The source was not detected", kind="other")])


@pytest.mark.xfail(
    strict=True,
    reason="TODO: validate complete source tokens instead of substring matches.",
)
def test_rejects_a_token_that_only_matches_part_of_another_token(monkeypatch):
    """A numeric token cannot borrow digits from a different source token."""
    quantity = magnitude(0, "20")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(ValueError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="Published in 2026", kind="other")])


def test_rejects_a_token_copied_from_the_header(monkeypatch):
    """Header values provide context but are not valid token sources."""
    quantity = redshift(0, str(QUANTITY_CONTEXT["number"]))
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(ValueError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="No redshift is reported", kind="other")])


def test_discards_exact_duplicate_quantities(monkeypatch):
    """Repeated identical model output becomes one quantity."""
    quantity = event_time(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity, quantity]))

    segment = Segment(id=0, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other")

    assert extract_test_quantities([segment]) == [quantity]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude quantities remain available to downstream logic."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    assert extract_test_quantities([Segment(id=0, value="The source has magnitude 20.1", kind="other")]) == [quantity]


def test_preserves_distinct_event_times_and_redshifts(monkeypatch):
    """Extraction does not impose per-type quantity limits."""
    quantities = [
        event_time(0, day="02"),
        event_time(1, day="03"),
        redshift(2, "0.1"),
        redshift(3, "0.2"),
    ]
    install_openai(monkeypatch, _Quantities(quantities=quantities))
    segments = [
        Segment(id=0, value="2026-01-02T03:04:05Z", kind="other"),
        Segment(id=1, value="2026-01-03T03:04:05Z", kind="other"),
        Segment(id=2, value="redshift 0.1", kind="other"),
        Segment(id=3, value="redshift 0.2", kind="other"),
    ]

    assert extract_test_quantities(segments) == quantities


def test_preserves_a_contextual_magnitude_upper_limit(monkeypatch):
    """A semantic upper limit remains a distinct magnitude kind."""
    quantity = magnitude(0, "19.37", "J", is_upper_limit=True)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    segments = [Segment(id=0, value="5-sigma upper limit: J = 19.37", kind="other")]

    assert extract_test_quantities(segments) == [quantity]


def test_extracts_a_spelled_sigma_confidence_level(monkeypatch):
    """A word-valued sigma level does not require a fabricated source token."""
    payload = magnitude(0).model_dump()
    payload["confidence_level"] = {"kind": "sigma", "value": "three"}
    quantity = _Quantities.model_validate({"quantities": [payload]}).quantities[0]
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="A three-sigma magnitude is 20.1", kind="other")])

    assert result == [quantity]


def test_rejects_an_incomplete_quantity_response(monkeypatch):
    """Incomplete structured output cannot become public quantities."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))
    original_parse = responses.parse
    responses.parse = lambda **request: SimpleNamespace(
        output_parsed=original_parse(**request).output_parsed,
        status="incomplete",
    )

    with pytest.raises(ValueError, match="incomplete response"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])


def test_rejects_a_response_without_parsed_quantities(monkeypatch):
    """An absent structured response cannot become public quantities."""
    install_openai(monkeypatch, None)

    with pytest.raises(ValueError, match="no quantities"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])
