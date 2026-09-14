"""Small benchmark files shared by reviewer tests."""

import json

from _reported_samples import magnitude
import pytest

from gcn_circular_tools.benchmarks._review.store import ReviewStore
from gcn_circular_tools.benchmarks._review.store import RevisionConflict


def raw_magnitude(band="g"):
    return magnitude(0, band=band).model_dump(mode="json")


def annotation(quantities=None, identifier=1):
    return {
        "circularId": identifier,
        "segments": [{"id": 0, "value": "Magnitude 20.1 in g and r; repeated 20.1.", "kind": "other"}],
        "quantities": [raw_magnitude()] if quantities is None else quantities,
        "metadata": {"keep": True},
    }


def save_after_signal(paths, revision, band, ready, start, results):
    """Save from a separate process after announcing that it is ready."""
    reviewer = ReviewStore(*paths)
    ready.put("ready")
    start.wait()
    ready.put("saving")
    try:
        reviewer.save(1, json.dumps([raw_magnitude(band)]), revision)
    except RevisionConflict:
        results.put("conflict")
    except Exception as error:
        results.put(f"error: {error!r}")
    else:
        results.put("saved")


@pytest.fixture
def store(tmp_path):
    manifest = tmp_path / "manifest.jsonl"
    labels = tmp_path / "labels.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    manifest.write_text(
        json.dumps(
            {
                "circularId": 1,
                "subject": "GRB <test>: photometry",
                "eventId": "GRB test",
                "createdOn": 1767225600000,
                "submitter": "A submitter <observer@example.org>",
                "is_curated": False,
            }
        )
        + '\n{"circularId":2}\n'
    )
    labels.write_bytes((json.dumps(annotation()) + "\r\n\r\n" + json.dumps(annotation(identifier=2))).encode())
    predictions.write_text(json.dumps(annotation()) + "\n")
    return ReviewStore(manifest, labels, predictions)
