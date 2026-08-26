"""Small source-report factories shared by tests."""

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import CalendarInstant
from gcn_circular_parser.reports import ClockTime
from gcn_circular_parser.reports import CoordinateFrame
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import LocalizationPoint
from gcn_circular_parser.reports import MagnitudeRole
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import RedshiftRole
from gcn_circular_parser.reports import RelationKind
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import ScalarValue
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SourceTimeZone
from gcn_circular_parser.reports import SourceUnit
from gcn_circular_parser.reports import T90
from gcn_circular_parser.reports import TimeRepresentations


def scalar(text: str, unit: str) -> ScalarValue:
    """Return a source scalar using a quantity-convention unit."""
    return ScalarValue(
        value=NumericToken(text=text),
        unit=SourceUnit(text=None, kind=unit),
    )


def relation(text: str, unit: str, kind: RelationKind = "eq") -> RelationValue:
    """Return a source scalar relation."""
    return RelationValue(kind=kind, value=scalar(text, unit), uncertainty=None)


def event_time(anchor_ids: list[int], day: str = "02") -> EventTime:
    """Return a complete UTC event time."""
    instant = CalendarInstant(
        kind="calendar",
        date=CalendarDate(
            year=NumericToken(text="2026"),
            month=MonthToken(text="01", kind="number"),
            day=NumericToken(text=day),
        ),
        clock=ClockTime(
            hour=NumericToken(text="03"),
            minute=NumericToken(text="04"),
            second=NumericToken(text="05"),
        ),
        zone=SourceTimeZone(text="Z", kind="utc"),
    )
    return EventTime(
        value=TimeRepresentations(values=[instant]),
        role="trigger",
        anchor=Anchor(ids=anchor_ids),
    )


def magnitude(
    anchor_ids: list[int],
    text: str = "20.1",
    band: str | None = None,
    role: MagnitudeRole = "measurement",
    relation_kind: RelationKind = "eq",
) -> ApparentMagnitude:
    """Return an apparent magnitude without timing."""
    return ApparentMagnitude(
        value=relation(text, "magnitude", relation_kind),
        role=role,
        band=band,
        system=None,
        time=None,
        time_role=None,
        statistical_level=None,
        anchor=Anchor(ids=anchor_ids),
    )


def redshift(
    anchor_ids: list[int],
    text: str = "0.1",
    role: RedshiftRole = "measurement",
    relation_kind: RelationKind = "eq",
) -> Redshift:
    """Return a source redshift."""
    return Redshift(
        value=relation(text, "dimensionless", relation_kind),
        role=role,
        method="unspecified",
        certainty="stated",
        anchor=Anchor(ids=anchor_ids),
    )


def t90(anchor_ids: list[int], text: str = "18") -> T90:
    """Return an exact T90 without an energy band."""
    return T90(
        value=relation(text, "second"),
        energy_band=None,
        statistical_level=None,
        anchor=Anchor(ids=anchor_ids),
    )


def localization(anchor_ids: list[int]) -> Localization:
    """Return a point localization."""
    position = SkyPosition(
        representations=[
            DecimalCoordinatePair(
                notation="decimal",
                ra=scalar("1", "degree"),
                dec=scalar("2", "degree"),
            )
        ],
        frame=CoordinateFrame(kind="j2000"),
    )
    return Localization(
        value=LocalizationPoint(kind="point", position=position),
        anchor=Anchor(ids=anchor_ids),
    )
