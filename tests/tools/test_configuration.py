"""Explicit parser setup at benchmark command boundaries."""

import json
from unittest.mock import Mock

from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import llm
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import run

COMMANDS = ["lines", "quantities"]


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
    return manifest, source


def arguments(subcommand, inputs, config_path=None):
    options = ["--config", str(config_path)] if config_path is not None else []
    return [subcommand, *options, str(inputs[0]), str(inputs[1])]


@pytest.mark.parametrize("subcommand", COMMANDS)
def test_model_commands_require_a_configuration_file(subcommand, inputs):
    result = CliRunner().invoke(run.main, arguments(subcommand, inputs))

    assert result.exit_code != 0
    assert "Missing option '--config'" in result.output


@pytest.mark.parametrize("subcommand", COMMANDS)
@pytest.mark.parametrize("failure", ["missing-file", "json", "schema", "credential", "stage", "connection"])
def test_invalid_setup_fails_before_model_calls(subcommand, inputs, config_path, monkeypatch, failure):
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
        stage = subcommand
        del configuration[stage]
        config_path.write_text(json.dumps(configuration))
        expected = "is not configured"
    sdk = Mock(side_effect=AssertionError("No model work should start"))
    monkeypatch.setattr(llm, "OpenAI", sdk)

    result = CliRunner().invoke(run.main, arguments(subcommand, inputs, config_path))

    assert result.exit_code != 0
    assert expected in result.output
    assert result.stdout == ""
    sdk.assert_not_called()


@pytest.mark.parametrize("subcommand", COMMANDS)
def test_commands_use_configured_connection_and_attempts(subcommand, inputs, config_path, monkeypatch):
    configuration = json.loads(config_path.read_text())
    if subcommand == "lines":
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

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)

    result = CliRunner().invoke(run.main, arguments(subcommand, inputs, config_path))

    assert result.exit_code == 0, result.exception
    expected = ["lines"] if subcommand == "lines" else ["lines", "quantities"]
    assert calls == expected
