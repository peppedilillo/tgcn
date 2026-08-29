"""Tests for LLM requests."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from report_samples import event_time
from report_samples import magnitude
from report_samples import redshift

from gcn_circular_parser import llm
from gcn_circular_parser.llm import _LineAnnotation
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import _Reports
from gcn_circular_parser.llm import _Segment
from gcn_circular_parser.llm import annotate_lines
from gcn_circular_parser.llm import ANNOTATE_LINES_PROMPT
from gcn_circular_parser.llm import AnnotatedLine
from gcn_circular_parser.llm import extract_reports
from gcn_circular_parser.llm import Line
from gcn_circular_parser.llm import REPORTS_PROMPT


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
        (extract_reports, [_Segment(id=0, value="A segment")], _Reports(reports=[])),
    ],
)
def test_llm_operations_use_client_factory(monkeypatch, operation, input_value, parsed):
    """Each LLM operation obtains its request client through the factory."""
    responses = Responses(parsed)
    client_factory = Mock(return_value=SimpleNamespace(responses=responses))
    monkeypatch.setattr(llm, "get_client", client_factory)

    operation(input_value)

    client_factory.assert_called_once_with()


def test_report_schema_uses_endpoint_compatible_unions():
    """The report response schema avoids unsupported oneOf unions."""
    assert "oneOf" not in str(_Reports.model_json_schema())


def test_report_prompt_selects_upper_limit_fluxes_before_peak_or_average_fluxes():
    """Contextual flux limits use their dedicated report type."""
    prompt = " ".join(REPORTS_PROMPT.split())

    assert "Use `UpperLimitFlux` when the source calls a flux an upper limit" in prompt
    assert "Upper limits are not peak or average flux reports" in prompt


def test_report_prompt_selects_and_excludes_event_duration_cases():
    """Duration guidance keeps the development-split boundary explicit."""
    prompt = " ".join(REPORTS_PROMPT.split())

    assert "T90, T50, generic whole-event duration, and explicit pulse duration" in prompt
    assert "generic emission-episode durations" in prompt
    assert "AnchoredInterval or EndpointInterval as the EventDuration value" in prompt
    assert "return duplicate EventTime reports for those boundaries" in prompt


def test_report_prompt_limits_event_times_to_explicit_point_roles():
    """Generic occurrences and spans cannot become EventTime reports."""
    prompt = " ".join(REPORTS_PROMPT.split())

    assert "Omit a generic event or occurrence time with no supported role" in prompt
    assert "Do not return spans as EventTime" in prompt


def test_requests_line_annotations_from_luna_with_medium_reasoning(monkeypatch):
    """Line annotation uses the configured Luna model and structured output."""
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
    assert responses.request == {
        "model": "gpt-5.6-luna",
        "reasoning": {"effort": "medium"},
        "instructions": ANNOTATE_LINES_PROMPT,
        "input": '{"body":[{"id":0,"value":"First"},{"id":1,"value":"key | value"}]}',
        "text_format": _LineAnnotations,
    }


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


def test_requests_structured_reports_from_segments(monkeypatch):
    """Report extraction sends segment values without line-kind annotations."""
    report = event_time([1])
    responses = install_openai(monkeypatch, _Reports(reports=[report]))
    segments = [
        _Segment(id=0, value="Authors report:"),
        _Segment(id=1, value="The event triggered at 2026-01-02T03:04:05Z."),
    ]

    assert extract_reports(segments) == [report]
    assert responses.request == {
        "model": "gpt-5.6-terra",
        "reasoning": {"effort": "medium"},
        "instructions": REPORTS_PROMPT,
        "input": (
            '{"body":[{"id":0,"value":"Authors report:"},'
            '{"id":1,"value":"The event triggered at 2026-01-02T03:04:05Z."}]}'
        ),
        "text_format": _Reports,
        "max_output_tokens": 16384,
        "store": False,
        "text": {"verbosity": "low"},
    }


def test_empty_segments_do_not_make_a_report_request(monkeypatch):
    """Empty report input has a deterministic empty result."""
    monkeypatch.setattr(llm, "get_client", lambda: pytest.fail("A client should not be created"))

    assert extract_reports([]) == []


def test_rejects_duplicate_segment_ids():
    """Segment IDs must identify report anchors unambiguously."""
    segments = [_Segment(id=0, value="First"), _Segment(id=0, value="Second")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        extract_reports(segments)


def test_rejects_a_report_anchor_outside_the_input(monkeypatch):
    """Every report anchor ID must identify a segment supplied to the model."""
    report = event_time([0, 2])
    install_openai(monkeypatch, _Reports(reports=[report]))

    with pytest.raises(ValueError, match="anchor outside"):
        extract_reports([_Segment(id=0, value="A segment")])


def test_discards_exact_duplicate_reports(monkeypatch):
    """Repeated identical model output becomes one report."""
    report = event_time([0])
    install_openai(monkeypatch, _Reports(reports=[report, report]))

    assert extract_reports([_Segment(id=0, value="An ambiguous trigger time")]) == [report]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude reports remain available to downstream logic."""
    report = magnitude([0])
    install_openai(monkeypatch, _Reports(reports=[report]))

    assert extract_reports([_Segment(id=0, value="The source has magnitude 20.1")]) == [report]


def test_preserves_distinct_event_times_and_redshifts(monkeypatch):
    """Extraction does not impose per-type report limits."""
    reports = [
        event_time([0], day="02"),
        event_time([1], day="03"),
        redshift([2], "0.1"),
        redshift([3], "0.2"),
    ]
    install_openai(monkeypatch, _Reports(reports=reports))
    segments = [_Segment(id=id_, value=f"Result {id_}") for id_ in range(4)]

    assert extract_reports(segments) == reports


def test_preserves_measurement_and_bounds_for_one_redshift(monkeypatch):
    """One preferred redshift can also contribute two separate bounds."""
    reports = [
        redshift([0, 1], "2.28"),
        redshift([0], "2.28", relation_kind="gte"),
        redshift([0], "2.75", relation_kind="lt"),
    ]
    install_openai(monkeypatch, _Reports(reports=reports))

    assert extract_reports([_Segment(id=0, value="Bounds"), _Segment(id=1, value="Conclusion")]) == reports


def test_preserves_a_contextual_magnitude_upper_limit(monkeypatch):
    """A semantic upper limit can retain an equality relation."""
    report = magnitude([0], "19.37", "J", is_upper_limit=True)
    install_openai(monkeypatch, _Reports(reports=[report]))

    assert extract_reports([_Segment(id=0, value="5-sigma upper limit: J = 19.37")]) == [report]


def test_rejects_an_incomplete_report_response(monkeypatch):
    """Incomplete structured output cannot become public reports."""
    responses = install_openai(monkeypatch, _Reports(reports=[]))
    original_parse = responses.parse
    responses.parse = lambda **request: SimpleNamespace(
        output_parsed=original_parse(**request).output_parsed,
        status="incomplete",
    )

    with pytest.raises(ValueError, match="incomplete response"):
        extract_reports([_Segment(id=0, value="A segment")])


def test_rejects_a_response_without_parsed_reports(monkeypatch):
    """An absent structured response cannot become public reports."""
    install_openai(monkeypatch, None)

    with pytest.raises(ValueError, match="no reports"):
        extract_reports([_Segment(id=0, value="A segment")])
