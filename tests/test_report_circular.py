"""Tests for the report-annotated circular CLI."""

from datetime import datetime
from datetime import UTC
import json

from click.testing import CliRunner
import pytest

from gcn_circular_parser.circulars import CircularReport
from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import EventClassification
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import Magnitude
from gcn_circular_parser.reports import PeakFlux
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import T90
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
            Localization(value=None, anchor=Anchor(ids=[0, 2])),
            Magnitude(
                value=20.1,
                error_plus=None,
                error_minus=None,
                band="r",
                system="AB",
                time=None,
                anchor=Anchor(ids=[1]),
            ),
            EventClassification(value="long_grb", anchor=Anchor(ids=[1, 2])),
            EventTime(value="2026-01-02T03:04:05Z", anchor=Anchor(ids=[2])),
            Redshift(value=0.1, error_plus=None, error_minus=None, anchor=Anchor(ids=[2])),
            T90(value=18, error_plus=None, error_minus=None, anchor=Anchor(ids=[1])),
            Fluence(
                value=2.9e-7,
                error_plus=None,
                error_minus=None,
                band_low=4,
                band_hi=120,
                anchor=Anchor(ids=[1, 2]),
            ),
            PeakFlux(
                value=21,
                error_plus=None,
                error_minus=None,
                band_low=10,
                band_hi=1000,
                duration=0.064,
                anchor=Anchor(ids=[2]),
            ),
            Magnitude(
                value=19.9,
                error_plus=None,
                error_minus=None,
                band="i",
                system=None,
                time=None,
                anchor=Anchor(ids=[1]),
            ),
        ],
    )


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
        "[S01] First sentence. [MAG01] [CLS01] [T9001] [FLU01] [MAG02]\n"
        "\n"
        "[T02] key | value\n"
        "one | two [LOC01] [CLS01] [TIM01] [RED01] [FLU01] [PFL01]\n"
        "\n"
        "REPORTS:\n"
        f"[LOC01]: {annotated.reports[0]}\n"
        f"[MAG01]: {annotated.reports[1]}\n"
        f"[CLS01]: {annotated.reports[2]}\n"
        f"[TIM01]: {annotated.reports[3]}\n"
        f"[RED01]: {annotated.reports[4]}\n"
        f"[T9001]: {annotated.reports[5]}\n"
        f"[FLU01]: {annotated.reports[6]}\n"
        f"[PFL01]: {annotated.reports[7]}\n"
        f"[MAG02]: {annotated.reports[8]}\n"
    )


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
    assert "\x1b[35m[CLS01]\x1b[0m" in output
    assert "\x1b[36m[TIM01]\x1b[0m" in output
    assert "\x1b[33m[RED01]\x1b[0m" in output
    assert "\x1b[31m[T9001]\x1b[0m" in output
    assert "\x1b[95m[FLU01]\x1b[0m" in output
    assert "\x1b[96m[PFL01]\x1b[0m" in output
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
