"""Print a circular with identifiers for its detected segments."""

from datetime import UTC
from typing import BinaryIO

import click

from gcn_circular_parser.circulars import CircularSegment
from scripts._circular import read_circular

KIND_PREFIX = {
    "authors": "A",
    "table": "T",
    "other": "S",
}
KIND_COLOR = {
    "authors": "yellow",
    "table": "red",
    "other": "white",
}


def _format_circular(circular: CircularSegment) -> str:
    """Return a segmented circular in GCN's display format."""
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    header = [
        "TITLE:   GCN CIRCULAR",
        f"NUMBER:  {circular.number}",
        f"SUBJECT: {circular.subject}",
        f"DATE:    {date}",
        f"FROM:    {circular.submitter}",
    ]
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}"
        for segment in circular.body
    )
    return "\n".join([*header, "", body])


@click.command()
@click.argument(
    "source",
    type=click.File("rb"),
)
def main(source: BinaryIO) -> None:
    """Print SOURCE with segment identifiers; use - for standard input."""
    circular = read_circular(source)
    click.echo(_format_circular(CircularSegment.from_circular(circular)))


if __name__ == "__main__":
    main()
