"""Small benchmark files shared by reviewer tests."""

import json

from _reported_samples import magnitude
import pytest

from gcn_circular_tools._review.store import ReviewStore


def raw_magnitude(band="g"):
    return magnitude(0, band=band).model_dump(mode="json")


def annotation(quantities=None, identifier=1):
    return {
        "circularId": identifier,
        "segments": [{"id": 0, "value": "Magnitude 20.1 in g and r; repeated 20.1.", "kind": "other"}],
        "quantities": [raw_magnitude()] if quantities is None else quantities,
        "metadata": {"keep": True},
    }


@pytest.fixture
def store(tmp_path):
    manifest = tmp_path / "manifest.jsonl"
    labels = tmp_path / "labels.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    manifest.write_text('{"circularId":1,"is_devel":true}\n{"circularId":2,"is_devel":false}\n')
    labels.write_bytes((json.dumps(annotation()) + "\r\n\r\n" + json.dumps(annotation(identifier=2))).encode())
    predictions.write_text(json.dumps(annotation()) + "\n")
    return ReviewStore(manifest, labels, predictions)
