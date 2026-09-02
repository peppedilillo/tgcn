"""Tests for localization representation validators."""

from pydantic import TypeAdapter
from pydantic import ValidationError
import pytest

from gcn_circular_parser.reports import CircleWithRadialSystematic
from gcn_circular_parser.reports import CircleWithSystematicMixture
from gcn_circular_parser.reports import CoordinateAxisError
from gcn_circular_parser.reports import DecimalCoordinatePair
from gcn_circular_parser.reports import EllipseWithRadialSystematic
from gcn_circular_parser.reports import LocalizationAnnulus
from gcn_circular_parser.reports import LocalizationCircle
from gcn_circular_parser.reports import LocalizationEllipse
from gcn_circular_parser.reports import LocalizationPolygon
from gcn_circular_parser.reports import LocalizationRectangle
from gcn_circular_parser.reports import LocalizationRepresentation
from gcn_circular_parser.reports import NumericToken
from gcn_circular_parser.reports import Percent
from gcn_circular_parser.reports import SkyPosition
from gcn_circular_parser.reports import SymmetricUncertainty
from gcn_circular_parser.reports import SystematicMixtureComponent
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


def percent(value: str) -> Percent:
    """Return a percentage preserving VALUE's spelling."""
    return Percent(kind="percent", value=UnsignedNumericToken(text=value))


def specialized_localizations() -> (
    list[CircleWithRadialSystematic | CircleWithSystematicMixture | EllipseWithRadialSystematic]
):
    """Return one valid localization for each systematic-error representation."""
    circle_fields = {
        "position": sky_position(),
        "radius": UnsignedNumericToken(text="2.61"),
        "radius_unit": "degree",
        "level": percent("68"),
        "error_role": "statistical",
    }
    return [
        CircleWithRadialSystematic(
            kind="circle-with-radial-systematic",
            **circle_fields,
            systematic_error=UnsignedNumericToken(text="2"),
            systematic_unit="degree",
        ),
        CircleWithSystematicMixture(
            kind="circle-with-systematic-mixture",
            **circle_fields,
            systematics=[
                SystematicMixtureComponent(
                    systematic_error=UnsignedNumericToken(text="1.8"),
                    systematic_unit="degree",
                    weight=percent("52"),
                ),
                SystematicMixtureComponent(
                    systematic_error=UnsignedNumericToken(text="4.1"),
                    systematic_unit="degree",
                    weight=percent("47"),
                ),
            ],
        ),
        EllipseWithRadialSystematic(
            kind="ellipse-with-radial-systematic",
            position=sky_position(),
            semi_major=UnsignedNumericToken(text="0.17"),
            semi_major_unit="degree",
            semi_minor=UnsignedNumericToken(text="0.14"),
            semi_minor_unit="degree",
            rotation=None,
            level=percent("90"),
            error_role="statistical",
            systematic_error=UnsignedNumericToken(text="0.1"),
            systematic_unit="degree",
            systematic_level=percent("90"),
        ),
    ]


@pytest.mark.parametrize("unit", ["degree", "arcminute", "arcsecond"])
def test_circle_requires_an_angular_radius(unit):
    """A circle accepts each angular-distance unit."""
    circle = LocalizationCircle(
        kind="circle",
        position=sky_position(),
        radius=UnsignedNumericToken(text="1"),
        radius_unit=unit,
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


def test_annulus_retains_radius_uncertainty():
    """An annulus retains the uncertainty defining its boundaries."""
    annulus = LocalizationAnnulus(
        kind="annulus",
        center=sky_position(),
        radius=UnsignedNumericToken(text="1"),
        radius_unit="arcminute",
        radius_uncertainty=uncertainty(),
        level=None,
    )

    assert annulus.radius_uncertainty == uncertainty()


@pytest.mark.parametrize("localization", specialized_localizations())
def test_specialized_localizations_round_trip_through_the_union(localization):
    """Each systematic-error representation retains its concrete model."""
    parsed = TypeAdapter(LocalizationRepresentation).validate_python(localization.model_dump(mode="json"))

    assert type(parsed) is type(localization)
    assert parsed == localization


def test_systematic_mixture_requires_multiple_components():
    """A systematic mixture needs at least two components."""
    fields = specialized_localizations()[1].model_dump()
    fields["systematics"] = fields["systematics"][:1]

    with pytest.raises(ValidationError, match="systematics"):
        CircleWithSystematicMixture(**fields)


@pytest.mark.parametrize(
    ("index", "former_kind"),
    [(0, "circle-balrog"), (1, "circle-gbm"), (2, "ellipse-maxi")],
)
def test_localization_union_rejects_instrument_specific_kinds(index, former_kind):
    """Structural localizations use structural wire discriminators."""
    payload = specialized_localizations()[index].model_dump(mode="json")
    payload["kind"] = former_kind

    with pytest.raises(ValidationError):
        TypeAdapter(LocalizationRepresentation).validate_python(payload)


@pytest.mark.parametrize("localization", specialized_localizations())
def test_specialized_localizations_require_a_statistical_primary_region(localization):
    """Separate systematics require a statistical primary region."""
    fields = localization.model_dump()
    fields["error_role"] = "combined"

    with pytest.raises(ValidationError, match="error_role"):
        type(localization)(**fields)
