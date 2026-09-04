"""Schemas for reports extracted from GCN circulars.

Numeric tokens retain their written spelling. Normalized categorical and boolean
fields are extractor interpretations. Validators enforce local syntax and ranges;
they do not verify normalized interpretations against the source text.
"""

from decimal import Decimal
from enum import IntEnum
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import model_validator
from pydantic import StrictInt


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Anchor(_Model):
    """Supporting segment IDs for a report."""

    ids: Annotated[
        list[Annotated[StrictInt, Field(ge=0)]],
        Field(
            min_length=1,
            description="Unique supporting segment IDs; order is not significant.",
        ),
    ]

    @field_validator("ids")
    @classmethod
    def validate_ids(cls, ids: list[int]) -> list[int]:
        if len(ids) != len(set(ids)):
            raise ValueError("anchor IDs must be unique")
        return sorted(ids)


_INTEGER = r"\d+"
_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"


class IntegerToken(_Model):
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


class NumericToken(_Model):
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


class UnitTime(StrEnum):
    MILLISECOND = "millisecond"
    SECOND = "second"
    KILOSECOND = "kilosecond"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class UnitAngle(StrEnum):
    DEGREE = "degree"
    ARCMINUTE = "arcminute"
    ARCSECOND = "arcsecond"
    SEXAGESIMAL_HOUR = "sexagesimal_hour"
    SEXAGESIMAL_MINUTE = "sexagesimal_minute"
    SEXAGESIMAL_SECOND = "sexagesimal_second"


class UnitEnergy(StrEnum):
    KILOELECTRONVOLT = "kiloelectronvolt"
    MEGAELECTRONVOLT = "megaelectronvolt"
    GIGAELECTRONVOLT = "gigaelectronvolt"
    TERAELECTRONVOLT = "teraelectronvolt"


class UnitFlux(StrEnum):
    PH_CM2_S = "ph/cm2/s"
    ERG_CM2_S = "erg/cm2/s"
    MILLICRAB = "millicrab"


# fmt: off
UnitAngularDistance = (
    Literal[UnitAngle.DEGREE]
    | Literal[UnitAngle.ARCSECOND]
    | Literal[UnitAngle.ARCMINUTE]
)
# fmt: on


class Instrument(StrEnum):
    """An observing instrument represented in multiple benchmark Circulars."""

    # Space observatories
    ASTROSAT = "ASTROSAT"
    EINSTEIN_PROBE_FXT = "EINSTEIN_PROBE_FXT"
    EINSTEIN_PROBE_WXT = "EINSTEIN_PROBE_WXT"
    FERMI_GBM = "FERMI_GBM"
    FERMI_LAT = "FERMI_LAT"
    GECAMB = "GECAM-B"
    GRID = "GRID"
    INSIGHT_HXMT = "INSIGHT_HXMT"
    CALET = "CALET"
    GLOWBUG = "GLOWBUG"
    TERI = "TERI"
    MARS_ODYSSEY = "MARS_ODYSSEY"
    MAXI = "MAXI"
    NUSTAR = "NuSTAR"
    SVOM_ECLAIRs = "SVOM_ECLAIRs"
    SVOM_GRM = "SVOM_GRM"
    SVOM_MXT = "SVOM_MXT"
    SVOM_VT = "SVOM_VT"
    SWIFT_BAT = "SWIFT_BAT"
    WIND_KONUS = "WIND_KONUS"
    IPN = "INTERPLANETARY_NETWORK"

    # Telescopes
    TELESCOPE_ATLAS = "TELESCOPE_ATLAS"
    TELESCOPE_AZT_33IK = "TELESCOPE_AZT_33IK"
    TELESCOPE_COLIBRI = "TELESCOPE_COLIBRI"
    TELESCOPE_DFOT = "TELESCOPE_DFOT"
    TELESCOPE_VLT = "TELESCOPE_VLT"
    TELESCOPE_FTW = "TELESCOPE_FTW"
    TELESCOPE_GEMINI_SOUTH = "TELESCOPE_GEMINI_SOUTH"
    TELESCOPE_GTC = "TELESCOPE_GTC"
    TELESCOPE_GOTO = "TELESCOPE_GOTO"
    TELESCOPE_GROWTH_INDIA = "TELESCOPE_GROWTH_INDIA"
    TELESCOPE_VLA = "TELESCOPE_VLA"
    TELESCOPE_KAIT = "TELESCOPE_KAIT"
    TELESCOPE_LAST = "TELESCOPE_LAST"
    TELESCOPE_LAS_CUMBRES = "TELESCOPE_LAS_CUMBRES"
    TELESCOPE_LIVERPOOL = "TELESCOPE_LIVERPOOL"
    TELESCOPE_LOT = "TELESCOPE_LOT"
    TELESCOPE_MASTER = "TELESCOPE_MASTER"
    TELESCOPE_NOT = "TELESCOPE_NOT"
    TELESCOPE_OHP_T193 = "TELESCOPE_OHP_T193"
    TELESCOPE_PALOMAR_WINTER = "TELESCOPE_PALOMAR_WINTER"
    TELESCOPE_PALOMAR_60_INCH = "TELESCOPE_PALOMAR_60_INCH"
    TELESCOPE_SAMUEL_OSCHIN = "TELESCOPE_SAMUEL_OSCHIN"
    TELESCOPE_SEISI_SLT = "TELESCOPE_SEISI_SLT"
    TELESCOPE_SOAR = "TELESCOPE_SOAR"
    TELESCOPE_ZEISS_1000 = "TELESCOPE_ZEISS_1000"

    # Other facilities
    ICECUBE = "ICECUBE"
    LVK = "LIGO_VIRGO_KAGRA"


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


Uncertainty = SymmetricUncertainty | AsymmetricUncertainty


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


class MonthToken(_Model):
    """A calendar month as written in text and normalized to its number."""

    text: str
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


class TimeZone(_Model):
    """A time-zone designation as written in text."""

    text: str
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
        UnsignedNumericToken,
        Field(description="Clock second greater than or equal to 0 and less than 60."),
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
    def validate_second(cls, second: UnsignedNumericToken) -> UnsignedNumericToken:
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
    """An offset from a reference time identified by the report anchor."""

    kind: Literal["relative"]
    offset: UnsignedNumericToken
    offset_unit: UnitTime
    direction: Annotated[
        Literal["before", "after"],
        Field(description="Whether the offset is before or after the reference."),
    ]


# fmt: off
TimeRepresentation = (
    MJD
    | CalendarDatetime
    | SecondsOfDay
    | CalendarDate
    | ClockTime
    | RelativeTimeOffset
)
# fmt: on


class TimeInterval(_Model):
    """An explicitly reported integration interval."""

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


class SigmaLevel(_Model):
    """An explicitly stated sigma level."""

    kind: Literal["sigma"]
    value: Annotated[
        UnsignedNumericToken,
        Field(description="A sigma level greater than 0."),
    ]

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: UnsignedNumericToken) -> UnsignedNumericToken:
        if Decimal(value.text) <= 0:
            raise ValueError("sigma level must be greater than 0")
        return value


StatisticalUncertaintyLevel = (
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
    dec_sign: Annotated[
        Literal["+", "-"] | None,
        Field(description="The explicitly written declination sign; null when absent."),
    ]
    dec_degree: Annotated[
        UnsignedIntegerToken,
        Field(description="Absolute declination degree from 0 through 90."),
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
    def validate_dec_degree(cls, degree: UnsignedIntegerToken) -> UnsignedIntegerToken:
        if not 0 <= int(degree.text) <= 90:
            raise ValueError("declination degree must be between 0 and 90")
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
        if int(self.dec_degree.text) == 90 and (Decimal(self.dec_arcminute.text) != 0 or arcsecond != 0):
            raise ValueError("declination at 90 degrees cannot have nonzero arcminutes or arcseconds")
        return self


CoordinatePair = DecimalCoordinatePair | SexagesimalCoordinatePair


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


LocalizationErrorRole = Annotated[
    Literal["statistical", "systematic", "combined"] | None,
    Field(
        description=("Whether the region includes statistical error, systematic error, or both. Not set if unstated.")
    ),
]
LocalizationStatisticalLevel = Annotated[
    StatisticalUncertaintyLevel | None,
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
    level: LocalizationStatisticalLevel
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
    level: LocalizationStatisticalLevel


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
    level: LocalizationStatisticalLevel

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
    systematic_level: LocalizationStatisticalLevel


class LocalizationPolygon(_Model):
    """A polygonal region defined by sky-position vertices or corners."""

    kind: Literal["polygon"]
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    center: Annotated[
        SkyPosition | None,
        Field(description="An explicitly stated center of the region."),
    ]
    level: LocalizationStatisticalLevel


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
        Uncertainty | None,
        Field(description="The uncertainty defining the inner and outer boundaries."),
    ]
    level: LocalizationStatisticalLevel


LocalizationRepresentation = (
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


class _Report(_Model):
    """An original scientific result, with instrument tags and anchors."""

    instruments: Annotated[
        list[Instrument],
        Field(description=("A list of instruments whose data were used for this report, " "from a curated list.")),
    ]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_not_duplicated_instruments(self):
        if len(set(self.instruments)) != len(self.instruments):
            raise ValueError("report contains duplicated instruments.")
        return self


class Localization(_Report):
    """A reported sky coordinate or region."""

    type: Literal["localization"] = "localization"
    value: LocalizationRepresentation


class DetectionTime(_Report):
    """A reported time at which an instrument independently triggered on or detected
    an astrophysical event."""

    type: Literal["detection_time"] = "detection_time"
    value: Annotated[
        CalendarDatetime | MJD | ClockTime | SecondsOfDay,
        Field(
            description=(
                "The event detection date and time or, if date is not stated in text, "
                "the time when the event was detected."
            ),
        ),
    ]


class Duration(_Report):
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
    statistical_level: Annotated[
        StatisticalUncertaintyLevel | None,
        Field(description=("The statistical level associated with the duration or its uncertainty.")),
    ]


class PhotometricSystem(_Model):
    """The photometric system of a magnitude."""

    kind: Annotated[
        Literal["ab", "vega"],
        Field(description="The stated system. AB-equivalent magnitudes use `ab`."),
    ]


class ApparentMagnitude(_Report):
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
        Field(description="The photometric band label as written in text."),
    ]
    system: PhotometricSystem | None
    # fmt: off
    time: Annotated[
        TimeRepresentation | None,
        Field(
            description=(
                "A time indicating when the value was measured. It may be given as an "
                "MJD, an ISO-like date and time, a clock time, a seconds-of-day "
                "value, or,  a time relative to a reference like trigger time."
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
    statistical_level: Annotated[
        StatisticalUncertaintyLevel | None,
        Field(description=("The statistical level associated with the measurement or magnitude limit.")),
    ]

    @model_validator(mode="after")
    def validate_time_role(self):
        if self.time_role is not None and self.time is None:
            raise ValueError("time role requires a point-like time")
        return self


class Redshift(_Report):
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


class Flux(_Report):
    """A reported photon or energy flux, in X-ray or gamma-ray."""

    type: Literal["flux"] = "flux"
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
        Field(description=("A written x10^n scale shared by the value and uncertainty; null for inline e notation.")),
    ]
    absorption: Annotated[
        Literal["absorbed", "unabsorbed"] | None,
        Field(description=("The stated absorption treatment, or null when it is not stated.")),
    ]
    energy_band: Annotated[
        EnergyBand | None,
        Field(
            description=(
                "A bounded or one-sided energy band. A lone start "
                "is a lower threshold; a lone end is an upper threshold."
            )
        ),
    ]
    integration_window: Annotated[
        TimeInterval | None,
        Field(description="A time interval over which the flux was computed."),
    ]
    statistical_level: StatisticalUncertaintyLevel | None


class Fluence(_Report):
    """An X-ray or gamma-ray fluence measurement expressed in erg/cm2 units."""

    type: Literal["fluence"] = "fluence"
    value: UnsignedNumericToken
    uncertainty: Uncertainty | None
    scale: Annotated[
        IntegerToken | None,
        Field(
            description="A written x10^n scale shared by the value and uncertainty; "
            "null for inline scientific notation."
        ),
    ]
    component: Annotated[
        Literal["pulse", "extended_emission"] | None,
        Field(
            description=(
                "The stated pulse or extended-emission component; null for a "
                "whole-event fluence or when the source does not identify one."
            )
        ),
    ]
    energy_band: Annotated[
        EnergyBand | None,
        Field(
            description="A bounded or one-sided energy band. A lone start "
            "is a lower threshold; a lone end is an upper threshold."
        ),
    ]
    statistical_level: StatisticalUncertaintyLevel | None


# fmt: off
Report = (
        Localization
        | DetectionTime
        | Duration
        | ApparentMagnitude
        | Redshift
        | Flux
        | Fluence
)
# fmt: on
