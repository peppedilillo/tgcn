"""Shared JSONL reading and circular ID validation."""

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
        lines = (source.read() if source is not None else path.read_text()).split("\n")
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


