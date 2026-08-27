"""Tests for foundational source-report value models."""

from pydantic import ValidationError
import pytest
from report_samples import scalar

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import NumericRange
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import PositionAngle
from gcn_circular_parser.reports import RelationValue
from gcn_circular_parser.reports import RelativeInstant
from gcn_circular_parser.reports import SecondsOfDayInstant
from gcn_circular_parser.reports import SourceTimeZone
from gcn_circular_parser.reports import TimeReference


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


def test_relation_requires_explicit_nullable_uncertainty():
    """A relation must state whether its source included an uncertainty."""
    payload = {"kind": "eq", "value": scalar("18", "second").model_dump()}

    with pytest.raises(ValidationError) as error:
        RelationValue.model_validate(payload)

    relation = RelationValue.model_validate({**payload, "uncertainty": None})

    assert "uncertainty" in str(error.value)
    assert relation.uncertainty is None


@pytest.mark.parametrize("kind", ["eq", "approximate", "gt", "gte", "lt", "lte"])
def test_relation_preserves_each_relation_kind(kind):
    """A relation retains every supported written relation kind."""
    relation = RelationValue(kind=kind, value=scalar("1", "dimensionless"), uncertainty=None)

    assert relation.kind == kind


def test_numeric_range_rejects_two_missing_endpoints():
    """A numeric range cannot omit both boundaries."""
    with pytest.raises(ValidationError) as error:
        NumericRange(start=None, end=None)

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
    value_range = NumericRange(start=start, end=end)

    assert getattr(value_range, provided_endpoint) is not None


def test_unstated_timezone_rejects_source_text():
    """An unstated timezone cannot claim written timezone text."""
    with pytest.raises(ValidationError) as error:
        SourceTimeZone(kind="unstated", text="UTC")

    assert "unstated timezone" in str(error.value)


def test_offset_timezone_requires_source_text():
    """A numeric timezone offset must retain its source text."""
    with pytest.raises(ValidationError) as error:
        SourceTimeZone(kind="offset", text=None)

    assert "offset" in str(error.value)


def test_seconds_of_day_requires_seconds():
    """Seconds-of-day values use seconds rather than another unit."""
    instant = SecondsOfDayInstant(
        kind="seconds_of_day",
        value=scalar("120", "second"),
        date=None,
        zone=SourceTimeZone(kind="utc", text="UTC"),
    )

    with pytest.raises(ValidationError) as error:
        SecondsOfDayInstant(
            kind="seconds_of_day",
            value=scalar("120", "minute"),
            date=None,
            zone=SourceTimeZone(kind="utc", text="UTC"),
        )

    assert instant.value.unit.kind == "second"
    assert "seconds-of-day" in str(error.value)


@pytest.mark.parametrize(
    "unit, is_time_unit",
    [("second", True), ("minute", True), ("hour", True), ("day", True), ("degree", False)],
)
def test_relative_time_requires_a_time_unit(unit, is_time_unit):
    """Relative times accept only source units that measure time."""
    arguments = {
        "kind": "relative",
        "offset": scalar("1", unit),
        "direction": "after",
        "reference": TimeReference(kind="trigger"),
    }

    if is_time_unit:
        assert RelativeInstant(**arguments).offset.unit.kind == unit
    else:
        with pytest.raises(ValidationError) as error:
            RelativeInstant(**arguments)

        assert "relative time" in str(error.value)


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

    assert coordinates.ra.unit.kind == "degree"
    assert coordinates.dec.unit.kind == "degree"
    assert "decimal coordinates" in str(error.value)


def test_position_angle_requires_degrees():
    """A position angle is written in degrees."""
    with pytest.raises(ValidationError) as error:
        PositionAngle(
            angle=scalar("90", "arcminute"),
            zero_direction="north",
            rotation="counterclockwise",
        )

    assert "position angle" in str(error.value)
