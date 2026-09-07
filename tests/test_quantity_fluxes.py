"""Tests for source-preserving flux and fluence quantities."""

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser.quantities import AsymmetricUncertainty
from gcn_circular_parser.quantities import EnergyBand
from gcn_circular_parser.quantities import Fluence
from gcn_circular_parser.quantities import Flux
from gcn_circular_parser.quantities import IntegerToken
from gcn_circular_parser.quantities import Quantity
from gcn_circular_parser.quantities import RelativeTimeOffset
from gcn_circular_parser.quantities import SymmetricUncertainty
from gcn_circular_parser.quantities import TimeInterval
from gcn_circular_parser.quantities import UnitTime
from gcn_circular_parser.quantities import UnsignedNumericToken


def token(text: str = "1", segment_id: int = 0) -> UnsignedNumericToken:
    """Return one unsigned numeric token."""
    return UnsignedNumericToken(text=text, segment_id=segment_id)


def make_flux(**changes) -> Flux:
    """Return an ordinary energy flux with optional field changes."""
    fields = {
        "instruments": [],
        "kind": "ordinary",
        "value": token("5.51"),
        "unit": "erg/cm2/s",
        "uncertainty": None,
        "scale": IntegerToken(text="-12", segment_id=0),
        "absorption": "unabsorbed",
        "energy_band": None,
        "integration_window": None,
        "statistical_level": None,
    }
    fields.update(changes)
    return Flux(**fields)


def make_fluence(**changes) -> Fluence:
    """Return a scaled energy fluence with optional field changes."""
    fields = {
        "instruments": [],
        "value": token("1.03"),
        "uncertainty": None,
        "scale": IntegerToken(text="-04", segment_id=0),
        "energy_band": None,
        "integration_window": None,
        "statistical_level": None,
    }
    fields.update(changes)
    return Fluence(**fields)


def test_shared_power_of_ten_preserves_its_written_exponent():
    """A shared exponent remains separate from value and uncertainty mantissas."""
    quantity = make_fluence(uncertainty=SymmetricUncertainty(kind="symmetric", magnitude=token("0.02")))

    assert quantity.value.text == "1.03"
    assert quantity.uncertainty.magnitude.text == "0.02"
    assert quantity.scale.text == "-04"


def test_inline_scientific_notation_does_not_require_a_scale():
    """An inline exponent stays in the source numeric token."""
    quantity = make_flux(value=token("8E-11"), scale=None)

    assert quantity.value.text == "8E-11"
    assert quantity.scale is None


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
def test_inline_scientific_notation_rejects_a_scale(make_quantity):
    """An inline exponent cannot also be stored as a shared scale."""
    with pytest.raises(ValidationError, match="scale must be null"):
        make_quantity(value=token("8E-11"), scale=IntegerToken(text="-11", segment_id=0))


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
@pytest.mark.parametrize(
    "uncertainty",
    [
        SymmetricUncertainty(kind="symmetric", magnitude=token("2e-12")),
        AsymmetricUncertainty(kind="asymmetric", upper=token("0.2"), lower=token("3e-12")),
    ],
)
def test_inline_scientific_notation_in_uncertainty_rejects_a_scale(make_quantity, uncertainty):
    """An uncertainty exponent cannot also receive a shared scale."""
    with pytest.raises(ValidationError, match="scale must be null"):
        make_quantity(uncertainty=uncertainty)


def test_scale_requires_an_integer_token():
    """A shared base-ten exponent cannot contain a decimal part."""
    with pytest.raises(ValidationError):
        IntegerToken(text="-6.0", segment_id=0)


@pytest.mark.parametrize("unit", ["erg/cm2/s", "ph/cm2/s", "millicrab"])
@pytest.mark.parametrize("kind", ["ordinary", "upper_limit", "peak", "average"])
def test_every_flux_kind_accepts_each_flux_unit(kind, unit):
    """The current Flux model represents every supported kind and unit."""
    quantity = make_flux(kind=kind, unit=unit)
    parsed = TypeAdapter(Quantity).validate_python(quantity.model_dump(mode="json"))

    assert quantity.unit.value == unit
    assert type(parsed) is Flux


def test_flux_rejects_non_flux_units():
    """A flux value cannot carry an energy unit."""
    with pytest.raises(ValidationError):
        make_flux(unit="kiloelectronvolt")


def test_flux_accepts_a_one_sided_energy_band():
    """A threshold band preserves its written lower boundary."""
    quantity = make_flux(
        energy_band=EnergyBand(
            start=token("100"),
            start_unit="megaelectronvolt",
            end=None,
            end_unit=None,
        )
    )

    assert quantity.energy_band.start.text == "100"
    assert quantity.energy_band.end is None


def relative_offset(text: str, direction: str = "after") -> RelativeTimeOffset:
    """Return an event-relative offset."""
    return RelativeTimeOffset(
        kind="relative",
        offset=token(text),
        offset_unit=UnitTime.SECOND,
        direction=direction,
    )


@pytest.mark.parametrize(
    "interval",
    [
        TimeInterval(start=None, end=None, duration=token("10"), duration_unit=UnitTime.SECOND),
        TimeInterval(
            start=relative_offset("20.5", "before"),
            end=relative_offset("4.5"),
            duration=None,
            duration_unit=None,
        ),
        TimeInterval(
            start=relative_offset("8.7"),
            end=None,
            duration=token("1"),
            duration_unit=UnitTime.SECOND,
        ),
        TimeInterval(
            start=None,
            end=relative_offset("100"),
            duration=token("100"),
            duration_unit=UnitTime.SECOND,
        ),
        TimeInterval(
            start=relative_offset("20.5", "before"),
            end=relative_offset("4.5"),
            duration=token("25"),
            duration_unit=UnitTime.SECOND,
        ),
    ],
)
def test_flux_accepts_supported_integration_window_shapes(interval):
    """A flux keeps duration-only, bounded, and bound-plus-duration windows."""
    assert make_flux(integration_window=interval).integration_window == interval


def test_integration_window_is_independent_of_flux_kind():
    """An ordinary flux may retain an explicitly stated integration duration."""
    interval = TimeInterval(start=None, end=None, duration=token("1"), duration_unit=UnitTime.MONTH)

    assert make_flux(kind="ordinary", integration_window=interval).integration_window == interval


def test_peak_flux_allows_an_unstated_integration_window():
    """A peak flux remains representable when its bin is absent."""
    assert make_flux(kind="peak").integration_window is None


def test_fluence_has_no_unit_field():
    """Fluence has no separate unit field."""
    fields = make_fluence().model_dump()

    assert "unit" not in fields


def test_fluence_accepts_an_integration_window():
    """A fluence retains the interval over which it was computed."""
    interval = TimeInterval(
        start=None,
        end=relative_offset("100"),
        duration=token("100"),
        duration_unit=UnitTime.SECOND,
    )

    assert make_fluence(integration_window=interval).integration_window == interval
