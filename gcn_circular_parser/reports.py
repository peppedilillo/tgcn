from enum import StrEnum
from typing import Annotated, Literal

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


class SourceUnit(_Model):
    """A source unit and its meaning, as it appears in the source text; text is null
    when it is not written."""

    text: str | None
    kind: Literal[
        "degree",
        "arcminute",
        "arcsecond",
        "second_of_time",
        "millisecond",
        "second",
        "kilosecond",
        "minute",
        "hour",
        "day",
        "month",
        "year",
        "magnitude",
        "kiloelectronvolt",
        "megaelectronvolt",
        "energy_flux",
        "photon_flux",
        "energy_fluence",
        "millicrab",
        "dimensionless",
    ]


class TimeUnit(SourceUnit):
    """A source unit that measures elapsed time."""

    kind: Literal[
        "millisecond",
        "second",
        "kilosecond",
        "minute",
        "hour",
        "day",
        "month",
        "year",
    ]


class SecondUnit(TimeUnit):
    """A source unit normalized specifically as seconds."""

    kind: Literal["second"]


class ScalarValue(_Model):
    """One numeric token and an unit of measure."""

    kind: Literal["scalar"] = "scalar"
    value: NumericToken
    unit: SourceUnit


class UnsignedScalarValue(ScalarValue):
    """A scalar not allowing sign."""

    value: UnsignedNumericToken


class TimeDuration(UnsignedScalarValue):
    """A non-negative elapsed time, without an instant or relation."""

    unit: TimeUnit


class SecondsDuration(TimeDuration):
    """A non-negative duration measured in seconds."""

    unit: SecondUnit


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


RelationKind = Annotated[
    Literal["eq", "approximate", "gt", "gte", "lt", "lte"],
    Field(
        description=(
            "The normalized relation between a value and its reference. `eq` "
            "denotes explicit equality or an unqualified exact value; "
            "`approximate` denotes an explicitly approximate value; `gt`, `gte`, "
            "`lt`, and `lte` denote the corresponding inequalities."
        )
    ),
]


class RelationValue(_Model):
    """A source scalar with its relation and optional uncertainty."""

    value: ScalarValue
    uncertainty: Uncertainty | None
    relation: RelationKind


def _relation_scalar(value: RelationValue | ScalarValue) -> ScalarValue:
    """Return the scalar carrying a value's number and unit."""
    if isinstance(value, RelationValue):
        return value.value
    return value


def _require_units(values: list[ScalarValue], allowed: set[str], field: str) -> None:
    """Reject source units that cannot describe FIELD."""
    invalid = {value.unit.kind for value in values} - allowed
    if invalid:
        raise ValueError(f"{field} has invalid units: {', '.join(sorted(invalid))}")


def _require_unit(unit: SourceUnit, allowed: set[str], field: str) -> None:
    """Reject a source unit that cannot describe FIELD."""
    if unit.kind not in allowed:
        raise ValueError(f"{field} has invalid unit: {unit.kind}")


class ValueInterval(_Model):
    """One or two scalar values forming an interval or range, possibly half-open."""

    kind: Literal["range"] = "range"
    start: ScalarValue | None
    end: ScalarValue | None

    @model_validator(mode="after")
    def validate_range(self):
        if (self.start is None) and (self.end is None):
            raise ValueError("range start and end cannot be both null.")
        return self


class MonthToken(_Model):
    """A token representing a month by number or name, as it appears in the source
    text."""

    text: str
    kind: Literal["number", "name"]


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
    value: SecondsDuration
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
    offset: TimeDuration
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
        TimeDuration | None,
        Field(description=("An explicitly stated duration associated with the endpoints; null " "when absent.")),
    ]


class AnchoredInterval(_Model):
    """A span extending for a duration before or after one anchor time.

    Unlike a relative instant, this represents the full span rather than its
    displaced endpoint.
    """

    kind: Literal["anchored_interval"] = "anchored_interval"
    anchor: TimeRepresentations
    duration: TimeDuration
    direction: Annotated[
        Literal["before", "after"],
        Field(description=("`before` makes the anchor the end of the span; `after` makes it " "the start.")),
    ]


TimeSpan = EndpointInterval | AnchoredInterval
IntegrationWindow = TimeDuration | TimeSpan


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

    pass


StatisticalUncertaintyLevel = PercentageLevel | SigmaLevel | UnstatedLevel


class CoordinateFrame(_Model):
    kind: Literal["j2000"]


class DecimalCoordinatePair(_Model):
    """Right ascension and declination coordinates in decimal notation."""

    notation: Literal["decimal"]
    ra: ScalarValue
    dec: ScalarValue

    @model_validator(mode="after")
    def validate_units(self):
        _require_units([self.ra, self.dec], {"degree"}, "decimal coordinates")
        return self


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

    unit: SourceUnit
    uncertainty: Uncertainty


LocalizationErrorRole = Literal["statistical", "systematic", "combined", "unspecified"]


class RotationAngle(_Model):
    """A rotation relative to the north."""

    angle: ScalarValue
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise", "clockwise"]

    @model_validator(mode="after")
    def validate_unit(self):
        _require_units([self.angle], {"degree"}, "position angle")
        return self


class LocalizationPoint(_Model):
    kind: Literal["point"]
    position: SkyPosition


class LocalizationCircle(_Model):
    kind: Literal["circle"]
    position: SkyPosition
    radius: RelationValue
    level: StatisticalUncertaintyLevel | None
    role: LocalizationErrorRole

    @model_validator(mode="after")
    def validate_units(self):
        _require_units(
            [_relation_scalar(self.radius)],
            {"degree", "arcminute", "arcsecond"},
            "circle radius",
        )
        return self


class LocalizationRectangle(_Model):
    kind: Literal["rectangle"]
    position: SkyPosition
    ra_error: CoordinateAxisError
    dec_error: CoordinateAxisError
    error_role: LocalizationErrorRole
    level: StatisticalUncertaintyLevel | None

    @model_validator(mode="after")
    def validate_units(self):
        _require_unit(
            self.ra_error.unit,
            {"degree", "arcminute", "arcsecond", "second_of_time"},
            "RA error",
        )
        _require_unit(
            self.dec_error.unit,
            {"degree", "arcminute", "arcsecond"},
            "Dec error",
        )
        return self


class LocalizationEllipse(_Model):
    kind: Literal["ellipse"]
    position: SkyPosition
    semi_major: ScalarValue
    semi_minor: ScalarValue
    rotation: RotationAngle | None
    error_role: LocalizationErrorRole
    level: StatisticalUncertaintyLevel | None

    @model_validator(mode="after")
    def validate_units(self):
        _require_units(
            [self.semi_major, self.semi_minor],
            {"degree", "arcminute", "arcsecond"},
            "ellipse axes",
        )
        return self


class LocalizationPolygon(_Model):
    kind: Literal["polygon"]
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    level: StatisticalUncertaintyLevel | None


class LocalizationAnnulus(_Model):
    kind: Literal["annulus"]
    center: SkyPosition
    radius: RelationValue
    level: StatisticalUncertaintyLevel | None

    @model_validator(mode="after")
    def validate_units(self):
        _require_units(
            [_relation_scalar(self.radius)],
            {"degree", "arcminute", "arcsecond"},
            "annulus radius",
        )
        return self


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
    value: TimeRepresentations | TimeSpan
    role: Literal[
        "instant",
        "trigger",
        "detection",
        "occurrence",
        "start",
        "peak",
    ]
    anchor: Anchor


class PhotometricSystem(_Model):
    kind: Literal["ab", "vega", "ab_equivalent"]


class ApparentMagnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: RelationValue | ScalarValue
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
        _require_units([_relation_scalar(self.value)], {"magnitude"}, "magnitude")
        return self


class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    value: RelationValue | ScalarValue
    method: Literal["spectroscopic", "photometric", "unspecified"]
    certainty: Literal["stated", "tentative", "likely"]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_unit(self):
        _require_units([_relation_scalar(self.value)], {"dimensionless"}, "redshift")
        return self


class T90(_Model):
    type: Literal["t90"] = "t90"
    value: RelationValue | ScalarValue
    energy_band: ValueInterval | None
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_units(self):
        _require_units([_relation_scalar(self.value)], {"second"}, "T90")
        if self.energy_band:
            _require_units(
                [bound for bound in (self.energy_band.start, self.energy_band.end) if bound is not None],
                {"kiloelectronvolt"},
                "T90 energy band",
            )
        return self


class Flux(_Model):
    """An ordinary flux without a peak timescale or integration window."""

    type: Literal["flux"] = "flux"
    value: RelationValue
    scale: Annotated[
        IntegerToken | None,
        Field(description="A written x10^n scale shared by the value and uncertainty; " "null for inline e notation."),
    ]
    is_upper_limit: Annotated[
        bool,
        Field(description="Whether the source calls this an upper limit, independent " "of its written relation."),
    ]
    quantity_kind: Literal["energy", "photon", "crab"]
    absorption: Annotated[
        Literal["absorbed", "unabsorbed"] | None,
        Field(description="The stated absorption treatment, or null when it is not " "stated."),
    ]
    energy_band: Annotated[
        ValueInterval | None,
        Field(
            description="A bounded or half-open written energy band. A lone start "
            "is a lower threshold; a lone end is an upper threshold."
        ),
    ]
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_units(self):
        expected_unit = {
            "energy": "energy_flux",
            "photon": "photon_flux",
            "crab": "millicrab",
        }[self.quantity_kind]
        _require_units([self.value.value], {expected_unit}, "flux")
        if self.energy_band:
            _require_units(
                [bound for bound in (self.energy_band.start, self.energy_band.end) if bound is not None],
                {"kiloelectronvolt", "megaelectronvolt"},
                "flux energy band",
            )
        return self


class PeakFlux(Flux):
    """A peak or maximum flux, optionally qualified by a bin timescale."""

    type: Literal["peak_flux"] = "peak_flux"
    peak_timescale: Annotated[
        TimeDuration | None,
        Field(
            description=(
                "The duration of the bin defining the peak flux; null when unstated. "
                "Peak start times and endpoint intervals are outside this model."
            )
        ),
    ]


class AverageFlux(Flux):
    """An average flux, optionally qualified by an integration window."""

    type: Literal["average_flux"] = "average_flux"
    integration: Annotated[
        IntegrationWindow | None,
        Field(description=("The explicit duration or span over which the flux is averaged; null " "when unstated.")),
    ]


class Fluence(_Model):
    """An X-ray or gamma-ray energy-fluence measurement."""

    type: Literal["fluence"] = "fluence"
    value: RelationValue
    scale: Annotated[
        IntegerToken | None,
        Field(
            description="A written x10^n scale shared by the value and uncertainty; "
            "null for inline scientific notation."
        ),
    ]
    component: Annotated[
        Literal["whole_event", "initial_pulse", "extended_emission"] | None,
        Field(description="The stated event component; null when the source does not " "identify one."),
    ]
    energy_band: Annotated[
        ValueInterval | None,
        Field(
            description="A bounded or half-open written energy band. A lone start "
            "is a lower threshold; a lone end is an upper threshold."
        ),
    ]
    integration: Annotated[
        IntegrationWindow | None,
        Field(description="The explicitly stated spectral or measurement window."),
    ]
    statistical_level: StatisticalUncertaintyLevel | None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_units(self):
        _require_units([self.value.value], {"energy_fluence"}, "fluence")
        if self.energy_band:
            _require_units(
                [bound for bound in (self.energy_band.start, self.energy_band.end) if bound is not None],
                {"kiloelectronvolt", "megaelectronvolt"},
                "fluence energy band",
            )
        return self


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
    | T90
    | Flux
    | PeakFlux
    | AverageFlux
    | Fluence
)
# fmt: on
