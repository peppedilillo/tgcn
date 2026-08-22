"""Print a circular with identifiers for its detected segments."""

from datetime import UTC
import json
from pathlib import Path

import click
from pydantic import ValidationError

from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularSegmented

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


def _format_circular(circular: CircularSegmented) -> str:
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
    "circular_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def main(circular_path: Path) -> None:
    """Print CIRCULAR_PATH with identifiers for its text segments."""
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

    click.echo(_format_circular(CircularSegmented.from_circular(circular)))


if __name__ == "__main__":
    main()
