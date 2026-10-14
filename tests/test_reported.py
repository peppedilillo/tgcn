"""Tests for complete quantity models and their union."""

from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import flux
from _reported_samples import localization
from _reported_samples import magnitude
from _reported_samples import redshift
from _reported_samples import radio_flux
from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser import instruments
from gcn_circular_parser import reported
from gcn_circular_parser import units


def make_magnitude(**changes) -> reported.ApparentMagnitude:
    """Return a magnitude with optional field changes."""
    fields = magnitude(0).model_dump()
    fields.update(changes)
    return reported.ApparentMagnitude(**fields)


@pytest.mark.parametrize(
    "quantity",
    [
        localization(0),
        event_time(0),
        magnitude(0),
        redshift(0),
        event_duration(0),
        flux(0),
        fluence(0),
        radio_flux(),
    ],
)
def test_quantity_union_selects_each_current_quantity_type(quantity):
    """A raw current quantity payload selects its concrete model."""
    parsed = TypeAdapter(reported.Quantity).validate_python(quantity.model_dump(mode="json"))

    assert type(parsed) is type(quantity)


@pytest.mark.parametrize("quantity", [magnitude(0), event_duration(0), flux(0), fluence(0)])
def test_confidence_level_is_the_only_quantity_wire_field(quantity):
    """Confidence-bearing quantities serialize and validate only the current field."""
    payload = quantity.model_dump(mode="json")
    legacy = {**payload, "statistical_level": payload["confidence_level"]}
    del legacy["confidence_level"]

    assert "confidence_level" in payload
    assert "statistical_level" not in payload
    assert type(TypeAdapter(reported.Quantity).validate_python(payload)) is type(quantity)
    with pytest.raises(ValidationError):
        TypeAdapter(reported.Quantity).validate_python(legacy)


def test_quantity_allows_an_empty_instrument_list():
    """A quantity can retain results from facilities outside the curated enum."""
    quantity = event_time(0)

    assert quantity.instruments == []
    assert quantity.model_dump(mode="json")["instruments"] == []


def test_quantity_preserves_distinct_instrument_tags():
    """A joint measurement keeps every matching curated instrument."""
    fields = event_time(0).model_dump()
    fields["instruments"] = [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_LAT]

    quantity = type(event_time(0))(**fields)

    assert quantity.instruments == [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_LAT]


def test_quantity_rejects_duplicate_instrument_tags():
    """An instrument may appear only once on a quantity."""
    fields = event_time(0).model_dump()
    fields["instruments"] = [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_GBM]

    with pytest.raises(ValidationError, match="duplicated instruments"):
        type(event_time(0))(**fields)


@pytest.mark.parametrize(
    ("quantity", "expected_type"),
    [
        (event_time(0), "detection_time"),
        (event_duration(0), "duration"),
        (flux(0), "he_flux"),
        (fluence(0), "he_fluence"),
        (radio_flux(), "radio_flux"),
    ],
)
def test_quantities_use_current_type_names(quantity, expected_type):
    """Detection times and durations expose their current wire names."""
    assert quantity.type == expected_type


def test_magnitude_uses_kind_for_an_upper_limit():
    """A magnitude limit is distinguished from a measurement by its kind."""
    assert magnitude(0, is_upper_limit=True).kind == "upper_limit"


def test_magnitude_time_role_requires_time():
    """A magnitude time role cannot be present without a point-like time."""
    with pytest.raises(ValidationError, match="point-like time"):
        make_magnitude(time_role="midpoint")


def test_magnitude_allows_time_without_a_role():
    """A magnitude may retain a time without assigning a start or midpoint."""
    time = event_time(0).value
    quantity = make_magnitude(time=time)

    assert quantity.time == time
    assert quantity.time_role is None


def test_redshift_is_a_point_estimate_without_unit_or_relation_fields():
    """A redshift stores only its point estimate and related metadata."""
    quantity = redshift(0)
    fields = quantity.model_dump()

    assert quantity.value.text == "0.1"
    assert "unit" not in fields
    assert "relation" not in fields


def test_duration_requires_t90_or_t50():
    """Generic event durations are outside the extraction schema."""
    fields = event_duration(0).model_dump()
    fields["definition"] = "pulse"

    with pytest.raises(ValidationError, match="definition"):
        reported.Duration(**fields)


def test_duration_accepts_milliseconds():
    """A T90 or T50 duration may use milliseconds."""
    quantity = event_duration(0, text="220", unit=units.UnitTime.MILLISECOND)

    assert quantity.value.text == "220"
    assert quantity.unit is units.UnitTime.MILLISECOND


def test_primary_quantity_values_reject_signed_unsigned_tokens():
    """A duration value cannot hide a sign in its unsigned token."""
    fields = event_duration(0).model_dump()
    fields["value"] = reported.NumericToken(text="-18", segment_id=0)

    with pytest.raises(ValidationError, match="value"):
        reported.Duration(**fields)


def test_flux_kinds_share_one_quantity_model():
    """All flux kinds are represented by the HEFlux model."""
    quantities = [flux(0, kind=kind) for kind in ("ordinary", "upper_limit", "peak", "average")]

    assert all(type(quantity) is reported.HEFlux for quantity in quantities)
