"""Tests for LLM requests."""

from types import SimpleNamespace

import pytest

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
from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Magnitude
from gcn_circular_parser.reports import Redshift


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
    """Install a fake OpenAI client and return its responses resource."""
    responses = Responses(parsed)
    monkeypatch.setattr(
        llm,
        "OpenAI",
        lambda: SimpleNamespace(responses=responses),
    )
    return responses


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
    report = EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[1]))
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
    monkeypatch.setattr(llm, "OpenAI", lambda: pytest.fail("OpenAI should not be called"))

    assert extract_reports([]) == []


def test_rejects_duplicate_segment_ids():
    """Segment IDs must identify report anchors unambiguously."""
    segments = [_Segment(id=0, value="First"), _Segment(id=0, value="Second")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        extract_reports(segments)


def test_rejects_a_report_anchor_outside_the_input(monkeypatch):
    """Every report anchor ID must identify a segment supplied to the model."""
    report = EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[0, 2]))
    install_openai(monkeypatch, _Reports(reports=[report]))

    with pytest.raises(ValueError, match="anchor outside"):
        extract_reports([_Segment(id=0, value="A segment")])


def test_discards_exact_duplicate_reports(monkeypatch):
    """Repeated identical model output becomes one report."""
    report = EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[0]))
    install_openai(monkeypatch, _Reports(reports=[report, report]))

    assert extract_reports([_Segment(id=0, value="An ambiguous trigger time")]) == [report]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude reports remain available to downstream logic."""
    report = Magnitude(
        value=20.1,
        error_plus=None,
        error_minus=None,
        band=None,
        system=None,
        time=None,
        anchor=Anchor(ids=[0]),
    )
    install_openai(monkeypatch, _Reports(reports=[report]))

    assert extract_reports([_Segment(id=0, value="The source has magnitude 20.1")]) == [report]


def test_preserves_distinct_event_times_and_redshifts(monkeypatch):
    """Extraction does not impose per-type report limits."""
    reports = [
        EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[0])),
        EventTime(value="2026-01-03T04:05:06Z", anchor=Anchor(ids=[1])),
        Redshift(value=0.1, error_plus=None, error_minus=None, anchor=Anchor(ids=[2])),
        Redshift(value=0.2, error_plus=None, error_minus=None, anchor=Anchor(ids=[3])),
    ]
    install_openai(monkeypatch, _Reports(reports=reports))
    segments = [_Segment(id=id_, value=f"Result {id_}") for id_ in range(4)]

    assert extract_reports(segments) == reports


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
