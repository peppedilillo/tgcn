"""Tests for localization representation validators."""

from pydantic import ValidationError
import pytest
from report_samples import relation
from report_samples import scalar

from gcn_circular_parser.reports import CoordinateAxisError
from gcn_circular_parser.reports import CoordinateFrame
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import LocalizationAnnulus
from gcn_circular_parser.reports import LocalizationCircle
from gcn_circular_parser.reports import LocalizationEllipse
from gcn_circular_parser.reports import LocalizationPolygon
from gcn_circular_parser.reports import LocalizationRectangle
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import UnitAngle
from gcn_circular_parser.reports import UnitTime
from gcn_circular_parser.reports import UnsignedNumericToken


def sky_position() -> SkyPosition:
    """Return a valid decimal J2000 sky position."""
    return SkyPosition(
        representations=[
            DecimalCoordinatePair(
                notation="decimal",
                ra=scalar("12.5", "degree"),
                dec=scalar("-4.2", "degree"),
            )
        ],
        frame=CoordinateFrame(kind="j2000"),
    )


def uncertainty() -> SymmetricUncertainty:
    """Return one valid symmetric coordinate uncertainty."""
    return SymmetricUncertainty(
        kind="symmetric",
        magnitude=UnsignedNumericToken(text="0.1"),
    )


def axis_error(unit: str) -> CoordinateAxisError:
    """Return a coordinate-axis error with UNIT."""
    return CoordinateAxisError(unit=UnitAngle(unit), uncertainty=uncertainty())


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_circle_requires_an_angular_radius(unit):
    """A circle accepts each supported angular radius unit."""
    circle = LocalizationCircle(
        kind="circle",
        position=sky_position(),
        radius=relation("1", unit),
        level=None,
        error_role="statistical",
    )

    assert circle.radius.value.unit.value == unit

    with pytest.raises(ValidationError) as error:
        LocalizationCircle(
            kind="circle",
            position=sky_position(),
            radius=relation("1", "second"),
            level=None,
            error_role="statistical",
        )


def test_rectangle_accepts_sexagesimal_seconds_for_ra_error():
    """A rectangle accepts sexagesimal seconds for its RA error."""
    rectangle = LocalizationRectangle(
        kind="rectangle",
        position=sky_position(),
        ra_error=axis_error("sexagesimal_second"),
        dec_error=axis_error("arcsecond"),
        error_role="statistical",
        level=None,
    )

    assert rectangle.ra_error.unit is UnitAngle.SEXAGESIMAL_SECOND


def test_coordinate_axis_error_rejects_nonangular_units():
    """A coordinate-axis error is always angular."""
    with pytest.raises(ValidationError) as error:
        CoordinateAxisError(unit=UnitTime.SECOND, uncertainty=uncertainty())

    assert "degree" in str(error.value)


@pytest.mark.parametrize(
    ("semi_major_unit", "semi_minor_unit", "is_valid"),
    [
        ("degree", "arcminute", True),
        ("second", "arcsecond", False),
        ("arcsecond", "second", False),
    ],
)
def test_ellipse_requires_angular_axes(semi_major_unit, semi_minor_unit, is_valid):
    """Both ellipse axes must use supported angular units."""
    arguments = {
        "kind": "ellipse",
        "position": sky_position(),
        "semi_major": scalar("1", semi_major_unit),
        "semi_minor": scalar("0.5", semi_minor_unit),
        "rotation": None,
        "error_role": "statistical",
        "level": None,
    }

    if is_valid:
        assert LocalizationEllipse(**arguments).semi_major.unit.value == semi_major_unit
    else:
        with pytest.raises(ValidationError) as error:
            LocalizationEllipse(**arguments)

        assert "degree" in str(error.value)


def test_polygon_requires_three_vertices():
    """A polygon needs at least three sky-position vertices."""
    polygon = LocalizationPolygon(kind="polygon", vertices=[sky_position()] * 3, level=None)

    with pytest.raises(ValidationError) as error:
        LocalizationPolygon(kind="polygon", vertices=[sky_position()] * 2, level=None)

    assert len(polygon.vertices) == 3
    assert "vertices" in str(error.value)


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_annulus_requires_an_angular_radius(unit):
    """An annulus accepts each supported angular radius unit."""
    annulus = LocalizationAnnulus(
        kind="annulus",
        center=sky_position(),
        radius=relation("1", unit),
        level=None,
    )

    assert annulus.radius.value.unit.value == unit

    with pytest.raises(ValidationError) as error:
        LocalizationAnnulus(
            kind="annulus",
            center=sky_position(),
            radius=relation("1", "second"),
            level=None,
        )
