"""Shared circular samples and explicit opt-in for browser tests."""

import json
from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.addoption("--run-browser", action="store_true", help="Run Playwright tests using installed Chromium.")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--run-browser"):
        skip = pytest.mark.skip(reason="Use --run-browser to run the browser smoke test.")
        for item in items:
            if "browser" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(
    params=Path(__file__).with_name("fixtures.jsonl").read_text().splitlines(),
    ids=lambda line: str(json.loads(line)["circularId"]),
)
def circular_json(request):
    """Return one saved circular as JSON bytes."""
    return request.param.encode("utf-8")
