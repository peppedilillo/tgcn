from enum import IntEnum
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator
from pydantic import StrictInt

from .format import _format_classification


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Anchor(_Model):
    """Supporting segment IDs for a report."""

    ids: Annotated[list[Annotated[StrictInt, Field(ge=0)]], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_ids(self):
        if len(self.ids) != len(set(self.ids)):
            raise ValueError("anchor IDs must be unique")
        return self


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
    MILLISECONDS = "millisecond"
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


class UnitFluence(StrEnum):
    ERG_CM2 = "erg/cm2"


# fmt: off
type Unit = (
    UnitTime
    | UnitAngle
    | UnitEnergy
    | UnitFlux
    | UnitFluence
    | Literal["magnitude", "dimensionless"]
)

type UnitSecond = Literal[UnitTime.SECOND]
type UnitDegree = Literal[UnitAngle.DEGREE]
type UnitPhotonFlux = Literal[UnitFlux.PH_CM2_S]
type UnitEnergyFlux = Literal[UnitFlux.ERG_CM2_S]
type UnitCrabFlux = Literal[UnitFlux.MILLICRAB]
type UnitMagnitude = Literal["magnitude"]
type UnitDimensionless = Literal["dimensionless"]
type UnitAngularDistance = (
    Literal[UnitAngle.DEGREE]
    | Literal[UnitAngle.ARCSECOND]
    | Literal[UnitAngle.ARCMINUTE]
)
# fmt: on


class ScalarValue[UnitT: Unit](_Model):
    """One numeric token and a unit of measure."""

    value: NumericToken
    unit: UnitT


class UnsignedScalarValue[UnitT: Unit](ScalarValue[UnitT]):
    """A scalar value not allowing sign."""

    value: UnsignedNumericToken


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


class RelationKind(StrEnum):
    """The normalized relation between a value and its reference."""

    EQUAL = "eq"
    APPROXIMATE = "approximate"
    GREATER_THAN = "gt"
    GREATER_THAN_OR_EQUAL = "gte"
    LESS_THAN = "lt"
    LESS_THAN_OR_EQUAL = "lte"


class RelationValue[ScalarT: ScalarValue[Any]](_Model):
    """A source scalar with its relation and optional uncertainty."""

    value: ScalarT
    uncertainty: Uncertainty | None
    relation: RelationKind


class ValueInterval[ScalarT: ScalarValue[Any]](_Model):
    """One or two scalar values forming an interval or range, possibly half-open."""

    start: ScalarT | None
    end: ScalarT | None

    @model_validator(mode="after")
    def validate_range(self):
        if (self.start is None) and (self.end is None):
            raise ValueError("range start and end cannot be both null.")
        return self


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
    """A token representing a month by number or name, as it appears in the source
    text."""

    text: str
    value: Month


class CalendarDate(_Model):
    """A calendar date in year-month-day order, with an optional year."""

    year: UnsignedNumericToken | None
    month: MonthToken
    day: UnsignedNumericToken


class TimeZone(_Model):
    """A time-zone designation as written in the source."""

    text: str
    is_utc: Annotated[bool, Field(description="True when the time-zone designation represents UTC.")]


class ClockTime(_Model):
    """A clock time in hour-minute-second order."""

    hour: UnsignedNumericToken
    minute: UnsignedNumericToken
    second: UnsignedNumericToken
    tz: TimeZone | None


class CalendarDatetime(_Model):
    """A calendar date and a time with optional time zone."""

    kind: Literal["calendar"]
    date: CalendarDate
    clock: ClockTime


class MjdInstant(_Model):
    """A Modified Julian Date."""

    kind: Literal["mjd"]
    value: UnsignedNumericToken


class SecondsOfDayInstant(_Model):
    """A seconds-since-midnight instant with optional date and time zone."""

    kind: Literal["seconds_of_day"]
    value: UnsignedScalarValue[UnitSecond]
    date: CalendarDate | None
    tz: TimeZone | None


class TimeReference(_Model):
    kind: Literal[
        "t0",
        "trigger",
        "detection",
        "discovery",
        "notice",
    ]


class RelativeInstant(_Model):
    """One point in time offset before or after a named reference."""

    kind: Literal["relative"]
    offset: UnsignedScalarValue[UnitTime]
    direction: Annotated[
        Literal["before", "after"],
        Field(description="Whether the instant occurs before or after the reference."),
    ]
    reference: TimeReference


# fmt: off
TimeInstant = (
        CalendarDatetime
        | ClockTime
        | MjdInstant
        | SecondsOfDayInstant
        | RelativeInstant
)
# fmt: on

TimeBoundary = TimeInstant | CalendarDate | TimeReference


class TimeRepresentations(_Model):
    """Equivalent source representations of one semantic time.

    Exact and approximate source forms share this representation because time
    approximation is not retained.
    """

    values: Annotated[list[TimeBoundary], Field(min_length=1)]


class EndpointInterval(_Model):
    """A span with explicitly written start and end times."""

    kind: Literal["endpoint_interval"] = "endpoint_interval"
    start: TimeRepresentations
    end: TimeRepresentations
    duration: Annotated[
        UnsignedScalarValue[UnitTime] | None,
        Field(description=("An explicitly stated duration associated with the endpoints; null " "when absent.")),
    ]


class AnchoredInterval(_Model):
    """A span extending for a duration before or after one anchor time.

    Unlike a relative instant, this represents the full span rather than its
    displaced endpoint.
    """

    kind: Literal["anchored_interval"] = "anchored_interval"
    anchor: TimeRepresentations
    duration: UnsignedScalarValue[UnitTime]
    direction: Annotated[
        Literal["before", "after"],
        Field(description=("`before` makes the anchor the end of the span; `after` makes it " "the start.")),
    ]


TimeSpan = EndpointInterval | AnchoredInterval


class PercentageLevel(_Model):
    """An explicitly stated confidence or containment percentage level."""

    kind: Literal["percent"]
    value: UnsignedNumericToken


class SigmaLevel(_Model):
    """An explicitly stated sigma level."""

    kind: Literal["sigma"]
    value: UnsignedNumericToken


class UnstatedLevel(_Model):
    """A marker for a statement qualifying a statistical dispersion without an
    explicit confidence or percentage level."""

    kind: Literal["unstated"]


StatisticalUncertaintyLevel = PercentageLevel | SigmaLevel | UnstatedLevel


class CoordinateFrame(_Model):
    kind: Literal["j2000"]


class DecimalCoordinatePair(_Model):
    """Right ascension and declination coordinates in decimal notation."""

    notation: Literal["decimal"]
    ra: ScalarValue[UnitDegree]
    dec: ScalarValue[UnitDegree]


class SexagesimalCoordinate(_Model):
    """An astronomical coordinate in sexagesimal notation."""

    sign: Literal["+", "-"] | None
    components: Annotated[list[UnsignedNumericToken], Field(min_length=2)]


class SexagesimalCoordinatePair(_Model):
    """Right ascension and declination coordinates in sexagesimal notation."""

    notation: Literal["sexagesimal"]
    ra: SexagesimalCoordinate
    dec: SexagesimalCoordinate


CoordinatePair = DecimalCoordinatePair | SexagesimalCoordinatePair


class SkyPosition(_Model):
    """All written representations of one equatorial position."""

    representations: Annotated[list[CoordinatePair], Field(min_length=1)]
    frame: CoordinateFrame | None


class CoordinateAxisError(_Model):
    """An error associated to an astronomical coordinate."""

    unit: UnitAngle
    uncertainty: Uncertainty


LocalizationErrorRole = Literal["statistical", "systematic", "combined", "unspecified"]


class RotationAngle(_Model):
    """A rotation relative to the north."""

    angle: ScalarValue[UnitDegree]
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise", "clockwise"]


class LocalizationPoint(_Model):
    kind: Literal["point"]
    position: SkyPosition


class LocalizationCircle(_Model):
    kind: Literal["circle"]
    position: SkyPosition
    radius: RelationValue[UnsignedScalarValue[UnitAngularDistance]]
    level: StatisticalUncertaintyLevel | None
    error_role: LocalizationErrorRole


class LocalizationRectangle(_Model):
    kind: Literal["rectangle"]
    position: SkyPosition
    ra_error: CoordinateAxisError
    dec_error: CoordinateAxisError
    error_role: LocalizationErrorRole
    level: StatisticalUncertaintyLevel | None


class LocalizationEllipse(_Model):
    kind: Literal["ellipse"]
    position: SkyPosition
    semi_major: ScalarValue[UnitAngularDistance]
    semi_minor: ScalarValue[UnitAngularDistance]
    rotation: RotationAngle | None
    error_role: LocalizationErrorRole
    level: StatisticalUncertaintyLevel | None


class LocalizationPolygon(_Model):
    kind: Literal["polygon"]
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    level: StatisticalUncertaintyLevel | None


class LocalizationAnnulus(_Model):
    kind: Literal["annulus"]
    center: SkyPosition
    radius: RelationValue[UnsignedScalarValue[UnitAngularDistance]]
    level: StatisticalUncertaintyLevel | None


LocalizationRepresentation = (
    LocalizationPoint
    | LocalizationCircle
    | LocalizationRectangle
    | LocalizationEllipse
    | LocalizationPolygon
    | LocalizationAnnulus
)


class Localization(_Model):
    type: Literal["localization"] = "localization"
    value: LocalizationRepresentation
    anchor: Anchor


class EventTime(_Model):
    type: Literal["event_time"] = "event_time"
    value: TimeRepresentations
    role: Annotated[
        Literal[
            "trigger",
            "start",
            "peak",
            "pulse",
            "end",
        ],
        Field(
            description=(
                "Specifies the role of the timestamp: `trigger` denotes the trigger or "
                "detection time; `start` the event onset; `peak` the time of maximum "
                "emission; `pulse` the timing of an individual pulse; and `end` the "
                "stated time at which the event ends."
            )
        ),
    ]
    anchor: Anchor


class PhotometricSystem(_Model):
    kind: Literal["ab", "vega", "ab_equivalent"]


class ApparentMagnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: RelationValue[ScalarValue[UnitMagnitude]] | ScalarValue[UnitMagnitude]
    is_upper_limit: bool
    band: str | None
    system: PhotometricSystem | None
    time: TimeRepresentations | TimeSpan | None
    time_role: Literal["start", "midpoint", "median"] | None
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_time_role(self):
        if (self.time_role is not None) and (self.time is None):
            raise ValueError("if time role is set, time must be set too.")
        return self


class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    value: RelationValue[UnsignedScalarValue[UnitDimensionless]] | UnsignedScalarValue[UnitDimensionless]
    method: Literal["spectroscopic", "photometric", "unspecified"]
    certainty: Literal["stated", "tentative", "likely"]
    anchor: Anchor


class EventDuration(_Model):
    """A reported duration of an event or one of its pulses."""

    type: Literal["event_duration"] = "event_duration"
    value: RelationValue[UnsignedScalarValue[UnitTime]] | UnsignedScalarValue[UnitTime] | TimeSpan
    definition: Literal["t90", "t50", "reported"]
    component: Literal["whole_event", "pulse"]
    energy_band: ValueInterval[UnsignedScalarValue[UnitEnergy]] | None
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_component(self):
        if (self.definition != "reported") and (self.component != "whole_event"):
            raise ValueError("T90 and T50 durations must describe the whole event")
        return self


type FluxKind = Literal["energy", "photon", "crab"]


class Flux[UnitT: UnitFlux, KindT: FluxKind](_Model):
    """An ordinary, high-energy flux without a peak timescale or integration window."""

    type: Literal["flux"] = "flux"
    value: RelationValue[UnsignedScalarValue[UnitT]]
    scale: Annotated[
        IntegerToken | None,
        Field(description="A written x10^n scale shared by the value and uncertainty; " "null for inline e notation."),
    ]
    quantity_kind: KindT
    absorption: Annotated[
        Literal["absorbed", "unabsorbed"] | None,
        Field(description="The stated absorption treatment, or null when it is not " "stated."),
    ]
    energy_band: Annotated[
        ValueInterval[UnsignedScalarValue[UnitEnergy]] | None,
        Field(
            description="A bounded or half-open written energy band. A lone start "
            "is a lower threshold; a lone end is an upper threshold."
        ),
    ]
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor


class UpperLimitFlux[UnitT: UnitFlux, KindT: FluxKind](Flux[UnitT, KindT]):
    """An upper limit to high-energy fluxes."""

    type: Literal["upper_limit_flux"] = "upper_limit_flux"


class PeakFlux[UnitT: UnitFlux, KindT: FluxKind](Flux[UnitT, KindT]):
    """A peak or maximum high-energy flux, optionally qualified by a bin timescale."""

    type: Literal["peak_flux"] = "peak_flux"
    peak_timescale: Annotated[
        UnsignedScalarValue[Literal[UnitTime.SECOND] | Literal[UnitTime.MILLISECONDS]] | None,
        Field(
            description=(
                "The duration of the bin defining the peak flux; null when unstated. "
                "Peak start times and endpoint intervals are outside this model."
            )
        ),
    ]


class AverageFlux[UnitT: UnitFlux, KindT: FluxKind](Flux[UnitT, KindT]):
    """An average high-energy flux, optionally qualified by an integration window."""

    type: Literal["average_flux"] = "average_flux"
    integration: Annotated[
        UnsignedScalarValue[UnitTime] | TimeSpan | None,
        Field(description=("The explicit duration or span over which the flux is averaged; null " "" "when unstated.")),
    ]


type UpperLimitFluxReport = (
    UpperLimitFlux[UnitEnergyFlux, Literal["energy"]]
    | UpperLimitFlux[UnitPhotonFlux, Literal["photon"]]
    | UpperLimitFlux[UnitCrabFlux, Literal["crab"]]
)
type FluxReport = (
    Flux[UnitEnergyFlux, Literal["energy"]]
    | Flux[UnitPhotonFlux, Literal["photon"]]
    | Flux[UnitCrabFlux, Literal["crab"]]
)
type PeakFluxReport = (
    PeakFlux[UnitEnergyFlux, Literal["energy"]]
    | PeakFlux[UnitPhotonFlux, Literal["photon"]]
    | PeakFlux[UnitCrabFlux, Literal["crab"]]
)
type AverageFluxReport = (
    AverageFlux[UnitEnergyFlux, Literal["energy"]]
    | AverageFlux[UnitPhotonFlux, Literal["photon"]]
    | AverageFlux[UnitCrabFlux, Literal["crab"]]
)


class Fluence(_Model):
    """An X-ray or gamma-ray fluence measurement."""

    type: Literal["fluence"] = "fluence"
    value: RelationValue[UnsignedScalarValue[UnitFluence]]
    scale: Annotated[
        IntegerToken | None,
        Field(
            description="A written x10^n scale shared by the value and uncertainty; "
            "null for inline scientific notation."
        ),
    ]
    component: Annotated[
        Literal["whole_event", "pulse", "extended_emission"] | None,
        Field(description="The stated event component; null when the source does not " "identify one."),
    ]
    energy_band: Annotated[
        ValueInterval[UnsignedScalarValue[UnitEnergy]] | None,
        Field(
            description="A bounded or half-open written energy band. A lone start "
            "is a lower threshold; a lone end is an upper threshold."
        ),
    ]
    integration: Annotated[
        TimeSpan | UnsignedScalarValue[UnitTime] | None,
        Field(description="The explicitly stated spectral or measurement window."),
    ]
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor


class ClassificationEvent(StrEnum):
    """Class or validity conclusion reported for an event."""

    LONG_GRB = "long_grb"
    SHORT_GRB = "short_grb"
    X_RAY_FLASH = "x_ray_flash"
    X_RAY_TRANSIENT = "x_ray_transient"
    MAGNETAR_X_RAY_BURST = "magnetar_x_ray_burst"
    PARTICLE = "particle"
    STELLAR_FLARE = "stellar_flare"
    SOLAR_FLARE = "solar_flare"
    NEUTRINO = "neutrino"
    ASTROPHYSICAL_NEUTRINO = "astrophysical_neutrino"
    SPURIOUS = "spurious"


class ClassificationSource(StrEnum):
    """Class or validity conclusion reported for a source."""

    AFTERGLOW = "afterglow"
    STAR = "star"
    X_RAY_SOURCE = "x_ray_source"
    SUPERNOVA = "supernova"
    ACTIVE_GALACTIC_NUCLEUS = "active_galactic_nucleus"
    LUMINOUS_FAST_BLUE_OPTICAL_TRANSIENT = "luminous_fast_blue_optical_transient"
    SPURIOUS = "spurious"


class EventClassification(_Model):
    """A normalized class or validity conclusion for an event."""

    type: Literal["classification"] = "classification"
    subject_type: Literal["event"] = "event"
    value: ClassificationEvent
    anchor: Anchor

    def __str__(self) -> str:
        """Return a human-readable event classification."""
        return f"Event classification: {_format_classification(self.value)}"


class SourceClassification(_Model):
    """A normalized class or validity conclusion for a source."""

    type: Literal["classification"] = "classification"
    subject_type: Literal["source"] = "source"
    value: ClassificationSource
    anchor: Anchor

    def __str__(self) -> str:
        """Return a human-readable source classification."""
        return f"Source classification: {_format_classification(self.value)}"


Classification = EventClassification | SourceClassification

# fmt: off
Report = (
    Localization
    | Classification
    | EventTime
    | ApparentMagnitude
    | Redshift
    | EventDuration
    | UpperLimitFluxReport
    | FluxReport
    | PeakFluxReport
    | AverageFluxReport
    | Fluence
)
# fmt: on
