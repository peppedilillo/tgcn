"""Tests for foundational source-report value models."""

from typing import Literal

from openai.lib._pydantic import to_strict_json_schema
from pydantic import ValidationError
import pytest
from report_samples import scalar

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import Month
from gcn_circular_parser.reports import MonthToken
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import RelativeInstant
from gcn_circular_parser.reports import RotationAngle
from gcn_circular_parser.reports import SecondsOfDayInstant
from gcn_circular_parser.reports import TimeReference
from gcn_circular_parser.reports import TimeZone
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken
from gcn_circular_parser.reports import UnsignedScalarValue
from gcn_circular_parser.reports import UnstatedLevel
from gcn_circular_parser.reports import ValueInterval


def duration(text="1", unit="second") -> UnsignedScalarValue[UnitTime]:
    """Return a duration for time-model tests."""
    return UnsignedScalarValue[UnitTime](
        value=UnsignedNumericToken(text=text),
        unit=UnitTime(unit),
    )


def seconds_duration(text="1") -> UnsignedScalarValue[Literal[UnitTime.SECOND]]:
    """Return a seconds-only duration."""
    return UnsignedScalarValue[Literal[UnitTime.SECOND]](
        value=UnsignedNumericToken(text=text),
        unit=UnitTime.SECOND,
    )


def test_anchor_accepts_distinct_non_negative_ids():
    """An anchor retains distinct IDs, including zero."""
    anchor = Anchor(ids=[0, 3, 8])

    assert anchor.ids == [0, 3, 8]


def test_anchor_rejects_empty_ids():
    """An anchor needs at least one supporting segment ID."""
    with pytest.raises(ValidationError) as error:
        Anchor(ids=[])

    assert "ids" in str(error.value)


def test_anchor_rejects_negative_ids():
    """An anchor cannot refer to a negative segment ID."""
    with pytest.raises(ValidationError) as error:
        Anchor(ids=[-1])

    assert "ids" in str(error.value)


def test_anchor_rejects_duplicate_ids():
    """An anchor cannot refer to the same segment twice."""
    with pytest.raises(ValidationError) as error:
        Anchor(ids=[2, 2])

    assert "unique" in str(error.value)


@pytest.mark.parametrize("text", ["0", "42", "3.14", "2.", ".5", "+7", "-0.25", "1e3", "-2.5E-4"])
def test_numeric_token_preserves_valid_source_text(text):
    """A numeric token keeps its written spelling exactly."""
    token = NumericToken(text=text)

    assert token.text == text


@pytest.mark.parametrize("text", ["", "one", " 1", "1 ", "+", "-", "1e", "1e+"])
def test_numeric_token_rejects_non_numeric_source_text(text):
    """A numeric token rejects text that is not one complete number."""
    with pytest.raises(ValidationError) as error:
        NumericToken(text=text)

    assert "text" in str(error.value)


@pytest.mark.parametrize("text", ["08", "Aug"])
def test_month_token_keeps_source_text_and_normalized_value(text):
    """Numeric and named months share one normalized calendar value."""
    month = MonthToken(text=text, value=Month.AUGUST)

    assert month.text == text
    assert month.value is Month.AUGUST


def test_month_token_rejects_the_removed_source_form_field():
    """Month notation is retained in text rather than a separate field."""
    with pytest.raises(ValidationError):
        MonthToken(text="08", value=Month.AUGUST, kind="number")


def test_unstated_statistical_level_has_an_explicit_marker():
    """An unstated level is distinguishable from a missing level."""
    level = UnstatedLevel(kind="unstated")

    with pytest.raises(ValidationError):
        UnstatedLevel.model_validate({})

    assert level.model_dump() == {"kind": "unstated"}


def test_relation_requires_explicit_nullable_uncertainty():
    """A relation must state whether its source included an uncertainty."""
    payload = {"relation": "eq", "value": scalar("18", "second")}

    with pytest.raises(ValidationError) as error:
        RelationValue.model_validate(payload)

    relation = RelationValue.model_validate({**payload, "uncertainty": None})

    assert "uncertainty" in str(error.value)
    assert relation.uncertainty is None


@pytest.mark.parametrize("kind", ["eq", "approximate", "gt", "gte", "lt", "lte"])
def test_relation_preserves_each_relation_kind(kind):
    """A relation retains every supported written relation kind."""
    relation = RelationValue(relation=kind, value=scalar("1", "dimensionless"), uncertainty=None)

    assert relation.relation == kind


def test_numeric_range_rejects_two_missing_endpoints():
    """A numeric range cannot omit both boundaries."""
    with pytest.raises(ValidationError) as error:
        ValueInterval(start=None, end=None)

    assert "range start and end" in str(error.value)


@pytest.mark.parametrize(
    ("start", "end", "provided_endpoint"),
    [
        (None, scalar("500", "kiloelectronvolt"), "end"),
        (scalar("15", "kiloelectronvolt"), None, "start"),
    ],
)
def test_numeric_range_accepts_either_missing_endpoint(start, end, provided_endpoint):
    """A numeric range may retain a single written boundary."""
    value_range = ValueInterval(start=start, end=end)

    assert getattr(value_range, provided_endpoint) is not None


def test_timezone_retains_its_written_utc_meaning():
    """A timezone keeps both its spelling and normalized UTC meaning."""
    zone = TimeZone(text="UT", is_utc=True)

    assert zone.text == "UT"
    assert zone.is_utc is True


def test_timezone_requires_source_text():
    """An unstated timezone is represented by a null timezone field."""
    with pytest.raises(ValidationError) as error:
        TimeZone(text=None, is_utc=False)

    assert "text" in str(error.value)


def test_seconds_of_day_requires_seconds():
    """Seconds-of-day values use seconds rather than another unit."""
    instant = SecondsOfDayInstant(
        kind="seconds_of_day",
        value=seconds_duration("120"),
        date=None,
        tz=TimeZone(text="UTC", is_utc=True),
    )

    with pytest.raises(ValidationError) as error:
        SecondsOfDayInstant.model_validate(
            {
                "kind": "seconds_of_day",
                "value": duration("120", "minute").model_dump(),
                "date": None,
                "tz": TimeZone(text="UTC", is_utc=True).model_dump(),
            }
        )

    assert instant.value.unit is UnitTime.SECOND
    assert "second" in str(error.value)


def test_seconds_of_day_schema_exposes_the_seconds_only_unit():
    """The structured-output schema rejects other duration units directly."""
    schema = to_strict_json_schema(SecondsOfDayInstant)

    schema_text = str(schema)
    assert "second" in schema_text
    assert "minute" not in schema_text


@pytest.mark.parametrize(
    "unit",
    ["millisecond", "second", "kilosecond", "minute", "hour", "day", "month", "year"],
)
def test_relative_time_accepts_time_duration_units(unit):
    """Relative instants reuse the common time-duration units."""
    instant = RelativeInstant(
        kind="relative",
        offset=duration("1", unit),
        direction="after",
        reference=TimeReference(kind="trigger"),
    )

    assert instant.offset.unit.value == unit


def test_decimal_coordinates_require_degrees():
    """Decimal RA and Dec coordinates both use degrees."""
    coordinates = DecimalCoordinatePair(
        notation="decimal",
        ra=scalar("12.5", "degree"),
        dec=scalar("-4.2", "degree"),
    )

    with pytest.raises(ValidationError) as error:
        DecimalCoordinatePair(
            notation="decimal",
            ra=scalar("12.5", "arcminute"),
            dec=scalar("-4.2", "degree"),
        )

    assert coordinates.ra.unit.value == "degree"
    assert coordinates.dec.unit.value == "degree"
    assert "DEGREE" in str(error.value)


def test_position_angle_requires_degrees():
    """A position angle is written in degrees."""
    with pytest.raises(ValidationError) as error:
        RotationAngle(
            angle=scalar("90", "arcminute"),
            zero_direction="north",
            rotation="counterclockwise",
        )

    assert "DEGREE" in str(error.value)
