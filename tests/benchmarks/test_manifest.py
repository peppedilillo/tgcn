"""Tests for benchmark manifest metadata and source identity."""

import json

from click.testing import CliRunner
import pytest

from gcn_circular_tools.benchmarks import manifest


def write_jsonl(path, records):
    path.write_text("".join(json.dumps(record) + "\n" for record in records))


def test_projects_source_metadata_without_curated_input(tmp_path):
    """The randomized corpus alone produces compact metadata in source order."""
    source = tmp_path / "randomized.jsonl"
    record = {"circularId": 2, "subject": "A subject", "createdOn": 1234567890000, "submitter": "A submitter"}
    write_jsonl(source, [{**record, "body": "Not included"}, {**record, "circularId": 1, "eventId": "An event"}])

    result = CliRunner().invoke(manifest.main, [str(source)])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
        {**record, "is_curated": False, "eventId": None},
        {**record, "circularId": 1, "is_curated": False, "eventId": "An event"},
    ]


def test_appends_curated_circulars_in_source_order(tmp_path):
    """Curated provenance is assigned from the input file, not the event ID."""
    randomized, curated = tmp_path / "randomized.jsonl", tmp_path / "curated.jsonl"
    write_jsonl(randomized, [{"circularId": 3, "eventId": "shared"}])
    write_jsonl(curated, [{"circularId": 2, "eventId": "shared"}, {"circularId": 1}])

    result = CliRunner().invoke(manifest.main, [str(randomized), "--curated-benchmark", str(curated)])

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert [(row["circularId"], row["is_curated"]) for row in records] == [(3, False), (2, True), (1, True)]


@pytest.mark.parametrize("randomized_ids,curated_ids", [([1, 1], []), ([1], [2, 2]), ([1], [1])])
def test_rejects_duplicate_ids_before_emitting_output(tmp_path, randomized_ids, curated_ids):
    """Duplicates in either source or across sources cannot produce a manifest."""
    randomized, curated = tmp_path / "randomized.jsonl", tmp_path / "curated.jsonl"
    write_jsonl(randomized, [{"circularId": i} for i in randomized_ids])
    write_jsonl(curated, [{"circularId": i} for i in curated_ids])

    result = CliRunner().invoke(manifest.main, [str(randomized), "--curated-benchmark", str(curated)])

    assert result.exit_code != 0
    assert not result.stdout
    assert "duplicate circularId" in result.stderr


@pytest.mark.parametrize("content", ["broken", "[]", "{}", '{"circularId":true}'])
def test_rejects_malformed_input(tmp_path, content):
    """Invalid records retain their source path and line in the diagnostic."""
    source = tmp_path / "source.jsonl"
    source.write_text(content)

    result = CliRunner().invoke(manifest.main, [str(source)])

    assert result.exit_code != 0
    assert f"{source}:1:" in result.stderr
