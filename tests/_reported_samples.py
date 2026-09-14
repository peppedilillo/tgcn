"""Small source-preserving factories shared by tests."""

from gcn_circular_parser import reported
from gcn_circular_parser import units


def event_time(segment_id: int, day: str = "02") -> reported.DetectionTime:
    """Return a complete UTC event time."""
    return reported.DetectionTime(
        instruments=[],
        value=reported.CalendarDatetime(
            kind="datetime",
            date=reported.CalendarDate(
                kind="date",
                year=reported.UnsignedIntegerToken(text="2026", segment_id=segment_id),
                month=reported.MonthToken(text="01", value=reported.Month.JANUARY, segment_id=segment_id),
                day=reported.UnsignedIntegerToken(text=day, segment_id=segment_id),
            ),
            clock=reported.ClockTime(
                kind="time",
                hour=reported.UnsignedIntegerToken(text="03", segment_id=segment_id),
                minute=reported.UnsignedIntegerToken(text="04", segment_id=segment_id),
                second=reported.UnsignedNumericToken(text="05", segment_id=segment_id),
                tz=reported.TimeZone(text="Z", is_ut=True, segment_id=segment_id),
            ),
        ),
    )


def magnitude(
    segment_id: int,
    text: str = "20.1",
    band: str | None = None,
    is_upper_limit: bool = False,
) -> reported.ApparentMagnitude:
    """Return an apparent magnitude without timing."""
    return reported.ApparentMagnitude(
        instruments=[],
        value=reported.NumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        kind="upper_limit" if is_upper_limit else "measure",
        band=band,
        system=None,
        time=None,
        time_role=None,
        statistical_level=None,
    )


def redshift(segment_id: int, text: str = "0.1") -> reported.Redshift:
    """Return a source redshift."""
    return reported.Redshift(
        instruments=[],
        value=reported.UnsignedNumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        method=None,
    )


def event_duration(
    segment_id: int,
    text: str = "18",
    definition: str = "t90",
    unit: units.UnitTime = units.UnitTime.SECOND,
) -> reported.Duration:
    """Return a T90 or T50 duration without an energy band."""
    return reported.Duration(
        instruments=[],
        value=reported.UnsignedNumericToken(text=text, segment_id=segment_id),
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
    unit: units.UnitFlux = units.UnitFlux.PH_CM2_S,
    integration_window: reported.TimeInterval | None = None,
) -> reported.Flux:
    """Return an X-ray or gamma-ray flux."""
    return reported.Flux(
        instruments=[],
        kind=kind,
        value=reported.UnsignedNumericToken(text=text, segment_id=segment_id),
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
    integration_window: reported.TimeInterval | None = None,
) -> reported.Fluence:
    """Return an X-ray or gamma-ray fluence."""
    return reported.Fluence(
        instruments=[],
        value=reported.UnsignedNumericToken(text=text, segment_id=segment_id),
        uncertainty=None,
        scale=reported.IntegerToken(text=exponent, segment_id=segment_id),
        energy_band=None,
        integration_window=integration_window,
        statistical_level=None,
    )


def localization(segment_id: int) -> reported.Localization:
    """Return a point localization."""
    position = reported.SkyPosition(
        representations=[
            reported.DecimalCoordinatePair(
                notation="decimal",
                ra=reported.NumericToken(text="1", segment_id=segment_id),
                dec=reported.NumericToken(text="2", segment_id=segment_id),
            )
        ]
    )
    return reported.Localization(
        instruments=[],
        value=reported.LocalizationPoint(kind="point", position=position),
    )
