"""Tests for LLM requests."""

from types import SimpleNamespace

import pytest

from gcn_circular_parser import llm
from gcn_circular_parser.llm import _LineAnnotation
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import annotate_lines
from gcn_circular_parser.llm import ANNOTATE_LINES_PROMPT
from gcn_circular_parser.llm import AnnotatedLine
from gcn_circular_parser.llm import Line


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
