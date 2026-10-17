"""Tests for the normalize CLI."""

from _llm_samples import command_args

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from decimal import Decimal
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
import click
from click.testing import CliRunner
import pytest

from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import units
from gcn_circular_parser import circulars
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import AnnotatedLine, Segment
from gcn_circular_tools.cli import normalize

BODY = "C.C. Cheung reports:\nFirst sentence.\nkey | value\none | two"


def annotated_lines():
    kinds = ["authors", "other", "table", "table"]
    return [AnnotatedLine(id=index, value=value, kind=kinds[index]) for index, value in enumerate(BODY.splitlines())]


def quantity_circular():
    """Return a circular with quantities from multiple source segments."""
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


def circular_payload() -> bytes:
    """Return one downloadable circular payload."""
    return json.dumps(
        {
            "circularId": 44478,
            "subject": "GRB 260430B: Glowbug gamma-ray detection",
            "createdOn": 1777997199000,
            "submitter": "C.C. Cheung at Naval Research Lab <cheung@nrl.navy.mil>",
            "body": BODY,
        }
    ).encode()


def test_downloads_and_prints_a_normalized_circular(config_path, monkeypatch):
    """A circular ID downloads JSON before extraction and normalization."""
    requested_urls = []
    annotated = quantity_circular()

    def fake_urlopen(url, timeout):
        requested_urls.append(url)
        return BytesIO(circular_payload())

    monkeypatch.setattr(circulars, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(),
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: annotated[2])

    result = CliRunner().invoke(normalize.main, command_args(normalize.main, ["44478"], config_path))

    assert result.exit_code == 0
    assert requested_urls == ["https://gcn.nasa.gov/circulars/44478.json"]
    assert "[S01] First sentence. [MAG01] [DUR01] [FLX01] [MAG02]" in result.output
    assert "one | two [LOC01] [TIM01] [RED01] [FLU01]" in result.output
    assert "NORMALIZED QUANTITIES:" in result.output
    assert '"type": "Localization"' in result.output
    assert '"type": "Point"' in result.output
    assert '"value": "20.1"' in result.output
    assert '"value_seconds": "18"' in result.output
    assert '"value_erg_per_cm2": "1.2E-6"' in result.output
    assert '"unit": "ph/cm2/s"' in result.output
    assert "segment_id" not in result.output


def test_reads_a_circular_from_standard_input(config_path, monkeypatch):
    """A dash passes standard-input JSON to extraction and normalization."""
    monkeypatch.setattr(
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: annotated_lines(),
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: quantity_circular()[2])

    result = CliRunner().invoke(
        normalize.main, command_args(normalize.main, ["-"], config_path), input=circular_payload().decode()
    )

    assert result.exit_code == 0
    assert "NUMBER:  44478" in result.output
    assert "NORMALIZED QUANTITIES:" in result.output


def test_colors_identifiers_and_tags_from_the_reported_quantities():
    """Normalized references retain reported labels, colors, and source tags."""
    output = normalize._format_circular(*quantity_circular())

    assert "\x1b[37m[S01]\x1b[0m First sentence." in output
    assert "\x1b[32m[LOC01]\x1b[0m" in output
    assert "\x1b[34m[MAG01]\x1b[0m" in output
    assert "\x1b[36m[TIM01]\x1b[0m" in output
    assert "\x1b[33m[RED01]\x1b[0m" in output
    assert "\x1b[31m[DUR01]\x1b[0m" in output
    assert "\x1b[96m[FLX01]\x1b[0m" in output
    assert "\x1b[95m[FLU01]\x1b[0m" in output
    assert "\x1b[34m[MAG02]\x1b[0m" in output


@pytest.mark.parametrize(
    "frequency, expected",
    [
        (
            reported.Frequency(value=reported.UnsignedNumericToken(text="6", segment_id=1), unit="gigahertz"),
            "6",
        ),
        (
            reported.FrequencyRange(
                start=reported.Frequency(
                    value=reported.UnsignedNumericToken(text="4820", segment_id=1), unit="megahertz"
                ),
                end=reported.Frequency(
                    value=reported.UnsignedNumericToken(text="5.33", segment_id=1), unit="gigahertz"
                ),
            ),
            {"type": "FrequencyRange", "start_ghz": "4.820", "end_ghz": "5.33"},
        ),
    ],
)
def test_radio_frequency_display_names_its_ghz_unit(frequency, expected):
    quantity = radio_flux(1, frequency=frequency)
    displayed = normalize._display_value(normalized.normalize(quantity))

    assert displayed["frequency_ghz"] == expected
    assert "frequency" not in displayed
    assert "frequency" in quantity.model_dump(mode="json")


def test_radio_display_keeps_source_uncertainty_separate_from_image_rms():
    token = lambda value: reported.UnsignedNumericToken(text=value, segment_id=1)
    quantity = radio_flux(
        1,
        unit="uJy",
        measurement="integrated",
        uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("9")),
        rms=reported.ImageRMS(value=token("7"), unit="uJy/beam"),
    )
    source, segments, _ = quantity_circular()
    output = normalize._format_circular(source, segments, [quantity])
    displayed = normalize._display_value(normalized.normalize(quantity))

    assert "\x1b[94m[RFL01]\x1b[0m" in output
    assert displayed["unit"] == "Jy"
    assert displayed["uncertainty"] == {"type": "Uncertainty", "upper": "0.000009", "lower": "0.000009"}
    assert displayed["rms"] == {"type": "ImageRMS", "value": "0.000007", "unit": "Jy/beam"}
    assert normalize._display_value(normalized.normalize(radio_flux(1)))["unit"] == "Jy/beam"


def test_forwards_the_utc_publication_year_to_every_normalization(monkeypatch):
    """A publication near midnight is normalized against its UTC year."""
    source, segments, quantities = quantity_circular()
    source = source.model_copy(update={"createdOn": 1798759800000})
    circular = (source, segments, quantities)
    calls = []

    def fake_normalize(quantity, *, reference_year, segments):
        calls.append((quantity, reference_year))
        return normalized.Redshift(
            value=Decimal("0.1"),
            uncertainty=None,
            method=None,
            instruments=(),
        )

    monkeypatch.setattr(normalize.normalized, "normalize", fake_normalize)

    normalize._format_circular(*circular)

    assert [quantity for quantity, _ in calls] == circular[2]
    assert [reference_year for _, reference_year in calls] == [2026] * len(circular[2])


def test_display_values_preserve_precision_units_and_geometry_types():
    """The display-only serializer names concrete values and canonical units."""
    position = normalized.SkyPosition(ra=Decimal("1.20"), dec=Decimal("-2.30"))
    geometries = [
        normalized.Point(position=position),
        normalized.Circle(position=position, radius=Decimal("0.50")),
        normalized.Rectangle(
            position=position,
            ra_minus=Decimal("0.1"),
            ra_plus=Decimal("0.2"),
            dec_minus=Decimal("0.3"),
            dec_plus=Decimal("0.4"),
        ),
        normalized.Ellipse(
            position=position, semi_major=Decimal("0.5"), semi_minor=Decimal("0.4"), orientation=Decimal("30.0")
        ),
        normalized.Polygon(
            vertices=(
                position,
                normalized.SkyPosition(ra=Decimal("2"), dec=Decimal("3")),
                normalized.SkyPosition(ra=Decimal("3"), dec=Decimal("4")),
            ),
            center=None,
        ),
        normalized.Annulus(center=position, inner_radius=Decimal("0.1"), outer_radius=Decimal("0.2")),
    ]
    fluence_value = normalized.HEFluence(
        value=Decimal("1.20"),
        uncertainty=normalized.Uncertainty(upper=Decimal("0.03"), lower=Decimal("0.02")),
        energy_band=normalized.EnergyBand(start=Decimal("15.0"), end=Decimal("150.00")),
        integration_duration=Decimal("0.50"),
        integration_bounds=None,
        confidence=None,
        instruments=(),
    )
    flux_value = normalized.HEFlux(
        value=Decimal("1.20"),
        unit=units.UnitFlux.ERG_CM2_S,
        uncertainty=normalized.Uncertainty(upper=Decimal("0.030"), lower=Decimal("0.02")),
        is_peak=False,
        absorption=None,
        energy_band=None,
        integration_duration=None,
        integration_bounds=None,
        confidence=None,
        instruments=(),
    )

    rendered_fluence = normalize._display_value(fluence_value)
    rendered_flux = normalize._display_value(flux_value)
    rendered_geometries = [normalize._display_value(geometry) for geometry in geometries]

    assert rendered_fluence == {
        "type": "HEFluence",
        "value_erg_per_cm2": "1.20E+0",
        "uncertainty_erg_per_cm2": {"type": "Uncertainty", "upper": "3E-2", "lower": "2E-2"},
        "energy_band": {"type": "EnergyBand", "start_keV": "15.0", "end_keV": "150.00"},
        "integration_duration_seconds": "0.50",
        "integration_bounds": None,
        "confidence": None,
        "instruments": [],
        "reference": [],
    }
    assert rendered_flux["value"] == "1.20E+0"
    assert rendered_flux["uncertainty"] == {"type": "Uncertainty", "upper": "3.0E-2", "lower": "2E-2"}
    assert rendered_flux["unit"] == "erg/cm2/s"
    assert [geometry["type"] for geometry in rendered_geometries] == [
        "Point",
        "Circle",
        "Rectangle",
        "Ellipse",
        "Polygon",
        "Annulus",
    ]
    assert rendered_geometries[1]["radius_degrees"] == "0.50"
    assert rendered_geometries[0]["position"]["ra_degrees"] == "1.20"


@pytest.mark.parametrize(
    ("index", "quantity"),
    [
        ("MAG01", magnitude(1, is_upper_limit=True)),
        ("FLX01", flux(1, kind="upper_limit", unit=units.UnitFlux.ERG_CM2_S)),
    ],
)
def test_formats_upper_limits_with_their_wrapped_type(index, quantity):
    """Upper limits retain both their wrapper and underlying quantity type."""
    reference = normalize._format_quantity_reference(index, quantity, 2026)
    payload = json.loads(reference.split(": ", maxsplit=1)[1])

    assert payload["type"] == "UpperLimit"
    assert payload["quantity"]["type"] in {"Magnitude", "HEFlux"}


@pytest.mark.parametrize("form", ["circle", "ellipse", "mixture"])
def test_displays_localization_systematics_with_explicit_units(form):
    """Systematic terms retain their units and separate confidence in CLI output."""
    position = normalized.SkyPosition(ra=Decimal("1"), dec=Decimal("2"))
    geometry = (
        normalized.Ellipse(position=position, semi_major=Decimal("1"), semi_minor=Decimal("0.5"), orientation=None)
        if form == "ellipse"
        else normalized.Circle(position=position, radius=Decimal("1"))
    )
    confidence = normalized.Confidence(kind="percent", value=Decimal("90")) if form == "ellipse" else None
    systematics = (
        normalized.SystematicMixture(
            components=(
                normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("52")),
                normalized.SystematicMixtureComponent(error=Decimal("0.2"), weight=Decimal("47")),
            )
        )
        if form == "mixture"
        else normalized.RadialSystematic(error=Decimal("0.1"), confidence=confidence)
    )
    quantity = normalized.Localization(
        geometry=geometry, confidence=None, error_role="statistical", instruments=(), systematics=systematics
    )

    payload = normalize._display_value(quantity)

    assert payload["confidence"] is None
    if form == "mixture":
        assert payload["systematics"] == {
            "type": "SystematicMixture",
            "components": [
                {"type": "SystematicMixtureComponent", "error_degrees": "0.1", "weight_percent": "52"},
                {"type": "SystematicMixtureComponent", "error_degrees": "0.2", "weight_percent": "47"},
            ],
        }
    else:
        assert payload["systematics"] == {
            "type": "RadialSystematic",
            "error_degrees": "0.1",
            "confidence": {"type": "Confidence", "kind": "percent", "value": "90"} if form == "ellipse" else None,
        }


def test_displays_unsupported_normalization_and_continues(monkeypatch):
    """One unsupported quantity does not hide later normalized quantities."""
    unsupported = localization(1)
    supported = magnitude(2)
    source, segments, _ = quantity_circular()
    circular = (source, segments, [unsupported, supported])

    def fake_normalize(quantity, *, reference_year, segments):
        if quantity is unsupported:
            raise NotImplementedError("Example normalization is not supported.")
        return normalized.Magnitude(
            value=Decimal("20.1"),
            uncertainty=None,
            band=None,
            system=None,
            time=None,
            time_role=None,
            confidence=None,
            instruments=(),
        )

    monkeypatch.setattr(normalize.normalized, "normalize", fake_normalize)

    output = normalize._format_circular(*circular)

    unstyled_output = click.unstyle(output)

    assert "[LOC01]: Unsupported normalization: Example normalization is not supported." in unstyled_output
    assert '[MAG01]: {\n  "type": "Magnitude"' in unstyled_output


def test_propagates_unexpected_normalization_errors(monkeypatch):
    """Only explicit unsupported-normalization errors are handled per quantity."""
    monkeypatch.setattr(
        normalize.normalized,
        "normalize",
        lambda quantity, *, reference_year, segments: (_ for _ in ()).throw(ValueError("broken quantity")),
    )

    with pytest.raises(ValueError, match="broken quantity"):
        normalize._format_circular(*quantity_circular())
