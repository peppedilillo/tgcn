"""Print a circular with segments annotated by extracted reports."""

from datetime import UTC
import json
from pathlib import Path

import click
from pydantic import ValidationError

from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.circulars import CircularReport
from gcn_circular_parser.reports import Report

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
    "t90": "red",
    "fluence": "bright_magenta",
    "peak_flux": "bright_cyan",
}
REPORT_PREFIX = {
    "localization": "LOC",
    "magnitude": "MAG",
    "classification": "CLS",
    "event_time": "TIM",
    "redshift": "RED",
    "t90": "T90",
    "fluence": "FLU",
    "peak_flux": "PFL",
}


def _indexed_reports(circular: CircularReport) -> list[tuple[str, Report]]:
    """Return reports labeled with a consecutive index for their type."""
    counts: dict[str, int] = {}
    indexed_reports = []
    for report in circular.reports:
        counts[report.type] = counts.get(report.type, 0) + 1
        indexed_reports.append((f"{REPORT_PREFIX[report.type]}{counts[report.type]:02d}", report))
    return indexed_reports


def _reports_for_segment(indexed_reports: list[tuple[str, Report]], segment_id: int) -> list[tuple[str, Report]]:
    """Return indexed reports whose anchors include SEGMENT_ID."""
    return [(index, report) for index, report in indexed_reports if segment_id in report.anchor.ids]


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
    indexed_reports = _indexed_reports(circular)
    body = "\n\n".join(
        f"{click.style(f'[{KIND_PREFIX[segment.kind]}{segment.id:02d}]', fg=KIND_COLOR[segment.kind])} "
        f"{segment.value}{_format_report_tags(_reports_for_segment(indexed_reports, segment.id))}"
        for segment in circular.body
    )
    if not indexed_reports:
        return "\n".join([*header, "", body])

    references = "\n".join(
        f"{click.style(f'[{index}]', fg=REPORT_COLOR[report.type])}: {report}" for index, report in indexed_reports
    )
    return "\n".join([*header, "", body, "", "REPORTS:", references])


def _format_report_tags(indexed_reports: list[tuple[str, Report]]) -> str:
    """Return colorized report tags prefixed by a separating space."""
    if not indexed_reports:
        return ""
    return " " + " ".join(click.style(f"[{index}]", fg=REPORT_COLOR[report.type]) for index, report in indexed_reports)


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
