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


def circular_bodies(paths: tuple[Path, ...]) -> dict[int, str]:
    """Return circular bodies indexed by ID from JSONL PATHS."""
    bodies = {}
    for path in paths:
        for record in read_jsonl(path):
            identifier = circular_id(record, path)
            body = record.content.get("body")
            if not isinstance(body, str):
                raise click.ClickException(f"Could not read {path}:{record.line_number}: body must be a string")
            if identifier in bodies:
                raise click.ClickException(
                    f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}"
                )
            bodies[identifier] = body
    return bodies


@click.group()
def main() -> None:
    """Create benchmark label templates."""


@main.command()
@click.argument(
    "manifest",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def quantities(manifest: Path) -> None:
    """Write an empty quantities template for every record in MANIFEST."""
    for record in read_jsonl(manifest):
        click.echo(json.dumps({"circularId": circular_id(record, manifest), "quantities": None}, separators=(",", ":")))


@main.command()
@click.argument(
    "manifest",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.argument(
    "circulars",
    nargs=-1,
    required=True,
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def lines(manifest: Path, circulars: tuple[Path, ...]) -> None:
    """Write an empty line-kind template for every record in MANIFEST."""
    bodies = circular_bodies(circulars)
    for record in read_jsonl(manifest):
        identifier = circular_id(record, manifest)
        if identifier not in bodies:
            raise click.ClickException(
                f"Could not read {manifest}:{record.line_number}: circularId {identifier} is not in the circular sources"
            )
        lines = [
            {"id": line_id, "kind": None, "value": value}
            for line_id, value in enumerate(bodies[identifier].splitlines())
        ]
        click.echo(json.dumps({"circularId": identifier, "lines": lines}, separators=(",", ":")))


if __name__ == "__main__":
    main()
