"""Tests for circular models."""

from _llm_samples import CLIENT, SETTINGS

from datetime import datetime
from datetime import timezone

from _reported_samples import event_time
from pydantic import ValidationError
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import segmenter
from gcn_circular_parser.circulars import Circular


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


def test_segments_from_annotated_lines_preserve_prose_blocks():
    """Precomputed annotations retain prose boundaries."""
    lines = [
        circulars.AnnotatedLine(id=0, value="First block", kind="other"),
        circulars.AnnotatedLine(id=1, value="", kind="other"),
        circulars.AnnotatedLine(id=2, value="Second block", kind="other"),
    ]

    segments = segmenter.segment_lines(lines)

    assert [segment.value for segment in segments] == ["First block", "Second block"]


def test_blank_table_lines_remain_in_the_table_segment():
    """A blank line belonging to a table does not split its segment."""
    lines = [
        circulars.AnnotatedLine(id=0, value="key | value", kind="table"),
        circulars.AnnotatedLine(id=1, value="____|______", kind="table"),
        circulars.AnnotatedLine(id=2, value="", kind="table"),
        circulars.AnnotatedLine(id=3, value="one | two", kind="table"),
    ]

    segments = segmenter.segment_lines(lines)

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

    segments = segmenter.segment_lines(lines)

    assert [segment.model_dump() for segment in segments] == [
        {"id": 0, "value": "first | table", "kind": "table"},
        {"id": 1, "value": "second | table", "kind": "table"},
    ]


def test_quantity_extraction_drops_only_tables_longer_than_eleven_lines(monkeypatch):
    """Long tables are omitted without losing their surrounding context."""
    circular = Circular(**circular_data())
    segments = [
        segmenter.Segment(id=0, value="Authors report:", kind="authors"),
        segmenter.Segment(id=1, value="\n".join(["row"] * 11), kind="table"),
        segmenter.Segment(id=2, value="Context before the large table.", kind="other"),
        segmenter.Segment(id=3, value="\n".join(["row"] * 12), kind="table"),
        segmenter.Segment(id=4, value="Context after the large table.", kind="other"),
    ]
    original = [segment.model_dump() for segment in segments]
    captured = []
    captured_context = {}
    quantity = event_time(2)

    def fake_extract(segments, **context):
        captured.extend(segments)
        captured_context.update(context)
        return [quantity]

    monkeypatch.setattr(circulars.llm, "extract_quantities", fake_extract)

    result = circulars.extract_quantities(circular, segments, client=CLIENT, settings=SETTINGS)

    assert [segment.id for segment in captured] == [0, 1, 2, 4]
    assert [segment.kind for segment in captured] == ["authors", "table", "other", "other"]
    assert captured_context == {
        "number": circular.number,
        "subject": circular.subject,
        "date": circular.date,
        "submitter": circular.submitter,
        "client": CLIENT,
        "settings": SETTINGS,
        "on_call": None,
    }
    assert [segment.model_dump() for segment in segments] == original
    assert result == [quantity]


def test_parses_circular_fixture(circular_json):
    """Fixture JSON maps to Circular model."""
    Circular.from_json(circular_json)


def test_annotates_circular_fixture(circular_json, monkeypatch):
    """Circular bodies become numbered lines with unchanged text."""
    circular = Circular.from_json(circular_json)
    captured = []

    def annotate(lines, **kwargs):
        captured.extend(lines)
        return []

    monkeypatch.setattr(circulars.llm, "annotate_lines", annotate)
    assert circulars.annotate_lines(circular, client=CLIENT, settings=SETTINGS) == []
    assert [(line.id, line.value) for line in captured] == list(enumerate(circular.body.splitlines()))


@pytest.mark.parametrize("operation", ["annotate_lines", "extract_quantities"])
def test_forwards_call_configuration_results_and_summaries(monkeypatch, operation):
    """Circular-aware operations preserve the underlying call contract."""
    circular = Circular(**circular_data(body="First\n\nLast\n"))
    segments = [segmenter.Segment(id=3, value="Text", kind="other")]
    client = circulars.llm.Client("https://example.invalid", "test")
    settings = {"model": "test"}
    summary = circulars.llm.Meta(True, 1.0, "response", client.base_url, settings, None)
    summaries = []
    result = []
    captured = {}

    def invoke(values, **kwargs):
        captured.update(kwargs)
        kwargs["on_call"](summary)
        return result

    monkeypatch.setattr(circulars.llm, operation, invoke)
    args = (circular,) if operation == "annotate_lines" else (circular, segments)
    callback = summaries.append

    assert (
        getattr(circulars, operation)(
            *args,
            client=client,
            settings=settings,
            on_call=callback,
        )
        is result
    )
    assert captured["client"] is client
    assert captured["settings"] is settings
    assert captured["on_call"] is callback
    assert summaries == [summary]


@pytest.mark.parametrize("operation", ["annotate_lines", "extract_quantities"])
def test_retry_composes_with_circular_operations(monkeypatch, operation):
    """Retries remain explicit and forward both stage summaries."""
    circular = Circular(**circular_data())
    segments = [segmenter.Segment(id=0, value="A body", kind="other")]
    settings = {"model": "test"}
    summaries = []
    calls = []
    result = []

    def invoke(values, **kwargs):
        calls.append(values)
        success = len(calls) == 2
        kwargs["on_call"](
            circulars.llm.Meta(
                success,
                1.0,
                None,
                "https://example.invalid",
                kwargs["settings"],
                None,
            )
        )
        if not success:
            raise circulars.llm.ModelOutputError("Invalid output")
        return result

    monkeypatch.setattr(circulars.llm, operation, invoke)
    args = (circular,) if operation == "annotate_lines" else (circular, segments)
    wrapped = circulars.llm.retry(getattr(circulars, operation), retry_settings=[settings])

    assert wrapped(*args, settings=settings, on_call=summaries.append, client=CLIENT) is result
    assert len(calls) == 2
    assert [summary.success for summary in summaries] == [False, True]


def test_retrying_quantities_does_not_repeat_annotation(monkeypatch):
    """Each explicit pipeline stage has its own retry boundary."""
    circular = Circular(**circular_data())
    counts = {"lines": 0, "quantities": 0}
    settings = {"model": "test"}

    def annotate(lines, **kwargs):
        counts["lines"] += 1
        return [segmenter.AnnotatedLine(id=line.id, value=line.value, kind="other") for line in lines]

    def extract(segments, **kwargs):
        counts["quantities"] += 1
        success = counts["quantities"] == 2
        kwargs["on_call"](
            circulars.llm.Meta(
                success,
                0.0,
                None,
                "https://example.invalid",
                kwargs["settings"],
                None,
            )
        )
        if not success:
            raise circulars.llm.ModelOutputError("Invalid output")
        return []

    monkeypatch.setattr(circulars.llm, "annotate_lines", annotate)
    monkeypatch.setattr(circulars.llm, "extract_quantities", extract)

    lines = circulars.annotate_lines(circular, client=CLIENT, settings=SETTINGS)
    segments = segmenter.segment_lines(lines)
    circulars.llm.retry(circulars.extract_quantities, retry_settings=[settings])(
        circular,
        segments,
        settings=settings,
        client=CLIENT,
    )

    assert counts == {"lines": 1, "quantities": 2}
