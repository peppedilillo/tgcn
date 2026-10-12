"""Tests for circular models."""

from _llm_samples import CLIENT, SETTINGS

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from io import BytesIO
import json
from unittest.mock import Mock

from _reported_samples import event_time
from pydantic import ValidationError
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import claims
from gcn_circular_parser import segmenter
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.diagnostics import OmittedTable, PrunedClaim


def circular_data(**overrides):
    """Return valid circular data with optional field overrides."""
    data = {
        "circularId": 1,
        "subject": "A subject",
        "createdOn": 1767225600000,
        "submitter": "A submitter",
        "body": "A body",
    }
    data.update(overrides)
    return data


def test_accepts_a_valid_circular():
    """A circular accepts a positive number and timezone-aware date."""
    circular = Circular(**circular_data())

    assert circular.circularId == 1
    assert circular.date == datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("circular_id", [-1, True, 1.0, "1"])
def test_rejects_non_positive_or_non_integer_circular_ids(circular_id):
    """The circular number must be a strict positive integer."""
    with pytest.raises(ValidationError, match="circularId"):
        Circular(**circular_data(circularId=circular_id))


@pytest.mark.parametrize("field", ["subject", "submitter", "body"])
def test_rejects_null_text_fields(field):
    """Text fields cannot be null."""
    with pytest.raises(ValidationError, match=field):
        Circular(**circular_data(**{field: None}))


@pytest.mark.parametrize("created_on", [True, 1.0, "1767225600000"])
def test_rejects_non_integer_timestamps(created_on):
    """The GCN publication timestamp must be an integer in milliseconds."""
    with pytest.raises(ValidationError, match="createdOn"):
        Circular(**circular_data(createdOn=created_on))


def test_converts_millisecond_timestamps_without_losing_precision():
    """The derived date preserves the source timestamp's milliseconds."""
    circular = Circular(**circular_data(createdOn=1767225600001))

    assert circular.date == datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=1)


def test_segments_from_annotated_lines_preserve_prose_blocks():
    """Precomputed annotations retain prose boundaries."""
    lines = [
        circulars.AnnotatedLine(id=0, value="First block", kind="other"),
        circulars.AnnotatedLine(id=1, value="", kind="other"),
        circulars.AnnotatedLine(id=2, value="Second block", kind="other"),
    ]

    segments = segmenter.segment_lines("\n".join(line.value for line in lines), lines)

    assert [segment.value for segment in segments] == ["First block", "Second block"]


def test_blank_table_lines_remain_in_the_table_segment():
    """A blank line belonging to a table does not split its segment."""
    lines = [
        circulars.AnnotatedLine(id=0, value="key | value", kind="table"),
        circulars.AnnotatedLine(id=1, value="____|______", kind="table"),
        circulars.AnnotatedLine(id=2, value="", kind="table"),
        circulars.AnnotatedLine(id=3, value="one | two", kind="table"),
    ]

    segments = segmenter.segment_lines("\n".join(line.value for line in lines), lines)

    assert [segment.model_dump() for segment in segments] == [
        {
            "id": 0,
            "value": "key | value\n____|______\n\none | two",
            "kind": "table",
            "reference": (0, len("\n".join(line.value for line in lines))),
        }
    ]


def test_blank_other_lines_keep_consecutive_tables_separate():
    """A content boundary between tables produces distinct segments."""
    lines = [
        circulars.AnnotatedLine(id=0, value="first | table", kind="table"),
        circulars.AnnotatedLine(id=1, value="", kind="other"),
        circulars.AnnotatedLine(id=2, value="second | table", kind="table"),
    ]

    segments = segmenter.segment_lines("\n".join(line.value for line in lines), lines)

    assert [segment.model_dump() for segment in segments] == [
        {"id": 0, "value": "first | table", "kind": "table", "reference": (0, 13)},
        {"id": 1, "value": "second | table", "kind": "table", "reference": (15, 29)},
    ]


def test_quantity_extraction_drops_only_tables_longer_than_twenty_five_lines(monkeypatch):
    """Long tables are omitted without losing their surrounding context."""
    circular = Circular(**circular_data())
    segments = [
        segmenter.Segment(reference=(0, 0), id=0, value="Authors report:", kind="authors"),
        segmenter.Segment(reference=(0, 0), id=1, value="\n".join(["row"] * 25), kind="table"),
        segmenter.Segment(reference=(0, 0), id=2, value="Context before the large table.", kind="other"),
        segmenter.Segment(reference=(0, 0), id=3, value="\n".join(["row"] * 26), kind="table"),
        segmenter.Segment(reference=(0, 0), id=4, value="Context after the large table.", kind="other"),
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
        "circularId": circular.circularId,
        "subject": circular.subject,
        "date": circular.date,
        "submitter": circular.submitter,
        "client": CLIENT,
        "settings": SETTINGS,
        "on_call": None,
    }
    assert [segment.model_dump() for segment in segments] == original
    assert result == [quantity]


def test_omitted_tables_report_original_segments_in_order(monkeypatch):
    """Only oversized tables report their original IDs, text, and line limit."""
    circular = Circular(**circular_data())
    limit = circulars.MAX_QUANTITY_TABLE_LINES
    first = segmenter.Segment(reference=(0, 0), id=5, value="\n".join(["first"] * (limit + 1)), kind="table")
    boundary = segmenter.Segment(reference=(0, 0), id=8, value="\n".join(["boundary"] * limit), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=13, value="\n".join(["prose"] * (limit + 1)), kind="other")
    second = segmenter.Segment(reference=(0, 0), id=21, value="\n".join(["second"] * (limit + 2)), kind="table")
    segments = [first, boundary, prose, second]
    original = [segment.model_dump() for segment in segments]
    model_inputs = []
    monkeypatch.setattr(circulars.llm, "extract_quantities", lambda values, **kwargs: model_inputs.extend(values) or [])
    diagnostics = []

    assert (
        circulars.extract_quantities(
            circular, segments, client=CLIENT, settings=SETTINGS, on_diagnostic=diagnostics.append
        )
        == []
    )

    assert [segment.id for segment in model_inputs] == [8, 13]
    assert diagnostics == [OmittedTable(first, limit), OmittedTable(second, limit)]
    assert diagnostics[0].segment is first
    assert diagnostics[1].segment is second
    assert [segment.model_dump() for segment in segments] == original


def test_omission_events_survive_model_failure_and_repeat_on_retry(monkeypatch):
    """Each failed quantity attempt can report the same omitted table."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=12, value="context", kind="other")
    attempts = []
    summaries = []
    diagnostics = []

    def extract(values, *, settings, on_call, **kwargs):
        attempts.append(settings)
        success = len(attempts) == 2
        on_call(circulars.llm.Meta(success, 0.1, None, CLIENT.base_url, settings, None))
        if not success:
            assert diagnostics == [OmittedTable(table, circulars.MAX_QUANTITY_TABLE_LINES)]
            raise circulars.llm.ModelOutputError("Bad quantities")
        return []

    monkeypatch.setattr(circulars.llm, "extract_quantities", extract)
    wrapped = circulars.llm.retry(circulars.extract_quantities, retry_settings=[{"model": "fallback"}])

    assert (
        wrapped(
            circular,
            [table, prose],
            client=CLIENT,
            settings=SETTINGS,
            on_call=summaries.append,
            on_diagnostic=diagnostics.append,
        )
        == []
    )
    assert len(attempts) == 2
    assert diagnostics == [OmittedTable(table, circulars.MAX_QUANTITY_TABLE_LINES)] * 2
    assert [summary.success for summary in summaries] == [False, True]


def test_omission_callback_error_stops_before_model_call(monkeypatch):
    """A failed omission callback propagates without a model call or retry."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    model = Mock(side_effect=AssertionError("The model must not be called"))
    monkeypatch.setattr(circulars.llm, "extract_quantities", model)
    error = RuntimeError("Cannot report omission")
    summaries = []

    with pytest.raises(RuntimeError) as caught:
        circulars.llm.retry(circulars.extract_quantities, retry_settings=[{"model": "fallback"}])(
            circular,
            [table],
            client=CLIENT,
            settings=SETTINGS,
            on_call=summaries.append,
            on_diagnostic=Mock(side_effect=error),
        )

    assert caught.value is error
    model.assert_not_called()
    assert summaries == []


def test_omission_callback_error_after_fallback_keeps_its_exception(monkeypatch):
    """A prior failed call cannot attach its error to a later callback error."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=12, value="context", kind="other")
    model_calls = []

    def extract(values, *, settings, on_call, **kwargs):
        model_calls.append(settings)
        on_call(circulars.llm.Meta(False, 0.1, None, CLIENT.base_url, settings, None))
        raise circulars.llm.ModelOutputError("Bad output")

    monkeypatch.setattr(circulars.llm, "extract_quantities", extract)
    error = RuntimeError("Cannot report omission")
    diagnostics = []
    summaries = []

    def on_diagnostic(diagnostic):
        diagnostics.append(diagnostic)
        if len(diagnostics) == 2:
            raise error

    with pytest.raises(RuntimeError) as caught:
        circulars.llm.retry(
            circulars.extract_quantities,
            retry_settings=[{"model": "fallback"}, {"model": "third"}],
        )(
            circular,
            [table, prose],
            client=CLIENT,
            settings=SETTINGS,
            on_call=summaries.append,
            on_diagnostic=on_diagnostic,
        )

    assert caught.value is error
    assert caught.value.__cause__ is None
    assert len(model_calls) == 1
    assert diagnostics == [OmittedTable(table, circulars.MAX_QUANTITY_TABLE_LINES)] * 2
    assert [summary.success for summary in summaries] == [False]


def test_omission_event_remains_after_final_model_failure(monkeypatch):
    """An omitted table remains reported when its only model attempt fails."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=12, value="context", kind="other")
    error = RuntimeError("Model failed")
    monkeypatch.setattr(circulars.llm, "extract_quantities", Mock(side_effect=error))
    diagnostics = []

    with pytest.raises(RuntimeError) as caught:
        circulars.extract_quantities(
            circular, [table, prose], client=CLIENT, settings=SETTINGS, on_diagnostic=diagnostics.append
        )

    assert caught.value is error
    assert diagnostics == [OmittedTable(table, circulars.MAX_QUANTITY_TABLE_LINES)]


def test_parses_circular_fixture(circular_json):
    """Fixture JSON maps to Circular model."""
    Circular.from_json(circular_json)


def test_preserves_extra_gcn_fields_when_round_tripping_json(circular_json):
    """GCN fields outside the model survive parsing and serialization."""
    source = json.loads(circular_json)
    circular = Circular.from_json(circular_json)
    known_fields = {"circularId", "subject", "createdOn", "submitter", "body"}

    assert circular.model_extra == {key: value for key, value in source.items() if key not in known_fields}
    assert circular.model_dump()["circularId"] == source["circularId"]
    assert all(circular.model_dump()[key] == value for key, value in circular.model_extra.items())
    assert json.loads(circular.to_json()) == source


def test_preserves_extra_fields_named_number_and_date():
    """Source extras retain names used by former and derived fields."""
    source = {
        "circularId": 1,
        "createdOn": 1767225600001,
        "subject": "A subject",
        "submitter": "A submitter",
        "body": "A body",
        "number": "source number",
        "date": {"source": "date"},
    }
    circular = Circular.from_json(json.dumps(source).encode())

    assert circular.circularId == 1
    assert circular.number == "source number"
    assert circular.date == datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=1)
    assert circular.model_extra == {"number": "source number", "date": {"source": "date"}}
    assert json.loads(circular.to_json()) == source


def test_downloads_circular_from_web(circular_json, monkeypatch):
    """A web circular uses its JSON endpoint and normal parser."""
    requests = []

    def download(url, timeout):
        requests.append((url, timeout))
        return BytesIO(circular_json)

    monkeypatch.setattr(circulars, "urlopen", download)

    assert Circular.from_web(45423) == Circular.from_json(circular_json)
    assert requests == [("https://gcn.nasa.gov/circulars/45423.json", 10)]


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
    segments = [segmenter.Segment(reference=(0, 0), id=3, value="Text", kind="other")]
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


@pytest.mark.parametrize(
    "subject, expected_citations",
    [
        ("A subject", [12345, 12346]),
        ("Retraction of GCN 12344", [12344, 12345, 12346]),
        ("Follow-up of GCN 12346", [12346, 12345]),
    ],
)
def test_claim_extraction_forwards_header_inputs_and_call_configuration(monkeypatch, subject, expected_citations):
    """The circular wrapper forwards claims inputs and returns the LLM result."""
    circular = Circular(**circular_data(subject=subject, body="Earlier source: GCN 12345 and GCN 12346."))
    segments = [segmenter.Segment(reference=(0, 0), id=3, value="Text", kind="other")]
    quantities = [event_time(3)]
    summary = circulars.llm.Meta(True, 1.0, "response", CLIENT.base_url, SETTINGS, None)
    summaries = []
    callback = summaries.append
    result = []

    def extract(*args, **kwargs):
        kwargs["on_call"](summary)
        return result

    operation = Mock(side_effect=extract)
    monkeypatch.setattr(circulars.llm, "extract_claims", operation)

    assert (
        circulars.extract_claims(circular, segments, quantities, client=CLIENT, settings=SETTINGS, on_call=callback)
        is result
    )

    operation.assert_called_once_with(
        segments,
        quantities,
        citations=expected_citations,
        circularId=circular.circularId,
        subject=circular.subject,
        date=circular.date,
        submitter=circular.submitter,
        client=CLIENT,
        settings=SETTINGS,
        on_call=callback,
        on_diagnostic=None,
    )
    assert operation.call_args.args[0] is segments
    assert operation.call_args.args[1] is quantities
    assert operation.call_args.kwargs["client"] is CLIENT
    assert operation.call_args.kwargs["settings"] is SETTINGS
    assert operation.call_args.kwargs["on_call"] is callback
    assert summaries == [summary]


def test_circular_claim_extraction_forwards_pruning_callback(monkeypatch):
    """The circular wrapper exposes claim events from the lower-level call."""
    circular = Circular(**circular_data())
    segment = segmenter.Segment(reference=(0, 0), id=4, value="context", kind="other")
    pruned = claims.Claim[str](subject=claims.Subject(id="s.pruned"), propositions=[], quantities=[])
    diagnostics = []
    callback = diagnostics.append

    def extract(*args, on_diagnostic, **kwargs):
        on_diagnostic(PrunedClaim(pruned))
        return []

    operation = Mock(side_effect=extract)
    monkeypatch.setattr(circulars.llm, "extract_claims", operation)

    assert (
        circulars.extract_claims(circular, [segment], [], client=CLIENT, settings=SETTINGS, on_diagnostic=callback)
        == []
    )
    assert operation.call_args.kwargs["on_diagnostic"] is callback
    assert diagnostics == [PrunedClaim(pruned)]


@pytest.mark.parametrize("operation", ["annotate_lines", "extract_quantities"])
def test_retry_composes_with_circular_operations(monkeypatch, operation):
    """Retries remain explicit and forward both stage summaries."""
    circular = Circular(**circular_data())
    segments = [segmenter.Segment(reference=(0, 0), id=0, value="A body", kind="other")]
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
    segments = segmenter.segment_lines("\n".join(line.value for line in lines), lines)
    circulars.llm.retry(circulars.extract_quantities, retry_settings=[settings])(
        circular,
        segments,
        settings=settings,
        client=CLIENT,
    )

    assert counts == {"lines": 1, "quantities": 2}
