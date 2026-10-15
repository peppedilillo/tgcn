"""Shared circular samples and explicit opt-in for browser tests."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """Provide a JSON configuration and credentials for model commands."""
    from _llm_samples import configuration_data

    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(configuration_data() | {"claims": [{"api": "responses", "settings": {"model": "claim-model"}}]})
    )
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    return path


def pytest_addoption(parser):
    parser.addoption("--run-browser", action="store_true", help="Run Playwright tests using installed Chromium.")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--run-browser"):
        skip = pytest.mark.skip(reason="Use --run-browser to run the browser smoke test.")
        for item in items:
            if "browser" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(
    params=(Path(__file__).parent / "fixtures" / "circulars.jsonl").read_text().splitlines(),
    ids=lambda line: str(json.loads(line)["circularId"]),
)
def circular_json(request):
    """Return one saved circular as JSON bytes."""
    return request.param.encode("utf-8")


@pytest.fixture(
    params=(Path(__file__).parent / "fixtures" / "configs.jsonl").read_text().splitlines(),
    ids=lambda line: json.loads(line)["quantities"][0]["settings"]["model"],
)
def configuration_json(request):
    """Return one saved configuration as JSON bytes."""
    return request.param.encode("utf-8")
