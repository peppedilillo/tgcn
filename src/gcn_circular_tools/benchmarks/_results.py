"""Read benchmark results with or without call metadata."""

from pathlib import Path
from typing import TextIO

import click

from ._manifest import JsonlRecord, read_jsonl


def read_results(path: Path, source: TextIO | None = None) -> list[JsonlRecord]:
    """Read result data, preserving source line numbers for validation errors."""
    results = []
    for record in read_jsonl(path, source):
        content = record.content
        if "meta" in content or "data" in content:
            content = content.get("data")
            if not isinstance(content, dict):
                raise click.ClickException(f"Could not read {path}:{record.line_number}: data must be a JSON object")
        results.append(JsonlRecord(content, record.line_number))
    return results
