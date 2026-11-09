"""Write benchmark metadata from randomized and optionally curated circulars."""

import json
from pathlib import Path

import click

from ._jsonl import circular_id
from ._jsonl import read_jsonl


@click.command()
@click.argument(
    "randomized",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="A circular benchmark in JSONL format.",
)
@click.option(
    "--curated",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Optional, curated JSONL circulars to append to the manifest.",
)
def main(randomized: Path, curated: Path | None) -> None:
    """Write circular metadata as compact JSONL manifest to standard output.

    Input is a benchmark of circulars in JSONL format. Use --curated to
    append challenging, hand-picked circulars to the dataset. Records retain
    their source order, with curated records last.
    """
    records = []
    identifiers = set()
    for path, is_curated in ((randomized, False), (curated, True)):
        if path is None:
            continue
        for record in read_jsonl(path):
            identifier = circular_id(record, path)
            if identifier in identifiers:
                raise click.ClickException(f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}")
            identifiers.add(identifier)
            records.append(
                {
                    # respects input order
                    key: value
                    for key, value in record.content.items()
                    if key in {"circularId", "subject", "createdOn", "submitter"}
                } | {
                    "eventId": record.content.get("eventId"),
                    "is_curated": is_curated
                }
            )

    for record in records:
        click.echo(json.dumps(record, separators=(",", ":")))


if __name__ == "__main__":
    main()
