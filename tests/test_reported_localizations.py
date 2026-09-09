"""Tests for localization representation validators."""

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser import reported
from gcn_circular_parser import units


def sky_position() -> reported.SkyPosition:
    """Return a valid decimal sky position."""
    return reported.SkyPosition(
        representations=[
            reported.DecimalCoordinatePair(
                notation="decimal",
                ra=reported.NumericToken(text="12.5", segment_id=0),
                dec=reported.NumericToken(text="-4.2", segment_id=0),
            )
        ]
    )


def uncertainty() -> reported.SymmetricUncertainty:
    """Return one valid symmetric coordinate uncertainty."""
    return reported.SymmetricUncertainty(
        kind="symmetric", magnitude=reported.UnsignedNumericToken(text="0.1", segment_id=0)
    )


def percent(value: str) -> reported.Percent:
    """Return a percentage preserving VALUE's spelling."""
    return reported.Percent(kind="percent", value=reported.UnsignedNumericToken(text=value, segment_id=0))


def specialized_localizations() -> (
    list[
        reported.CircleWithRadialSystematic
        | reported.CircleWithSystematicMixture
        | reported.EllipseWithRadialSystematic
    ]
):
    """Return one valid localization for each systematic-error representation."""
    circle_fields = {
        "position": sky_position(),
        "radius": reported.UnsignedNumericToken(text="2.61", segment_id=0),
        "radius_unit": "degree",
        "level": percent("68"),
        "error_role": "statistical",
    }
    return [
        reported.CircleWithRadialSystematic(
            kind="circle-with-radial-systematic",
            **circle_fields,
            systematic_error=reported.UnsignedNumericToken(text="2", segment_id=0),
            systematic_unit="degree",
        ),
        reported.CircleWithSystematicMixture(
            kind="circle-with-systematic-mixture",
            **circle_fields,
            systematics=[
                reported.SystematicMixtureComponent(
                    systematic_error=reported.UnsignedNumericToken(text="1.8", segment_id=0),
                    systematic_unit="degree",
                    weight=percent("52"),
                ),
                reported.SystematicMixtureComponent(
                    systematic_error=reported.UnsignedNumericToken(text="4.1", segment_id=0),
                    systematic_unit="degree",
                    weight=percent("47"),
                ),
            ],
        ),
        reported.EllipseWithRadialSystematic(
            kind="ellipse-with-radial-systematic",
            position=sky_position(),
            semi_major=reported.UnsignedNumericToken(text="0.17", segment_id=0),
            semi_major_unit="degree",
            semi_minor=reported.UnsignedNumericToken(text="0.14", segment_id=0),
            semi_minor_unit="degree",
            rotation=None,
            level=percent("90"),
            error_role="statistical",
            systematic_error=reported.UnsignedNumericToken(text="0.1", segment_id=0),
            systematic_unit="degree",
            systematic_level=percent("90"),
        ),
    ]


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_circle_requires_an_angular_radius(unit):
    """A circle accepts each angular-distance unit."""
    circle = reported.LocalizationCircle(
        kind="circle",
        position=sky_position(),
        radius=reported.UnsignedNumericToken(text="1", segment_id=0),
        radius_unit=unit,
        level=None,
        error_role="statistical",
    )

    assert circle.radius_unit.value == unit


def test_coordinate_axis_error_rejects_nonangular_units():
    """A coordinate-axis error is always angular."""
    with pytest.raises(ValidationError, match="unit"):
        reported.CoordinateAxisError(unit=units.UnitTime.SECOND, uncertainty=uncertainty())


def test_rectangle_accepts_sexagesimal_seconds_for_ra_error():
    """A rectangle may express its RA error in sexagesimal seconds."""
    rectangle = reported.LocalizationRectangle(
        kind="rectangle",
        position=sky_position(),
        ra_error=reported.CoordinateAxisError(unit=units.UnitAngle.SEXAGESIMAL_SECOND, uncertainty=uncertainty()),
        dec_error=reported.CoordinateAxisError(unit=units.UnitAngle.ARCSECOND, uncertainty=uncertainty()),
        error_role=None,
        level=None,
    )

    assert rectangle.ra_error.unit is units.UnitAngle.SEXAGESIMAL_SECOND


def test_ellipse_rejects_a_zero_axis():
    """An ellipse requires both semi-axes to have positive lengths."""
    with pytest.raises(ValidationError, match="ellipse axes"):
        reported.LocalizationEllipse(
            kind="ellipse",
            position=sky_position(),
            semi_major=reported.UnsignedNumericToken(text="0", segment_id=0),
            semi_major_unit="degree",
            semi_minor=reported.UnsignedNumericToken(text="0.5", segment_id=0),
            semi_minor_unit="arcminute",
            rotation=None,
            error_role=None,
            level=None,
        )


def test_polygon_requires_three_vertices():
    """A polygon needs at least three sky-position vertices."""
    with pytest.raises(ValidationError, match="vertices"):
        reported.LocalizationPolygon(kind="polygon", vertices=[sky_position()] * 2, center=None, level=None)


def test_annulus_retains_radius_uncertainty():
    """An annulus retains the uncertainty defining its boundaries."""
    annulus = reported.LocalizationAnnulus(
        kind="annulus",
        center=sky_position(),
        radius=reported.UnsignedNumericToken(text="1", segment_id=0),
        radius_unit="arcminute",
        radius_uncertainty=uncertainty(),
        level=None,
    )

    assert annulus.radius_uncertainty == uncertainty()


@pytest.mark.parametrize("radius_uncertainty", [pytest.param(None, id="null"), pytest.param("missing", id="missing")])
def test_annulus_requires_radius_uncertainty(radius_uncertainty):
    """An annulus cannot be defined without its radial uncertainty."""
    fields = {
        "kind": "annulus",
        "center": sky_position(),
        "radius": reported.UnsignedNumericToken(text="1", segment_id=0),
        "radius_unit": "degree",
        "level": None,
    }
    if radius_uncertainty != "missing":
        fields["radius_uncertainty"] = radius_uncertainty

    with pytest.raises(ValidationError, match="radius_uncertainty"):
        reported.LocalizationAnnulus(**fields)


@pytest.mark.parametrize("localization", specialized_localizations())
def test_specialized_localizations_round_trip_through_the_union(localization):
    """Each systematic-error representation retains its concrete model."""
    parsed = TypeAdapter(reported.LocalizationRepresentation).validate_python(localization.model_dump(mode="json"))

    assert type(parsed) is type(localization)
    assert parsed == localization


def test_systematic_mixture_requires_multiple_components():
    """A systematic mixture needs at least two components."""
    fields = specialized_localizations()[1].model_dump()
    fields["systematics"] = fields["systematics"][:1]

    with pytest.raises(ValidationError, match="systematics"):
        reported.CircleWithSystematicMixture(**fields)


@pytest.mark.parametrize("localization", specialized_localizations())
def test_specialized_localizations_require_a_statistical_primary_region(localization):
    """Separate systematics require a statistical primary region."""
    fields = localization.model_dump()
    fields["error_role"] = "combined"

    with pytest.raises(ValidationError, match="error_role"):
        type(localization)(**fields)
