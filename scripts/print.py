"""Print a circular in GCN's display format."""

from datetime import UTC

import click

from gcn_circular_parser.circulars import Circular
from scripts._circular import read_circular_source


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
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str) -> None:
    """Print a circular in GCN's display format.

    SOURCE must be its integer GCN ID or - for standard input.
    """
    circular = read_circular_source(source)
    click.echo(_format_circular(circular))


if __name__ == "__main__":
    main()
