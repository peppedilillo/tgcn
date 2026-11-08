"""Display CLI summaries of performed model calls."""
from _llm_samples import command_args

import json
import re

from _reported_samples import redshift
import click
from click.testing import CliRunner
import pytest

from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser import circulars, llm
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import _display
from gcn_circular_tools.cli import normalize, report, segment


@pytest.fixture
def meta():
    """Synthetic call metadata independent of production settings."""
    return llm.Meta(
        success=True,
        elapsed_seconds=1.25,
        response_id="response",
        url="https://example.invalid/responses",
        settings=RequestSettings(api="responses", model="line-model", parameters={}),
        usage=llm.TokenUsage(input=1234, output=20, cached_input=0, reasoning=30),
    )


@pytest.fixture
def payload():
    """One circular with a measurable redshift."""
    return json.dumps(
        {
            "circularId": 1,
            "subject": "Example",
            "createdOn": 1777997199000,
            "submitter": "Example",
            "body": "Redshift is 0.5.",
        }
    )


def test_summary_formats_time_and_token_counts(meta):
    """Known counts include zeros and readable thousands separators."""
    rows = click.unstyle(_display.format_call_summary([("lines", meta)])).splitlines()
    assert rows[2].split() == ["lines", "line-model", "OK", "1.2s", "1,234", "20", "0", "30"]


@pytest.mark.parametrize("usage", [None, llm.TokenUsage(input=0)])
def test_summary_preserves_unknown_usage(meta, usage):
    """Unknown counts remain unknown, including partial provider usage."""
    output = click.unstyle(_display.format_call_summary([("lines", meta.model_copy(update={'usage': usage}))]))
    expected = ["—"] * 4 if usage is None else ["0", "—", "—", "—"]
    assert output.splitlines()[2].split()[-4:] == expected


def test_summary_aligns_columns_for_different_model_lengths(meta):
    """Wider values expand columns without disrupting either row."""
    other = meta.model_copy(update={'settings': meta.settings.model_copy(update={"model": "longer-quantity-model"})})
    rows = click.unstyle(_display.format_call_summary([("lines", meta), ("quantities", other)])).splitlines()[1:]
    positions = [[match.start() for match in re.finditer(r"\S+", row)] for row in rows]
    assert len(positions[0]) == 8
    assert all(position[:3] == positions[0][:3] for position in positions)
    ends = [[match.end() for match in re.finditer(r"\S+", row)] for row in rows]
    assert all(end[3:] == ends[0][3:] for end in ends)


def test_summary_styles_heading_and_status(meta):
    """Color distinguishes successful and failed calls."""
    output = _display.format_call_summary([("lines", meta), ("quantities", meta.model_copy(update={'success': False}))])
    assert click.style("LLM CALLS:", bold=True) in output
    assert click.style("OK    ", fg="green") in output
    assert click.style("FAILED", fg="red") in output


def test_summary_is_empty_without_calls():
    """Operations that skip the model produce no summary."""
    assert _display.format_call_summary([]) == ""


@pytest.mark.parametrize("command", [segment, report, normalize])
def test_cli_appends_summary_after_existing_output(config_path, monkeypatch, meta, payload, command):
    """Each CLI prints its original content before the ordered call table."""
    quantity_meta = meta.model_copy(update={'settings': meta.settings.model_copy(update={"model": "qty-model"})})

    def annotate(circular, *, on_call, **kwargs):
        on_call(meta)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, on_call, **kwargs):
        on_call(quantity_meta)
        return [redshift(0, "0.5")]

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=payload)

    assert result.exit_code == 0, result.exception
    body, summary = result.stdout.split("\n\nLLM CALLS:\n")
    assert "[S00] Redshift is 0.5." in body
    if command is report:
        assert "QUANTITIES:" in body
        assert '"redshift"' in body
    elif command is normalize:
        assert "NORMALIZED QUANTITIES:" in body
        assert '"Redshift"' in body
    rows = summary.splitlines()[1:]
    expected_stages = ["lines"] if command is segment else ["lines", "quantities"]
    assert [row.split()[0] for row in rows] == expected_stages
    assert "\x1b" not in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("command", [report, normalize])
def test_failed_extraction_shows_collected_calls(config_path, monkeypatch, meta, payload, command):
    """A failed extraction preserves annotation history and the exception."""
    error = RuntimeError("Extraction failed")

    def annotate(circular, *, on_call, **kwargs):
        on_call(meta)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, on_call, **kwargs):
        on_call(meta.model_copy(update={'success': False}))
        raise error

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=payload)

    assert result.exit_code != 0
    assert result.exception is error
    rows = result.stdout.splitlines()[-2:]
    assert [(row.split()[0], row.split()[2]) for row in rows] == [("lines", "OK"), ("quantities", "FAILED")]


@pytest.mark.parametrize("command", [segment, report, normalize])
def test_failed_annotation_shows_its_call(config_path, monkeypatch, meta, payload, command):
    """The first stage can fail while still reporting its performed call."""
    error = RuntimeError("Annotation failed")

    def annotate(circular, *, on_call, **kwargs):
        on_call(meta.model_copy(update={'success': False}))
        raise error

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=payload)
    assert result.exception is error
    assert result.stdout.splitlines()[-1].split()[:3] == ["lines", "line-model", "FAILED"]


@pytest.mark.parametrize("command", [segment, report, normalize])
def test_cli_reports_annotation_repair(config_path, monkeypatch, meta, payload, command):
    """Every display tool uses the shared fallback and shows both attempts."""
    configuration = json.loads(config_path.read_text())
    for stage in ("lines", "quantities"):
        configuration[stage].append({"api": "responses", "model": "repair-model", "parameters": {}})
    config_path.write_text(json.dumps(configuration))
    attempts = []

    def annotate(circular, *, settings=None, on_call, **kwargs):
        attempts.append(settings)
        success = len(attempts) == 2
        on_call(meta.model_copy(update={'success': success, 'settings': settings or meta.settings}))
        if not success:
            raise llm.ModelOutputError("Bad annotation")
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, on_call, **kwargs):
        on_call(meta)
        return []

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=payload)

    assert result.exit_code == 0, result.exception
    rows = result.stdout.split("LLM CALLS:\n")[1].splitlines()[1:]
    assert [row.split()[:3] for row in rows[:2]] == [
        ["lines", "line-model", "FAILED"],
        ["lines", "repair-model", "OK"],
    ]
    assert len(attempts) == 2


@pytest.mark.parametrize("command", [report, normalize])
def test_cli_repairs_quantities_without_repeating_annotation(config_path, monkeypatch, meta, payload, command):
    """Quantity repairs keep completed annotations and appear after them."""
    configuration = json.loads(config_path.read_text())
    for stage in ("lines", "quantities"):
        configuration[stage].append({"api": "responses", "model": "repair-model", "parameters": {}})
    config_path.write_text(json.dumps(configuration))
    annotations = []
    attempts = []

    def annotate(circular, *, on_call, **kwargs):
        annotations.append(circular)
        on_call(meta)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, settings=None, on_call, **kwargs):
        attempts.append(segments)
        success = len(attempts) == 2
        on_call(meta.model_copy(update={'success': success, 'settings': settings or meta.settings}))
        if not success:
            raise llm.ModelOutputError("Bad quantity")
        return [redshift(0, "0.5")]

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=payload)

    assert result.exit_code == 0, result.exception
    rows = result.stdout.split("LLM CALLS:\n")[1].splitlines()[1:]
    assert [(row.split()[0], row.split()[2]) for row in rows] == [
        ("lines", "OK"),
        ("quantities", "FAILED"),
        ("quantities", "OK"),
    ]
    assert len(annotations) == 1
    assert len(attempts) == 2
    assert attempts[0] is attempts[1]


@pytest.mark.parametrize("command", [segment, report, normalize])
def test_empty_circular_omits_summary(config_path, payload, command):
    """An empty body needs no model calls or footer."""
    data = json.loads(payload)
    data["body"] = ""
    result = CliRunner().invoke(command.main, command_args(command.main, ["-"], config_path), input=json.dumps(data))
    assert result.exit_code == 0
    assert "LLM CALLS:" not in result.stdout
