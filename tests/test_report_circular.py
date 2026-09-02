"""Tests for the report-annotated circular CLI."""

from datetime import datetime
from datetime import UTC
import json

from click.testing import CliRunner
from pydantic import TypeAdapter
import pytest
from report_samples import event_duration
from report_samples import event_time
from report_samples import fluence
from report_samples import flux
from report_samples import localization
from report_samples import magnitude
from report_samples import redshift

from gcn_circular_parser.circulars import CircularReport
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import TimeInterval
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken
from gcn_circular_parser.segmenter import Segment
from scripts import report


def report_circular() -> CircularReport:
    """Return a circular with overlapping anchored reports."""
    return CircularReport(
        number=44478,
        subject="GRB 260430B: Glowbug gamma-ray detection",
        date=datetime(2026, 5, 5, 16, 6, 39, tzinfo=UTC),
        submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
        body=[
            Segment(id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(id=1, value="First sentence.", kind="other"),
            Segment(id=2, value="key | value\none | two", kind="table"),
        ],
        reports=[
            localization([0, 2]),
            magnitude([1], "20.1", "r"),
            event_time([2]),
            redshift([2]),
            event_duration([1]),
            flux([1]),
            fluence([2]),
            magnitude([1], "19.9", "i"),
        ],
    )


def report_types() -> set[str]:
    """Return every report type represented by the Report union schema."""
    schema = TypeAdapter(Report).json_schema()

    def types_from(value: dict[str, object]) -> set[str]:
        reference = value.get("$ref")
        if reference is not None:
            definition = schema["$defs"][reference.rsplit("/", maxsplit=1)[-1]]
            return types_from(definition)

        type_schema = value.get("properties", {}).get("type", {})
        if "const" in type_schema:
            return {type_schema["const"]}

        return set().union(*(types_from(item) for item in value.get("anyOf", [])))

    return types_from(schema)


def test_prints_a_report_annotated_circular(monkeypatch, tmp_path):
    """The command adds indexed tags and references for every report."""
    source = tmp_path / "circular.json"
    source.write_text(
        json.dumps(
            {
                "circularId": 44478,
                "subject": "GRB 260430B: Glowbug gamma-ray detection",
                "createdOn": 1777997199000,
                "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
                "body": "original body",
            }
        )
    )
    annotated = report_circular()
    monkeypatch.setattr(
        report.CircularReport,
        "from_circular",
        classmethod(lambda cls, circular: annotated),
    )

    result = CliRunner().invoke(report.main, [str(source)])

    assert result.exit_code == 0
    assert result.output == (
        "TITLE:   GCN CIRCULAR\n"
        "NUMBER:  44478\n"
        "SUBJECT: GRB 260430B: Glowbug gamma-ray detection\n"
        "DATE:    26/05/05 16:06:39 GMT\n"
        "FROM:    C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>\n"
        "\n"
        "[A00] C.C. Cheung reports: [LOC01]\n"
        "\n"
        "[S01] First sentence. [MAG01] [DUR01] [FLX01] [MAG02]\n"
        "\n"
        "[T02] key | value\n"
        "one | two [LOC01] [TIM01] [RED01] [FLU01]\n"
        "\n"
        "REPORTS:\n"
        f"[LOC01]: {annotated.reports[0].model_dump_json(indent=2)}\n"
        f"[MAG01]: {annotated.reports[1].model_dump_json(indent=2)}\n"
        f"[TIM01]: {annotated.reports[2].model_dump_json(indent=2)}\n"
        f"[RED01]: {annotated.reports[3].model_dump_json(indent=2)}\n"
        f"[DUR01]: {annotated.reports[4].model_dump_json(indent=2)}\n"
        f"[FLX01]: {annotated.reports[5].model_dump_json(indent=2)}\n"
        f"[FLU01]: {annotated.reports[6].model_dump_json(indent=2)}\n"
        f"[MAG02]: {annotated.reports[7].model_dump_json(indent=2)}\n"
    )


def test_formats_report_references_as_model_dump_json():
    """A report reference contains its complete JSON model dump."""
    extracted_report = report_circular().reports[0]

    reference = report._format_report_reference("LOC01", extracted_report)
    payload = reference.split(": ", maxsplit=1)[1]

    assert json.loads(payload) == extracted_report.model_dump(mode="json")


def test_formats_a_flux_integration_window_as_json():
    """The report CLI exposes the complete integration-window payload."""
    interval = TimeInterval(
        start=None,
        end=None,
        duration=UnsignedNumericToken(text="10"),
        duration_unit=UnitTime.SECOND,
    )

    reference = report._format_report_reference("FLX01", flux([1], integration_window=interval))
    payload = json.loads(reference.split(": ", maxsplit=1)[1])

    assert payload["integration_window"] == {
        "start": None,
        "end": None,
        "duration": {"text": "10"},
        "duration_unit": "second",
    }


def test_every_report_type_has_a_prefix_and_color():
    """The renderer has a label and color for every report model."""
    types = report_types()

    assert types <= set(report.REPORT_PREFIX)
    assert types <= set(report.REPORT_COLOR)


@pytest.mark.parametrize("kind", ["ordinary", "upper_limit", "peak", "average"])
def test_formats_every_flux_kind_with_one_label(kind):
    """Every unified flux kind uses the shared FLX label."""
    circular = report_circular().model_copy(update={"reports": [flux([1], kind=kind)]})

    output = report._format_circular(circular)

    assert "\x1b[96m[FLX01]\x1b[0m" in output


def test_reads_a_circular_from_standard_input(monkeypatch):
    """A dash passes standard-input JSON to report extraction."""
    annotated = report_circular()
    monkeypatch.setattr(
        report.CircularReport,
        "from_circular",
        classmethod(lambda cls, circular: annotated),
    )
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": 1777997199000,
            "submitter": "A submitter",
            "body": "A body",
        }
    )

    result = CliRunner().invoke(report.main, ["-"], input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "REPORTS:" in result.output


def test_colors_segment_identifiers_and_report_tags():
    """The formatter colors markers and tags without styling segment values."""
    output = report._format_circular(report_circular())

    assert "\x1b[33m[A00]\x1b[0m C.C. Cheung reports:" in output
    assert "\x1b[32m[LOC01]\x1b[0m" in output
    assert "\x1b[34m[MAG01]\x1b[0m" in output
    assert "\x1b[36m[TIM01]\x1b[0m" in output
    assert "\x1b[33m[RED01]\x1b[0m" in output
    assert "\x1b[31m[DUR01]\x1b[0m" in output
    assert "\x1b[96m[FLX01]\x1b[0m" in output
    assert "\x1b[95m[FLU01]\x1b[0m" in output
    assert "\x1b[34m[MAG02]\x1b[0m" in output


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        [],
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": "not a timestamp",
            "submitter": "A submitter",
            "body": "A body",
        },
    ],
)
def test_reports_invalid_circular_data(tmp_path, payload):
    """Invalid circular input is shown as a command error."""
    source = tmp_path / "invalid.json"
    source.write_text(payload if isinstance(payload, str) else json.dumps(payload))

    result = CliRunner().invoke(report.main, [str(source)])

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output
