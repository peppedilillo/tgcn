"""Tests for source-preserving flux, fluence, and integration reports."""

import json

from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import ValidationError
import pytest
from report_samples import flux
from report_samples import relation
from report_samples import scalar

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import AnchoredInterval
from gcn_circular_parser.reports import AsymmetricUncertainty
from gcn_circular_parser.reports import AverageFlux
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import EndpointInterval
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import IntegerToken
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import PeakFlux
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import RelativeInstant
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import TimeDuration
from gcn_circular_parser.reports import TimeReference
from gcn_circular_parser.reports import TimeRepresentations
from gcn_circular_parser.reports import TimeUnit
from gcn_circular_parser.reports import UnsignedNumericToken
from gcn_circular_parser.reports import ValueInterval


def duration(text: str = "1", unit: str = "second") -> TimeDuration:
    """Return a source-preserving time duration."""
    return TimeDuration(
        value=UnsignedNumericToken(text=text),
        unit=TimeUnit(text=None, kind=unit),
    )


def time_reference(kind: str = "t0") -> TimeRepresentations:
    """Return one named time boundary."""
    return TimeRepresentations(values=[TimeReference(kind=kind)])


def make_flux(model=Flux, quantity_kind="energy", unit="energy_flux", **changes):
    """Return a flux variant with optional field changes."""
    fields = {
        "value": relation("5.51", unit),
        "scale": IntegerToken(text="-12"),
        "is_upper_limit": False,
        "quantity_kind": quantity_kind,
        "absorption": "unabsorbed",
        "energy_band": None,
        "statistical_level": None,
        "anchor": Anchor(ids=[0]),
    }
    if model is PeakFlux:
        fields["peak_timescale"] = None
    if model is AverageFlux:
        fields["integration"] = None
    fields.update(changes)
    return model(**fields)


def make_fluence(**changes) -> Fluence:
    """Return a scaled whole-event energy fluence."""
    fields = {
        "value": relation("1.03", "energy_fluence"),
        "scale": IntegerToken(text="-04"),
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
        uncertainty=SymmetricUncertainty(
            kind="symmetric",
            magnitude=UnsignedNumericToken(text="0.02"),
        ),
        relation="eq",
    )

    report = make_fluence(value=value)

    assert report.value.value.value.text == "1.03"
    assert report.value.uncertainty.magnitude.text == "0.02"
    assert report.scale.text == "-04"


def test_inline_scientific_notation_does_not_require_a_scale():
    """An inline exponent stays in its original numeric token."""
    report = flux([0], "8e-11")

    assert report.value.value.value.text == "8e-11"
    assert report.scale is None


def test_scale_requires_an_integer_token():
    """A base-ten exponent cannot contain a decimal part."""
    with pytest.raises(ValidationError):
        IntegerToken(text="-6.0")


def test_asymmetric_uncertainty_uses_unsigned_magnitudes():
    """Error direction comes from the field rather than a written sign."""
    uncertainty = AsymmetricUncertainty(
        kind="asymmetric",
        upper=UnsignedNumericToken(text="0.42"),
        lower=UnsignedNumericToken(text="0.47"),
    )

    assert uncertainty.upper.text == "0.42"
    assert uncertainty.lower.text == "0.47"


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
    assert report.value.relation == "eq"


def test_flux_accepts_a_one_sided_mev_energy_band():
    """A threshold band uses its written lower boundary without an upper one."""
    report = make_flux(
        energy_band=ValueInterval(
            start=scalar("100", "megaelectronvolt"),
            end=None,
        )
    )

    assert report.energy_band.start.value.text == "100"
    assert report.energy_band.end is None


@pytest.mark.parametrize(
    "model, expected_type",
    [(Flux, "flux"), (PeakFlux, "peak_flux"), (AverageFlux, "average_flux")],
)
def test_flux_variants_have_distinct_report_types(model, expected_type):
    """Each concrete flux report has an unambiguous wire tag."""
    assert make_flux(model).type == expected_type


def test_ordinary_flux_rejects_temporal_fields():
    """An ordinary flux cannot silently become peak or windowed."""
    with pytest.raises(ValidationError, match="integration"):
        make_flux(integration=duration())

    with pytest.raises(ValidationError, match="peak_timescale"):
        make_flux(peak_timescale=duration())


def test_peak_flux_keeps_only_its_timescale():
    """A peak flux stores its bin length but no integration window."""
    report = make_flux(PeakFlux, peak_timescale=duration("64", "millisecond"))

    assert report.peak_timescale.value.text == "64"
    with pytest.raises(ValidationError, match="integration"):
        make_flux(PeakFlux, integration=duration())


def test_peak_flux_allows_an_unstated_timescale():
    """A peak flux remains representable when no bin length is reported."""
    assert make_flux(PeakFlux).peak_timescale is None


def test_average_flux_accepts_a_duration_only_window():
    """An integration timescale does not require an invented anchor."""
    report = make_flux(AverageFlux, integration=duration("18", "year"))

    assert isinstance(report.integration, TimeDuration)


def test_average_flux_accepts_an_anchored_window():
    """A duration before T0 is a span rather than a relative instant."""
    window = AnchoredInterval(
        anchor=time_reference(),
        duration=duration("1", "month"),
        direction="before",
    )

    report = make_flux(AverageFlux, integration=window)

    assert report.integration.direction == "before"


def test_endpoint_interval_keeps_written_boundaries_and_duration():
    """Endpoint spans retain only explicitly written timing."""
    date = CalendarDate(
        year=UnsignedNumericToken(text="2008"),
        month=MonthToken(text="08", kind="number"),
        day=UnsignedNumericToken(text="04"),
    )
    window = EndpointInterval(
        start=TimeRepresentations(values=[date]),
        end=time_reference(),
        duration=duration("1", "day"),
    )

    assert isinstance(window.start.values[0], CalendarDate)
    assert isinstance(window.end.values[0], TimeReference)
    assert window.duration.value.text == "1"


def test_endpoint_interval_keeps_equivalent_boundary_representations():
    """One endpoint can retain equivalent reference and relative forms."""
    start = TimeRepresentations(
        values=[
            TimeReference(kind="t0"),
            RelativeInstant(
                kind="relative",
                offset=duration("0", "second"),
                direction="after",
                reference=TimeReference(kind="t0"),
            ),
        ]
    )
    window = EndpointInterval(start=start, end=time_reference("detection"), duration=None)

    assert len(window.start.values) == 2
    assert window.duration is None


@pytest.mark.parametrize(
    "unit",
    ["millisecond", "second", "kilosecond", "minute", "hour", "day", "month", "year"],
)
def test_time_duration_accepts_supported_units(unit):
    """Time durations cover every corpus integration unit."""
    assert duration(unit=unit).unit.kind == unit


@pytest.mark.parametrize("text", ["-1", "+1"])
def test_time_duration_rejects_signed_values(text):
    """Direction and relation never hide inside a duration token."""
    with pytest.raises(ValidationError, match="value"):
        duration(text=text)


def test_time_duration_rejects_non_time_units_in_its_schema():
    """An angular unit cannot enter a duration through model validation."""
    with pytest.raises(ValidationError, match="kind"):
        TimeDuration.model_validate(
            {
                "value": {"text": "1"},
                "unit": {"text": "degree", "kind": "degree"},
            }
        )

    schema = TimeDuration.model_json_schema()
    assert "degree" not in schema["$defs"]["TimeUnit"]["properties"]["kind"]["enum"]


def test_fluence_accepts_a_mixed_unit_energy_band():
    """A written keV-to-MeV band preserves both endpoint units."""
    report = make_fluence(
        energy_band=ValueInterval(
            start=scalar("20", "kiloelectronvolt"),
            end=scalar("10", "megaelectronvolt"),
        )
    )

    assert report.energy_band.start.unit.kind == "kiloelectronvolt"
    assert report.energy_band.end.unit.kind == "megaelectronvolt"


def test_fluence_accepts_an_integration_duration():
    """A fluence may retain a duration-only measurement window."""
    report = make_fluence(integration=duration("1", "second"))

    assert isinstance(report.integration, TimeDuration)


def test_fluence_rejects_a_non_energy_unit():
    """A fluence value cannot be represented as a photon flux."""
    with pytest.raises(ValidationError, match="fluence"):
        make_fluence(value=relation("1.03", "photon_flux"))


@pytest.mark.parametrize("component", ["whole_event", "initial_pulse", "extended_emission", None])
def test_fluence_preserves_supported_event_components(component):
    """Whole, component, and unspecified fluences remain distinguishable."""
    assert make_fluence(component=component).component == component


class _FluxReports(BaseModel):
    """A strict-schema test container for the three flux variants."""

    model_config = ConfigDict(extra="forbid")
    reports: list[Flux | PeakFlux | AverageFlux]


def test_flux_union_uses_supported_strict_schema_composition():
    """Flux inheritance remains a plain nested any-of in the API schema."""
    schema = to_strict_json_schema(_FluxReports)
    schema_text = json.dumps(schema)

    assert "anyOf" in schema["properties"]["reports"]["items"]
    assert '"allOf"' not in schema_text
    assert '"oneOf"' not in schema_text
    assert schema["additionalProperties"] is False
