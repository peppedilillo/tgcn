"""Explicit parser setup at model command boundaries."""

import json
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from gcn_circular_parser import circulars, llm
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import _circular
from gcn_circular_tools.benchmarks import run
from gcn_circular_tools.cli import normalize, parse, report, segment

COMMANDS = [
    pytest.param(segment.main, None, id="segment"),
    pytest.param(report.main, None, id="report"),
    pytest.param(normalize.main, None, id="normalize"),
    pytest.param(parse.main, None, id="parse"),
    pytest.param(run.main, "lines", id="run-lines"),
    pytest.param(run.main, "quantities", id="run-quantities"),
]


@pytest.fixture
def inputs(tmp_path):
    payload = {
        "circularId": 1,
        "subject": "Example",
        "createdOn": 1767225600000,
        "submitter": "Example",
        "body": "Some text.",
    }
    manifest = tmp_path / "manifest.jsonl"
    source = tmp_path / "circulars.jsonl"
    manifest.write_text('{"circularId":1}\n')
    source.write_text(json.dumps(payload) + "\n")
    return manifest, source, json.dumps(payload)


def arguments(subcommand, inputs, config_path=None):
    options = ["--config", str(config_path)] if config_path is not None else []
    if subcommand is None:
        return [*options, "-"]
    return [subcommand, *options, str(inputs[0]), str(inputs[1])]


@pytest.mark.parametrize("command, subcommand", COMMANDS)
def test_model_commands_require_a_configuration_file(command, subcommand, inputs):
    result = CliRunner().invoke(command, arguments(subcommand, inputs), input=inputs[2])

    assert result.exit_code != 0
    assert "Missing option '--config'" in result.output


@pytest.mark.parametrize("command, subcommand", COMMANDS)
@pytest.mark.parametrize("failure", ["missing-file", "json", "schema", "credential", "stage", "connection"])
def test_invalid_setup_fails_before_model_calls(command, subcommand, inputs, config_path, monkeypatch, failure):
    if failure == "missing-file":
        config_path.unlink()
        expected = "does not exist"
    elif failure == "json":
        config_path.write_text("invalid json")
        expected = "Invalid JSON"
    elif failure == "schema":
        config_path.write_text("{}")
        expected = "Field required"
    elif failure == "credential":
        monkeypatch.delenv("LLM_API_KEY")
        expected = "LLM_API_KEY"
    elif failure == "connection":
        configuration = json.loads(config_path.read_text())
        configuration["lines"].append({"api": "decisions", "model": "fallback", "parameters": {}})
        config_path.write_text(json.dumps(configuration))
        expected = "No connection configured for 'decisions'"
    else:
        configuration = json.loads(config_path.read_text())
        stage = "lines" if command is segment.main or subcommand == "lines" else "quantities"
        del configuration[stage]
        config_path.write_text(json.dumps(configuration))
        expected = "is not configured"
    read_source = Mock(side_effect=AssertionError("Inputs must not be read"))
    sdk = Mock(side_effect=AssertionError("No model work should start"))
    monkeypatch.setattr(_circular, "read_circular", read_source)
    monkeypatch.setattr(llm, "OpenAI", sdk)

    result = CliRunner().invoke(command, arguments(subcommand, inputs, config_path), input=inputs[2])

    assert result.exit_code != 0
    assert expected in result.output
    assert result.stdout == ""
    read_source.assert_not_called()
    sdk.assert_not_called()


@pytest.mark.parametrize("command, subcommand", COMMANDS)
def test_commands_use_configured_connection_and_attempts(command, subcommand, inputs, config_path, monkeypatch):
    configuration = json.loads(config_path.read_text())
    if command is segment.main or subcommand == "lines":
        del configuration["quantities"]
        config_path.write_text(json.dumps(configuration))
    calls = []

    def record(stage, client, settings):
        assert client == llm.Client(configuration["api_urls"]["responses"], "test-key")
        assert settings.model_dump(mode="json") == configuration[stage][0]
        calls.append(stage)

    def annotate(circular, *, client, settings, on_call):
        record("lines", client, settings)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, client, settings, on_call):
        record("quantities", client, settings)
        return []

    def extract_claims(circular, segments, quantities, *, client, settings, on_call):
        record("claims", client, settings)
        return []

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    monkeypatch.setattr(circulars, "extract_claims", extract_claims)

    result = CliRunner().invoke(command, arguments(subcommand, inputs, config_path), input=inputs[2])

    assert result.exit_code == 0, result.exception
    expected = ["lines"] if command is segment.main or subcommand == "lines" else ["lines", "quantities"]
    if command is parse.main:
        expected.append("claims")
    assert calls == expected
