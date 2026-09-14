"""Write benchmark metadata from randomized and optional curated circulars."""

import json
from pathlib import Path

import click

from ._manifest import circular_id
from ._manifest import read_jsonl


@click.command()
@click.argument(
    "randomized_benchmark",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
@click.option(
    "--curated-benchmark",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    help="Optional curated circulars to append to the manifest.",
)
def main(randomized_benchmark: Path, curated_benchmark: Path | None) -> None:
    """Write compact benchmark metadata to standard output."""
    records = []
    identifiers = set()
    for path, is_curated in ((randomized_benchmark, False), (curated_benchmark, True)):
        if path is None:
            continue
        for record in read_jsonl(path):
            identifier = circular_id(record, path)
            if identifier in identifiers:
                raise click.ClickException(
                    f"Could not read {path}:{record.line_number}: duplicate circularId {identifier}"
                )
            identifiers.add(identifier)
            records.append(
                {
                    "circularId": identifier,
                    "is_curated": is_curated,
                    **{key: record.content.get(key) for key in ("eventId", "subject", "createdOn", "submitter")},
                }
            )
    for record in records:
        click.echo(json.dumps(record, separators=(",", ":")))


if __name__ == "__main__":
    main()
