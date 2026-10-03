"""Print a circular with identifiers for its detected segments."""

from datetime import UTC

from pathlib import Path

import click

from gcn_circular_parser import llm
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import Segment

from .. import _configuration, _display, _pipeline
from .._circular import read_circular_source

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


def _format_circular(circular: Circular, segments: list[Segment]) -> str:
    """Return a segmented circular in GCN's display format."""
    date = circular.date.astimezone(UTC).strftime("%y/%m/%d %H:%M:%S GMT")
    header = [
        "TITLE:   GCN CIRCULAR",
        f"NUMBER:  {circular.circularId}",
        f"SUBJECT: {circular.subject}",
        f"DATE:    {date}",
        f"FROM:    {circular.submitter}",
    ]
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}"
        for segment in segments
    )
    return "\n".join([*header, "", body])


@click.command()
@_configuration.config_option
@click.argument(
    "source",
    metavar="CIRCULAR_ID_OR_STDIN",
)
def main(source: str, config_path: Path) -> None:
    """Print a circular with segment identifiers.

    SOURCE must be its integer GCN ID or - for standard input.
    """
    parser = _configuration.load_parser(config_path, lines=True, quantities=False)
    circular = read_circular_source(source)
    calls: list[tuple[str, llm.Meta]] = []
    try:
        segments = _pipeline.segment_circular(
            circular, parser=parser, on_call=lambda stage, meta: calls.append((stage, meta))
        )
        click.echo(_format_circular(circular, segments))
    finally:
        if calls:
            click.echo("\n" + _display.format_call_summary(calls))


if __name__ == "__main__":
    main()
