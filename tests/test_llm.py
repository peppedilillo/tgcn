"""Tests for LLM requests."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from quantity_samples import event_time
from quantity_samples import magnitude
from quantity_samples import redshift

from gcn_circular_parser import llm
from gcn_circular_parser.llm import _LineAnnotation
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import _Quantities
from gcn_circular_parser.llm import annotate_lines
from gcn_circular_parser.llm import ANNOTATE_LINES_PROMPT
from gcn_circular_parser.llm import extract_quantities
from gcn_circular_parser.llm import QUANTITIES_PROMPT
from gcn_circular_parser.quantities import Instrument
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Line
from gcn_circular_parser.segmenter import Segment


@pytest.fixture(autouse=True)
def llm_models(monkeypatch):
    """Provide model names while tests replace live LLM requests."""
    monkeypatch.setenv("LINES_LLM_MODEL", "line-model")
    monkeypatch.setenv("QUANTITIES_LLM_MODEL", "quantity-model")
    monkeypatch.delenv("LLM_SERVICE_TIER", raising=False)


class Responses:
    """Capture a structured response request and return a canned result."""

    def __init__(self, parsed):
        self.parsed = parsed
        self.request = None

    def parse(self, **request):
        """Return the configured parsed response."""
        self.request = request
        return SimpleNamespace(output_parsed=self.parsed)


def install_openai(monkeypatch, parsed):
    """Install a fake LLM client factory and return its responses resource."""
    responses = Responses(parsed)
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
        (extract_quantities, [Segment(id=0, value="A segment", kind="other")], _Quantities(quantities=[])),
    ],
)
def test_llm_operations_use_client_factory(monkeypatch, operation, input_value, parsed):
    """Each LLM operation obtains its request client through the factory."""
    responses = Responses(parsed)
    client_factory = Mock(return_value=SimpleNamespace(responses=responses))
    monkeypatch.setattr(llm, "get_client", client_factory)

    operation(input_value)

    client_factory.assert_called_once_with()


@pytest.mark.parametrize(
    ("operation", "input_value", "parsed"),
    [
        (annotate_lines, [Line(id=0, value="A line")], _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")])),
        (extract_quantities, [Segment(id=0, value="A segment", kind="other")], _Quantities(quantities=[])),
    ],
)
def test_llm_operations_pass_through_service_tier(monkeypatch, operation, input_value, parsed):
    """Both LLM operations pass the configured service tier unchanged."""
    monkeypatch.setenv("LLM_SERVICE_TIER", "flex")
    responses = install_openai(monkeypatch, parsed)

    operation(input_value)

    assert responses.request["service_tier"] == "flex"


def test_blank_service_tier_is_omitted(monkeypatch):
    """A blank service tier leaves routing to the provider default."""
    monkeypatch.setenv("LLM_SERVICE_TIER", "  ")
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))

    extract_quantities([Segment(id=0, value="A segment", kind="other")])

    assert "service_tier" not in responses.request


def test_quantity_prompt_limits_durations_to_t90_and_t50():
    """Generic event, pulse, flare, and episode durations are omitted."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "only when the source explicitly identifies them as T90 or T50" in prompt
    assert "Omit generic whole-event, pulse, flare, and emission-episode durations" in prompt


def test_quantity_prompt_preserves_inline_and_shared_exponents_differently():
    """Scientific notation has distinct inline and shared-scale representations."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "keep an exponent inside a numeric token" in prompt
    assert "put only the written exponent" in prompt
    assert "Never store the same exponent in both places" in prompt


def test_quantity_prompt_omits_assumed_and_bounded_redshifts():
    """Assumed and bounded redshifts are outside the extraction schema."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "Ignore redshift values assumed for other calculations" in prompt
    assert "redshift boundaries" in prompt


def test_quantity_prompt_omits_results_without_a_supported_model():
    """Unsupported results are not forced into an unrelated schema."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "Omit the result if the source information does not match any supported model" in prompt


def test_quantity_prompt_requires_instrument_tags():
    """Every quantity carries curated instrument tags, with a special IPN rule."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "Tag each quantity with the instruments or facilities responsible" in prompt
    assert "Only use values defined in the enum" in prompt
    assert f"tag them only with `{Instrument.IPN}`" in prompt


def test_quantity_prompt_requires_an_independent_detection():
    """Prompted follow-up observations do not become detection times."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "detected the event independently" in prompt
    assert "Do not issue a detection time for t1" in prompt


def test_quantity_prompt_shares_a_magnitude_statistical_level():
    """A trailing level qualifies every magnitude on its source line."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "apply the statistical level to all magnitude measurements" in prompt


def test_quantity_prompt_applies_integration_windows_to_fluences():
    """Fluxes and fluences use the same integration-window rules."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "For fluxes and fluences, follow the following heuristic" in prompt


def test_quantity_prompt_represents_bare_reference_endpoints():
    """A bare reference uses a null endpoint and the written offset as duration."""
    prompt = " ".join(QUANTITIES_PROMPT.split())

    assert "leave the bare-reference endpoint null" in prompt
    assert "copy the written offset magnitude and unit into the duration" in prompt


def test_requests_structured_line_annotations(monkeypatch):
    """Line annotation uses its configured model and structured output."""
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
    assert responses.request["model"] == "line-model"
    assert responses.request["instructions"] == ANNOTATE_LINES_PROMPT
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
    """Quantity extraction sends segment values without line-kind annotations."""
    quantity = event_time([1])
    responses = install_openai(monkeypatch, _Quantities(quantities=[quantity]))
    segments = [
        Segment(id=0, value="Authors report:", kind="authors"),
        Segment(id=1, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other"),
    ]

    assert extract_quantities(segments) == [quantity]
    assert responses.request["model"] == "quantity-model"
    assert responses.request["instructions"] == QUANTITIES_PROMPT
    assert responses.request["input"] == (
        '{"body":[{"id":0,"value":"Authors report:"},'
        '{"id":1,"value":"The event triggered at 2026-01-02T03:04:05Z."}]}'
    )
    assert responses.request["text_format"] is _Quantities
    assert responses.request["max_output_tokens"] == 16384
    assert responses.request["store"] is False


def test_empty_segments_do_not_make_a_quantity_request(monkeypatch):
    """Empty quantity input has a deterministic empty result."""
    monkeypatch.setattr(llm, "get_client", lambda: pytest.fail("A client should not be created"))

    assert extract_quantities([]) == []


def test_rejects_duplicate_segment_ids():
    """Segment IDs must identify quantity anchors unambiguously."""
    segments = [Segment(id=0, value="First", kind="other"), Segment(id=0, value="Second", kind="other")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        extract_quantities(segments)


def test_rejects_a_quantity_anchor_outside_the_input(monkeypatch):
    """Every quantity anchor ID must identify a segment supplied to the model."""
    quantity = event_time([0, 2])
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(ValueError, match="anchor outside"):
        extract_quantities([Segment(id=0, value="A segment", kind="other")])


def test_discards_exact_duplicate_quantities(monkeypatch):
    """Repeated identical model output becomes one quantity."""
    quantity = event_time([0])
    install_openai(monkeypatch, _Quantities(quantities=[quantity, quantity]))

    assert extract_quantities([Segment(id=0, value="An ambiguous trigger time", kind="other")]) == [quantity]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude quantities remain available to downstream logic."""
    quantity = magnitude([0])
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    assert extract_quantities([Segment(id=0, value="The source has magnitude 20.1", kind="other")]) == [quantity]


def test_preserves_distinct_event_times_and_redshifts(monkeypatch):
    """Extraction does not impose per-type quantity limits."""
    quantities = [
        event_time([0], day="02"),
        event_time([1], day="03"),
        redshift([2], "0.1"),
        redshift([3], "0.2"),
    ]
    install_openai(monkeypatch, _Quantities(quantities=quantities))
    segments = [Segment(id=id_, value=f"Result {id_}", kind="other") for id_ in range(4)]

    assert extract_quantities(segments) == quantities


def test_preserves_a_contextual_magnitude_upper_limit(monkeypatch):
    """A semantic upper limit remains a distinct magnitude kind."""
    quantity = magnitude([0], "19.37", "J", is_upper_limit=True)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    segments = [Segment(id=0, value="5-sigma upper limit: J = 19.37", kind="other")]

    assert extract_quantities(segments) == [quantity]


def test_rejects_an_incomplete_quantity_response(monkeypatch):
    """Incomplete structured output cannot become public quantities."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))
    original_parse = responses.parse
    responses.parse = lambda **request: SimpleNamespace(
        output_parsed=original_parse(**request).output_parsed,
        status="incomplete",
    )

    with pytest.raises(ValueError, match="incomplete response"):
        extract_quantities([Segment(id=0, value="A segment", kind="other")])


def test_rejects_a_response_without_parsed_quantities(monkeypatch):
    """An absent structured response cannot become public quantities."""
    install_openai(monkeypatch, None)

    with pytest.raises(ValueError, match="no quantities"):
        extract_quantities([Segment(id=0, value="A segment", kind="other")])
