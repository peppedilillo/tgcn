"""Tests for normalized scientific quantities."""

from datetime import timezone
from decimal import Decimal

import pytest
from reported_samples import event_duration
from reported_samples import event_time
from reported_samples import magnitude
from reported_samples import redshift

from gcn_circular_parser import instruments
from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import units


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
        normalized.normalize(magnitude(0))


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
