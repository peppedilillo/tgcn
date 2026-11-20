"""Units of measures and their conversion."""

from decimal import Decimal
from enum import StrEnum
from typing import Literal

from ._repr import enum_repr


class _Unit(StrEnum):
    __repr__ = enum_repr


class UnitTime(_Unit):
    MILLISECOND = "millisecond"
    SECOND = "second"
    KILOSECOND = "kilosecond"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class UnitAngle(_Unit):
    DEGREE = "degree"
    ARCMINUTE = "arcminute"
    ARCSECOND = "arcsecond"
    SEXAGESIMAL_HOUR = "sexagesimal_hour"
    SEXAGESIMAL_MINUTE = "sexagesimal_minute"
    SEXAGESIMAL_SECOND = "sexagesimal_second"


class UnitEnergy(_Unit):
    KILOELECTRONVOLT = "kiloelectronvolt"
    MEGAELECTRONVOLT = "megaelectronvolt"
    GIGAELECTRONVOLT = "gigaelectronvolt"
    TERAELECTRONVOLT = "teraelectronvolt"


class UnitFlux(_Unit):
    PH_CM2_S = "ph/cm2/s"
    ERG_CM2_S = "erg/cm2/s"
    MILLICRAB = "millicrab"


class UnitRadioFlux(_Unit):
    JANSKY = "Jy"
    MILLIJANSKY = "mJy"
    MICROJANSKY = "uJy"
    JANSKY_PER_BEAM = "Jy/beam"
    MILLIJANSKY_PER_BEAM = "mJy/beam"
    MICROJANSKY_PER_BEAM = "uJy/beam"


class UnitFrequency(_Unit):
    HERTZ = "hertz"
    KILOHERTZ = "kilohertz"
    MEGAHERTZ = "megahertz"
    GIGAHERTZ = "gigahertz"


class UnitFluence(_Unit):
    ERG_CM2 = "erg/cm2"


class UnitDimensionless(_Unit):
    DIMENSIONLESS = "dimensionless"
    MAGNITUDE = "magnitude"


# fmt: off
type UnitAngularDistance = (
    Literal[UnitAngle.DEGREE]
    | Literal[UnitAngle.ARCSECOND]
    | Literal[UnitAngle.ARCMINUTE]
)

type Unit = (
    UnitFluence
    | UnitTime
    | UnitAngle
    | UnitAngularDistance
    | UnitEnergy
    | UnitFlux
    | UnitRadioFlux
    | UnitFrequency
    | UnitDimensionless
)
# fmt: on


_FREQUENCY_TO_GHZ = {
    UnitFrequency.HERTZ: Decimal("1e-9"),
    UnitFrequency.KILOHERTZ: Decimal("1e-6"),
    UnitFrequency.MEGAHERTZ: Decimal("1e-3"),
    UnitFrequency.GIGAHERTZ: Decimal("1"),
}

_RADIO_TO_JY = {
    UnitRadioFlux.JANSKY: (Decimal("1"), UnitRadioFlux.JANSKY),
    UnitRadioFlux.MILLIJANSKY: (Decimal("1e-3"), UnitRadioFlux.JANSKY),
    UnitRadioFlux.MICROJANSKY: (Decimal("1e-6"), UnitRadioFlux.JANSKY),
    UnitRadioFlux.JANSKY_PER_BEAM: (Decimal("1"), UnitRadioFlux.JANSKY_PER_BEAM),
    UnitRadioFlux.MILLIJANSKY_PER_BEAM: (Decimal("1e-3"), UnitRadioFlux.JANSKY_PER_BEAM),
    UnitRadioFlux.MICROJANSKY_PER_BEAM: (Decimal("1e-6"), UnitRadioFlux.JANSKY_PER_BEAM),
}


def frequency_to_ghz(value: Decimal, unit: UnitFrequency) -> Decimal:
    return value * _FREQUENCY_TO_GHZ[unit]


def radio_flux_to_jy(value: Decimal, unit: UnitRadioFlux) -> tuple[Decimal, UnitRadioFlux]:
    """Convert the prefix while preserving whether the value is per beam."""
    factor, normalized_unit = _RADIO_TO_JY[unit]
    return value * factor, normalized_unit


_ENERGY_TO_KEV = {
    UnitEnergy.KILOELECTRONVOLT: Decimal("1"),
    UnitEnergy.MEGAELECTRONVOLT: Decimal("1e3"),
    UnitEnergy.GIGAELECTRONVOLT: Decimal("1e6"),
    UnitEnergy.TERAELECTRONVOLT: Decimal("1e9"),
}

_TIME_TO_SECONDS = {
    UnitTime.MILLISECOND: Decimal("1e-3"),
    UnitTime.SECOND: Decimal("1"),
    UnitTime.KILOSECOND: Decimal("1e3"),
    UnitTime.MINUTE: Decimal("6e1"),
    UnitTime.HOUR: Decimal("3.6e3"),
    UnitTime.DAY: Decimal("8.64e4"),
    # julian month and julian year
    UnitTime.MONTH: Decimal("2.6298e6"),
    UnitTime.YEAR: Decimal("3.15576e7"),
}

_ANGLE_TO_DEGREES = {
    UnitAngle.DEGREE: (Decimal("1"), Decimal("1")),
    UnitAngle.ARCMINUTE: (Decimal("1"), Decimal("60")),
    UnitAngle.ARCSECOND: (Decimal("1"), Decimal("3600")),
    UnitAngle.SEXAGESIMAL_HOUR: (Decimal("15"), Decimal("1")),
    UnitAngle.SEXAGESIMAL_MINUTE: (Decimal("15"), Decimal("60")),
    UnitAngle.SEXAGESIMAL_SECOND: (Decimal("15"), Decimal("3600")),
}


# A note of caution on these conversion, which we use for normalization too. If we
# have a decimal like 1.000000000000000000000000000001, multiplying it by 1 would
# result a decimal 1. this is because multiplication rounds-off under the default
# decimal context, which spans 28 digits. This could be fixed by setting a local
# context opportunely under which we perform multiplication. I don't expect this
# comlication to ever buy us something so I'm excluding it, for now.
# See test_same_unit_conversion_preserves_value in tests/test_units.py.
def energy_to_kev(value: Decimal, unit: UnitEnergy) -> Decimal:
    return value * _ENERGY_TO_KEV[unit]


def time_to_second(value: Decimal, unit: UnitTime) -> Decimal:
    return value * _TIME_TO_SECONDS[unit]


def angle_to_degree(value: Decimal, unit: UnitAngle) -> Decimal:
    """Convert an angle to degrees without passing Decimal through a float."""
    numerator, denominator = _ANGLE_TO_DEGREES[unit]
    return value * numerator / denominator
