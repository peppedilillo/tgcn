from dataclasses import dataclass
from datetime import date as calendar_date
from datetime import timezone
from datetime import tzinfo
from decimal import Decimal
from functools import partial
from typing import Callable, Literal

from astropy.time import Time

from . import reported
from .instruments import Instrument
from .units import energy_to_kev
from .units import time_to_second
from .units import UnitFlux


@dataclass(frozen=True)
class Uncertainty:
    upper: Decimal
    lower: Decimal


@dataclass(frozen=True)
class Confidence:
    kind: Literal["percent", "sigma"]
    value: Decimal


@dataclass(frozen=True)
class EnergyBand:
    """Energy boundaries in keV."""

    start: Decimal | None = None
    end: Decimal | None = None

    def __post_init__(self) -> None:
        if self.start is None and self.end is None:
            raise ValueError("Energy band requires at least one boundary.")


@dataclass(frozen=True)
class CalendarTime:
    """A date, clock time, or both, preserving unstated components as None.

    A date may omit its year, and a clock may omit its seconds. A date alone
    does not imply midnight.
    """

    year: int | None = None
    month: int | None = None
    day: int | None = None
    hour: int | None = None
    minute: int | None = None
    second: Decimal | None = None
    timezone: tzinfo | None = None

    def __post_init__(self) -> None:
        if (self.month is None) != (self.day is None):
            raise ValueError("Month and day must appear together.")
        if self.year is not None and self.month is None:
            raise ValueError("A year requires a month and day.")
        if (self.hour is None) != (self.minute is None):
            raise ValueError("Hour and minute must appear together.")
        if self.second is not None and self.hour is None:
            raise ValueError("Seconds require an hour and minute.")
        if self.month is None and self.hour is None:
            raise ValueError("Calendar time requires a date or clock time.")

        if self.month is not None:
            assert self.day is not None
            # A leap year permits February 29 when the actual year is unknown.
            calendar_date(2000 if self.year is None else self.year, self.month, self.day)
        if self.hour is not None and not 0 <= self.hour < 24:
            raise ValueError("Hour must be between 0 and 23.")
        if self.minute is not None and not 0 <= self.minute < 60:
            raise ValueError("Minute must be between 0 and 59.")
        if self.second is not None and (not self.second.is_finite() or not 0 <= self.second < 60):
            raise ValueError("Seconds must be finite and between 0 inclusive and 60 exclusive.")


@dataclass(frozen=True)
class DetectionTime:
    value: CalendarTime
    instruments: tuple[Instrument, ...]


@dataclass(frozen=True)
class _Duration:
    """Value and uncertainties in seconds, energies in keV."""

    value: Decimal
    energy_band: EnergyBand | None
    uncertainty: Uncertainty | None
    # decide whether to convert to C.L. integrating the normal probability distribution
    # or to report as values as stated
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]


@dataclass(frozen=True)
class T90(_Duration):
    pass


@dataclass(frozen=True)
class T50(_Duration):
    pass


@dataclass(frozen=True)
class RelativeTime:
    """A signed offset in seconds from an unresolved reference.

    Positive offsets are after the reference; negative offsets are before it.
    Months and years use the fixed Julian conversions defined in units.
    """

    offset: Decimal


@dataclass(frozen=True)
class Magnitude:
    value: Decimal
    uncertainty: Uncertainty | None
    band: str | None
    system: Literal["ab", "vega"] | None
    time: CalendarTime | RelativeTime | None
    time_role: Literal["start", "midpoint"] | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]


@dataclass(frozen=True)
class UpperLimit[T]:
    """An upper limit on the underlying physical signal.

    For magnitudes this bounds brightness, not the numerical magnitude value.
    """

    quantity: T


@dataclass(frozen=True)
class Redshift:
    value: Decimal
    uncertainty: Uncertainty | None
    method: Literal["spectroscopic", "photometric"] | None
    instruments: tuple[Instrument, ...]

    @property
    def err_upper(self) -> Decimal | None:
        if self.uncertainty is None:
            return None
        return self.uncertainty.upper

    @property
    def err_lower(self) -> Decimal | None:
        if self.uncertainty is None:
            return None
        return self.uncertainty.lower


@dataclass(frozen=True)
class TimeBounds:
    start: CalendarTime | RelativeTime | None = None
    end: CalendarTime | RelativeTime | None = None

    def __post_init__(self) -> None:
        if self.start is None and self.end is None:
            raise ValueError("Time bounds require at least one boundary.")


@dataclass(frozen=True)
class Flux:
    value: Decimal
    unit: UnitFlux
    uncertainty: Uncertainty | None
    is_peak: bool
    absorption: Literal["absorbed", "unabsorbed"] | None
    energy_band: EnergyBand | None
    integration_duration: Decimal | None
    integration_bounds: TimeBounds | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]


@dataclass(frozen=True)
class Fluence:
    value: Decimal
    uncertainty: Uncertainty | None
    energy_band: EnergyBand | None
    integration_duration: Decimal | None
    integration_bounds: TimeBounds | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]


# fmt: off
type Quantity = (
    DetectionTime
    | T90
    | T50
    | Magnitude
    | UpperLimit[Magnitude]
    | Redshift
    | Flux
    | UpperLimit[Flux]
    | Fluence
)
# fmt: on


def _mopt[T, U](value: T | None, transform: Callable[[T], U]) -> U | None:
    """Map Optional. Transform a present value, leaving absence unchanged."""
    return None if value is None else transform(value)


def _normalize_uncertainty(u: reported.Uncertainty) -> Uncertainty:
    match u:
        case reported.SymmetricUncertainty():
            return Uncertainty(
                upper=Decimal(u.magnitude.text),
                lower=Decimal(u.magnitude.text),
            )
        case reported.AsymmetricUncertainty():
            return Uncertainty(
                upper=Decimal(u.upper.text),
                lower=Decimal(u.lower.text),
            )
        case _:
            raise ValueError("Value is neither a symmetric or asymmetric uncertainty.")


def _normalize_energy_band(eb: reported.EnergyBand) -> EnergyBand:
    start = end = None

    if eb.start is not None:
        assert eb.start_unit is not None
        start = energy_to_kev(Decimal(eb.start.text), eb.start_unit)

    if eb.end is not None:
        assert eb.end_unit is not None
        end = energy_to_kev(Decimal(eb.end.text), eb.end_unit)

    return EnergyBand(start=start, end=end)


def _normalize_statistical_level(level: reported.StatisticalUncertaintyLevel) -> Confidence:
    return Confidence(
        kind=level.kind,
        value=Decimal(level.value.text),
    )


def _normalize_year(
    year: reported.UnsignedIntegerToken,
    reference_year: int | None = None,
) -> int:
    text = year.text
    if len(text) == 4:
        return int(text)
    if len(text) != 2:
        raise ValueError("Expected a two- or four-digit year.")
    if reference_year is None:
        raise ValueError("A two-digit year requires a reference year.")

    century = (reference_year // 100) * 100
    candidates = [
        century - 100 + int(text),
        century + int(text),
        century + 100 + int(text),
    ]
    candidates.sort(key=lambda candidate: abs(candidate - reference_year))
    closest, runner_up, _ = candidates
    if abs(closest - reference_year) == abs(runner_up - reference_year):
        raise ValueError("Two-digit year is ambiguous for the reference year.")
    return closest


def _resolve_timezone(tz: reported.TimeZone) -> tzinfo | None:
    """Resolve UT designations; other reported zones remain unresolved."""
    if tz.is_ut:
        return timezone.utc
    return None


def _normalize_calendar_date(
    date: reported.CalendarDate,
    reference_year: int | None,
) -> tuple[int | None, int, int]:
    return (
        _mopt(date.year, partial(_normalize_year, reference_year=reference_year)),
        int(date.month.value),
        int(date.day.text),
    )


def _normalize_clock_time(
    clock: reported.ClockTime,
    date: reported.CalendarDate | None,
    reference_year: int | None,
) -> CalendarTime:
    year = month = day = None
    if date is not None:
        year, month, day = _normalize_calendar_date(date, reference_year)
    return CalendarTime(
        year=year,
        month=month,
        day=day,
        hour=int(clock.hour.text),
        minute=int(clock.minute.text),
        second=None if clock.second is None else Decimal(clock.second.text),
        timezone=_mopt(clock.tz, _resolve_timezone),
    )


def _normalize_mjd(mjd: reported.MJD) -> CalendarTime:
    # An MJD without an explicit time zone is interpreted in the UTC scale.
    ymdhms = Time(Decimal(mjd.value.text), format="mjd", scale="utc").ymdhms
    return CalendarTime(
        year=int(ymdhms.year),
        month=int(ymdhms.month),
        day=int(ymdhms.day),
        hour=int(ymdhms.hour),
        minute=int(ymdhms.minute),
        second=Decimal(str(ymdhms.second)),
        timezone=timezone.utc,
    )


def _normalize_seconds_of_day(
    seconds_of_day: reported.SecondsOfDay,
    reference_year: int | None,
) -> CalendarTime:
    total = Decimal(seconds_of_day.value.text)
    hours, remainder = divmod(total, Decimal(3600))
    minutes, seconds = divmod(remainder, Decimal(60))
    year = month = day = None
    if seconds_of_day.date is not None:
        year, month, day = _normalize_calendar_date(seconds_of_day.date, reference_year)
    return CalendarTime(
        year=year,
        month=month,
        day=day,
        hour=int(hours),
        minute=int(minutes),
        second=seconds,
        timezone=_mopt(seconds_of_day.tz, _resolve_timezone),
    )


def _normalize_time(
    value: (
        # fmt: off
        reported.CalendarDatetime
        | reported.CalendarDate
        | reported.ClockTime
        | reported.MJD
        | reported.SecondsOfDay
        # fmt: on
    ),
    reference_year: int | None,
) -> CalendarTime:
    match value:
        case reported.CalendarDatetime():
            return _normalize_clock_time(value.clock, value.date, reference_year)
        case reported.SecondsOfDay():
            return _normalize_seconds_of_day(value, reference_year)
        case reported.CalendarDate():
            year, month, day = _normalize_calendar_date(value, reference_year)
            return CalendarTime(year=year, month=month, day=day)
        case reported.ClockTime():
            return _normalize_clock_time(value, None, reference_year)
        case reported.MJD():
            return _normalize_mjd(value)
        case _:
            raise ValueError("Unsupported time representation.")


def _normalize_observation_time(
    value: reported.TimeRepresentation,
    reference_year: int | None,
) -> CalendarTime | RelativeTime:
    if isinstance(value, reported.RelativeTimeOffset):
        offset = time_to_second(Decimal(value.offset.text), value.offset_unit)
        if value.direction == "before":
            offset = -offset
        return RelativeTime(offset=offset)
    return _normalize_time(value, reference_year)


def _normalize_photometric_system(
    system: reported.PhotometricSystem,
) -> Literal["ab", "vega"]:
    return system.kind


def _convert_uncertainty(
    uncertainty: Uncertainty,
    convert: Callable[[Decimal], Decimal],
) -> Uncertainty:
    return Uncertainty(
        lower=convert(uncertainty.lower),
        upper=convert(uncertainty.upper),
    )


def _scale_uncertainty(uncertainty: Uncertainty, factor: Decimal) -> Uncertainty:
    return Uncertainty(
        lower=uncertainty.lower * factor,
        upper=uncertainty.upper * factor,
    )


def _normalize_integration(
    window: reported.TimeInterval,
    reference_year: int | None,
) -> tuple[Decimal | None, TimeBounds | None]:
    """Build the supplied integration duration and bounds without deriving either."""
    duration = None
    if window.duration is not None:
        assert window.duration_unit is not None
        duration = time_to_second(Decimal(window.duration.text), window.duration_unit)

    bounds = None
    if window.start is not None or window.end is not None:
        normalize_endpoint = partial(_normalize_observation_time, reference_year=reference_year)
        bounds = TimeBounds(
            start=_mopt(window.start, normalize_endpoint),
            end=_mopt(window.end, normalize_endpoint),
        )
    return duration, bounds


def _normalize_detection_time(
    quantity: reported.DetectionTime,
    reference_year: int | None,
) -> DetectionTime:
    return DetectionTime(
        value=_normalize_time(quantity.value, reference_year),
        instruments=tuple(quantity.instruments),
    )


def _normalize_duration(quantity: reported.Duration) -> T90 | T50:
    duration_type = T90 if quantity.definition == "t90" else T50
    to_seconds = partial(time_to_second, unit=quantity.unit)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    if uncertainty is not None:
        uncertainty = _convert_uncertainty(uncertainty, to_seconds)

    return duration_type(
        value=to_seconds(Decimal(quantity.value.text)),
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        uncertainty=uncertainty,
        confidence=_mopt(quantity.statistical_level, _normalize_statistical_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_magnitude(
    quantity: reported.ApparentMagnitude,
    reference_year: int | None,
) -> Magnitude:
    return Magnitude(
        value=Decimal(quantity.value.text),
        uncertainty=_mopt(quantity.uncertainty, _normalize_uncertainty),
        band=quantity.band,
        system=_mopt(quantity.system, _normalize_photometric_system),
        time=_mopt(
            quantity.time,
            partial(_normalize_observation_time, reference_year=reference_year),
        ),
        time_role=quantity.time_role,
        confidence=_mopt(quantity.statistical_level, _normalize_statistical_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_redshift(quantity: reported.Redshift) -> Redshift:
    return Redshift(
        value=Decimal(quantity.value.text),
        uncertainty=_mopt(quantity.uncertainty, _normalize_uncertainty),
        method=quantity.method,
        instruments=tuple(quantity.instruments),
    )


def _normalize_flux(
    quantity: reported.Flux,
    reference_year: int | None,
) -> Flux:
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** int(quantity.scale.text)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    uncertainty = _mopt(uncertainty, partial(_scale_uncertainty, factor=factor))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return Flux(
        value=Decimal(quantity.value.text) * factor,
        unit=quantity.unit,
        is_peak=quantity.kind == "peak",
        absorption=quantity.absorption,
        uncertainty=uncertainty,
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        integration_duration=duration,
        integration_bounds=bounds,
        confidence=_mopt(quantity.statistical_level, _normalize_statistical_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_fluence(
    quantity: reported.Fluence,
    reference_year: int | None,
) -> Fluence:
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** int(quantity.scale.text)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    uncertainty = _mopt(uncertainty, partial(_scale_uncertainty, factor=factor))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return Fluence(
        value=Decimal(quantity.value.text) * factor,
        uncertainty=uncertainty,
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        integration_duration=duration,
        integration_bounds=bounds,
        confidence=_mopt(quantity.statistical_level, _normalize_statistical_level),
        instruments=tuple(quantity.instruments),
    )


def normalize(
    rq: reported.Quantity,
    *,
    reference_year: int | None = None,
) -> Quantity:
    match rq:
        case reported.DetectionTime():
            return _normalize_detection_time(rq, reference_year)
        case reported.Duration():
            return _normalize_duration(rq)
        case reported.ApparentMagnitude(kind="upper_limit"):
            return UpperLimit(_normalize_magnitude(rq, reference_year))
        case reported.ApparentMagnitude():
            return _normalize_magnitude(rq, reference_year)
        case reported.Redshift():
            return _normalize_redshift(rq)
        case reported.Flux(kind="upper_limit"):
            return UpperLimit(_normalize_flux(rq, reference_year))
        case reported.Flux():
            return _normalize_flux(rq, reference_year)
        case reported.Fluence():
            return _normalize_fluence(rq, reference_year)
        case _:
            raise NotImplementedError()
