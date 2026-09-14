"""Tests for the circular segmentation CLI."""

from datetime import datetime
from datetime import UTC
from io import BytesIO
import json

from click.testing import CliRunner
import pytest

from gcn_circular_parser.circulars import CircularSegment
from gcn_circular_parser.segmenter import Segment
from gcn_circular_tools import _circular
from gcn_circular_tools.cli import segment


def test_downloads_and_prints_a_segmented_circular(monkeypatch):
    """A circular ID downloads JSON before segmentation."""
    requested_urls = []
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "GRB 260430B: Glowbug gamma-ray detection",
            "createdOn": 1777997199000,
            "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            "body": "original body",
        }
    ).encode()
    segmented = CircularSegment(
        number=44478,
        subject="GRB 260430B: Glowbug gamma-ray detection",
        date=datetime(2026, 5, 5, 16, 6, 39, tzinfo=UTC),
        submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
        body=[
            Segment(id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(id=1, value="First sentence.", kind="other"),
            Segment(id=2, value="key | value\none | two", kind="table"),
        ],
    )

    def fake_urlopen(url):
        requested_urls.append(url)
        return BytesIO(payload)

    monkeypatch.setattr(_circular, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        segment.CircularSegment,
        "from_circular",
        classmethod(lambda cls, circular: segmented),
    )

    result = CliRunner().invoke(segment.main, ["44478"])

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/44478.json"]
    assert result.output == (
        "TITLE:   GCN CIRCULAR\n"
        "NUMBER:  44478\n"
        "SUBJECT: GRB 260430B: Glowbug gamma-ray detection\n"
        "DATE:    26/05/05 16:06:39 GMT\n"
        "FROM:    C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>\n"
        "\n"
        "[A00] C.C. Cheung reports:\n"
        "\n"
        "[S01] First sentence.\n"
        "\n"
        "[T02] key | value\n"
        "one | two\n"
    )


def test_reads_a_circular_from_standard_input(monkeypatch):
    """A dash passes standard-input JSON to the segmenter."""
    segmented = CircularSegment(
        number=44478,
        subject="A subject",
        date=datetime(2026, 5, 5, 16, 6, 39, tzinfo=UTC),
        submitter="A submitter",
        body=[Segment(id=0, value="A segment.", kind="other")],
    )
    monkeypatch.setattr(
        segment.CircularSegment,
        "from_circular",
        classmethod(lambda cls, circular: segmented),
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

    result = CliRunner().invoke(segment.main, ["-"], input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "[S00] A segment." in result.output


def test_reports_invalid_circular_data_from_standard_input():
    """Invalid standard-input circular JSON is shown as a command error."""
    result = CliRunner().invoke(segment.main, ["-"], input="not json")

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output


@pytest.mark.parametrize(
    "payload",
    [
        [],
        None,
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": "not a timestamp",
            "submitter": "A submitter",
            "body": "A body",
        },
    ],
)
def test_reports_malformed_json_data_without_a_traceback_from_standard_input(payload):
    """Malformed standard-input circular data is a command error."""
    result = CliRunner().invoke(segment.main, ["-"], input=json.dumps(payload))

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output


def test_colors_segment_identifiers():
    """The command colors identifiers without styling segment values."""
    circular = CircularSegment(
        number=44478,
        subject="GRB 260430B: Glowbug gamma-ray detection",
        date=datetime(2026, 5, 5, 16, 6, 39, tzinfo=UTC),
        submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
        body=[
            Segment(id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(id=1, value="First sentence.", kind="other"),
            Segment(id=2, value="key | value", kind="table"),
        ],
    )

    output = segment._format_circular(circular)

    assert "\x1b[33m[A00]\x1b[0m C.C. Cheung reports:" in output
    assert "\x1b[37m[S01]\x1b[0m First sentence." in output
    assert "\x1b[31m[T02]\x1b[0m key | value" in output
