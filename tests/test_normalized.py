"""Tests for normalized scientific quantities."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from decimal import Decimal
from decimal import Inexact
from decimal import localcontext

from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import flux
from _reported_samples import localization
from _reported_samples import magnitude
from _reported_samples import redshift
from pydantic import ValidationError
import pytest

from tgcn import instruments
from tgcn import normalized
from tgcn import reported
from tgcn import units
from tgcn.segmenter import Segment


def test_all_top_level_quantities_expose_empty_reference_without_segments():
    sources = [
        localization(0),
        event_time(0),
        event_duration(0),
        event_duration(0, definition="t50"),
        magnitude(0),
        magnitude(0, is_upper_limit=True),
        redshift(0),
        flux(0),
        flux(0, kind="upper_limit"),
        fluence(0),
    ]

    assert all(normalized.normalize(source).references == () for source in sources)


def test_normalize_sorts_and_deduplicates_supporting_segment_spans():
    source = magnitude(3)
    source.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric", magnitude=reported.UnsignedNumericToken(text="0.2", segment_id=1)
    )
    source.confidence_level = reported.Percent(
        kind="percent", value=reported.UnsignedNumericToken(text="90", segment_id=4)
    )
    segments = [
        Segment(id=3, value="value", kind="other", reference=(20, 30)),
        Segment(id=4, value="confidence", kind="other", reference=(4, 9)),
        Segment(id=1, value="uncertainty", kind="other", reference=(4, 9)),
    ]

    result = normalized.normalize(source, segments=segments)

    assert reported.quantity_source_ids(source) == {1, 3, 4}
    assert result.references == ((4, 9), (20, 30))


def test_multiple_tokens_in_one_segment_produce_one_reference():
    source = magnitude(0)
    source.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric", magnitude=reported.UnsignedNumericToken(text="0.2", segment_id=0)
    )

    segment = Segment(id=0, value="measurement", kind="other", reference=(5, 16))
    result = normalized.normalize(source, segments=[segment])

    assert result.references == ((5, 16),)


def test_normalize_rejects_unresolved_source_ids():
    with pytest.raises(ValueError, match="unknown segment IDs: \\[0\\]"):
        normalized.normalize(redshift(0), segments=[])


def test_upper_limit_exposes_its_contained_quantity_reference():
    segment = Segment(id=0, value="limit", kind="other", reference=(12, 17))

    limit = normalized.normalize(magnitude(0, is_upper_limit=True), segments=[segment])

    assert isinstance(limit, normalized.UpperLimit)
    assert limit.references == limit.quantity.references == ((12, 17),)
    assert "references" not in vars(limit)
    other = normalized.normalize(
        magnitude(0, is_upper_limit=True),
        segments=[Segment(id=0, value="another limit", kind="other", reference=(30, 43))],
    )
    assert limit != other
    assert len({limit, other}) == 2


def test_map_optional_skips_transform_for_absent_value():
    """An absent value never reaches the conversion function."""

    def unexpected_transform(value):
        pytest.fail("The transform must not run for an absent value.")

    assert normalized._mopt(None, unexpected_transform) is None


def test_map_optional_transforms_zero():
    """Zero is a present value and must be converted."""
    assert normalized._mopt(0, str) == "0"


def test_map_optional_propagates_conversion_errors():
    """Failed conversions remain errors rather than becoming missing values."""
    error = ValueError("Conversion failed")

    def failing_transform(value):
        raise error

    with pytest.raises(ValueError) as caught:
        normalized._mopt(1, failing_transform)

    assert caught.value is error


def make_redshift(**changes) -> reported.Redshift:
    """Return a valid reported redshift with selected changes."""
    fields = redshift(0).model_dump()
    fields.update(changes)
    return reported.Redshift(**fields)


def make_duration(**changes) -> reported.Duration:
    """Return a valid reported duration with selected changes."""
    fields = event_duration(0).model_dump()
    fields.update(changes)
    return reported.Duration(**fields)


def token(text: str) -> reported.UnsignedNumericToken:
    """Return one unsigned numeric source token."""
    return reported.UnsignedNumericToken(text=text, segment_id=0)


def make_magnitude(**changes) -> reported.ApparentMagnitude:
    """Return a reported magnitude with selected observation attributes."""
    fields = magnitude(0).model_dump()
    fields.update(changes)
    return reported.ApparentMagnitude(**fields)


def make_flux(**changes) -> reported.HEFlux:
    """Return a reported flux with selected changes."""
    fields = flux(0).model_dump()
    fields.update(changes)
    return reported.HEFlux(**fields)


def make_fluence(**changes) -> reported.HEFluence:
    """Return a reported fluence with selected changes."""
    fields = fluence(0).model_dump()
    fields.update(changes)
    return reported.HEFluence(**fields)


def relative_time(text: str, direction: str = "after") -> reported.RelativeTimeOffset:
    """Return an event-relative offset in seconds."""
    return reported.RelativeTimeOffset(
        kind="relative",
        offset=token(text),
        offset_unit=units.UnitTime.SECOND,
        direction=direction,
    )


def numeric_token(text: str) -> reported.NumericToken:
    """Return one signed numeric source token."""
    return reported.NumericToken(text=text, segment_id=0)


def decimal_pair(ra: str, dec: str) -> reported.DecimalCoordinatePair:
    """Return one decimal coordinate pair."""
    return reported.DecimalCoordinatePair(
        notation="decimal",
        ra=numeric_token(ra),
        dec=numeric_token(dec),
    )


def sexagesimal_pair(**changes) -> reported.SexagesimalCoordinatePair:
    """Return one sexagesimal coordinate pair with selected changes."""
    fields = {
        "notation": "sexagesimal",
        "ra_hour": reported.UnsignedIntegerToken(text="12", segment_id=0),
        "ra_minute": token("30"),
        "ra_second": token("0"),
        "dec_degree": reported.IntegerToken(text="-00", segment_id=0),
        "dec_arcminute": token("30"),
        "dec_arcsecond": token("0"),
    }
    fields.update(changes)
    return reported.SexagesimalCoordinatePair(**fields)


def sky_position(*pairs: reported.CoordinatePair) -> reported.SkyPosition:
    """Return a position containing the supplied representations."""
    return reported.SkyPosition(representations=list(pairs))


def normalized_localization(value: reported.LocalizationRepresentation) -> normalized.Localization:
    """Normalize one localization representation."""
    result = normalized.normalize(
        reported.Localization(
            value=value,
            instruments=[instruments.Instrument.TELESCOPE_LIVERPOOL],
        )
    )
    assert isinstance(result, normalized.Localization)
    return result


def test_normalize_magnitude_limit_wraps_the_same_scientific_information():
    """Limit interpretation changes the wrapper, not the reported attributes."""
    measurement = make_magnitude(
        value=reported.NumericToken(text="2.15e1", segment_id=0),
        band="r",
        system=reported.PhotometricSystem(kind="ab"),
        time=event_time(0).value,
        time_role="midpoint",
        confidence_level=reported.SigmaLevel(kind="sigma", value=token("5")),
        instruments=[instruments.Instrument.TELESCOPE_LIVERPOOL],
    )
    expected = normalized.normalize(measurement)
    limit = normalized.normalize(make_magnitude(**{**measurement.model_dump(), "kind": "upper_limit"}))

    assert isinstance(expected, normalized.Magnitude)
    assert expected.value == Decimal("21.5")
    assert isinstance(expected.value, Decimal)
    assert isinstance(limit, normalized.UpperLimit)
    assert limit.quantity == expected


@pytest.mark.parametrize("field", ["err_lower", "err_upper"])
def test_measurement_requires_both_errors(field):
    with pytest.raises(ValidationError, match="must be supplied together"):
        normalized.Redshift(value=Decimal("1"), method=None, instruments=(), **{field: Decimal("0")})


@pytest.mark.parametrize("error", ["-0.1", "NaN", "Infinity"])
@pytest.mark.parametrize("field", ["err_lower", "err_upper"])
def test_measurement_requires_finite_non_negative_errors(field, error):
    errors = {"err_lower": Decimal("0"), "err_upper": Decimal("0")}
    errors[field] = Decimal(error)

    with pytest.raises(ValidationError, match=field):
        normalized.Redshift(value=Decimal("1"), method=None, instruments=(), **errors)


def test_normalize_magnitude_preserves_missing_attributes():
    """Absent observation information stays absent rather than inferred."""
    result = normalized.normalize(magnitude(0))

    assert result == normalized.Magnitude(
        value=Decimal("20.1"),
        band=None,
        system=None,
        time=None,
        time_role=None,
        confidence=None,
        instruments=(),
    )


@pytest.mark.parametrize(
    ("uncertainty", "expected"),
    [
        (
            reported.SymmetricUncertainty(kind="symmetric", magnitude=token("0.02")),
            (Decimal("0.02"), Decimal("0.02")),
        ),
        (
            reported.AsymmetricUncertainty(kind="asymmetric", upper=token("0.03"), lower=token("0.01")),
            (Decimal("0.01"), Decimal("0.03")),
        ),
    ],
)
def test_normalize_magnitude_preserves_uncertainty(uncertainty, expected):
    """Magnitude uncertainty retains its magnitudes without unit scaling."""
    result = normalized.normalize(make_magnitude(uncertainty=uncertainty))

    assert (result.err_lower, result.err_upper) == expected


@pytest.mark.parametrize("system", ["ab", "vega"])
def test_normalize_magnitude_preserves_band_and_system(system):
    """Normalization does not transform photometric bands or systems."""
    result = normalized.normalize(make_magnitude(band="Rc", system=reported.PhotometricSystem(kind=system)))

    assert result.band == "Rc"
    assert result.system == system


@pytest.mark.parametrize("kind", ["percent", "sigma"])
def test_normalize_magnitude_preserves_confidence_level(kind):
    """Percent and sigma levels remain distinct interpretations."""
    level_type = reported.Percent if kind == "percent" else reported.SigmaLevel
    result = normalized.normalize(make_magnitude(confidence_level=level_type(kind=kind, value=token("3"))))

    assert result.confidence == normalized.Confidence(kind=kind, value=Decimal("3"))


@pytest.mark.parametrize(
    ("word", "value"),
    [
        ("one", Decimal("1")),
        ("two", Decimal("2")),
        ("three", Decimal("3")),
        ("four", Decimal("4")),
        ("five", Decimal("5")),
    ],
)
def test_normalize_spelled_sigma_levels(word, value):
    """Spelled-out sigma levels become their numerical confidence values."""
    result = normalized.normalize(make_magnitude(confidence_level=reported.SigmaLevel(kind="sigma", value=word)))

    assert result.confidence == normalized.Confidence(kind="sigma", value=value)


def test_normalize_magnitude_preserves_instrument_members():
    """Multiple observing instruments remain enum members in a tuple."""
    members = [instruments.Instrument.TELESCOPE_LIVERPOOL, instruments.Instrument.TELESCOPE_VLT]
    result = normalized.normalize(make_magnitude(instruments=members))

    assert result.instruments == tuple(members)


@pytest.mark.parametrize("role", [None, "start", "midpoint"])
def test_normalize_magnitude_preserves_observation_role(role):
    """An observation's start or midpoint role is not changed by conversion."""
    result = normalized.normalize(make_magnitude(time=event_time(0).value, time_role=role))

    assert result.time_role == role


@pytest.mark.parametrize(
    ("value", "unit", "direction", "expected"),
    [
        ("1.5", units.UnitTime.HOUR, "after", "5400"),
        ("1.5", units.UnitTime.MINUTE, "before", "-90"),
        ("0", units.UnitTime.SECOND, "before", "0"),
        ("0", units.UnitTime.SECOND, "after", "0"),
        ("0.5", units.UnitTime.DAY, "after", "43200"),
        ("1", units.UnitTime.MONTH, "after", "2629800"),
        ("1", units.UnitTime.YEAR, "before", "-31557600"),
    ],
)
def test_normalize_magnitude_relative_time(value, unit, direction, expected):
    """Offsets retain their direction using the fixed Julian unit convention."""
    relative = reported.RelativeTimeOffset(kind="relative", offset=token(value), offset_unit=unit, direction=direction)
    result = normalized.normalize(make_magnitude(time=relative))

    assert result.time == normalized.TimeRelative(offset=Decimal(expected))


@pytest.mark.parametrize("kind", ["datetime", "date", "time", "seconds_of_day", "mjd"])
def test_normalize_magnitude_calendar_representations(kind):
    """All absolute observation formats enter the common calendar model."""
    calendar = event_time(0).value
    values = {
        "datetime": calendar,
        "date": calendar.date,
        "time": calendar.clock,
        "seconds_of_day": reported.SecondsOfDay(kind="seconds_of_day", value=token("11045"), date=None, tz=None),
        "mjd": reported.MJD(kind="mjd", value=token("51544.5")),
    }
    expected = {
        "datetime": normalized.TimePoint(
            year=2026, month=1, day=2, hour=3, minute=4, second=Decimal("5"), timezone=timezone.utc
        ),
        "date": normalized.TimePoint(year=2026, month=1, day=2),
        "time": normalized.TimePoint(hour=3, minute=4, second=Decimal("5"), timezone=timezone.utc),
        "seconds_of_day": normalized.TimePoint(hour=3, minute=4, second=Decimal("5")),
        "mjd": normalized.TimePoint(
            year=2000, month=1, day=1, hour=12, minute=0, second=Decimal("0"), timezone=timezone.utc
        ),
    }

    result = normalized.normalize(make_magnitude(time=values[kind]))

    assert result.time == expected[kind]


def test_timepoint_is_complete_without_timezone():
    """Midnight is a complete timestamp even without a timezone."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=0, minute=0, second=Decimal(0))

    assert point.is_complete


def test_timepoint_is_incomplete_without_date():
    """A clock time alone lacks a date."""
    point = normalized.TimePoint(hour=3, minute=4, second=Decimal(0))

    assert not point.is_complete


def test_timepoint_is_incomplete_without_seconds():
    """Unstated seconds leave a timestamp incomplete."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=3, minute=4)

    assert not point.is_complete


@pytest.mark.parametrize(("second", "microseconds"), [("5", 0), ("5.123456", 123456)])
def test_timepoint_datetime_converts_seconds(second, microseconds):
    """Convert whole and fractional seconds to a naive datetime."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=3, minute=4, second=Decimal(second))

    assert point.datetime() == datetime(2026, 1, 2, 3, 4, 5, microseconds)


def test_timepoint_datetime_truncates_fractional_seconds():
    """Truncate near midnight even under a strict decimal context."""
    point = normalized.TimePoint(year=9999, month=12, day=31, hour=23, minute=59, second=Decimal("59.999999999"))

    with localcontext(prec=2) as context:
        context.traps[Inexact] = True
        assert point.datetime() == datetime.max


@pytest.mark.parametrize("zone", [timezone.utc, timezone(timedelta(seconds=19801))])
def test_timepoint_datetime_preserves_timezone(zone):
    """Keep the stored timezone and the original wall-clock time."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=3, minute=4, second=Decimal(0), timezone=zone)

    result = point.datetime()

    assert result == datetime(2026, 1, 2, 3, 4, tzinfo=zone)
    assert result.tzinfo is zone


def test_timepoint_datetime_uses_default_timezone():
    """Apply the default timezone without changing the wall-clock time."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=3, minute=4, second=Decimal(0))
    zone = timezone(timedelta(hours=2))

    result = point.datetime(default_tz=zone)

    assert result.tzinfo is zone
    assert result == datetime(2026, 1, 2, 3, 4, tzinfo=zone)


def test_timepoint_datetime_prefers_stored_timezone():
    """Keep the stored timezone when a different default is supplied."""
    point = normalized.TimePoint(year=2026, month=1, day=2, hour=3, minute=4, second=Decimal(0), timezone=timezone.utc)

    assert point.datetime(default_tz=timezone(timedelta(hours=2))).tzinfo is timezone.utc


@pytest.mark.parametrize(
    ("fields", "missing"),
    [
        (dict(year=2026, month=1, day=2), "hour, minute, second"),
        (dict(hour=3, minute=4, second=Decimal(0)), "year, month, day"),
        (dict(month=2, day=29, hour=3, minute=4, second=Decimal(0)), "year"),
        (dict(year=2026, month=1, day=2, hour=3, minute=4), "second"),
    ],
)
def test_timepoint_datetime_requires_all_calendar_and_clock_fields(fields, missing):
    """Report which date and clock fields are missing."""
    point = normalized.TimePoint(**fields)

    with pytest.raises(ValueError, match=rf"Missing fields: {missing}\.$"):
        point.datetime()


@pytest.mark.parametrize(("year", "expected"), [(None, None), ("26", 2026)])
def test_normalize_magnitude_date_year(year, expected):
    """Date-only observations resolve stated short years but do not invent one."""
    date = reported.CalendarDate(
        kind="date",
        year=None if year is None else reported.UnsignedIntegerToken(text=year, segment_id=0),
        month=reported.MonthToken(text="02", value=2, segment_id=0),
        day=reported.UnsignedIntegerToken(text="3", segment_id=0),
    )
    result = normalized.normalize(make_magnitude(time=date), reference_year=2026)

    assert result.time == normalized.TimePoint(year=expected, month=2, day=3)


@pytest.mark.parametrize(
    ("kind", "is_peak"),
    [("ordinary", False), ("average", False), ("peak", True)],
)
def test_normalize_he_flux_peak_role(kind, is_peak):
    """Only a flux explicitly reported as peak receives the peak flag."""
    result = normalized.normalize(make_flux(kind=kind))

    assert isinstance(result, normalized.HEFlux)
    assert result.is_peak is is_peak


def test_normalize_he_flux_upper_limit_wraps_one_flux():
    """An upper limit wraps a non-peak flux with the same measurements."""
    measurement = make_flux(kind="ordinary")
    expected = normalized.normalize(measurement)
    result = normalized.normalize(make_flux(**{**measurement.model_dump(), "kind": "upper_limit"}))

    assert isinstance(result, normalized.UpperLimit)
    assert result.quantity == expected
    assert result.quantity.is_peak is False


def test_normalize_he_fluence_returns_erg_per_square_centimeter_measurement():
    """HEFluence normalization returns its scaled value without a unit field."""
    result = normalized.normalize(make_fluence())

    assert result == normalized.HEFluence(
        value=Decimal("0.0000012"),
        energy_band=None,
        integration_duration=None,
        integration_bounds=None,
        confidence=None,
        instruments=(),
    )


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
@pytest.mark.parametrize(
    ("uncertainty", "expected"),
    [
        (
            reported.SymmetricUncertainty(kind="symmetric", magnitude=token("0.2")),
            (Decimal("0.0002"), Decimal("0.0002")),
        ),
        (
            reported.AsymmetricUncertainty(kind="asymmetric", upper=token("0.3"), lower=token("0.1")),
            (Decimal("0.0001"), Decimal("0.0003")),
        ),
    ],
)
def test_normalize_he_flux_and_fluence_apply_shared_scale_once(make_quantity, uncertainty, expected):
    """A shared exponent scales the value and every uncertainty magnitude once."""
    result = normalized.normalize(
        make_quantity(
            value=token("1.2"),
            uncertainty=uncertainty,
            scale=reported.IntegerToken(text="-3", segment_id=0),
        )
    )

    assert result.value == Decimal("0.0012")
    assert (result.err_lower, result.err_upper) == expected


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
def test_normalize_he_flux_and_fluence_preserve_inline_exponents(make_quantity):
    """Inline scientific notation keeps its numerical meaning without a shared scale."""
    result = normalized.normalize(make_quantity(value=token("8.2e-11"), scale=None))

    assert result.value == Decimal("8.2e-11")


@pytest.mark.parametrize("unit", list(units.UnitFlux))
def test_normalize_he_flux_preserves_units(unit):
    """HEFlux normalization does not convert between physical flux units."""
    result = normalized.normalize(make_flux(unit=unit))

    assert result.unit is unit


@pytest.mark.parametrize("absorption", [None, "absorbed", "unabsorbed"])
def test_normalize_he_flux_preserves_absorption(absorption):
    """The reported absorption treatment remains unchanged."""
    result = normalized.normalize(make_flux(absorption=absorption))

    assert result.absorption == absorption


def test_normalize_he_flux_preserves_energy_band_confidence_and_instruments():
    """HEFlux attributes use the existing public normalization conventions."""
    source_instruments = [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_LAT]
    energy_band = reported.EnergyBand(
        start=token("2"),
        start_unit=units.UnitEnergy.MEGAELECTRONVOLT,
        end=token("4"),
        end_unit=units.UnitEnergy.GIGAELECTRONVOLT,
    )
    level = reported.Percent(kind="percent", value=token("95"))

    result = normalized.normalize(
        make_flux(
            energy_band=energy_band,
            confidence_level=level,
            instruments=source_instruments,
        )
    )

    assert result.energy_band == normalized.EnergyBand(start=Decimal("2000"), end=Decimal("4000000"))
    assert result.confidence == normalized.Confidence(kind="percent", value=Decimal("95"))
    assert result.instruments == tuple(source_instruments)


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (
            reported.Percent(kind="percent", value=token("90")),
            normalized.Confidence(kind="percent", value=Decimal("90")),
        ),
        (reported.SigmaLevel(kind="sigma", value=token("5")), normalized.Confidence(kind="sigma", value=Decimal("5"))),
    ],
)
def test_normalize_he_flux_and_fluence_preserve_confidence_levels(make_quantity, level, expected):
    """HEFlux and fluence confidence levels keep percentage and sigma values distinct."""
    result = normalized.normalize(make_quantity(confidence_level=level))

    assert result.confidence == expected


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
def test_normalize_he_flux_and_fluence_keep_optional_attributes_absent(make_quantity):
    """Missing common attributes remain absent."""
    result = normalized.normalize(make_quantity(scale=None))

    assert (result.err_lower, result.err_upper) == (None, None)
    assert result.energy_band is None
    assert result.integration_duration is None
    assert result.integration_bounds is None
    assert result.confidence is None


def test_normalize_duration_only_flux_window():
    """A 64 millisecond window produces seconds without invented bounds."""
    window = reported.TimeInterval(
        start=None,
        end=None,
        duration=token("64"),
        duration_unit=units.UnitTime.MILLISECOND,
    )

    result = normalized.normalize(make_flux(integration_window=window))

    assert result.integration_duration.value == Decimal("0.064")
    assert result.integration_bounds is None


@pytest.mark.parametrize(
    ("make_quantity", "unit", "expected"),
    [
        (make_flux, units.UnitTime.MONTH, Decimal("2629800")),
        (make_fluence, units.UnitTime.YEAR, Decimal("31557600")),
    ],
)
def test_normalize_integration_duration_uses_julian_convention(make_quantity, unit, expected):
    """Month and year integrations use the existing fixed Julian factors."""
    window = reported.TimeInterval(start=None, end=None, duration=token("1"), duration_unit=unit)

    result = normalized.normalize(make_quantity(integration_window=window))

    assert result.integration_duration.value == expected
    assert result.integration_bounds is None


def test_normalize_he_flux_start_and_duration_do_not_invent_end():
    """A supplied start and duration remain exactly those two facts."""
    window = reported.TimeInterval(
        start=relative_time("2.5", "before"),
        end=None,
        duration=token("4"),
        duration_unit=units.UnitTime.SECOND,
    )

    result = normalized.normalize(make_flux(integration_window=window))

    assert result.integration_duration.value == Decimal("4")
    assert result.integration_bounds == normalized.TimeInterval(
        start=normalized.TimeRelative(offset=Decimal("-2.5")),
    )


def test_normalize_he_fluence_end_and_duration_forward_reference_year():
    """A short calendar year uses the caller's policy without inventing a start."""
    end = reported.CalendarDate(
        kind="date",
        year=reported.UnsignedIntegerToken(text="99", segment_id=0),
        month=reported.MonthToken(text="01", value=reported.Month.JANUARY, segment_id=0),
        day=reported.UnsignedIntegerToken(text="02", segment_id=0),
    )
    window = reported.TimeInterval(
        start=None,
        end=end,
        duration=token("3"),
        duration_unit=units.UnitTime.MINUTE,
    )

    result = normalized.normalize(make_fluence(integration_window=window), reference_year=2001)

    assert result.integration_duration.value == Decimal("180")
    assert result.integration_bounds == normalized.TimeInterval(
        end=normalized.TimePoint(year=1999, month=1, day=2),
    )


def test_normalize_supplied_flux_bounds_do_not_create_duration_or_ordering():
    """Both relative endpoints are preserved even when their order looks reversed."""
    window = reported.TimeInterval(
        start=relative_time("10", "after"),
        end=relative_time("5", "before"),
        duration=None,
        duration_unit=None,
    )

    result = normalized.normalize(make_flux(integration_window=window))

    assert result.integration_duration is None
    assert result.integration_bounds == normalized.TimeInterval(
        start=normalized.TimeRelative(offset=Decimal("10")),
        end=normalized.TimeRelative(offset=Decimal("-5")),
    )


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (normalized.TimeRelative(offset=Decimal("1")), None),
        (None, normalized.TimeRelative(offset=Decimal("2"))),
        (normalized.TimeRelative(offset=Decimal("1")), normalized.TimeRelative(offset=Decimal("2"))),
    ],
)
def test_time_bounds_accept_supplied_boundaries(start, end):
    """Either boundary alone or both boundaries form valid time bounds."""
    assert normalized.TimeInterval(start=start, end=end) == normalized.TimeInterval(start=start, end=end)


def test_time_bounds_reject_empty_construction():
    """Time bounds cannot represent an empty interval."""
    with pytest.raises(ValueError):
        normalized.TimeInterval()


@pytest.mark.parametrize(
    ("text", "expected"),
    [("0.14", Decimal("0.14")), ("3.2e-4", Decimal("3.2e-4"))],
)
def test_normalize_redshift_converts_values_to_decimals(text, expected):
    """Redshift values become Decimal values, including exponent notation."""
    result = normalized.normalize(redshift(0, text=text))

    assert isinstance(result.value, Decimal)
    assert result.value == expected


def test_normalize_redshift_keeps_missing_uncertainty_absent():
    """An omitted uncertainty leaves both convenience errors absent."""
    result = normalized.normalize(redshift(0))

    assert (result.err_lower, result.err_upper) == (None, None)


def test_normalize_redshift_expands_symmetric_uncertainty():
    """One uncertainty magnitude becomes equal upper and lower values."""
    result = normalized.normalize(
        make_redshift(
            uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("0.02")),
        )
    )

    assert result.err_upper == Decimal("0.02")
    assert result.err_lower == Decimal("0.02")


def test_normalize_redshift_keeps_asymmetric_uncertainty_directions():
    """Distinct upper and lower uncertainty magnitudes keep their positions."""
    result = normalized.normalize(
        make_redshift(
            uncertainty=reported.AsymmetricUncertainty(
                kind="asymmetric",
                upper=token("0.03"),
                lower=token("0.01"),
            ),
        )
    )

    assert result.err_upper == Decimal("0.03")
    assert result.err_lower == Decimal("0.01")


@pytest.mark.parametrize("method", [None, "spectroscopic", "photometric"])
def test_normalize_redshift_preserves_method(method):
    """The stated redshift method, or its absence, is retained."""
    result = normalized.normalize(make_redshift(method=method))

    assert result.method == method


@pytest.mark.parametrize(
    "source_instruments",
    [
        [],
        [instruments.Instrument.FERMI_GBM],
        [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_LAT],
    ],
)
def test_normalize_redshift_converts_instruments_to_a_tuple(source_instruments):
    """Redshift instruments are preserved in an immutable collection."""
    result = normalized.normalize(make_redshift(instruments=source_instruments))

    assert isinstance(result.instruments, tuple)
    assert result.instruments == tuple(source_instruments)
    assert all(actual is expected for actual, expected in zip(result.instruments, source_instruments))


def test_normalize_uncertainty_rejects_unsupported_input():
    """Only reported symmetric and asymmetric uncertainty models normalize."""
    with pytest.raises(ValueError):
        normalized._normalize_uncertainty(object())


def test_normalize_dispatches_localizations():
    """Localization quantities reach the localization normalizer."""
    assert normalized.normalize(localization(0)) == normalized.Localization(
        geometry=normalized.Point(ra=Decimal("1"), dec=Decimal("2")),
        confidence=None,
        error_role=None,
        instruments=(),
    )


def test_normalize_duration_converts_minutes_to_seconds_once():
    """A duration value is converted to seconds exactly once."""
    result = normalized.normalize(event_duration(0, text="2", unit=units.UnitTime.MINUTE))

    assert result.value == Decimal("120")


@pytest.mark.parametrize("duration", [normalized.TimeDuration, normalized.T90, normalized.T50])
def test_normalized_durations_require_non_negative_values(duration):
    metadata = {} if duration is normalized.TimeDuration else {"instruments": ()}

    assert duration(value=Decimal(0), **metadata).value == 0
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        duration(value=Decimal("-0.1"), **metadata)


def test_normalize_duration_keeps_missing_uncertainty_absent():
    """An omitted duration uncertainty remains absent after normalization."""
    result = normalized.normalize(event_duration(0))

    assert (result.err_lower, result.err_upper) == (None, None)


def test_normalize_t90_converts_symmetric_uncertainty_to_seconds():
    """Symmetric T90 uncertainty is converted to equal second magnitudes."""
    result = normalized.normalize(
        make_duration(
            unit=units.UnitTime.MINUTE,
            uncertainty=reported.SymmetricUncertainty(
                kind="symmetric",
                magnitude=token("0.5"),
            ),
        )
    )

    assert (result.err_lower, result.err_upper) == (Decimal("30"), Decimal("30"))


def test_normalize_t50_converts_asymmetric_uncertainty_to_seconds():
    """Asymmetric T50 uncertainty keeps each magnitude and direction."""
    result = normalized.normalize(
        make_duration(
            definition="t50",
            unit=units.UnitTime.HOUR,
            uncertainty=reported.AsymmetricUncertainty(
                kind="asymmetric",
                upper=token("0.5"),
                lower=token("0.25"),
            ),
        )
    )

    assert (result.err_lower, result.err_upper) == (Decimal("900"), Decimal("1800"))


@pytest.mark.parametrize(
    ("energy_band", "expected_start", "expected_end"),
    [
        (None, None, None),
        (
            reported.EnergyBand(
                start=token("2"),
                start_unit=units.UnitEnergy.MEGAELECTRONVOLT,
                end=None,
                end_unit=None,
            ),
            Decimal("2000"),
            None,
        ),
        (
            reported.EnergyBand(
                start=None,
                start_unit=None,
                end=token("7"),
                end_unit=units.UnitEnergy.TERAELECTRONVOLT,
            ),
            None,
            Decimal("7000000000"),
        ),
        (
            reported.EnergyBand(
                start=token("3"),
                start_unit=units.UnitEnergy.MEGAELECTRONVOLT,
                end=token("4"),
                end_unit=units.UnitEnergy.GIGAELECTRONVOLT,
            ),
            Decimal("3000"),
            Decimal("4000000"),
        ),
        (
            reported.EnergyBand(
                start=token("0.5"),
                start_unit=units.UnitEnergy.KILOELECTRONVOLT,
                end=token("0.002"),
                end_unit=units.UnitEnergy.MEGAELECTRONVOLT,
            ),
            Decimal("0.5"),
            Decimal("2"),
        ),
    ],
)
def test_normalize_duration_converts_energy_band_boundaries(energy_band, expected_start, expected_end):
    """Duration energy bands retain each optional boundary in keV."""
    result = normalized.normalize(make_duration(energy_band=energy_band))

    if energy_band is None:
        assert result.energy_band is None
    else:
        assert result.energy_band.start == expected_start
        assert result.energy_band.end == expected_end


def test_normalized_energy_band_rejects_missing_boundaries():
    """A normalized energy band requires at least one endpoint."""
    with pytest.raises(ValueError):
        normalized.EnergyBand()


@pytest.mark.parametrize("model", [normalized.EnergyBand, normalized.FrequencyRange])
def test_normalized_spectral_ranges_accept_equal_endpoints(model):
    endpoint = Decimal("1")
    result = model(start=endpoint, end=endpoint)

    assert result.start == result.end == endpoint


@pytest.mark.parametrize("kind", ["percent", "sigma"])
def test_normalized_confidence_requires_positive_values(kind):
    with pytest.raises(ValidationError, match="greater than 0"):
        normalized.Confidence(kind=kind, value=Decimal(0))


def test_normalized_percent_accepts_100():
    assert normalized.Confidence(kind="percent", value=Decimal("100")).value == 100


def test_normalized_percent_rejects_values_above_100():
    with pytest.raises(ValidationError, match="at most 100"):
        normalized.Confidence(kind="percent", value=Decimal("100.1"))


@pytest.mark.parametrize(
    ("level", "expected_kind", "expected_value"),
    [
        (reported.Percent(kind="percent", value=token("95")), "percent", Decimal("95")),
        (reported.SigmaLevel(kind="sigma", value=token("3.5")), "sigma", Decimal("3.5")),
    ],
)
def test_normalize_duration_preserves_confidence_level(level, expected_kind, expected_value):
    """Percent and sigma levels keep their kind and numerical value."""
    result = normalized.normalize(make_duration(confidence_level=level))

    assert result.confidence.kind == expected_kind
    assert result.confidence.value == expected_value


def test_normalize_duration_keeps_missing_confidence_level_absent():
    """An omitted duration confidence level does not gain a confidence value."""
    result = normalized.normalize(event_duration(0))

    assert result.confidence is None


def test_normalize_duration_converts_instruments_to_a_tuple():
    """Duration instruments are retained in an immutable collection."""
    source_instruments = [instruments.Instrument.FERMI_GBM, instruments.Instrument.FERMI_LAT]
    result = normalized.normalize(make_duration(instruments=source_instruments))

    assert isinstance(result.instruments, tuple)
    assert result.instruments == tuple(source_instruments)
    assert all(actual is expected for actual, expected in zip(result.instruments, source_instruments))


def test_normalize_calendar_datetime_preserves_components_and_instruments():
    """A calendar datetime retains its date, fractional seconds, and instruments."""
    fields = event_time(0).model_dump()
    fields["instruments"] = [instruments.Instrument.FERMI_GBM]
    fields["value"]["clock"]["second"]["text"] = "5.125"

    result = normalized.normalize(reported.DetectionTime(**fields))

    assert result.value == normalized.TimePoint(
        year=2026,
        month=1,
        day=2,
        hour=3,
        minute=4,
        second=Decimal("5.125"),
        timezone=timezone.utc,
    )
    assert result.instruments == (instruments.Instrument.FERMI_GBM,)


def test_normalize_calendar_datetime_keeps_missing_year_and_seconds():
    """A reference year does not fill fields absent from the reported datetime."""
    fields = event_time(0).model_dump()
    fields["value"]["date"]["year"] = None
    fields["value"]["clock"]["second"] = None
    fields["value"]["clock"]["tz"] = None

    result = normalized.normalize(reported.DetectionTime(**fields), reference_year=2026)

    assert result.value.year is None
    assert result.value.second is None
    assert result.value.timezone is None


@pytest.mark.parametrize("label", ["UT", "UTC"])
def test_normalize_calendar_datetime_converts_ut_to_utc(label):
    """Explicit UT and UTC labels normalize to the UTC time zone."""
    fields = event_time(0).model_dump()
    fields["value"]["clock"]["tz"]["text"] = label

    result = normalized.normalize(reported.DetectionTime(**fields))

    assert result.value.timezone is timezone.utc


def test_normalize_clock_time_does_not_invent_date_or_timezone():
    """A clock-only time remains undated when no time zone is reported."""
    result = normalized.normalize(
        reported.DetectionTime(
            instruments=[],
            value=reported.ClockTime(
                kind="time",
                hour=reported.UnsignedIntegerToken(text="5", segment_id=0),
                minute=reported.UnsignedIntegerToken(text="53", segment_id=0),
                second=token("56.871"),
                tz=None,
            ),
        )
    )

    assert result.value.year is None
    assert result.value.month is None
    assert result.value.day is None
    assert result.value.timezone is None


def test_normalize_mjd_converts_fractional_day_to_calendar_time():
    """MJD 51544.500001 is 2000-01-01 12:00:00.0864 UTC."""
    result = normalized.normalize(
        reported.DetectionTime(
            instruments=[],
            value=reported.MJD(kind="mjd", value=token("51544.500001")),
        )
    )

    assert (result.value.year, result.value.month, result.value.day) == (2000, 1, 1)
    assert (result.value.hour, result.value.minute) == (12, 0)
    # Astropy exposes calendar seconds as a float, so retain one microsecond tolerance.
    assert abs(result.value.second - Decimal("0.0864")) < Decimal("1e-6")
    assert result.value.timezone is timezone.utc


def mjd_detection(text: str) -> reported.DetectionTime:
    """Return a detection time reported as an MJD."""
    return reported.DetectionTime(instruments=[], value=reported.MJD(kind="mjd", value=token(text)))


def test_normalize_mjd_rejects_a_date_mistaken_for_an_mjd():
    """`251203`, from a name like GRB 251203A, is not a plausible MJD."""
    with pytest.raises(ValueError, match="after the end of 2027"):
        normalized.normalize(mjd_detection("251203"), reference_year=2026)


def test_normalize_mjd_accepts_times_until_the_end_of_the_following_year():
    """MJD 61770.999 is the last minutes of 2027-12-31, MJD 61771 is 2028."""
    result = normalized.normalize(mjd_detection("61770.999"), reference_year=2026)

    assert (result.value.year, result.value.month, result.value.day) == (2027, 12, 31)
    with pytest.raises(ValueError, match="after the end of 2027"):
        normalized.normalize(mjd_detection("61771"), reference_year=2026)


def test_normalize_mjd_has_no_limit_without_a_reference_year():
    """Without a reference year, there is nothing to judge an MJD against."""
    result = normalized.normalize(mjd_detection("61771"))

    assert (result.value.year, result.value.month, result.value.day) == (2028, 1, 1)


def test_normalize_seconds_of_day_keeps_date_and_instruments():
    """Seconds of day retain their date and associated instruments."""
    date = event_time(0).value.date
    result = normalized.normalize(
        reported.DetectionTime(
            instruments=[instruments.Instrument.FERMI_LAT],
            value=reported.SecondsOfDay(
                kind="seconds_of_day",
                value=token("21236.871"),
                date=date,
                tz=None,
            ),
        )
    )

    assert (result.value.year, result.value.month, result.value.day) == (2026, 1, 2)
    assert (result.value.hour, result.value.minute, result.value.second) == (5, 53, Decimal("56.871"))
    assert result.value.timezone is None
    assert result.instruments == (instruments.Instrument.FERMI_LAT,)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", (0, 0, Decimal("0"))),
        ("86399.999", (23, 59, Decimal("59.999"))),
    ],
)
def test_normalize_seconds_of_day_keeps_valid_boundary_components(value, expected):
    """Seconds-of-day values at both day boundaries produce valid clock fields."""
    result = normalized.normalize(
        reported.DetectionTime(
            instruments=[],
            value=reported.SecondsOfDay(
                kind="seconds_of_day",
                value=token(value),
                date=None,
                tz=None,
            ),
        )
    )

    assert (result.value.hour, result.value.minute, result.value.second) == expected


def test_normalize_clock_and_seconds_of_day_equally():
    """Equivalent clock and seconds-of-day values normalize to one time."""
    date = event_time(0).value.date
    tz = reported.TimeZone(text="UTC", is_ut=True, segment_id=0)
    clock = reported.DetectionTime(
        instruments=[],
        value=reported.CalendarDatetime(
            kind="datetime",
            date=date,
            clock=reported.ClockTime(
                kind="time",
                hour=reported.UnsignedIntegerToken(text="5", segment_id=0),
                minute=reported.UnsignedIntegerToken(text="53", segment_id=0),
                second=token("56.871"),
                tz=tz,
            ),
        ),
    )
    seconds_of_day = reported.DetectionTime(
        instruments=[],
        value=reported.SecondsOfDay(
            kind="seconds_of_day",
            value=token("21236.871"),
            date=date,
            tz=tz,
        ),
    )

    assert normalized.normalize(clock).value == normalized.normalize(seconds_of_day).value


@pytest.mark.parametrize(
    ("text", "reference_year", "expected"),
    [("2026", None, 2026), ("2026", 1999, 2026), ("26", 2026, 2026), ("99", 2001, 1999), ("00", 2099, 2100)],
)
def test_normalize_year_resolves_unambiguous_values(text, reference_year, expected):
    """Four-digit years persist and two-digit years select their nearest century."""
    year = reported.UnsignedIntegerToken(text=text, segment_id=0)

    assert normalized._normalize_year(year, reference_year) == expected


@pytest.mark.parametrize(
    ("text", "reference_year"),
    [("50", 2000), ("26", None), ("1", 2026), ("123", 2026)],
)
def test_normalize_year_rejects_ambiguous_or_unsupported_values(text, reference_year):
    """Ambiguous, context-free, and unsupported year spellings are rejected."""
    year = reported.UnsignedIntegerToken(text=text, segment_id=0)

    with pytest.raises(ValueError):
        normalized._normalize_year(year, reference_year)


def test_normalize_calendar_datetime_resolves_two_digit_year():
    """Calendar datetimes apply the two-digit year policy."""
    source = event_time(0).model_dump()
    source["value"]["date"]["year"]["text"] = "26"

    result = normalized.normalize(reported.DetectionTime(**source), reference_year=2026)

    assert result.value.year == 2026


def test_normalize_dated_seconds_of_day_resolves_two_digit_year():
    """Dated seconds-of-day inputs apply the two-digit year policy."""
    result = normalized.normalize(
        reported.DetectionTime(
            instruments=[],
            value=reported.SecondsOfDay(
                kind="seconds_of_day",
                value=token("1"),
                date=reported.CalendarDate(
                    kind="date",
                    year=reported.UnsignedIntegerToken(text="99", segment_id=0),
                    month=reported.MonthToken(text="01", value=reported.Month.JANUARY, segment_id=0),
                    day=reported.UnsignedIntegerToken(text="02", segment_id=0),
                ),
                tz=None,
            ),
        ),
        reference_year=2001,
    )

    assert result.value.year == 1999


def test_position_selector_uses_the_coarser_axis_step_without_mixing_pairs():
    """A representation is ranked as a whole by its least precise axis."""
    first = decimal_pair("10.000", "20.0")
    second = decimal_pair("11.00", "21.00")

    result = normalized._normalize_sky_position(sky_position(first, second))

    assert result == normalized.Point(ra=Decimal("11.00"), dec=Decimal("21.00"))


@pytest.mark.parametrize(
    ("text", "expected"),
    [("12.300", Decimal("0.001")), ("1.2e2", Decimal("10")), ("1e-3", Decimal("0.001"))],
)
def test_last_written_digit_step_supports_decimal_and_exponent_notation(text, expected):
    """The source token exponent defines its final written digit step."""
    assert normalized._last_written_digit_step(numeric_token(text)) == expected


def test_coordinate_pair_step_converts_fractional_terminal_minutes_by_axis():
    """Sexagesimal terminal-minute precision is compared in degrees."""
    pair = sexagesimal_pair(
        ra_minute=token("34.50"),
        ra_second=None,
        dec_arcminute=token("6.2"),
        dec_arcsecond=None,
    )

    assert normalized._coordinate_pair_step(pair) == Decimal("0.0025")


def test_position_selector_prefers_decimal_notation_when_steps_tie(monkeypatch):
    """Decimal notation wins a precision tie even when written second."""
    sexagesimal = sexagesimal_pair()
    decimal = decimal_pair("187.5", "-0.5")
    monkeypatch.setattr(normalized, "_coordinate_pair_step", lambda pair: Decimal("0.1"))

    assert normalized._select_position_representation(sky_position(sexagesimal, decimal)) is decimal


def test_position_selector_retains_source_order_after_other_ties():
    """Equal-precision representations retain their original order."""
    first = decimal_pair("10.0", "20.0")
    second = decimal_pair("11.0", "21.0")

    assert normalized._select_position_representation(sky_position(first, second)) is first


@pytest.mark.parametrize("degree", ["-00", "\u221200"])
def test_convert_position_supports_fractional_minutes_and_negative_zero_declination(degree):
    """Terminal fractional minutes convert without losing a negative-zero sign."""
    pair = sexagesimal_pair(
        dec_degree=reported.IntegerToken(text=degree, segment_id=0),
        ra_minute=token("34.5"),
        ra_second=None,
        dec_arcminute=token("6.25"),
        dec_arcsecond=None,
    )

    result = normalized._convert_position(pair)

    assert result == normalized.Point(
        ra=Decimal("188.625"),
        dec=Decimal("-0.1041666666666666666666666667"),
    )


def test_normalize_point_preserves_instruments_without_metadata():
    """A point carries its position and quantity instruments only."""
    result = normalized_localization(
        reported.LocalizationPoint(kind="point", position=sky_position(decimal_pair("12.5", "-4.2")))
    )

    assert result == normalized.Localization(
        geometry=normalized.Point(ra=Decimal("12.5"), dec=Decimal("-4.2")),
        confidence=None,
        error_role=None,
        instruments=(instruments.Instrument.TELESCOPE_LIVERPOOL,),
    )


@pytest.mark.parametrize("error_role", ["systematic", "combined"])
def test_normalize_circle_converts_units_and_preserves_ordinary_error_roles(error_role):
    """Ordinary circular regions support non-statistical error roles."""
    result = normalized_localization(
        reported.LocalizationCircle(
            kind="circle",
            position=sky_position(decimal_pair("12.5", "-4.2")),
            radius=token("30"),
            radius_unit=units.UnitAngle.ARCMINUTE,
            level=reported.Percent(kind="percent", value=token("90")),
            error_role=error_role,
        )
    )

    assert result.geometry == normalized.Circle(
        ra=Decimal("12.5"),
        dec=Decimal("-4.2"),
        radius=Decimal("0.5"),
    )
    assert result.confidence == normalized.Confidence(kind="percent", value=Decimal("90"))
    assert result.error_role == error_role


def test_normalize_rectangle_converts_asymmetric_coordinate_offsets():
    """RA time errors and declination angular errors become degree offsets."""
    asymmetric = reported.AsymmetricUncertainty(kind="asymmetric", upper=token("2"), lower=token("1"))
    result = normalized_localization(
        reported.LocalizationRectangle(
            kind="rectangle",
            position=sky_position(decimal_pair("12.5", "-4.2")),
            ra_error=reported.CoordinateAxisError(
                unit=units.UnitAngle.SEXAGESIMAL_SECOND,
                uncertainty=asymmetric,
            ),
            dec_error=reported.CoordinateAxisError(unit=units.UnitAngle.ARCSECOND, uncertainty=asymmetric),
            error_role=None,
            level=None,
        )
    )

    assert result.geometry == normalized.Rectangle(
        ra=Decimal("12.5"),
        dec=Decimal("-4.2"),
        ra_minus=Decimal(1) / 240,
        ra_plus=Decimal(1) / 120,
        dec_minus=Decimal(1) / 3600,
        dec_plus=Decimal(1) / 1800,
    )


@pytest.mark.parametrize(
    ("direction", "angle", "expected"),
    [("counterclockwise", "253", Decimal("73")), ("clockwise", "73", Decimal("107"))],
)
def test_normalize_ellipse_converts_axes_and_orientation(direction, angle, expected):
    """Ellipse orientation is north-through-east modulo 180 degrees."""
    result = normalized_localization(
        reported.LocalizationEllipse(
            kind="ellipse",
            position=sky_position(decimal_pair("12.5", "-4.2")),
            semi_major=token("60"),
            semi_major_unit=units.UnitAngle.ARCMINUTE,
            semi_minor=token("1800"),
            semi_minor_unit=units.UnitAngle.ARCSECOND,
            rotation=reported.RotationAngle(
                angle=numeric_token(angle),
                zero_direction="north",
                rotation=direction,
            ),
            error_role="statistical",
            level=None,
        )
    )

    assert result.geometry == normalized.Ellipse(
        ra=Decimal("12.5"),
        dec=Decimal("-4.2"),
        semi_major=Decimal("1"),
        semi_minor=Decimal("0.5"),
        orientation=expected,
    )


def test_normalize_ellipse_does_not_infer_missing_orientation():
    """An unstated ellipse orientation remains absent."""
    result = normalized_localization(
        reported.LocalizationEllipse(
            kind="ellipse",
            position=sky_position(decimal_pair("12.5", "-4.2")),
            semi_major=token("1"),
            semi_major_unit=units.UnitAngle.DEGREE,
            semi_minor=token("0.5"),
            semi_minor_unit=units.UnitAngle.DEGREE,
            rotation=None,
            error_role=None,
            level=None,
        )
    )

    assert isinstance(result.geometry, normalized.Ellipse)
    assert result.geometry.orientation is None


def test_normalize_polygon_removes_normalized_closing_vertex_and_keeps_center():
    """Closing equality is checked after each vertex is normalized."""
    first = sky_position(decimal_pair("10", "20"))
    second = sky_position(decimal_pair("11", "21"))
    third = sky_position(decimal_pair("12", "22"))
    closing = sky_position(
        sexagesimal_pair(
            ra_hour=reported.UnsignedIntegerToken(text="0", segment_id=0),
            ra_minute=token("40"),
            ra_second=None,
            dec_degree=reported.IntegerToken(text="+20", segment_id=0),
            dec_arcminute=token("0"),
            dec_arcsecond=None,
        )
    )
    result = normalized_localization(
        reported.LocalizationPolygon(
            kind="polygon",
            vertices=[first, second, third, closing],
            center=second,
            level=None,
        )
    )

    assert result.geometry == normalized.Polygon(
        vertices=(
            normalized.Point(ra=Decimal("10"), dec=Decimal("20")),
            normalized.Point(ra=Decimal("11"), dec=Decimal("21")),
            normalized.Point(ra=Decimal("12"), dec=Decimal("22")),
        ),
        center=normalized.Point(ra=Decimal("11"), dec=Decimal("21")),
    )


def test_normalized_polygon_detaches_vertices_and_positions():
    """Reported vertices and their coordinates can change after normalization."""
    vertices = [sky_position(decimal_pair(ra, dec)) for ra, dec in [("10", "20"), ("11", "21"), ("12", "22")]]
    source = reported.LocalizationPolygon(kind="polygon", vertices=vertices, center=None, level=None)

    result = normalized_localization(source)
    source.vertices[0].representations[0].ra.text = "99"
    source.vertices.clear()

    assert result.geometry.vertices == (
        normalized.Point(ra=Decimal("10"), dec=Decimal("20")),
        normalized.Point(ra=Decimal("11"), dec=Decimal("21")),
        normalized.Point(ra=Decimal("12"), dec=Decimal("22")),
    )
    with pytest.raises(TypeError):
        result.geometry.vertices[0] = result.geometry.vertices[0]
    with pytest.raises(ValidationError, match="frozen"):
        result.geometry.vertices[0].ra = Decimal("99")


def test_normalize_annulus_derives_asymmetric_boundaries():
    """Annulus uncertainty defines lower and upper radial boundaries."""
    result = normalized_localization(
        reported.LocalizationAnnulus(
            kind="annulus",
            center=sky_position(decimal_pair("12.5", "-4.2")),
            radius=token("60"),
            radius_unit=units.UnitAngle.ARCMINUTE,
            radius_uncertainty=reported.AsymmetricUncertainty(
                kind="asymmetric",
                upper=token("12"),
                lower=token("6"),
            ),
            level=None,
        )
    )

    assert result.geometry == normalized.Annulus(
        ra=Decimal("12.5"),
        dec=Decimal("-4.2"),
        inner_radius=Decimal("0.9"),
        outer_radius=Decimal("1.2"),
    )


def test_normalize_polygon_rejects_too_few_vertices_after_closing_removal():
    """A closing duplicate cannot disguise a two-vertex polygon."""
    first = sky_position(decimal_pair("10", "20"))
    second = sky_position(decimal_pair("11", "21"))
    polygon = reported.LocalizationPolygon(
        kind="polygon",
        vertices=[first, second, first],
        center=None,
        level=None,
    )

    with pytest.raises(ValueError, match="at least three vertices"):
        normalized_localization(polygon)


@pytest.mark.parametrize(
    ("geometry", "dimensions"),
    [
        (normalized.Point, {}),
        (normalized.Circle, {"radius": Decimal("1")}),
        (
            normalized.Rectangle,
            dict.fromkeys(("ra_minus", "ra_plus", "dec_minus", "dec_plus"), Decimal("1")),
        ),
        (
            normalized.Ellipse,
            {"semi_major": Decimal("2"), "semi_minor": Decimal("1"), "orientation": None},
        ),
        (normalized.Annulus, {"inner_radius": Decimal("1"), "outer_radius": Decimal("2")}),
    ],
    ids=["point", "circle", "rectangle", "ellipse", "annulus"],
)
@pytest.mark.parametrize(
    ("coordinates", "error"),
    [
        ({"ra": Decimal("360"), "dec": Decimal("0")}, "Right ascension"),
        ({"ra": Decimal("0"), "dec": Decimal("-90.001")}, "Declination"),
    ],
    ids=["ra", "dec"],
)
def test_normalized_geometries_reject_out_of_range_coordinates(geometry, dimensions, coordinates, error):
    """Each geometry validates its coordinates when constructed directly."""
    with pytest.raises(ValidationError, match=error):
        geometry(**coordinates, **dimensions)


def test_normalized_geometries_reject_invalid_relationships():
    """Invalid radii and axis ordering fail instead of being repaired."""
    ra, dec = Decimal("1"), Decimal("2")
    with pytest.raises(ValueError, match="Circle radius"):
        normalized.Circle(ra=ra, dec=dec, radius=Decimal("0"))
    with pytest.raises(ValueError, match="semi-major"):
        normalized.Ellipse(ra=ra, dec=dec, semi_major=Decimal("1"), semi_minor=Decimal("2"), orientation=None)
    with pytest.raises(ValueError, match="inner radius"):
        normalized.Annulus(ra=ra, dec=dec, inner_radius=Decimal("-0.1"), outer_radius=Decimal("1"))
    with pytest.raises(ValueError, match="outer radius"):
        normalized.Annulus(ra=ra, dec=dec, inner_radius=Decimal("1"), outer_radius=Decimal("1"))


def test_circle_accepts_a_radius_of_180_degrees():
    """The maximum angular radius is a valid boundary value."""
    ra, dec = Decimal("1"), Decimal("2")

    assert normalized.Circle(ra=ra, dec=dec, radius=Decimal("180")).radius == Decimal("180")


def test_circle_rejects_a_radius_above_180_degrees():
    """A radius cannot exceed the maximum angular separation."""
    ra, dec = Decimal("1"), Decimal("2")

    with pytest.raises(ValueError, match="at most 180"):
        normalized.Circle(ra=ra, dec=dec, radius=Decimal("180.001"))


def test_annulus_accepts_an_outer_radius_of_180_degrees():
    """An annulus may extend to the maximum angular radius."""
    ra, dec = Decimal("1"), Decimal("2")

    assert normalized.Annulus(
        ra=ra, dec=dec, inner_radius=Decimal("179"), outer_radius=Decimal("180")
    ).outer_radius == Decimal("180")


def test_normalize_annulus_rejects_an_outer_radius_above_180_degrees():
    """Adding the reported uncertainty must not produce an invalid outer radius."""
    annulus = reported.LocalizationAnnulus(
        kind="annulus",
        center=sky_position(decimal_pair("1", "2")),
        radius=token("179"),
        radius_unit=units.UnitAngle.DEGREE,
        radius_uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("2")),
        level=None,
    )

    with pytest.raises(ValueError, match="at most 180"):
        normalized_localization(annulus)


def systematic_localizations() -> list[reported.LocalizationRepresentation]:
    """Return the three separate-systematics localization variants."""
    position = sky_position(decimal_pair("12.5", "-4.2"))
    circle_fields = {
        "position": position,
        "radius": token("1"),
        "radius_unit": units.UnitAngle.DEGREE,
        "level": None,
        "error_role": "statistical",
    }
    return [
        reported.CircleWithRadialSystematic(
            kind="circle-with-radial-systematic",
            **circle_fields,
            systematic_error=token("0.1"),
            systematic_unit=units.UnitAngle.DEGREE,
        ),
        reported.CircleWithSystematicMixture(
            kind="circle-with-systematic-mixture",
            **circle_fields,
            systematics=[
                reported.SystematicMixtureComponent(
                    systematic_error=token("0.1"),
                    weight=reported.Percent(kind="percent", value=token("50")),
                    systematic_unit=units.UnitAngle.DEGREE,
                ),
                reported.SystematicMixtureComponent(
                    systematic_error=token("0.2"),
                    weight=reported.Percent(kind="percent", value=token("50")),
                    systematic_unit=units.UnitAngle.DEGREE,
                ),
            ],
        ),
        reported.EllipseWithRadialSystematic(
            kind="ellipse-with-radial-systematic",
            position=position,
            semi_major=token("1"),
            semi_major_unit=units.UnitAngle.DEGREE,
            semi_minor=token("0.5"),
            semi_minor_unit=units.UnitAngle.DEGREE,
            rotation=None,
            error_role="statistical",
            level=None,
            systematic_error=token("0.1"),
            systematic_unit=units.UnitAngle.DEGREE,
            systematic_level=None,
        ),
    ]


def test_normalized_systematic_mixture_detaches_components():
    """Reported components can change without altering normalized terms."""
    source = systematic_localizations()[1]

    result = normalized_localization(source)
    source.systematics[0].systematic_error.text = "99"
    source.systematics[0].weight.value.text = "99"
    source.systematics.clear()

    assert result.systematics.components == (
        normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("0.5")),
        normalized.SystematicMixtureComponent(error=Decimal("0.2"), weight=Decimal("0.5")),
    )
    with pytest.raises(TypeError):
        result.systematics.components[0] = result.systematics.components[0]
    with pytest.raises(ValidationError, match="frozen"):
        result.systematics.components[0].error = Decimal("99")


@pytest.mark.parametrize("target", ["limit", "quantity", "err_upper", "time"])
def test_normalized_upper_limit_nested_values_reject_reassignment(target):
    """An upper limit and its nested scientific values reject changes."""
    source = make_magnitude(
        kind="upper_limit",
        uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("0.2")),
        time=event_time(0).value,
    )
    result = normalized.normalize(source)
    objects = {
        "limit": (result, "quantity"),
        "quantity": (result.quantity, "value"),
        "err_upper": (result.quantity, "err_upper"),
        "time": (result.quantity.time, "minute"),
    }
    owner, field = objects[target]

    with pytest.raises(ValidationError, match="frozen"):
        setattr(owner, field, getattr(owner, field))


@pytest.mark.parametrize("value", systematic_localizations())
def test_normalize_preserves_separate_systematics(value):
    """Systematics remain separate from the statistical region."""
    result = normalized_localization(value)
    assert result.error_role == "statistical"
    assert result.confidence is None
    assert (result.geometry.ra, result.geometry.dec) == (Decimal("12.5"), Decimal("-4.2"))
    if isinstance(value, reported.CircleWithSystematicMixture):
        assert result.systematics == normalized.SystematicMixture(
            components=(
                normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("0.5")),
                normalized.SystematicMixtureComponent(error=Decimal("0.2"), weight=Decimal("0.5")),
            )
        )
    else:
        assert result.systematics == normalized.RadialSystematic(error=Decimal("0.1"))
    if isinstance(value, reported.LocalizationCircle):
        assert result.geometry.radius == Decimal("1")
    else:
        assert result.geometry.semi_major == Decimal("1")
        assert result.geometry.semi_minor == Decimal("0.5")


@pytest.mark.parametrize("index", [0, 2])
def test_radial_systematic_converts_arcminutes_to_degrees(index):
    value = systematic_localizations()[index]
    value.systematic_error = token("6")
    value.systematic_unit = units.UnitAngle.ARCMINUTE
    assert normalized_localization(value).systematics.error == Decimal("0.1")


def test_systematic_confidence_is_separate_from_region_confidence():
    value = systematic_localizations()[2]
    value.level = reported.Percent(kind="percent", value=token("90"))
    value.systematic_level = reported.Percent(kind="percent", value=token("68"))
    result = normalized_localization(value)
    assert result.confidence == normalized.Confidence(kind="percent", value=Decimal("90"))
    assert result.systematics.confidence == normalized.Confidence(kind="percent", value=Decimal("68"))


def test_mixture_converts_angles_and_percentage_weights_without_renormalizing():
    value = systematic_localizations()[1]
    for component, error, weight in zip(value.systematics, ["6", "12"], ["52", "47"]):
        component.systematic_error = token(error)
        component.systematic_unit = units.UnitAngle.ARCMINUTE
        component.weight = reported.Percent(kind="percent", value=token(weight))
    assert normalized_localization(value).systematics == normalized.SystematicMixture(
        components=(
            normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("0.52")),
            normalized.SystematicMixtureComponent(error=Decimal("0.2"), weight=Decimal("0.47")),
        )
    )


@pytest.mark.parametrize("error", ["-1", "NaN", "Infinity"])
@pytest.mark.parametrize("mixture", [False, True])
def test_systematic_rejects_invalid_angular_error(error, mixture):
    with pytest.raises(ValueError):
        if mixture:
            normalized.SystematicMixtureComponent(error=Decimal(error), weight=Decimal("0.5"))
        else:
            normalized.RadialSystematic(error=Decimal(error))


@pytest.mark.parametrize("weight", ["0", "-1", "101", "NaN", "Infinity"])
def test_mixture_rejects_invalid_fractional_weight(weight):
    with pytest.raises(ValueError):
        normalized.SystematicMixtureComponent(error=Decimal("1"), weight=Decimal(weight))


@pytest.mark.parametrize("count", [0, 1])
def test_mixture_requires_multiple_components(count):
    component = normalized.SystematicMixtureComponent(error=Decimal("1"), weight=Decimal("0.5"))
    with pytest.raises(ValueError):
        normalized.SystematicMixture(components=(component,) * count)
