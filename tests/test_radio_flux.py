"""Radio measurements preserve frequency, image noise, and observing epoch."""

from decimal import Decimal

from _reported_samples import event_time
from _reported_samples import radio_flux
from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser.units import UnitFrequency
from gcn_circular_parser.units import UnitRadioFlux


def token(text, segment_id=0):
    return reported.UnsignedNumericToken(text=text, segment_id=segment_id)


@pytest.mark.parametrize(
    "unit, value, output_unit",
    [
        ("Jy", "2", "Jy"),
        ("mJy", "0.002", "Jy"),
        ("uJy", "0.000002", "Jy"),
        ("Jy/beam", "2", "Jy/beam"),
        ("mJy/beam", "0.002", "Jy/beam"),
        ("uJy/beam", "0.000002", "Jy/beam"),
    ],
)
def test_flux_prefix_conversion_preserves_per_beam(unit, value, output_unit):
    result = normalized.normalize(radio_flux(value=token("2"), unit=unit))

    assert result.value == Decimal(value)
    assert result.unit == output_unit


def test_integrated_flux_keeps_uncertainty_and_image_rms_distinct():
    """GCN 41594 reports 157 +/- 9 uJy with 5.3 uJy/beam image RMS."""
    quantity = radio_flux(
        value=token("157"),
        unit="uJy",
        measurement="integrated",
        uncertainty=reported.SymmetricUncertainty(kind="symmetric", magnitude=token("9")),
        rms=reported.ImageRMS(value=token("5.3"), unit="uJy/beam"),
    )

    result = normalized.normalize(quantity)

    assert result.value == Decimal("0.000157")
    assert (result.err_lower, result.err_upper) == (Decimal("0.000009"), Decimal("0.000009"))
    assert result.rms == normalized.ImageRMS(value=Decimal("0.0000053"), unit=UnitRadioFlux.JANSKY_PER_BEAM)
    assert result.measurement == "integrated"
    assert result.unit == UnitRadioFlux.JANSKY


def test_shared_exponent_scales_errors_but_not_independent_rms():
    quantity = radio_flux(
        value=token("1.5"),
        unit="mJy",
        scale=reported.IntegerToken(text="-2", segment_id=0),
        uncertainty=reported.AsymmetricUncertainty(kind="asymmetric", upper=token("0.3"), lower=token("0.2")),
        rms=reported.ImageRMS(value=token("4"), unit="uJy/beam"),
    )

    result = normalized.normalize(quantity)

    assert result.value == Decimal("0.000015")
    assert (result.err_lower, result.err_upper) == (Decimal("0.000002"), Decimal("0.000003"))
    assert result.rms.value == Decimal("0.000004")


def test_inline_exponent_cannot_also_receive_shared_scale():
    with pytest.raises(ValidationError, match="scale must be null"):
        radio_flux(value=token("1e-3"), scale=reported.IntegerToken(text="-3", segment_id=0))


@pytest.mark.parametrize(
    "unit, value",
    [
        (UnitFrequency.HERTZ, "97500000000"),
        (UnitFrequency.KILOHERTZ, "97500000"),
        (UnitFrequency.MEGAHERTZ, "97500"),
        (UnitFrequency.GIGAHERTZ, "97.5"),
    ],
)
def test_observing_frequency_normalizes_to_ghz(unit, value):
    quantity = radio_flux(frequency=reported.Frequency(value=token(value), unit=unit))

    assert normalized.normalize(quantity).frequency.value == Decimal("97.5")


def test_frequency_range_round_trips_without_inventing_center():
    quantity = radio_flux(
        frequency=reported.FrequencyRange(
            start=reported.Frequency(value=token("4820"), unit="megahertz"),
            end=reported.Frequency(value=token("5.33"), unit="gigahertz"),
        )
    )

    parsed = TypeAdapter(reported.Quantity).validate_json(quantity.model_dump_json())

    assert parsed == quantity
    assert normalized.normalize(parsed).frequency == normalized.FrequencyRange(
        start=Decimal("4.820"), end=Decimal("5.33")
    )


@pytest.mark.parametrize("frequency, value, rms", [("6", "59", "7"), ("10", "90", "8"), ("15", "125", "10")])
def test_benchmark_peak_keeps_rms_without_inventing_uncertainty(frequency, value, rms):
    """GCN 43952 gives image peaks and noise, not explicit flux errors."""
    quantity = radio_flux(
        value=token(value),
        frequency=reported.Frequency(value=token(frequency), unit="gigahertz"),
        rms=reported.ImageRMS(value=token(rms), unit="uJy/beam"),
        time=reported.RelativeTimeOffset(kind="relative", offset=token("2.04"), offset_unit="day", direction="after"),
        time_role="midpoint",
    )

    result = normalized.normalize(quantity)

    assert result.value == Decimal(value) * Decimal("1e-6")
    assert result.rms.value == Decimal(rms) * Decimal("1e-6")
    assert (result.err_lower, result.err_upper) == (None, None)
    assert result.confidence is None
    assert result.time == normalized.TimeRelative(offset=Decimal("176256"))
    assert result.time_role == "midpoint"


@pytest.mark.parametrize("frequency, value", [("6", "24"), ("10", "24"), ("15", "27")])
def test_benchmark_limit_preserves_sigma_and_midpoint(frequency, value):
    """GCN 44476 provides three 3-sigma limits at a shared midpoint."""
    quantity = radio_flux(
        value=token(value),
        unit="uJy",
        kind="upper_limit",
        measurement=None,
        frequency=reported.Frequency(value=token(frequency), unit="gigahertz"),
        confidence_level=reported.SigmaLevel(kind="sigma", value=token("3")),
        time=event_time(0).value,
        time_role="midpoint",
    )

    result = normalized.normalize(quantity)

    assert isinstance(result, normalized.UpperLimit)
    assert result.quantity.value == Decimal(value) * Decimal("1e-6")
    assert result.quantity.frequency.value == Decimal(frequency)
    assert result.quantity.confidence == normalized.Confidence(kind="sigma", value=Decimal("3"))
    assert result.quantity.time == normalized.normalize(event_time(0)).value
    assert result.quantity.time_role == "midpoint"


def test_time_role_requires_a_time():
    with pytest.raises(ValidationError, match="time role requires"):
        radio_flux(time_role="midpoint")


def test_unstated_metadata_remains_absent():
    result = normalized.normalize(radio_flux(measurement=None))

    assert result.frequency is None
    assert result.time is None
    assert result.rms is None
    assert result.measurement is None


def test_radio_preview_exposes_frequency_unit_and_measurement():
    result = normalized.normalize(
        radio_flux(
            frequency=reported.Frequency(value=token("6"), unit="gigahertz"),
        )
    )

    assert "frequency=Frequency(" in repr(result)
    assert "UnitFrequency.GIGAHERTZ" in repr(result)
    assert "JANSKY_PER_BEAM" in repr(result)
    assert "measurement='peak'" in repr(result)
