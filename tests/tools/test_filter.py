"""Tests for selecting a benchmark from JSONL input."""

import json

from _collect_samples import circular_from_record
from _collect_samples import circular_record
from _collect_samples import sample_records
from click.testing import CliRunner
import pytest

from gcn_circular_tools import collect
from gcn_circular_tools import filter


@pytest.fixture
def corpus():
    """Provide source records as JSONL, including duplicate bodies."""
    return "\n".join(json.dumps(record) for record in sample_records())


def test_dedups_keeps_first_record(corpus):
    """The selected JSONL retains all source fields and the first repeated body."""
    result = CliRunner().invoke(filter.main, [], input=corpus)

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert {row["circularId"] for row in records} == {1, 2, 4, 5}
    assert all(row == sample_records()[row["circularId"] - 1] for row in records)
    assert "Removed 1 circulars with duplicate body." in result.stderr


def test_selection_is_repeatable(corpus):
    """Identical downloads and seeds produce identical JSONL in the same order."""
    runner = CliRunner()
    first = runner.invoke(filter.main, ["--seed", "7", "--diverse", "1"], input=corpus)
    second = runner.invoke(filter.main, ["--seed", "7", "--diverse", "1"], input=corpus)

    assert first.exit_code == second.exit_code == 0
    assert first.stdout == second.stdout


def test_lower_diversity_benchmark_is_a_subset(corpus):
    """Increasing the target adds records without replacing existing ones."""
    runner = CliRunner()
    lower = runner.invoke(filter.main, ["--diverse", "1"], input=corpus)
    higher = runner.invoke(filter.main, ["--diverse", "2"], input=corpus)

    assert lower.exit_code == higher.exit_code == 0
    lower_ids = {row["circularId"] for row in map(json.loads, lower.stdout.splitlines())}
    higher_ids = {row["circularId"] for row in map(json.loads, higher.stdout.splitlines())}
    assert lower_ids < higher_ids


@pytest.mark.parametrize("event_id", [{}, {"eventId": None}], ids=["missing", "null"])
def test_selection_skips_missing_event_ids(event_id):
    """Circulars without an event ID do not count toward event diversity."""
    missing = circular_record(1)
    del missing["eventId"]
    missing.update(event_id)
    circulars = [circular_from_record(missing), circular_from_record(circular_record(2))]

    assert filter.select_diverse(circulars, "eventId", 2) == circulars[1:]


@pytest.mark.parametrize("event_id", [{}, {"eventId": None}], ids=["missing", "null"])
def test_count_diverse_skips_missing_event_ids(event_id):
    """Absent event IDs do not increase the number of distinct events."""
    missing = circular_record(1)
    del missing["eventId"]
    missing.update(event_id)
    circulars = [circular_from_record(missing), circular_from_record(circular_record(2))]

    assert filter.count_diverse("eventId", circulars) == 1


@pytest.mark.parametrize("payload", ["bad json", "[]", '{"circularId":1}'])
def test_rejects_malformed_input_without_partial_output(payload):
    """A malformed later record reports its line and emits no benchmark."""
    source = json.dumps(circular_record(1)) + "\n\n" + payload

    result = CliRunner().invoke(filter.main, input=source)

    assert result.exit_code != 0
    assert not result.stdout
    assert "Could not read <stdin>:3:" in result.stderr


@pytest.mark.parametrize("source", ["", " \n\n"])
def test_rejects_empty_input(source):
    """An empty upstream command cannot produce a successful benchmark."""
    result = CliRunner().invoke(filter.main, input=source)

    assert result.exit_code != 0
    assert not result.stdout
    assert "No circulars found in stdin." in result.stderr


def test_preserves_unicode_separators_in_body():
    """Unicode line separators inside JSON strings are part of the body."""
    record = circular_record(1, body="first\u0085second\u2028third\u2029last")

    result = CliRunner().invoke(filter.main, input=json.dumps(record, ensure_ascii=False))

    assert result.exit_code == 0
    assert json.loads(result.stdout) == record


def test_ignores_blank_input_lines():
    """Blank lines between records are ignored without changing their fields."""
    record = circular_record(1)

    result = CliRunner().invoke(filter.main, input="\n" + json.dumps(record) + "\n\n")

    assert result.exit_code == 0
    assert json.loads(result.stdout) == record


def test_zero_diversity_produces_empty_benchmark(corpus):
    """A zero target selects no records from valid nonempty input."""
    result = CliRunner().invoke(filter.main, ["--diverse", "0"], input=corpus)

    assert result.exit_code == 0
    assert not result.stdout


@pytest.mark.parametrize("options", [["--diverse", "-1"], ["--seed", "bad"]])
def test_rejects_invalid_selection_options(options, corpus):
    """Selection options are validated by the filter command."""
    result = CliRunner().invoke(filter.main, options, input=corpus)

    assert result.exit_code != 0
    assert not result.stdout


def test_collect_output_can_be_filtered(monkeypatch):
    """The two commands compose into the existing benchmark selection."""
    records = sample_records()
    monkeypatch.setattr(
        collect,
        "read_circular_from_web",
        lambda identifier, **kwargs: circular_from_record(records[identifier - 1]),
    )
    runner = CliRunner()

    collected = runner.invoke(collect.main, ["1", "6"])
    filtered = runner.invoke(filter.main, input=collected.stdout)

    assert collected.exit_code == filtered.exit_code == 0
    expected = filter.build_benchmark(
        filter.remove_duplicate_bodies([circular_from_record(record) for record in records]), 100, 42
    )
    assert [json.loads(line) for line in filtered.stdout.split("\n") if line] == [
        json.loads(circular._to_json()) for circular in expected
    ]
