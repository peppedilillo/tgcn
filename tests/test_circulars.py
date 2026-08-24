"""Tests for circular models."""

from datetime import datetime
from datetime import timezone
import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import segmenter
from gcn_circular_parser.circulars import _CircularAnnotatedLine
from gcn_circular_parser.circulars import _CircularLine
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularReport
from gcn_circular_parser.circulars import CircularSegment
from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import EventTime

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


def test_blank_lines_separate_prose_blocks(monkeypatch):
    """Blank prose lines delimit blocks without becoming segments."""
    annotated = _CircularAnnotatedLine(
        **circular_data(
            body=[
                circulars.AnnotatedLine(id=0, value="First block", kind="other"),
                circulars.AnnotatedLine(id=1, value="", kind="other"),
                circulars.AnnotatedLine(id=2, value="Second block", kind="other"),
            ]
        )
    )
    monkeypatch.setattr(
        circulars._CircularAnnotatedLine,
        "from_circular",
        classmethod(lambda cls, circular: annotated),
    )

    segmented = CircularSegment.from_circular(Circular(**circular_data()))

    assert [segment.value for segment in segmented.body] == [
        "First block",
        "Second block",
    ]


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


def test_report_extraction_drops_only_tables_longer_than_ten_lines(monkeypatch):
    """Long tables are omitted without losing their surrounding context."""
    segmented = CircularSegment(
        **circular_data(
            body=[
                segmenter.Segment(id=0, value="Authors report:", kind="authors"),
                segmenter.Segment(id=1, value="\n".join(["row"] * 10), kind="table"),
                segmenter.Segment(id=2, value="Context before the large table.", kind="other"),
                segmenter.Segment(id=3, value="\n".join(["row"] * 11), kind="table"),
                segmenter.Segment(id=4, value="Context after the large table.", kind="other"),
            ]
        )
    )
    monkeypatch.setattr(
        circulars.CircularSegment,
        "from_circular",
        classmethod(lambda cls, circular: segmented),
    )
    captured = []
    report = EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[2, 4]))

    def fake_extract(segments):
        captured.extend(segments)
        return [report]

    monkeypatch.setattr(circulars, "extract_reports", fake_extract)

    result = CircularReport.from_circular(Circular(**circular_data()))

    assert [segment.id for segment in captured] == [0, 1, 2, 4]
    assert all(set(segment.model_dump()) == {"id", "value"} for segment in captured)
    assert result.body == segmented.body
    assert result.reports == [report]
    assert result.model_dump(exclude={"body", "reports"}) == segmented.model_dump(exclude={"body"})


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
