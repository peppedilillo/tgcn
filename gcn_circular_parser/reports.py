from datetime import timedelta
from datetime import UTC
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import model_validator
from pydantic import StrictInt

from .format import _format_classification
from .format import _format_confidence_level
from .format import _format_coordinates
from .format import _format_datetime
from .format import _format_measurement
from .format import _format_number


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


class NumericToken(_Model):
    """One number copied exactly from the source."""

    text: NumericText


class SourceUnit(_Model):  # rename to units
    """A source unit and its unambiguous meaning."""

    text: str | None
    kind: Literal[
        "degree",
        "arcminute",
        "arcsecond",
        "second_angle",
        "second_time",
        "minute",
        "hour",
        "day",
        "magnitude",
        "kiloelectronvolt",
        "square_arcminute",
        "percent",
        "dimensionless",
    ]
    source: Literal[
        "explicit",
        "shared",
        "coordinate_convention",
        "quantity_convention",
    ]


class SymmetricUncertainty(_Model):
    kind: Literal["symmetric"]
    raw: str
    value: NumericToken


class AsymmetricUncertainty(_Model):
    kind: Literal["asymmetric"]
    raw: str
    positive: NumericToken
    negative: NumericToken


Uncertainty = Annotated[
    SymmetricUncertainty | AsymmetricUncertainty,
    Field(discriminator="kind"),
]


class ScalarValue(_Model):
    """One source scalar, before parsing or conversion."""

    kind: Literal["scalar"] = "scalar"
    raw: str
    value: NumericToken
    unit: SourceUnit
    qualifier: Literal["exact", "approximate"] = "exact"
    comparison: Literal[
        "not_written",
        "equal",
        "less_than",
        "less_or_equal",
        "greater_than",
        "greater_or_equal",
    ] = "not_written"
    reported_role: Literal[
        "measurement",
        "upper_limit",
        "lower_limit",
    ] = "measurement"
    uncertainty: Uncertainty | None = None


class NumericRange(_Model):
    """Two source values that form a range or an ordered evolution."""

    kind: Literal["range"] = "range"
    raw: str
    start: ScalarValue
    end: ScalarValue
    # `evolution` is intended to cover expression like
    # > magnitude declined from r ~ .. to r ~ ...
    # consider removing
    ordering: Literal["interval", "evolution"]
    # maybe not needed since ScalarValue are qualified to?
    qualifier: Literal["exact", "approximate"] = "exact"


NumericValue = Annotated[
    ScalarValue | NumericRange,
    Field(discriminator="kind"),
]


class PercentLevel(_Model):
    kind: Literal["percent"]
    raw: str
    value: NumericToken
    # maybe remove
    meaning: Literal[
        "confidence",
        "containment",
        "psf_containment",
        # maybe project this word choice onto `containment`
        # as a prompt rule
        "confidence_contour",
        "uncertainty_confidence",
    ]


class SigmaLevel(_Model):
    kind: Literal["sigma"]
    raw: str
    value: NumericToken
    # maybe remove
    meaning: Literal[
        "confidence",
        "containment",
        "uncertainty_confidence",
        "limit_significance",
    ]


class UnstatedLevel(_Model):
    kind: Literal["unstated"]
    raw: str
    meaning: Literal["statistical_uncertainty"]


StatisticalLevel = Annotated[
    PercentLevel | SigmaLevel | UnstatedLevel,
    Field(discriminator="kind"),
]


class CoordinateFrame(_Model):
    raw: str
    kind: Literal["j2000"]


class DecimalCoordinatePair(_Model):
    notation: Literal["decimal"]
    raw: str
    ra: ScalarValue
    dec: ScalarValue


class SexagesimalCoordinate(_Model):
    """Ordered source components; RA and Dec give them their meaning."""

    raw: str
    sign: Literal["+", "-"] | None
    components: Annotated[list[NumericToken], Field(min_length=2)]


class SexagesimalCoordinatePair(_Model):
    notation: Literal["sexagesimal"]
    raw: str
    ra: SexagesimalCoordinate
    dec: SexagesimalCoordinate


CoordinatePair = Annotated[
    DecimalCoordinatePair | SexagesimalCoordinatePair,
    Field(discriminator="notation"),
]


class SkyPosition(_Model):
    """All written representations of one equatorial position."""

    representations: Annotated[list[CoordinatePair], Field(min_length=1)]
    frame: CoordinateFrame | None


class CoordinateAxisError(_Model):
    raw: str
    unit: SourceUnit
    uncertainty: Uncertainty


class RadialErrorComponent(_Model):
    """One reported statistical or systematic radial component."""

    raw: str
    radius: ScalarValue
    # why unspecified instead of None?
    role: Literal["statistical", "systematic", "combined", "unspecified"]
    # maybe remove
    relation_to_primary: Literal[
        "added_in_quadrature",
        "additional_region",
        "mixture_component",
    ]
    # why unspecified instead of None?
    profile: Literal["gaussian", "unspecified"] = "unspecified"
    weight: ScalarValue | None = None
    level: StatisticalLevel | None = None


class PositionAngle(_Model):
    raw: str
    angle: ScalarValue
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise"]


LocalizationErrorRole = Literal[
    "statistical",
    "systematic",
    "combined",
    "unspecified",
]


class LocalizationPoint(_Model):
    kind: Literal["point"]
    position: SkyPosition


class LocalizationCircle(_Model):
    kind: Literal["circle"]
    position: SkyPosition
    radius: ScalarValue
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None
    additional_components: list[RadialErrorComponent] = []


class LocalizationRectangle(_Model):
    kind: Literal["rectangle"]
    position: SkyPosition
    ra_error: CoordinateAxisError
    dec_error: CoordinateAxisError
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None


class LocalizationEllipse(_Model):
    kind: Literal["ellipse"]
    position: SkyPosition
    semi_major: ScalarValue
    semi_minor: ScalarValue
    position_angle: PositionAngle | None
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None
    additional_components: list[RadialErrorComponent] = []


class LocalizationPolygon(_Model):
    kind: Literal["polygon"]
    center: SkyPosition | None
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    level: StatisticalLevel | None
    area: ScalarValue | None
    maximum_dimension: ScalarValue | None
    minimum_dimension: ScalarValue | None


class LocalizationAnnulus(_Model):
    kind: Literal["annulus"]
    center: SkyPosition
    radius: ScalarValue
    level: StatisticalLevel | None


class LocalizationMap(_Model):
    kind: Literal["map"]
    raw: str
    pixelization: Literal["healpix"]
    ordering: Literal["multi_order"]
    values: Literal["probability_density"]
    links: list[str] = []
    level: StatisticalLevel | None = None


LocalizationRepresentation = Annotated[
    LocalizationPoint
    | LocalizationCircle
    | LocalizationRectangle
    | LocalizationEllipse
    | LocalizationPolygon
    | LocalizationAnnulus
    | LocalizationMap,
    Field(discriminator="kind"),
]


class Localization(_Model):
    type: Literal["localization"] = "localization"
    value: Annotated[
        list[LocalizationRepresentation],
        Field(min_length=1),
    ]
    anchor: Anchor


class MonthToken(_Model):
    text: str
    kind: Literal["number", "name"]


class CalendarDate(_Model):
    raw: str
    year: NumericToken
    year_form: Literal["two_digit", "four_digit"]
    month: MonthToken
    day: NumericToken


class ClockTime(_Model):
    raw: str
    hour: NumericToken
    minute: NumericToken
    second: NumericToken


class SourceTimeZone(_Model):
    text: str | None
    kind: Literal["utc", "unstated", "unrecognized"]


TimeRole = Literal[
    "instant",
    "trigger",
    "detection",
    "occurrence",
    "start",
    "midpoint",
    "median",
    "peak",
]


class CalendarInstant(_Model):
    kind: Literal["calendar"]
    raw: str
    date: CalendarDate | None
    clock: ClockTime
    zone: SourceTimeZone
    role: TimeRole
    qualifier: Literal["exact", "approximate"] = "exact"


class MjdInstant(_Model):
    kind: Literal["mjd"]
    raw: str
    value: NumericToken
    scale: Literal["utc", "unstated"]
    role: Literal["instant", "start", "midpoint", "median"]
    qualifier: Literal["exact", "approximate"] = "exact"


class SecondsOfDayInstant(_Model):
    kind: Literal["seconds_of_day"]
    raw: str
    value: ScalarValue
    date: CalendarDate | None
    zone: SourceTimeZone
    clock_equivalent: ClockTime | None
    role: TimeRole


class TimeReference(_Model):
    raw: str
    kind: Literal[
        "t0",
        "trigger",
        "detection",
        "discovery",
        "notice",
    ]


class RelativeInstant(_Model):
    kind: Literal["relative"]
    raw: str
    offset: ScalarValue
    direction: Literal["signed", "before", "after"]
    reference: TimeReference
    role: TimeRole


TimeInstant = Annotated[
    CalendarInstant | MjdInstant | SecondsOfDayInstant | RelativeInstant,
    Field(discriminator="kind"),
]


class TimeInterval(_Model):
    kind: Literal["interval"]
    raw: str
    start: TimeInstant
    end: TimeInstant
    shared_date: CalendarDate | None = None
    shared_zone: SourceTimeZone | None = None
    role: Literal["observation", "search_window"]
    qualifier: Literal["exact", "approximate"] = "exact"


class TimeCorrection(_Model):
    kind: Literal["correction"]
    raw: str
    superseded: TimeInstant
    replacement: TimeInstant


TimeExpression = Annotated[
    CalendarInstant | MjdInstant | SecondsOfDayInstant | RelativeInstant | TimeInterval | TimeCorrection,
    Field(discriminator="kind"),
]


class TimeRepresentations(_Model):
    """All written representations of one semantic time or interval."""

    values: Annotated[list[TimeExpression], Field(min_length=1)]


class EventTime(_Model):
    type: Literal["event_time"] = "event_time"
    value: TimeRepresentations
    anchor: Anchor


class PhotometricSystem(_Model):
    raw: str
    kind: Literal["ab", "vega", "ab_equivalent"]


class MagnitudeConvention(_Model):
    raw: str
    kind: Literal["negative_sign_marks_negative_flux"]


class Magnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: NumericValue
    measurement_kind: Literal[
        "apparent",
        "absolute",
        "difference",
        "rate",
    ]
    band: str | None
    reference_band: str | None
    system: PhotometricSystem | None
    time: TimeRepresentations | None
    statistical_level: StatisticalLevel | None
    rate_period: SourceUnit | None
    convention: MagnitudeConvention | None
    anchor: Anchor


class RedshiftStatement(_Model):
    role: Literal["measurement", "preferred_estimate", "constraint"]
    value: ScalarValue


class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    values: Annotated[list[RedshiftStatement], Field(min_length=1)]
    method: Literal["spectroscopic", "photometric", "unspecified"]
    certainty: Literal["stated", "tentative", "likely"]
    provenance: Literal["contributed", "assumed", "cited", "catalog"]
    subject: Literal["source", "host", "transient", "intervening_system"]
    context_raw: str | None
    anchor: Anchor


class T90(_Model):
    type: Literal["t90"] = "t90"
    value: ScalarValue
    energy_band: NumericRange | None
    statistical_level: StatisticalLevel | None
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
    | Magnitude
    | Redshift
    | T90
)
# fmt: on
