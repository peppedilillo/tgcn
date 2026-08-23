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


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _format_datetime(value: AwareDatetime) -> str:
    """Return VALUE in the display format used by reports."""
    return value.strftime("%Y-%m-%d %H:%M:%S UTC")


def _format_number(value: float) -> str:
    """Return VALUE rounded to three decimal places without trailing zeroes."""
    formatted = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if formatted == "-0" else formatted


def _format_measurement(value: float, error_plus: float | None, error_minus: float | None) -> str:
    """Return a measurement with its optional uncertainty."""
    if error_plus is None:
        return _format_number(value)
    if error_plus == error_minus:
        return f"{_format_number(value)} ± {_format_number(error_plus)}"
    return f"{_format_number(value)} +{_format_number(error_plus)}/-{_format_number(error_minus)}"


def _format_confidence_level(value: float | None) -> str:
    """Return VALUE as a human-readable confidence level."""
    if value is None:
        return ""
    return f"{_format_number(value * 100)}% confidence"


def _format_coordinates(ra: float, dec: float) -> str:
    """Return sky coordinates in degrees."""
    return f"RA {_format_number(ra)}°, Dec {_format_number(dec)}°"


def _format_classification(value: StrEnum) -> str:
    """Return a classification value in title case."""
    return str(value).replace("_", " ").title().replace("X Ray", "X-ray").replace("Grb", "GRB")


class Anchor(_Model):
    """Supporting segment IDs for a report."""

    ids: Annotated[list[Annotated[StrictInt, Field(ge=0)]], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_ids(self):
        if len(self.ids) != len(set(self.ids)):
            raise ValueError("anchor IDs must be unique")
        return self


class LocalizationVertex(_Model):
    """One vertex of a polygonal localization, in degrees."""

    ra: Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
    dec: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]


class LocalizationPoint(_Model):
    """A position for which no uncertainty was reported."""

    kind: Literal["point"]
    ra: Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
    dec: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]


class LocalizationCircle(_Model):
    """A circular localization, with angular values in degrees."""

    kind: Literal["circle"]
    ra: Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
    dec: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    radius: Annotated[float, Field(gt=0, le=180, allow_inf_nan=False)]
    confidence_level: Annotated[float | None, Field(gt=0, le=1, allow_inf_nan=False)]


class LocalizationRectangular(_Model):
    """An axis-aligned localization around a central coordinate."""

    kind: Literal["rectangular"]
    ra: Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
    dec: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    ra_error_plus: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    ra_error_minus: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    dec_error_plus: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    dec_error_minus: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    confidence_level: Annotated[float | None, Field(gt=0, le=1, allow_inf_nan=False)]

    @model_validator(mode="after")
    def validate_declination_bounds(self):
        if self.dec + self.dec_error_plus > 90:
            raise ValueError("positive declination error extends beyond 90 degrees")
        if self.dec - self.dec_error_minus < -90:
            raise ValueError("negative declination error extends beyond -90 degrees")
        return self


class LocalizationElliptical(_Model):
    """An elliptical localization, with angular values in degrees."""

    kind: Literal["elliptical"]
    ra: Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
    dec: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    semi_major: Annotated[float, Field(gt=0, le=180, allow_inf_nan=False)]
    semi_minor: Annotated[float, Field(gt=0, le=180, allow_inf_nan=False)]
    position_angle: Annotated[float | None, Field(ge=0, lt=180, allow_inf_nan=False)]
    confidence_level: Annotated[float | None, Field(gt=0, le=1, allow_inf_nan=False)]

    @model_validator(mode="after")
    def validate_axes(self):
        if self.semi_minor > self.semi_major:
            raise ValueError("semi_minor cannot exceed semi_major")
        return self


class LocalizationPolygon(_Model):
    """A localization described by ordered sky vertices."""

    kind: Literal["polygon"]
    vertices: Annotated[list[LocalizationVertex], Field(min_length=3)]
    confidence_level: Annotated[float | None, Field(gt=0, le=1, allow_inf_nan=False)]

    @model_validator(mode="after")
    def validate_vertices(self):
        coordinates = [(vertex.ra, vertex.dec) for vertex in self.vertices]
        if len(set(coordinates)) != len(coordinates):
            raise ValueError("polygon vertices must be distinct")
        return self


# fmt: off
LocalizationGeometry = (
    LocalizationPoint
    | LocalizationCircle
    | LocalizationRectangular
    | LocalizationElliptical
    | LocalizationPolygon
)
# fmt: on


class Localization(_Model):
    type: Literal["localization"] = "localization"
    value: LocalizationGeometry | None
    anchor: Anchor

    def __str__(self) -> str:
        """Return a human-readable localization."""
        if self.value is None:
            return "Localization: not reported"

        value = self.value
        confidence = _format_confidence_level(value.confidence_level) if hasattr(value, "confidence_level") else ""
        if isinstance(value, LocalizationPoint):
            return f"Localization: point at {_format_coordinates(value.ra, value.dec)}"
        if isinstance(value, LocalizationCircle):
            details = [f"radius {_format_number(value.radius)}°", confidence]
            coordinates = _format_coordinates(value.ra, value.dec)
            return f"Localization: circle at {coordinates} ({'; '.join(filter(None, details))})"
        if isinstance(value, LocalizationRectangular):
            details = [
                f"RA +{_format_number(value.ra_error_plus)}°/-{_format_number(value.ra_error_minus)}°",
                f"Dec +{_format_number(value.dec_error_plus)}°/-{_format_number(value.dec_error_minus)}°",
                confidence,
            ]
            coordinates = _format_coordinates(value.ra, value.dec)
            return f"Localization: rectangle at {coordinates} ({'; '.join(filter(None, details))})"
        if isinstance(value, LocalizationElliptical):
            details = [
                f"semi-major {_format_number(value.semi_major)}°",
                f"semi-minor {_format_number(value.semi_minor)}°",
                f"position angle {_format_number(value.position_angle)}°" if value.position_angle is not None else "",
                confidence,
            ]
            coordinates = _format_coordinates(value.ra, value.dec)
            return f"Localization: ellipse at {coordinates} ({'; '.join(filter(None, details))})"

        vertices = "; ".join(_format_coordinates(vertex.ra, vertex.dec) for vertex in value.vertices)
        details = "; ".join(filter(None, [vertices, confidence]))
        return f"Localization: polygon ({details})"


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


class EventTime(_Model):
    type: Literal["event_time"] = "event_time"
    value: AwareDatetime
    anchor: Anchor

    @field_validator("value")
    @classmethod
    def validate_utc(cls, value: AwareDatetime) -> AwareDatetime:
        if value.utcoffset() != timedelta(0):
            raise ValueError("event time must be in UTC")
        return value.astimezone(UTC)

    def __str__(self) -> str:
        """Return a human-readable event time."""
        return f"Event time: {_format_datetime(self.value)}"


class Magnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: Annotated[float, Field(allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    band: Annotated[str | None, Field(min_length=1)]
    system: Literal["AB", "Vega"] | None
    time: AwareDatetime | None
    anchor: Anchor

    @field_validator("band")
    @classmethod
    def normalize_band(cls, band: str | None) -> str | None:
        if band is None:
            return None
        band = band.strip()
        if not band:
            raise ValueError("magnitude band must not be blank")
        return band

    @field_validator("time")
    @classmethod
    def validate_utc(cls, value: AwareDatetime | None) -> AwareDatetime | None:
        if value is None:
            return value
        if value.utcoffset() != timedelta(0):
            raise ValueError("magnitude time must be in UTC")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_errors(self):
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("magnitude errors must both be set or both be null")
        return self

    def __str__(self) -> str:
        """Return a human-readable magnitude measurement."""
        measurement = _format_measurement(self.value, self.error_plus, self.error_minus)
        if self.band is not None:
            measurement = f"{self.band} = {measurement}"
        if self.system is not None:
            measurement = f"{measurement} {self.system}"
        if self.time is not None:
            measurement = f"{measurement} at {_format_datetime(self.time)}"
        return f"Magnitude: {measurement}"


class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    value: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_errors(self):
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("redshift errors must both be set or both be null")
        return self

    def __str__(self) -> str:
        """Return a human-readable redshift measurement."""
        measurement = _format_measurement(self.value, self.error_plus, self.error_minus)
        return f"Redshift: z = {measurement}"


Report = Localization | EventClassification | SourceClassification | EventTime | Magnitude | Redshift
