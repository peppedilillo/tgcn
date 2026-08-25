"""Create empty benchmark label templates."""

import json
from pathlib import Path

import click

from scripts.bsplit import read_jsonl


def circular_id(record, path: Path) -> int:
    """Return RECORD's circular ID, ensuring it is an integer."""
    value = record.content.get("circularId")
    if type(value) is not int:
        raise click.ClickException(f"Could not read {path}:{record.line_number}: circularId must be an integer")
    return value


@click.group()
def main() -> None:
    """Create benchmark label templates."""


@main.command()
@click.argument(
    "manifest",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def reports(manifest: Path) -> None:
    """Write an empty reports template for every record in MANIFEST."""
    for record in read_jsonl(manifest):
        click.echo(json.dumps({"circularId": circular_id(record, manifest), "reports": None}, separators=(",", ":")))


if __name__ == "__main__":
    main()
