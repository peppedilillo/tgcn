"""Tests for the circular segmentation CLI."""

from _llm_samples import command_args

from datetime import datetime
from datetime import UTC
from io import BytesIO
import json

from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import AnnotatedLine, Segment
from gcn_circular_tools.cli import segment

BODY = "C.C. Cheung reports:\nFirst sentence.\nkey | value\none | two"


def annotated_lines(body):
    kinds = ["authors", "other", "table", "table"] if body == BODY else ["other"]
    return [AnnotatedLine(id=index, value=value, kind=kinds[index]) for index, value in enumerate(body.splitlines())]


def test_downloads_and_prints_a_segmented_circular(config_path, monkeypatch):
    """A circular ID downloads JSON before segmentation."""
    requested_urls = []
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "GRB 260430B: Glowbug gamma-ray detection",
            "createdOn": 1777997199000,
            "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            "body": BODY,
        }
    ).encode()
    segmented = (
        Circular(
            circularId=44478,
            subject="GRB 260430B: Glowbug gamma-ray detection",
            createdOn=1777997199000,
            submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            body=BODY,
        ),
        [
            Segment(reference=(0, 20), id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(reference=(21, 36), id=1, value="First sentence.", kind="other"),
            Segment(reference=(37, len(BODY)), id=2, value="key | value\none | two", kind="table"),
        ],
    )

    def fake_urlopen(url, timeout):
        requested_urls.append(url)
        return BytesIO(payload)

    monkeypatch.setattr(circulars, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(circular.body),
    )

    result = CliRunner().invoke(segment.main, command_args(segment.main, ["44478"], config_path))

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


def test_reads_a_circular_from_standard_input(config_path, monkeypatch):
    """A dash passes standard-input JSON to the segmenter."""
    segmented = (
        Circular(
            circularId=44478,
            subject="A subject",
            createdOn=1777997199000,
            submitter="A submitter",
            body="A segment.",
        ),
        [Segment(reference=(0, 0), id=0, value="A segment.", kind="other")],
    )
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(circular.body),
    )
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": 1777997199000,
            "submitter": "A submitter",
            "body": "A segment.",
        }
    )

    result = CliRunner().invoke(segment.main, command_args(segment.main, ["-"], config_path), input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "[S00] A segment." in result.output


def test_reports_invalid_circular_data_from_standard_input(
    config_path,
):
    """Invalid standard-input circular JSON is shown as a command error."""
    result = CliRunner().invoke(segment.main, command_args(segment.main, ["-"], config_path), input="not json")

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
def test_reports_malformed_json_data_without_a_traceback_from_standard_input(config_path, payload):
    """Malformed standard-input circular data is a command error."""
    result = CliRunner().invoke(segment.main, command_args(segment.main, ["-"], config_path), input=json.dumps(payload))

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output


def test_colors_segment_identifiers():
    """The command colors identifiers without styling segment values."""
    circular = (
        Circular(
            circularId=44478,
            subject="GRB 260430B: Glowbug gamma-ray detection",
            createdOn=1777997199000,
            submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            body="original body",
        ),
        [
            Segment(reference=(0, 0), id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(reference=(0, 0), id=1, value="First sentence.", kind="other"),
            Segment(reference=(0, 0), id=2, value="key | value", kind="table"),
        ],
    )

    output = segment._format_circular(*circular)

    assert "\x1b[33m[A00]\x1b[0m C.C. Cheung reports:" in output
    assert "\x1b[37m[S01]\x1b[0m First sentence." in output
    assert "\x1b[31m[T02]\x1b[0m key | value" in output
