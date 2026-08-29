"""Small source-report factories shared by tests."""

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import ApparentMagnitude
from gcn_circular_parser.reports import CalendarDate
from gcn_circular_parser.reports import CalendarDatetime
from gcn_circular_parser.reports import ClockTime
from gcn_circular_parser.reports import CoordinateFrame
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import EventDuration
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Flux
from gcn_circular_parser.reports import IntegerToken
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import LocalizationPoint
from gcn_circular_parser.reports import Month
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import RelationKind
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import ScalarValue
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import TimeRepresentations
from gcn_circular_parser.reports import TimeZone
from gcn_circular_parser.reports import Unit
from gcn_circular_parser.reports import UnitAngle
from gcn_circular_parser.reports import UnitEnergy
from gcn_circular_parser.reports import UnitFluence
from gcn_circular_parser.reports import UnitFlux
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken

_UNITS_BY_NAME: dict[str, Unit] = {
    **{unit.value: unit for unit in UnitTime},
    **{unit.value: unit for unit in UnitAngle},
    **{unit.value: unit for unit in UnitEnergy},
    **{unit.value: unit for unit in UnitFlux},
    **{unit.value: unit for unit in UnitFluence},
    "magnitude": "magnitude",
    "dimensionless": "dimensionless",
    "photon_flux": UnitFlux.PH_CM2_S,
    "energy_flux": UnitFlux.ERG_CM2_S,
    "energy_fluence": UnitFluence.ERG_CM2,
}


def unit(name: str) -> Unit:
    """Return the normalized unit for a legacy test name."""
    return _UNITS_BY_NAME[name]


def scalar(text: str, unit_name: str) -> dict[str, object]:
    """Return a scalar payload using a normalized unit."""
    return {"value": {"text": text}, "unit": unit(unit_name)}


def relation(text: str, unit_name: str, kind: RelationKind = "eq") -> dict[str, object]:
    """Return a scalar-relation payload."""
    return {"relation": kind, "value": scalar(text, unit_name), "uncertainty": None}


def event_time(anchor_ids: list[int], day: str = "02") -> EventTime:
    """Return a complete UTC event time."""
    instant = CalendarDatetime(
        kind="calendar",
        date=CalendarDate(
            year=UnsignedNumericToken(text="2026"),
            month=MonthToken(text="01", value=Month.JANUARY),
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


def event_duration(
    anchor_ids: list[int],
    text: str = "18",
    definition: str = "t90",
    component: str = "whole_event",
    unit: str = "second",
) -> EventDuration:
    """Return an event duration without an energy band."""
    return EventDuration(
        value=relation(text, unit),
        definition=definition,
        component=component,
        energy_band=None,
        statistical_level=None,
        anchor=Anchor(ids=anchor_ids),
    )


def flux(anchor_ids: list[int], text: str = "1.2e-7") -> Flux:
    """Return an ordinary photon flux."""
    return Flux(
        value=relation(text, "photon_flux"),
        scale=None,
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
