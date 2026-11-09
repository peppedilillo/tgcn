"""Shared circular samples and parser configuration."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """Provide a JSON configuration and credentials for model commands."""
    from _llm_samples import configuration_data

    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(configuration_data() | {"claims": [{"api": "responses", "model": "claim-model", "parameters": {}}]})
    )
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    return path


@pytest.fixture(
    params=(Path(__file__).parent / "fixtures" / "circulars.jsonl").read_text().splitlines(),
    ids=lambda line: str(json.loads(line)["circularId"]),
)
def circular_json(request):
    """Return one saved circular as JSON bytes."""
    return request.param.encode("utf-8")


@pytest.fixture(
    params=(Path(__file__).parent / "fixtures" / "configs.jsonl").read_text().splitlines(),
    ids=lambda line: json.loads(line)["quantities"][0]["model"],
)
def configuration_json(request):
    """Return one saved configuration as JSON bytes."""
    return request.param.encode("utf-8")
