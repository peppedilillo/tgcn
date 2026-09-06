"""Tests for the quantity-annotated circular CLI."""

from datetime import datetime
from datetime import UTC
from io import BytesIO
import json

from click.testing import CliRunner
from pydantic import TypeAdapter
import pytest
from quantity_samples import event_duration
from quantity_samples import event_time
from quantity_samples import fluence
from quantity_samples import flux
from quantity_samples import localization
from quantity_samples import magnitude
from quantity_samples import redshift

from gcn_circular_parser.circulars import CircularQuantity
from gcn_circular_parser.quantities import Quantity
from gcn_circular_parser.quantities import TimeInterval
from gcn_circular_parser.quantities import UnitTime
from gcn_circular_parser.quantities import UnsignedNumericToken
from gcn_circular_parser.segmenter import Segment
from scripts import _circular
from scripts import quantity


def quantity_circular() -> CircularQuantity:
    """Return a circular with overlapping anchored quantities."""
    return CircularQuantity(
        number=44478,
        subject="GRB 260430B: Glowbug gamma-ray detection",
        date=datetime(2026, 5, 5, 16, 6, 39, tzinfo=UTC),
        submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
        body=[
            Segment(id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(id=1, value="First sentence.", kind="other"),
            Segment(id=2, value="key | value\none | two", kind="table"),
        ],
        quantities=[
            localization([0, 2]),
            magnitude([1], "20.1", "r"),
            event_time([2]),
            redshift([2]),
            event_duration([1]),
            flux([1]),
            fluence([2]),
            magnitude([1], "19.9", "i"),
        ],
    )


def quantity_types() -> set[str]:
    """Return every quantity type represented by the Quantity union schema."""
    schema = TypeAdapter(Quantity).json_schema()

    def types_from(value: dict[str, object]) -> set[str]:
        reference = value.get("$ref")
        if reference is not None:
            definition = schema["$defs"][reference.rsplit("/", maxsplit=1)[-1]]
            return types_from(definition)

        type_schema = value.get("properties", {}).get("type", {})
        if "const" in type_schema:
            return {type_schema["const"]}

        return set().union(*(types_from(item) for item in value.get("anyOf", [])))

    return types_from(schema)


def test_downloads_and_prints_a_quantity_annotated_circular(monkeypatch):
    """A circular ID downloads JSON before quantity extraction."""
    requested_urls = []
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "GRB 260430B: Glowbug gamma-ray detection",
            "createdOn": 1777997199000,
            "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            "body": "original body",
        }
    ).encode()
    annotated = quantity_circular()

    def fake_urlopen(url):
        requested_urls.append(url)
        return BytesIO(payload)

    monkeypatch.setattr(_circular, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        quantity.CircularQuantity,
        "from_circular",
        classmethod(lambda cls, circular: annotated),
    )

    result = CliRunner().invoke(quantity.main, ["44478"])

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/44478.json"]
    assert result.output == (
        "TITLE:   GCN CIRCULAR\n"
        "NUMBER:  44478\n"
        "SUBJECT: GRB 260430B: Glowbug gamma-ray detection\n"
        "DATE:    26/05/05 16:06:39 GMT\n"
        "FROM:    C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>\n"
        "\n"
        "[A00] C.C. Cheung reports: [LOC01]\n"
        "\n"
        "[S01] First sentence. [MAG01] [DUR01] [FLX01] [MAG02]\n"
        "\n"
        "[T02] key | value\n"
        "one | two [LOC01] [TIM01] [RED01] [FLU01]\n"
        "\n"
        "QUANTITIES:\n"
        f"[LOC01]: {annotated.quantities[0].model_dump_json(indent=2)}\n"
        f"[MAG01]: {annotated.quantities[1].model_dump_json(indent=2)}\n"
        f"[TIM01]: {annotated.quantities[2].model_dump_json(indent=2)}\n"
        f"[RED01]: {annotated.quantities[3].model_dump_json(indent=2)}\n"
        f"[DUR01]: {annotated.quantities[4].model_dump_json(indent=2)}\n"
        f"[FLX01]: {annotated.quantities[5].model_dump_json(indent=2)}\n"
        f"[FLU01]: {annotated.quantities[6].model_dump_json(indent=2)}\n"
        f"[MAG02]: {annotated.quantities[7].model_dump_json(indent=2)}\n"
    )


def test_formats_quantity_references_as_model_dump_json():
    """A quantity reference contains its complete JSON model dump."""
    extracted_quantity = quantity_circular().quantities[0]

    reference = quantity._format_quantity_reference("LOC01", extracted_quantity)
    payload = reference.split(": ", maxsplit=1)[1]

    assert json.loads(payload) == extracted_quantity.model_dump(mode="json")


def test_formats_a_flux_integration_window_as_json():
    """The quantity CLI exposes the complete quantity payload."""
    interval = TimeInterval(
        start=None,
        end=None,
        duration=UnsignedNumericToken(text="10"),
        duration_unit=UnitTime.SECOND,
    )

    reference = quantity._format_quantity_reference("FLX01", flux([1], integration_window=interval))
    payload = json.loads(reference.split(": ", maxsplit=1)[1])

    assert payload["integration_window"] == {
        "start": None,
        "end": None,
        "duration": {"text": "10"},
        "duration_unit": "second",
    }


def test_every_quantity_type_has_a_prefix_and_color():
    """The renderer has a label and color for every quantity model."""
    types = quantity_types()

    assert types <= set(quantity.QUANTITY_PREFIX)
    assert types <= set(quantity.QUANTITY_COLOR)


@pytest.mark.parametrize("kind", ["ordinary", "upper_limit", "peak", "average"])
def test_formats_every_flux_kind_with_one_label(kind):
    """Every unified flux kind uses the shared FLX label."""
    circular = quantity_circular().model_copy(update={"quantities": [flux([1], kind=kind)]})

    output = quantity._format_circular(circular)

    assert "\x1b[96m[FLX01]\x1b[0m" in output


def test_reads_a_circular_from_standard_input(monkeypatch):
    """A dash passes standard-input JSON to quantity extraction."""
    annotated = quantity_circular()
    monkeypatch.setattr(
        quantity.CircularQuantity,
        "from_circular",
        classmethod(lambda cls, circular: annotated),
    )
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": 1777997199000,
            "submitter": "A submitter",
            "body": "A body",
        }
    )

    result = CliRunner().invoke(quantity.main, ["-"], input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "QUANTITIES:" in result.output


def test_colors_segment_identifiers_and_quantity_tags():
    """The formatter colors markers and tags without styling segment values."""
    output = quantity._format_circular(quantity_circular())

    assert "\x1b[33m[A00]\x1b[0m C.C. Cheung reports:" in output
    assert "\x1b[32m[LOC01]\x1b[0m" in output
    assert "\x1b[34m[MAG01]\x1b[0m" in output
    assert "\x1b[36m[TIM01]\x1b[0m" in output
    assert "\x1b[33m[RED01]\x1b[0m" in output
    assert "\x1b[31m[DUR01]\x1b[0m" in output
    assert "\x1b[96m[FLX01]\x1b[0m" in output
    assert "\x1b[95m[FLU01]\x1b[0m" in output
    assert "\x1b[34m[MAG02]\x1b[0m" in output


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        [],
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": "not a timestamp",
            "submitter": "A submitter",
            "body": "A body",
        },
    ],
)
def test_reports_invalid_circular_data_from_standard_input(payload):
    """Invalid standard-input circular data is shown as a command error."""
    input_payload = payload if isinstance(payload, str) else json.dumps(payload)

    result = CliRunner().invoke(quantity.main, ["-"], input=input_payload)

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output
