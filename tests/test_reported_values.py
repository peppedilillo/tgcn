"""Tests for foundational source-quantity value models."""

from decimal import Decimal

from pydantic import ValidationError
import pytest

from tgcn import reported
from tgcn import units


def token(text: str, segment_id: int = 0) -> reported.UnsignedNumericToken:
    """Return an unsigned numeric token."""
    return reported.UnsignedNumericToken(text=text, segment_id=segment_id)


def sexagesimal_pair(**changes) -> reported.SexagesimalCoordinatePair:
    """Return a valid sexagesimal coordinate pair with selected changes."""
    fields = {
        "notation": "sexagesimal",
        "ra_hour": reported.UnsignedIntegerToken(text="12", segment_id=0),
        "ra_minute": token("34"),
        "ra_second": token("56.7"),
        "dec_degree": reported.IntegerToken(text="+45", segment_id=0),
        "dec_arcminute": token("6"),
        "dec_arcsecond": token("7.8"),
    }
    fields.update(changes)
    return reported.SexagesimalCoordinatePair(**fields)


@pytest.mark.parametrize("segment_id", [-1, True, 1.5, "1"])
def test_token_rejects_invalid_segment_ids(segment_id):
    """A token requires one strict non-negative segment ID."""
    with pytest.raises(ValidationError):
        reported.NumericToken(text="1", segment_id=segment_id)


@pytest.mark.parametrize(
    ("token_type", "fields"),
    [
        (reported.MonthToken, {"value": reported.Month.JANUARY}),
        (reported.TimeZone, {"is_ut": True}),
    ],
)
def test_tokens_reject_empty_text(token_type, fields):
    """Every source token requires nonempty text."""
    with pytest.raises(ValidationError, match="at least 1 character"):
        token_type(text="", segment_id=0, **fields)


@pytest.mark.parametrize(
    "text", ["2.", "23.", "1.E+3", "23.e3", "23", "23.0", ".5", "-23", "+23", "-.5", "1.2e-13", "1.20E+03", "\u221223", "1.2e\u221213"]
)
def test_numeric_token_preserves_valid_source_text(text):
    """A numeric token keeps decimal and scientific spelling exactly."""
    assert reported.NumericToken(text=text, segment_id=3).text == text


@pytest.mark.parametrize("text", ["one", " 1", "1 ", "+", "-", ".e1"])
def test_numeric_token_rejects_non_numeric_source_text(text):
    """A numeric token rejects text that is not one complete number."""
    with pytest.raises(ValidationError, match="text"):
        reported.NumericToken(text=text, segment_id=0)


@pytest.mark.parametrize("text", ["2.", "23.", "1.E+3", "23.e3", "23", "23.0", ".5", "1.2e-13", "1.20E+03"])
def test_unsigned_numeric_token_accepts_unsigned_scientific_notation(text):
    """An unsigned token permits exponents but not a leading sign."""
    assert token(text).text == text


@pytest.mark.parametrize("token_type", [reported.NumericToken, reported.UnsignedNumericToken])
@pytest.mark.parametrize("text", [".", "1e", "1e+", ""])
def test_numeric_tokens_reject_incomplete_source_text(token_type, text):
    """Numeric tokens require a complete decimal or scientific spelling."""
    with pytest.raises(ValidationError, match="text"):
        token_type(text=text, segment_id=0)


@pytest.mark.parametrize("text", ["-23", "+23", "-.5", "\u221223"])
def test_unsigned_numeric_token_rejects_a_sign(text):
    """An unsigned token cannot hide direction or relation in its text."""
    with pytest.raises(ValidationError, match="text"):
        token(text)


@pytest.mark.parametrize("text", ["0", "+12", "-04", "\u221204"])
def test_integer_token_accepts_signed_integers(text):
    """A scale token may retain its explicitly written integer sign."""
    assert reported.IntegerToken(text=text, segment_id=0).text == text


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        (reported.NumericToken(text="\u221225.9045", segment_id=0), Decimal("-25.9045")),
        (reported.UnsignedNumericToken(text="1.2e\u221213", segment_id=0), Decimal("1.2e-13")),
        (reported.IntegerToken(text="\u221210", segment_id=0), Decimal("-10")),
    ],
)
def test_number_tokens_read_a_unicode_minus_as_negative(token, expected):
    """A Unicode minus sign stays in the token text but reads like `-`."""
    assert token.as_decimal() == expected


def test_integer_token_reads_as_an_int():
    """Integer tokens also read as Python integers, keeping their sign."""
    assert reported.IntegerToken(text="\u221207", segment_id=0).as_int() == -7


def test_calendar_date_rejects_days_outside_the_calendar_range():
    """Calendar days must fall between one and thirty-one."""
    fields = {
        "kind": "date",
        "year": reported.UnsignedIntegerToken(text="2026", segment_id=0),
        "month": reported.MonthToken(text="01", value=reported.Month.JANUARY, segment_id=0),
    }

    for day in ("0", "32"):
        with pytest.raises(ValidationError, match="calendar day"):
            reported.CalendarDate(day=reported.UnsignedIntegerToken(text=day, segment_id=0), **fields)


def test_energy_band_requires_a_boundary():
    """An energy band cannot omit both boundaries."""
    with pytest.raises(ValidationError, match="start and end"):
        reported.EnergyBand(start=None, start_unit=None, end=None, end_unit=None)


# this behaviour is taken for guaranted by `normalized.normalize_energy_band`
@pytest.mark.parametrize(
    ("start", "start_unit", "end", "end_unit"),
    [
        (token("15"), None, token("30"), units.UnitEnergy.KILOELECTRONVOLT),
        (None, units.UnitEnergy.MEGAELECTRONVOLT, token("30"), units.UnitEnergy.KILOELECTRONVOLT),
        (token("15"), units.UnitEnergy.KILOELECTRONVOLT, token("30"), None),
        (token("15"), units.UnitEnergy.KILOELECTRONVOLT, None, units.UnitEnergy.MEGAELECTRONVOLT),
    ],
)
def test_energy_band_requires_each_value_and_unit_together(start, start_unit, end, end_unit):
    """An endpoint cannot lose either its numeric token or unit."""
    with pytest.raises(ValidationError):
        reported.EnergyBand(start=start, start_unit=start_unit, end=end, end_unit=end_unit)


@pytest.mark.parametrize(("start", "end"), [("0.5", "0.002"), ("1", "0.001")])
def test_energy_band_accepts_ordered_or_equal_mixed_unit_endpoints(start, end):
    start_token = token(start, segment_id=1)
    end_token = token(end, segment_id=2)
    band = reported.EnergyBand(
        start=start_token,
        start_unit=units.UnitEnergy.KILOELECTRONVOLT,
        end=end_token,
        end_unit=units.UnitEnergy.MEGAELECTRONVOLT,
    )

    assert band.start == start_token
    assert band.end == end_token
    assert band.start_unit is units.UnitEnergy.KILOELECTRONVOLT
    assert band.end_unit is units.UnitEnergy.MEGAELECTRONVOLT


def test_energy_band_rejects_reversed_mixed_unit_endpoints():
    with pytest.raises(ValidationError, match="Energy band start"):
        reported.EnergyBand(
            start=token("0.002"),
            start_unit=units.UnitEnergy.MEGAELECTRONVOLT,
            end=token("0.5"),
            end_unit=units.UnitEnergy.KILOELECTRONVOLT,
        )


@pytest.mark.parametrize(("low", "high"), [("4820", "5.33"), ("1000", "1")])
def test_frequency_range_accepts_ordered_or_equal_mixed_unit_endpoints(low, high):
    start = reported.Frequency(value=token(low), unit=units.UnitFrequency.MEGAHERTZ)
    end = reported.Frequency(value=token(high), unit=units.UnitFrequency.GIGAHERTZ)

    frequency = reported.FrequencyRange(start=start, end=end)

    assert (frequency.start, frequency.end) == (start, end)


def test_frequency_range_rejects_reversed_mixed_unit_endpoints():
    start = reported.Frequency(value=token("5.33"), unit=units.UnitFrequency.GIGAHERTZ)
    end = reported.Frequency(value=token("4820"), unit=units.UnitFrequency.MEGAHERTZ)

    with pytest.raises(ValidationError, match="Frequency range start"):
        reported.FrequencyRange(start=start, end=end)


def test_timezone_retains_its_written_ut_meaning():
    """A timezone keeps both its spelling and normalized UT meaning."""
    zone = reported.TimeZone(text="UT", is_ut=True, segment_id=4)

    assert zone.text == "UT"
    assert zone.is_ut is True


def test_clock_time_allows_omitted_seconds():
    """A source written only to the minute does not gain synthetic seconds."""
    clock = reported.ClockTime(
        kind="time",
        hour=reported.UnsignedIntegerToken(text="18", segment_id=4),
        minute=reported.UnsignedIntegerToken(text="24", segment_id=4),
        second=None,
        tz=None,
    )

    assert clock.second is None


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [("hour", "24", "clock hour"), ("minute", "60", "clock minute"), ("second", "60", "clock second")],
)
def test_clock_time_rejects_out_of_range_components(field, value, message):
    """Clock components stay within one day."""
    fields = {
        "kind": "time",
        "hour": reported.UnsignedIntegerToken(text="03", segment_id=0),
        "minute": reported.UnsignedIntegerToken(text="04", segment_id=0),
        "second": token("05"),
        "tz": None,
    }
    fields[field] = token(value) if field == "second" else reported.UnsignedIntegerToken(text=value, segment_id=0)

    with pytest.raises(ValidationError, match=message):
        reported.ClockTime(**fields)


def test_seconds_of_day_rejects_the_next_midnight():
    """Seconds of day end immediately before 86400, including in exponent form."""
    with pytest.raises(ValidationError, match="seconds of day"):
        reported.SecondsOfDay(kind="seconds_of_day", value=token("8.64e4"), date=None, tz=None)


def test_relative_time_accepts_time_duration_units():
    """Relative instants accept every current time unit."""
    instant = reported.RelativeTimeOffset(
        kind="relative",
        offset=token("1"),
        offset_unit=units.UnitTime.MONTH,
        direction="after",
    )

    assert instant.offset_unit is units.UnitTime.MONTH


def test_relative_time_keeps_direction_without_a_named_reference():
    """A relative offset preserves an absent reference timestamp."""
    instant = reported.RelativeTimeOffset(
        kind="relative",
        offset=token("8.7"),
        offset_unit=units.UnitTime.SECOND,
        direction="after",
    )

    assert instant.model_dump(mode="json") == {
        "kind": "relative",
        "offset": {"text": "8.7", "segment_id": 0},
        "offset_unit": "second",
        "direction": "after",
        "t0": None,
    }


def test_time_interval_accepts_a_duration_without_bounds():
    """A search-bin duration does not imply either interval bound."""
    interval = reported.TimeInterval(
        start=None,
        end=None,
        duration=token("10"),
        duration_unit=units.UnitTime.SECOND,
    )

    assert interval.duration.text == "10"


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (None, None, "cannot be empty"),
        (
            reported.RelativeTimeOffset(
                kind="relative",
                offset=token("8.7"),
                offset_unit=units.UnitTime.SECOND,
                direction="after",
            ),
            None,
            "start requires",
        ),
        (
            None,
            reported.RelativeTimeOffset(
                kind="relative",
                offset=token("100"),
                offset_unit=units.UnitTime.SECOND,
                direction="after",
            ),
            "end requires",
        ),
    ],
)
def test_time_interval_rejects_incomplete_bounds(start, end, message):
    """A bound needs another bound or a duration."""
    with pytest.raises(ValidationError, match=message):
        reported.TimeInterval(start=start, end=end, duration=None, duration_unit=None)


@pytest.mark.parametrize(
    ("start", "end", "duration", "duration_unit"),
    [
        (None, None, token("10"), None),
        (
            reported.RelativeTimeOffset(
                kind="relative",
                offset=token("8.7"),
                offset_unit=units.UnitTime.SECOND,
                direction="before",
            ),
            reported.RelativeTimeOffset(
                kind="relative",
                offset=token("100"),
                offset_unit=units.UnitTime.SECOND,
                direction="after",
            ),
            None,
            units.UnitTime.SECOND,
        ),
    ],
)
def test_time_interval_requires_duration_and_unit_together(start, end, duration, duration_unit):
    """An integration duration and its unit must be supplied together."""
    with pytest.raises(ValidationError, match="duration unit"):
        reported.TimeInterval(start=start, end=end, duration=duration, duration_unit=duration_unit)


@pytest.mark.parametrize(("value", "message"), [("0", "percentage"), ("100.1", "percentage")])
def test_percent_rejects_invalid_ranges(value, message):
    """Percentages must be positive and bounded."""
    with pytest.raises(ValidationError, match=message):
        reported.Percent(kind="percent", value=token(value))


@pytest.mark.parametrize("value", ["one", "two", "three", "four", "five"])
def test_sigma_level_accepts_supported_spelled_values(value):
    """A sigma level may retain a supported written number without a token."""
    level = reported.SigmaLevel(kind="sigma", value=value)

    assert level.value == value


@pytest.mark.parametrize("value", ["zero", "six", token("0")])
def test_sigma_level_rejects_unsupported_or_nonpositive_values(value):
    """Sigma levels reject unsupported words and numeric zero."""
    with pytest.raises(ValidationError, match="sigma level|value"):
        reported.SigmaLevel(kind="sigma", value=value)


@pytest.mark.parametrize(
    ("ra", "dec", "message"),
    [("360", "0", "right ascension"), ("0", "90.1", "declination")],
)
def test_decimal_coordinates_reject_out_of_range_values(ra, dec, message):
    """Decimal coordinates enforce the RA and declination domains."""
    with pytest.raises(ValidationError, match=message):
        reported.DecimalCoordinatePair(
            notation="decimal",
            ra=reported.NumericToken(text=ra, segment_id=0),
            dec=reported.NumericToken(text=dec, segment_id=0),
        )


def test_sexagesimal_coordinates_serialize_named_components():
    """Sexagesimal fields identify each component and its coordinate axis."""
    assert sexagesimal_pair().model_dump(mode="json") == {
        "notation": "sexagesimal",
        "ra_hour": {"text": "12", "segment_id": 0},
        "ra_minute": {"text": "34", "segment_id": 0},
        "ra_second": {"text": "56.7", "segment_id": 0},
        "dec_degree": {"text": "+45", "segment_id": 0},
        "dec_arcminute": {"text": "6", "segment_id": 0},
        "dec_arcsecond": {"text": "7.8", "segment_id": 0},
    }


def test_sexagesimal_coordinates_allow_omitted_seconds():
    """Minutes may be the final, fractional sexagesimal components."""
    pair = sexagesimal_pair(
        ra_minute=token("34.5"),
        ra_second=None,
        dec_degree=reported.IntegerToken(text="45", segment_id=0),
        dec_arcminute=token("6.25"),
        dec_arcsecond=None,
    )

    assert pair.ra_second is None
    assert pair.dec_degree.text == "45"
    assert pair.dec_arcsecond is None


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("ra_hour", "24", "right ascension hour"),
        ("ra_minute", "60", "sexagesimal minute"),
        ("ra_second", "60", "sexagesimal second"),
        ("dec_degree", "91", "declination degree"),
        ("dec_arcminute", "60", "sexagesimal minute"),
        ("dec_arcsecond", "60", "sexagesimal second"),
    ],
)
def test_sexagesimal_coordinates_reject_out_of_range_components(field, value, message):
    """Every sexagesimal component stays within its coordinate domain."""
    component = (
        reported.IntegerToken(text=value, segment_id=0)
        if field == "dec_degree"
        else (reported.UnsignedIntegerToken(text=value, segment_id=0) if field == "ra_hour" else token(value))
    )

    with pytest.raises(ValidationError, match=message):
        sexagesimal_pair(**{field: component})


@pytest.mark.parametrize(
    ("minute_field", "second_field", "message"),
    [
        ("ra_minute", "ra_second", "right ascension minute"),
        ("dec_arcminute", "dec_arcsecond", "declination arcminute"),
    ],
)
def test_sexagesimal_coordinates_require_integral_minutes_before_seconds(minute_field, second_field, message):
    """A minute component with a following second cannot be fractional."""
    with pytest.raises(ValidationError, match=message):
        sexagesimal_pair(**{minute_field: token("1.5"), second_field: token("2")})


def test_sexagesimal_declination_rejects_offsets_beyond_a_pole():
    """A declination at 90 degrees cannot extend past the celestial pole."""
    with pytest.raises(ValidationError, match="declination at 90 degrees"):
        sexagesimal_pair(dec_degree=reported.IntegerToken(text="-90", segment_id=0), dec_arcsecond=token("0.1"))


def test_quantity_source_ids_collects_nested_token_sources():
    """Quantity source IDs are derived from all nested tokens."""
    pair = sexagesimal_pair(ra_second=token("56.7", segment_id=2), dec_arcsecond=token("7.8", segment_id=4))
    quantity = reported.Localization(
        instruments=[],
        value=reported.LocalizationPoint(kind="point", position=reported.SkyPosition(representations=[pair])),
    )

    assert reported.quantity_source_ids(quantity) == frozenset({0, 2, 4})


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            token("3"),
            [(token("3"), ())],
            id="standalone-token",
        ),
        pytest.param(
            reported.DetectionTime(
                instruments=[],
                value=reported.MJD(kind="mjd", value=token("60000")),
            ),
            [(token("60000"), (reported.DetectionTime, reported.MJD))],
            id="detection-time",
        ),
        pytest.param(
            reported.Redshift(
                instruments=[],
                value=token("1.2"),
                uncertainty=reported.SymmetricUncertainty(
                    kind="symmetric",
                    magnitude=token("0.1"),
                ),
                method=None,
            ),
            [
                (token("1.2"), (reported.Redshift,)),
                (token("0.1"), (reported.Redshift, reported.SymmetricUncertainty)),
            ],
            id="measurement-with-uncertainty",
        ),
    ],
)
def test_token_iterator_reports_parent_chains(value, expected):
    """Each token carries its own parent chain, outermost first."""
    assert list(reported.iter_quantity_token(value)) == expected


def test_token_iterator_reports_ancestor_types_in_order():
    """The path includes all enclosing models, excluding the token itself."""
    pair = sexagesimal_pair()
    quantity = reported.Localization(
        instruments=[],
        value=reported.LocalizationPoint(kind="point", position=reported.SkyPosition(representations=[pair])),
    )

    first_token, parents = next(reported.iter_quantity_token(quantity))

    assert first_token is pair.ra_hour
    assert parents == (
        reported.Localization,
        reported.LocalizationPoint,
        reported.SkyPosition,
        reported.SexagesimalCoordinatePair,
    )


@pytest.mark.parametrize("container", [list, tuple, lambda items: dict(enumerate(items))])
def test_token_iterator_keeps_container_siblings_independent(container):
    """Containers add no ancestor types and siblings do not share ancestry."""
    uncertainty_token = token("2")
    ordinary_token = token("17")
    uncertainty = reported.SymmetricUncertainty(kind="symmetric", magnitude=uncertainty_token)

    result = list(reported.iter_quantity_token(container([uncertainty, ordinary_token])))

    assert result == [
        (uncertainty_token, (reported.SymmetricUncertainty,)),
        (ordinary_token, ()),
    ]
