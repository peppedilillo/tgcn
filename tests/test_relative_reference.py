"""Relative references resolve without guessing missing calendar components."""

from datetime import timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from _reported_samples import flux, magnitude
from gcn_circular_parser import normalized, reported
from gcn_circular_parser.units import UnitTime
from gcn_circular_tools._display import display_value


def token(text, segment_id=0):
    return reported.UnsignedNumericToken(text=text, segment_id=segment_id)


def integer(text):
    return reported.UnsignedIntegerToken(text=text, segment_id=0)


def clock():
    return reported.ClockTime(
        kind="time",
        hour=integer("23"),
        minute=integer("59"),
        second=token("59.123456789"),
        tz=None,
    )


def relative(offset=None, t0=None, direction="after"):
    return reported.RelativeTimeOffset(
        kind="relative",
        offset=None if offset is None else token(offset),
        offset_unit=None if offset is None else UnitTime.SECOND,
        direction=None if offset is None else direction,
        t0=t0,
    )


def normalize(value):
    source = magnitude(0).model_copy(update={"time": value})
    return normalized.normalize(source).time


@pytest.mark.parametrize("missing", ["offset", "offset_unit", "direction"])
def test_offset_components_are_all_present_or_absent(missing):
    values = relative("1").model_dump()
    values[missing] = None
    with pytest.raises(ValidationError):
        reported.RelativeTimeOffset(**values)


def test_old_relative_records_remain_readable():
    values = relative("1").model_dump(exclude={"t0"})
    assert normalize(reported.RelativeTimeOffset(**values)) == normalized.RelativeTime(offset=Decimal(1))


def test_bare_reference_without_timestamp_is_unresolved_zero():
    assert normalize(relative()) == normalized.RelativeTime(offset=Decimal(0))


@pytest.mark.parametrize("offset", [None, "0"])
def test_zero_resolves_even_an_incomplete_reference(offset):
    assert normalize(relative(offset, clock())) == normalized.CalendarTime(
        hour=23,
        minute=59,
        second=Decimal("59.123456789"),
    )


def test_clock_offset_preserves_submicrosecond_precision():
    assert normalize(relative("0.1", clock())).second == Decimal("59.223456789")


@pytest.mark.parametrize(
    ("hour", "offset", "direction"),
    [("23", "2", "after"), ("0", "86400", "before")],
)
def test_clock_rollover_preserves_reference(hour, offset, direction):
    reference = clock().model_copy(update={"hour": integer(hour)})
    result = normalize(relative(offset, reference, direction))
    assert isinstance(result, normalized.RelativeTime)
    assert result.t0.hour == int(hour)


def test_missing_seconds_are_not_assumed_zero():
    reference = clock().model_copy(update={"second": None})
    assert isinstance(normalize(relative("1", reference)), normalized.RelativeTime)


@pytest.mark.parametrize(
    ("date", "offset", "expected"),
    [
        ((2026, 12, 31), "2", (2027, 1, 1, 0, 0, "1.123456789")),
        ((2024, 3, 1), "-86400", (2024, 2, 29, 23, 59, "59.123456789")),
    ],
)
def test_calendar_offsets_cross_date_boundaries(date, offset, expected):
    reference = normalized.CalendarTime(
        year=date[0],
        month=date[1],
        day=date[2],
        hour=23,
        minute=59,
        second=Decimal("59.123456789"),
        timezone=timezone.utc,
    )
    result = normalized._resolve_relative_time(Decimal(offset), reference)
    assert result == normalized.CalendarTime(
        year=expected[0],
        month=expected[1],
        day=expected[2],
        hour=expected[3],
        minute=expected[4],
        second=Decimal(expected[5]),
        timezone=timezone.utc,
    )


@pytest.mark.parametrize(
    "reference",
    [
        reported.MJD(kind="mjd", value=token("51544.5")),
        reported.SecondsOfDay(kind="seconds_of_day", value=token("43200"), date=None, tz=None),
    ],
)
def test_reference_formats_share_existing_time_conversion(reference):
    result = normalize(relative("1", reference))
    assert (result.hour, result.minute, result.second) == (12, 0, Decimal(1))


def test_interval_resolves_bounds_without_deriving_duration():
    window = reported.TimeInterval(
        start=relative(None, clock()),
        end=relative("0.1", clock()),
        duration=None,
        duration_unit=None,
    )
    result = normalized.normalize(flux(0).model_copy(update={"integration_window": window}))
    assert result.integration_duration is None
    assert result.integration_bounds.end.second - result.integration_bounds.start.second == Decimal("0.1")


def test_reference_tokens_contribute_provenance():
    reference = reported.MJD(kind="mjd", value=token("51544.5", 7))
    source = magnitude(0).model_copy(update={"time": relative("1", reference)})
    assert 7 in reported.quantity_source_ids(source)


def test_calendar_reference_resolves_through_quantity_normalization():
    reference = reported.CalendarDatetime(
        kind="datetime",
        date=reported.CalendarDate(
            kind="date",
            year=integer("2026"),
            month=reported.MonthToken(text="12", value=12, segment_id=0),
            day=integer("31"),
        ),
        clock=clock(),
    )
    assert normalize(relative("2", reference)) == normalized.CalendarTime(
        year=2027,
        month=1,
        day=1,
        hour=0,
        minute=0,
        second=Decimal("1.123456789"),
    )


def test_nested_reference_is_included_in_cli_output():
    displayed = display_value(normalize(relative("2", clock())))
    assert displayed["t0"]["second"] == "59.123456789"
    assert displayed["offset_seconds"] == "2"


def test_calendar_overflow_retains_reference():
    reference = normalized.CalendarTime(year=9999, month=12, day=31, hour=23, minute=59, second=Decimal(59))
    assert normalized._resolve_relative_time(Decimal(2), reference) == normalized.RelativeTime(
        offset=Decimal(2), t0=reference
    )


def test_month_offset_uses_existing_julian_duration():
    reference = reported.MJD(kind="mjd", value=token("51544.5"))
    value = relative("1", reference).model_copy(update={"offset_unit": UnitTime.MONTH})
    assert normalize(value) == normalized.CalendarTime(
        year=2000, month=1, day=31, hour=22, minute=30, second=Decimal(0), timezone=timezone.utc
    )
