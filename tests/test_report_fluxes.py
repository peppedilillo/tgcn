"""Tests for source-preserving flux, fluence, and integration reports."""

import json
from typing import Literal

from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest
from report_samples import flux
from report_samples import relation
from report_samples import scalar

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import AnchoredInterval
from gcn_circular_parser.reports import AsymmetricUncertainty
from gcn_circular_parser.reports import AverageFlux
from gcn_circular_parser.reports import AverageFluxReport
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import EndpointInterval
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import FluxReport
from gcn_circular_parser.reports import IntegerToken
from gcn_circular_parser.reports import Month
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import PeakFlux
from gcn_circular_parser.reports import PeakFluxReport
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import RelativeInstant
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import TimeReference
from gcn_circular_parser.reports import TimeRepresentations
from gcn_circular_parser.reports import UnitCrabFlux
from gcn_circular_parser.reports import UnitEnergyFlux
from gcn_circular_parser.reports import UnitPhotonFlux
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken
from gcn_circular_parser.reports import UnsignedScalarValue
from gcn_circular_parser.reports import UpperLimitFlux
from gcn_circular_parser.reports import UpperLimitFluxReport
from gcn_circular_parser.reports import ValueInterval


def duration(text: str = "1", unit: str = "second") -> UnsignedScalarValue[UnitTime]:
    """Return a source-preserving time duration."""
    return UnsignedScalarValue[UnitTime](
        value=UnsignedNumericToken(text=text),
        unit=UnitTime(unit),
    )


def time_reference(kind: str = "t0") -> TimeRepresentations:
    """Return one named time boundary."""
    return TimeRepresentations(values=[TimeReference(kind=kind)])


_FLUX_MODELS = {
    Flux: {
        "energy": Flux[UnitEnergyFlux, Literal["energy"]],
        "photon": Flux[UnitPhotonFlux, Literal["photon"]],
        "crab": Flux[UnitCrabFlux, Literal["crab"]],
    },
    PeakFlux: {
        "energy": PeakFlux[UnitEnergyFlux, Literal["energy"]],
        "photon": PeakFlux[UnitPhotonFlux, Literal["photon"]],
        "crab": PeakFlux[UnitCrabFlux, Literal["crab"]],
    },
    AverageFlux: {
        "energy": AverageFlux[UnitEnergyFlux, Literal["energy"]],
        "photon": AverageFlux[UnitPhotonFlux, Literal["photon"]],
        "crab": AverageFlux[UnitCrabFlux, Literal["crab"]],
    },
    UpperLimitFlux: {
        "energy": UpperLimitFlux[UnitEnergyFlux, Literal["energy"]],
        "photon": UpperLimitFlux[UnitPhotonFlux, Literal["photon"]],
        "crab": UpperLimitFlux[UnitCrabFlux, Literal["crab"]],
    },
}


def make_flux(model=Flux, quantity_kind="energy", unit="erg/cm2/s", **changes):
    """Return a flux variant with optional field changes."""
    fields = {
        "value": relation("5.51", unit),
        "scale": IntegerToken(text="-12"),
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
    return _FLUX_MODELS[model][quantity_kind](**fields)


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
    value = {
        "value": scalar("1.03", "energy_fluence"),
        "uncertainty": SymmetricUncertainty(
            kind="symmetric",
            magnitude=UnsignedNumericToken(text="0.02"),
        ),
        "relation": "eq",
    }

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
        ("energy", "erg/cm2/s"),
        ("photon", "ph/cm2/s"),
        ("crab", "millicrab"),
    ],
)
@pytest.mark.parametrize("model", [Flux, PeakFlux, AverageFlux, UpperLimitFlux])
def test_flux_specializations_accept_their_matching_unit(model, quantity_kind, unit):
    """Every report form accepts each matching physical flux unit."""
    report = make_flux(model, quantity_kind=quantity_kind, unit=unit)
    parsed = TypeAdapter(Report).validate_python(report.model_dump(mode="json"))

    assert report.value.value.unit.value == unit
    assert parsed.quantity_kind == quantity_kind


@pytest.mark.parametrize("model", [Flux, PeakFlux, AverageFlux, UpperLimitFlux])
def test_flux_specializations_reject_mismatched_units(model):
    """Every report form rejects a unit from another physical flux kind."""
    with pytest.raises(ValidationError):
        make_flux(model, quantity_kind="energy", unit="ph/cm2/s")


def test_contextual_flux_limit_keeps_its_written_relation():
    """Upper-limit wording does not manufacture a less-than operator."""
    report = make_flux(UpperLimitFlux, value=relation("5", "erg/cm2/s", "eq"))
    parsed = TypeAdapter(Report).validate_python(report.model_dump(mode="json"))

    assert report.type == "upper_limit_flux"
    assert report.value.relation == "eq"
    assert type(parsed) is UpperLimitFlux[UnitEnergyFlux, Literal["energy"]]


def test_flux_accepts_a_one_sided_mev_energy_band():
    """A threshold band uses its written lower boundary without an upper one."""
    report = make_flux(energy_band={"start": scalar("100", "megaelectronvolt"), "end": None})

    assert report.energy_band.start.value.text == "100"
    assert report.energy_band.end is None


@pytest.mark.parametrize(
    "model, expected_type",
    [
        (Flux, "flux"),
        (PeakFlux, "peak_flux"),
        (AverageFlux, "average_flux"),
        (UpperLimitFlux, "upper_limit_flux"),
    ],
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


def test_upper_limit_flux_rejects_peak_and_average_fields():
    """Upper limits remain ordinary flux reports in the corpus."""
    with pytest.raises(ValidationError, match="integration"):
        make_flux(UpperLimitFlux, integration=duration())

    with pytest.raises(ValidationError, match="peak_timescale"):
        make_flux(UpperLimitFlux, peak_timescale=duration())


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

    assert report.integration.unit is UnitTime.YEAR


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
        month=MonthToken(text="08", value=Month.AUGUST),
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
    assert duration(unit=unit).unit.value == unit


@pytest.mark.parametrize("text", ["-1", "+1"])
def test_time_duration_rejects_signed_values(text):
    """Direction and relation never hide inside a duration token."""
    with pytest.raises(ValidationError, match="value"):
        duration(text=text)


def test_time_duration_rejects_non_time_units_in_its_schema():
    """An angular unit cannot enter a duration through model validation."""
    with pytest.raises(ValidationError):
        UnsignedScalarValue[UnitTime].model_validate(
            {
                "value": {"text": "1"},
                "unit": "degree",
            }
        )

    schema = UnsignedScalarValue[UnitTime].model_json_schema()
    assert "degree" not in json.dumps(schema)


def test_fluence_accepts_a_mixed_unit_energy_band():
    """A written keV-to-MeV band preserves both endpoint units."""
    report = make_fluence(
        energy_band={
            "start": scalar("20", "kiloelectronvolt"),
            "end": scalar("10", "megaelectronvolt"),
        }
    )

    assert report.energy_band.start.unit.value == "kiloelectronvolt"
    assert report.energy_band.end.unit.value == "megaelectronvolt"


def test_fluence_accepts_an_integration_duration():
    """A fluence may retain a duration-only measurement window."""
    report = make_fluence(integration=duration("1", "second"))

    assert report.integration.unit is UnitTime.SECOND


def test_fluence_rejects_a_non_energy_unit():
    """A fluence value cannot be represented as a photon flux."""
    with pytest.raises(ValidationError):
        make_fluence(value=relation("1.03", "ph/cm2/s"))


@pytest.mark.parametrize("component", ["whole_event", "pulse", "extended_emission", None])
def test_fluence_preserves_supported_event_components(component):
    """Whole, component, and unspecified fluences remain distinguishable."""
    assert make_fluence(component=component).component == component


class _FluxReports(BaseModel):
    """A strict-schema test container for the three flux variants."""

    model_config = ConfigDict(extra="forbid")
    reports: list[UpperLimitFluxReport | FluxReport | PeakFluxReport | AverageFluxReport]


def test_flux_union_uses_supported_strict_schema_composition():
    """Flux inheritance remains a plain nested any-of in the API schema."""
    schema = to_strict_json_schema(_FluxReports)
    schema_text = json.dumps(schema)

    assert "anyOf" in schema["properties"]["reports"]["items"]
    assert '"allOf"' not in schema_text
    assert '"oneOf"' not in schema_text
    assert schema["additionalProperties"] is False
