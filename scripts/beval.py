"""Evaluate benchmark annotations."""

from dataclasses import dataclass
from pathlib import Path
from typing import get_args

import click

from gcn_circular_parser.segmenter import LineKind
from scripts._manifest import circular_id
from scripts._manifest import JsonlRecord
from scripts._manifest import ManifestRecord
from scripts._manifest import read_jsonl
from scripts._manifest import read_manifest

LINE_KINDS = get_args(LineKind)


@dataclass(frozen=True)
class LabelledLine:
    """One classified circular line."""

    id: int
    value: str
    kind: str


@dataclass(frozen=True)
class CircularLabels:
    """One circular's labels and their source location."""

    id: int
    lines: list[LabelledLine] | None
    path: Path
    line_number: int


@dataclass(frozen=True)
class ClassMetrics:
    """Metrics for one real line class."""

    precision: float
    recall: float
    f1: float
    support: int


@dataclass(frozen=True)
class Evaluation:
    """All counts and metrics required for a line-label report."""

    confusion: dict[str, dict[str, int]]
    metrics: dict[str, ClassMetrics]
    accuracy: float
    macro: ClassMetrics
    weighted: ClassMetrics
    circular_count: int
    line_count: int


def source_error(path: Path, line_number: int, message: str) -> click.ClickException:
    """Build a conventional JSONL validation error."""
    return click.ClickException(f"Could not read {path}:{line_number}: {message}")


def labelled_lines(record: JsonlRecord, path: Path, allow_null: bool) -> list[LabelledLine] | None:
    """Return RECORD's valid line labels, optionally accepting a null list."""
    if "lines" not in record.content:
        raise source_error(path, record.line_number, "missing lines")
    content = record.content["lines"]
    if content is None and allow_null:
        return None
    if not isinstance(content, list):
        expected = "a list or null" if allow_null else "a list"
        raise source_error(path, record.line_number, f"lines must be {expected}")

    labels = []
    ids = set()
    for index, line in enumerate(content):
        location = f"lines[{index}]"
        if not isinstance(line, dict):
            raise source_error(path, record.line_number, f"{location} must be a JSON object")
        identifier = line.get("id")
        if type(identifier) is not int or identifier < 0:
            raise source_error(path, record.line_number, f"{location}.id must be a non-negative integer")
        if identifier in ids:
            raise source_error(path, record.line_number, f"duplicate line id {identifier}")
        value = line.get("value")
        if not isinstance(value, str):
            raise source_error(path, record.line_number, f"{location}.value must be a string")
        kind = line.get("kind")
        if kind not in LINE_KINDS:
            choices = ", ".join(LINE_KINDS)
            raise source_error(path, record.line_number, f"{location}.kind must be one of {choices}")
        ids.add(identifier)
        labels.append(LabelledLine(id=identifier, value=value, kind=kind))
    return labels


def load_labels(path: Path, allow_null: bool) -> list[CircularLabels]:
    """Read one label JSONL file while rejecting duplicate circular IDs."""
    circulars = []
    ids = set()
    for record in read_jsonl(path):
        identifier = circular_id(record, path)
        if identifier in ids:
            raise source_error(path, record.line_number, f"duplicate circularId {identifier}")
        circulars.append(
            CircularLabels(
                id=identifier,
                lines=labelled_lines(record, path, allow_null),
                path=path,
                line_number=record.line_number,
            )
        )
        ids.add(identifier)
    return circulars


def checked_pairs(
    gold_labels: list[CircularLabels], predictions: list[CircularLabels]
) -> list[tuple[list[LabelledLine], list[LabelledLine] | None]]:
    """Match PREDICTIONS to gold labels and verify non-null line identity."""
    gold_by_id = {circular.id: circular for circular in gold_labels}
    pairs = []
    for prediction in predictions:
        gold = gold_by_id.get(prediction.id)
        if gold is None:
            raise source_error(
                prediction.path,
                prediction.line_number,
                f"circularId {prediction.id} is not in the gold labels",
            )
        assert gold.lines is not None
        if prediction.lines is not None:
            gold_by_line_id = {line.id: line for line in gold.lines}
            predicted_by_line_id = {line.id: line for line in prediction.lines}
            missing = sorted(set(gold_by_line_id) - set(predicted_by_line_id))
            additional = sorted(set(predicted_by_line_id) - set(gold_by_line_id))
            if missing or additional:
                details = []
                if missing:
                    details.append(f"missing line IDs {missing}")
                if additional:
                    details.append(f"additional line IDs {additional}")
                raise source_error(prediction.path, prediction.line_number, "; ".join(details))
            for identifier, gold_line in gold_by_line_id.items():
                if predicted_by_line_id[identifier].value != gold_line.value:
                    raise source_error(
                        prediction.path,
                        prediction.line_number,
                        f"line {identifier} has a different value from the gold labels",
                    )
        pairs.append((gold.lines, prediction.lines))
    return pairs


def safe_divide(numerator: int | float, denominator: int | float) -> float:
    """Return a division result, treating zero denominators as zero."""
    return numerator / denominator if denominator else 0.0


def metrics_for_class(confusion: dict[str, dict[str, int]], kind: str) -> ClassMetrics:
    """Calculate precision, recall, F1, and support for KIND."""
    true_positives = confusion[kind][kind]
    false_positives = sum(confusion[gold_kind][kind] for gold_kind in LINE_KINDS if gold_kind != kind)
    false_negatives = sum(confusion[kind][predicted_kind] for predicted_kind in LINE_KINDS if predicted_kind != kind)
    precision = safe_divide(true_positives, true_positives + false_positives)
    recall = safe_divide(true_positives, true_positives + false_negatives)
    return ClassMetrics(
        precision=precision,
        recall=recall,
        f1=safe_divide(2 * precision * recall, precision + recall),
        support=sum(confusion[kind].values()),
    )


def evaluate(gold_labels: list[CircularLabels], predictions: list[CircularLabels]) -> Evaluation:
    """Evaluate successful labels using the prediction file as the subset."""
    predictions = [prediction for prediction in predictions if prediction.lines is not None]
    if not predictions:
        raise click.ClickException("No successful predictions to evaluate")

    pairs = checked_pairs(gold_labels, predictions)
    confusion = {gold_kind: {predicted_kind: 0 for predicted_kind in LINE_KINDS} for gold_kind in LINE_KINDS}
    correct = 0
    line_count = 0

    for gold_lines, predicted_lines in pairs:
        assert predicted_lines is not None
        predicted_by_line_id = {line.id: line for line in predicted_lines}
        for gold_line in gold_lines:
            predicted_kind = predicted_by_line_id[gold_line.id].kind
            confusion[gold_line.kind][predicted_kind] += 1
            correct += gold_line.kind == predicted_kind
        line_count += len(gold_lines)

    metrics = {kind: metrics_for_class(confusion, kind) for kind in LINE_KINDS}
    macro = ClassMetrics(
        precision=sum(metric.precision for metric in metrics.values()) / len(LINE_KINDS),
        recall=sum(metric.recall for metric in metrics.values()) / len(LINE_KINDS),
        f1=sum(metric.f1 for metric in metrics.values()) / len(LINE_KINDS),
        support=line_count,
    )
    weighted = ClassMetrics(
        precision=safe_divide(sum(metric.precision * metric.support for metric in metrics.values()), line_count),
        recall=safe_divide(sum(metric.recall * metric.support for metric in metrics.values()), line_count),
        f1=safe_divide(sum(metric.f1 * metric.support for metric in metrics.values()), line_count),
        support=line_count,
    )
    return Evaluation(
        confusion=confusion,
        metrics=metrics,
        accuracy=safe_divide(correct, line_count),
        macro=macro,
        weighted=weighted,
        circular_count=len(predictions),
        line_count=line_count,
    )


def format_evaluation(
    evaluation: Evaluation,
    title: str = "Line classification evaluation",
    preamble: list[str] | None = None,
    accuracy_label: str = "Accuracy",
) -> str:
    """Format EVALUATION as a concise Markdown report."""
    lines = [
        f"# {title}",
        "",
    ]
    if preamble:
        lines.extend([*preamble, ""])
    lines.extend(
        [
            f"- {accuracy_label}: {evaluation.accuracy:.3f}",
            "",
            "## Confusion matrix",
            "",
            "Rows are gold labels; columns are predicted labels.",
            "",
            "| gold \\ predicted | authors | table | other |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for gold_kind in LINE_KINDS:
        counts = " | ".join(f"{evaluation.confusion[gold_kind][predicted_kind]:,}" for predicted_kind in LINE_KINDS)
        lines.append(f"| {gold_kind} | {counts} |")

    lines.extend(
        [
            "",
            "## Per-class metrics",
            "",
            "| class | precision | recall | F1 | support |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for kind, metric in evaluation.metrics.items():
        lines.append(
            f"| {kind} | {metric.precision:.3f} | {metric.recall:.3f} | {metric.f1:.3f} | {metric.support:,} |"
        )
    for label, metric in [("macro avg", evaluation.macro), ("weighted avg", evaluation.weighted)]:
        lines.append(
            f"| {label} | {metric.precision:.3f} | {metric.recall:.3f} | {metric.f1:.3f} | {metric.support:,} |"
        )

    return "\n".join(lines)


def labels_by_id(labels: list[CircularLabels]) -> dict[int, CircularLabels]:
    """Return LABELS indexed by circular ID."""
    return {label.id: label for label in labels}


def validate_manifest_labels(manifest: list[ManifestRecord], gold_labels: dict[int, CircularLabels]) -> None:
    """Ensure every manifest circular has gold labels."""
    for record in manifest:
        if record.circular_id not in gold_labels:
            raise source_error(
                record.path,
                record.line_number,
                f"circularId {record.circular_id} is not in the gold labels",
            )


def validate_prediction_manifest(manifest: list[ManifestRecord], predictions: list[CircularLabels]) -> None:
    """Ensure every prediction belongs to MANIFEST."""
    manifest_ids = {record.circular_id for record in manifest}
    for prediction in predictions:
        if prediction.id not in manifest_ids:
            raise source_error(
                prediction.path,
                prediction.line_number,
                f"circularId {prediction.id} is not in the manifest",
            )


def percentage(numerator: int, denominator: int) -> float:
    """Return percentage coverage, treating an empty total as complete."""
    if not denominator:
        return 100.0
    return 100 * numerator / denominator


def quantity(count: int, singular: str) -> str:
    """Format COUNT followed by a singular or plural noun."""
    noun = singular if count == 1 else f"{singular}s"
    return f"{count:,} {noun}"


def format_split_evaluation(
    split_name: str,
    manifest: list[ManifestRecord],
    gold_labels: dict[int, CircularLabels],
    predictions: dict[int, CircularLabels],
) -> str:
    """Format the independent evaluation report for one manifest split."""
    is_devel = split_name == "Development"
    records = [record for record in manifest if record.is_devel is is_devel]
    expected_labels = [gold_labels[record.circular_id] for record in records]
    split_predictions = [predictions[record.circular_id] for record in records if record.circular_id in predictions]
    title = f"{split_name} line classification evaluation"
    absent_ids = [record.circular_id for record in records if record.circular_id not in predictions]
    failed_predictions = [prediction for prediction in split_predictions if prediction.lines is None]
    successful_predictions = [prediction for prediction in split_predictions if prediction.lines is not None]
    failed_ids = [prediction.id for prediction in failed_predictions]
    expected_lines = sum(len(label.lines or []) for label in expected_labels)
    successful_lines = sum(len(prediction.lines or []) for prediction in successful_predictions)
    absent_lines = sum(len(gold_labels[identifier].lines or []) for identifier in absent_ids)
    failed_lines = sum(len(gold_labels[identifier].lines or []) for identifier in failed_ids)
    circular_coverage = percentage(len(successful_predictions), len(records))
    line_coverage = percentage(successful_lines, expected_lines)
    preamble = []
    if absent_ids or failed_ids:
        preamble.extend(
            [
                "> **Warning: partial prediction coverage.**",
                "> Metrics include successful predictions only.",
                "",
            ]
        )
    preamble.extend(
        [
            f"- Expected: {quantity(len(records), 'circular')}, {quantity(expected_lines, 'line')}",
            f"- Successful coverage: {len(successful_predictions):,}/{len(records):,} circulars "
            f"({circular_coverage:.1f}%), {successful_lines:,}/{expected_lines:,} lines ({line_coverage:.1f}%)",
            f"- Absent predictions: {quantity(len(absent_ids), 'circular')}, {quantity(absent_lines, 'line')}",
            f"- Failed predictions: {quantity(len(failed_ids), 'circular')}, {quantity(failed_lines, 'line')}",
        ]
    )

    if successful_predictions:
        evaluation = evaluate(expected_labels, successful_predictions)
        report = format_evaluation(
            evaluation,
            title=title,
            preamble=preamble,
            accuracy_label=f"Accuracy at {line_coverage:.1f}% line coverage",
        )
        if absent_ids:
            report += "\n\n## Absent circulars\n\n" + ", ".join(f"{identifier}" for identifier in absent_ids)
        if failed_ids:
            report += "\n\n## Failed circulars\n\n" + ", ".join(f"{identifier}" for identifier in failed_ids)
    else:
        report = "\n".join([f"# {title}", "", *preamble, "", "Not evaluated: no successful predictions."])
    return report


@click.group()
def main() -> None:
    """Evaluate benchmark annotations."""


@main.command()
@click.argument("manifest", type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path))
@click.argument("gold_labels", type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path))
@click.argument("predictions", type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path))
def lines(manifest: Path, gold_labels: Path, predictions: Path) -> None:
    """Evaluate line labels by manifest split."""
    manifest_records = read_manifest(manifest)
    gold_by_id = labels_by_id(load_labels(gold_labels, allow_null=False))
    prediction_by_id = labels_by_id(load_labels(predictions, allow_null=True))
    validate_manifest_labels(manifest_records, gold_by_id)
    validate_prediction_manifest(manifest_records, list(prediction_by_id.values()))
    reports = [
        format_split_evaluation("Development", manifest_records, gold_by_id, prediction_by_id),
        format_split_evaluation("Validation", manifest_records, gold_by_id, prediction_by_id),
    ]
    click.echo("\n\n".join(reports))


if __name__ == "__main__":
    main()
