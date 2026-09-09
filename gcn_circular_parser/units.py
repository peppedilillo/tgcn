from decimal import Decimal
from enum import StrEnum
from typing import Literal


class UnitTime(StrEnum):
    MILLISECOND = "millisecond"
    SECOND = "second"
    KILOSECOND = "kilosecond"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class UnitAngle(StrEnum):
    DEGREE = "degree"
    ARCMINUTE = "arcminute"
    ARCSECOND = "arcsecond"
    SEXAGESIMAL_HOUR = "sexagesimal_hour"
    SEXAGESIMAL_MINUTE = "sexagesimal_minute"
    SEXAGESIMAL_SECOND = "sexagesimal_second"


class UnitEnergy(StrEnum):
    KILOELECTRONVOLT = "kiloelectronvolt"
    MEGAELECTRONVOLT = "megaelectronvolt"
    GIGAELECTRONVOLT = "gigaelectronvolt"
    TERAELECTRONVOLT = "teraelectronvolt"


class UnitFlux(StrEnum):
    PH_CM2_S = "ph/cm2/s"
    ERG_CM2_S = "erg/cm2/s"
    MILLICRAB = "millicrab"


# fmt: off
type UnitAngularDistance = (
    Literal[UnitAngle.DEGREE]
    | Literal[UnitAngle.ARCSECOND]
    | Literal[UnitAngle.ARCMINUTE]
)

type Unit = (
    UnitTime
    | UnitAngle
    | UnitAngularDistance
    | UnitEnergy
    | UnitFlux
)
# fmt: on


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


def energy_to_kev(value: Decimal, unit: UnitEnergy) -> Decimal:
    return value * _ENERGY_TO_KEV[unit]


def time_to_second(value: Decimal, unit: UnitTime) -> Decimal:
    return value * _TIME_TO_SECONDS[unit]


def angle_to_degree(value: Decimal, unit: UnitAngle) -> Decimal:
    """Convert an angle to degrees without passing Decimal through a float."""
    numerator, denominator = _ANGLE_TO_DEGREES[unit]
    return value * numerator / denominator
