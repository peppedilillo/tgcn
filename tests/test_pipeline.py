"""Tool orchestration and stage-tagged call reporting."""

from datetime import datetime, UTC
from unittest.mock import Mock

import pytest

from _llm_samples import configuration_data
from gcn_circular_parser import llm
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.config import Configuration, RequestSettings
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import AnnotatedLine, Segment
from gcn_circular_tools import _pipeline


@pytest.fixture
def circular():
    return Circular(
        circularId=1,
        subject="Example",
        createdOn=1767225600000,
        submitter="Example",
        body="A measurement.",
    )


@pytest.fixture
def parser():
    return Parser(Configuration.model_validate(configuration_data()), "test-key")


def test_extracts_using_the_returned_segments(circular):
    """The display segments are the same objects passed to extraction."""
    parser = Mock(spec=Parser)
    lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
    parser.annotate_lines.return_value = lines
    parser.extract_quantities.return_value = []

    segments, quantities = _pipeline.extract_quantities(circular, parser=parser)

    parser.annotate_lines.assert_called_once_with(circular, on_call=None)
    parser.extract_quantities.assert_called_once_with(circular, segments=segments, on_call=None)
    assert parser.extract_quantities.call_args.kwargs["segments"] is segments
    assert segments == [Segment(reference=(0, len(circular.body)), id=0, value=circular.body, kind="other")]
    assert quantities is parser.extract_quantities.return_value


@pytest.mark.parametrize("lines", [[], [AnnotatedLine(id=0, value="Saved text.", kind="other")]])
def test_saved_annotations_skip_annotation(circular, lines):
    """Saved lines, including an empty list, are segmented directly."""
    parser = Mock(spec=Parser)
    parser.extract_quantities.return_value = []

    circular = circular.model_copy(update={"body": "\n".join(line.value for line in lines)})
    segments, _ = _pipeline.extract_quantities(circular, parser=parser, lines=lines)

    parser.annotate_lines.assert_not_called()
    assert [segment.value for segment in segments] == [line.value for line in lines]
    assert parser.extract_quantities.call_args.kwargs["segments"] is segments


def test_callbacks_identify_each_stage(circular):
    """Model summaries reach the tool callback with the stage that emitted them."""
    parser = Mock(spec=Parser)
    annotation = llm.Meta(success=True, elapsed_seconds=0.1, response_id="lines", url="https://example.invalid", settings=RequestSettings(api="responses", model="test", parameters={}), usage=None)
    extraction = llm.Meta(success=True, elapsed_seconds=0.2, response_id="quantities", url="https://example.invalid", settings=RequestSettings(api="responses", model="test", parameters={}), usage=None)

    def annotate(circular, *, on_call):
        on_call(annotation)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, *, segments, on_call):
        on_call(extraction)
        return []

    parser.annotate_lines.side_effect = annotate
    parser.extract_quantities.side_effect = extract
    summaries = []

    _pipeline.extract_quantities(circular, parser=parser, on_call=lambda stage, meta: summaries.append((stage, meta)))

    assert summaries == [("lines", annotation), ("quantities", extraction)]


@pytest.mark.parametrize("filtered_table", [False, True])
def test_empty_model_input_produces_no_calls(circular, parser, monkeypatch, filtered_table):
    """Empty bodies and excluded tables retain their deterministic results."""
    monkeypatch.setattr(llm, "OpenAI", Mock(side_effect=AssertionError("No model input")))
    summaries = []
    if filtered_table:
        lines = [AnnotatedLine(id=index, value="row", kind="table") for index in range(26)]
        circular = circular.model_copy(update={"body": "\n".join(line.value for line in lines)})
        segments, quantities = _pipeline.extract_quantities(
            circular,
            parser=parser,
            lines=lines,
            on_call=lambda *args: summaries.append(args),
        )
        assert len(segments) == 1
    else:
        empty = circular.model_copy(update={"body": ""})
        segments, quantities = _pipeline.extract_quantities(
            empty,
            parser=parser,
            on_call=lambda *args: summaries.append(args),
        )
        assert segments == []
    assert quantities == []
    assert summaries == []
