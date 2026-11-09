"""Normalized quantities.

Top-level ``reference`` values contain sorted, distinct (start, end) spans of
supporting segments in the original circular body. Offsets count Python
characters, and each end is exclusive.
"""

from collections.abc import Iterable
from datetime import date as calendar_date
from datetime import timedelta
from datetime import timezone
from datetime import tzinfo
from decimal import Decimal
from decimal import ROUND_FLOOR
from functools import partial
from typing import Annotated, Callable, Literal, Self

from astropy.time import Time
from pydantic import BaseModel
from pydantic import BeforeValidator
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator
from pydantic import PlainSerializer

from . import claims
from . import reported
from ._repr import model_repr
from ._repr import model_rich_repr
from ._repr import model_str
from .instruments import Instrument
from .segmenter import Segment
from .units import angle_to_degree
from .units import energy_to_kev
from .units import frequency_to_ghz
from .units import radio_flux_to_jy
from .units import time_to_second
from .units import UnitFlux
from .units import UnitRadioFlux


def _read_timezone(value: object) -> tzinfo:
    """Read a fixed UTC offset in seconds, or retain a Python time zone."""
    if isinstance(value, tzinfo):
        return value
    if type(value) is not int:
        raise ValueError("Timezone must be an integer UTC offset in seconds.")
    if not -86400 < value < 86400:
        raise ValueError("Timezone offset must be less than 24 hours.")
    return timezone(timedelta(seconds=value))


def _write_timezone(value: tzinfo) -> int:
    """Serialize a fixed time zone without rounding its UTC offset."""
    offset = value.utcoffset(None)
    if offset is None or offset % timedelta(seconds=1):
        raise ValueError("Timezone must have a fixed whole-second UTC offset.")
    return offset // timedelta(seconds=1)


_TimeZone = Annotated[
    tzinfo,
    BeforeValidator(_read_timezone, json_schema_input_type=int),
    PlainSerializer(_write_timezone, return_type=int, when_used="json"),
]


class _Model(BaseModel):
    """An immutable normalized value with standard Pydantic interfaces."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    __repr__ = model_repr
    __str__ = model_str
    __rich_repr__ = model_rich_repr


class Uncertainty(_Model):
    upper: Decimal
    lower: Decimal


class Confidence(_Model):
    kind: Literal["percent", "sigma"]
    value: Decimal


class EnergyBand(_Model):
    """Energy boundaries in keV."""

    start: Decimal | None = None
    end: Decimal | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.start is None and self.end is None:
            raise ValueError("Energy band requires at least one boundary.")
        return self


class CalendarTime(_Model):
    """A date, clock time, or both, preserving unstated components as None.

    A date may omit its year, and a clock may omit its seconds. A date alone
    does not imply midnight.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    type: Literal["CalendarTime"] = "CalendarTime"

    year: int | None = None
    month: int | None = None
    day: int | None = None
    hour: int | None = None
    minute: int | None = None
    second: Decimal | None = None
    timezone: _TimeZone | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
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
        return self


class DetectionTime(_Model):
    type: Literal["DetectionTime"] = "DetectionTime"

    value: CalendarTime
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()


class _Duration(_Model):
    """Value and uncertainties in seconds, energies in keV."""

    value: Decimal
    energy_band: EnergyBand | None
    uncertainty: Uncertainty | None
    # decide whether to convert to C.L. integrating the normal probability distribution
    # or to report as values as stated
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()


class T90(_Duration):
    type: Literal["T90"] = "T90"


class T50(_Duration):
    type: Literal["T50"] = "T50"


class RelativeTime(_Model):
    """A signed offset in seconds from an optional unresolved reference.

    Positive offsets are after the reference; negative offsets are before it.
    Months and years use the fixed Julian conversions defined in units.
    """

    type: Literal["RelativeTime"] = "RelativeTime"

    offset: Decimal
    t0: CalendarTime | None = None


type _Time = Annotated[CalendarTime | RelativeTime, Field(discriminator="type")]


class Magnitude(_Model):
    type: Literal["Magnitude"] = "Magnitude"

    value: Decimal
    uncertainty: Uncertainty | None
    band: str | None
    system: Literal["ab", "vega"] | None
    time: _Time | None
    time_role: Literal["start", "midpoint"] | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()


class Redshift(_Model):
    type: Literal["Redshift"] = "Redshift"

    value: Decimal
    uncertainty: Uncertainty | None
    method: Literal["spectroscopic", "photometric"] | None
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()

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


class TimeBounds(_Model):
    start: _Time | None = None
    end: _Time | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.start is None and self.end is None:
            raise ValueError("Time bounds require at least one boundary.")
        return self


class FrequencyRange(_Model):
    """Observing frequency boundaries in GHz."""

    start: Decimal
    end: Decimal


class ImageRMS(_Model):
    """Image noise in Jy or Jy/beam, independent of source uncertainty."""

    value: Decimal
    unit: Literal[UnitRadioFlux.JANSKY, UnitRadioFlux.JANSKY_PER_BEAM]


class RadioFlux(_Model):
    """Radio flux density in Jy or Jy/beam, with observing frequency in GHz."""

    type: Literal["RadioFlux"] = "RadioFlux"

    value: Decimal
    unit: Literal[UnitRadioFlux.JANSKY, UnitRadioFlux.JANSKY_PER_BEAM]
    uncertainty: Uncertainty | None
    measurement: Literal["peak", "integrated"] | None
    frequency: Decimal | FrequencyRange | None
    rms: ImageRMS | None
    time: _Time | None
    time_role: Literal["start", "midpoint"] | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()


class HEFlux(_Model):
    type: Literal["HEFlux"] = "HEFlux"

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
    reference: tuple[tuple[int, int], ...] = ()


class HEFluence(_Model):
    type: Literal["HEFluence"] = "HEFluence"

    value: Decimal
    uncertainty: Uncertainty | None
    energy_band: EnergyBand | None
    integration_duration: Decimal | None
    integration_bounds: TimeBounds | None
    confidence: Confidence | None
    instruments: tuple[Instrument, ...]
    reference: tuple[tuple[int, int], ...] = ()


type _LimitedQuantity = Annotated[Magnitude | HEFlux | RadioFlux, Field(discriminator="type")]


class UpperLimit[T = _LimitedQuantity](_Model):
    """An upper limit on the underlying physical signal.

    For magnitudes this bounds brightness, not the numerical magnitude value.
    Without a type parameter, accept magnitudes, high-energy fluxes, and
    radio fluxes.
    """

    type: Literal["UpperLimit"] = "UpperLimit"

    quantity: T

    @classmethod
    def model_parametrized_name(cls, params: tuple[type, ...]) -> str:
        # Rich uses the runtime class name rather than our compact repr.
        return "UpperLimit"

    @property
    def reference(self) -> tuple[tuple[int, int], ...]:
        return self.quantity.reference


def _require_finite(value: Decimal, name: str) -> None:
    if not value.is_finite():
        raise ValueError(f"{name} must be finite.")


class SkyPosition(_Model):
    """Equatorial coordinates in decimal degrees in an unspecified frame."""

    ra: Decimal
    dec: Decimal

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _require_finite(self.ra, "Right ascension")
        _require_finite(self.dec, "Declination")
        if not 0 <= self.ra < 360:
            raise ValueError("Right ascension must be between 0 inclusive and 360 exclusive.")
        if not -90 <= self.dec <= 90:
            raise ValueError("Declination must be between -90 and 90.")
        return self


class Point(_Model):
    """A single equatorial position, without an extent."""

    type: Literal["Point"] = "Point"

    position: SkyPosition


class Circle(_Model):
    """A region within an angular radius of its position, in degrees."""

    type: Literal["Circle"] = "Circle"

    position: SkyPosition
    radius: Decimal

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _require_finite(self.radius, "Circle radius")
        if not 0 < self.radius <= 180:
            raise ValueError("Circle radius must be greater than 0 and at most 180 degrees.")
        return self


class Rectangle(_Model):
    """A coordinate-aligned region around a position.

    Offsets are non-negative magnitudes in degrees of RA or declination,
    not sky-projected distances. Minus offsets subtract from the corresponding
    coordinate; plus offsets add to it. RA offsets are retained without wrapping.
    """

    type: Literal["Rectangle"] = "Rectangle"

    position: SkyPosition
    ra_minus: Decimal
    ra_plus: Decimal
    dec_minus: Decimal
    dec_plus: Decimal

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        for name, value in (
            ("RA minus offset", self.ra_minus),
            ("RA plus offset", self.ra_plus),
            ("declination minus offset", self.dec_minus),
            ("declination plus offset", self.dec_plus),
        ):
            _require_finite(value, name)
            if value < 0:
                raise ValueError(f"{name} must be non-negative.")
        return self


class Ellipse(_Model):
    """An elliptical region with semi-axis lengths in degrees.

    Orientation is the semi-major axis angle from north through east in
    [0, 180) degrees. None means the orientation was not reported.
    """

    type: Literal["Ellipse"] = "Ellipse"

    position: SkyPosition
    semi_major: Decimal
    semi_minor: Decimal
    orientation: Decimal | None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _require_finite(self.semi_major, "Ellipse semi-major axis")
        _require_finite(self.semi_minor, "Ellipse semi-minor axis")
        if self.semi_major <= 0 or self.semi_minor <= 0:
            raise ValueError("Ellipse axes must be greater than 0.")
        if self.semi_major < self.semi_minor:
            raise ValueError("Ellipse semi-major axis must not be smaller than its semi-minor axis.")
        if self.orientation is not None:
            _require_finite(self.orientation, "Ellipse orientation")
            if not 0 <= self.orientation < 180:
                raise ValueError("Ellipse orientation must be between 0 inclusive and 180 exclusive.")
        return self


class Polygon(_Model):
    """An ordered sequence of sky vertices with implicit closure.

    The center is retained only when reported; it is not a computed centroid.
    """

    type: Literal["Polygon"] = "Polygon"

    vertices: tuple[SkyPosition, ...]
    center: SkyPosition | None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if len(self.vertices) < 3:
            raise ValueError("Polygon requires at least three vertices.")
        return self


class Annulus(_Model):
    """A region between inner and outer angular radii in degrees.

    The center defines the ring, not an estimated source position.
    """

    type: Literal["Annulus"] = "Annulus"

    center: SkyPosition
    inner_radius: Decimal
    outer_radius: Decimal

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _require_finite(self.inner_radius, "Annulus inner radius")
        _require_finite(self.outer_radius, "Annulus outer radius")
        if self.inner_radius < 0:
            raise ValueError("Annulus inner radius must be non-negative.")
        if self.inner_radius >= self.outer_radius:
            raise ValueError("Annulus outer radius must be greater than its inner radius.")
        if self.outer_radius > 180:
            raise ValueError("Annulus outer radius must be at most 180 degrees.")
        return self


type Geometry = Annotated[Point | Circle | Rectangle | Ellipse | Polygon | Annulus, Field(discriminator="type")]


def _validate_systematic_error(error: Decimal) -> None:
    _require_finite(error, "Systematic error")
    if error < 0:
        raise ValueError("Systematic error must be non-negative.")


class RadialSystematic(_Model):
    """A separate radial systematic error in degrees and its confidence."""

    type: Literal["RadialSystematic"] = "RadialSystematic"

    error: Decimal
    confidence: Confidence | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _validate_systematic_error(self.error)
        return self


class SystematicMixtureComponent(_Model):
    """A Gaussian systematic component with error in degrees and weight in percent."""

    error: Decimal
    weight: Decimal

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _validate_systematic_error(self.error)
        _require_finite(self.weight, "Systematic component weight")
        if not 0 < self.weight <= 100:
            raise ValueError("Systematic component weight must be greater than 0 and at most 100.")
        return self


class SystematicMixture(_Model):
    """Gaussian systematic components with their reported percentage weights."""

    type: Literal["SystematicMixture"] = "SystematicMixture"

    components: tuple[SystematicMixtureComponent, ...]

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if len(self.components) < 2:
            raise ValueError("Systematic mixture requires at least two components.")
        return self


type _Systematics = Annotated[RadialSystematic | SystematicMixture, Field(discriminator="type")]


class Localization(_Model):
    """A sky geometry with its reported statistical interpretation and instruments."""

    type: Literal["Localization"] = "Localization"

    geometry: Geometry
    confidence: Confidence | None
    error_role: Literal["statistical", "systematic", "combined"] | None
    instruments: tuple[Instrument, ...]
    systematics: _Systematics | None = None
    reference: tuple[tuple[int, int], ...] = ()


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


_SPELLED_SIGMA_VALUES = {
    "one": Decimal("1"),
    "two": Decimal("2"),
    "three": Decimal("3"),
    "four": Decimal("4"),
    "five": Decimal("5"),
}


def _normalize_confidence_level(level: reported.ConfidenceLevel) -> Confidence:
    value = level.value
    if isinstance(value, str):
        normalized_value = _SPELLED_SIGMA_VALUES[value]
    else:
        normalized_value = Decimal(value.text)
    return Confidence(
        kind=level.kind,
        value=normalized_value,
    )


def _last_written_digit_step(token: reported.NumericToken) -> Decimal:
    return Decimal(1).scaleb(Decimal(token.text).as_tuple().exponent)


def _coordinate_pair_step(pair: reported.CoordinatePair) -> Decimal:
    if isinstance(pair, reported.DecimalCoordinatePair):
        ra_step = _last_written_digit_step(pair.ra)
        dec_step = _last_written_digit_step(pair.dec)
    else:
        ra_token = pair.ra_second if pair.ra_second is not None else pair.ra_minute
        ra_unit = (
            reported.UnitAngle.SEXAGESIMAL_SECOND
            if pair.ra_second is not None
            else reported.UnitAngle.SEXAGESIMAL_MINUTE
        )
        dec_token = pair.dec_arcsecond if pair.dec_arcsecond is not None else pair.dec_arcminute
        dec_unit = reported.UnitAngle.ARCSECOND if pair.dec_arcsecond is not None else reported.UnitAngle.ARCMINUTE

        ra_step = angle_to_degree(_last_written_digit_step(ra_token), ra_unit)
        dec_step = angle_to_degree(_last_written_digit_step(dec_token), dec_unit)
    return max(ra_step, dec_step)


def _select_position_representation(position: reported.SkyPosition) -> reported.CoordinatePair:
    """Choose the most precise complete pair, retaining source order for ties."""
    return min(
        position.representations,
        key=lambda pair: (
            _coordinate_pair_step(pair),
            pair.notation != "decimal",
        ),
    )


def _convert_position(pair: reported.CoordinatePair) -> SkyPosition:
    """Convert one coordinate pair without assigning it a coordinate frame."""
    if isinstance(pair, reported.DecimalCoordinatePair):
        return SkyPosition(ra=Decimal(pair.ra.text), dec=Decimal(pair.dec.text))

    ra = Decimal(pair.ra_hour.text) * 15
    ra += angle_to_degree(Decimal(pair.ra_minute.text), reported.UnitAngle.SEXAGESIMAL_MINUTE)
    if pair.ra_second is not None:
        ra += angle_to_degree(Decimal(pair.ra_second.text), reported.UnitAngle.SEXAGESIMAL_SECOND)

    dec = abs(Decimal(pair.dec_degree.text))
    dec += angle_to_degree(Decimal(pair.dec_arcminute.text), reported.UnitAngle.ARCMINUTE)
    if pair.dec_arcsecond is not None:
        dec += angle_to_degree(Decimal(pair.dec_arcsecond.text), reported.UnitAngle.ARCSECOND)
    if pair.dec_degree.text.startswith("-"):
        dec = -dec
    return SkyPosition(ra=ra, dec=dec)


def _normalize_sky_position(position: reported.SkyPosition) -> SkyPosition:
    return _convert_position(_select_position_representation(position))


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


def _resolve_relative_time(offset: Decimal, t0: CalendarTime | None) -> CalendarTime | RelativeTime:
    """Resolve an offset without supplying missing calendar components."""
    unresolved = RelativeTime(offset=offset, t0=t0)
    if t0 is None:
        return unresolved
    if offset == 0:
        return t0
    if t0.hour is None or t0.minute is None or t0.second is None:
        return unresolved

    total = Decimal(t0.hour * 3600 + t0.minute * 60) + t0.second + offset
    day_shift = int((total / Decimal(86400)).to_integral_value(rounding=ROUND_FLOOR))
    remainder = total - day_shift * Decimal(86400)
    hours, remainder = divmod(remainder, Decimal(3600))
    minutes, seconds = divmod(remainder, Decimal(60))
    year, month, day = t0.year, t0.month, t0.day
    if year is not None and month is not None and day is not None:
        try:
            shifted = calendar_date(year, month, day) + timedelta(days=day_shift)
        except OverflowError:
            return unresolved
        year, month, day = shifted.year, shifted.month, shifted.day
    elif day_shift:
        # this avoids wrapping around midnight when a date is not provided
        return unresolved

    return CalendarTime(
        year=year,
        month=month,
        day=day,
        hour=int(hours),
        minute=int(minutes),
        second=seconds,
        timezone=t0.timezone,
    )


def _normalize_observation_time(
    value: reported.TimeRepresentation,
    reference_year: int | None,
) -> CalendarTime | RelativeTime:
    if isinstance(value, reported.RelativeTimeOffset):
        offset = Decimal(0)
        if value.offset is not None:
            assert value.offset_unit is not None
            offset = time_to_second(Decimal(value.offset.text), value.offset_unit)
            if value.direction == "before":
                offset = -offset
        t0 = _mopt(value.t0, partial(_normalize_time, reference_year=reference_year))
        return _resolve_relative_time(offset, t0)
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
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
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
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_redshift(quantity: reported.Redshift) -> Redshift:
    return Redshift(
        value=Decimal(quantity.value.text),
        uncertainty=_mopt(quantity.uncertainty, _normalize_uncertainty),
        method=quantity.method,
        instruments=tuple(quantity.instruments),
    )


def _normalize_frequency(frequency: reported.Frequency) -> Decimal:
    return frequency_to_ghz(Decimal(frequency.value.text), frequency.unit)


def _normalize_radio_flux(quantity: reported.RadioFlux, reference_year: int | None) -> RadioFlux:
    factor, unit = radio_flux_to_jy(Decimal(1), quantity.unit)
    if quantity.scale is not None:
        factor *= Decimal(10) ** int(quantity.scale.text)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    frequency = quantity.frequency
    if isinstance(frequency, reported.FrequencyRange):
        frequency = FrequencyRange(start=_normalize_frequency(frequency.start), end=_normalize_frequency(frequency.end))
    else:
        frequency = _mopt(frequency, _normalize_frequency)
    rms = quantity.rms
    if rms is not None:
        rms_value, rms_unit = radio_flux_to_jy(Decimal(rms.value.text), rms.unit)
        rms = ImageRMS(value=rms_value, unit=rms_unit)
    return RadioFlux(
        value=Decimal(quantity.value.text) * factor,
        unit=unit,
        uncertainty=_mopt(uncertainty, partial(_scale_uncertainty, factor=factor)),
        measurement=quantity.measurement,
        frequency=frequency,
        rms=rms,
        time=_mopt(quantity.time, partial(_normalize_observation_time, reference_year=reference_year)),
        time_role=quantity.time_role,
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_he_flux(
    quantity: reported.HEFlux,
    reference_year: int | None,
) -> HEFlux:
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** int(quantity.scale.text)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    uncertainty = _mopt(uncertainty, partial(_scale_uncertainty, factor=factor))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return HEFlux(
        value=Decimal(quantity.value.text) * factor,
        unit=quantity.unit,
        is_peak=quantity.kind == "peak",
        absorption=quantity.absorption,
        uncertainty=uncertainty,
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        integration_duration=duration,
        integration_bounds=bounds,
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_he_fluence(
    quantity: reported.HEFluence,
    reference_year: int | None,
) -> HEFluence:
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** int(quantity.scale.text)
    uncertainty = _mopt(quantity.uncertainty, _normalize_uncertainty)
    uncertainty = _mopt(uncertainty, partial(_scale_uncertainty, factor=factor))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return HEFluence(
        value=Decimal(quantity.value.text) * factor,
        uncertainty=uncertainty,
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        integration_duration=duration,
        integration_bounds=bounds,
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_rotation(rotation: reported.RotationAngle) -> Decimal:
    orientation = Decimal(rotation.angle.text)
    if rotation.rotation == "clockwise":
        orientation = -orientation
    orientation %= 180
    return orientation if orientation >= 0 else orientation + 180


def _normalize_localization(quantity: reported.Localization) -> Localization:
    value = quantity.value
    confidence = None
    error_role = None
    systematics = None

    # Normalize separate terms before their subclasses use the base geometry cases.
    match value:
        case reported.CircleWithSystematicMixture():
            systematics = SystematicMixture(
                components=tuple(
                    SystematicMixtureComponent(
                        error=angle_to_degree(Decimal(component.systematic_error.text), component.systematic_unit),
                        weight=Decimal(component.weight.value.text),
                    )
                    for component in value.systematics
                )
            )
        case reported.CircleWithRadialSystematic() | reported.EllipseWithRadialSystematic():
            systematics = RadialSystematic(
                error=angle_to_degree(Decimal(value.systematic_error.text), value.systematic_unit),
                confidence=(
                    _mopt(value.systematic_level, _normalize_confidence_level)
                    if isinstance(value, reported.EllipseWithRadialSystematic)
                    else None
                ),
            )

    match value:
        case reported.LocalizationPoint():
            geometry = Point(position=_normalize_sky_position(value.position))
        case reported.LocalizationCircle():
            geometry = Circle(
                position=_normalize_sky_position(value.position),
                radius=angle_to_degree(Decimal(value.radius.text), value.radius_unit),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
            error_role = value.error_role
        case reported.LocalizationRectangle():
            ra_uncertainty = _normalize_uncertainty(value.ra_error.uncertainty)
            dec_uncertainty = _normalize_uncertainty(value.dec_error.uncertainty)
            geometry = Rectangle(
                position=_normalize_sky_position(value.position),
                ra_minus=angle_to_degree(ra_uncertainty.lower, value.ra_error.unit),
                ra_plus=angle_to_degree(ra_uncertainty.upper, value.ra_error.unit),
                dec_minus=angle_to_degree(dec_uncertainty.lower, value.dec_error.unit),
                dec_plus=angle_to_degree(dec_uncertainty.upper, value.dec_error.unit),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
            error_role = value.error_role
        case reported.LocalizationEllipse():
            geometry = Ellipse(
                position=_normalize_sky_position(value.position),
                semi_major=angle_to_degree(Decimal(value.semi_major.text), value.semi_major_unit),
                semi_minor=angle_to_degree(Decimal(value.semi_minor.text), value.semi_minor_unit),
                orientation=_mopt(value.rotation, _normalize_rotation),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
            error_role = value.error_role
        case reported.LocalizationPolygon():
            vertices = tuple(_normalize_sky_position(vertex) for vertex in value.vertices)
            if vertices[-1] == vertices[0]:
                vertices = vertices[:-1]
            geometry = Polygon(
                vertices=vertices,
                center=_mopt(value.center, _normalize_sky_position),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
        case reported.LocalizationAnnulus():
            radius = angle_to_degree(Decimal(value.radius.text), value.radius_unit)
            uncertainty = _convert_uncertainty(
                _normalize_uncertainty(value.radius_uncertainty),
                partial(angle_to_degree, unit=value.radius_unit),
            )
            geometry = Annulus(
                center=_normalize_sky_position(value.center),
                inner_radius=radius - uncertainty.lower,
                outer_radius=radius + uncertainty.upper,
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
        case _:
            raise NotImplementedError("Unsupported localization geometry.")

    return Localization(
        geometry=geometry,
        confidence=confidence,
        error_role=error_role,
        instruments=tuple(quantity.instruments),
        systematics=systematics,
    )


type Quantity = Annotated[
    Localization | DetectionTime | T90 | T50 | Magnitude | Redshift | HEFlux | HEFluence | RadioFlux | UpperLimit,
    Field(discriminator="type"),
]


def normalize(
    rq: reported.Quantity,
    *,
    reference_year: int | None = None,
    segments: list[Segment] | None = None,
) -> Quantity:
    match rq:
        case reported.Localization():
            result = _normalize_localization(rq)
        case reported.DetectionTime():
            result = _normalize_detection_time(rq, reference_year)
        case reported.Duration():
            result = _normalize_duration(rq)
        case reported.ApparentMagnitude(kind="upper_limit"):
            result = UpperLimit(quantity=_normalize_magnitude(rq, reference_year))
        case reported.ApparentMagnitude():
            result = _normalize_magnitude(rq, reference_year)
        case reported.Redshift():
            result = _normalize_redshift(rq)
        case reported.HEFlux(kind="upper_limit"):
            result = UpperLimit(quantity=_normalize_he_flux(rq, reference_year))
        case reported.HEFlux():
            result = _normalize_he_flux(rq, reference_year)
        case reported.HEFluence():
            result = _normalize_he_fluence(rq, reference_year)
        case reported.RadioFlux(kind="upper_limit"):
            result = UpperLimit(quantity=_normalize_radio_flux(rq, reference_year))
        case reported.RadioFlux():
            result = _normalize_radio_flux(rq, reference_year)
        case _:
            raise NotImplementedError()

    if segments is None:
        return result
    by_id = {segment.id: segment.reference for segment in segments}
    source_ids = reported.quantity_source_ids(rq)
    missing = source_ids - by_id.keys()
    if missing:
        raise ValueError(f"Quantity references unknown segment IDs: {sorted(missing)}")
    reference = tuple(sorted({by_id[source_id] for source_id in source_ids}))
    if isinstance(result, UpperLimit):
        return result.model_copy(update={"quantity": result.quantity.model_copy(update={"reference": reference})})
    return result.model_copy(update={"reference": reference})


def normalize_claims(
    extracted: Iterable[claims.Claim[reported.Quantity]],
    *,
    reference_year: int | None = None,
    segments: list[Segment] | None = None,
) -> list[claims.Claim[Quantity]]:
    """Normalize claim quantities, preserving subjects and propositions.

    Args:
        extracted: Claims containing reported quantities, in source order.
        reference_year: Publication year used to resolve abbreviated years.
        segments: Source segments used to attach supporting body spans.

    Returns:
        New claims with normalized quantities in their original order.

    Raises:
        ValueError: A quantity cannot be normalized or its source is missing.
        NotImplementedError: A quantity has no supported normalization.
    """
    return [
        claims.Claim[Quantity](
            subject=claim.subject,
            propositions=claim.propositions,
            quantities=[
                normalize(quantity, reference_year=reference_year, segments=segments) for quantity in claim.quantities
            ],
        )
        for claim in extracted
    ]
