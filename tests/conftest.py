"""Explicit opt-in for the browser smoke test."""

import pytest


def pytest_addoption(parser):
    parser.addoption("--run-browser", action="store_true", help="Run Playwright tests using installed Chromium.")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--run-browser"):
        skip = pytest.mark.skip(reason="Use --run-browser to run the browser smoke test.")
        for item in items:
            if "browser" in item.keywords:
                item.add_marker(skip)
