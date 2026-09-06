"""Shared JSONL and benchmark manifest validation."""

import json
from pathlib import Path
from typing import Any, NamedTuple, TextIO

import click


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


def circular_id(record: JsonlRecord, path: Path) -> int:
    """Return RECORD's circular ID, ensuring it is an integer."""
    value = record.content.get("circularId")
    if type(value) is not int:
        raise click.ClickException(f"Could not read {path}:{record.line_number}: circularId must be an integer")
    return value


class ManifestRecord(NamedTuple):
    """One split assignment together with its source location."""

    circular_id: int
    is_devel: bool
    path: Path
    line_number: int


def read_manifest(path: Path, source: TextIO | None = None, allow_duplicates: bool = False) -> list[ManifestRecord]:
    """Read a split manifest with boolean assignments and optional duplicate IDs."""
    records = []
    identifiers = set()
    for record in read_jsonl(path, source):
        identifier = circular_id(record, path)
        if identifier in identifiers and not allow_duplicates:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}")
        is_devel = record.content.get("is_devel")
        if type(is_devel) is not bool:
            raise click.ClickException(f"Could not read {path}:{record.line_number}: is_devel must be a boolean")
        identifiers.add(identifier)
        records.append(
            ManifestRecord(
                circular_id=identifier,
                is_devel=is_devel,
                path=path,
                line_number=record.line_number,
            )
        )
    return records
