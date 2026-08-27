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


NumericText = Annotated[
    str,
    Field(pattern=r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$"),
]

IntegerText = Annotated[str, Field(pattern=r"^[+-]?\d+$")]


class NumericToken(_Model):
    """One number copied exactly from the source."""

    text: NumericText


class PowerOfTen(_Model):
    """A written base-ten scale shared by a value and its uncertainty."""

    exponent: IntegerText


class SourceUnit(_Model):
    """A source unit and its meaning; text is null when it is not written."""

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


class ScalarValue(_Model):
    """One source scalar, before parsing or conversion."""

    kind: Literal["scalar"] = "scalar"
    value: NumericToken
    unit: SourceUnit


class SymmetricUncertainty(_Model):
    """One written symmetric error, stored once."""

    kind: Literal["symmetric"]
    value: NumericToken


class AsymmetricUncertainty(_Model):
    """A written asymmetric error split by semantic sign.

    Keep the written plus sign on positive and minus sign on negative.
    """

    kind: Literal["asymmetric"]
    positive: NumericToken
    negative: NumericToken


Uncertainty = SymmetricUncertainty | AsymmetricUncertainty


RelationKind = Literal["eq", "approximate", "gt", "gte", "lt", "lte"]


class RelationValue(_Model):
    """A source scalar with its relation and optional written uncertainty."""

    value: ScalarValue
    uncertainty: Uncertainty | None
    kind: RelationKind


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


class NumericRange(_Model):
    """One or two source values that form a range."""

    kind: Literal["range"] = "range"
    start: ScalarValue | None
    end: ScalarValue | None

    @model_validator(mode="after")
    def validate_range(self):
        if (self.start is None) and (self.end is None):
            raise ValueError("range start and end cannot be both null.")
        return self


class MonthToken(_Model):
    text: str
    kind: Literal["number", "name"]


class CalendarDate(_Model):
    """A written calendar date; year is null when the source omits it."""

    year: NumericToken | None
    month: MonthToken
    day: NumericToken


class ClockTime(_Model):
    hour: NumericToken
    minute: NumericToken
    second: NumericToken


class SourceTimeZone(_Model):
    text: str | None
    kind: Literal["utc", "offset", "unstated"]

    @model_validator(mode="after")
    def validate_text(self):
        if self.kind == "unstated" and self.text is not None:
            raise ValueError("an unstated timezone cannot have source text")
        if self.kind == "offset" and self.text is None:
            raise ValueError("a numeric timezone offset requires source text")
        return self


class CalendarInstant(_Model):
    kind: Literal["calendar"]
    date: CalendarDate | None
    clock: ClockTime
    zone: SourceTimeZone


class MjdInstant(_Model):
    kind: Literal["mjd"]
    value: NumericToken


class SecondsOfDayInstant(_Model):
    kind: Literal["seconds_of_day"]
    value: ScalarValue
    date: CalendarDate | None
    zone: SourceTimeZone

    @model_validator(mode="after")
    def validate_unit(self):
        _require_units([self.value], {"second"}, "seconds-of-day value")
        return self


class TimeReference(_Model):
    kind: Literal[
        "t0",
        "trigger",
        "detection",
        "discovery",
        "notice",
    ]


class RelativeInstant(_Model):
    kind: Literal["relative"]
    offset: ScalarValue
    direction: Literal["signed", "before", "after"]
    reference: TimeReference

    @model_validator(mode="after")
    def validate_unit(self):
        _require_units([self.offset], {"second", "minute", "hour", "day"}, "relative time")
        return self


# fmt: off
TimeInstant = (
    CalendarInstant
    | MjdInstant
    | SecondsOfDayInstant
    | RelativeInstant
)
# fmt: on


class TimeInterval(_Model):
    kind: Literal["interval"]
    start: TimeInstant
    end: TimeInstant


# fmt: off
TimeExpression = (
    CalendarInstant
    | MjdInstant
    | SecondsOfDayInstant
    | RelativeInstant
    | TimeInterval
)
# fmt: on

TimeEndpoint = TimeInstant | CalendarDate | TimeReference


class TimeRepresentations(_Model):
    """All written representations of one semantic time or interval."""

    values: Annotated[list[TimeExpression], Field(min_length=1)]


class MeasurementWindow(_Model):
    """Only timing explicitly stated for one measurement."""

    duration: RelationValue | None
    start: TimeEndpoint | None
    end: TimeEndpoint | None

    @model_validator(mode="after")
    def validate_window(self):
        if self.duration is None and self.start is None and self.end is None:
            raise ValueError("a measurement window must contain timing information")
        if self.duration is not None:
            _require_units(
                [self.duration.value],
                {"millisecond", "second", "kilosecond", "minute", "hour", "day", "month", "year"},
                "measurement window duration",
            )
        return self


class ConfidenceLevel(_Model):
    """An explicitly written percentage level."""

    kind: Literal["percent"]
    value: NumericToken
    # PROMPT RULE: Use confidence level for quantifying confidence levels or how
    # much of a spatial probability distribution or PSF is contained by the
    # region.


class SigmaLevel(_Model):
    """An explicitly written sigma level."""

    kind: Literal["sigma"]
    value: NumericToken


class UnstatedLevel(_Model):
    """The exact phrase statistical uncertainty without a written level.

    Phrases such as statistical error do not qualify.
    """

    kind: Literal["unstated"]
    meaning: Literal["statistical_uncertainty"]


# fmt: on
StatisticalError = ConfidenceLevel | SigmaLevel | UnstatedLevel


class CoordinateFrame(_Model):
    kind: Literal["j2000"]


class DecimalCoordinatePair(_Model):
    notation: Literal["decimal"]
    ra: ScalarValue
    dec: ScalarValue

    @model_validator(mode="after")
    def validate_units(self):
        _require_units([self.ra, self.dec], {"degree"}, "decimal coordinates")
        return self


class SexagesimalCoordinate(_Model):
    """Ordered source components; RA and Dec give them their meaning."""

    sign: Literal["+", "-"] | None
    components: Annotated[list[NumericToken], Field(min_length=2)]


class SexagesimalCoordinatePair(_Model):
    notation: Literal["sexagesimal"]
    ra: SexagesimalCoordinate
    dec: SexagesimalCoordinate


CoordinatePair = DecimalCoordinatePair | SexagesimalCoordinatePair


class SkyPosition(_Model):
    """All written representations of one equatorial position."""

    representations: Annotated[list[CoordinatePair], Field(min_length=1)]
    frame: CoordinateFrame | None


class CoordinateAxisError(_Model):
    unit: SourceUnit
    uncertainty: Uncertainty


LocalizationErrorRole = Literal["statistical", "systematic", "combined", "unspecified"]


class PositionAngle(_Model):
    angle: ScalarValue
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise"]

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
    level: StatisticalError | None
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
    level: StatisticalError | None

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
    position_angle: PositionAngle | None
    error_role: LocalizationErrorRole
    level: StatisticalError | None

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
    level: StatisticalError | None


class LocalizationAnnulus(_Model):
    kind: Literal["annulus"]
    center: SkyPosition
    radius: RelationValue
    level: StatisticalError | None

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
    value: TimeRepresentations
    anchor: Anchor
    role: Literal[
        "instant",
        "trigger",
        "detection",
        "occurrence",
        "start",
        "peak",
    ]


class PhotometricSystem(_Model):
    kind: Literal["ab", "vega", "ab_equivalent"]


class ApparentMagnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: RelationValue | ScalarValue
    is_upper_limit: bool
    band: str | None
    system: PhotometricSystem | None
    time: TimeRepresentations | None
    time_role: Literal["start", "midpoint"] | None
    statistical_level: StatisticalError | None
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
    value: RelationValue
    energy_band: NumericRange | None
    statistical_level: StatisticalError | None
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
    """One contributed X-ray or gamma-ray flux."""

    type: Literal["flux"] = "flux"
    value: RelationValue
    scale: Annotated[
        PowerOfTen | None,
        Field(description="Written x10^n scale shared by the value and uncertainty; null for inline e notation."),
    ]
    is_upper_limit: Annotated[
        bool,
        Field(description="Whether the source calls this an upper limit, independent of its written relation."),
    ]
    quantity_kind: Literal["energy", "photon", "crab"]
    temporal_role: Annotated[
        Literal["average", "peak"] | None,
        Field(description="Average or peak when stated; null for an ordinary flux."),
    ]
    absorption: Annotated[
        Literal["absorbed", "unabsorbed"] | None,
        Field(description="The stated absorption treatment, or null when it is not stated."),
    ]
    energy_band: Annotated[
        NumericRange | None,
        Field(description="The written energy band; use only start for above and only end for below."),
    ]
    integration: Annotated[
        MeasurementWindow | None,
        Field(description="The explicitly stated measurement window, not a nearby observing exposure."),
    ]
    statistical_level: StatisticalError | None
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


class Fluence(_Model):
    """One contributed X-ray or gamma-ray energy fluence."""

    type: Literal["fluence"] = "fluence"
    value: RelationValue
    scale: Annotated[
        PowerOfTen | None,
        Field(description="Written x10^n scale shared by the value and uncertainty; null for inline e notation."),
    ]
    component: Annotated[
        Literal["whole_event", "initial_pulse", "extended_emission"] | None,
        Field(description="The stated event component; null when the source does not identify one."),
    ]
    energy_band: Annotated[
        NumericRange | None,
        Field(description="The written energy band; use only start for above and only end for below."),
    ]
    integration: Annotated[
        MeasurementWindow | None,
        Field(description="The explicitly stated spectral or measurement window."),
    ]
    statistical_level: StatisticalError | None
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
    | Fluence
)
# fmt: on
