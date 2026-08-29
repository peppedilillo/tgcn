"""Print a circular with segments annotated by extracted reports."""

from datetime import UTC
from typing import BinaryIO

import click

from gcn_circular_parser.circulars import CircularReport
from gcn_circular_parser.reports import Report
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
REPORT_COLOR = {
    "localization": "green",
    "magnitude": "blue",
    "classification": "magenta",
    "event_time": "cyan",
    "redshift": "yellow",
    "event_duration": "red",
    "flux": "bright_cyan",
    "upper_limit_flux": "bright_cyan",
    "peak_flux": "bright_cyan",
    "average_flux": "bright_cyan",
    "fluence": "bright_magenta",
}
REPORT_PREFIX = {
    "localization": "LOC",
    "magnitude": "MAG",
    "classification": "CLS",
    "event_time": "TIM",
    "redshift": "RED",
    "event_duration": "DUR",
    "flux": "FLX",
    "upper_limit_flux": "ULF",
    "peak_flux": "PFL",
    "average_flux": "AFL",
    "fluence": "FLU",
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

    references = "\n".join(_format_report_reference(index, report) for index, report in indexed_reports)
    return "\n".join([*header, "", body, "", "REPORTS:", references])


def _format_report_tags(indexed_reports: list[tuple[str, Report]]) -> str:
    """Return colorized report tags prefixed by a separating space."""
    if not indexed_reports:
        return ""
    return " " + " ".join(click.style(f"[{index}]", fg=REPORT_COLOR[report.type]) for index, report in indexed_reports)


def _format_report_reference(index: str, report: Report) -> str:
    """Return an indexed report reference with a JSON payload."""
    prefix = click.style(f"[{index}]", fg=REPORT_COLOR[report.type])
    return f"{prefix}: {report.model_dump_json(indent=2)}"


@click.command()
@click.argument(
    "source",
    type=click.File("rb"),
)
def main(source: BinaryIO) -> None:
    """Print SOURCE with report tags; use - for standard input."""
    circular = read_circular(source)
    click.echo(_format_circular(CircularReport.from_circular(circular)))


if __name__ == "__main__":
    main()
