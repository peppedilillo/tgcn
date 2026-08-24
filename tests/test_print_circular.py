"""Tests for the circular printing CLI."""

import json

from click.testing import CliRunner
import pytest

from scripts import print as print_circular


def test_prints_a_circular(tmp_path):
    """The command renders GCN metadata and the original body."""
    source = tmp_path / "circular.json"
    source.write_text(
        json.dumps(
            {
                "circularId": 45423,
                "subject": "GRB 260822A: GOTO optical upper limit",
                "createdOn": 1787425398000,
                "submitter": "d.s.oneill@bham.ac.uk",
                "body": "D. O'Neill reports:\n\nNo counterpart was detected.",
            }
        )
    )

    result = CliRunner().invoke(print_circular.main, [str(source)])

    assert result.exit_code == 0
    assert result.output == (
        "TITLE:   GCN CIRCULAR\n"
        "NUMBER:  45423\n"
        "SUBJECT: GRB 260822A: GOTO optical upper limit\n"
        "DATE:    26/08/22 19:03:18 GMT\n"
        "FROM:    d.s.oneill@bham.ac.uk\n"
        "\n"
        "D. O'Neill reports:\n"
        "\n"
        "No counterpart was detected.\n"
    )


def test_reads_a_circular_from_standard_input():
    """A dash reads one circular JSON object from standard input."""
    payload = json.dumps(
        {
            "circularId": 45423,
            "subject": "A subject",
            "createdOn": 1787425398000,
            "submitter": "A submitter",
            "body": "A body",
        }
    )

    result = CliRunner().invoke(print_circular.main, ["-"], input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  45423" in result.output
    assert result.output.endswith("A body\n")


@pytest.mark.parametrize("payload", ["", "not json", "{}\n{}"])
def test_reports_invalid_standard_input(payload):
    """Standard input must contain exactly one valid circular."""
    result = CliRunner().invoke(print_circular.main, ["-"], input=payload)

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        [],
        {
            "circularId": 45423,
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

    result = CliRunner().invoke(print_circular.main, [str(source)])

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output
