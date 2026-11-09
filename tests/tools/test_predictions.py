"""Saved predictions follow the current call metadata format."""

import json
from pathlib import Path

import pytest

from gcn_circular_parser.llm import Meta

PREDICTIONS = Path(__file__).resolve().parents[2] / "benchmarks/dataset/predictions"


@pytest.mark.parametrize("path", sorted(PREDICTIONS.glob("*.jsonl")), ids=lambda path: path.name)
def test_saved_prediction_metadata_matches_current_format(path):
    """Each saved call has complete, JSON-ready metadata."""
    for line in path.read_text().split("\n"):
        if not line.strip():
            continue
        record = json.loads(line)
        assert set(record) == {"meta", "data"}
        for call in record["meta"]:
            assert "stage" in call
            payload = {key: value for key, value in call.items() if key != "stage"}

            assert Meta.model_validate(payload).model_dump(mode="json") == payload
