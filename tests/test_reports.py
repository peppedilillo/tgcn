"""Tests for complete report models and their union."""

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest
from report_samples import event_duration
from report_samples import event_time
from report_samples import fluence
from report_samples import flux
from report_samples import localization
from report_samples import magnitude
from report_samples import redshift

from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import Duration
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import Instrument
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import UnitTime


def make_magnitude(**changes) -> ApparentMagnitude:
    """Return a magnitude with optional field changes."""
    fields = magnitude([0]).model_dump()
    fields.update(changes)
    return ApparentMagnitude(**fields)


@pytest.mark.parametrize(
    "report",
    [
        localization([0]),
        event_time([0]),
        magnitude([0]),
        redshift([0]),
        event_duration([0]),
        flux([0]),
        fluence([0]),
    ],
)
def test_report_union_selects_each_current_report_type(report):
    """A raw current report payload selects its concrete model."""
    parsed = TypeAdapter(Report).validate_python(report.model_dump(mode="json"))

    assert type(parsed) is type(report)


def test_report_allows_an_empty_instrument_list():
    """A report can retain results from facilities outside the curated enum."""
    report = event_time([0])

    assert report.instruments == []
    assert report.model_dump(mode="json")["instruments"] == []


def test_report_preserves_distinct_instrument_tags():
    """A joint measurement keeps every matching curated instrument."""
    fields = event_time([0]).model_dump()
    fields["instruments"] = [Instrument.FERMI_GBM, Instrument.FERMI_LAT]

    report = type(event_time([0]))(**fields)

    assert report.instruments == [Instrument.FERMI_GBM, Instrument.FERMI_LAT]


def test_report_rejects_duplicate_instrument_tags():
    """An instrument may appear only once on a report."""
    fields = event_time([0]).model_dump()
    fields["instruments"] = [Instrument.FERMI_GBM, Instrument.FERMI_GBM]

    with pytest.raises(ValidationError, match="duplicated instruments"):
        type(event_time([0]))(**fields)


@pytest.mark.parametrize(
    ("report", "expected_type"),
    [
        (event_time([0]), "detection_time"),
        (event_duration([0]), "duration"),
    ],
)
def test_reports_use_current_type_names(report, expected_type):
    """Detection times and durations expose their current wire names."""
    assert report.type == expected_type


@pytest.mark.parametrize(
    ("report", "former_type"),
    [
        (event_time([0]), "event_time"),
        (event_duration([0]), "event_duration"),
    ],
)
def test_report_union_rejects_previous_type_names(report, former_type):
    """The report union rejects superseded time and duration names."""
    payload = report.model_dump(mode="json")
    payload["type"] = former_type

    with pytest.raises(ValidationError):
        TypeAdapter(Report).validate_python(payload)


def test_report_union_rejects_a_removed_duration_type():
    """The union does not accept the former standalone T90 report type."""
    payload = event_duration([0]).model_dump(mode="json")
    payload["type"] = "t90"

    with pytest.raises(ValidationError):
        TypeAdapter(Report).validate_python(payload)


def test_magnitude_uses_kind_for_an_upper_limit():
    """A magnitude limit is distinguished from a measurement by its kind."""
    assert magnitude([0], is_upper_limit=True).kind == "upper_limit"


def test_magnitude_time_role_requires_time():
    """A magnitude time role cannot be present without a point-like time."""
    with pytest.raises(ValidationError, match="point-like time"):
        make_magnitude(time_role="midpoint")


def test_magnitude_allows_time_without_a_role():
    """A magnitude may retain a time without assigning a start or midpoint."""
    time = event_time([0]).value
    report = make_magnitude(time=time)

    assert report.time == time
    assert report.time_role is None


def test_detection_time_rejects_a_removed_role_field():
    """Event times no longer classify trigger, onset, peak, or end roles."""
    fields = event_time([0]).model_dump()
    fields["role"] = "trigger"

    with pytest.raises(ValidationError, match="role"):
        type(event_time([0]))(**fields)


def test_redshift_is_a_point_estimate_without_unit_or_relation_fields():
    """A redshift stores only its point estimate and related metadata."""
    report = redshift([0])
    fields = report.model_dump()

    assert report.value.text == "0.1"
    assert "unit" not in fields
    assert "relation" not in fields


def test_duration_requires_t90_or_t50():
    """Generic event durations are outside the extraction schema."""
    fields = event_duration([0]).model_dump()
    fields["definition"] = "pulse"

    with pytest.raises(ValidationError, match="definition"):
        Duration(**fields)


def test_duration_accepts_milliseconds():
    """A T90 or T50 duration may use milliseconds."""
    report = event_duration([0], text="220", unit=UnitTime.MILLISECOND)

    assert report.value.text == "220"
    assert report.unit is UnitTime.MILLISECOND


def test_primary_report_values_reject_signed_unsigned_tokens():
    """A duration value cannot hide a sign in its unsigned token."""
    fields = event_duration([0]).model_dump()
    fields["value"] = NumericToken(text="-18")

    with pytest.raises(ValidationError, match="value"):
        Duration(**fields)


def test_flux_kinds_share_one_report_model():
    """All flux kinds are represented by the Flux model."""
    reports = [flux([0], kind=kind) for kind in ("ordinary", "upper_limit", "peak", "average")]

    assert all(type(report) is Flux for report in reports)
