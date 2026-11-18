"""Models for scientific information as reported in GCN circulars.

These models combine source tokens with interpreted attributes. They are not
normalized quantity models. Source tokens retain their written spelling and
segment provenance. Categorical and boolean fields are extractor
interpretations. Validators enforce local syntax and ranges; they do not verify
interpreted attributes against the source text.
"""

from collections.abc import Iterator
from decimal import Decimal
from enum import IntEnum
from typing import Annotated, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import model_validator
from pydantic import StrictInt

from .instruments import Instrument
from .units import energy_to_kev
from .units import frequency_to_ghz
from .units import UnitAngle
from .units import UnitAngularDistance
from .units import UnitEnergy
from .units import UnitFlux
from .units import UnitFrequency
from .units import UnitRadioFlux
from .units import UnitTime


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Token(_Model):
    """An atomic substring copied from one source segment."""

    text: Annotated[str, Field(min_length=1)]
    segment_id: Annotated[StrictInt, Field(ge=0)]


_INTEGER = r"\d+"
_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"


class IntegerToken(_Token):
    """One integer numeric token, as written in text."""

    text: Annotated[
        str,
        Field(pattern=rf"^[+-]?{_INTEGER}$"),
    ]


class UnsignedIntegerToken(IntegerToken):
    """One unsigned integer numeric token, as written in text."""

    text: Annotated[
        str,
        Field(pattern=rf"^{_INTEGER}$"),
    ]


class NumericToken(_Token):
    """One numeric token with an optional leading sign, in decimal or scientific
    notation, as written in text."""

    text: Annotated[
        str,
        Field(pattern=rf"^[+-]?{_NUMBER}$"),
    ]


class UnsignedNumericToken(NumericToken):
    """One unsigned numeric token in decimal or scientific notation, as written in
    text."""

    text: Annotated[
        str,
        Field(pattern=rf"^{_NUMBER}$"),
    ]


def _validate_optional_quantity(value: object | None, unit: object | None, name: str) -> None:
    """Require an optional quantity and its unit to appear together."""
    if (value is None) != (unit is None):
        raise ValueError(f"{name} and {name} unit must be both set or both null")


class EnergyBand(_Model):
    """A bounded or one-sided energy band as written in text."""

    start: UnsignedNumericToken | None
    start_unit: UnitEnergy | None
    end: UnsignedNumericToken | None
    end_unit: UnitEnergy | None

    @model_validator(mode="after")
    def validate_boundaries(self):
        _validate_optional_quantity(self.start, self.start_unit, "energy band start")
        _validate_optional_quantity(self.end, self.end_unit, "energy band end")
        if self.start is None and self.end is None:
            raise ValueError("energy band start and end cannot be both null")
        if self.start is not None and self.end is not None:
            assert self.start_unit is not None and self.end_unit is not None
            start = energy_to_kev(Decimal(self.start.text), self.start_unit)
            end = energy_to_kev(Decimal(self.end.text), self.end_unit)
            if start > end:
                raise ValueError("Energy band start must not exceed end.")
        return self


class SymmetricUncertainty(_Model):
    """An uncertainty with equal upper and lower magnitudes."""

    kind: Literal["symmetric"]
    magnitude: UnsignedNumericToken


class AsymmetricUncertainty(_Model):
    """An uncertainty with separate upper and lower magnitudes."""

    kind: Literal["asymmetric"]
    upper: UnsignedNumericToken
    lower: UnsignedNumericToken


type Uncertainty = SymmetricUncertainty | AsymmetricUncertainty


def _validate_shared_scale(
    value: UnsignedNumericToken,
    uncertainty: Uncertainty | None,
    scale: IntegerToken | None,
) -> None:
    """Reject a shared scale when a mantissa already contains an exponent."""
    tokens = [value]
    if isinstance(uncertainty, SymmetricUncertainty):
        tokens.append(uncertainty.magnitude)
    elif isinstance(uncertainty, AsymmetricUncertainty):
        tokens.extend((uncertainty.upper, uncertainty.lower))

    if scale is not None and any("e" in token.text.lower() for token in tokens):
        raise ValueError("scale must be null when value or uncertainty uses scientific notation")


class Month(IntEnum):
    """A normalized calendar month."""

    JANUARY = 1
    FEBRUARY = 2
    MARCH = 3
    APRIL = 4
    MAY = 5
    JUNE = 6
    JULY = 7
    AUGUST = 8
    SEPTEMBER = 9
    OCTOBER = 10
    NOVEMBER = 11
    DECEMBER = 12


class MonthToken(_Token):
    """A calendar month as written in text and normalized to its number."""

    value: Month


class CalendarDate(_Model):
    """A calendar date interpreted in year-month-day order, including dates
    with two-digit years."""

    kind: Literal["date"]
    year: UnsignedIntegerToken | None
    month: MonthToken
    day: Annotated[
        UnsignedIntegerToken,
        Field(description="Calendar day from 1 through 31."),
    ]

    @field_validator("day")
    @classmethod
    def validate_day(cls, day: UnsignedIntegerToken) -> UnsignedIntegerToken:
        if not 1 <= int(day.text) <= 31:
            raise ValueError("calendar day must be between 1 and 31")
        return day

    @field_validator("year")
    @classmethod
    def validate_year(cls, year: UnsignedIntegerToken | None) -> UnsignedIntegerToken | None:
        if year is None:
            return None
        if len(year.text) not in (2, 4):
            raise ValueError("calendar year must have either 4 or 2 digits")
        return year


class TimeZone(_Token):
    """A time-zone designation as written in text."""

    is_ut: Annotated[
        bool,
        Field(description="Whether the designation represents UT or UTC."),
    ]


class ClockTime(_Model):
    """A time of day."""

    kind: Literal["time"]
    hour: Annotated[
        UnsignedIntegerToken,
        Field(description="Clock hour from 0 through 23."),
    ]
    minute: Annotated[
        UnsignedIntegerToken,
        Field(description="Clock minute from 0 through 59."),
    ]
    second: Annotated[
        UnsignedNumericToken | None,
        Field(description="Clock second from 0 inclusive to 60 exclusive; null when omitted."),
    ]
    tz: TimeZone | None

    @field_validator("hour")
    @classmethod
    def validate_hour(cls, hour: UnsignedIntegerToken) -> UnsignedIntegerToken:
        if not 0 <= int(hour.text) < 24:
            raise ValueError("clock hour must be between 0 and 23")
        return hour

    @field_validator("minute")
    @classmethod
    def validate_minute(cls, minute: UnsignedIntegerToken) -> UnsignedIntegerToken:
        if not 0 <= int(minute.text) < 60:
            raise ValueError("clock minute must be between 0 and 59")
        return minute

    @field_validator("second")
    @classmethod
    def validate_second(cls, second: UnsignedNumericToken | None) -> UnsignedNumericToken | None:
        if second is None:
            return None
        if not 0 <= Decimal(second.text) < 60:
            raise ValueError("clock second must be greater than or equal to 0 and less than 60")
        return second


class CalendarDatetime(_Model):
    """A calendar date and clock time."""

    kind: Literal["datetime"]
    date: CalendarDate
    clock: ClockTime


class MJD(_Model):
    """An instant expressed as a Modified Julian Date."""

    kind: Literal["mjd"]
    value: UnsignedNumericToken


class SecondsOfDay(_Model):
    """An instant expressed as seconds since midnight."""

    kind: Literal["seconds_of_day"]
    value: Annotated[
        UnsignedNumericToken,
        Field(description="Seconds since midnight, greater than or equal to 0 and less than 86400."),
    ]
    date: CalendarDate | None
    tz: TimeZone | None

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: UnsignedNumericToken) -> UnsignedNumericToken:
        if not 0 <= Decimal(value.text) < 86400:
            raise ValueError("seconds of day must be greater than or equal to 0 and less than 86400")
        return value


class RelativeTimeOffset(_Model):
    """A relative time; absent offset components denote the reference itself."""

    kind: Literal["relative"]
    offset: UnsignedNumericToken | None
    offset_unit: UnitTime | None
    direction: Annotated[
        Literal["before", "after"] | None,
        Field(description="Whether the offset is before or after the reference."),
    ]

    t0: CalendarDatetime | MJD | SecondsOfDay | ClockTime | None = None

    @model_validator(mode="after")
    def validate_offset(self):
        components = (self.offset, self.offset_unit, self.direction)
        if any(value is None for value in components) and not all(value is None for value in components):
            raise ValueError("Offset, unit, and direction must be all present or all null")
        return self


# fmt: off
type TimeRepresentation = (
    MJD
    | CalendarDatetime
    | SecondsOfDay
    | CalendarDate
    | ClockTime
    | RelativeTimeOffset
)
# fmt: on


class TimeInterval(_Model):
    """The time interval associated with a flux or fluence measurement."""

    start: TimeRepresentation | None
    end: TimeRepresentation | None
    duration: UnsignedNumericToken | None
    duration_unit: UnitTime | None

    @model_validator(mode="after")
    def validate_components(self):
        _validate_optional_quantity(self.duration, self.duration_unit, "duration")
        if self.start is None and self.end is None and self.duration is None:
            raise ValueError("integration interval cannot be empty")
        if (self.start is not None) and (self.end is None and self.duration is None):
            raise ValueError("start requires an end or duration")
        if (self.end is not None) and (self.start is None and self.duration is None):
            raise ValueError("end requires a start or duration")
        return self


class Percent(_Model):
    """An explicitly stated percentage."""

    kind: Literal["percent"]
    value: Annotated[
        UnsignedNumericToken,
        Field(description="A percentage greater than 0 and at most 100."),
    ]

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: UnsignedNumericToken) -> UnsignedNumericToken:
        if not 0 < Decimal(value.text) <= 100:
            raise ValueError("percentage must be greater than 0 and at most 100")
        return value


type SigmaValue = UnsignedNumericToken | Literal["one", "two", "three", "four", "five"]


class SigmaLevel(_Model):
    """An explicitly stated sigma level or lower bound on that level."""

    kind: Literal["sigma"]
    value: Annotated[
        SigmaValue,
        Field(
            description=(
                "A positive sigma level or the stated lower bound on that level. "
                "Represented by an unsigned numeric token or a lowercase spelled-out "
                "number (e.g. 'three')."
            )
        ),
    ]

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: SigmaValue) -> SigmaValue:
        if isinstance(value, UnsignedNumericToken) and Decimal(value.text) <= 0:
            raise ValueError("sigma level must be greater than 0")
        return value


type ConfidenceLevel = (
    Annotated[
        Percent,
        Field(description="A confidence or containment percentage level."),
    ]
    | SigmaLevel
)


class DecimalCoordinatePair(_Model):
    """Right ascension and declination coordinates expressed in decimal degree
    notation."""

    notation: Literal["decimal"]
    ra: Annotated[
        NumericToken,
        Field(description="Right ascension in degrees from 0 inclusive to 360 exclusive."),
    ]
    dec: Annotated[
        NumericToken,
        Field(description="Declination in degrees from -90 through 90."),
    ]

    @field_validator("ra")
    @classmethod
    def validate_ra(cls, ra: NumericToken) -> NumericToken:
        if not 0 <= Decimal(ra.text) < 360:
            raise ValueError("right ascension must be greater than or equal to 0 and less than 360")
        return ra

    @field_validator("dec")
    @classmethod
    def validate_dec(cls, dec: NumericToken) -> NumericToken:
        if not -90 <= Decimal(dec.text) <= 90:
            raise ValueError("declination must be between -90 and 90")
        return dec


class SexagesimalCoordinatePair(_Model):
    """Right ascension and declination coordinates in sexagesimal notation."""

    notation: Literal["sexagesimal"]
    ra_hour: Annotated[
        UnsignedIntegerToken,
        Field(description="Right ascension hour from 0 through 23."),
    ]
    ra_minute: Annotated[
        UnsignedNumericToken,
        Field(description="Right ascension minute greater than or equal to 0 and less than 60."),
    ]
    ra_second: Annotated[
        UnsignedNumericToken | None,
        Field(description="Right ascension second from 0 inclusive to 60 exclusive; null when omitted."),
    ]
    dec_degree: Annotated[
        IntegerToken,
        Field(description="Signed declination degree from -90 through 90."),
    ]
    dec_arcminute: Annotated[
        UnsignedNumericToken,
        Field(description="Declination arcminute greater than or equal to 0 and less than 60."),
    ]
    dec_arcsecond: Annotated[
        UnsignedNumericToken | None,
        Field(description="Declination arcsecond from 0 inclusive to 60 exclusive; null when omitted."),
    ]

    @field_validator("ra_hour")
    @classmethod
    def validate_ra_hour(cls, hour: UnsignedIntegerToken) -> UnsignedIntegerToken:
        if not 0 <= int(hour.text) < 24:
            raise ValueError("right ascension hour must be between 0 and 23")
        return hour

    @field_validator("ra_minute", "dec_arcminute")
    @classmethod
    def validate_minute(cls, minute: UnsignedNumericToken) -> UnsignedNumericToken:
        if not 0 <= Decimal(minute.text) < 60:
            raise ValueError("sexagesimal minute must be greater than or equal to 0 and less than 60")
        return minute

    @field_validator("ra_second", "dec_arcsecond")
    @classmethod
    def validate_second(cls, second: UnsignedNumericToken | None) -> UnsignedNumericToken | None:
        if second is not None and not 0 <= Decimal(second.text) < 60:
            raise ValueError("sexagesimal second must be greater than or equal to 0 and less than 60")
        return second

    @field_validator("dec_degree")
    @classmethod
    def validate_dec_degree(cls, degree: IntegerToken) -> IntegerToken:
        if not -90 <= int(degree.text) <= 90:
            raise ValueError("declination degree must be between -90 and 90")
        return degree

    @model_validator(mode="after")
    def validate_component_precision(self):
        if self.ra_second is not None and Decimal(self.ra_minute.text) % 1:
            raise ValueError("right ascension minute must be integral when seconds are present")
        if self.dec_arcsecond is not None and Decimal(self.dec_arcminute.text) % 1:
            raise ValueError("declination arcminute must be integral when arcseconds are present")
        return self

    @model_validator(mode="after")
    def validate_declination_pole(self):
        arcsecond = Decimal(self.dec_arcsecond.text) if self.dec_arcsecond is not None else Decimal(0)
        if abs(int(self.dec_degree.text)) == 90 and (Decimal(self.dec_arcminute.text) != 0 or arcsecond != 0):
            raise ValueError("declination at 90 degrees cannot have nonzero arcminutes or arcseconds")
        return self


type CoordinatePair = DecimalCoordinatePair | SexagesimalCoordinatePair


class SkyPosition(_Model):
    """All written representations of one equatorial position."""

    representations: Annotated[
        list[CoordinatePair],
        Field(
            min_length=1,
            description="Equivalent representations of the same sky coordinate.",
        ),
    ]


class CoordinateAxisError(_Model):
    """An error associated to an astronomical coordinate."""

    unit: UnitAngle
    uncertainty: Uncertainty


type LocalizationErrorRole = Annotated[
    Literal["statistical", "systematic", "combined"] | None,
    Field(
        description=(
            "Whether the text describes the uncertainty as statistical, systematic, "
            "or including both ('combined'). Null if unstated."
        )
    ),
]
type LocalizationConfidenceLevel = Annotated[
    ConfidenceLevel | None,
    Field(description=("The confidence or containment level associated with the region.")),
]


class RotationAngle(_Model):
    """A rotation relative to the north expressed in decimal degree notation."""

    angle: NumericToken
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise", "clockwise"]


class LocalizationPoint(_Model):
    """A single sky coordinate."""

    kind: Literal["point"]
    position: SkyPosition


class LocalizationCircle(_Model):
    """A circular region centered on a sky position."""

    kind: Literal["circle"]
    position: SkyPosition
    radius: UnsignedNumericToken
    radius_unit: UnitAngularDistance
    level: LocalizationConfidenceLevel
    error_role: LocalizationErrorRole


class CircleWithRadialSystematic(LocalizationCircle):
    """A circular region with a separate radial systematic uncertainty.

    This format is commonly used by BALROG.
    """

    kind: Literal["circle-with-radial-systematic"]
    error_role: Literal["statistical"]
    systematic_error: Annotated[
        UnsignedNumericToken,
        Field(description="The additional radial systematic uncertainty."),
    ]
    systematic_unit: UnitAngularDistance


class SystematicMixtureComponent(_Model):
    """One Gaussian component of a systematic-error mixture."""

    systematic_error: Annotated[
        UnsignedNumericToken,
        Field(description="The component's radial systematic uncertainty."),
    ]
    weight: Annotated[
        Percent,
        Field(description="The mixture component's percentage weight."),
    ]
    systematic_unit: UnitAngularDistance


class CircleWithSystematicMixture(LocalizationCircle):
    """A circular region with systematics represented by a Gaussian mixture.

    This format is sometimes used by Fermi-GBM.
    """

    kind: Literal["circle-with-systematic-mixture"]
    error_role: Literal["statistical"]
    systematics: Annotated[
        list[SystematicMixtureComponent],
        Field(
            min_length=2,
            description="The Gaussian components of the systematic-error mixture.",
        ),
    ]


class LocalizationRectangle(_Model):
    """A rectangular region with separate coordinate-axis errors."""

    kind: Literal["rectangle"]
    position: SkyPosition
    ra_error: CoordinateAxisError
    dec_error: CoordinateAxisError
    error_role: LocalizationErrorRole
    level: LocalizationConfidenceLevel


class LocalizationEllipse(_Model):
    """An elliptical region centered on a sky position."""

    kind: Literal["ellipse"]
    position: SkyPosition
    semi_major: Annotated[
        UnsignedNumericToken,
        Field(description="A semi-major axis greater than 0."),
    ]
    semi_major_unit: UnitAngularDistance
    semi_minor: Annotated[
        UnsignedNumericToken,
        Field(description="A semi-minor axis greater than 0."),
    ]
    semi_minor_unit: UnitAngularDistance
    rotation: Annotated[
        RotationAngle | None,
        Field(description="The orientation of the semi-major axis."),
    ]
    error_role: LocalizationErrorRole
    level: LocalizationConfidenceLevel

    @field_validator("semi_major", "semi_minor")
    @classmethod
    def validate_axis(cls, axis: UnsignedNumericToken) -> UnsignedNumericToken:
        if Decimal(axis.text) <= 0:
            raise ValueError("ellipse axes must be greater than 0")
        return axis


class EllipseWithRadialSystematic(LocalizationEllipse):
    """An elliptical region with a separate radial systematic uncertainty.

    This format is commonly used by MAXI.
    """

    kind: Literal["ellipse-with-radial-systematic"]
    error_role: Literal["statistical"]
    systematic_error: Annotated[
        UnsignedNumericToken,
        Field(description="The additional radial systematic uncertainty."),
    ]
    systematic_unit: UnitAngularDistance
    systematic_level: LocalizationConfidenceLevel


class LocalizationPolygon(_Model):
    """A polygonal region defined by sky-position vertices or corners."""

    kind: Literal["polygon"]
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    center: Annotated[
        SkyPosition | None,
        Field(description="An explicitly stated center of the region."),
    ]
    level: LocalizationConfidenceLevel


class LocalizationAnnulus(_Model):
    """An annular region centered on a sky position."""

    kind: Literal["annulus"]
    center: SkyPosition
    radius: Annotated[
        UnsignedNumericToken,
        Field(description="The angular radius of the annulus centerline."),
    ]
    radius_unit: UnitAngularDistance
    radius_uncertainty: Annotated[
        Uncertainty,
        Field(description="The uncertainty defining the inner and outer boundaries."),
    ]
    level: LocalizationConfidenceLevel


type LocalizationRepresentation = (
    LocalizationPoint
    | LocalizationCircle
    | LocalizationRectangle
    | LocalizationEllipse
    | LocalizationPolygon
    | LocalizationAnnulus
    | CircleWithSystematicMixture
    | CircleWithRadialSystematic
    | EllipseWithRadialSystematic
)


class _Quantity(_Model):
    """An original scientific result with instrument tags."""

    instruments: Annotated[
        list[Instrument],
        Field(
            description=(
                "The instruments responsible for this measurement that appear in "
                "the supported instrument list. Empty when none can be identified "
                "or matched."
            )
        ),
    ]

    @model_validator(mode="after")
    def validate_not_duplicated_instruments(self):
        if len(set(self.instruments)) != len(self.instruments):
            raise ValueError("quantity contains duplicated instruments.")
        return self


class Localization(_Quantity):
    """A reported sky coordinate or region."""

    type: Literal["localization"] = "localization"
    value: LocalizationRepresentation


class DetectionTime(_Quantity):
    """A reported time at which an instrument independently triggered on or detected
    an astrophysical event."""

    type: Literal["detection_time"] = "detection_time"
    value: Annotated[
        CalendarDatetime | ClockTime | MJD | SecondsOfDay,
        Field(
            description=(
                "The event detection date and time or, if date is not stated in text, "
                "the time when the event was detected."
            ),
        ),
    ]


class Duration(_Quantity):
    """The reported T90 or T50 duration of an event."""

    type: Literal["duration"] = "duration"
    value: UnsignedNumericToken
    unit: UnitTime
    uncertainty: Uncertainty | None
    definition: Annotated[
        Literal["t90", "t50"],
        Field(description="The duration definition stated in text."),
    ]
    energy_band: Annotated[
        EnergyBand | None,
        Field(description="The energy band in which the duration was measured."),
    ]
    confidence_level: Annotated[
        ConfidenceLevel | None,
        Field(description=("The confidence level associated with the duration or its uncertainty.")),
    ]


class PhotometricSystem(_Model):
    """The photometric system of a magnitude."""

    kind: Annotated[
        Literal["ab", "vega"],
        Field(description="The stated photometric band system."),
    ]


class ApparentMagnitude(_Quantity):
    """A reported apparent magnitude or an upper limit for a non-detection."""

    type: Literal["magnitude"] = "magnitude"
    value: NumericToken
    uncertainty: Uncertainty | None
    kind: Annotated[
        Literal["measure", "upper_limit"],
        Field(
            description=(
                "Whether the value is reported as a magnitude measurement or as an "
                "upper limit quantifying the depth of a non-detection."
            )
        ),
    ]
    band: Annotated[
        str | None,
        Field(description=("The photometric band designation stated in the source.")),
    ]
    system: Annotated[
        PhotometricSystem | None,
        Field(
            description=(
                "The reported photometric magnitude system: Vega, AB, or an "
                "equivalent of either. Null when unstated or outside these systems."
            )
        ),
    ]
    # fmt: off
    time: Annotated[
        TimeRepresentation | None,
        Field(
            description=(
                "The observation time associated with the apparent magnitude, "
                "expressed as an absolute time or relative to a reference such as "
                "the burst trigger. Null when no supported observation time can "
                "be associated with this measurement."
            )
        ),
    ]
    # fmt: on
    time_role: Annotated[
        Literal["start", "midpoint"] | None,
        Field(
            description=(
                "Whether the reported time marks the start or midpoint of the "
                "observation. Not set if time or role is not stated."
            )
        ),
    ]
    confidence_level: Annotated[
        ConfidenceLevel | None,
        Field(description=("The confidence level associated with the measurement or magnitude limit.")),
    ]

    @model_validator(mode="after")
    def validate_time_role(self):
        if self.time_role is not None and self.time is None:
            raise ValueError("time role requires a point-like time")
        return self


class Redshift(_Quantity):
    """A reported redshift estimate."""

    type: Literal["redshift"] = "redshift"
    value: UnsignedNumericToken
    uncertainty: Uncertainty | None
    method: Annotated[
        Literal["spectroscopic", "photometric"] | None,
        Field(
            description=(
                "Describes the method used to estimate the redshift. `spectroscopic` if "
                "redshift was inferred directly from spectral features, `photometric` if "
                "the redshift was obtained by photometric analysis. Unset if "
                "the estimate method can not be determined unambiguously or is unstated."
            )
        ),
    ]


class Frequency(_Model):
    """An observing frequency as written in the source."""

    value: UnsignedNumericToken
    unit: UnitFrequency


class FrequencyRange(_Model):
    """The reported lower and upper observing frequencies."""

    start: Frequency
    end: Frequency

    @model_validator(mode="after")
    def validate_boundaries(self):
        start = frequency_to_ghz(Decimal(self.start.value.text), self.start.unit)
        end = frequency_to_ghz(Decimal(self.end.value.text), self.end.unit)
        if start > end:
            raise ValueError("Frequency range start must not exceed end.")
        return self


class ImageRMS(_Model):
    """Image noise, independent of the source measurement uncertainty."""

    value: UnsignedNumericToken
    unit: UnitRadioFlux


class RadioFlux(_Quantity):
    """A radio or millimeter flux density measurement or upper limit."""

    type: Literal["radio_flux"] = "radio_flux"
    value: UnsignedNumericToken
    unit: UnitRadioFlux
    uncertainty: Uncertainty | None
    scale: Annotated[
        IntegerToken | None,
        Field(description="Written power-of-ten exponent shared by value and uncertainty."),
    ]
    kind: Literal["measure", "upper_limit"]
    measurement: Annotated[
        Literal["peak", "integrated"] | None,
        Field(description="The stated spatial measurement: image peak or integrated source flux density."),
    ]
    frequency: Frequency | FrequencyRange | None
    rms: ImageRMS | None
    time: TimeRepresentation | None
    time_role: Literal["start", "midpoint"] | None
    confidence_level: ConfidenceLevel | None

    @model_validator(mode="after")
    def validate_scale(self):
        _validate_shared_scale(self.value, self.uncertainty, self.scale)
        return self

    @model_validator(mode="after")
    def validate_time_role(self):
        if self.time_role is not None and self.time is None:
            raise ValueError("time role requires a point-like time")
        return self


class HEFlux(_Quantity):
    """A reported photon or energy flux, in X-ray or gamma-ray."""

    type: Literal["he_flux"] = "he_flux"
    kind: Annotated[
        Literal["ordinary", "upper_limit", "peak", "average"],
        Field(
            description=(
                "`upper_limit` identifies a value the source calls an upper limit, "
                "`peak` identifies a peak or maximum value, `average` identifies a "
                "value the source calls average, and `ordinary` identifies a value "
                "with none of those roles. A stated integration is independent of "
                "the non-peak kinds."
            )
        ),
    ]
    value: UnsignedNumericToken
    unit: UnitFlux
    uncertainty: Uncertainty | None
    scale: Annotated[
        IntegerToken | None,
        Field(
            description=(
                "The written power-of-ten exponent multiplying the value and any "
                "uncertainty. Null when the exponent is included in the numeric "
                "token or no exponent is reported."
            )
        ),
    ]
    absorption: Annotated[
        Literal["absorbed", "unabsorbed"] | None,
        Field(description=("The stated absorption treatment, or null when it is not stated.")),
    ]
    energy_band: Annotated[
        EnergyBand | None,
        Field(
            description=(
                "A bounded or one-sided energy band. A lone start is a lower "
                "threshold; a lone end is an upper threshold. Null when no energy "
                "band can be associated with this measurement."
            )
        ),
    ]
    integration_window: Annotated[
        TimeInterval | None,
        Field(
            description=(
                "The time interval associated with the flux measurement. Null when no "
                "supported observation time interval can be associated with this "
                "measurement."
            )
        ),
    ]
    confidence_level: Annotated[
        ConfidenceLevel | None,
        Field(
            description=(
                "The confidence level associated with the reported uncertainty or "
                "upper limit, or the detection significance associated with the "
                "measurement. Null when none is stated."
            )
        ),
    ]

    @model_validator(mode="after")
    def validate_scale(self):
        _validate_shared_scale(self.value, self.uncertainty, self.scale)
        return self


class HEFluence(_Quantity):
    """An X-ray or gamma-ray fluence measurement expressed in erg/cm2 units."""

    type: Literal["he_fluence"] = "he_fluence"
    value: UnsignedNumericToken
    uncertainty: Uncertainty | None
    scale: Annotated[
        IntegerToken | None,
        Field(
            description=(
                "The written power-of-ten exponent multiplying the value and any "
                "uncertainty. Null when the exponent is included in the numeric "
                "token or no exponent is reported."
            )
        ),
    ]
    energy_band: Annotated[
        EnergyBand | None,
        Field(
            description=(
                "A bounded or one-sided energy band. A lone start is a lower "
                "threshold; a lone end is an upper threshold. Null when no energy "
                "band can be associated with this measurement."
            )
        ),
    ]
    integration_window: Annotated[
        TimeInterval | None,
        Field(
            description=(
                "The time interval associated with the fluence measurement. Null when "
                "no supported observation time interval can be associated with this "
                "measurement."
            )
        ),
    ]
    confidence_level: Annotated[
        ConfidenceLevel | None,
        Field(
            description=(
                "The confidence level associated with the reported uncertainty or "
                "upper limit, or the detection significance associated with the "
                "measurement. Null when none is stated."
            )
        ),
    ]

    @model_validator(mode="after")
    def validate_scale(self):
        _validate_shared_scale(self.value, self.uncertainty, self.scale)
        return self


# fmt: off
type Quantity = (
        Localization
        | DetectionTime
        | Duration
        | ApparentMagnitude
        | Redshift
        | HEFlux
        | HEFluence
        | RadioFlux
)
# fmt: on


def iter_quantity_token(
    value: object,
    parents: tuple[type[BaseModel], ...] = (),
) -> Iterator[tuple[_Token, tuple[type[BaseModel], ...]]]:
    """Yield source tokens with parent model types, outermost first.

    Containers do not contribute parent types. The token's own type is
    excluded from its parents.
    """
    if isinstance(value, _Token):
        yield value, parents
        return

    if isinstance(value, BaseModel):
        parents = (*parents, type(value))
        children = (getattr(value, name) for name in type(value).model_fields)
    elif isinstance(value, (list, tuple)):
        children = value
    elif isinstance(value, dict):
        children = value.values()
    else:
        return

    for child in children:
        yield from iter_quantity_token(child, parents)


def quantity_source_ids(quantity: Quantity) -> frozenset[int]:
    """Return the source segment IDs referenced by QUANTITY's tokens."""
    return frozenset(token.segment_id for token, _ in iter_quantity_token(quantity))
