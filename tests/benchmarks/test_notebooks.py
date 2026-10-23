"""Paired notebook scripts execute against the committed benchmark data."""

from pathlib import Path
import runpy

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_lines_notebook(monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)
    runpy.run_path(str(PROJECT_ROOT / "benchmarks/notebooks/lines.py"))


def test_quantities_notebook(monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)
    runpy.run_path(str(PROJECT_ROOT / "benchmarks/notebooks/quantities.py"))
