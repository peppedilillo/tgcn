"""Write compact deterministic development/validation split manifests."""

import hashlib
import json
from pathlib import Path
from typing import Any, NamedTuple, TextIO

import click

DEVEL_SPLIT_DEFAULT = 70
RANDOM_SEED_DEFAULT = 42


class JsonlRecord(NamedTuple):
    """A JSONL object together with its source line number."""

    content: dict[str, Any]
    line_number: int


def read_jsonl(path: Path, source: TextIO | None = None) -> list[JsonlRecord]:
    """Read JSON objects from PATH or SOURCE, ignoring blank lines."""
    records = []
    try:
        lines = (source.read() if source is not None else path.read_text()).splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise click.ClickException(f"Could not read {path}: {error}") from error

    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            content = json.loads(line)
        except json.JSONDecodeError as error:
            raise click.ClickException(f"Could not read {path}:{line_number}: {error}") from error
        if not isinstance(content, dict):
            raise click.ClickException(f"Could not read {path}:{line_number}: expected a JSON object")
        records.append(JsonlRecord(content, line_number))
    return records


def nonempty_event_id(record: JsonlRecord, path: Path) -> str | None:
    """Return RECORD's non-empty event ID, validating its type when present."""
    event_id = record.content.get("eventId")
    if event_id is None:
        return None
    if not isinstance(event_id, str):
        raise click.ClickException(f"Could not read {path}:{record.line_number}: eventId must be a string")
    return event_id or None


def group_key(record: JsonlRecord, path: Path) -> str:
    """Return the namespaced key used to assign a randomized record."""
    event_id = nonempty_event_id(record, path)
    if event_id is not None:
        return f"eventId\0{event_id}"

    circular_id = record.content.get("circularId")
    if circular_id is None:
        raise click.ClickException(f"Could not read {path}:{record.line_number}: missing circularId")
    return f"circularId\0{json.dumps(circular_id, separators=(',', ':'), sort_keys=True)}"


def is_devel(group_key: str, devel_split: int, seed: int) -> bool:
    """Return the stable development assignment for GROUP_KEY."""
    digest = hashlib.sha256(f"{seed}\0{group_key}".encode("utf-8")).digest()
    threshold = (1 << (8 * len(digest))) * devel_split // 100
    return int.from_bytes(digest, "big") < threshold


def output_record(
    record: JsonlRecord, assignment: bool | None, is_curated: bool, is_split_curated: bool
) -> dict[str, Any]:
    """Return the compact output representation for RECORD."""
    return {
        "circularId": record.content.get("circularId"),
        "eventId": record.content.get("eventId"),
        "is_devel": assignment,
        "is_curated": is_curated,
        "is_split_curated": is_split_curated,
    }


def split_randomized(
    records: list[JsonlRecord], path: Path, devel_split: int, seed: int
) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """Build randomized output records and return their event assignments."""
    annotated_records = []
    event_assignments = {}
    for record in records:
        event_id = nonempty_event_id(record, path)
        assignment = is_devel(group_key(record, path), devel_split, seed)
        if event_id is not None:
            event_assignments[event_id] = assignment
        annotated_records.append(output_record(record, assignment, is_curated=False, is_split_curated=False))
    return annotated_records, event_assignments


def split_curated(records: list[JsonlRecord], path: Path, event_assignments: dict[str, bool]) -> list[dict[str, Any]]:
    """Build curated output records using assignments for shared event IDs."""
    annotated_records = []
    for record in records:
        event_id = nonempty_event_id(record, path)
        assignment = event_assignments.get(event_id) if event_id is not None else None
        annotated_records.append(
            output_record(record, assignment, is_curated=True, is_split_curated=assignment is None)
        )
    return annotated_records


@click.command()
@click.argument(
    "randomized_benchmark",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.argument(
    "curated_benchmark",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--devel-split",
    type=click.IntRange(0, 100),
    default=DEVEL_SPLIT_DEFAULT,
    show_default=True,
    help="Percentage of randomized groups assigned to development.",
)
@click.option(
    "--seed",
    type=int,
    default=RANDOM_SEED_DEFAULT,
    show_default=True,
    help="Seed used for deterministic group assignment.",
)
def main(randomized_benchmark: Path, curated_benchmark: Path, devel_split: int, seed: int) -> None:
    """Write compact benchmark split records from two JSONL files."""
    randomized_records = read_jsonl(randomized_benchmark)
    curated_records = read_jsonl(curated_benchmark)
    randomized_output, event_assignments = split_randomized(randomized_records, randomized_benchmark, devel_split, seed)
    curated_output = split_curated(curated_records, curated_benchmark, event_assignments)

    for record in [*randomized_output, *curated_output]:
        click.echo(json.dumps(record, separators=(",", ":")))


if __name__ == "__main__":
    main()
