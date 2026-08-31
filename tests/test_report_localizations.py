"""Tests for localization representation validators."""

from pydantic import ValidationError
import pytest

from gcn_circular_parser.reports import CoordinateAxisError
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import LocalizationAnnulus
from gcn_circular_parser.reports import LocalizationCircle
from gcn_circular_parser.reports import LocalizationEllipse
from gcn_circular_parser.reports import LocalizationPolygon
from gcn_circular_parser.reports import LocalizationRectangle
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import UnitAngle
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken


def sky_position() -> SkyPosition:
    """Return a valid decimal sky position."""
    return SkyPosition(
        representations=[
            DecimalCoordinatePair(
                notation="decimal",
                ra=NumericToken(text="12.5"),
                dec=NumericToken(text="-4.2"),
            )
        ]
    )


def uncertainty() -> SymmetricUncertainty:
    """Return one valid symmetric coordinate uncertainty."""
    return SymmetricUncertainty(kind="symmetric", magnitude=UnsignedNumericToken(text="0.1"))


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_circle_requires_an_angular_radius(unit):
    """A circle accepts each angular-distance unit."""
    circle = LocalizationCircle(
        kind="circle",
        position=sky_position(),
        radius=UnsignedNumericToken(text="1"),
        radius_unit=unit,
        radius_relation="eq",
        radius_uncertainty=None,
        level=None,
        error_role="statistical",
    )

    assert circle.radius_unit.value == unit


def test_coordinate_axis_error_rejects_nonangular_units():
    """A coordinate-axis error is always angular."""
    with pytest.raises(ValidationError, match="unit"):
        CoordinateAxisError(unit=UnitTime.SECOND, uncertainty=uncertainty())


def test_rectangle_accepts_sexagesimal_seconds_for_ra_error():
    """A rectangle may express its RA error in sexagesimal seconds."""
    rectangle = LocalizationRectangle(
        kind="rectangle",
        position=sky_position(),
        ra_error=CoordinateAxisError(unit=UnitAngle.SEXAGESIMAL_SECOND, uncertainty=uncertainty()),
        dec_error=CoordinateAxisError(unit=UnitAngle.ARCSECOND, uncertainty=uncertainty()),
        error_role=None,
        level=None,
    )

    assert rectangle.ra_error.unit is UnitAngle.SEXAGESIMAL_SECOND


def test_ellipse_rejects_a_zero_axis():
    """An ellipse requires both semi-axes to have positive lengths."""
    with pytest.raises(ValidationError, match="ellipse axes"):
        LocalizationEllipse(
            kind="ellipse",
            position=sky_position(),
            semi_major=UnsignedNumericToken(text="0"),
            semi_major_unit="degree",
            semi_minor=UnsignedNumericToken(text="0.5"),
            semi_minor_unit="arcminute",
            rotation=None,
            error_role=None,
            level=None,
        )


def test_polygon_requires_three_vertices():
    """A polygon needs at least three sky-position vertices."""
    with pytest.raises(ValidationError, match="vertices"):
        LocalizationPolygon(kind="polygon", vertices=[sky_position()] * 2, center=None, level=None)


def test_annulus_accepts_an_angular_radius():
    """An annulus retains its angular radius and relation."""
    annulus = LocalizationAnnulus(
        kind="annulus",
        center=sky_position(),
        radius=UnsignedNumericToken(text="1"),
        radius_unit="arcminute",
        radius_relation="gte",
        radius_uncertainty=None,
        level=None,
    )

    assert annulus.radius_relation == "gte"
