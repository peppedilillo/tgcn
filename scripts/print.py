"""Print a circular in GCN's display format."""

from datetime import UTC
from typing import BinaryIO

import click

from gcn_circular_parser.circulars import Circular
from scripts._circular import read_circular


def _format_circular(circular: Circular) -> str:
    """Return a circular in GCN's display format."""
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    header = [
        "TITLE:   GCN CIRCULAR",
        f"NUMBER:  {circular.number}",
        f"SUBJECT: {circular.subject}",
        f"DATE:    {date}",
        f"FROM:    {circular.submitter}",
    ]
    return "\n".join([*header, "", circular.body])


@click.command()
@click.argument(
    "source",
    type=click.File("rb"),
)
def main(source: BinaryIO) -> None:
    """Print SOURCE in GCN's display format; use - for standard input."""
    circular = read_circular(source)
    click.echo(_format_circular(circular))


if __name__ == "__main__":
    main()
