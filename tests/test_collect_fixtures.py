"""Tests for the fixture collection CLI."""

from urllib.error import HTTPError

from click.testing import CliRunner

from scripts import collect_fixtures


class Response:
    """Minimal HTTP response used by fixture collector tests."""

    def __init__(self, content: bytes) -> None:
        self.content = content

    def read(self) -> bytes:
        """Return the response body."""
        return self.content

    def __enter__(self) -> "Response":
        """Enter the response context manager."""
        return self

    def __exit__(self, *args: object) -> None:
        """Exit the response context manager."""


def test_downloads_json_circulars_with_zero_padded_names(monkeypatch, tmp_path):
    """The default format downloads JSON fixtures with standard names."""
    requested_urls = []

    def fake_urlopen(url):
        requested_urls.append(url)
        return Response(b'{"id": 42}')

    monkeypatch.setattr(collect_fixtures, "urlopen", fake_urlopen)

    result = CliRunner().invoke(
        collect_fixtures.main,
        ["42", "43", "--output", str(tmp_path)],
    )

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/42.json"]
    assert (tmp_path / "000042_circular.json").read_bytes() == b'{"id": 42}'


def test_downloads_text_circulars(monkeypatch, tmp_path):
    """The text format selects the text endpoint and extension."""
    requested_urls = []

    def fake_urlopen(url):
        requested_urls.append(url)
        return Response(b"circular content")

    monkeypatch.setattr(collect_fixtures, "urlopen", fake_urlopen)

    result = CliRunner().invoke(
        collect_fixtures.main,
        ["42", "43", "--format", "text", "--output", str(tmp_path)],
    )

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/42.txt"]
    assert (tmp_path / "000042_circular.txt").read_bytes() == b"circular content"


def test_skips_existing_circular_without_requesting_it(monkeypatch, tmp_path):
    """Existing fixture files are retained without a network request."""
    target = tmp_path / "000042_circular.json"
    target.write_bytes(b"existing content")

    def unexpected_urlopen(url):
        raise AssertionError(f"Unexpected request for {url}")

    monkeypatch.setattr(collect_fixtures, "urlopen", unexpected_urlopen)

    result = CliRunner().invoke(
        collect_fixtures.main,
        ["42", "43", "--output", str(tmp_path)],
    )

    assert result.exit_code == 0
    assert target.read_bytes() == b"existing content"


def test_creates_output_directory(monkeypatch, tmp_path):
    """Missing output directories are created before downloading."""
    output = tmp_path / "nested" / "fixtures"
    monkeypatch.setattr(collect_fixtures, "urlopen", lambda url: Response(b"content"))

    result = CliRunner().invoke(
        collect_fixtures.main,
        ["42", "43", "--output", str(output)],
    )

    assert result.exit_code == 0
    assert (output / "000042_circular.json").exists()


def test_skips_missing_circular_and_continues(monkeypatch, tmp_path):
    """A missing circular does not prevent later IDs from downloading."""

    def fake_urlopen(url):
        if url.endswith("42.json"):
            raise HTTPError(url, 404, "Not Found", None, None)
        return Response(b"later circular")

    monkeypatch.setattr(collect_fixtures, "urlopen", fake_urlopen)

    result = CliRunner().invoke(
        collect_fixtures.main,
        ["42", "44", "--output", str(tmp_path)],
    )

    assert result.exit_code == 0
    assert "Skipping 42: circular not found." in result.stderr
    assert not (tmp_path / "000042_circular.json").exists()
    assert (tmp_path / "000043_circular.json").read_bytes() == b"later circular"


def test_rejects_invalid_intervals():
    """Negative starts and empty or descending ranges are rejected."""
    runner = CliRunner()

    negative_start = runner.invoke(collect_fixtures.main, ["--", "-1", "1"])
    empty_range = runner.invoke(collect_fixtures.main, ["1", "1"])
    descending_range = runner.invoke(collect_fixtures.main, ["2", "1"])

    assert negative_start.exit_code != 0
    assert "start: must be non-negative" in negative_start.output
    assert empty_range.exit_code != 0
    assert "end: must be greater than start" in empty_range.output
    assert descending_range.exit_code != 0
    assert "end: must be greater than start" in descending_range.output
