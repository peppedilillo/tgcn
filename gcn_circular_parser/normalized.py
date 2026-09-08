from dataclasses import dataclass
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
    year: int | None
    month: int | None
    day: int | None
    hour: int
    minute: int
    second: Decimal | None
    timezone: tzinfo | None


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


# fmt: off
type Quantity = (
    DetectionTime
    | T90
    | T50
    | Redshift
)
# fmt: on


def _normalize_uncertainty(u: reported.Uncertainty | None) -> Uncertainty | None:
    if u is None:
        return None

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


def _normalize_energy_band(eb: reported.EnergyBand | None) -> EnergyBand | None:
    if eb is None:
        return None

    start = end = None

    if eb.start is not None:
        assert eb.start_unit is not None
        start = energy_to_kev(Decimal(eb.start.text), eb.start_unit)

    if eb.end is not None:
        assert eb.end_unit is not None
        end = energy_to_kev(Decimal(eb.end.text), eb.end_unit)

    return EnergyBand(start=start, end=end)


def _normalize_statistical_level(level: reported.StatisticalUncertaintyLevel | None) -> Confidence | None:
    if level is None:
        return None

    return Confidence(
        kind=level.kind,
        value=Decimal(level.value.text),
    )


def _normalize_year(
    year: reported.UnsignedIntegerToken | None,
    reference_year: int | None = None,
) -> int | None:
    if year is None:
        return None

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


def _normalize_timezone(tz: reported.TimeZone | None) -> tzinfo | None:
    if tz is not None and tz.is_ut:
        return timezone.utc
    return None


def _normalize_calendar_date(
    date: reported.CalendarDate | None,
    reference_year: int | None,
) -> tuple[int | None, int | None, int | None]:
    if date is None:
        return None, None, None

    return (
        _normalize_year(date.year, reference_year),
        int(date.month.value),
        int(date.day.text),
    )


def _normalize_clock_time(
    clock: reported.ClockTime,
    date: reported.CalendarDate | None,
    reference_year: int | None,
) -> CalendarTime:
    year, month, day = _normalize_calendar_date(date, reference_year)
    return CalendarTime(
        year=year,
        month=month,
        day=day,
        hour=int(clock.hour.text),
        minute=int(clock.minute.text),
        second=None if clock.second is None else Decimal(clock.second.text),
        timezone=_normalize_timezone(clock.tz),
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
    year, month, day = _normalize_calendar_date(seconds_of_day.date, reference_year)
    return CalendarTime(
        year=year,
        month=month,
        day=day,
        hour=int(hours),
        minute=int(minutes),
        second=seconds,
        timezone=_normalize_timezone(seconds_of_day.tz),
    )


def _normalize_time(
    value: reported.CalendarDatetime | reported.ClockTime | reported.MJD | reported.SecondsOfDay,
    reference_year: int | None,
) -> CalendarTime:
    match value:
        case reported.CalendarDatetime():
            return _normalize_clock_time(value.clock, value.date, reference_year)
        case reported.ClockTime():
            return _normalize_clock_time(value, None, reference_year)
        case reported.MJD():
            return _normalize_mjd(value)
        case reported.SecondsOfDay():
            return _normalize_seconds_of_day(value, reference_year)
        case _:
            raise ValueError("Unsupported detection time.")


def _convert_uncertainty(
    uncertainty: Uncertainty,
    convert: Callable[[Decimal], Decimal],
) -> Uncertainty:
    return Uncertainty(
        lower=convert(uncertainty.lower),
        upper=convert(uncertainty.upper),
    )


def normalize(
    rq: reported.Quantity,
    *,
    reference_year: int | None = None,
) -> Quantity:
    match rq:
        case reported.DetectionTime():
            return DetectionTime(
                value=_normalize_time(rq.value, reference_year),
                instruments=tuple(rq.instruments),
            )
        case reported.Duration():
            duration_type = T90 if rq.definition == "t90" else T50
            to_seconds = partial(time_to_second, unit=rq.unit)

            uncertainty = _normalize_uncertainty(rq.uncertainty)
            if uncertainty is not None:
                uncertainty = _convert_uncertainty(uncertainty, to_seconds)

            return duration_type(
                value=to_seconds(Decimal(rq.value.text)),
                energy_band=_normalize_energy_band(rq.energy_band),
                uncertainty=uncertainty,
                confidence=_normalize_statistical_level(rq.statistical_level),
                instruments=tuple(rq.instruments),
            )
        case reported.Redshift():
            return Redshift(
                value=Decimal(rq.value.text),
                uncertainty=_normalize_uncertainty(rq.uncertainty),
                method=rq.method,
                instruments=tuple(rq.instruments),
            )
        case _:
            raise NotImplementedError()
