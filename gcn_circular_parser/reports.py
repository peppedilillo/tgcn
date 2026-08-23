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


class Anchor(_Model):
    """An inclusive range of supporting segment IDs."""

    start: Annotated[StrictInt, Field(ge=0)]
    end: Annotated[StrictInt, Field(ge=0)]

    @model_validator(mode="after")
    def validate_order(self):
        if self.end < self.start:
            raise ValueError("anchor end cannot precede anchor start")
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


LocalizationGeometry = (
    LocalizationPoint | LocalizationCircle | LocalizationRectangular | LocalizationElliptical | LocalizationPolygon
)


class Localization(_Model):
    type: Literal["localization"] = "localization"
    value: LocalizationGeometry | None = None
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


class SourceClassification(_Model):
    """A normalized class or validity conclusion for a source."""

    type: Literal["classification"] = "classification"
    subject_type: Literal["source"] = "source"
    value: ClassificationSource
    anchor: Anchor


Classification = EventClassification | SourceClassification


class EventTime(_Model):
    type: Literal["event_time"] = "event_time"
    value: AwareDatetime | None = None
    anchor: Anchor

    @field_validator("value")
    @classmethod
    def validate_utc(cls, value: AwareDatetime | None) -> AwareDatetime | None:
        if value is None:
            return value
        if value.utcoffset() != timedelta(0):
            raise ValueError("event time must be in UTC")
        return value.astimezone(UTC)


class Magnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: Annotated[float, Field(allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    band: Annotated[str, Field(min_length=1)]
    system: Literal["AB", "Vega"] | None
    time: AwareDatetime | None = None
    anchor: Anchor

    @field_validator("band")
    @classmethod
    def normalize_band(cls, band: str) -> str:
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


class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    value: Annotated[float | None, Field(ge=0, allow_inf_nan=False)] = None
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None
    anchor: Anchor

    @model_validator(mode="after")
    def validate_errors(self):
        if self.value is None and (self.error_plus is not None or self.error_minus is not None):
            raise ValueError("redshift errors require a redshift value")
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("redshift errors must both be set or both be null")
        return self


Report = Localization | EventClassification | SourceClassification | EventTime | Magnitude | Redshift
