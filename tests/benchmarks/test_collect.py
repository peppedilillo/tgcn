"""Tests for downloading and selecting a benchmark corpus."""

from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.error import URLError

from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser.circulars import Circular
from gcn_circular_tools.benchmarks import collect


def circular_record(identifier: int, **overrides) -> dict:
    """Return a valid GCN record with optional source-field overrides."""
    record = {
        "circularId": identifier,
        "body": str(identifier),
        "createdOn": identifier * 1000,
        "eventId": str(identifier),
        "submitter": "submitter",
        "subject": "Subject",
    }
    record.update(overrides)
    return record


def circular_from_record(record: dict) -> Circular:
    """Parse a test record through the public GCN JSON entry point."""
    return Circular.from_json(json.dumps(record).encode())


@pytest.fixture
def downloads(monkeypatch):
    """Serve a small corpus with duplicate bodies and repeated metadata."""
    records = [
        circular_record(1, body="one", eventId="a", submitter="x", subject="First"),
        circular_record(2, body="two", eventId="b", submitter="x"),
        circular_record(3, body="one", eventId="c", submitter="y"),
        circular_record(4, body="four", eventId="a", submitter="y"),
        circular_record(5, body="five", eventId="d", submitter="z"),
    ]
    monkeypatch.setattr(
        collect,
        "read_circular_from_web",
        lambda identifier, **kwargs: circular_from_record(records[identifier - 1]),
    )
    return records


def test_writes_complete_records_and_keeps_first_duplicate_body(downloads):
    """The selected JSONL retains all source fields and the first repeated body."""
    result = CliRunner().invoke(collect.main, ["1", "6"])

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert {row["circularId"] for row in records} == {1, 2, 4, 5}
    assert all(row == downloads[row["circularId"] - 1] for row in records)
    assert "Removed 1 circulars with duplicate body." in result.stderr


def test_dumb_returns_requested_range_in_id_order(downloads):
    """Dumb mode returns each record from START through END - 1 in ID order."""
    result = CliRunner().invoke(collect.main, ["2", "5", "--dumb", "--min-diverse", "0"])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == downloads[1:4]


def test_dumb_keeps_duplicate_bodies(downloads):
    """Dumb mode retains separate circulars even when their bodies match."""
    result = CliRunner().invoke(collect.main, ["1", "6", "--dumb"])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == downloads


def test_selection_is_repeatable(downloads):
    """Identical downloads and seeds produce identical JSONL in the same order."""
    runner = CliRunner()
    first = runner.invoke(collect.main, ["1", "6", "--seed", "7", "--min-diverse", "1"])
    second = runner.invoke(collect.main, ["1", "6", "--seed", "7", "--min-diverse", "1"])

    assert first.exit_code == second.exit_code == 0
    assert first.stdout == second.stdout


def test_lower_diversity_benchmark_is_a_subset(downloads):
    """Increasing the target adds records without replacing existing ones."""
    runner = CliRunner()
    lower = runner.invoke(collect.main, ["1", "6", "--min-diverse", "1"])
    higher = runner.invoke(collect.main, ["1", "6", "--min-diverse", "2"])

    assert lower.exit_code == higher.exit_code == 0
    lower_ids = {row["circularId"] for row in map(json.loads, lower.stdout.splitlines())}
    higher_ids = {row["circularId"] for row in map(json.loads, higher.stdout.splitlines())}
    assert lower_ids < higher_ids


def test_defaults_retain_original_range_and_selection(monkeypatch):
    """The defaults download the original range and use its sampling settings."""
    requested = []

    def download(identifier, **kwargs):
        requested.append(identifier)
        return circular_from_record(circular_record(identifier))

    monkeypatch.setattr(collect, "read_circular_from_web", download)
    result = CliRunner().invoke(collect.main, [])

    assert result.exit_code == 0
    assert requested == list(range(43705, 45434))
    records = [circular_record(i) for i in requested]
    assert [json.loads(line) for line in result.stdout.splitlines()] == collect.build_benchmark(records, 100, 42)


@pytest.mark.parametrize("options", [[], ["--dumb"]])
def test_skips_missing_circulars(monkeypatch, options):
    """A 404 does not prevent subsequent circulars from being collected."""

    def download(url, timeout):
        if url.endswith("1.json"):
            raise HTTPError(url, 404, "Not Found", None, None)
        return BytesIO(json.dumps(circular_record(2, body="two", eventId="a")).encode())

    monkeypatch.setattr(circulars, "urlopen", download)
    result = CliRunner().invoke(collect.main, ["1", "3", *options])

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
        json.dumps(circular_record(2, body="wrong ID")).encode(),
    ],
)
def test_rejects_malformed_circulars(monkeypatch, payload):
    """Malformed source records fail with a circular-specific diagnostic."""
    monkeypatch.setattr(circulars, "urlopen", lambda *args, **kwargs: BytesIO(payload))
    result = CliRunner().invoke(collect.main, ["1", "2"])

    assert result.exit_code != 0
    assert not result.stdout
    assert "Could not read circular 1" in result.stderr


@pytest.mark.parametrize(
    "arguments", [["--", "-1", "2"], ["2", "2"], ["3", "2"], ["--min-diverse", "-1"], ["--seed", "bad"]]
)
def test_rejects_invalid_options_before_downloading(monkeypatch, arguments):
    """Invalid ranges and sampling options fail without network requests."""
    monkeypatch.setattr(collect, "read_circular_from_web", lambda *args, **kwargs: pytest.fail("Unexpected download"))

    assert CliRunner().invoke(collect.main, arguments).exit_code != 0
