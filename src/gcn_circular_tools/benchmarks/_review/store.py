"""Load explicit file snapshots and atomically save one reviewed label."""

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from threading import Lock

import click

from .._manifest import circular_id
from .._results import read_results
from .._manifest import read_jsonl
from .._manifest import read_manifest
from .inspection import compare
from .inspection import compare_inspections
from .inspection import display_value
from .inspection import formatted_differences
from .inspection import inspect_quantities
from .inspection import parse_json
from .inspection import segment_map


class ReviewError(Exception):
    """A review operation that cannot be completed."""


class InvalidInput(ReviewError):
    pass


class MissingRecord(ReviewError):
    pass


class RevisionConflict(ReviewError):
    pass


class InvalidDraft(ReviewError):
    def __init__(self, result):
        super().__init__("The complete label must pass validation before saving.")
        self.result = result


@dataclass(frozen=True)
class Snapshot:
    """Records, physical lines, and revision from the same file read."""

    data: bytes
    records: dict[int, dict]
    positions: dict[int, int]
    revision: str

    @classmethod
    def load(cls, path: Path, *, predictions: bool = False):
        data = path.read_bytes()
        records, positions = {}, {}
        try:
            reader = read_results if predictions else read_jsonl
            for record in reader(path, StringIO(data.decode("utf-8"))):
                identifier = circular_id(record, path)
                if identifier in records:
                    raise InvalidInput(f"{path}:{record.line_number}: duplicate circularId {identifier}")
                records[identifier] = record.content
                positions[identifier] = record.line_number - 1
        except (click.ClickException, UnicodeError) as error:
            raise InvalidInput(str(error)) from error
        return cls(data, records, positions, sha256(data).hexdigest())


@contextmanager
def _exclusive_lock(path: Path):
    """Hold an OS-backed exclusive lock on a persistent sidecar file."""
    with path.open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class ReviewStore:
    """Configured inputs; each operation receives an explicit labels snapshot."""

    def __init__(self, manifest, labels, predictions, reference_year=2026):
        try:
            self.manifest = read_manifest(manifest)
        except click.ClickException as error:
            raise InvalidInput(str(error)) from error
        self.metadata = {row.circular_id: row.content for row in self.manifest}
        self.manifest_path = Path(manifest).resolve()
        self.labels_path = Path(labels).resolve()
        self.lock_path = self.labels_path.with_name(self.labels_path.name + ".lock")
        self.predictions_path = Path(predictions).resolve()
        if self.labels_path in (self.predictions_path, self.manifest_path):
            raise InvalidInput("The labels destination must differ from predictions and manifest.")
        self.reference_year = reference_year
        self.predictions = Snapshot.load(self.predictions_path, predictions=True).records
        self.write_lock = Lock()
        self.load_snapshot()

    def load_snapshot(self) -> Snapshot:
        return Snapshot.load(self.labels_path)

    def check_id(self, identifier):
        if identifier not in self.metadata:
            raise MissingRecord(f"Circular {identifier} is not in the manifest.")

    def check_revision(self, snapshot, revision):
        if snapshot.revision != revision:
            raise RevisionConflict("Labels changed on disk. Copy your draft before reloading.")

    def label(self, snapshot, identifier):
        self.check_id(identifier)
        if identifier not in snapshot.records:
            raise MissingRecord("This circular has no label record.")
        return snapshot.records[identifier]

    def record(self, snapshot: Snapshot, identifier: int):
        """Inspect one circular without refreshing or mutating session state."""
        self.check_id(identifier)
        label = snapshot.records.get(identifier)
        prediction = self.predictions.get(identifier)
        editable = label is not None
        try:
            segment_map(label.get("segments") if label else None)
        except ValueError:
            editable = False
        return {
            "id": identifier,
            "metadata": self.metadata[identifier],
            "revision": snapshot.revision,
            "label": label,
            "prediction": prediction,
            "editable": editable,
            "reference_year": self.reference_year,
            "comparison": compare(label, prediction, self.reference_year),
        }

    def summaries(self, snapshot: Snapshot):
        result = []
        for entry in self.manifest:
            record = self.record(snapshot, entry.circular_id)
            comparison = record["comparison"]
            counts = {}
            for row in comparison.rows:
                counts[row["state"]] = counts.get(row["state"], 0) + 1
            diagnostics = comparison.label.diagnostics + comparison.prediction.diagnostics
            different = bool(diagnostics) or any(
                row["state"] != "exact" or row["differences"] for row in comparison.rows
            )
            result.append(
                {
                    "id": record["id"],
                    "counts": counts,
                    "different": bool(different),
                    "diagnostics": len(diagnostics),
                }
            )
        return result

    def validate(self, snapshot: Snapshot, identifier: int, draft: str, revision: str):
        """Inspect the complete draft once and reuse its result for comparison."""
        self.check_revision(snapshot, revision)
        label = self.label(snapshot, identifier)
        try:
            raw = parse_json(draft)
        except (ValueError, TypeError) as error:
            return {
                "valid": False,
                "diagnostics": [
                    {"path": "quantities", "message": str(error), "level": "error"},
                ],
            }, None
        inspected = inspect_quantities(raw, label.get("segments"), self.reference_year)
        prediction = self.predictions.get(identifier) or {}
        right = inspect_quantities(prediction.get("quantities"), prediction.get("segments"), self.reference_year)
        return {
            "valid": inspected.valid,
            "diagnostics": inspected.diagnostics,
            "changes": formatted_differences(label.get("quantities"), raw),
            "comparison": compare_inspections(inspected, right),
        }, raw

    def selected_comparison(self, snapshot, identifier, label_text, prediction_index, view, revision):
        """Compare one draft item even when another item has invalid JSON."""
        self.check_revision(snapshot, revision)
        self.check_id(identifier)
        label = snapshot.records.get(identifier) or {}
        prediction = self.predictions.get(identifier) or {}
        quantities = prediction.get("quantities")
        if not isinstance(quantities, list) or not 0 <= prediction_index < len(quantities):
            raise MissingRecord("Prediction quantity is unavailable.")
        try:
            left = parse_json(label_text)
        except ValueError as error:
            raise InvalidInput(str(error)) from error
        right = quantities[prediction_index]
        diagnostics = []
        if view == "normalized":
            left_inspection = inspect_quantities([left], label.get("segments"), self.reference_year)
            right_inspection = inspect_quantities([right], prediction.get("segments"), self.reference_year)
            diagnostics = left_inspection.diagnostics + right_inspection.diagnostics
            left = display_value(left_inspection.items[0].normalized)
            right = display_value(right_inspection.items[0].normalized)
        available = view == "raw" or (left is not None and right is not None)
        return {
            "left_text": json.dumps(left, ensure_ascii=False, indent=2),
            "right_text": json.dumps(right, ensure_ascii=False, indent=2),
            "differences": formatted_differences(left, right) if available else [],
            "available": available,
            "diagnostics": diagnostics,
        }

    def save(self, identifier: int, draft: str, revision: str):
        """Serialize saves and reject stale revisions before atomic replacement."""
        with self.write_lock, _exclusive_lock(self.lock_path):
            snapshot = self.load_snapshot()
            checked, raw = self.validate(snapshot, identifier, draft, revision)
            if not checked["valid"]:
                raise InvalidDraft(checked)
            record = {**snapshot.records[identifier], "quantities": raw}
            lines = snapshot.data.splitlines(keepends=True)
            position = snapshot.positions[identifier]
            old = lines[position]
            ending = b"\r\n" if old.endswith(b"\r\n") else b"\n" if old.endswith(b"\n") else b""
            lines[position] = (
                json.dumps(
                    record,
                    ensure_ascii=True,
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode()
                + ending
            )
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.labels_path.parent, delete=False) as handle:
                    temporary = Path(handle.name)
                    os.fchmod(handle.fileno(), self.labels_path.stat().st_mode & 0o777)
                    handle.write(b"".join(lines))
                    handle.flush()
                    os.fsync(handle.fileno())
                if sha256(self.labels_path.read_bytes()).hexdigest() != revision:
                    raise RevisionConflict("Labels changed on disk. Copy your draft before reloading.")
                os.replace(temporary, self.labels_path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return self.record(self.load_snapshot(), identifier)
