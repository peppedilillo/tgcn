"""Tests for source-preserving flux and fluence reports."""

from pydantic import ValidationError
import pytest
from report_samples import flux
from report_samples import relation
from report_samples import scalar

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import AsymmetricUncertainty
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import MeasurementWindow
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericRange
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import PowerOfTen
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import TimeReference


def make_flux(quantity_kind="energy", unit="energy_flux", **changes) -> Flux:
    """Return an energy flux with optional field changes."""
    fields = {
        "value": relation("5.51", unit),
        "scale": PowerOfTen(exponent="-12"),
        "is_upper_limit": False,
        "quantity_kind": quantity_kind,
        "temporal_role": "average",
        "absorption": "unabsorbed",
        "energy_band": None,
        "integration": None,
        "statistical_level": None,
        "anchor": Anchor(ids=[0]),
    }
    fields.update(changes)
    return Flux(**fields)


def make_fluence(**changes) -> Fluence:
    """Return a scaled whole-event energy fluence."""
    fields = {
        "value": relation("1.03", "energy_fluence"),
        "scale": PowerOfTen(exponent="-04"),
        "component": "whole_event",
        "energy_band": None,
        "integration": None,
        "statistical_level": None,
        "anchor": Anchor(ids=[0]),
    }
    fields.update(changes)
    return Fluence(**fields)


def test_shared_power_of_ten_preserves_its_written_exponent():
    """A trailing exponent remains separate from its coefficient and error."""
    value = RelationValue(
        value=scalar("1.03", "energy_fluence"),
        uncertainty=SymmetricUncertainty(kind="symmetric", value=NumericToken(text="0.02")),
        kind="eq",
    )

    report = make_fluence(value=value)

    assert report.value.value.value.text == "1.03"
    assert report.value.uncertainty.value.text == "0.02"
    assert report.scale.exponent == "-04"


def test_inline_scientific_notation_does_not_require_a_scale():
    """An inline exponent stays in its original numeric token."""
    report = flux([0], "8e-11")

    assert report.value.value.value.text == "8e-11"
    assert report.scale is None


def test_power_of_ten_requires_an_integer_exponent():
    """A base-ten exponent cannot contain a decimal part."""
    with pytest.raises(ValidationError):
        PowerOfTen(exponent="-6.0")


def test_asymmetric_uncertainty_accepts_unsigned_positive_value():
    """The positive field supplies semantics without requiring a plus sign."""
    uncertainty = AsymmetricUncertainty(
        kind="asymmetric",
        positive=NumericToken(text="0.42"),
        negative=NumericToken(text="-0.47"),
    )

    assert uncertainty.positive.text == "0.42"


@pytest.mark.parametrize(
    ("positive", "negative"),
    [("-0.42", "-0.47"), ("0", "-0.47"), ("0.42", "0.47"), ("0.42", "0")],
)
def test_asymmetric_uncertainty_requires_semantic_signs(positive, negative):
    """Asymmetric error fields must contain values with matching signs."""
    with pytest.raises(ValidationError, match="uncertainty"):
        AsymmetricUncertainty(
            kind="asymmetric",
            positive=NumericToken(text=positive),
            negative=NumericToken(text=negative),
        )


@pytest.mark.parametrize(
    ("quantity_kind", "unit"),
    [
        ("energy", "energy_flux"),
        ("photon", "photon_flux"),
        ("crab", "millicrab"),
    ],
)
def test_flux_kind_accepts_only_its_matching_unit(quantity_kind, unit):
    """Each physical flux kind has one unambiguous source-unit kind."""
    report = make_flux(quantity_kind=quantity_kind, unit=unit)

    assert report.value.value.unit.kind == unit


def test_flux_rejects_a_mismatched_physical_unit():
    """An energy flux cannot carry a photon-flux unit."""
    with pytest.raises(ValidationError, match="flux"):
        make_flux(quantity_kind="energy", unit="photon_flux")


def test_contextual_flux_limit_keeps_its_written_relation():
    """Upper-limit wording does not manufacture a less-than operator."""
    report = make_flux(is_upper_limit=True, value=relation("5", "energy_flux", "eq"))

    assert report.is_upper_limit is True
    assert report.value.kind == "eq"


def test_flux_accepts_a_one_sided_mev_energy_band():
    """A threshold band uses its written lower boundary without an upper one."""
    report = make_flux(
        energy_band=NumericRange(
            start=scalar("100", "megaelectronvolt"),
            end=None,
        )
    )

    assert report.energy_band.start.value.text == "100"
    assert report.energy_band.end is None


def test_fluence_accepts_a_mixed_unit_energy_band():
    """A written keV-to-MeV band preserves both endpoint units."""
    report = make_fluence(
        energy_band=NumericRange(
            start=scalar("20", "kiloelectronvolt"),
            end=scalar("10", "megaelectronvolt"),
        )
    )

    assert report.energy_band.start.unit.kind == "kiloelectronvolt"
    assert report.energy_band.end.unit.kind == "megaelectronvolt"


def test_fluence_rejects_a_non_energy_unit():
    """A fluence value cannot be represented as a photon flux."""
    with pytest.raises(ValidationError, match="fluence"):
        make_fluence(value=relation("1.03", "photon_flux"))


@pytest.mark.parametrize("unit", ["millisecond", "kilosecond", "month", "year"])
def test_measurement_window_accepts_corpus_duration_units(unit):
    """Measurement durations cover the units used by peak and LAT windows."""
    window = MeasurementWindow(duration=relation("1", unit), start=None, end=None)

    assert window.duration.value.unit.kind == unit


def test_measurement_window_requires_timing_information():
    """An empty measurement window is not meaningful."""
    with pytest.raises(ValidationError, match="timing information"):
        MeasurementWindow(duration=None, start=None, end=None)


def test_measurement_window_keeps_a_date_only_endpoint():
    """A written calendar date does not acquire an invented midnight."""
    date = CalendarDate(
        year=NumericToken(text="2008"),
        month=MonthToken(text="08", kind="number"),
        day=NumericToken(text="04"),
    )

    window = MeasurementWindow(duration=None, start=date, end=TimeReference(kind="t0"))

    assert isinstance(window.start, CalendarDate)
    assert isinstance(window.end, TimeReference)


def test_measurement_window_preserves_an_approximate_duration():
    """Approximation belongs to a written integration duration."""
    window = MeasurementWindow(duration=relation("18", "year", "approximate"), start=None, end=None)

    assert window.duration.kind == "approximate"


def test_measurement_window_rejects_a_non_time_duration():
    """An integration duration cannot use an angular unit."""
    with pytest.raises(ValidationError, match="duration"):
        MeasurementWindow(duration=relation("1", "degree"), start=None, end=None)


@pytest.mark.parametrize("component", ["whole_event", "initial_pulse", "extended_emission", None])
def test_fluence_preserves_supported_event_components(component):
    """Whole, component, and unspecified fluences remain distinguishable."""
    report = make_fluence(component=component)

    assert report.component == component
