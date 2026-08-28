"""Tests for complete source-report models and report union selection."""

from typing import Literal

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest
from report_samples import event_time
from report_samples import fluence
from report_samples import flux
from report_samples import localization
from report_samples import magnitude
from report_samples import redshift
from report_samples import relation
from report_samples import scalar
from report_samples import t90

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import AnchoredInterval
from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import AverageFlux
from gcn_circular_parser.reports import EventClassification
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import PeakFlux
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import SourceClassification
from gcn_circular_parser.reports import T90
from gcn_circular_parser.reports import TimeReference
from gcn_circular_parser.reports import TimeRepresentations
from gcn_circular_parser.reports import UnitPhotonFlux
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken
from gcn_circular_parser.reports import UnsignedScalarValue
from gcn_circular_parser.reports import UpperLimitFlux
from gcn_circular_parser.reports import ValueInterval

PhotonFlux = Flux[UnitPhotonFlux, Literal["photon"]]
PeakPhotonFlux = PeakFlux[UnitPhotonFlux, Literal["photon"]]
AveragePhotonFlux = AverageFlux[UnitPhotonFlux, Literal["photon"]]
UpperLimitPhotonFlux = UpperLimitFlux[UnitPhotonFlux, Literal["photon"]]


def duration(text="1", unit="second") -> UnsignedScalarValue[UnitTime]:
    """Return a duration for complete-report tests."""
    return UnsignedScalarValue[UnitTime](
        value=UnsignedNumericToken(text=text),
        unit=UnitTime(unit),
    )


def flux_variant(model):
    """Return a peak or average flux from the ordinary flux sample."""
    fields = flux([0]).model_dump(exclude={"type"})
    if model is PeakFlux:
        return PeakPhotonFlux(peak_timescale=None, **fields)
    return AveragePhotonFlux(integration=None, **fields)


def upper_limit_flux():
    """Return a contextual photon-flux upper limit."""
    fields = flux([0]).model_dump(exclude={"type"})
    fields["value"] = {**fields["value"], "relation": "eq"}
    return UpperLimitPhotonFlux(**fields)


def make_magnitude(value, time=None, time_role=None) -> ApparentMagnitude:
    """Return a magnitude with VALUE and optional time context."""
    return ApparentMagnitude(
        value=value,
        is_upper_limit=False,
        band=None,
        system=None,
        time=time,
        time_role=time_role,
        statistical_level=None,
        anchor=Anchor(ids=[0]),
    )


def make_redshift(value) -> Redshift:
    """Return a redshift with VALUE."""
    return Redshift(
        value=value,
        method="unspecified",
        certainty="stated",
        anchor=Anchor(ids=[0]),
    )


@pytest.mark.parametrize(
    ("payload", "expected_type"),
    [
        (localization([0]).model_dump(mode="json"), Localization),
        (event_time([0]).model_dump(mode="json"), EventTime),
        (magnitude([0]).model_dump(mode="json"), ApparentMagnitude),
        (redshift([0]).model_dump(mode="json"), Redshift),
        (t90([0]).model_dump(mode="json"), T90),
        (flux([0]).model_dump(mode="json"), PhotonFlux),
        (upper_limit_flux().model_dump(mode="json"), UpperLimitPhotonFlux),
        (flux_variant(PeakFlux).model_dump(mode="json"), PeakPhotonFlux),
        (flux_variant(AverageFlux).model_dump(mode="json"), AveragePhotonFlux),
        (fluence([0]).model_dump(mode="json"), Fluence),
        (
            EventClassification(value="long_grb", anchor=Anchor(ids=[0])).model_dump(mode="json"),
            EventClassification,
        ),
        (
            SourceClassification(value="afterglow", anchor=Anchor(ids=[0])).model_dump(mode="json"),
            SourceClassification,
        ),
    ],
)
def test_report_union_selects_each_report_type(payload, expected_type):
    """A raw report payload selects its exact concrete report model."""
    report = TypeAdapter(Report).validate_python(payload)

    assert type(report) is expected_type


def test_magnitude_requires_an_upper_limit_flag():
    """A magnitude explicitly states whether it is an upper limit."""
    payload = magnitude([0]).model_dump(mode="json")
    del payload["is_upper_limit"]

    with pytest.raises(ValidationError) as error:
        ApparentMagnitude.model_validate(payload)

    assert "is_upper_limit" in str(error.value)


def test_contextual_magnitude_limit_retains_its_written_relation():
    """An upper-limit context does not replace a written relation."""
    report = magnitude([0], is_upper_limit=True, relation_kind="lt")

    assert report.is_upper_limit is True
    assert report.value.relation == "lt"


def test_magnitude_accepts_a_bare_scalar():
    """A magnitude may contain a scalar without an explicit relation."""
    report = make_magnitude(scalar("20.1", "magnitude"))

    assert report.value.value.text == "20.1"


@pytest.mark.parametrize("value", [scalar("20.1", "degree"), relation("20.1", "degree")])
def test_magnitude_requires_magnitude_units(value):
    """Bare and related magnitudes both require magnitude units."""
    with pytest.raises(ValidationError) as error:
        make_magnitude(value)

    assert "magnitude" in str(error.value)


def test_magnitude_time_role_requires_a_time():
    """A magnitude time role cannot be present without a time."""
    with pytest.raises(ValidationError) as error:
        make_magnitude(scalar("20.1", "magnitude"), time_role="midpoint")

    assert "time" in str(error.value)


def test_magnitude_time_does_not_require_a_role():
    """A magnitude may retain a time without assigning it a role."""
    time = event_time([0]).value
    report = make_magnitude(scalar("20.1", "magnitude"), time=time)

    assert report.time == time
    assert report.time_role is None


def test_magnitude_accepts_a_median_time_role():
    """A table median time keeps its documented semantic role."""
    report = make_magnitude(
        scalar("20.1", "magnitude"),
        time=event_time([0]).value,
        time_role="median",
    )

    assert report.time_role == "median"


def test_event_time_accepts_an_anchored_span():
    """An event-time report can describe an explicitly bounded occurrence."""
    span = AnchoredInterval(
        anchor=TimeRepresentations(values=[TimeReference(kind="t0")]),
        duration=duration("1", "month"),
        direction="before",
    )
    report = EventTime(value=span, role="occurrence", anchor=Anchor(ids=[0]))

    assert report.value.direction == "before"


def test_redshift_accepts_a_bare_scalar():
    """A redshift may contain a scalar without an explicit relation."""
    report = make_redshift(scalar("0.1", "dimensionless"))

    assert report.value.value.text == "0.1"


def test_redshift_preserves_a_written_bound():
    """A redshift retains a non-equality relation from the source."""
    report = redshift([0], relation_kind="gte")

    assert report.value.relation == "gte"


@pytest.mark.parametrize("value", [scalar("0.1", "degree"), relation("0.1", "degree")])
def test_redshift_requires_dimensionless_units(value):
    """Bare and related redshifts both require dimensionless units."""
    with pytest.raises(ValidationError) as error:
        make_redshift(value)

    assert "dimensionless" in str(error.value)


@pytest.mark.parametrize(
    ("start", "end", "provided_endpoint"),
    [
        (None, scalar("500", "kiloelectronvolt"), "end"),
        (scalar("15", "kiloelectronvolt"), None, "start"),
    ],
)
def test_t90_accepts_a_half_open_energy_band(start, end, provided_endpoint):
    """A T90 energy band may keep only its written boundary."""
    report = T90(
        value=relation("18", "second"),
        energy_band={"start": start, "end": end},
        statistical_level=None,
        anchor=Anchor(ids=[0]),
    )

    assert getattr(report.energy_band, provided_endpoint) is not None


def test_t90_requires_seconds():
    """A T90 value uses seconds rather than another unit."""
    with pytest.raises(ValidationError) as error:
        T90(
            value=relation("18", "minute"),
            energy_band=None,
            statistical_level=None,
            anchor=Anchor(ids=[0]),
        )

    assert "second" in str(error.value)


def test_t90_energy_band_requires_kiloelectronvolts():
    """A T90 energy band uses kiloelectronvolts."""
    with pytest.raises(ValidationError) as error:
        T90(
            value=relation("18", "second"),
            energy_band={
                "start": scalar("15", "degree"),
                "end": scalar("500", "kiloelectronvolt"),
            },
            statistical_level=None,
            anchor=Anchor(ids=[0]),
        )

    assert "kiloelectronvolt" in str(error.value)


@pytest.mark.parametrize(
    ("classification", "expected"),
    [
        (EventClassification(value="long_grb", anchor=Anchor(ids=[0])), "Event classification: Long GRB"),
        (SourceClassification(value="afterglow", anchor=Anchor(ids=[0])), "Source classification: Afterglow"),
    ],
)
def test_classification_has_a_human_readable_string(classification, expected):
    """Event and source classifications identify their subject in text."""
    assert str(classification) == expected
