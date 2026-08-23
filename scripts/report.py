"""Print a circular with segments annotated by extracted reports."""

from datetime import UTC
import json
from pathlib import Path

import click
from pydantic import ValidationError

from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularReport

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
REPORT_COLOR = {
    "localization": "green",
    "magnitude": "blue",
    "classification": "magenta",
    "event_time": "cyan",
    "redshift": "yellow",
}


def _report_types_for_segment(circular: CircularReport, segment_id: int) -> list[str]:
    """Return report types whose anchors include SEGMENT_ID."""
    return list(
        dict.fromkeys(
            report.type for report in circular.reports if report.anchor.start <= segment_id <= report.anchor.end
        )
    )


def _format_circular(circular: CircularReport) -> str:
    """Return a report-annotated circular in GCN's display format."""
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
        f"{segment.value}{_format_report_tags(_report_types_for_segment(circular, segment.id))}"
        for segment in circular.body
    )
    return "\n".join([*header, "", body])


def _format_report_tags(report_types: list[str]) -> str:
    """Return colorized report tags prefixed by a separating space."""
    if not report_types:
        return ""
    return " " + " ".join(click.style(f"[{report_type}]", fg=REPORT_COLOR[report_type]) for report_type in report_types)


@click.command()
@click.argument(
    "circular_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
)
def main(circular_path: Path) -> None:
    """Print CIRCULAR_PATH with report tags on its text segments."""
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

    click.echo(_format_circular(CircularReport.from_circular(circular)))


if __name__ == "__main__":
    main()
