"""Small source-quantity factories shared by tests."""

from gcn_circular_parser.quantities import ApparentMagnitude
from gcn_circular_parser.quantities import CalendarDate
from gcn_circular_parser.quantities import CalendarDatetime
from gcn_circular_parser.quantities import ClockTime
from gcn_circular_parser.quantities import DecimalCoordinatePair
from gcn_circular_parser.quantities import DetectionTime
from gcn_circular_parser.quantities import Duration
from gcn_circular_parser.quantities import Fluence
from gcn_circular_parser.quantities import Flux
from gcn_circular_parser.quantities import IntegerToken
from gcn_circular_parser.quantities import Localization
from gcn_circular_parser.quantities import LocalizationPoint
from gcn_circular_parser.quantities import Month
from gcn_circular_parser.quantities import MonthToken
from gcn_circular_parser.quantities import NumericToken
from gcn_circular_parser.quantities import Redshift
from gcn_circular_parser.quantities import SkyPosition
from gcn_circular_parser.quantities import TimeInterval
from gcn_circular_parser.quantities import TimeZone
from gcn_circular_parser.quantities import UnitFlux
from gcn_circular_parser.quantities import UnitTime
from gcn_circular_parser.quantities import UnsignedIntegerToken
from gcn_circular_parser.quantities import UnsignedNumericToken


def event_time(segment_id: int, day: str = "02") -> DetectionTime:
    """Return a complete UTC event time."""
    return DetectionTime(
        instruments=[],
        value=CalendarDatetime(
            kind="datetime",
            date=CalendarDate(
                kind="date",
                year=UnsignedIntegerToken(text="2026", segment_id=segment_id),
                month=MonthToken(text="01", value=Month.JANUARY, segment_id=segment_id),
                day=UnsignedIntegerToken(text=day, segment_id=segment_id),
            ),
            clock=ClockTime(
                kind="time",
                hour=UnsignedIntegerToken(text="03", segment_id=segment_id),
                minute=UnsignedIntegerToken(text="04", segment_id=segment_id),
                second=UnsignedNumericToken(text="05", segment_id=segment_id),
                tz=TimeZone(text="Z", is_ut=True, segment_id=segment_id),
            ),
        ),
    )


def magnitude(
    segment_id: int,
    text: str = "20.1",
    band: str | None = None,
    is_upper_limit: bool = False,
) -> ApparentMagnitude:
    """Return an apparent magnitude without timing."""
    return ApparentMagnitude(
        instruments=[],
        value=NumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        kind="upper_limit" if is_upper_limit else "measure",
        band=band,
        system=None,
        time=None,
        time_role=None,
        statistical_level=None,
    )


def redshift(segment_id: int, text: str = "0.1") -> Redshift:
    """Return a source redshift."""
    return Redshift(
        instruments=[],
        value=UnsignedNumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        method=None,
    )


def event_duration(
    segment_id: int,
    text: str = "18",
    definition: str = "t90",
    unit: UnitTime = UnitTime.SECOND,
) -> Duration:
    """Return a T90 or T50 duration without an energy band."""
    return Duration(
        instruments=[],
        value=UnsignedNumericToken(text=text, segment_id=segment_id),
        unit=unit,
        uncertainty=None,
        definition=definition,
        energy_band=None,
        statistical_level=None,
    )


def flux(
    segment_id: int,
    text: str = "1.2e-7",
    kind: str = "ordinary",
    unit: UnitFlux = UnitFlux.PH_CM2_S,
    integration_window: TimeInterval | None = None,
) -> Flux:
    """Return an X-ray or gamma-ray flux."""
    return Flux(
        instruments=[],
        kind=kind,
        value=UnsignedNumericToken(text=text, segment_id=segment_id),
        unit=unit,
        uncertainty=None,
        scale=None,
        absorption=None,
        energy_band=None,
        integration_window=integration_window,
        statistical_level=None,
    )


def fluence(
    segment_id: int,
    text: str = "1.2",
    exponent: str = "-6",
    integration_window: TimeInterval | None = None,
) -> Fluence:
    """Return an X-ray or gamma-ray fluence."""
    return Fluence(
        instruments=[],
        value=UnsignedNumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        scale=IntegerToken(text=exponent, segment_id=segment_id),
        energy_band=None,
        integration_window=integration_window,
        statistical_level=None,
    )


def localization(segment_id: int) -> Localization:
    """Return a point localization."""
    position = SkyPosition(
        representations=[
            DecimalCoordinatePair(
                notation="decimal",
                ra=NumericToken(text="1", segment_id=segment_id),
                dec=NumericToken(text="2", segment_id=segment_id),
            )
        ]
    )
    return Localization(
        instruments=[],
        value=LocalizationPoint(kind="point", position=position),
    )
