"""Tests for normalized scientific quantities."""

from datetime import timezone
from decimal import Decimal

import pytest
from reported_samples import event_duration
from reported_samples import event_time
from reported_samples import fluence
from reported_samples import flux
from reported_samples import localization
from reported_samples import magnitude
from reported_samples import redshift

from gcn_circular_parser import instruments
from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import units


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


def make_flux(**changes) -> reported.Flux:
    """Return a reported flux with selected changes."""
    fields = flux(0).model_dump()
    fields.update(changes)
    return reported.Flux(**fields)


def make_fluence(**changes) -> reported.Fluence:
    """Return a reported fluence with selected changes."""
    fields = fluence(0).model_dump()
    fields.update(changes)
    return reported.Fluence(**fields)


def relative_time(text: str, direction: str = "after") -> reported.RelativeTimeOffset:
    """Return an event-relative offset in seconds."""
    return reported.RelativeTimeOffset(
        kind="relative",
        offset=token(text),
        offset_unit=units.UnitTime.SECOND,
        direction=direction,
    )


def test_normalize_magnitude_limit_wraps_the_same_scientific_information():
    """Limit interpretation changes the wrapper, not the reported attributes."""
    measurement = make_magnitude(
        value=reported.NumericToken(text="2.15e1", segment_id=0),
        band="r",
        system=reported.PhotometricSystem(kind="ab"),
        time=event_time(0).value,
        time_role="midpoint",
        statistical_level=reported.SigmaLevel(kind="sigma", value=token("5")),
        instruments=[instruments.Instrument.TELESCOPE_LIVERPOOL],
    )
    expected = normalized.normalize(measurement)
    limit = normalized.normalize(make_magnitude(**{**measurement.model_dump(), "kind": "upper_limit"}))

    assert isinstance(expected, normalized.Magnitude)
    assert expected.value == Decimal("21.5")
    assert isinstance(expected.value, Decimal)
    assert isinstance(limit, normalized.UpperLimit)
    assert limit.quantity == expected


def test_normalize_magnitude_preserves_missing_attributes():
    """Absent observation information stays absent rather than inferred."""
    result = normalized.normalize(magnitude(0))

    assert result == normalized.Magnitude(
        value=Decimal("20.1"),
        uncertainty=None,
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
            normalized.Uncertainty(upper=Decimal("0.02"), lower=Decimal("0.02")),
        ),
        (
            reported.AsymmetricUncertainty(kind="asymmetric", upper=token("0.03"), lower=token("0.01")),
            normalized.Uncertainty(upper=Decimal("0.03"), lower=Decimal("0.01")),
        ),
    ],
)
def test_normalize_magnitude_preserves_uncertainty(uncertainty, expected):
    """Magnitude uncertainty retains its magnitudes without unit scaling."""
    result = normalized.normalize(make_magnitude(uncertainty=uncertainty))

    assert result.uncertainty == expected


@pytest.mark.parametrize("system", ["ab", "vega"])
def test_normalize_magnitude_preserves_band_and_system(system):
    """Normalization does not transform photometric bands or systems."""
    result = normalized.normalize(make_magnitude(band="Rc", system=reported.PhotometricSystem(kind=system)))

    assert result.band == "Rc"
    assert result.system == system


@pytest.mark.parametrize("kind", ["percent", "sigma"])
def test_normalize_magnitude_preserves_statistical_level(kind):
    """Percent and sigma levels remain distinct interpretations."""
    level_type = reported.Percent if kind == "percent" else reported.SigmaLevel
    result = normalized.normalize(make_magnitude(statistical_level=level_type(kind=kind, value=token("3"))))

    assert result.confidence == normalized.Confidence(kind=kind, value=Decimal("3"))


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

    assert result.time == normalized.RelativeTime(offset=Decimal(expected))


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
        "datetime": normalized.CalendarTime(2026, 1, 2, 3, 4, Decimal("5"), timezone.utc),
        "date": normalized.CalendarTime(year=2026, month=1, day=2),
        "time": normalized.CalendarTime(hour=3, minute=4, second=Decimal("5"), timezone=timezone.utc),
        "seconds_of_day": normalized.CalendarTime(hour=3, minute=4, second=Decimal("5")),
        "mjd": normalized.CalendarTime(2000, 1, 1, 12, 0, Decimal("0"), timezone.utc),
    }

    result = normalized.normalize(make_magnitude(time=values[kind]))

    assert result.time == expected[kind]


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

    assert result.time == normalized.CalendarTime(year=expected, month=2, day=3)


@pytest.mark.parametrize(
    ("kind", "is_peak"),
    [("ordinary", False), ("average", False), ("peak", True)],
)
def test_normalize_flux_peak_role(kind, is_peak):
    """Only a flux explicitly reported as peak receives the peak flag."""
    result = normalized.normalize(make_flux(kind=kind))

    assert isinstance(result, normalized.Flux)
    assert result.is_peak is is_peak


def test_normalize_flux_upper_limit_wraps_one_flux():
    """An upper limit wraps a non-peak flux with the same measurements."""
    measurement = make_flux(kind="ordinary")
    expected = normalized.normalize(measurement)
    result = normalized.normalize(make_flux(**{**measurement.model_dump(), "kind": "upper_limit"}))

    assert isinstance(result, normalized.UpperLimit)
    assert result.quantity == expected
    assert result.quantity.is_peak is False


def test_normalize_fluence_returns_erg_per_square_centimeter_measurement():
    """Fluence normalization returns its scaled value without a unit field."""
    result = normalized.normalize(make_fluence())

    assert result == normalized.Fluence(
        value=Decimal("0.0000012"),
        uncertainty=None,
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
            normalized.Uncertainty(upper=Decimal("0.0002"), lower=Decimal("0.0002")),
        ),
        (
            reported.AsymmetricUncertainty(kind="asymmetric", upper=token("0.3"), lower=token("0.1")),
            normalized.Uncertainty(upper=Decimal("0.0003"), lower=Decimal("0.0001")),
        ),
    ],
)
def test_normalize_flux_and_fluence_apply_shared_scale_once(make_quantity, uncertainty, expected):
    """A shared exponent scales the value and every uncertainty magnitude once."""
    result = normalized.normalize(
        make_quantity(
            value=token("1.2"),
            uncertainty=uncertainty,
            scale=reported.IntegerToken(text="-3", segment_id=0),
        )
    )

    assert result.value == Decimal("0.0012")
    assert result.uncertainty == expected


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
def test_normalize_flux_and_fluence_preserve_inline_exponents(make_quantity):
    """Inline scientific notation keeps its numerical meaning without a shared scale."""
    result = normalized.normalize(make_quantity(value=token("8.2e-11"), scale=None))

    assert result.value == Decimal("8.2e-11")


@pytest.mark.parametrize("unit", list(units.UnitFlux))
def test_normalize_flux_preserves_units(unit):
    """Flux normalization does not convert between physical flux units."""
    result = normalized.normalize(make_flux(unit=unit))

    assert result.unit is unit


@pytest.mark.parametrize("absorption", [None, "absorbed", "unabsorbed"])
def test_normalize_flux_preserves_absorption(absorption):
    """The reported absorption treatment remains unchanged."""
    result = normalized.normalize(make_flux(absorption=absorption))

    assert result.absorption == absorption


def test_normalize_flux_preserves_energy_band_confidence_and_instruments():
    """Flux attributes use the existing public normalization conventions."""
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
            statistical_level=level,
            instruments=source_instruments,
        )
    )

    assert result.energy_band == normalized.EnergyBand(start=Decimal("2000"), end=Decimal("4000000"))
    assert result.confidence == normalized.Confidence(kind="percent", value=Decimal("95"))
    assert result.instruments == tuple(source_instruments)


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (reported.Percent(kind="percent", value=token("90")), normalized.Confidence("percent", Decimal("90"))),
        (reported.SigmaLevel(kind="sigma", value=token("5")), normalized.Confidence("sigma", Decimal("5"))),
    ],
)
def test_normalize_flux_preserves_statistical_levels(level, expected):
    """Flux confidence keeps percentage and sigma interpretations distinct."""
    result = normalized.normalize(make_flux(statistical_level=level))

    assert result.confidence == expected


@pytest.mark.parametrize("make_quantity", [make_flux, make_fluence])
def test_normalize_flux_and_fluence_keep_optional_attributes_absent(make_quantity):
    """Missing common attributes remain absent."""
    result = normalized.normalize(make_quantity(scale=None))

    assert result.uncertainty is None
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

    assert result.integration_duration == Decimal("0.064")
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

    assert result.integration_duration == expected
    assert result.integration_bounds is None


def test_normalize_flux_start_and_duration_do_not_invent_end():
    """A supplied start and duration remain exactly those two facts."""
    window = reported.TimeInterval(
        start=relative_time("2.5", "before"),
        end=None,
        duration=token("4"),
        duration_unit=units.UnitTime.SECOND,
    )

    result = normalized.normalize(make_flux(integration_window=window))

    assert result.integration_duration == Decimal("4")
    assert result.integration_bounds == normalized.TimeBounds(
        start=normalized.RelativeTime(Decimal("-2.5")),
    )


def test_normalize_fluence_end_and_duration_forward_reference_year():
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

    assert result.integration_duration == Decimal("180")
    assert result.integration_bounds == normalized.TimeBounds(
        end=normalized.CalendarTime(year=1999, month=1, day=2),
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
    assert result.integration_bounds == normalized.TimeBounds(
        start=normalized.RelativeTime(Decimal("10")),
        end=normalized.RelativeTime(Decimal("-5")),
    )


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (normalized.RelativeTime(Decimal("1")), None),
        (None, normalized.RelativeTime(Decimal("2"))),
        (normalized.RelativeTime(Decimal("1")), normalized.RelativeTime(Decimal("2"))),
    ],
)
def test_time_bounds_accept_supplied_boundaries(start, end):
    """Either boundary alone or both boundaries form valid time bounds."""
    assert normalized.TimeBounds(start=start, end=end) == normalized.TimeBounds(start, end)


def test_time_bounds_reject_empty_construction():
    """Time bounds cannot represent an empty interval."""
    with pytest.raises(ValueError):
        normalized.TimeBounds()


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

    assert result.uncertainty is None
    assert result.err_upper is None
    assert result.err_lower is None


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


def test_normalize_rejects_an_unimplemented_reported_quantity():
    """Reported quantities without a normalizer remain explicitly unsupported."""
    with pytest.raises(NotImplementedError):
        normalized.normalize(localization(0))


def test_normalize_duration_converts_minutes_to_seconds_once():
    """A duration value is converted to seconds exactly once."""
    result = normalized.normalize(event_duration(0, text="2", unit=units.UnitTime.MINUTE))

    assert result.value == Decimal("120")


def test_normalize_duration_keeps_missing_uncertainty_absent():
    """An omitted duration uncertainty remains absent after normalization."""
    result = normalized.normalize(event_duration(0))

    assert result.uncertainty is None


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

    assert result.uncertainty == normalized.Uncertainty(
        upper=Decimal("30"),
        lower=Decimal("30"),
    )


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

    assert result.uncertainty == normalized.Uncertainty(
        upper=Decimal("1800"),
        lower=Decimal("900"),
    )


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


@pytest.mark.parametrize(
    ("level", "expected_kind", "expected_value"),
    [
        (reported.Percent(kind="percent", value=token("95")), "percent", Decimal("95")),
        (reported.SigmaLevel(kind="sigma", value=token("3.5")), "sigma", Decimal("3.5")),
    ],
)
def test_normalize_duration_preserves_statistical_level(level, expected_kind, expected_value):
    """Percent and sigma levels keep their kind and numerical value."""
    result = normalized.normalize(make_duration(statistical_level=level))

    assert result.confidence.kind == expected_kind
    assert result.confidence.value == expected_value


def test_normalize_duration_keeps_missing_statistical_level_absent():
    """An omitted duration statistical level does not gain a confidence value."""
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

    assert result.value == normalized.CalendarTime(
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
