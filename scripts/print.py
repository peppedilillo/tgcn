"""Print a circular in GCN's display format."""

from datetime import UTC
import json
from pathlib import Path

import click
from pydantic import ValidationError

from gcn_circular_parser.circulars import Circular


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
    "circular_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def main(circular_path: Path) -> None:
    """Print CIRCULAR_PATH in GCN's display format."""
    try:
        circular = Circular.from_json(circular_path.read_bytes())
    except (
        OSError,
        OverflowError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        KeyError,
        ValidationError,
    ) as error:
        raise click.ClickException(f"Could not read circular: {error}") from error

    click.echo(_format_circular(circular))


if __name__ == "__main__":
    main()
