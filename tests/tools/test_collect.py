"""Tests for downloading circulars concurrently."""

from io import BytesIO
import json
from threading import Event
from urllib.error import HTTPError
from urllib.error import URLError

from _collect_samples import circular_from_record
from _collect_samples import circular_record
from _collect_samples import sample_records
from click.testing import CliRunner
import pytest

from tgcn import circulars
from tgcn.circulars import Circular
from tgcn_tools import collect


@pytest.fixture
def downloads(monkeypatch):
    """Serve a small corpus with duplicate bodies and repeated metadata."""
    records = sample_records()
    monkeypatch.setattr(
        collect,
        "read_circular_from_web",
        lambda identifier, **kwargs: circular_from_record(records[identifier - 1]),
    )
    return records


def test_returns_requested_range_in_id_order(downloads):
    """Collection returns each record from START through END - 1 in ID order."""
    result = CliRunner().invoke(collect.main, ["2", "5"])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == downloads[1:4]


def test_keeps_duplicate_bodies(downloads):
    """Collection retains separate circulars even when their bodies match."""
    result = CliRunner().invoke(collect.main, ["1", "6"])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == downloads


def test_defaults_retain_original_range(monkeypatch):
    """The defaults download the original paper benchmark range."""
    requested = []

    def download(identifier, **kwargs):
        requested.append(identifier)
        return circular_from_record(circular_record(identifier))

    monkeypatch.setattr(collect, "read_circular_from_web", download)
    result = CliRunner().invoke(collect.main, [])

    assert result.exit_code == 0
    assert sorted(requested) == list(range(43705, 45434))
    records = [circular_from_record(circular_record(i)) for i in sorted(requested)]
    assert [Circular.from_json(line.encode()) for line in result.stdout.splitlines()] == records


def test_download_returns_circular_objects(downloads):
    """Downloads retain Circular objects and their extra source fields."""
    downloaded = collect.download_circulars(1, 3)

    assert all(isinstance(circular, Circular) for circular in downloaded)
    assert [circular.eventId for circular in downloaded] == ["a", "b"]


def test_download_returns_id_order_when_later_requests_finish_first(monkeypatch):
    """A slow earlier request does not change the returned circular order."""
    release_first = Event()
    completed = []
    as_completed = collect.as_completed

    def download(identifier, **kwargs):
        if identifier == 1:
            assert release_first.wait(timeout=5), "The second download did not complete"
        return circular_from_record(circular_record(identifier))

    def observe_completion(futures):
        try:
            for future in as_completed(futures):
                completed.append(futures[future])
                yield future
                release_first.set()
        finally:
            release_first.set()

    monkeypatch.setattr(collect, "read_circular_from_web", download)
    monkeypatch.setattr(collect, "as_completed", observe_completion)

    downloaded = collect.download_circulars(1, 3, batch_size=2)

    assert completed == [2, 1]
    assert [circular.circularId for circular in downloaded] == [1, 2]


@pytest.mark.parametrize("options, expected", [([], 8), (["--batch-size", "1"], 1), (["--batch-size", "3"], 3)])
def test_cli_passes_batch_size_to_downloader(monkeypatch, options, expected):
    """The CLI supplies the default or requested download concurrency."""
    batches = []

    def download(start, end, batch_size, read, *, on_result):
        batches.append(batch_size)
        return []

    monkeypatch.setattr(collect, "_download_circulars", download)

    result = CliRunner().invoke(collect.main, ["1", "3", *options])

    assert result.exit_code == 0
    assert batches == [expected]


def test_skips_missing_circulars(monkeypatch):
    """A 404 does not prevent subsequent circulars from being collected."""

    def download(url, timeout):
        if url.endswith("1.json"):
            raise HTTPError(url, 404, "Not Found", None, None)
        return BytesIO(json.dumps(circular_record(2, body="two", eventId="a")).encode())

    monkeypatch.setattr(circulars, "urlopen", download)
    result = CliRunner().invoke(collect.main, ["1", "3"])

    assert result.exit_code == 0
    assert json.loads(result.stdout)["circularId"] == 2
    assert "Skipping 1: circular not found." in result.stderr


@pytest.mark.parametrize("error", [HTTPError("url", 503, "Unavailable", None, None), URLError("offline")])
def test_download_failure_emits_no_partial_corpus(monkeypatch, error):
    """A failed download stops collection before any JSONL is emitted."""

    def download(url, timeout):
        if url.endswith("2.json"):
            raise error
        return BytesIO(json.dumps(circular_record(1, body="one", eventId="a")).encode())

    monkeypatch.setattr(circulars, "urlopen", download)
    result = CliRunner().invoke(collect.main, ["1", "3"])

    assert result.exit_code != 0
    assert not result.stdout
    assert "Could not download" in result.stderr


@pytest.mark.parametrize(
    "payload",
    [
        b"bad json",
        b"[]",
        b'{"circularId":1}',
    ],
)
def test_rejects_malformed_circulars(monkeypatch, payload):
    """Malformed source records fail with a circular-specific diagnostic."""
    monkeypatch.setattr(circulars, "urlopen", lambda *args, **kwargs: BytesIO(payload))
    result = CliRunner().invoke(collect.main, ["1", "2"])

    assert result.exit_code != 0
    assert not result.stdout
    assert "Could not read circular 1" in result.stderr


def test_cli_rejects_mismatched_circular_id(monkeypatch):
    """The CLI reports the mismatch without emitting a circular."""
    payload = json.dumps(circular_record(2, body="wrong ID")).encode()
    monkeypatch.setattr(circulars, "urlopen", lambda *args, **kwargs: BytesIO(payload))

    result = CliRunner().invoke(collect.main, ["1", "2"])

    assert result.exit_code != 0
    assert not result.stdout
    assert "Could not read circular 1: Expected GCN circular 1, got 2" in result.stderr


@pytest.mark.parametrize(
    "arguments",
    [
        ["--", "-1", "2"],
        ["2", "2"],
        ["3", "2"],
        ["--batch-size", "0"],
        ["--batch-size", "-1"],
        ["--batch-size", "bad"],
    ],
)
def test_rejects_invalid_options_before_downloading(monkeypatch, arguments):
    """Invalid ranges and sampling options fail without network requests."""
    monkeypatch.setattr(collect, "read_circular_from_web", lambda *args, **kwargs: pytest.fail("Unexpected download"))

    assert CliRunner().invoke(collect.main, arguments).exit_code != 0


def test_library_skips_missing_ids_silently(monkeypatch, capsys):
    def missing(url, timeout):
        raise HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(circulars, "urlopen", missing)
    assert collect.download_circulars(1, 2) == []
    assert capsys.readouterr() == ("", "")


def test_library_propagates_network_errors(monkeypatch):
    def offline(url, timeout):
        raise URLError("offline")

    monkeypatch.setattr(circulars, "urlopen", offline)
    with pytest.raises(URLError, match="offline"):
        collect.download_circulars(1, 2)


def test_library_rejects_mismatched_circular_id(monkeypatch):
    """The library raises a value error when the response has the wrong ID."""
    payload = json.dumps(circular_record(2, body="wrong ID")).encode()
    monkeypatch.setattr(circulars, "urlopen", lambda *args, **kwargs: BytesIO(payload))

    with pytest.raises(ValueError, match="Expected GCN circular 1, got 2"):
        collect.download_circulars(1, 2)
