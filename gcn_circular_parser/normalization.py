"""Deterministic normalization for source-facing scientific reports."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from decimal import Decimal
from decimal import InvalidOperation
import re
from typing import Annotated, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from .reports import ApparentMagnitude
from .reports import AsymmetricUncertainty
from .reports import CalendarDate
from .reports import CalendarInstant
from .reports import Classification
from .reports import ConfidenceLevel
from .reports import CoordinateAxisError
from .reports import DecimalCoordinatePair
from .reports import EventTime
from .reports import Localization
from .reports import LocalizationAnnulus
from .reports import LocalizationCircle
from .reports import LocalizationEllipse
from .reports import LocalizationErrorRole
from .reports import LocalizationPoint
from .reports import LocalizationPolygon
from .reports import LocalizationRectangle
from .reports import MagnitudeRole
from .reports import MjdInstant
from .reports import NumericRange
from .reports import NumericToken
from .reports import Redshift
from .reports import RedshiftRole
from .reports import RelationKind
from .reports import RelationValue
from .reports import RelativeInstant
from .reports import Report
from .reports import ScalarValue
from .reports import SecondsOfDayInstant
from .reports import SexagesimalCoordinate
from .reports import SexagesimalCoordinatePair
from .reports import SigmaLevel
from .reports import SkyPosition
from .reports import SourceTimeZone
from .reports import StatisticalError
from .reports import SymmetricUncertainty
from .reports import T90
from .reports import TimeExpression
from .reports import TimeInterval
from .reports import TimeRepresentations
from .reports import UnstatedLevel


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NormalizationContext(_Model):
    """Source context and explicit policies needed by time normalization."""

    circular_date: datetime | None = None
    event_id: str | None = None
    reference_times: dict[str, datetime] = Field(default_factory=dict)
    assume_unstated_utc: bool = True
    assume_mjd_utc: bool = True


class NormalizationIssue(_Model):
    """One reason a source report could not be normalized."""

    code: str
    message: str


class NormalizedSymmetricUncertainty(_Model):
    kind: Literal["symmetric"] = "symmetric"
    value: Decimal


class NormalizedAsymmetricUncertainty(_Model):
    kind: Literal["asymmetric"] = "asymmetric"
    positive: Decimal
    negative: Decimal


NormalizedUncertainty = Annotated[
    NormalizedSymmetricUncertainty | NormalizedAsymmetricUncertainty,
    Field(discriminator="kind"),
]


CanonicalUnit = Literal[
    "degree",
    "second",
    "magnitude",
    "kiloelectronvolt",
    "dimensionless",
]


class NormalizedValue(_Model):
    relation: RelationKind
    value: Decimal
    unit: CanonicalUnit
    uncertainty: NormalizedUncertainty | None = None


class NormalizedRange(_Model):
    start: Decimal
    end: Decimal
    unit: CanonicalUnit


class NormalizedStatisticalError(_Model):
    kind: Literal["percent", "sigma", "unstated"]
    value: Decimal | None


class NormalizedCoordinatePair(_Model):
    ra: Decimal
    dec: Decimal


class NormalizedSkyPosition(_Model):
    representations: list[NormalizedCoordinatePair]
    frame: Literal["j2000"] | None


class NormalizedAxisError(_Model):
    uncertainty: NormalizedUncertainty
    unit: Literal["degree"] = "degree"


class NormalizedPositionAngle(_Model):
    angle: Decimal
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise"]


class NormalizedLocalizationPoint(_Model):
    kind: Literal["point"] = "point"
    position: NormalizedSkyPosition


class NormalizedLocalizationCircle(_Model):
    kind: Literal["circle"] = "circle"
    position: NormalizedSkyPosition
    radius: NormalizedValue
    level: NormalizedStatisticalError | None
    role: LocalizationErrorRole


class NormalizedLocalizationRectangle(_Model):
    kind: Literal["rectangle"] = "rectangle"
    position: NormalizedSkyPosition
    ra_error: NormalizedAxisError
    dec_error: NormalizedAxisError
    error_role: LocalizationErrorRole
    level: NormalizedStatisticalError | None


class NormalizedLocalizationEllipse(_Model):
    kind: Literal["ellipse"] = "ellipse"
    position: NormalizedSkyPosition
    semi_major: Decimal
    semi_minor: Decimal
    position_angle: NormalizedPositionAngle | None
    error_role: LocalizationErrorRole
    level: NormalizedStatisticalError | None


class NormalizedLocalizationPolygon(_Model):
    kind: Literal["polygon"] = "polygon"
    vertices: list[NormalizedSkyPosition]
    level: NormalizedStatisticalError | None


class NormalizedLocalizationAnnulus(_Model):
    kind: Literal["annulus"] = "annulus"
    center: NormalizedSkyPosition
    radius: NormalizedValue
    level: NormalizedStatisticalError | None


NormalizedLocalizationRepresentation = Annotated[
    NormalizedLocalizationPoint
    | NormalizedLocalizationCircle
    | NormalizedLocalizationRectangle
    | NormalizedLocalizationEllipse
    | NormalizedLocalizationPolygon
    | NormalizedLocalizationAnnulus,
    Field(discriminator="kind"),
]


class NormalizedLocalization(_Model):
    type: Literal["localization"] = "localization"
    value: NormalizedLocalizationRepresentation
    anchor_ids: list[int]


class NormalizedInstant(_Model):
    kind: Literal["instant"] = "instant"
    value: datetime


class NormalizedInterval(_Model):
    kind: Literal["interval"] = "interval"
    start: datetime
    end: datetime


NormalizedTimeExpression = Annotated[
    NormalizedInstant | NormalizedInterval,
    Field(discriminator="kind"),
]


class NormalizedEventTime(_Model):
    type: Literal["event_time"] = "event_time"
    values: list[NormalizedTimeExpression]
    role: Literal["instant", "trigger", "detection", "occurrence", "start", "peak"]
    anchor_ids: list[int]


class NormalizedMagnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: NormalizedValue
    role: MagnitudeRole
    band: str | None
    system: Literal["ab", "vega", "ab_equivalent"] | None
    times: list[NormalizedTimeExpression] | None
    time_role: Literal["instant", "start", "midpoint", "median", "interval"] | None
    statistical_level: NormalizedStatisticalError | None
    anchor_ids: list[int]


class NormalizedRedshift(_Model):
    type: Literal["redshift"] = "redshift"
    value: NormalizedValue
    role: RedshiftRole
    method: Literal["spectroscopic", "photometric", "unspecified"]
    certainty: Literal["stated", "tentative", "likely"]
    anchor_ids: list[int]


class NormalizedT90(_Model):
    type: Literal["t90"] = "t90"
    value: NormalizedValue
    energy_band: NormalizedRange | None
    statistical_level: NormalizedStatisticalError | None
    anchor_ids: list[int]


NormalizedReport = (
    NormalizedLocalization
    | NormalizedEventTime
    | NormalizedMagnitude
    | NormalizedRedshift
    | NormalizedT90
    | Classification
)


class NormalizationResult(_Model):
    """A source report, its normalized form, and any normalization issues."""

    source: Report
    report: NormalizedReport | None
    issues: list[NormalizationIssue]


class _NormalizationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


_UNIT_FACTORS: dict[str, tuple[CanonicalUnit, Decimal]] = {
    "degree": ("degree", Decimal(1)),
    "arcminute": ("degree", Decimal(1) / Decimal(60)),
    "arcsecond": ("degree", Decimal(1) / Decimal(3600)),
    "second_of_time": ("degree", Decimal(15) / Decimal(3600)),
    "second": ("second", Decimal(1)),
    "minute": ("second", Decimal(60)),
    "hour": ("second", Decimal(3600)),
    "day": ("second", Decimal(86400)),
    "magnitude": ("magnitude", Decimal(1)),
    "kiloelectronvolt": ("kiloelectronvolt", Decimal(1)),
    "dimensionless": ("dimensionless", Decimal(1)),
}


def _decimal(token: NumericToken) -> Decimal:
    try:
        return Decimal(token.text)
    except InvalidOperation as error:
        raise _NormalizationError("invalid_number", f"Invalid numeric token {token.text!r}") from error


def _scalar(value: ScalarValue, expected_unit: CanonicalUnit) -> Decimal:
    unit, factor = _UNIT_FACTORS[value.unit.kind]
    if unit != expected_unit:
        raise _NormalizationError(
            "invalid_unit",
            f"Expected {expected_unit}, got {value.unit.kind}",
        )
    return _decimal(value.value) * factor


def _uncertainty(value, factor: Decimal) -> NormalizedUncertainty:
    if isinstance(value, SymmetricUncertainty):
        return NormalizedSymmetricUncertainty(value=_decimal(value.value) * factor)
    if isinstance(value, AsymmetricUncertainty):
        return NormalizedAsymmetricUncertainty(
            positive=_decimal(value.positive) * factor,
            negative=_decimal(value.negative) * factor,
        )
    raise AssertionError("unknown uncertainty")


def _relation(value: RelationValue, expected_unit: CanonicalUnit) -> NormalizedValue:
    source = value.value
    unit, factor = _UNIT_FACTORS[source.unit.kind]
    if unit != expected_unit:
        raise _NormalizationError("invalid_unit", f"Expected {expected_unit}, got {source.unit.kind}")
    uncertainty = _uncertainty(value.uncertainty, factor) if value.uncertainty else None
    return NormalizedValue(
        relation=value.kind,
        value=_decimal(source.value) * factor,
        unit=unit,
        uncertainty=uncertainty,
    )


def _range(value: NumericRange, expected_unit: CanonicalUnit) -> NormalizedRange:
    return NormalizedRange(
        start=_scalar(value.start, expected_unit),
        end=_scalar(value.end, expected_unit),
        unit=expected_unit,
    )


def _level(value: StatisticalError | None) -> NormalizedStatisticalError | None:
    if value is None:
        return None
    if isinstance(value, ConfidenceLevel):
        return NormalizedStatisticalError(kind="percent", value=_decimal(value.value) / Decimal(100))
    if isinstance(value, SigmaLevel):
        return NormalizedStatisticalError(kind="sigma", value=_decimal(value.value))
    if isinstance(value, UnstatedLevel):
        return NormalizedStatisticalError(kind="unstated", value=None)
    raise AssertionError("unknown statistical level")


def _sexagesimal(value: SexagesimalCoordinate, is_ra: bool) -> Decimal:
    if len(value.components) not in (2, 3):
        raise _NormalizationError("invalid_coordinate", "Sexagesimal coordinates require two or three components")
    components = [_decimal(component) for component in value.components]
    if not 0 <= components[1] < 60 or (len(components) == 3 and not 0 <= components[2] < 60):
        raise _NormalizationError("invalid_coordinate", "Sexagesimal minutes and seconds must be below 60")
    result = components[0] + components[1] / Decimal(60)
    if len(components) == 3:
        result += components[2] / Decimal(3600)
    if is_ra:
        return result * Decimal(15)
    return -result if value.sign == "-" else result


def _coordinate_pair(value) -> NormalizedCoordinatePair:
    if isinstance(value, DecimalCoordinatePair):
        return NormalizedCoordinatePair(
            ra=_scalar(value.ra, "degree"),
            dec=_scalar(value.dec, "degree"),
        )
    if isinstance(value, SexagesimalCoordinatePair):
        return NormalizedCoordinatePair(
            ra=_sexagesimal(value.ra, is_ra=True),
            dec=_sexagesimal(value.dec, is_ra=False),
        )
    raise AssertionError("unknown coordinate notation")


def _position(value: SkyPosition) -> NormalizedSkyPosition:
    return NormalizedSkyPosition(
        representations=[_coordinate_pair(pair) for pair in value.representations],
        frame=value.frame.kind if value.frame else None,
    )


def _axis_error(value: CoordinateAxisError) -> NormalizedAxisError:
    unit, factor = _UNIT_FACTORS[value.unit.kind]
    if unit != "degree":
        raise _NormalizationError("invalid_unit", f"Expected angular axis error, got {value.unit.kind}")
    return NormalizedAxisError(uncertainty=_uncertainty(value.uncertainty, factor))


def _localization(report: Localization) -> NormalizedLocalization:
    value = report.value
    if isinstance(value, LocalizationPoint):
        normalized = NormalizedLocalizationPoint(position=_position(value.position))
    elif isinstance(value, LocalizationCircle):
        normalized = NormalizedLocalizationCircle(
            position=_position(value.position),
            radius=_relation(value.radius, "degree"),
            level=_level(value.level),
            role=value.role,
        )
    elif isinstance(value, LocalizationRectangle):
        normalized = NormalizedLocalizationRectangle(
            position=_position(value.position),
            ra_error=_axis_error(value.ra_error),
            dec_error=_axis_error(value.dec_error),
            error_role=value.error_role,
            level=_level(value.level),
        )
    elif isinstance(value, LocalizationEllipse):
        position_angle = None
        if value.position_angle:
            position_angle = NormalizedPositionAngle(
                angle=_scalar(value.position_angle.angle, "degree"),
                zero_direction=value.position_angle.zero_direction,
                rotation=value.position_angle.rotation,
            )
        normalized = NormalizedLocalizationEllipse(
            position=_position(value.position),
            semi_major=_scalar(value.semi_major, "degree"),
            semi_minor=_scalar(value.semi_minor, "degree"),
            position_angle=position_angle,
            error_role=value.error_role,
            level=_level(value.level),
        )
    elif isinstance(value, LocalizationPolygon):
        normalized = NormalizedLocalizationPolygon(
            vertices=[_position(vertex) for vertex in value.vertices],
            level=_level(value.level),
        )
    elif isinstance(value, LocalizationAnnulus):
        normalized = NormalizedLocalizationAnnulus(
            center=_position(value.center),
            radius=_relation(value.radius, "degree"),
            level=_level(value.level),
        )
    else:
        raise AssertionError("unknown localization")
    return NormalizedLocalization(value=normalized, anchor_ids=report.anchor.ids)


_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"),
        start=1,
    )
}


def _context_date(context: NormalizationContext):
    if context.event_id:
        match = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})[A-Za-z]?(?!\d)", context.event_id)
        if match:
            year, month, day = (int(part) for part in match.groups())
            return 2000 + year, month, day
    if context.circular_date:
        date = context.circular_date.date()
        return date.year, date.month, date.day
    raise _NormalizationError("missing_date", "No date is available for the source time")


def _date(value: CalendarDate | None, context: NormalizationContext):
    if value is None:
        return _context_date(context)
    if value.year is None:
        year = _context_date(context)[0]
    elif re.fullmatch(r"\d{4}", value.year.text):
        year = int(value.year.text)
    elif re.fullmatch(r"\d{2}", value.year.text):
        try:
            context_year = _context_date(context)[0]
        except _NormalizationError as error:
            raise _NormalizationError("missing_century", "Date context is required for a two-digit year") from error
        year = context_year // 100 * 100 + int(value.year.text)
    else:
        raise _NormalizationError("invalid_year", f"Unsupported year {value.year.text!r}")
    if value.month.kind == "number":
        month = int(Decimal(value.month.text))
    else:
        month = _MONTHS.get(value.month.text.strip().lower()[:3], 0)
    day_value = _decimal(value.day)
    if day_value != day_value.to_integral_value():
        raise _NormalizationError("fractional_date", "Fractional calendar days are not supported")
    return year, month, int(day_value)


def _timezone(value: SourceTimeZone, context: NormalizationContext):
    if value.kind == "utc":
        return timezone.utc
    if value.kind == "unstated":
        if context.assume_unstated_utc:
            return timezone.utc
        raise _NormalizationError("missing_timezone", "The source time has no timezone")
    match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", value.text or "")
    if not match:
        raise _NormalizationError("invalid_timezone", f"Unsupported timezone {value.text!r}")
    sign = 1 if match.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(match.group(2)), minutes=int(match.group(3))))


def _calendar(value: CalendarInstant, context: NormalizationContext) -> datetime:
    year, month, day = _date(value.date, context)
    hour = int(_decimal(value.clock.hour))
    minute = int(_decimal(value.clock.minute))
    second = _decimal(value.clock.second)
    whole_seconds = int(second)
    microseconds = int((second - whole_seconds) * Decimal(1_000_000))
    return datetime(
        year,
        month,
        day,
        hour,
        minute,
        whole_seconds,
        microseconds,
        tzinfo=_timezone(value.zone, context),
    ).astimezone(timezone.utc)


def _seconds(value: ScalarValue) -> Decimal:
    return _scalar(value, "second")


def _timedelta(seconds: Decimal) -> timedelta:
    microseconds = int(seconds * Decimal(1_000_000))
    return timedelta(microseconds=microseconds)


def _instant(value, context: NormalizationContext) -> datetime:
    if isinstance(value, CalendarInstant):
        return _calendar(value, context)
    if isinstance(value, MjdInstant):
        if not context.assume_mjd_utc:
            raise _NormalizationError("missing_mjd_scale", "The MJD time scale is unstated")
        return datetime(1858, 11, 17, tzinfo=timezone.utc) + _timedelta(_decimal(value.value) * Decimal(86400))
    if isinstance(value, SecondsOfDayInstant):
        year, month, day = _date(value.date, context)
        midnight = datetime(year, month, day, tzinfo=_timezone(value.zone, context))
        return (midnight + _timedelta(_seconds(value.value))).astimezone(timezone.utc)
    if isinstance(value, RelativeInstant):
        reference = context.reference_times.get(value.reference.kind)
        if reference is None:
            raise _NormalizationError(
                "missing_reference",
                f"No {value.reference.kind!r} time is available",
            )
        offset = _seconds(value.offset)
        if value.direction == "before":
            offset = -abs(offset)
        elif value.direction == "after":
            offset = abs(offset)
        return reference.astimezone(timezone.utc) + _timedelta(offset)
    raise AssertionError("unknown time instant")


def _time_expression(value: TimeExpression, context: NormalizationContext) -> NormalizedTimeExpression:
    if isinstance(value, TimeInterval):
        start = value.start
        end = value.end
        if isinstance(start, CalendarInstant) and isinstance(end, CalendarInstant):
            if start.date is not None and end.date is None:
                end = end.model_copy(update={"date": start.date})
            elif end.date is not None and start.date is None:
                start = start.model_copy(update={"date": end.date})
            if start.zone.kind == "unstated" and end.zone.kind != "unstated":
                start = start.model_copy(update={"zone": end.zone})
            elif end.zone.kind == "unstated" and start.zone.kind != "unstated":
                end = end.model_copy(update={"zone": start.zone})
        return NormalizedInterval(
            start=_instant(start, context),
            end=_instant(end, context),
        )
    return NormalizedInstant(value=_instant(value, context))


def _times(value: TimeRepresentations, context: NormalizationContext) -> list[NormalizedTimeExpression]:
    return [_time_expression(item, context) for item in value.values]


def _normalize(report: Report, context: NormalizationContext) -> NormalizedReport:
    if isinstance(report, Localization):
        return _localization(report)
    if isinstance(report, EventTime):
        return NormalizedEventTime(
            values=_times(report.value, context),
            role=report.role,
            anchor_ids=report.anchor.ids,
        )
    if isinstance(report, ApparentMagnitude):
        return NormalizedMagnitude(
            value=_relation(report.value, "magnitude"),
            role=report.role,
            band=report.band,
            system=report.system.kind if report.system else None,
            times=_times(report.time, context) if report.time else None,
            time_role=report.time_role,
            statistical_level=_level(report.statistical_level),
            anchor_ids=report.anchor.ids,
        )
    if isinstance(report, Redshift):
        return NormalizedRedshift(
            value=_relation(report.value, "dimensionless"),
            role=report.role,
            method=report.method,
            certainty=report.certainty,
            anchor_ids=report.anchor.ids,
        )
    if isinstance(report, T90):
        return NormalizedT90(
            value=_relation(report.value, "second"),
            energy_band=_range(report.energy_band, "kiloelectronvolt") if report.energy_band else None,
            statistical_level=_level(report.statistical_level),
            anchor_ids=report.anchor.ids,
        )
    return report


def normalize(report: Report, context: NormalizationContext | None = None) -> NormalizationResult:
    """Normalize one source report without inspecting its evidence strings.

    Args:
        report: Source-facing report returned by the extraction model.
        context: Date, reference times, and explicit normalization policies.

    Returns:
        The source report, optional normalized report, and structured issues.
    """
    context = context or NormalizationContext()
    try:
        normalized = _normalize(report, context)
    except (ValueError, OverflowError) as error:
        code = error.code if isinstance(error, _NormalizationError) else "invalid_value"
        return NormalizationResult(
            source=report,
            report=None,
            issues=[NormalizationIssue(code=code, message=str(error))],
        )
    return NormalizationResult(source=report, report=normalized, issues=[])
