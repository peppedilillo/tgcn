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
