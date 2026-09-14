"""Tests for shared circular command input handling."""

from io import BytesIO
from urllib.error import HTTPError
from urllib.error import URLError

from click.testing import CliRunner
import pytest

from gcn_circular_tools import _circular
from gcn_circular_tools import normalize
from gcn_circular_tools import print as print_circular
from gcn_circular_tools import report
from gcn_circular_tools import segment

COMMANDS = [print_circular.main, report.main, normalize.main, segment.main]


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "arguments",
    [
        ["tests/fixtures/044521_circular.json"],
        ["not-a-circular"],
        ["--", "-1"],
    ],
)
def test_rejects_invalid_sources_without_requesting_them(monkeypatch, command, arguments):
    """Only a non-negative ID or standard input is accepted."""

    def unexpected_urlopen(url):
        raise AssertionError(f"Unexpected request for {url}")

    monkeypatch.setattr(_circular, "urlopen", unexpected_urlopen)

    result = CliRunner().invoke(command, arguments)

    assert result.exit_code != 0
    assert "must be a non-negative integer or '-'" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("command", COMMANDS)
def test_help_describes_circular_id_or_standard_input(command):
    """Each command documents its shared source contract."""
    result = CliRunner().invoke(command, ["--help"])

    assert result.exit_code == 0
    assert "CIRCULAR_ID_OR_STDIN" in result.output
    assert "integer GCN ID or - for standard input" in result.output


def test_reports_invalid_downloaded_json_without_a_traceback(monkeypatch):
    """Malformed downloaded JSON is shown as a command error."""
    monkeypatch.setattr(_circular, "urlopen", lambda url: BytesIO(b"not json"))

    result = CliRunner().invoke(print_circular.main, ["45423"])

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output


def test_reports_http_errors_without_a_traceback(monkeypatch):
    """An HTTP download failure is shown as a command error."""

    def fake_urlopen(url):
        raise HTTPError(url, 503, "Service Unavailable", None, None)

    monkeypatch.setattr(_circular, "urlopen", fake_urlopen)

    result = CliRunner().invoke(print_circular.main, ["45423"])

    assert result.exit_code != 0
    assert "Error: Could not download https://gcn.nasa.gov/circulars/45423.json: HTTP 503" in result.output
    assert "Traceback" not in result.output


def test_reports_network_errors_without_a_traceback(monkeypatch):
    """A network download failure is shown as a command error."""

    def fake_urlopen(url):
        raise URLError("connection refused")

    monkeypatch.setattr(_circular, "urlopen", fake_urlopen)

    result = CliRunner().invoke(print_circular.main, ["45423"])

    assert result.exit_code != 0
    assert "Error: Could not download https://gcn.nasa.gov/circulars/45423.json: connection refused" in result.output
    assert "Traceback" not in result.output
