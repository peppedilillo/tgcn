"""Tests for circular models."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from io import BytesIO
import json
import logging
from unittest.mock import Mock
from unittest.mock import call
from urllib.error import HTTPError

from _llm_samples import CLIENT
from _llm_samples import COMPLETED_AT
from _llm_samples import SETTINGS
from _reported_samples import event_time
from pydantic import ValidationError
import pytest

from tgcn import circulars
from tgcn import claims
from tgcn import segmenter
from tgcn.circulars import Circular
from tgcn.config import RequestSettings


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
    assert circular.datetime() == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_extra_contains_only_additional_source_fields():
    circular = Circular(**circular_data(author={"name": "Observer"}, tags=["GRB"], withdrawn=False))

    assert circular.extras == {"author": {"name": "Observer"}, "tags": ["GRB"], "withdrawn": False}


def test_extra_is_empty_without_additional_source_fields():
    circular = Circular(**circular_data())

    assert circular.extras == {}


def test_changing_extra_dictionary_does_not_change_source_fields():
    circular = Circular(**circular_data(author="Observer"))

    extra = circular.extras
    extra["author"] = "Another observer"
    extra["withdrawn"] = True

    assert circular.extras == {"author": "Observer"}


def test_citations_preserve_first_mention_order_across_subject_and_body():
    circular = Circular(
        **circular_data(
            subject="Follow-up of GCN 12346",
            body="See GCN 12345 and 12346; GCN Circ. #12347.",
        )
    )

    assert circular.citations() == [12346, 12345, 12347]


def test_urls_preserve_first_mention_order_across_subject_and_body():
    circular = Circular(
        **circular_data(
            subject="Results at https://example.org/results",
            body="See https://example.org/data and https://example.org/results.",
        )
    )

    assert circular.urls() == ["https://example.org/results", "https://example.org/data"]


def test_urls_deduplicate_normalized_values():
    circular = Circular(
        **circular_data(
            body="See (www.example.org), http://www.example.org and https://example.org/data.",
        )
    )

    assert circular.urls() == ["http://www.example.org", "https://example.org/data"]


def test_emails_preserve_first_mention_order_across_subject_and_body():
    circular = Circular(
        **circular_data(
            subject="Contact observer@example.org",
            body="Contact team@example.org or observer@example.org.",
        )
    )

    assert circular.emails() == ["observer@example.org", "team@example.org"]


def test_emails_recognize_mailto_links_and_deduplicate_bare_addresses():
    circular = Circular(
        **circular_data(
            body="Contact mailto:team@example.org or <team@example.org>.",
        )
    )

    assert circular.emails() == ["team@example.org"]


@pytest.mark.parametrize("method", ["citations", "urls", "emails"])
def test_missing_references_return_an_empty_list(method):
    circular = Circular(**circular_data())

    assert getattr(circular, method)() == []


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

    assert circular.datetime() == datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=1)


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
        "date": circular.datetime(),
        "submitter": circular.submitter,
        "client": CLIENT,
        "settings": SETTINGS,
        "on_call": None,
    }
    assert [segment.model_dump() for segment in segments] == original
    assert result == [quantity]


def test_omitted_tables_log_warnings_in_order(monkeypatch, caplog):
    """Only oversized tables log their circular, segment, and size context."""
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

    assert circulars.extract_quantities(circular, segments, client=CLIENT, settings=SETTINGS) == []

    assert [segment.id for segment in model_inputs] == [8, 13]
    records = [record for record in caplog.records if record.name == circulars.__name__]
    assert [record.levelno for record in records] == [logging.WARNING, logging.WARNING]
    assert [record.getMessage() for record in records] == [
        f"Circular {circular.circularId}: skipping quantity extraction "
        f"from table {first.id} with {limit + 1} lines (limit: {limit}).",
        f"Circular {circular.circularId}: skipping quantity extraction "
        f"from table {second.id} with {limit + 2} lines (limit: {limit}).",
    ]
    assert [segment.model_dump() for segment in segments] == original


def test_omission_warnings_repeat_on_retry(monkeypatch, caplog):
    """Each failed quantity attempt can report the same omitted table."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=12, value="context", kind="other")
    attempts = []
    summaries = []

    def extract(values, *, settings, on_call, **kwargs):
        attempts.append(settings)
        success = len(attempts) == 2
        on_call(
            circulars.llm.Meta(
                completed_at=COMPLETED_AT,
                stage="quantities",
                success=success,
                elapsed_seconds=0.1,
                response_id=None,
                url=CLIENT.url,
                settings=settings,
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            assert len([record for record in caplog.records if record.name == circulars.__name__]) == 1
            raise circulars.llm.ModelOutputError("Bad quantities")
        return []

    monkeypatch.setattr(circulars.llm, "extract_quantities", extract)
    wrapped = circulars.llm.retry(
        circulars.extract_quantities, retry_settings=[RequestSettings(api="responses", model="fallback", parameters={})]
    )

    assert (
        wrapped(
            circular,
            [table, prose],
            client=CLIENT,
            settings=SETTINGS,
            on_call=summaries.append,
        )
        == []
    )
    assert len(attempts) == 2
    assert len([record for record in caplog.records if record.name == circulars.__name__]) == 2
    assert [summary.success for summary in summaries] == [False, True]


def test_omission_warning_remains_after_model_failure(monkeypatch, caplog):
    """An omitted table remains reported when its only model attempt fails."""
    circular = Circular(**circular_data())
    table = segmenter.Segment(reference=(0, 0), id=9, value="\n".join(["row"] * 26), kind="table")
    prose = segmenter.Segment(reference=(0, 0), id=12, value="context", kind="other")
    error = RuntimeError("Model failed")
    monkeypatch.setattr(circulars.llm, "extract_quantities", Mock(side_effect=error))

    with pytest.raises(RuntimeError) as caught:
        circulars.extract_quantities(circular, [table, prose], client=CLIENT, settings=SETTINGS)

    assert caught.value is error
    assert len([record for record in caplog.records if record.name == circulars.__name__]) == 1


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
    assert json.loads(circular._to_json()) == source


def test_preserves_extra_fields_named_number_date_and_datetime():
    """Source extras retain names used by former and current accessors."""
    source = {
        "circularId": 1,
        "createdOn": 1767225600001,
        "subject": "A subject",
        "submitter": "A submitter",
        "body": "A body",
        "number": "source number",
        "date": {"source": "date"},
        "datetime": {"source": "datetime"},
    }
    circular = Circular.from_json(json.dumps(source).encode())

    assert circular.circularId == 1
    assert circular.number == "source number"
    assert circular.datetime() == datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=1)
    assert circular.model_extra == {
        "number": "source number",
        "date": {"source": "date"},
        "datetime": {"source": "datetime"},
    }
    assert json.loads(circular._to_json()) == source


def test_downloads_circular_from_web(circular_json, monkeypatch):
    """A web circular uses its JSON endpoint and normal parser."""
    requests = []

    def download(url, timeout):
        requests.append((url, timeout))
        return BytesIO(circular_json)

    monkeypatch.setattr(circulars, "urlopen", download)

    assert Circular.from_web(45423) == Circular.from_json(circular_json)
    assert requests == [("https://gcn.nasa.gov/circulars/45423.json", 10)]


@pytest.mark.parametrize("metadata, version", [({}, 1), ({"version": 2}, 2)])
def test_downloads_current_revision(monkeypatch, metadata, version):
    """A numbered 404 falls back to the matching current revision."""
    archive_url = f"https://gcn.nasa.gov/circulars/1/{version}.json"
    latest_url = "https://gcn.nasa.gov/circulars/1.json"
    archive_response = BytesIO()
    missing = HTTPError(archive_url, 404, "Not Found", {}, archive_response)
    source = circular_data(**metadata)
    download = Mock(side_effect=[missing, BytesIO(json.dumps(source).encode())])
    monkeypatch.setattr(circulars, "urlopen", download)

    assert Circular.from_web(1, version=version).model_dump() == source
    assert download.call_args_list == [call(archive_url, timeout=10), call(latest_url, timeout=10)]
    assert archive_response.closed


def test_downloads_archived_revision(monkeypatch):
    """An archived revision takes one request."""
    archived = circular_data(body="Archived text", version=2)
    download = Mock(return_value=BytesIO(json.dumps(archived).encode()))
    monkeypatch.setattr(circulars, "urlopen", download)

    assert Circular.from_web(1, 2.5, version=2).model_dump() == archived
    download.assert_called_once_with("https://gcn.nasa.gov/circulars/1/2.json", timeout=2.5)


def test_retries_archive_after_correction(monkeypatch):
    """A correction between requests can move the requested revision into history."""
    archive_url = "https://gcn.nasa.gov/circulars/1/2.json"
    latest_url = "https://gcn.nasa.gov/circulars/1.json"
    missing = HTTPError(archive_url, 404, "Not Found", {}, None)
    latest = BytesIO(json.dumps(circular_data(body="Current text", version=3)).encode())
    archived = circular_data(body="Archived text", version=2)
    download = Mock(side_effect=[missing, latest, BytesIO(json.dumps(archived).encode())])
    monkeypatch.setattr(circulars, "urlopen", download)

    assert Circular.from_web(1, version=2).model_dump() == archived
    assert download.call_args_list == [
        call(archive_url, timeout=10),
        call(latest_url, timeout=10),
        call(archive_url, timeout=10),
    ]


@pytest.mark.parametrize("latest_status", [200, 404])
def test_missing_revision_raises_archive_404(monkeypatch, latest_status):
    """An unavailable revision raises the numbered endpoint's 404."""
    archive_url = "https://gcn.nasa.gov/circulars/1/2.json"
    latest_url = "https://gcn.nasa.gov/circulars/1.json"
    error = HTTPError(archive_url, 404, "Not Found", {}, None)
    latest = BytesIO(json.dumps(circular_data()).encode())
    if latest_status == 404:
        latest = HTTPError(latest_url, 404, "Not Found", {}, latest)
    download = Mock(side_effect=[error, latest])
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(HTTPError) as caught:
        Circular.from_web(1, version=2)

    assert caught.value is error
    assert download.call_args_list == [call(archive_url, timeout=10), call(latest_url, timeout=10)]


def test_rejects_wrong_current_circular(monkeypatch):
    archive_url = "https://gcn.nasa.gov/circulars/1/1.json"
    missing = HTTPError(archive_url, 404, "Not Found", {}, None)
    latest = BytesIO(json.dumps(circular_data(circularId=2)).encode())
    download = Mock(side_effect=[missing, latest])
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(ValueError, match="Expected GCN circular 1, got 2"):
        Circular.from_web(1, version=1)


@pytest.mark.parametrize("metadata", [{}, {"version": 3}, {"version": 2.0}, {"circularId": 2, "version": 2}])
def test_rejects_wrong_archived_revision(monkeypatch, metadata):
    archived = BytesIO(json.dumps(circular_data(**metadata)).encode())
    download = Mock(return_value=archived)
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(ValueError, match="Expected GCN circular 1"):
        Circular.from_web(1, version=2)

    download.assert_called_once_with("https://gcn.nasa.gov/circulars/1/2.json", timeout=10)


@pytest.mark.parametrize("version", [0, -1, True, 1.0, "1"])
def test_rejects_invalid_revision_number(monkeypatch, version):
    download = Mock()
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(ValueError, match="version must be a positive integer"):
        Circular.from_web(1, version=version)

    download.assert_not_called()


def test_propagates_archive_endpoint_error(monkeypatch):
    archive_url = "https://gcn.nasa.gov/circulars/1/2.json"
    error = HTTPError(archive_url, 503, "Service Unavailable", {}, None)
    download = Mock(side_effect=error)
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(HTTPError) as caught:
        Circular.from_web(1, version=2)

    assert caught.value is error
    download.assert_called_once_with(archive_url, timeout=10)


def test_propagates_current_endpoint_error(monkeypatch):
    archive_url = "https://gcn.nasa.gov/circulars/1/2.json"
    latest_url = "https://gcn.nasa.gov/circulars/1.json"
    archive_response = BytesIO()
    missing = HTTPError(archive_url, 404, "Not Found", {}, archive_response)
    error = HTTPError(latest_url, 503, "Service Unavailable", {}, None)
    download = Mock(side_effect=[missing, error])
    monkeypatch.setattr(circulars, "urlopen", download)

    with pytest.raises(HTTPError) as caught:
        Circular.from_web(1, version=2)

    assert caught.value is error
    assert archive_response.closed


def test_annotates_circular_fixture(circular_json, monkeypatch):
    """Circular bodies become numbered lines with unchanged text."""
    circular = Circular.from_json(circular_json)
    captured = []

    def annotate(lines, **kwargs):
        captured.extend(lines)
        return []

    monkeypatch.setattr(circulars.llm, "annotate_lines_responses", annotate)
    assert circulars.annotate_lines_responses(circular, client=CLIENT, settings=SETTINGS) == []
    assert [(line.id, line.value) for line in captured] == list(enumerate(circular.body.splitlines()))


@pytest.mark.parametrize("operation", ["annotate_lines_responses", "extract_quantities"])
def test_forwards_call_configuration_results_and_summaries(monkeypatch, operation):
    """Circular-aware operations preserve the underlying call contract."""
    circular = Circular(**circular_data(body="First\n\nLast\n"))
    segments = [segmenter.Segment(reference=(0, 0), id=3, value="Text", kind="other")]
    client = circulars.llm.Client("https://example.invalid/responses", "test")
    settings = RequestSettings(api="responses", model="test", parameters={})
    summary = circulars.llm.Meta(
        completed_at=COMPLETED_AT,
        stage="lines" if operation == "annotate_lines_responses" else "quantities",
        success=True,
        elapsed_seconds=1.0,
        response_id="response",
        url=client.url,
        settings=settings,
        usage=None,
        version="test",
        version_parser="test",
    )
    summaries = []
    result = []
    captured = {}

    def invoke(values, **kwargs):
        captured.update(kwargs)
        kwargs["on_call"](summary)
        return result

    monkeypatch.setattr(circulars.llm, operation, invoke)
    args = (circular,) if operation == "annotate_lines_responses" else (circular, segments)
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
    summary = circulars.llm.Meta(
        completed_at=COMPLETED_AT,
        stage="claims",
        success=True,
        elapsed_seconds=1.0,
        response_id="response",
        url=CLIENT.url,
        settings=SETTINGS,
        usage=None,
        version="test",
        version_parser="test",
    )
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
        date=circular.datetime(),
        submitter=circular.submitter,
        client=CLIENT,
        settings=SETTINGS,
        on_call=callback,
    )
    assert operation.call_args.args[0] is segments
    assert operation.call_args.args[1] is quantities
    assert operation.call_args.kwargs["client"] is CLIENT
    assert operation.call_args.kwargs["settings"] is SETTINGS
    assert operation.call_args.kwargs["on_call"] is callback
    assert summaries == [summary]


@pytest.mark.parametrize("operation", ["annotate_lines_responses", "extract_quantities"])
def test_retry_composes_with_circular_operations(monkeypatch, operation):
    """Retries remain explicit and forward both stage summaries."""
    circular = Circular(**circular_data())
    segments = [segmenter.Segment(reference=(0, 0), id=0, value="A body", kind="other")]
    settings = RequestSettings(api="responses", model="test", parameters={})
    summaries = []
    calls = []
    result = []

    def invoke(values, **kwargs):
        calls.append(values)
        success = len(calls) == 2
        kwargs["on_call"](
            circulars.llm.Meta(
                completed_at=COMPLETED_AT,
                stage="lines" if operation == "annotate_lines_responses" else "quantities",
                success=success,
                elapsed_seconds=1.0,
                response_id=None,
                url="https://example.invalid",
                settings=kwargs["settings"],
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise circulars.llm.ModelOutputError("Invalid output")
        return result

    monkeypatch.setattr(circulars.llm, operation, invoke)
    args = (circular,) if operation == "annotate_lines_responses" else (circular, segments)
    wrapped = circulars.llm.retry(getattr(circulars, operation), retry_settings=[settings])

    assert wrapped(*args, settings=settings, on_call=summaries.append, client=CLIENT) is result
    assert len(calls) == 2
    assert [summary.success for summary in summaries] == [False, True]


def test_retrying_quantities_does_not_repeat_annotation(monkeypatch):
    """Each explicit pipeline stage has its own retry boundary."""
    circular = Circular(**circular_data())
    counts = {"lines": 0, "quantities": 0}
    settings = RequestSettings(api="responses", model="test", parameters={})

    def annotate(lines, **kwargs):
        counts["lines"] += 1
        return [segmenter.AnnotatedLine(id=line.id, value=line.value, kind="other") for line in lines]

    def extract(segments, **kwargs):
        counts["quantities"] += 1
        success = counts["quantities"] == 2
        kwargs["on_call"](
            circulars.llm.Meta(
                completed_at=COMPLETED_AT,
                stage="quantities",
                success=success,
                elapsed_seconds=0.0,
                response_id=None,
                url="https://example.invalid",
                settings=kwargs["settings"],
                usage=None,
                version="test",
                version_parser="test",
            )
        )
        if not success:
            raise circulars.llm.ModelOutputError("Invalid output")
        return []

    monkeypatch.setattr(circulars.llm, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars.llm, "extract_quantities", extract)

    lines = circulars.annotate_lines_responses(circular, client=CLIENT, settings=SETTINGS)
    segments = segmenter.segment_lines("\n".join(line.value for line in lines), lines)
    circulars.llm.retry(circulars.extract_quantities, retry_settings=[settings])(
        circular,
        segments,
        settings=settings,
        client=CLIENT,
    )

    assert counts == {"lines": 1, "quantities": 2}
