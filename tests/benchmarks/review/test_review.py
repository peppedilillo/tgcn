"""Pure annotation inspection and revision-aware saving."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import fcntl
import json
import multiprocessing
from types import SimpleNamespace

from _review_samples import annotation
from _review_samples import raw_magnitude
from _review_samples import save_after_signal
from _review_samples import store
from _reported_samples import localization
import pytest

from gcn_circular_tools.benchmarks._review.inspection import compare
from gcn_circular_tools.benchmarks._review.inspection import differences
from gcn_circular_tools.benchmarks._review.inspection import inspect_quantities
from gcn_circular_tools.benchmarks._review.inspection import to_payload
from gcn_circular_tools.benchmarks._review.store import InvalidDraft
from gcn_circular_tools.benchmarks._review.store import InvalidInput
from gcn_circular_tools.benchmarks._review.store import MissingRecord
from gcn_circular_tools.benchmarks._review.store import RevisionConflict
from gcn_circular_tools.benchmarks._review.store import _exclusive_lock
from gcn_circular_tools._display import QUANTITY_COLOR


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


@pytest.mark.parametrize("change", ["same", "different", "missing"])
@pytest.mark.parametrize("form", ["circle", "ellipse", "mixture"])
def test_review_compares_separate_systematics(change, form):
    raw = localization(0).model_dump(mode="json")
    raw["value"].update(
        kind="circle-with-radial-systematic",
        radius={"text": "1", "segment_id": 0},
        radius_unit="degree",
        level=None,
        error_role="statistical",
        systematic_error={"text": "0.1", "segment_id": 0},
        systematic_unit="degree",
    )
    value = raw["value"]
    if form == "ellipse":
        value.update(
            kind="ellipse-with-radial-systematic",
            semi_major=value.pop("radius"),
            semi_major_unit=value.pop("radius_unit"),
            semi_minor={"text": "0.2", "segment_id": 0},
            semi_minor_unit="degree",
            rotation=None,
            systematic_level={"kind": "percent", "value": {"text": "90", "segment_id": 0}},
        )
    elif form == "mixture":
        value["kind"] = "circle-with-systematic-mixture"
        del value["systematic_error"], value["systematic_unit"]
        value["systematics"] = [
            {
                "systematic_error": {"text": error, "segment_id": 0},
                "systematic_unit": "degree",
                "weight": {"kind": "percent", "value": {"text": weight, "segment_id": 0}},
            }
            for error, weight in [("0.1", "52"), ("0.2", "47")]
        ]
    left = annotation([raw])
    left["segments"][0]["value"] = "Position 1, 2; radius 1 deg; systematic 0.1 or 0.2 deg; 90%, 52%, 47%."
    right = deepcopy(left)
    value = right["quantities"][0]["value"]
    if change == "different":
        term = value["systematics"][0] if form == "mixture" else value
        term["systematic_error"]["text"] = "0.2"
    elif change == "missing":
        value["kind"] = "ellipse" if form == "ellipse" else "circle"
        for name in ("systematics", "systematic_error", "systematic_unit", "systematic_level"):
            value.pop(name, None)

    payload = to_payload(compare(left, right))

    assert payload["label"]["diagnostics"] == []
    assert payload["prediction"]["diagnostics"] == []
    systematics = payload["label"]["items"][0]["normalized"]["systematics"]
    if form == "mixture":
        assert systematics == {
            "$type": "SystematicMixture",
            "components": [
                {"$type": "SystematicMixtureComponent", "error": "0.1", "weight": "52"},
                {"$type": "SystematicMixtureComponent", "error": "0.2", "weight": "47"},
            ],
        }
    else:
        assert systematics == {
            "$type": "RadialSystematic",
            "error": "0.1",
            "confidence": {"$type": "Confidence", "kind": "percent", "value": "90"} if form == "ellipse" else None,
        }
    row = payload["rows"][0]
    assert row["state"] == ("exact" if change == "same" else "central")
    if change != "same":
        assert any("systematics" in item["path"] for item in row["normalized_differences"])


def test_comparison_payload_uses_standard_quantity_colors():
    payload = to_payload(compare(annotation(), annotation()))
    assert payload["label"]["items"][0]["color"] == QUANTITY_COLOR["magnitude"]
    assert payload["prediction"]["items"][0]["color"] == QUANTITY_COLOR["magnitude"]


def test_comparison_payload_includes_reported_and_normalized_differences():
    payload = to_payload(compare(annotation([raw_magnitude("g")]), annotation([raw_magnitude("r")])))
    row = payload["rows"][0]
    assert row["reported_differences"] == [
        {"path": '$["band"]', "kind": "changed", "before_text": '"g"', "after_text": '"r"'},
    ]
    assert any(item["path"] == '$["band"]' for item in row["normalized_differences"])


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

    monkeypatch.setattr("gcn_circular_tools.benchmarks._review.inspection.normalized.normalize", broken)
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


def test_save_escapes_unicode_line_separators(store):
    separators = "\u2028\u2029\u0085"
    first = annotation()
    first["metadata"] = {"separators": separators}
    unrelated = json.dumps(annotation(identifier=2), separators=(",", ":")).encode()
    store.labels_path.write_bytes(json.dumps(first).encode() + b"\r\n\r\n" + unrelated)
    before = store.labels_path.read_bytes().splitlines(keepends=True)

    result = store.save(1, json.dumps([raw_magnitude("r")]), store.load_snapshot().revision)

    saved = store.labels_path.read_bytes()
    after = saved.splitlines(keepends=True)
    assert result["label"]["metadata"] == {"separators": separators}
    assert store.load_snapshot().records[1]["metadata"] == {"separators": separators}
    assert b"\\u2028\\u2029\\u0085" in saved
    assert after[0].endswith(b"\r\n")
    assert after[1:] == before[1:]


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


def test_failed_replace_releases_lock_and_cleans_temporary(store, monkeypatch):
    before = store.labels_path.read_bytes()
    entries = set(store.labels_path.parent.iterdir())

    def fail(*args):
        raise OSError("write failed")

    revision = store.load_snapshot().revision
    with monkeypatch.context() as patch:
        patch.setattr("gcn_circular_tools.benchmarks._review.store.os.replace", fail)
        with pytest.raises(OSError, match="write failed"):
            store.save(1, "[]", revision)
    assert store.labels_path.read_bytes() == before
    assert set(store.labels_path.parent.iterdir()) == entries | {store.lock_path}
    with store.lock_path.open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    assert store.save(1, "[]", revision)["label"]["quantities"] == []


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


def test_summaries_include_missing_predictions(store):
    result = store.summaries(store.load_snapshot())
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


def test_invalid_instrument_reports_only_the_selected_quantity_error():
    raw = raw_magnitude()
    raw["instruments"] = ["REMOVED_INSTRUMENT"]

    result = inspect_quantities([raw], annotation()["segments"], 2026)

    assert [item["path"] for item in result.diagnostics] == ["quantities[0].instruments.0"]


def test_unknown_normalized_structure_remains_inspectable(monkeypatch):
    monkeypatch.setattr(
        "gcn_circular_tools.benchmarks._review.inspection.normalized.normalize",
        lambda *args, **kwargs: SimpleNamespace(value=[]),
    )
    result = compare(annotation(), annotation())
    assert result.label.valid
    assert result.label.items[0].normalized is None
    assert result.label.diagnostics[0]["level"] == "warning"


def test_each_quantity_is_normalized_once_during_validation(store, monkeypatch):
    from gcn_circular_tools.benchmarks._review import inspection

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


def test_separate_reviewers_cannot_save_the_same_revision(store):
    context = multiprocessing.get_context("spawn")
    paths = (store.manifest[0].path, store.labels_path, store.predictions_path)
    revision = store.load_snapshot().revision
    ready = context.Queue()
    start = context.Event()
    results = context.Queue()
    processes = [
        context.Process(target=save_after_signal, args=(paths, revision, band, ready, start, results))
        for band in ("r", "i")
    ]

    try:
        with _exclusive_lock(store.lock_path):
            for process in processes:
                process.start()
            assert [ready.get(timeout=10) for _ in processes] == ["ready", "ready"]
            start.set()
            assert [ready.get(timeout=10) for _ in processes] == ["saving", "saving"]
        outcomes = [results.get(timeout=10) for _ in processes]
    finally:
        start.set()
        for process in processes:
            process.join(timeout=10)
            if process.is_alive():
                process.terminate()
                process.join()

    assert all(process.exitcode == 0 for process in processes)
    assert sorted(outcomes) == ["conflict", "saved"]


def test_snapshot_read_is_stable_after_file_changes(store):
    snapshot = store.load_snapshot()
    store.labels_path.write_text(json.dumps(annotation([])))
    assert store.record(snapshot, 1)["label"]["quantities"] == [raw_magnitude()]
    assert store.record(store.load_snapshot(), 1)["label"]["quantities"] == []


def test_review_reads_enveloped_predictions_without_changing_labels(store):
    """Prediction metadata does not affect review data or editable labels."""
    from gcn_circular_tools.benchmarks._review.store import ReviewStore

    original_labels = store.labels_path.read_bytes()
    prediction = annotation()
    store.predictions_path.write_text(json.dumps({"meta": [], "data": prediction}) + "\n")
    reviewer = ReviewStore(store.manifest_path, store.labels_path, store.predictions_path)
    assert reviewer.predictions[1] == prediction
    assert reviewer.load_snapshot().records[1] == annotation()
    assert store.labels_path.read_bytes() == original_labels
