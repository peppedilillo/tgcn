"""Tests for benchmark manifest metadata and source identity."""

import json

from click.testing import CliRunner
import pytest

from gcn_circular_tools import manifest


def test_manifest_record_round_trip():
    """Readers can recover typed metadata from a serialized manifest record."""
    record = manifest.ManifestRecord(
        circularId=2,
        subject="A subject",
        createdOn=1234567890000,
        submitter="A submitter",
        eventId="An event",
        is_curated=True,
    )

    assert manifest.ManifestRecord.model_validate_json(record.model_dump_json()) == record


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

    result = CliRunner().invoke(manifest.main, [str(randomized), "--curated", str(curated)])

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert [(row["circularId"], row["is_curated"]) for row in records] == [(3, False), (2, True), (1, True)]


def test_omits_missing_source_metadata(tmp_path):
    """Minimal circulars keep absent metadata out of the serialized record."""
    source = tmp_path / "source.jsonl"
    write_jsonl(source, [{"circularId": 1}])

    result = CliRunner().invoke(manifest.main, [str(source)])

    assert result.exit_code == 0
    assert json.loads(result.stdout) == {"circularId": 1, "eventId": None, "is_curated": False}


@pytest.mark.parametrize(
    "metadata", [{"subject": 123}, {"createdOn": "123"}, {"submitter": []}, {"eventId": False}]
)
def test_rejects_invalid_metadata_before_emitting_output(tmp_path, metadata):
    """Metadata validation errors identify the source record."""
    source = tmp_path / "source.jsonl"
    write_jsonl(source, [{"circularId": 1}, {"circularId": 2, **metadata}])

    result = CliRunner().invoke(manifest.main, [str(source)])

    assert result.exit_code != 0
    assert not result.stdout
    assert f"{source}:2:" in result.stderr


@pytest.mark.parametrize("randomized_ids,curated_ids", [([1, 1], []), ([1], [2, 2]), ([1], [1])])
def test_rejects_duplicate_ids_before_emitting_output(tmp_path, randomized_ids, curated_ids):
    """Duplicates in either source or across sources cannot produce a manifest."""
    randomized, curated = tmp_path / "randomized.jsonl", tmp_path / "curated.jsonl"
    write_jsonl(randomized, [{"circularId": i} for i in randomized_ids])
    write_jsonl(curated, [{"circularId": i} for i in curated_ids])

    result = CliRunner().invoke(manifest.main, [str(randomized), "--curated", str(curated)])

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
