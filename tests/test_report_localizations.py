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
from gcn_circular_parser.reports import SourceUnit
from gcn_circular_parser.reports import SymmetricUncertainty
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
    return CoordinateAxisError(unit=SourceUnit(kind=unit, text=None), uncertainty=uncertainty())


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_circle_requires_an_angular_radius(unit):
    """A circle accepts each supported angular radius unit."""
    circle = LocalizationCircle(
        kind="circle",
        position=sky_position(),
        radius=relation("1", unit),
        level=None,
        role="statistical",
    )

    assert circle.radius.value.unit.kind == unit

    with pytest.raises(ValidationError) as error:
        LocalizationCircle(
            kind="circle",
            position=sky_position(),
            radius=relation("1", "second"),
            level=None,
            role="statistical",
        )

    assert "circle radius" in str(error.value)


def test_rectangle_accepts_seconds_of_time_for_ra_error():
    """A rectangle accepts seconds of time for its RA error."""
    rectangle = LocalizationRectangle(
        kind="rectangle",
        position=sky_position(),
        ra_error=axis_error("second_of_time"),
        dec_error=axis_error("arcsecond"),
        error_role="statistical",
        level=None,
    )

    assert rectangle.ra_error.unit.kind == "second_of_time"


def test_rectangle_rejects_seconds_of_time_for_dec_error():
    """A rectangle does not accept seconds of time for its Dec error."""
    with pytest.raises(ValidationError) as error:
        LocalizationRectangle(
            kind="rectangle",
            position=sky_position(),
            ra_error=axis_error("arcsecond"),
            dec_error=axis_error("second_of_time"),
            error_role="statistical",
            level=None,
        )

    assert "Dec error" in str(error.value)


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
        assert LocalizationEllipse(**arguments).semi_major.unit.kind == semi_major_unit
    else:
        with pytest.raises(ValidationError) as error:
            LocalizationEllipse(**arguments)

        assert "ellipse axes" in str(error.value)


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

    assert annulus.radius.value.unit.kind == unit

    with pytest.raises(ValidationError) as error:
        LocalizationAnnulus(
            kind="annulus",
            center=sky_position(),
            radius=relation("1", "second"),
            level=None,
        )

    assert "annulus radius" in str(error.value)
