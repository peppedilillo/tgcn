"""Small source-report factories shared by tests."""

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import CalendarDatetime
from gcn_circular_parser.reports import ClockTime
from gcn_circular_parser.reports import CoordinateFrame
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import IntegerToken
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import LocalizationPoint
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import RelationKind
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import ScalarValue
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SourceUnit
from gcn_circular_parser.reports import T90
from gcn_circular_parser.reports import TimeRepresentations
from gcn_circular_parser.reports import TimeZone
from gcn_circular_parser.reports import UnsignedNumericToken


def scalar(text: str, unit: str) -> ScalarValue:
    """Return a source scalar using a quantity-convention unit."""
    return ScalarValue(
        value=NumericToken(text=text),
        unit=SourceUnit(text=None, kind=unit),
    )


def relation(text: str, unit: str, kind: RelationKind = "eq") -> RelationValue:
    """Return a source scalar relation."""
    return RelationValue(relation=kind, value=scalar(text, unit), uncertainty=None)


def event_time(anchor_ids: list[int], day: str = "02") -> EventTime:
    """Return a complete UTC event time."""
    instant = CalendarDatetime(
        kind="calendar",
        date=CalendarDate(
            year=UnsignedNumericToken(text="2026"),
            month=MonthToken(text="01", kind="number"),
            day=UnsignedNumericToken(text=day),
        ),
        clock=ClockTime(
            hour=UnsignedNumericToken(text="03"),
            minute=UnsignedNumericToken(text="04"),
            second=UnsignedNumericToken(text="05"),
            tz=TimeZone(text="Z", is_utc=True),
        ),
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
    is_upper_limit: bool = False,
    relation_kind: RelationKind = "eq",
) -> ApparentMagnitude:
    """Return an apparent magnitude without timing."""
    return ApparentMagnitude(
        value=relation(text, "magnitude", relation_kind),
        is_upper_limit=is_upper_limit,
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
    relation_kind: RelationKind = "eq",
) -> Redshift:
    """Return a source redshift."""
    return Redshift(
        value=relation(text, "dimensionless", relation_kind),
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


def flux(anchor_ids: list[int], text: str = "1.2e-7") -> Flux:
    """Return an ordinary photon flux."""
    return Flux(
        value=relation(text, "photon_flux"),
        scale=None,
        is_upper_limit=False,
        quantity_kind="photon",
        absorption=None,
        energy_band=None,
        statistical_level=None,
        anchor=Anchor(ids=anchor_ids),
    )


def fluence(anchor_ids: list[int], text: str = "1.2", exponent: str = "-6") -> Fluence:
    """Return a scaled whole-event energy fluence."""
    return Fluence(
        value=relation(text, "energy_fluence"),
        scale=IntegerToken(text=exponent),
        component="whole_event",
        energy_band=None,
        integration=None,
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
