"""Tests for unit conversion helpers."""

from decimal import Decimal

import pytest

from gcn_circular_parser import units


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (units.UnitTime.MILLISECOND, Decimal("0.002")),
        (units.UnitTime.SECOND, Decimal("2")),
        (units.UnitTime.KILOSECOND, Decimal("2000")),
        (units.UnitTime.MINUTE, Decimal("120")),
        (units.UnitTime.HOUR, Decimal("7200")),
        (units.UnitTime.DAY, Decimal("172800")),
        (units.UnitTime.MONTH, Decimal("5259600")),
        (units.UnitTime.YEAR, Decimal("63115200")),
    ],
)
def test_time_to_second_converts_fixed_units(unit, expected):
    """Fixed time units convert two source units to seconds."""
    assert units.time_to_second(Decimal("2"), unit) == expected


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (units.UnitEnergy.KILOELECTRONVOLT, Decimal("2")),
        (units.UnitEnergy.MEGAELECTRONVOLT, Decimal("2000")),
        (units.UnitEnergy.GIGAELECTRONVOLT, Decimal("2000000")),
        (units.UnitEnergy.TERAELECTRONVOLT, Decimal("2000000000")),
    ],
)
def test_energy_to_kev_converts_supported_units(unit, expected):
    """Supported energy units convert two source units to keV."""
    assert units.energy_to_kev(Decimal("2"), unit) == expected


@pytest.mark.parametrize(
    ("unit", "value", "expected"),
    [
        (units.UnitAngle.DEGREE, "2", Decimal("2")),
        (units.UnitAngle.ARCMINUTE, "30", Decimal("0.5")),
        (units.UnitAngle.ARCSECOND, "1800", Decimal("0.5")),
        (units.UnitAngle.SEXAGESIMAL_HOUR, "2", Decimal("30")),
        (units.UnitAngle.SEXAGESIMAL_MINUTE, "2", Decimal("0.5")),
        (units.UnitAngle.SEXAGESIMAL_SECOND, "120", Decimal("0.5")),
    ],
)
def test_angle_to_degree_converts_angular_and_hour_angle_units(unit, value, expected):
    """Angular and coordinate-native time units convert to degrees."""
    assert units.angle_to_degree(Decimal(value), unit) == expected
