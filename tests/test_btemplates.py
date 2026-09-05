"""Tests for the benchmark template CLI."""

import json

from click.testing import CliRunner

from scripts import btemplates


def write_jsonl(path, lines):
    """Write raw JSONL LINES to PATH."""
    path.write_text("\n".join(lines))


def test_quantities_write_empty_template_for_each_manifest_record(tmp_path):
    """The quantities subcommand preserves manifest order and ignores other fields."""
    manifest = tmp_path / "manifest.jsonl"
    write_jsonl(
        manifest,
        [
            json.dumps({"circularId": 2, "eventId": "event-b"}),
            "",
            json.dumps({"circularId": 1, "is_devel": True}),
        ],
    )

    result = CliRunner().invoke(btemplates.main, ["quantities", str(manifest)])

    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        '{"circularId":2,"quantities":null}',
        '{"circularId":1,"quantities":null}',
    ]


def test_quantities_reject_missing_or_non_integer_circular_id(tmp_path):
    """A quantity template requires an integer circular ID on every line."""
    manifest = tmp_path / "manifest.jsonl"

    write_jsonl(manifest, [json.dumps({"eventId": "event-a"})])
    missing = CliRunner().invoke(btemplates.main, ["quantities", str(manifest)])

    write_jsonl(manifest, [json.dumps({"circularId": True})])
    boolean = CliRunner().invoke(btemplates.main, ["quantities", str(manifest)])

    assert missing.exit_code != 0
    assert "circularId must be an integer" in missing.output
    assert boolean.exit_code != 0
    assert "circularId must be an integer" in boolean.output


def test_quantities_reject_invalid_manifest_json(tmp_path):
    """Malformed manifest JSON is shown as a command error."""
    manifest = tmp_path / "manifest.jsonl"
    write_jsonl(manifest, ["not json"])

    result = CliRunner().invoke(btemplates.main, ["quantities", str(manifest)])

    assert result.exit_code != 0
    assert f"Could not read {manifest}:1:" in result.output
    assert "Traceback" not in result.output


def test_lines_writes_manifest_circulars_in_order(tmp_path):
    """Line templates preserve manifest order and every body line."""
    manifest = tmp_path / "manifest.jsonl"
    first_source = tmp_path / "first.jsonl"
    second_source = tmp_path / "second.jsonl"
    write_jsonl(manifest, [json.dumps({"circularId": 2}), json.dumps({"circularId": 1})])
    write_jsonl(first_source, [json.dumps({"circularId": 1, "body": "first\n\nthird"})])
    write_jsonl(second_source, [json.dumps({"circularId": 2, "body": "only line"})])

    result = CliRunner().invoke(btemplates.main, ["lines", str(manifest), str(first_source), str(second_source)])

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
        {
            "circularId": 2,
            "lines": [{"id": 0, "kind": None, "value": "only line"}],
        },
        {
            "circularId": 1,
            "lines": [
                {"id": 0, "kind": None, "value": "first"},
                {"id": 1, "kind": None, "value": ""},
                {"id": 2, "kind": None, "value": "third"},
            ],
        },
    ]


def test_lines_rejects_missing_circular_source(tmp_path):
    """Every manifest circular must be available in the supplied sources."""
    manifest = tmp_path / "manifest.jsonl"
    source = tmp_path / "circulars.jsonl"
    write_jsonl(manifest, [json.dumps({"circularId": 1})])
    write_jsonl(source, [json.dumps({"circularId": 2, "body": "A body"})])

    result = CliRunner().invoke(btemplates.main, ["lines", str(manifest), str(source)])

    assert result.exit_code != 0
    assert "circularId 1 is not in the circular sources" in result.output


def test_lines_rejects_invalid_or_duplicate_source_circulars(tmp_path):
    """Each source circular needs one ID and one string body."""
    manifest = tmp_path / "manifest.jsonl"
    source = tmp_path / "circulars.jsonl"
    write_jsonl(manifest, [json.dumps({"circularId": 1})])

    write_jsonl(source, [json.dumps({"circularId": 1})])
    invalid_body = CliRunner().invoke(btemplates.main, ["lines", str(manifest), str(source)])

    write_jsonl(
        source,
        [
            json.dumps({"circularId": 1, "body": "One"}),
            json.dumps({"circularId": 1, "body": "Two"}),
        ],
    )
    duplicate = CliRunner().invoke(btemplates.main, ["lines", str(manifest), str(source)])

    assert invalid_body.exit_code != 0
    assert "body must be a string" in invalid_body.output
    assert duplicate.exit_code != 0
    assert "duplicate circularId 1" in duplicate.output
