"""Tests for the benchmark template CLI."""

import json

from click.testing import CliRunner

from scripts import btemplates


def write_jsonl(path, lines):
    """Write raw JSONL LINES to PATH."""
    path.write_text("\n".join(lines))


def test_reports_writes_empty_template_for_each_manifest_record(tmp_path):
    """The reports subcommand preserves manifest order and ignores other fields."""
    manifest = tmp_path / "manifest.jsonl"
    write_jsonl(
        manifest,
        [
            json.dumps({"circularId": 2, "eventId": "event-b"}),
            "",
            json.dumps({"circularId": 1, "is_devel": True}),
        ],
    )

    result = CliRunner().invoke(btemplates.main, ["reports", str(manifest)])

    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        '{"circularId":2,"reports":null}',
        '{"circularId":1,"reports":null}',
    ]


def test_reports_rejects_missing_or_non_integer_circular_id(tmp_path):
    """A report template requires an integer circular ID on every line."""
    manifest = tmp_path / "manifest.jsonl"

    write_jsonl(manifest, [json.dumps({"eventId": "event-a"})])
    missing = CliRunner().invoke(btemplates.main, ["reports", str(manifest)])

    write_jsonl(manifest, [json.dumps({"circularId": True})])
    boolean = CliRunner().invoke(btemplates.main, ["reports", str(manifest)])

    assert missing.exit_code != 0
    assert "circularId must be an integer" in missing.output
    assert boolean.exit_code != 0
    assert "circularId must be an integer" in boolean.output


def test_reports_rejects_invalid_manifest_json(tmp_path):
    """Malformed manifest JSON is shown as a command error."""
    manifest = tmp_path / "manifest.jsonl"
    write_jsonl(manifest, ["not json"])

    result = CliRunner().invoke(btemplates.main, ["reports", str(manifest)])

    assert result.exit_code != 0
    assert f"Could not read {manifest}:1:" in result.output
    assert "Traceback" not in result.output
