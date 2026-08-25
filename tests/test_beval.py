"""Tests for the benchmark evaluation CLI."""

import json

from click.testing import CliRunner
import pytest

from scripts import beval


def write_jsonl(path, records):
    """Write RECORDS to PATH as JSONL."""
    path.write_text("".join(f"{json.dumps(record)}\n" for record in records))


def line(identifier, value, kind):
    """Return one line-label JSON object."""
    return {"id": identifier, "value": value, "kind": kind}


def circular(identifier, lines):
    """Return one circular line-label JSON object."""
    return {"circularId": identifier, "lines": lines}


def manifest_record(identifier, is_devel):
    """Return one benchmark split manifest record."""
    return {"circularId": identifier, "is_devel": is_devel}


def invoke(manifest, gold, predictions):
    """Run the split-aware line evaluator."""
    return CliRunner().invoke(beval.main, ["lines", str(manifest), str(gold), str(predictions)])


def labels(identifier, values_and_kinds):
    """Build labelled lines from VALUE_AND_KINDS pairs."""
    return beval.CircularLabels(
        id=identifier,
        lines=[
            beval.LabelledLine(id=line_id, value=value, kind=kind)
            for line_id, (value, kind) in enumerate(values_and_kinds)
        ],
        path=None,
        line_number=0,
    )


def test_evaluate_calculates_known_confusion_matrix_and_metrics():
    """The evaluator computes class and aggregate metrics from all matrix cells."""
    gold = [
        labels(1, [("a0", "authors"), ("a1", "authors"), ("a2", "authors"), ("t0", "table")]),
        labels(2, [("t1", "table"), ("o0", "other"), ("o1", "other"), ("o2", "other")]),
    ]
    predictions = [
        labels(2, [("t1", "table"), ("o0", "authors"), ("o1", "other"), ("o2", "other")]),
        labels(1, [("a0", "authors"), ("a1", "authors"), ("a2", "table"), ("t0", "other")]),
    ]

    evaluation = beval.evaluate(gold, predictions)

    assert evaluation.confusion == {
        "authors": {"authors": 2, "table": 1, "other": 0},
        "table": {"authors": 0, "table": 1, "other": 1},
        "other": {"authors": 1, "table": 0, "other": 2},
    }
    assert evaluation.metrics["authors"] == beval.ClassMetrics(2 / 3, 2 / 3, 2 / 3, 3)
    assert evaluation.metrics["table"] == beval.ClassMetrics(0.5, 0.5, 0.5, 2)
    assert evaluation.metrics["other"] == beval.ClassMetrics(2 / 3, 2 / 3, 2 / 3, 3)
    assert evaluation.accuracy == 0.625
    assert evaluation.macro.precision == pytest.approx(11 / 18)
    assert evaluation.weighted == beval.ClassMetrics(0.625, 0.625, 0.625, 8)


def test_lines_prints_independent_development_and_validation_reports(tmp_path):
    """Each split has its own metrics with no combined report."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(1, True), manifest_record(2, False)])
    write_jsonl(gold, [circular(1, [line(0, "A", "authors")]), circular(2, [line(0, "T", "table")])])
    write_jsonl(predictions, [circular(2, [line(0, "T", "table")]), circular(1, [line(0, "A", "authors")])])

    result = invoke(manifest, gold, predictions)

    assert result.exit_code == 0
    assert "# Development line classification evaluation" in result.stdout
    assert "# Validation line classification evaluation" in result.stdout
    assert result.stdout.count("- Expected: 1 circular, 1 line") == 2
    assert result.stdout.count("- Successful coverage: 1/1 circulars (100.0%), 1/1 lines (100.0%)") == 2
    assert "# Line classification evaluation" not in result.stdout
    assert "| gold \\ predicted | authors | table | other |" in result.stdout
    assert "missing |" not in result.stdout


def test_lines_warns_about_partial_coverage_and_lists_absent_ids(tmp_path):
    """Absent records do not affect metrics but are prominent in split coverage."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(1, True), manifest_record(2, True), manifest_record(3, False)])
    write_jsonl(
        gold,
        [
            circular(1, [line(0, "A", "authors")]),
            circular(2, [line(0, "T", "table")]),
            circular(3, [line(0, "O", "other")]),
        ],
    )
    write_jsonl(predictions, [circular(1, [line(0, "A", "authors")])])

    result = invoke(manifest, gold, predictions)

    assert result.exit_code == 0
    assert "> **Warning: partial prediction coverage.**" in result.stdout
    assert "- Successful coverage: 1/2 circulars (50.0%), 1/2 lines (50.0%)" in result.stdout
    assert "- Absent predictions: 1 circular, 1 line" in result.stdout
    assert "## Absent circulars\n\n2" in result.stdout
    assert "# Validation line classification evaluation" in result.stdout
    assert "Not evaluated: no successful predictions." in result.stdout


def test_lines_marks_an_absent_split_as_not_evaluated(tmp_path):
    """A prediction file may omit every record from one split."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(1, True), manifest_record(2, False)])
    write_jsonl(gold, [circular(1, [line(0, "A", "authors")]), circular(2, [line(0, "T", "table")])])
    write_jsonl(predictions, [circular(1, [line(0, "A", "authors")])])

    result = invoke(manifest, gold, predictions)

    assert result.exit_code == 0
    assert "# Validation line classification evaluation" in result.stdout
    assert "- Successful coverage: 0/1 circulars (0.0%), 0/1 lines (0.0%)" in result.stdout
    assert "Not evaluated: no successful predictions." in result.stdout
    validation_report = result.stdout.split("# Validation line classification evaluation", maxsplit=1)[1]
    assert "## Absent circulars" not in validation_report


def test_lines_reports_absent_and_null_predictions_outside_metrics(tmp_path):
    """Absent and null records reduce coverage without becoming classification errors."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(7, True), manifest_record(8, True), manifest_record(9, True)])
    write_jsonl(
        gold,
        [
            circular(7, [line(0, "A", "authors"), line(1, "T", "table")]),
            circular(8, [line(0, "O", "other")]),
            circular(9, [line(0, "V", "other")]),
        ],
    )
    write_jsonl(predictions, [circular(8, [line(0, "O", "other")]), circular(7, None)])

    result = invoke(manifest, gold, predictions)

    assert result.exit_code == 0
    assert "- Successful coverage: 1/3 circulars (33.3%), 1/4 lines (25.0%)" in result.stdout
    assert "- Absent predictions: 1 circular, 1 line" in result.stdout
    assert "- Failed predictions: 1 circular, 2 lines" in result.stdout
    assert "- Accuracy at 25.0% line coverage: 1.000" in result.stdout
    assert "| other | 0 | 0 | 1 |" in result.stdout


@pytest.mark.parametrize("is_devel", [None, "true", 1])
def test_lines_rejects_non_boolean_manifest_assignments(tmp_path, is_devel):
    """A manifest assignment must be a real boolean."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(1, is_devel)])
    write_jsonl(gold, [circular(1, [line(0, "A", "authors")])])
    write_jsonl(predictions, [])

    result = invoke(manifest, gold, predictions)

    assert result.exit_code != 0
    assert "is_devel must be a boolean" in result.output


def test_lines_rejects_invalid_manifest_and_prediction_ids(tmp_path):
    """Manifest IDs must be unique and known predictions must be in the manifest."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(manifest, [manifest_record(1, True), manifest_record(1, False)])
    write_jsonl(gold, [circular(1, [line(0, "A", "authors")])])
    write_jsonl(predictions, [])
    duplicate_manifest = invoke(manifest, gold, predictions)

    write_jsonl(manifest, [manifest_record(2, True)])
    missing_gold = invoke(manifest, gold, predictions)

    write_jsonl(manifest, [manifest_record(1, True)])
    write_jsonl(predictions, [circular(2, [line(0, "A", "authors")])])
    unknown_prediction = invoke(manifest, gold, predictions)

    assert duplicate_manifest.exit_code != 0
    assert "duplicate circularId 1" in duplicate_manifest.output
    assert missing_gold.exit_code != 0
    assert "circularId 2 is not in the gold labels" in missing_gold.output
    assert unknown_prediction.exit_code != 0
    assert "circularId 2 is not in the manifest" in unknown_prediction.output


def test_lines_preserves_label_validation(tmp_path):
    """Non-null predictions still need the exact gold line IDs and values."""
    manifest = tmp_path / "manifest.jsonl"
    gold = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    expected = [line(0, "A", "authors"), line(1, "B", "other")]
    write_jsonl(manifest, [manifest_record(1, True)])
    write_jsonl(gold, [circular(1, expected)])

    write_jsonl(predictions, [circular(1, [line(0, "A", "authors")])])
    missing = invoke(manifest, gold, predictions)
    write_jsonl(predictions, [circular(1, [*expected, line(2, "C", "other")])])
    additional = invoke(manifest, gold, predictions)
    write_jsonl(predictions, [circular(1, [line(0, "Changed", "authors"), line(1, "B", "other")])])
    changed = invoke(manifest, gold, predictions)

    assert missing.exit_code != 0
    assert "missing line IDs [1]" in missing.output
    assert additional.exit_code != 0
    assert "additional line IDs [2]" in additional.output
    assert changed.exit_code != 0
    assert "different value" in changed.output
