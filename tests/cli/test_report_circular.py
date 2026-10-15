"""Tests for the report CLI."""

from _llm_samples import command_args

from datetime import datetime
from datetime import UTC
from io import BytesIO
import json

from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import flux
from _reported_samples import localization
from _reported_samples import magnitude
from _reported_samples import radio_flux
from _reported_samples import redshift
from click.testing import CliRunner
from pydantic import TypeAdapter
import pytest

from gcn_circular_parser import reported
from gcn_circular_parser import units
from gcn_circular_parser import circulars
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import AnnotatedLine, Segment
from gcn_circular_tools.cli import report

BODY = "C.C. Cheung reports:\nFirst sentence.\nkey | value\none | two"


def annotated_lines():
    kinds = ["authors", "other", "table", "table"]
    return [AnnotatedLine(id=index, value=value, kind=kinds[index]) for index, value in enumerate(BODY.splitlines())]


def quantity_circular():
    """Return a circular with overlapping sourced quantities."""
    return (
        Circular(
            circularId=44478,
            subject="GRB 260430B: Glowbug gamma-ray detection",
            createdOn=1777997199000,
            submitter="C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            body=BODY,
        ),
        [
            Segment(reference=(0, 20), id=0, value="C.C. Cheung reports:", kind="authors"),
            Segment(reference=(21, 36), id=1, value="First sentence.", kind="other"),
            Segment(reference=(37, len(BODY)), id=2, value="key | value\none | two", kind="table"),
        ],
        [
            localization(2),
            magnitude(1, "20.1", "r"),
            event_time(2),
            redshift(2),
            event_duration(1),
            flux(1),
            fluence(2),
            magnitude(1, "19.9", "i"),
        ],
    )


def quantity_types() -> set[str]:
    """Return every quantity type represented by the Quantity union schema."""
    schema = TypeAdapter(reported.Quantity).json_schema()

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


def test_downloads_and_prints_a_quantity_annotated_circular(config_path, monkeypatch):
    """A circular ID downloads JSON before report extraction."""
    requested_urls = []
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "GRB 260430B: Glowbug gamma-ray detection",
            "createdOn": 1777997199000,
            "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            "body": BODY,
        }
    ).encode()
    annotated = quantity_circular()

    def fake_urlopen(url, timeout):
        requested_urls.append(url)
        return BytesIO(payload)

    monkeypatch.setattr(circulars, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(),
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: annotated[2])

    result = CliRunner().invoke(report.main, command_args(report.main, ["44478"], config_path))

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/44478.json"]
    assert result.output == (
        "TITLE:   GCN CIRCULAR\n"
        "NUMBER:  44478\n"
        "SUBJECT: GRB 260430B: Glowbug gamma-ray detection\n"
        "DATE:    26/05/05 16:06:39 GMT\n"
        "FROM:    C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>\n"
        "\n"
        "[A00] C.C. Cheung reports:\n"
        "\n"
        "[S01] First sentence. [MAG01] [DUR01] [FLX01] [MAG02]\n"
        "\n"
        "[T02] key | value\n"
        "one | two [LOC01] [TIM01] [RED01] [FLU01]\n"
        "\n"
        "QUANTITIES:\n"
        f"[LOC01]: {annotated[2][0].model_dump_json(indent=2)}\n"
        f"[MAG01]: {annotated[2][1].model_dump_json(indent=2)}\n"
        f"[TIM01]: {annotated[2][2].model_dump_json(indent=2)}\n"
        f"[RED01]: {annotated[2][3].model_dump_json(indent=2)}\n"
        f"[DUR01]: {annotated[2][4].model_dump_json(indent=2)}\n"
        f"[FLX01]: {annotated[2][5].model_dump_json(indent=2)}\n"
        f"[FLU01]: {annotated[2][6].model_dump_json(indent=2)}\n"
        f"[MAG02]: {annotated[2][7].model_dump_json(indent=2)}\n"
    )


def test_formats_quantity_references_as_model_dump_json():
    """A quantity reference contains its complete JSON model dump."""
    extracted_quantity = quantity_circular()[2][0]

    reference = report._format_quantity_reference("LOC01", extracted_quantity)
    payload = reference.split(": ", maxsplit=1)[1]

    assert json.loads(payload) == extracted_quantity.model_dump(mode="json")


def test_formats_a_flux_integration_window_as_json():
    """The report CLI exposes the complete quantity payload."""
    interval = reported.TimeInterval(
        start=None,
        end=None,
        duration=reported.UnsignedNumericToken(text="10", segment_id=1),
        duration_unit=units.UnitTime.SECOND,
    )

    reference = report._format_quantity_reference("FLX01", flux(1, integration_window=interval))
    payload = json.loads(reference.split(": ", maxsplit=1)[1])

    assert payload["integration_window"] == {
        "start": None,
        "end": None,
        "duration": {"text": "10", "segment_id": 1},
        "duration_unit": "second",
    }


def test_every_quantity_type_has_a_prefix_and_color():
    """The renderer has a label and color for every quantity model."""
    types = quantity_types()

    assert types <= set(report.QUANTITY_PREFIX)
    assert types <= set(report.QUANTITY_COLOR)


@pytest.mark.parametrize("kind", ["ordinary", "upper_limit", "peak", "average"])
def test_formats_every_flux_kind_with_one_label(kind):
    """Every unified flux kind uses the shared FLX label."""
    source, segments, _ = quantity_circular()
    circular = (source, segments, [flux(1, kind=kind)])

    output = report._format_circular(*circular)

    assert "\x1b[96m[FLX01]\x1b[0m" in output


@pytest.mark.parametrize("kind", ["measure", "upper_limit"])
def test_reports_radio_flux_with_its_own_tag_and_type(kind):
    source, segments, _ = quantity_circular()
    output = report._format_circular(source, segments, [radio_flux(1, kind=kind)])

    assert "\x1b[94m[RFL01]\x1b[0m" in output
    assert '"type": "radio_flux"' in output
    assert f'"kind": "{kind}"' in output


def test_reads_a_circular_from_standard_input(config_path, monkeypatch):
    """A dash passes standard-input JSON to report extraction."""
    annotated = quantity_circular()
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(),
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: annotated[2])
    payload = json.dumps(
        {
            "circularId": 44478,
            "subject": "A subject",
            "createdOn": 1777997199000,
            "submitter": "A submitter",
            "body": BODY,
        }
    )

    result = CliRunner().invoke(report.main, command_args(report.main, ["-"], config_path), input=payload)

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "QUANTITIES:" in result.output


def test_colors_segment_identifiers_and_quantity_tags():
    """The formatter colors markers and tags without styling segment values."""
    output = report._format_circular(*quantity_circular())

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
def test_reports_invalid_circular_data_from_standard_input(config_path, payload):
    """Invalid standard-input circular data is shown as a command error."""
    input_payload = payload if isinstance(payload, str) else json.dumps(payload)

    result = CliRunner().invoke(report.main, command_args(report.main, ["-"], config_path), input=input_payload)

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.output
    assert "Traceback" not in result.output
