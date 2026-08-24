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
from .format import _format_duration
from .format import _format_measurement
from .format import _format_number
from .format import _format_scientific_measurement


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


class T90(_Model):
    type: Literal["t90"] = "t90"
    value: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_errors(self):
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("T90 errors must both be set or both be null")
        return self

    def __str__(self) -> str:
        """Return a human-readable T90 measurement."""
        measurement = _format_measurement(self.value, self.error_plus, self.error_minus)
        return f"T90: {measurement} s"


class Fluence(_Model):
    type: Literal["fluence"] = "fluence"
    value: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    band_low: Annotated[float | None, Field(ge=0, allow_inf_nan=False)]
    band_hi: Annotated[float | None, Field(ge=0, allow_inf_nan=False)]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_measurement(self):
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("fluence errors must both be set or both be null")
        if (self.band_low is None) != (self.band_hi is None):
            raise ValueError("fluence energy band bounds must both be set or both be null")
        if self.band_low is not None and self.band_low >= self.band_hi:
            raise ValueError("fluence energy band lower bound must be below its upper bound")
        return self

    def __str__(self) -> str:
        """Return a human-readable fluence measurement."""
        measurement = _format_scientific_measurement(self.value, self.error_plus, self.error_minus)
        if self.band_low is None:
            return f"Fluence: {measurement} erg/cm²"
        band = f"{_format_number(self.band_low)}–{_format_number(self.band_hi)} keV"
        return f"Fluence: {measurement} erg/cm² ({band})"


class PeakFlux(_Model):
    type: Literal["peak_flux"] = "peak_flux"
    value: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    error_plus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    error_minus: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    band_low: Annotated[float | None, Field(ge=0, allow_inf_nan=False)]
    band_hi: Annotated[float | None, Field(ge=0, allow_inf_nan=False)]
    duration: Annotated[float | None, Field(gt=0, allow_inf_nan=False)]
    anchor: Anchor

    @model_validator(mode="after")
    def validate_measurement(self):
        if (self.error_plus is None) != (self.error_minus is None):
            raise ValueError("peak flux errors must both be set or both be null")
        if (self.band_low is None) != (self.band_hi is None):
            raise ValueError("peak flux energy band bounds must both be set or both be null")
        if self.band_low is not None and self.band_low >= self.band_hi:
            raise ValueError("peak flux energy band lower bound must be below its upper bound")
        return self

    def __str__(self) -> str:
        """Return a human-readable peak photon flux measurement."""
        measurement = _format_measurement(self.value, self.error_plus, self.error_minus)
        details = []
        if self.band_low is not None:
            details.append(f"{_format_number(self.band_low)}–{_format_number(self.band_hi)} keV")
        if self.duration is not None:
            details.append(_format_duration(self.duration))
        suffix = f" ({'; '.join(details)})" if details else ""
        return f"Peak flux: {measurement} ph/cm²/s{suffix}"


# fmt: off
Report = (
    Localization
    | EventClassification
    | SourceClassification
    | EventTime
    | Magnitude
    | Redshift
    | T90
    | Fluence
    | PeakFlux
)
# fmt: on
