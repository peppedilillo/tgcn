"""Pure annotation inspection and revision-aware saving."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from types import SimpleNamespace

from _review_samples import annotation
from _review_samples import raw_magnitude
from _review_samples import store
import pytest

from gcn_circular_tools._review.inspection import compare
from gcn_circular_tools._review.inspection import differences
from gcn_circular_tools._review.inspection import inspect_quantities
from gcn_circular_tools._review.inspection import to_payload
from gcn_circular_tools._review.store import InvalidDraft
from gcn_circular_tools._review.store import InvalidInput
from gcn_circular_tools._review.store import MissingRecord
from gcn_circular_tools._review.store import RevisionConflict


@pytest.mark.parametrize(
    "change",
    [
        lambda raw: raw.update(type="future_quantity"),
        lambda raw: raw.update(future_field=1),
        lambda raw: raw.pop("value"),
    ],
)
def test_old_schema_records_remain_inspectable(change):
    raw = raw_magnitude()
    change(raw)
    result = compare(annotation([raw]), annotation())
    assert result.label.items[0].raw == raw
    assert result.label.diagnostics
    assert not result.label.valid


def test_reported_differences_survive_normalized_equality():
    left = raw_magnitude()
    right = deepcopy(left)
    right["value"]["text"] = "20.10"
    result = compare(annotation([left]), annotation([right]))
    assert result.rows[0]["state"] == "exact"
    assert result.rows[0]["differences"]


def test_ambiguous_group_includes_unmatched_candidates():
    result = compare(annotation([raw_magnitude("g")]), annotation([raw_magnitude("r"), raw_magnitude("i")]))
    assert result.rows == [{"state": "ambiguous", "labels": [0], "predictions": [0, 1], "differences": []}]


def test_missing_field_is_different_from_null():
    assert differences({}, {"value": None}) == [{"path": '$["value"]', "kind": "added", "after": None}]


def test_nested_array_diff_preserves_scalar_types():
    assert differences({"a": [1]}, {"a": [True]}) == [
        {"path": '$["a"][0]', "kind": "changed", "before": 1, "after": True},
    ]


@pytest.mark.parametrize("field,value", [("segment_id", 99), ("text", "21.9")])
def test_source_inconsistency_blocks_validation(field, value):
    raw = raw_magnitude()
    raw["value"][field] = value
    result = inspect_quantities([raw], annotation()["segments"], 2026)
    assert not result.valid
    assert any(item["path"] == f"quantities[0].value.{field}" for item in result.diagnostics)


def test_duplicate_segment_ids_block_validation():
    result = inspect_quantities([raw_magnitude()], annotation()["segments"] * 2, 2026)
    assert not result.valid
    assert "Duplicate" in result.diagnostics[0]["message"]


def test_normalizer_failure_does_not_block_save(store, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("normalizer changed")

    monkeypatch.setattr("gcn_circular_tools._review.inspection.normalized.normalize", broken)
    result = store.save(1, json.dumps([raw_magnitude("r")]), store.load_snapshot().revision)
    assert result["label"]["quantities"][0]["band"] == "r"
    assert result["comparison"].label.valid
    assert result["comparison"].label.diagnostics[0]["level"] == "warning"


def test_untouched_invalid_quantity_blocks_whole_circular_save(store):
    invalid = raw_magnitude()
    invalid["future_field"] = True
    store.labels_path.write_text(json.dumps(annotation([raw_magnitude(), invalid])))
    before = store.labels_path.read_bytes()
    with pytest.raises(InvalidDraft):
        store.save(1, json.dumps([raw_magnitude("r"), invalid]), store.load_snapshot().revision)
    assert store.labels_path.read_bytes() == before


def test_save_preserves_other_lines_and_record_metadata(store):
    before = store.labels_path.read_bytes().splitlines(keepends=True)
    result = store.save(1, json.dumps([raw_magnitude("r")]), store.load_snapshot().revision)
    after = store.labels_path.read_bytes().splitlines(keepends=True)
    assert after[1:] == before[1:]
    assert after[0].endswith(b"\r\n")
    assert result["label"]["metadata"] == {"keep": True}
    assert result["label"]["quantities"] == [raw_magnitude("r")]


def test_save_does_not_insert_model_defaults(store):
    raw = raw_magnitude()
    raw.pop("type")
    result = store.save(1, json.dumps([raw]), store.load_snapshot().revision)
    assert "type" not in result["label"]["quantities"][0]


def test_external_change_causes_conflict(store):
    revision = store.load_snapshot().revision
    store.labels_path.write_bytes(store.labels_path.read_bytes() + b"\n")
    before = store.labels_path.read_bytes()
    with pytest.raises(RevisionConflict):
        store.save(1, "[]", revision)
    assert store.labels_path.read_bytes() == before


def test_failed_replace_keeps_file_and_cleans_temporary(store, monkeypatch):
    before = store.labels_path.read_bytes()
    entries = set(store.labels_path.parent.iterdir())

    def fail(*args):
        raise OSError("write failed")

    monkeypatch.setattr("gcn_circular_tools._review.store.os.replace", fail)
    with pytest.raises(OSError, match="write failed"):
        store.save(1, "[]", store.load_snapshot().revision)
    assert store.labels_path.read_bytes() == before
    assert set(store.labels_path.parent.iterdir()) == entries


def test_null_label_can_be_repaired_to_empty(store):
    record = annotation()
    record["quantities"] = None
    store.labels_path.write_text(json.dumps(record))
    snapshot = store.load_snapshot()
    assert store.record(snapshot, 1)["editable"]
    assert store.save(1, "[]", snapshot.revision)["label"]["quantities"] == []


def test_missing_and_null_predictions_are_explicit():
    null_prediction = annotation()
    null_prediction["quantities"] = None
    for prediction in (None, null_prediction):
        result = compare(annotation(), prediction)
        assert not result.prediction.valid
        assert result.rows[0]["state"] == "label only"


def test_prediction_uses_its_own_source_segments():
    prediction = annotation()
    prediction["segments"][0]["value"] = "different source"
    result = compare(annotation(), prediction)
    assert result.label.valid
    assert not result.prediction.valid


def test_duplicate_record_ids_are_rejected(store):
    store.labels_path.write_text(json.dumps(annotation()) + "\n" + json.dumps(annotation()))
    with pytest.raises(InvalidInput, match="duplicate circularId"):
        store.load_snapshot()


def test_missing_label_is_read_only(store):
    store.labels_path.write_text("")
    snapshot = store.load_snapshot()
    assert not store.record(snapshot, 1)["editable"]
    with pytest.raises(MissingRecord):
        store.save(1, "[]", snapshot.revision)


def test_summaries_include_split_and_missing_predictions(store):
    result = store.summaries(store.load_snapshot())
    assert [row["dataset"] for row in result] == ["devel", "valid"]
    assert not result[0]["different"]
    assert result[1]["different"]


def test_editor_text_preserves_large_integers():
    raw = raw_magnitude()
    raw["future_field"] = 9007199254740993
    result = to_payload(compare(annotation([raw]), annotation()))
    assert json.loads(result["label"]["items"][0]["text"])["future_field"] == 9007199254740993


def test_invalid_json_draft_produces_diagnostic(store):
    snapshot = store.load_snapshot()
    result, _ = store.validate(snapshot, 1, '[{"value":', snapshot.revision)
    assert not result["valid"]
    assert result["diagnostics"][0]["path"] == "quantities"


def test_validation_rejects_changed_source(store):
    snapshot = store.load_snapshot()
    store.labels_path.write_text(json.dumps(annotation([])))
    with pytest.raises(RevisionConflict):
        store.validate(store.load_snapshot(), 1, "[]", snapshot.revision)


def test_validation_reports_the_selected_quantity_type():
    raw = raw_magnitude()
    raw["value"]["text"] = "invalid"
    result = inspect_quantities([raw], annotation()["segments"], 2026)
    paths = [item["path"] for item in result.diagnostics]
    assert any(path.startswith("quantities[0].value") for path in paths)
    assert not any("geometry" in path for path in paths)


def test_unknown_normalized_structure_remains_inspectable(monkeypatch):
    monkeypatch.setattr(
        "gcn_circular_tools._review.inspection.normalized.normalize", lambda *args, **kwargs: SimpleNamespace(value=[])
    )
    result = compare(annotation(), annotation())
    assert result.label.valid
    assert result.label.items[0].normalized is None
    assert result.label.diagnostics[0]["level"] == "warning"


def test_each_quantity_is_normalized_once_during_validation(store, monkeypatch):
    from gcn_circular_tools._review import inspection

    original = inspection.normalized.normalize
    calls = []

    def normalize(raw, **kwargs):
        calls.append(raw)
        return original(raw, **kwargs)

    monkeypatch.setattr(inspection.normalized, "normalize", normalize)
    snapshot = store.load_snapshot()
    store.validate(snapshot, 1, json.dumps([raw_magnitude()]), snapshot.revision)
    assert len(calls) == 2  # One draft quantity and one prediction.


def test_two_saves_with_same_revision_cannot_both_succeed(store):
    revision = store.load_snapshot().revision

    def save(band):
        try:
            store.save(1, json.dumps([raw_magnitude(band)]), revision)
            return "saved"
        except RevisionConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, ["r", "i"]))
    assert sorted(results) == ["conflict", "saved"]


def test_snapshot_read_is_stable_after_file_changes(store):
    snapshot = store.load_snapshot()
    store.labels_path.write_text(json.dumps(annotation([])))
    assert store.record(snapshot, 1)["label"]["quantities"] == [raw_magnitude()]
    assert store.record(store.load_snapshot(), 1)["label"]["quantities"] == []
