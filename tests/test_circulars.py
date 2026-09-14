"""Tests for circular models."""

from datetime import datetime
from datetime import timezone
import json
from pathlib import Path

from _reported_samples import event_time
from pydantic import ValidationError
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import segmenter
from gcn_circular_parser.circulars import _CircularLine
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularAnnotatedLine
from gcn_circular_parser.circulars import CircularQuantity
from gcn_circular_parser.circulars import CircularSegment

FIXTURES = Path(__file__).parent / "fixtures"


def circular_data(**overrides):
    """Return valid circular data with optional field overrides."""
    data = {
        "number": 1,
        "subject": "A subject",
        "date": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "submitter": "A submitter",
        "body": "A body",
    }
    data.update(overrides)
    return data


def test_accepts_a_valid_circular():
    """A circular accepts a positive number and timezone-aware date."""
    circular = Circular(**circular_data())

    assert circular.number == 1
    assert circular.date == datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("number", [-1, True, 1.0, "1"])
def test_rejects_non_positive_or_non_integer_numbers(number):
    """The circular number must be a strict positive integer."""
    with pytest.raises(ValidationError, match="number"):
        Circular(**circular_data(number=number))


@pytest.mark.parametrize("field", ["subject", "submitter", "body"])
def test_rejects_null_text_fields(field):
    """Text fields cannot be null."""
    with pytest.raises(ValidationError, match=field):
        Circular(**circular_data(**{field: None}))


@pytest.mark.parametrize("date", [datetime(2026, 1, 1), "2026-01-01T00:00:00"])
def test_rejects_naive_dates(date):
    """The circular date must include timezone information."""
    with pytest.raises(ValidationError, match="date"):
        Circular(**circular_data(date=date))


def test_accepts_timezone_aware_date_string():
    """Timezone-aware ISO date strings are parsed successfully."""
    circular = Circular(**circular_data(date="2026-01-01T00:00:00Z"))

    assert circular.date == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_segments_from_annotated_lines_preserve_metadata_and_prose_blocks():
    """Precomputed annotations retain metadata and prose boundaries."""
    circular = Circular(**circular_data())
    annotated = CircularAnnotatedLine(
        **circular_data(
            body=[
                circulars.AnnotatedLine(id=0, value="First block", kind="other"),
                circulars.AnnotatedLine(id=1, value="", kind="other"),
                circulars.AnnotatedLine(id=2, value="Second block", kind="other"),
            ]
        )
    )

    segmented = CircularSegment.from_annotated_lines(circular, annotated.body)

    assert [segment.value for segment in segmented.body] == [
        "First block",
        "Second block",
    ]
    assert segmented.model_dump(exclude={"body"}) == circular.model_dump(exclude={"body"})


def test_blank_table_lines_remain_in_the_table_segment():
    """A blank line belonging to a table does not split its segment."""
    lines = [
        circulars.AnnotatedLine(id=0, value="key | value", kind="table"),
        circulars.AnnotatedLine(id=1, value="____|______", kind="table"),
        circulars.AnnotatedLine(id=2, value="", kind="table"),
        circulars.AnnotatedLine(id=3, value="one | two", kind="table"),
    ]

    segments = segmenter.annotated_lines_to_segments(lines)

    assert [segment.model_dump() for segment in segments] == [
        {
            "id": 0,
            "value": "key | value\n____|______\n\none | two",
            "kind": "table",
        }
    ]


def test_blank_other_lines_keep_consecutive_tables_separate():
    """A content boundary between tables produces distinct segments."""
    lines = [
        circulars.AnnotatedLine(id=0, value="first | table", kind="table"),
        circulars.AnnotatedLine(id=1, value="", kind="other"),
        circulars.AnnotatedLine(id=2, value="second | table", kind="table"),
    ]

    segments = segmenter.annotated_lines_to_segments(lines)

    assert [segment.model_dump() for segment in segments] == [
        {"id": 0, "value": "first | table", "kind": "table"},
        {"id": 1, "value": "second | table", "kind": "table"},
    ]


def test_quantity_extraction_drops_only_tables_longer_than_eleven_lines(monkeypatch):
    """Long tables are omitted without losing their surrounding context."""
    segmented = CircularSegment(
        **circular_data(
            body=[
                segmenter.Segment(id=0, value="Authors report:", kind="authors"),
                segmenter.Segment(id=1, value="\n".join(["row"] * 11), kind="table"),
                segmenter.Segment(id=2, value="Context before the large table.", kind="other"),
                segmenter.Segment(id=3, value="\n".join(["row"] * 12), kind="table"),
                segmenter.Segment(id=4, value="Context after the large table.", kind="other"),
            ]
        )
    )
    captured = []
    captured_context = {}
    quantity = event_time(2)

    def fake_extract(segments, **context):
        captured.extend(segments)
        captured_context.update(context)
        return [quantity]

    monkeypatch.setattr(circulars, "extract_quantities", fake_extract)

    result = CircularQuantity.from_segmented(segmented)

    assert [segment.id for segment in captured] == [0, 1, 2, 4]
    assert [segment.kind for segment in captured] == ["authors", "table", "other", "other"]
    assert captured_context == {
        "number": segmented.number,
        "subject": segmented.subject,
        "date": segmented.date,
        "submitter": segmented.submitter,
    }
    assert result.body == segmented.body
    assert result.quantities == [quantity]
    assert result.model_dump(exclude={"body", "quantities"}) == segmented.model_dump(exclude={"body"})


@pytest.mark.parametrize("fixture", sorted(FIXTURES.glob("0444*_circular.json")))
def test_parses_circular_fixture(fixture):
    """Fixture JSON maps to Circular model."""
    source = json.loads(fixture.read_bytes())
    Circular.from_json(fixture.read_bytes())


@pytest.mark.parametrize("fixture", sorted(FIXTURES.glob("0444*_circular.json")))
def test_parses_circularline_fixture(fixture):
    """Fixture JSON maps to CircularLine model."""
    source = json.loads(fixture.read_bytes())
    _CircularLine.from_circular(Circular.from_json(fixture.read_bytes()))
