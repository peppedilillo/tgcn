"""Tests for source reports and deterministic normalization."""

from datetime import datetime
from datetime import UTC
from decimal import Decimal

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser.normalization import NormalizationContext
from gcn_circular_parser.normalization import normalize
from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import AsymmetricUncertainty
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import CalendarInstant
from gcn_circular_parser.reports import ClockTime
from gcn_circular_parser.reports import ConfidenceLevel
from gcn_circular_parser.reports import CoordinateFrame
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import EventClassification
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import LocalizationAnnulus
from gcn_circular_parser.reports import LocalizationEllipse
from gcn_circular_parser.reports import MjdInstant
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericRange
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import PhotometricSystem
from gcn_circular_parser.reports import PositionAngle
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import RelativeInstant
from gcn_circular_parser.reports import Report
from gcn_circular_parser.reports import ScalarValue
from gcn_circular_parser.reports import SecondsOfDayInstant
from gcn_circular_parser.reports import SexagesimalCoordinate
from gcn_circular_parser.reports import SexagesimalCoordinatePair
from gcn_circular_parser.reports import SigmaLevel
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SourceTimeZone
from gcn_circular_parser.reports import SourceUnit
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import T90
from gcn_circular_parser.reports import TimeInterval
from gcn_circular_parser.reports import TimeReference
from gcn_circular_parser.reports import TimeRepresentations


def scalar(text: str, unit: str, unit_text: str | None = None) -> ScalarValue:
    """Return a compact source scalar for a test."""
    return ScalarValue(
        value=NumericToken(text=text),
        unit=SourceUnit(text=unit_text, kind=unit),
    )


def exact(value: ScalarValue, uncertainty=None) -> RelationValue:
    """Return an exact relation, optionally with an uncertainty."""
    return RelationValue(kind="eq", value=value, uncertainty=uncertainty)


def calendar() -> CalendarInstant:
    """Return one complete UTC calendar instant."""
    return CalendarInstant(
        kind="calendar",
        date=CalendarDate(
            year=NumericToken(text="2026"),
            month=MonthToken(text="05", kind="number"),
            day=NumericToken(text="11"),
        ),
        clock=ClockTime(
            hour=NumericToken(text="03"),
            minute=NumericToken(text="31"),
            second=NumericToken(text="14"),
        ),
        zone=SourceTimeZone(text="Z", kind="utc"),
    )


def decimal_position() -> SkyPosition:
    """Return a J2000 decimal position."""
    return SkyPosition(
        representations=[
            DecimalCoordinatePair(
                notation="decimal",
                ra=scalar("157.881", "degree", " deg"),
                dec=scalar("2.824", "degree", " deg"),
            )
        ],
        frame=CoordinateFrame(kind="j2000"),
    )


def test_anchor_requires_non_empty_unique_non_negative_ids():
    """An anchor names distinct non-negative supporting segments."""
    assert Anchor(ids=[2, 0]) == Anchor(ids=[2, 0])
    with pytest.raises(ValidationError):
        Anchor(ids=[])
    with pytest.raises(ValidationError):
        Anchor(ids=[-1])
    with pytest.raises(ValidationError, match="must be unique"):
        Anchor(ids=[1, 1])


def test_report_union_discriminates_classification_subjects():
    """The report type and classification subject select one concrete model."""
    report = TypeAdapter(Report).validate_python(
        {
            "type": "classification",
            "subject_type": "event",
            "value": "long_grb",
            "anchor": {"ids": [0]},
        }
    )
    assert isinstance(report, EventClassification)


def test_relation_requires_an_explicit_nullable_uncertainty():
    """Every relation states whether the source wrote an uncertainty."""
    assert exact(scalar("18", "second", " s")).uncertainty is None
    with pytest.raises(ValidationError):
        RelationValue(kind="eq", value=scalar("18", "second", " s"))


@pytest.mark.parametrize("kind", ["eq", "approximate", "gt", "gte", "lt", "lte"])
def test_relation_kinds_survive_normalization(kind):
    """Every source relation remains explicit after normalization."""
    if kind in {"lt", "lte"}:
        role = "upper_bound"
    elif kind in {"gt", "gte"}:
        role = "lower_bound"
    else:
        role = "measurement"
    report = Redshift(
        value=RelationValue(
            kind=kind,
            value=scalar("1.95", "dimensionless"),
            uncertainty=None,
        ),
        role=role,
        method="spectroscopic",
        certainty="stated",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.value.relation == kind
    assert result.report.role == report.role


def test_magnitude_and_redshift_roles_are_required():
    """Measurements and boundaries must state their semantic role."""
    with pytest.raises(ValidationError):
        ApparentMagnitude(
            value=exact(scalar("19.37", "magnitude")),
            band="J",
            system=None,
            time=None,
            time_role=None,
            statistical_level=None,
            anchor=Anchor(ids=[0]),
        )
    with pytest.raises(ValidationError):
        Redshift(
            value=exact(scalar("1.95", "dimensionless")),
            method="spectroscopic",
            certainty="stated",
            anchor=Anchor(ids=[0]),
        )


def test_contextual_magnitude_limit_keeps_its_written_relation():
    """An equals sign does not turn an upper limit into a measurement."""
    report = ApparentMagnitude(
        value=exact(scalar("19.37", "magnitude", " mag")),
        role="upper_limit",
        band="J",
        system=PhotometricSystem(kind="ab"),
        time=None,
        time_role=None,
        statistical_level=SigmaLevel(kind="sigma", value=NumericToken(text="5")),
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.value.relation == "eq"
    assert result.report.role == "upper_limit"
    assert result.report.statistical_level.value == Decimal("5")


def test_contextual_redshift_bound_keeps_its_written_relation():
    """Bound prose does not replace the operator written with a redshift."""
    report = Redshift(
        value=exact(scalar("2.28", "dimensionless")),
        role="lower_bound",
        method="spectroscopic",
        certainty="stated",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.value.relation == "eq"
    assert result.report.role == "lower_bound"


def test_magnitude_time_and_role_are_paired():
    """Magnitude timing is either complete or absent."""
    with pytest.raises(ValidationError, match="both be set"):
        ApparentMagnitude(
            value=exact(scalar("19.64", "magnitude")),
            role="measurement",
            band="J",
            system=None,
            time=TimeRepresentations(values=[calendar()]),
            time_role=None,
            statistical_level=None,
            anchor=Anchor(ids=[1]),
        )


def test_parallel_coordinates_normalize():
    """Decimal and sexagesimal representations produce usable positions."""
    position = decimal_position()
    position.representations.append(
        SexagesimalCoordinatePair(
            notation="sexagesimal",
            ra=SexagesimalCoordinate(
                sign=None,
                components=[NumericToken(text=value) for value in ("10", "31", "31")],
            ),
            dec=SexagesimalCoordinate(
                sign="+",
                components=[NumericToken(text=value) for value in ("02", "49", "26")],
            ),
        )
    )
    report = Localization(
        value=LocalizationEllipse(
            kind="ellipse",
            position=position,
            semi_major=scalar("0.17", "degree", " deg"),
            semi_minor=scalar("0.14", "degree", " deg"),
            position_angle=PositionAngle(
                angle=scalar("73.0", "degree", " deg"),
                zero_direction="north",
                rotation="counterclockwise",
            ),
            error_role="statistical",
            level=ConfidenceLevel(kind="percent", value=NumericToken(text="90")),
        ),
        anchor=Anchor(ids=[2]),
    )

    result = normalize(report)

    assert result.issues == []
    assert result.report.value.semi_major == Decimal("0.17")
    assert len(result.report.value.position.representations) == 2


def test_annulus_preserves_and_normalizes_its_width():
    """An annulus radius keeps its symmetric source uncertainty."""
    report = Localization(
        value=LocalizationAnnulus(
            kind="annulus",
            center=decimal_position(),
            radius=exact(
                scalar("39.329", "degree", " deg"),
                SymmetricUncertainty(
                    kind="symmetric",
                    value=NumericToken(text="0.068"),
                ),
            ),
            level=SigmaLevel(kind="sigma", value=NumericToken(text="3")),
        ),
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.value.radius.uncertainty.value == Decimal("0.068")
    assert result.report.value.level.value == Decimal("3")


def test_t90_normalizes_reversed_asymmetric_error_and_energy_band():
    """Semantic error fields make source ordering irrelevant."""
    report = T90(
        value=RelationValue(
            kind="approximate",
            value=scalar("18", "second", " s"),
            uncertainty=AsymmetricUncertainty(
                kind="asymmetric",
                positive=NumericToken(text="+10"),
                negative=NumericToken(text="-6"),
            ),
        ),
        energy_band=NumericRange(
            start=scalar("15", "kiloelectronvolt"),
            end=scalar("5000", "kiloelectronvolt", " keV"),
        ),
        statistical_level=None,
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.value.relation == "approximate"
    assert result.report.value.uncertainty.positive == Decimal("10")
    assert result.report.value.uncertainty.negative == Decimal("-6")
    assert result.report.energy_band.end == Decimal("5000")


def test_magnitude_retains_and_normalizes_relative_time():
    """A magnitude keeps a relative epoch until its reference is supplied."""
    report = ApparentMagnitude(
        value=exact(
            scalar("17.85", "magnitude"),
            SymmetricUncertainty(kind="symmetric", value=NumericToken(text="0.06")),
        ),
        role="measurement",
        band="L",
        system=PhotometricSystem(kind="ab"),
        time=TimeRepresentations(
            values=[
                RelativeInstant(
                    kind="relative",
                    offset=scalar("+0.23", "hour", " h"),
                    direction="after",
                    reference=TimeReference(kind="trigger"),
                )
            ]
        ),
        time_role="instant",
        statistical_level=None,
        anchor=Anchor(ids=[2]),
    )
    trigger = datetime(2026, 5, 29, 2, 46, 39, tzinfo=UTC)

    result = normalize(report, NormalizationContext(reference_times={"trigger": trigger}))

    assert result.report.times[0].value == datetime(2026, 5, 29, 3, 0, 27, tzinfo=UTC)


def test_missing_relative_reference_returns_a_structured_issue():
    """Missing time context is reported instead of guessed."""
    report = EventTime(
        value=TimeRepresentations(
            values=[
                RelativeInstant(
                    kind="relative",
                    offset=scalar("+1", "second", " s"),
                    direction="signed",
                    reference=TimeReference(kind="t0"),
                )
            ]
        ),
        role="instant",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report is None
    assert result.issues[0].code == "missing_reference"


def test_mjd_normalization_uses_the_explicit_context_policy():
    """MJD conversion is deterministic and can be disabled by policy."""
    report = EventTime(
        value=TimeRepresentations(values=[MjdInstant(kind="mjd", value=NumericToken(text="40587"))]),
        role="occurrence",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)
    unresolved = normalize(report, NormalizationContext(assume_mjd_utc=False))

    assert result.report.values[0].value == datetime(1970, 1, 1, tzinfo=UTC)
    assert unresolved.issues[0].code == "missing_mjd_scale"


def test_seconds_of_day_can_take_its_date_from_the_event_id():
    """A date-bearing event ID supplies missing source context."""
    report = EventTime(
        value=TimeRepresentations(
            values=[
                SecondsOfDayInstant(
                    kind="seconds_of_day",
                    value=scalar("12085.625", "second", " s"),
                    date=None,
                    zone=SourceTimeZone(text="UT", kind="utc"),
                )
            ]
        ),
        role="trigger",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report, NormalizationContext(event_id="GRB 260207B"))

    assert result.report.values[0].value == datetime(2026, 2, 7, 3, 21, 25, 625000, tzinfo=UTC)


def test_partial_calendar_date_takes_only_its_year_from_context():
    """A written month and day remain intact when the year is contextual."""
    instant = calendar()
    instant.date = CalendarDate(
        year=None,
        month=MonthToken(text="May", kind="name"),
        day=NumericToken(text="2"),
    )
    report = EventTime(
        value=TimeRepresentations(values=[instant]),
        role="detection",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report, NormalizationContext(circular_date=datetime(2026, 5, 3, tzinfo=UTC)))

    assert result.report.values[0].value == datetime(2026, 5, 2, 3, 31, 14, tzinfo=UTC)


def test_invalid_calendar_year_returns_a_structured_issue():
    """A non-two-or-four-digit year is rejected during normalization."""
    instant = calendar()
    instant.date.year = NumericToken(text=".0")
    report = EventTime(
        value=TimeRepresentations(values=[instant]),
        role="detection",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report is None
    assert result.issues[0].code == "invalid_year"


def test_interval_inherits_a_single_written_date_and_zone():
    """Structured interval endpoints share explicit date and zone context."""
    start = calendar()
    start.zone = SourceTimeZone(text=None, kind="unstated")
    end = calendar()
    end.date = None
    end.clock = ClockTime(
        hour=NumericToken(text="04"),
        minute=NumericToken(text="00"),
        second=NumericToken(text="00"),
    )
    report = EventTime(
        value=TimeRepresentations(values=[TimeInterval(kind="interval", start=start, end=end)]),
        role="instant",
        anchor=Anchor(ids=[0]),
    )

    result = normalize(report)

    assert result.report.values[0].start == datetime(2026, 5, 11, 3, 31, 14, tzinfo=UTC)
    assert result.report.values[0].end == datetime(2026, 5, 11, 4, 0, tzinfo=UTC)


def test_classification_remains_human_readable():
    """Classification needs no numeric normalization."""
    report = EventClassification(value="long_grb", anchor=Anchor(ids=[0]))
    assert str(report) == "Event classification: Long GRB"
