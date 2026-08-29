"""Shared validation for benchmark split manifests."""

from pathlib import Path
from typing import NamedTuple, TextIO

import click

from scripts.bsplit import read_jsonl
from scripts.btemplates import circular_id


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
