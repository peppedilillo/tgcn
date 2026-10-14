"""Reviewer HTTP contracts, exercised without opening server sockets."""

from copy import deepcopy
import json

from _review_samples import annotation
from _review_samples import raw_magnitude
from _review_samples import store
from _reported_samples import radio_flux
from click.testing import CliRunner
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from gcn_circular_parser import reported
from gcn_circular_tools.benchmarks import review
from gcn_circular_tools.benchmarks._review.api import create_app

ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture
def client(store):
    with TestClient(create_app(store, ORIGIN), base_url=ORIGIN) as client:
        html = client.get("/").text
        token = html.split('name="review-token" content="')[1].split('"')[0]
        client.headers["X-Review-Token"] = token
        yield client


def test_read_validate_save_round_trip(client):
    record = client.get("/api/circulars/1").json()
    payload = {"draft": json.dumps([raw_magnitude("r")]), "revision": record["revision"]}
    checked = client.post("/api/circulars/1/validate", json=payload)
    assert checked.status_code == 200
    assert checked.json()["valid"]
    assert checked.json()["changes"][0]["after_text"] == '"r"'
    saved = client.post("/api/circulars/1/save", json=payload)
    assert saved.status_code == 200
    assert saved.json()["label"]["quantities"][0]["band"] == "r"


def test_schema_exposes_current_radio_and_high_energy_types(client):
    schema = client.get("/api/schema").json()
    definitions = schema["$defs"]

    assert definitions["RadioFlux"]["properties"]["type"]["const"] == "radio_flux"
    assert definitions["HEFlux"]["properties"]["type"]["const"] == "he_flux"
    assert definitions["HEFluence"]["properties"]["type"]["const"] == "he_fluence"
    assert "frequency" in definitions["RadioFlux"]["properties"]
    assert "rms" in definitions["RadioFlux"]["properties"]


def test_radio_edit_validation_and_save_round_trip(client, store):
    def token(text):
        return reported.UnsignedNumericToken(text=text, segment_id=0)

    raw = radio_flux(
        unit="uJy",
        measurement="integrated",
        uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("9")),
        frequency=reported.FrequencyRange(
            start=reported.Frequency(value=token("4.82"), unit="gigahertz"),
            end=reported.Frequency(value=token("5.33"), unit="gigahertz"),
        ),
        rms=reported.ImageRMS(value=token("7"), unit="uJy/beam"),
    ).model_dump(mode="json")
    record = annotation([raw])
    record["segments"][0]["value"] = "59 9 4.82 5.33 5.34 7"
    records = list(store.load_snapshot().records.values())
    records[0] = record
    store.labels_path.write_text("\n".join(json.dumps(item) for item in records) + "\n")
    store.predictions[1] = deepcopy(record)
    revision = client.get("/api/circulars/1").json()["revision"]

    invalid = deepcopy(raw)
    invalid["rms"]["unit"] = "Jy/sky"
    rejected = client.post("/api/circulars/1/validate", json={"draft": json.dumps([invalid]), "revision": revision})
    assert not rejected.json()["valid"]
    assert any(item["path"] == "quantities[0].rms.unit" for item in rejected.json()["diagnostics"])
    assert (
        client.post("/api/circulars/1/save", json={"draft": json.dumps([invalid]), "revision": revision}).status_code
        == 422
    )

    edited = deepcopy(raw)
    edited["frequency"]["end"]["value"]["text"] = "5.34"
    draft = json.dumps([edited])
    checked = client.post("/api/circulars/1/validate", json={"draft": draft, "revision": revision})
    assert checked.status_code == 200
    assert checked.json()["valid"]
    saved = client.post("/api/circulars/1/save", json={"draft": draft, "revision": revision})

    assert saved.status_code == 200
    assert saved.json()["label"]["quantities"] == [edited]
    assert store.load_snapshot().records[1]["quantities"] == [edited]
    normalized = saved.json()["comparison"]["label"]["items"][0]["normalized"]
    assert normalized["unit"] == "Jy"
    assert normalized["rms"] == {"$type": "ImageRMS", "value": "0.000007", "unit": "Jy/beam"}
    assert normalized["uncertainty"] == {"$type": "Uncertainty", "upper": "0.000009", "lower": "0.000009"}


@pytest.mark.parametrize(
    "payload",
    [
        {"draft": [], "revision": "x"},
        {"draft": "[]"},
        {"draft": "[]", "revision": "x", "unknown": True},
    ],
)
def test_request_envelope_errors_are_readable(client, payload):
    response = client.post("/api/circulars/1/validate", json=payload)
    assert response.status_code == 422
    assert response.json()["details"]["diagnostics"]


def test_post_requires_session_token(client):
    del client.headers["X-Review-Token"]
    assert client.post("/api/circulars/1/save", json={"draft": "[]", "revision": "x"}).status_code == 403


def test_foreign_origin_is_rejected(client):
    assert client.get("/", headers={"Origin": "https://example.com"}).status_code == 403


def test_foreign_host_is_rejected(client):
    assert client.get("/", headers={"Host": "example.com"}).status_code == 403


def test_missing_circular_has_readable_error(client):
    response = client.get("/api/circulars/999")
    assert response.status_code == 404
    assert "not in the manifest" in response.json()["error"]


@pytest.mark.parametrize("operation", ["validate", "save"])
def test_external_change_is_a_conflict(client, store, operation):
    revision = client.get("/api/circulars/1").json()["revision"]
    store.labels_path.write_text(json.dumps(annotation([])))
    response = client.post(f"/api/circulars/1/{operation}", json={"draft": "[]", "revision": revision})
    assert response.status_code == 409
    assert "changed on disk" in response.json()["error"]


def test_invalid_whole_label_cannot_be_saved(client):
    revision = client.get("/api/circulars/1").json()["revision"]
    response = client.post("/api/circulars/1/save", json={"draft": "[{}]", "revision": revision})
    assert response.status_code == 422
    assert response.json()["details"]["diagnostics"]


def test_comparison_preserves_large_integer_text(client, store):
    store.predictions[1]["quantities"] = [{"value": 9007199254740993}]
    revision = store.load_snapshot().revision
    result = client.post(
        "/api/circulars/1/compare",
        json={
            "label_text": '{"value":9007199254740992}',
            "prediction_index": 0,
            "view": "raw",
            "revision": revision,
        },
    ).json()
    assert result["differences"] == [
        {
            "path": '$["value"]',
            "kind": "changed",
            "before_text": "9007199254740992",
            "after_text": "9007199254740993",
        }
    ]


def test_comparison_distinguishes_integer_and_float(client, store):
    store.predictions[1]["quantities"] = [1.0]
    result = client.post(
        "/api/circulars/1/compare",
        json={
            "label_text": "1",
            "prediction_index": 0,
            "view": "raw",
            "revision": store.load_snapshot().revision,
        },
    ).json()
    assert result["differences"] == [
        {
            "path": "$",
            "kind": "changed",
            "before_text": "1",
            "after_text": "1.0",
        }
    ]


def test_selected_comparison_does_not_validate_the_whole_draft(client):
    revision = client.get("/api/circulars/1").json()["revision"]
    assert not client.post(
        "/api/circulars/1/validate",
        json={
            "draft": "[{}",
            "revision": revision,
        },
    ).json()["valid"]
    response = client.post(
        "/api/circulars/1/compare",
        json={
            "label_text": json.dumps(raw_magnitude("r")),
            "prediction_index": 0,
            "view": "normalized",
            "revision": revision,
        },
    )
    assert response.status_code == 200
    assert response.json()["available"]


def test_missing_prediction_selection_is_readable(client):
    revision = client.get("/api/circulars/1").json()["revision"]
    response = client.post(
        "/api/circulars/1/compare",
        json={
            "label_text": "{}",
            "prediction_index": 99,
            "view": "raw",
            "revision": revision,
        },
    )
    assert response.status_code == 404


def test_file_error_is_readable(client, store, monkeypatch):
    revision = store.load_snapshot().revision

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("gcn_circular_tools.benchmarks._review.store.os.replace", fail)
    response = client.post("/api/circulars/1/save", json={"draft": "[]", "revision": revision})
    assert response.status_code == 500
    assert "disk full" in response.json()["error"]


def test_cli_rejects_id_outside_manifest(store):
    result = CliRunner().invoke(
        review.main,
        [
            "999",
            "--manifest",
            str(store.labels_path.parent / "manifest.jsonl"),
            "--labels",
            str(store.labels_path),
            "--predictions",
            str(store.predictions_path),
        ],
    )
    assert result.exit_code != 0
    assert "not in the manifest" in result.output


def test_static_assets_are_served_with_local_protections(client):
    for path in ("/", "/app.js", "/style.css"):
        result = client.get(path)
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        assert result.headers["Content-Security-Policy"] == "default-src 'self'; frame-ancestors 'none'"


def test_loaded_filenames_are_escaped_in_page_header(client, store, tmp_path):
    """Input names and full-path tooltips are rendered safely, even with HTML characters."""
    from html import escape

    store.labels_path = tmp_path / '<labels & "review">.jsonl'

    html = client.get("/").text

    for path in (store.manifest_path, store.labels_path, store.predictions_path):
        assert f'title="{escape(str(path))}">{escape(path.name)}</dd>' in html
    assert '<labels & "review">' not in html


def test_record_includes_its_manifest_metadata(client, store):
    """Circular metadata comes from the manifest, including optional missing fields."""
    expected = [json.loads(line) for line in store.manifest_path.read_text().splitlines()]

    assert client.get("/api/circulars/1").json()["metadata"] == expected[0]
    assert client.get("/api/circulars/2").json()["metadata"] == expected[1]
