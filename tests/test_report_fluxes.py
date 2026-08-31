"""Tests for source-preserving flux and fluence reports."""

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import EnergyBand
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import IntegerToken
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import UnsignedNumericToken


def token(text: str = "1") -> UnsignedNumericToken:
    """Return one unsigned numeric token."""
    return UnsignedNumericToken(text=text)


def make_flux(**changes) -> Flux:
    """Return an ordinary energy flux with optional field changes."""
    fields = {
        "kind": "ordinary",
        "value": token("5.51"),
        "unit": "erg/cm2/s",
        "relation": "eq",
        "uncertainty": None,
        "scale": IntegerToken(text="-12"),
        "absorption": "unabsorbed",
        "energy_band": None,
        "peak_timescale": None,
        "peak_timescale_unit": None,
        "statistical_level": None,
        "anchor": Anchor(ids=[0]),
    }
    fields.update(changes)
    return Flux(**fields)


def make_fluence(**changes) -> Fluence:
    """Return a scaled whole-event energy fluence."""
    fields = {
        "value": token("1.03"),
        "uncertainty": None,
        "scale": IntegerToken(text="-04"),
        "component": "whole_event",
        "energy_band": None,
        "statistical_level": None,
        "anchor": Anchor(ids=[0]),
    }
    fields.update(changes)
    return Fluence(**fields)


def test_shared_power_of_ten_preserves_its_written_exponent():
    """A shared exponent remains separate from value and uncertainty mantissas."""
    report = make_fluence(uncertainty=SymmetricUncertainty(kind="symmetric", magnitude=token("0.02")))

    assert report.value.text == "1.03"
    assert report.uncertainty.magnitude.text == "0.02"
    assert report.scale.text == "-04"


def test_inline_scientific_notation_does_not_require_a_scale():
    """An inline exponent stays in the source numeric token."""
    report = make_flux(value=token("8E-11"), scale=None)

    assert report.value.text == "8E-11"
    assert report.scale is None


def test_scale_requires_an_integer_token():
    """A shared base-ten exponent cannot contain a decimal part."""
    with pytest.raises(ValidationError):
        IntegerToken(text="-6.0")


@pytest.mark.parametrize("unit", ["erg/cm2/s", "ph/cm2/s", "millicrab"])
@pytest.mark.parametrize("kind", ["ordinary", "upper_limit", "peak", "average"])
def test_every_flux_kind_accepts_each_flux_unit(kind, unit):
    """The current Flux model represents every supported kind and unit."""
    report = make_flux(kind=kind, unit=unit)
    parsed = TypeAdapter(Report).validate_python(report.model_dump(mode="json"))

    assert report.unit.value == unit
    assert type(parsed) is Flux


def test_flux_rejects_non_flux_units():
    """A flux value cannot carry an energy unit."""
    with pytest.raises(ValidationError):
        make_flux(unit="kiloelectronvolt")


def test_flux_accepts_a_one_sided_energy_band():
    """A threshold band preserves its written lower boundary."""
    report = make_flux(
        energy_band=EnergyBand(
            start=token("100"),
            start_unit="megaelectronvolt",
            end=None,
            end_unit=None,
        )
    )

    assert report.energy_band.start.text == "100"
    assert report.energy_band.end is None


def test_ordinary_flux_rejects_a_peak_timescale():
    """A peak bin length belongs only to peak fluxes."""
    with pytest.raises(ValidationError, match="peak timescale"):
        make_flux(peak_timescale=token(), peak_timescale_unit="second")


def test_peak_timescale_requires_its_unit():
    """A peak bin length and its unit are one optional quantity."""
    with pytest.raises(ValidationError, match="peak timescale"):
        make_flux(kind="peak", peak_timescale=token(), peak_timescale_unit=None)


def test_peak_timescale_rejects_non_peak_units():
    """Peak bins use only seconds or milliseconds."""
    with pytest.raises(ValidationError):
        make_flux(kind="peak", peak_timescale=token("1"), peak_timescale_unit="minute")


def test_peak_flux_allows_an_unstated_timescale():
    """A peak flux remains representable when its bin length is absent."""
    assert make_flux(kind="peak").peak_timescale is None


def test_fluence_has_no_removed_unit_or_relation_fields():
    """Fluence keeps only its current source-preserving fields."""
    fields = make_fluence().model_dump()

    assert "unit" not in fields
    assert "relation" not in fields


@pytest.mark.parametrize("component", ["whole_event", "pulse", "extended_emission", None])
def test_fluence_preserves_supported_event_components(component):
    """Whole, component, and unspecified fluences remain distinguishable."""
    assert make_fluence(component=component).component == component


def test_report_rejects_legacy_flux_type_tags():
    """Flux variants are values of kind, not report type."""
    payload = make_flux(kind="upper_limit").model_dump(mode="json")
    payload["type"] = "upper_limit_flux"

    with pytest.raises(ValidationError):
        TypeAdapter(Report).validate_python(payload)
