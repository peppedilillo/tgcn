"""Quantities extracted from a circular, normalized to a standard scheme."""

from collections.abc import Iterable
from datetime import date as calendar_date
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from datetime import tzinfo
from decimal import Context
from decimal import Decimal
from decimal import localcontext
from decimal import ROUND_DOWN
from decimal import ROUND_FLOOR
from functools import partial
from typing import Annotated, Callable, Literal, Self

from astropy.time import Time as AstroTime
from pydantic import BaseModel
from pydantic import BeforeValidator
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import model_validator
from pydantic import PlainSerializer

from . import claims
from . import reported
from ._repr import Pretty
from ._repr import quantity_rich_repr
from .instruments import Instrument
from .segmenter import Segment
from .units import angle_to_degree
from .units import energy_to_kev
from .units import frequency_to_ghz
from .units import radio_flux_to_jy
from .units import time_to_second
from .units import UnitAngle
from .units import UnitDimensionless
from .units import UnitEnergy
from .units import UnitFluence
from .units import UnitFlux
from .units import UnitFrequency
from .units import UnitRadioFlux
from .units import UnitTime


class _Model(Pretty, BaseModel):
    """An immutable normalized value with standard Pydantic interfaces."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def _require_finite(value: Decimal, name: str) -> None:
    """Raise `ValueError` if the value is NaN or infinite."""
    if not value.is_finite():
        raise ValueError(f"{name} must be finite.")


class _WithCenter(_Model):
    """Equatorial coordinates in an unspecified frame."""

    ra: Decimal
    """Right ascension in decimal degrees, in the range [0, 360)."""

    dec: Decimal
    """Declination in degrees, in the range [-90, 90]."""

    unit: Literal[UnitAngle.DEGREE] = UnitAngle.DEGREE
    """Unit for the coordinates and any angular dimensions."""

    @model_validator(mode="after")
    def check_center(self) -> Self:
        _require_finite(self.ra, "Right ascension")
        _require_finite(self.dec, "Declination")
        if not 0 <= self.ra < 360:
            raise ValueError("Right ascension must be between 0 inclusive and 360 exclusive.")
        if not -90 <= self.dec <= 90:
            raise ValueError("Declination must be between -90 and 90.")
        return self


class Point(_WithCenter):
    """A point-like sky region in equatorial coordinates."""

    type: Literal["Point"] = "Point"


class Circle(_WithCenter):
    """A circular sky region around a center position."""

    type: Literal["Circle"] = "Circle"

    radius: Decimal
    """Angular radius in degrees, greater than zero and at most 180."""

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        _require_finite(self.radius, "Circle radius")
        if not 0 < self.radius <= 180:
            raise ValueError("Circle radius must be greater than 0 and at most 180 degrees.")
        return self


class Rectangle(_WithCenter):
    """An equatorial, coordinate-aligned, rectangular region."""

    type: Literal["Rectangle"] = "Rectangle"

    ra_minus: Decimal
    """Non-negative offset subtracted from right ascension."""

    ra_plus: Decimal
    """Non-negative offset added to right ascension."""

    dec_minus: Decimal
    """Non-negative offset subtracted from declination."""

    dec_plus: Decimal
    """Non-negative offset added to declination."""

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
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


class Ellipse(_WithCenter):
    """An elliptical sky region with optional orientation."""

    type: Literal["Ellipse"] = "Ellipse"

    semi_major: Decimal
    """Length of the semi-major axis in degrees."""

    semi_minor: Decimal
    """Length of the semi-minor axis in degrees."""

    orientation: Decimal | None = None
    """Semi-major axis angle from north through east in [0, 180) degrees. None if not 
    reported."""

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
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
    """A closed, polygonal sky region."""

    type: Literal["Polygon"] = "Polygon"

    vertices: tuple[Point, ...]
    """Polygon vertices in order. The closing edge joins the last to the first."""

    center: Point | None = None
    """Center as stated in the circular, or None when absent."""

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if len(self.vertices) < 3:
            raise ValueError("Polygon requires at least three vertices.")
        return self


class Annulus(_WithCenter):
    """A sky region between two radii around a common center."""

    type: Literal["Annulus"] = "Annulus"

    inner_radius: Decimal
    """Angular radius of the inner edge in degrees, zero or greater."""

    outer_radius: Decimal
    """Angular radius of the outer edge in degrees, at most 180."""

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        _require_finite(self.inner_radius, "Annulus inner radius")
        _require_finite(self.outer_radius, "Annulus outer radius")
        if self.inner_radius < 0:
            raise ValueError("Annulus inner radius must be non-negative.")
        if self.inner_radius >= self.outer_radius:
            raise ValueError("Annulus outer radius must be greater than its inner radius.")
        if self.outer_radius > 180:
            raise ValueError("Annulus outer radius must be at most 180 degrees.")
        return self


# fmt: off
type Geometry = Annotated[
    Point
    | Circle
    | Rectangle
    | Ellipse
    | Polygon
    | Annulus,
    Field(discriminator="type")
]
"""A one-of type representing the supported sky region geometries."""
# fmt:on


def _read_timezone(value: object) -> tzinfo:
    """Read a fixed UTC offset in seconds, or retain a Python time zone."""
    if isinstance(value, tzinfo):
        _fixed_offset_seconds(value)
        return value
    if type(value) is not int:
        raise ValueError("Timezone must be an integer UTC offset in seconds.")
    if not -86400 < value < 86400:
        raise ValueError("Timezone offset must be less than 24 hours.")
    return timezone(timedelta(seconds=value))


def _fixed_offset_seconds(value: tzinfo) -> int:
    """Return the fixed UTC offset as whole seconds."""
    offset = value.utcoffset(None)
    if offset is None or offset % timedelta(seconds=1):
        raise ValueError("Timezone must have a fixed whole-second UTC offset.")
    seconds = offset // timedelta(seconds=1)
    if not -86400 < seconds < 86400:
        raise ValueError("Timezone offset must be less than 24 hours.")
    return seconds


# fmt: off
type Time = Annotated[TimePoint | TimeRelative, Field(discriminator="type")]
"""A one-of type representing a point in time or the time elapsed from a reference."""
# fmt: on


_TimeZone = Annotated[
    tzinfo,
    BeforeValidator(_read_timezone, json_schema_input_type=int),
    PlainSerializer(_fixed_offset_seconds, return_type=int, when_used="json"),
]


_DATETIME_FIELDS = ("year", "month", "day", "hour", "minute", "second")


class TimePoint(_Model):
    """A date, a clock time or a complete timestamp, with optional timezone and
    preserving unstated components as `None`. A date may omit its year, and a clock
    time may omit its seconds."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    type: Literal["TimePoint"] = "TimePoint"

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

    @property
    def is_complete(self) -> bool:
        """Whether all date and clock fields are set, regardless of timezone."""
        return all(getattr(self, field) is not None for field in _DATETIME_FIELDS)

    def datetime(self, default_tz: tzinfo | None = None) -> datetime:
        """Return this timestamp as a Python `datetime`.

        Fractional seconds are truncated to microseconds.

        Args:
            default_tz: Timezone to use when no timezone is stored. If both
                are absent, the result is naive.

        Raises:
            ValueError: A date or clock field is missing.
        """
        if not self.is_complete:
            missing = ", ".join(field for field in _DATETIME_FIELDS if getattr(self, field) is None)
            raise ValueError(f"Cannot convert TimePoint to datetime. Missing fields: {missing}.")

        year, month, day = self.year, self.month, self.day
        hour, minute, second = self.hour, self.minute, self.second
        assert year is not None and month is not None and day is not None
        assert hour is not None and minute is not None and second is not None

        # Seconds have at most two whole digits and six microsecond digits.
        with localcontext(Context(prec=8, rounding=ROUND_DOWN)):
            truncated = second.quantize(Decimal("0.000001"))
            total_microseconds = int(truncated.scaleb(6))
        seconds, microseconds = divmod(total_microseconds, 1_000_000)
        zone = self.timezone if self.timezone is not None else default_tz
        return datetime(year, month, day, hour, minute, seconds, microseconds, tzinfo=zone)


class TimeDuration(_Model):
    """An elapsed length of time in seconds."""

    value: Annotated[Decimal, Field(ge=0)]
    unit: Literal[UnitTime.SECOND] = UnitTime.SECOND


class TimeInterval(_Model):
    """A time interval with a known start, end, or both."""

    start: Time | None = None
    end: Time | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.start is None and self.end is None:
            raise ValueError("Time bounds require at least one boundary.")
        return self


class TimeRelative(_Model):
    """A signed offset in seconds from an optional reference.

    Positive offsets are after the reference; negative offsets are before it.
    Months and years use the following fixed Julian conversion: one month is assumed to
    last `2.6298e6` seconds, one year is assumed to last `3.15576e7` seconds.
    """

    type: Literal["TimeRelative"] = "TimeRelative"

    offset: Decimal
    t0: TimePoint | None = None
    unit: Literal[UnitTime.SECOND] = UnitTime.SECOND


class EnergyBand(_Model):
    """An energy band, in keV."""

    start: Decimal | None = None
    end: Decimal | None = None
    unit: Literal[UnitEnergy.KILOELECTRONVOLT] = UnitEnergy.KILOELECTRONVOLT

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.start is None and self.end is None:
            raise ValueError("Energy band requires at least one boundary.")
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError("Energy band start must not exceed end.")
        return self


class Frequency(_Model):
    """An observing frequency in GHz."""

    value: Decimal
    unit: Literal[UnitFrequency.GIGAHERTZ] = UnitFrequency.GIGAHERTZ


class FrequencyRange(_Model):
    """Observing frequency boundaries in GHz."""

    start: Decimal
    end: Decimal
    unit: Literal[UnitFrequency.GIGAHERTZ] = UnitFrequency.GIGAHERTZ

    @model_validator(mode="after")
    def check_boundaries(self) -> Self:
        if self.start > self.end:
            raise ValueError("Frequency range start must not exceed end.")
        return self


class Confidence(_Model):
    """A confidence level associated to an uncertainty. Expressed either as a
    percentage (90% C.L.) or as sigma level."""

    kind: Literal["percent", "sigma"]
    value: Annotated[Decimal, Field(gt=0)]

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if self.kind == "percent" and self.value > 100:
            raise ValueError("Percentage must be at most 100.")
        return self


def _validate_systematic_error(error: Decimal) -> None:
    """Require a finite, nonnegative systematic error."""
    _require_finite(error, "Systematic error")
    if error < 0:
        raise ValueError("Systematic error must be non-negative.")


class RadialSystematic(_Model):
    """A separate radial systematic error in degrees and its confidence."""

    type: Literal["RadialSystematic"] = "RadialSystematic"

    error: Decimal
    confidence: Confidence | None = None
    unit: Literal[UnitAngle.DEGREE] = UnitAngle.DEGREE

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _validate_systematic_error(self.error)
        return self


class SystematicMixtureComponent(_Model):
    """A Gaussian systematic component. The unit applies to error; weight is a
    dimensionless fraction in (0, 1]."""

    error: Decimal
    weight: Decimal
    unit: Literal[UnitAngle.DEGREE] = UnitAngle.DEGREE

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        _validate_systematic_error(self.error)
        _require_finite(self.weight, "Systematic component weight")
        if not 0 < self.weight <= 1:
            raise ValueError("Systematic component weight must be greater than 0 and at most 1.")
        return self


class SystematicMixture(_Model):
    """Gaussian systematic components with their reported weights."""

    type: Literal["SystematicMixture"] = "SystematicMixture"

    components: tuple[SystematicMixtureComponent, ...]

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if len(self.components) < 2:
            raise ValueError("Systematic mixture requires at least two components.")
        return self


type Systematics = Annotated[RadialSystematic | SystematicMixture, Field(discriminator="type")]
"""A one-of type representing a systematic uncertainty associated with a quantity."""


class ImageRMS(_Model):
    """Radio image noise in Jy or Jy/beam, independent of source uncertainty."""

    value: Decimal
    unit: Literal[UnitRadioFlux.JANSKY, UnitRadioFlux.JANSKY_PER_BEAM]


class _Quantity(_Model):
    __rich_repr__ = quantity_rich_repr

    instruments: tuple[Instrument, ...]
    """The instruments responsible for the measurement."""

    references: tuple[tuple[int, int], ...] = ()
    """Spans of supporting text in the circular body. Each pair contains a start and 
    an exclusive end offset. Spans are sorted and contain no duplicates."""


class Localization(_Quantity):
    """A sky region with uncertainties."""

    type: Literal["Localization"] = "Localization"

    geometry: Geometry
    """The sky region geometry."""

    confidence: Confidence | None = None
    """A confidence level."""

    error_role: Literal["statistical", "systematic", "combined"] | None = None
    """Qualifies the sky region uncertainty."""

    systematics: Systematics | None = None
    """Optional systematic associated to the measure."""


class DetectionTime(_Quantity):
    """Time for an event detection."""

    type: Literal["DetectionTime"] = "DetectionTime"

    value: TimePoint
    """The detection time."""


class _WithErrors(_Quantity):
    err_lower: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] | None = None
    """Error magnitude to subtract from the value, in the quantity's unit."""

    err_upper: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] | None = None
    """Error magnitude to add to the value, in the quantity's unit."""

    @model_validator(mode="after")
    def _check_errors(self) -> Self:
        if (self.err_lower is None) != (self.err_upper is None):
            raise ValueError("err_lower and err_upper must be supplied together.")
        return self


class _Duration(_WithErrors):
    """Value and uncertainties in seconds, energies in keV."""

    value: Annotated[Decimal, Field(ge=0)]
    """The duration value, in seconds."""

    energy_band: EnergyBand | None = None
    """An energy band over which the quantity was computed."""

    # decide whether to convert to C.L. integrating the normal probability distribution
    # or to report as values as stated
    confidence: Confidence | None = None
    """A confidence level associated to the measure."""

    unit: Literal[UnitTime.SECOND] = UnitTime.SECOND
    """Unit of measurement for the value."""


class T90(_Duration):
    """A transient T90 duration."""

    type: Literal["T90"] = "T90"


class T50(_Duration):
    """A transient T50 duration."""

    type: Literal["T50"] = "T50"


class Magnitude(_WithErrors):
    """Apparent magnitude measurement of an astronomical source."""

    type: Literal["Magnitude"] = "Magnitude"

    value: Decimal
    """Measured apparent brightness on a logarithmic magnitude scale."""

    band: str | None = None
    """Photometric filter or passband used for the observation (e.g., ``"g"``, 
    ``"r"``, ``"J"``, ``"UVW1"``)."""

    system: Literal["ab", "vega"] | None = None
    """Photometric calibration system defining the zero-point (AB or Vega)."""

    time: Time | None = None
    """Observation timestamp or epoch associated with the measurement, if known."""

    time_role: Literal["start", "midpoint"] | None = None
    """Point within the exposure interval that ``time`` refers to (exposure start or 
    midpoint)."""

    confidence: Confidence | None = None
    """The statistical confidence level associated with the detection."""

    unit: Literal[UnitDimensionless.MAGNITUDE] = UnitDimensionless.MAGNITUDE
    """Unit of measurement for the value."""


class Redshift(_WithErrors):
    """Spectroscopic or photometric redshift measurement of an astronomical source."""

    type: Literal["Redshift"] = "Redshift"

    value: Decimal
    """A dimensionless cosmological redshift."""

    method: Literal["spectroscopic", "photometric"] | None = None
    """Technique used to determine the redshift (e.g., spectral line fitting vs. 
    broadband SED modeling)."""

    unit: Literal[UnitDimensionless.DIMENSIONLESS] = UnitDimensionless.DIMENSIONLESS
    """Unit of measurement for the value."""


class RadioFlux(_WithErrors):
    """Radio flux density measurement of an astronomical source."""

    type: Literal["RadioFlux"] = "RadioFlux"

    value: Decimal
    """Measured radio flux density."""

    measurement: Literal["peak", "integrated"] | None = None
    """Method used to extract the flux from the radio image (peak pixel brightness or 
    spatially integrated flux)."""

    frequency: Frequency | FrequencyRange | None = None
    """Observing frequency or frequency range, in GHz, if reported."""

    rms: ImageRMS | None = None
    """Local background root-mean-square (RMS) noise level of the radio image, 
    if reported."""

    time: Time | None = None
    """Observation timestamp or epoch associated with the measurement, if known."""

    time_role: Literal["start", "midpoint"] | None = None
    """Point within the observation interval that ``time`` refers to (observation 
    start or midpoint)."""

    confidence: Confidence | None = None
    """Statistical confidence level or upper-limit significance of the measurement, 
    if reported."""

    unit: Literal[UnitRadioFlux.JANSKY, UnitRadioFlux.JANSKY_PER_BEAM]
    """Unit of measurement for the value."""


class HEFlux(_WithErrors):
    """High-energy (X-ray or gamma-ray) flux measurement of a astrophysical source or
    transient."""

    type: Literal["HEFlux"] = "HEFlux"

    value: Decimal
    """Measured energy or photon flux."""

    is_peak: bool
    """True if the measurement is explicitly reported as a peak flux rather than a 
    time-averaged value."""

    absorption: Literal["absorbed", "unabsorbed"] | None = None
    """Indicates whether the flux is corrected for interstellar or intrinsic 
    absorption."""

    energy_band: EnergyBand | None = None
    """Spectral energy range over which the flux was integrated, if specified."""

    integration_duration: TimeDuration | None = None
    """Length of the time window over which the flux was integrated, in seconds."""

    integration_bounds: TimeInterval | None = None
    """Start and end timestamps defining the integration window, if known."""

    confidence: Confidence | None = None
    """Statistical confidence level of the measurement, if reported."""

    unit: UnitFlux
    """Unit of measurement for the value."""


class HEFluence(_WithErrors):
    """High-energy (X-ray or gamma-ray) time-integrated fluence measurement of an
    astronomical source."""

    type: Literal["HEFluence"] = "HEFluence"

    value: Decimal
    """Measured time-integrated energy fluence, in erg cm⁻²."""

    energy_band: EnergyBand | None = None
    """Spectral energy range over which the fluence was integrated, if specified."""

    integration_duration: TimeDuration | None = None
    """Length of the time window over which the fluence was accumulated, in seconds."""

    integration_bounds: TimeInterval | None = None
    """Start and end timestamps defining the integration window, if known."""

    confidence: Confidence | None = None
    """Statistical confidence level of the measurement, if reported."""

    unit: Literal[UnitFluence.ERG_CM2] = UnitFluence.ERG_CM2
    """Unit of measurement for the value."""


type _LimitedQuantity = Annotated[Magnitude | HEFlux | RadioFlux, Field(discriminator="type")]


class UpperLimit[T: Magnitude | HEFlux | RadioFlux = _LimitedQuantity](_Model):
    """A limiting value reported for a non-detection.

    The wrapped quantity gives the detection threshold, such as a flux limit
    or limiting magnitude. For magnitudes, the limit bounds brightness:
    a fainter source has a larger numerical magnitude.
    """

    type: Literal["UpperLimit"] = "UpperLimit"

    quantity: T
    """The measurement carrying the limiting value."""

    @field_validator("quantity")
    @classmethod
    def check_quantity(cls, value: T) -> T:
        if not isinstance(value, (Magnitude, HEFlux, RadioFlux)):
            raise ValueError("Upper limit requires a magnitude, high-energy flux, or radio flux.")
        return value

    @classmethod
    def model_parametrized_name(cls, params: tuple[type, ...]) -> str:
        # Use the same display name for every payload type.
        return "UpperLimit"

    @property
    def instruments(self) -> tuple[Instrument, ...]:
        """Returns the wrapped quantity's `instruments` field."""
        return self.quantity.instruments

    @property
    def references(self) -> tuple[tuple[int, int], ...]:
        """Returns the wrapped quantity's `references` field."""
        return self.quantity.references


def _mopt[T, U](value: T | None, transform: Callable[[T], U]) -> U | None:
    """Map Optional helper."""
    return None if value is None else transform(value)


def _uzopt[L, R](pair: tuple[L, R] | None) -> tuple[L | None, R | None]:
    """Unzip Optional helper."""
    return (None, None) if pair is None else pair


def _normalize_uncertainty(uncertainty: reported.Uncertainty) -> tuple[Decimal, Decimal]:
    """Return the lower and upper error magnitudes as reported."""
    match uncertainty:
        case reported.SymmetricUncertainty():
            magnitude = uncertainty.magnitude.as_decimal()
            return magnitude, magnitude
        case reported.AsymmetricUncertainty():
            return uncertainty.lower.as_decimal(), uncertainty.upper.as_decimal()
        case _:
            raise ValueError("Value is neither a symmetric or asymmetric uncertainty.")


def _normalize_energy_band(eb: reported.EnergyBand) -> EnergyBand:
    """Normalize a reported energy band standardizing bounds to keV."""
    start = end = None

    if eb.start is not None:
        assert eb.start_unit is not None
        start = energy_to_kev(eb.start.as_decimal(), eb.start_unit)

    if eb.end is not None:
        assert eb.end_unit is not None
        end = energy_to_kev(eb.end.as_decimal(), eb.end_unit)

    return EnergyBand(start=start, end=end)


_SPELLED_SIGMA_VALUES = {
    "one": Decimal("1"),
    "two": Decimal("2"),
    "three": Decimal("3"),
    "four": Decimal("4"),
    "five": Decimal("5"),
}


def _normalize_confidence_level(level: reported.ConfidenceLevel) -> Confidence:
    """Normalize CL transforming spelled out sigma confidence levels to numeric
    values."""
    value = level.value
    if isinstance(value, str):
        normalized_value = _SPELLED_SIGMA_VALUES[value]
    else:
        normalized_value = value.as_decimal()
    return Confidence(
        kind=level.kind,
        value=normalized_value,
    )


def _last_written_digit_step(token: reported.NumericToken) -> Decimal:
    """Return the last digit's place value, such as `0.01` for `1.20`."""
    return Decimal(1).scaleb(token.as_decimal().as_tuple().exponent)


def _coordinate_pair_step(pair: reported.CoordinatePair) -> Decimal:
    """Return the larger of the RA and Dec steps in degrees."""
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


def _convert_position(pair: reported.CoordinatePair) -> Point:
    """Convert one coordinate pair."""
    if isinstance(pair, reported.DecimalCoordinatePair):
        return Point(ra=pair.ra.as_decimal(), dec=pair.dec.as_decimal())

    ra = pair.ra_hour.as_decimal() * 15
    ra += angle_to_degree(pair.ra_minute.as_decimal(), reported.UnitAngle.SEXAGESIMAL_MINUTE)
    if pair.ra_second is not None:
        ra += angle_to_degree(pair.ra_second.as_decimal(), reported.UnitAngle.SEXAGESIMAL_SECOND)

    degree = pair.dec_degree.as_decimal()
    dec = abs(degree)
    dec += angle_to_degree(pair.dec_arcminute.as_decimal(), reported.UnitAngle.ARCMINUTE)
    if pair.dec_arcsecond is not None:
        dec += angle_to_degree(pair.dec_arcsecond.as_decimal(), reported.UnitAngle.ARCSECOND)
    # A decimal keeps the sign of `-00`, so southern declinations under one degree stay south.
    if degree.is_signed():
        dec = -dec
    return Point(ra=ra, dec=dec)


def _normalize_sky_position(position: reported.SkyPosition) -> Point:
    """Convert the most precise coordinate pair to decimal degrees."""
    return _convert_position(_select_position_representation(position))


def _normalize_year(
    year: reported.UnsignedIntegerToken,
    reference_year: int | None = None,
) -> int:
    """Return the year as an integer.

    For a two-digit year, choose the closest match to `reference_year`.
    A missing reference year or a tie raises `ValueError`.
    """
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
    """Return the year, month, and day, using `None` for a missing year."""
    return (
        _mopt(date.year, partial(_normalize_year, reference_year=reference_year)),
        int(date.month.value),
        date.day.as_int(),
    )


def _normalize_clock_time(
    clock: reported.ClockTime,
    date: reported.CalendarDate | None,
    reference_year: int | None,
) -> TimePoint:
    """Build a time point from the clock time and any supplied date."""
    year = month = day = None
    if date is not None:
        year, month, day = _normalize_calendar_date(date, reference_year)
    return TimePoint(
        year=year,
        month=month,
        day=day,
        hour=clock.hour.as_int(),
        minute=clock.minute.as_int(),
        second=None if clock.second is None else clock.second.as_decimal(),
        timezone=_mopt(clock.tz, _resolve_timezone),
    )


_MJD_EPOCH = calendar_date(1858, 11, 17)


def _normalize_mjd(mjd: reported.MJD, reference_year: int | None) -> TimePoint:
    """Convert a Modified Julian Date to a UTC time point.

    With a `reference_year`, an MJD after the end of the following year raises
    `ValueError`.
    """
    value = mjd.value.as_decimal()
    if reference_year is not None:
        # Models sometimes report a date, like `251203` from a GRB name, as an MJD,
        # which lands decades or centuries ahead. The extra year leaves room for
        # planned observations.
        limit = (calendar_date(reference_year + 2, 1, 1) - _MJD_EPOCH).days
        if value >= limit:
            raise ValueError(f"MJD {mjd.value.text} falls after the end of {reference_year + 1}.")
    # An MJD without an explicit time zone is interpreted in the UTC scale.
    ymdhms = AstroTime(value, format="mjd", scale="utc").ymdhms
    return TimePoint(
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
) -> TimePoint:
    """Split seconds since midnight into hours, minutes, and seconds."""
    total = seconds_of_day.value.as_decimal()
    hours, remainder = divmod(total, Decimal(3600))
    minutes, seconds = divmod(remainder, Decimal(60))
    year = month = day = None
    if seconds_of_day.date is not None:
        year, month, day = _normalize_calendar_date(seconds_of_day.date, reference_year)
    return TimePoint(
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
) -> TimePoint:
    """Convert a reported date from different formats."""
    match value:
        case reported.CalendarDatetime():
            return _normalize_clock_time(value.clock, value.date, reference_year)
        case reported.SecondsOfDay():
            return _normalize_seconds_of_day(value, reference_year)
        case reported.CalendarDate():
            year, month, day = _normalize_calendar_date(value, reference_year)
            return TimePoint(year=year, month=month, day=day)
        case reported.ClockTime():
            return _normalize_clock_time(value, None, reference_year)
        case reported.MJD():
            return _normalize_mjd(value, reference_year)
        case _:
            raise ValueError("Unsupported time representation.")


def _resolve_relative_time(offset: Decimal, t0: TimePoint | None) -> TimePoint | TimeRelative:
    """Resolve an offset without supplying missing calendar components."""
    unresolved = TimeRelative(offset=offset, t0=t0)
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

    return TimePoint(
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
) -> TimePoint | TimeRelative:
    """Normalize a time, resolving relative offsets when possible."""
    if isinstance(value, reported.RelativeTimeOffset):
        offset = Decimal(0)
        if value.offset is not None:
            assert value.offset_unit is not None
            offset = time_to_second(value.offset.as_decimal(), value.offset_unit)
            if value.direction == "before":
                offset = -offset
        t0 = _mopt(value.t0, partial(_normalize_time, reference_year=reference_year))
        return _resolve_relative_time(offset, t0)
    return _normalize_time(value, reference_year)


def _normalize_photometric_system(
    system: reported.PhotometricSystem,
) -> Literal["ab", "vega"]:
    """Return the reported photometric system as `ab` or `vega`."""
    return system.kind


def _normalize_integration(
    window: reported.TimeInterval,
    reference_year: int | None,
) -> tuple[TimeDuration | None, TimeInterval | None]:
    """Build the supplied integration duration and bounds without deriving either."""
    duration = None
    if window.duration is not None:
        assert window.duration_unit is not None
        duration = TimeDuration(
            value=time_to_second(
                window.duration.as_decimal(),
                window.duration_unit,
            )
        )

    bounds = None
    if window.start is not None or window.end is not None:
        normalize_endpoint = partial(_normalize_observation_time, reference_year=reference_year)
        bounds = TimeInterval(
            start=_mopt(window.start, normalize_endpoint),
            end=_mopt(window.end, normalize_endpoint),
        )
    return duration, bounds


def _normalize_detection_time(
    quantity: reported.DetectionTime,
    reference_year: int | None,
) -> DetectionTime:
    """Convert the reported detection time and keep its instruments."""
    return DetectionTime(
        value=_normalize_time(quantity.value, reference_year),
        instruments=tuple(quantity.instruments),
    )


def _normalize_duration(quantity: reported.Duration) -> T90 | T50:
    """Convert a T90 or T50 duration and its errors to seconds."""
    duration_type = T90 if quantity.definition == "t90" else T50
    to_seconds = partial(time_to_second, unit=quantity.unit)
    lower, upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))

    return duration_type(
        value=to_seconds(quantity.value.as_decimal()),
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        err_lower=_mopt(lower, to_seconds),
        err_upper=_mopt(upper, to_seconds),
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_magnitude(
    quantity: reported.ApparentMagnitude,
    reference_year: int | None,
) -> Magnitude:
    """Convert a reported magnitude, including its uncertainty and time."""
    err_lower, err_upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))
    return Magnitude(
        value=quantity.value.as_decimal(),
        err_lower=err_lower,
        err_upper=err_upper,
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
    """Convert a redshift and its errors to `Decimal` values."""
    err_lower, err_upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))
    return Redshift(
        value=quantity.value.as_decimal(),
        err_lower=err_lower,
        err_upper=err_upper,
        method=quantity.method,
        instruments=tuple(quantity.instruments),
    )


def _normalize_frequency(frequency: reported.Frequency) -> Frequency:
    """Convert the reported frequency to GHz."""
    return Frequency(value=frequency_to_ghz(frequency.value.as_decimal(), frequency.unit))


def _normalize_radio_flux(quantity: reported.RadioFlux, reference_year: int | None) -> RadioFlux:
    """Convert radio flux density and its errors to Jy or Jy per beam."""
    factor, unit = radio_flux_to_jy(Decimal(1), quantity.unit)
    if quantity.scale is not None:
        factor *= Decimal(10) ** quantity.scale.as_int()
    lower, upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))
    frequency = quantity.frequency
    if isinstance(frequency, reported.FrequencyRange):
        frequency = FrequencyRange(
            start=_normalize_frequency(frequency.start).value,
            end=_normalize_frequency(frequency.end).value,
        )
    else:
        frequency = _mopt(frequency, _normalize_frequency)
    rms = quantity.rms
    if rms is not None:
        rms_value, rms_unit = radio_flux_to_jy(rms.value.as_decimal(), rms.unit)
        rms = ImageRMS(value=rms_value, unit=rms_unit)
    return RadioFlux(
        value=quantity.value.as_decimal() * factor,
        unit=unit,
        err_lower=_mopt(lower, lambda error: error * factor),
        err_upper=_mopt(upper, lambda error: error * factor),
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
    """Apply the power-of-ten scale to the flux and its errors."""
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** quantity.scale.as_int()
    lower, upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return HEFlux(
        value=quantity.value.as_decimal() * factor,
        unit=quantity.unit,
        is_peak=quantity.kind == "peak",
        absorption=quantity.absorption,
        err_lower=_mopt(lower, lambda error: error * factor),
        err_upper=_mopt(upper, lambda error: error * factor),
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
    """Apply the power-of-ten scale to the fluence and its errors."""
    factor = Decimal(1) if quantity.scale is None else Decimal(10) ** quantity.scale.as_int()
    lower, upper = _uzopt(_mopt(quantity.uncertainty, _normalize_uncertainty))
    duration = bounds = None
    if quantity.integration_window is not None:
        duration, bounds = _normalize_integration(quantity.integration_window, reference_year)
    return HEFluence(
        value=quantity.value.as_decimal() * factor,
        err_lower=_mopt(lower, lambda error: error * factor),
        err_upper=_mopt(upper, lambda error: error * factor),
        energy_band=_mopt(quantity.energy_band, _normalize_energy_band),
        integration_duration=duration,
        integration_bounds=bounds,
        confidence=_mopt(quantity.confidence_level, _normalize_confidence_level),
        instruments=tuple(quantity.instruments),
    )


def _normalize_rotation(rotation: reported.RotationAngle) -> Decimal:
    """Return the angle east of north in `[0, 180)` degrees."""
    orientation = rotation.angle.as_decimal()
    if rotation.rotation == "clockwise":
        orientation = -orientation
    orientation %= 180
    return orientation if orientation >= 0 else orientation + 180


def _normalize_localization(quantity: reported.Localization) -> Localization:
    """Convert the geometry to degrees and keep systematic errors separate."""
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
                        error=angle_to_degree(component.systematic_error.as_decimal(), component.systematic_unit),
                        weight=component.weight.value.as_decimal() / Decimal("100"),
                    )
                    for component in value.systematics
                )
            )
        case reported.CircleWithRadialSystematic() | reported.EllipseWithRadialSystematic():
            systematics = RadialSystematic(
                error=angle_to_degree(value.systematic_error.as_decimal(), value.systematic_unit),
                confidence=(
                    _mopt(value.systematic_level, _normalize_confidence_level)
                    if isinstance(value, reported.EllipseWithRadialSystematic)
                    else None
                ),
            )

    match value:
        case reported.LocalizationPoint():
            geometry = _normalize_sky_position(value.position)
        case reported.LocalizationCircle():
            center = _normalize_sky_position(value.position)
            geometry = Circle(
                ra=center.ra,
                dec=center.dec,
                radius=angle_to_degree(value.radius.as_decimal(), value.radius_unit),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
            error_role = value.error_role
        case reported.LocalizationRectangle():
            center = _normalize_sky_position(value.position)
            ra_lower, ra_upper = _normalize_uncertainty(value.ra_error.uncertainty)
            dec_lower, dec_upper = _normalize_uncertainty(value.dec_error.uncertainty)
            geometry = Rectangle(
                ra=center.ra,
                dec=center.dec,
                ra_minus=angle_to_degree(ra_lower, value.ra_error.unit),
                ra_plus=angle_to_degree(ra_upper, value.ra_error.unit),
                dec_minus=angle_to_degree(dec_lower, value.dec_error.unit),
                dec_plus=angle_to_degree(dec_upper, value.dec_error.unit),
            )
            confidence = _mopt(value.level, _normalize_confidence_level)
            error_role = value.error_role
        case reported.LocalizationEllipse():
            center = _normalize_sky_position(value.position)
            geometry = Ellipse(
                ra=center.ra,
                dec=center.dec,
                semi_major=angle_to_degree(value.semi_major.as_decimal(), value.semi_major_unit),
                semi_minor=angle_to_degree(value.semi_minor.as_decimal(), value.semi_minor_unit),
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
            center = _normalize_sky_position(value.center)
            radius = angle_to_degree(value.radius.as_decimal(), value.radius_unit)
            lower, upper = _normalize_uncertainty(value.radius_uncertainty)
            geometry = Annulus(
                ra=center.ra,
                dec=center.dec,
                inner_radius=radius - angle_to_degree(lower, value.radius_unit),
                outer_radius=radius + angle_to_degree(upper, value.radius_unit),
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


# fmt: off
type Quantity = Annotated[
    Localization |
    DetectionTime |
    T90 | T50 |
    Magnitude |
    Redshift |
    HEFlux |
    HEFluence |
    RadioFlux |
    UpperLimit,
    Field(discriminator="type"),
]
"""A one-of type representing a quantity extracted from a circular and normalized to 
a standard schema."""
# fmt: on


def normalize(
    rq: reported.Quantity,
    *,
    reference_year: int | None = None,
    segments: list[Segment] | None = None,
) -> Quantity:
    """Convert a reported quantity to standard units and types.

    Args:
        rq: The quantity extracted from a circular.
        reference_year: Publication year used to resolve rare abbreviated years.
        segments: Optional source segments used to attach character spans.
    """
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
        # We are supporting optional segments just for the benchmark, which at present
        # doesn't account for differences in references. This is necessary because
        # labels do not report offset spans for segments.
        # TODO: migrate labels and make segments non-optional.
        return result
    by_id = {segment.id: segment.reference for segment in segments}
    source_ids = reported.quantity_source_ids(rq)
    missing = source_ids - by_id.keys()
    if missing:
        raise ValueError(f"Quantity references unknown segment IDs: {sorted(missing)}")
    references = tuple(sorted({by_id[source_id] for source_id in source_ids}))
    # When dealing with an upper limit, the offsets shall be attached to the wrapped
    # quantity rather than to UpperLimit itself. The next two lines solve this problem
    # in a rather fragile way
    # TODO: find a more robust way to attach references to normalized quantities.
    if isinstance(result, UpperLimit):
        return result.model_copy(update={"quantity": result.quantity.model_copy(update={"references": references})})
    return result.model_copy(update={"references": references})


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
