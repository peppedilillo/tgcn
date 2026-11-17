"""Units are directly discoverable on measurements and supporting values."""

from decimal import Decimal as D

from pydantic import ValidationError
import pytest

from gcn_circular_parser import normalized as n
from gcn_circular_parser import units as u

NO_UNIT = object()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            n.T90(value=D("1"), energy_band=None, uncertainty=None, confidence=None, instruments=()),
            u.UnitTime.SECOND,
            id="T90-SECOND",
        ),
        pytest.param(
            n.T50(value=D("1"), energy_band=None, uncertainty=None, confidence=None, instruments=()),
            u.UnitTime.SECOND,
            id="T50-SECOND",
        ),
        pytest.param(
            n.Magnitude(
                value=D("20"),
                uncertainty=None,
                band=None,
                system=None,
                time=None,
                time_role=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitDimensionless.MAGNITUDE,
            id="Magnitude-MAGNITUDE",
        ),
        pytest.param(
            n.Redshift(value=D("1"), uncertainty=None, method=None, instruments=()),
            u.UnitDimensionless.DIMENSIONLESS,
            id="Redshift-DIMENSIONLESS",
        ),
        pytest.param(
            n.HEFlux(
                value=D("1"),
                unit=u.UnitFlux.PH_CM2_S,
                uncertainty=None,
                is_peak=False,
                absorption=None,
                energy_band=None,
                integration_duration=None,
                integration_bounds=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitFlux.PH_CM2_S,
            id="HEFlux-PH_CM2_S",
        ),
        pytest.param(
            n.HEFlux(
                value=D("1"),
                unit=u.UnitFlux.ERG_CM2_S,
                uncertainty=None,
                is_peak=False,
                absorption=None,
                energy_band=None,
                integration_duration=None,
                integration_bounds=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitFlux.ERG_CM2_S,
            id="HEFlux-ERG_CM2_S",
        ),
        pytest.param(
            n.HEFlux(
                value=D("1"),
                unit=u.UnitFlux.MILLICRAB,
                uncertainty=None,
                is_peak=False,
                absorption=None,
                energy_band=None,
                integration_duration=None,
                integration_bounds=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitFlux.MILLICRAB,
            id="HEFlux-MILLICRAB",
        ),
        pytest.param(
            n.HEFluence(
                value=D("1"),
                uncertainty=None,
                energy_band=None,
                integration_duration=None,
                integration_bounds=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitFluence.ERG_CM2,
            id="HEFluence-ERG_CM2",
        ),
        pytest.param(
            n.RadioFlux(
                value=D("1"),
                unit=u.UnitRadioFlux.JANSKY,
                uncertainty=None,
                measurement=None,
                frequency=None,
                rms=None,
                time=None,
                time_role=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitRadioFlux.JANSKY,
            id="RadioFlux-JANSKY",
        ),
        pytest.param(
            n.ImageRMS(value=D("1"), unit=u.UnitRadioFlux.JANSKY), u.UnitRadioFlux.JANSKY, id="ImageRMS-JANSKY"
        ),
        pytest.param(
            n.RadioFlux(
                value=D("1"),
                unit=u.UnitRadioFlux.JANSKY_PER_BEAM,
                uncertainty=None,
                measurement=None,
                frequency=None,
                rms=None,
                time=None,
                time_role=None,
                confidence=None,
                instruments=(),
            ),
            u.UnitRadioFlux.JANSKY_PER_BEAM,
            id="RadioFlux-JANSKY_PER_BEAM",
        ),
        pytest.param(
            n.ImageRMS(value=D("1"), unit=u.UnitRadioFlux.JANSKY_PER_BEAM),
            u.UnitRadioFlux.JANSKY_PER_BEAM,
            id="ImageRMS-JANSKY_PER_BEAM",
        ),
        pytest.param(n.Frequency(value=D("1")), u.UnitFrequency.GIGAHERTZ, id="Frequency-GIGAHERTZ"),
        pytest.param(
            n.FrequencyRange(start=D("1"), end=D("2")), u.UnitFrequency.GIGAHERTZ, id="FrequencyRange-GIGAHERTZ"
        ),
        pytest.param(n.TimeDuration(value=D("1")), u.UnitTime.SECOND, id="TimeDuration-SECOND"),
        pytest.param(n.TimeRelative(offset=D("-1")), u.UnitTime.SECOND, id="TimeRelative-SECOND"),
        pytest.param(n.EnergyBand(start=D("1")), u.UnitEnergy.KILOELECTRONVOLT, id="EnergyBand-KILOELECTRONVOLT"),
        pytest.param(n.SkyPosition(ra=D("1"), dec=D("2")), u.UnitAngle.DEGREE, id="SkyPosition-DEGREE"),
        pytest.param(
            n.Circle(position=n.SkyPosition(ra=D("1"), dec=D("2")), radius=D("1")),
            u.UnitAngle.DEGREE,
            id="Circle-DEGREE",
        ),
        pytest.param(
            n.Rectangle(
                position=n.SkyPosition(ra=D("1"), dec=D("2")),
                ra_minus=D("1"),
                ra_plus=D("1"),
                dec_minus=D("1"),
                dec_plus=D("1"),
            ),
            u.UnitAngle.DEGREE,
            id="Rectangle-DEGREE",
        ),
        pytest.param(
            n.Ellipse(
                position=n.SkyPosition(ra=D("1"), dec=D("2")), semi_major=D("2"), semi_minor=D("1"), orientation=None
            ),
            u.UnitAngle.DEGREE,
            id="Ellipse-DEGREE",
        ),
        pytest.param(
            n.Annulus(center=n.SkyPosition(ra=D("1"), dec=D("2")), inner_radius=D("1"), outer_radius=D("2")),
            u.UnitAngle.DEGREE,
            id="Annulus-DEGREE",
        ),
        pytest.param(n.RadialSystematic(error=D("1")), u.UnitAngle.DEGREE, id="RadialSystematic-DEGREE"),
        pytest.param(
            n.SystematicMixtureComponent(error=D("1"), weight=D("0.5")),
            u.UnitAngle.DEGREE,
            id="SystematicMixtureComponent-DEGREE",
        ),
        pytest.param(n.Uncertainty(upper=D("1"), lower=D("1")), NO_UNIT, id="Uncertainty"),
        pytest.param(n.Point(position=n.SkyPosition(ra=D("1"), dec=D("2"))), NO_UNIT, id="Point"),
        pytest.param(
            n.Polygon(
                vertices=(
                    n.SkyPosition(ra=D("1"), dec=D("2")),
                    n.SkyPosition(ra=D("2"), dec=D("3")),
                    n.SkyPosition(ra=D("3"), dec=D("1")),
                ),
                center=None,
            ),
            NO_UNIT,
            id="Polygon",
        ),
        pytest.param(
            n.Localization(
                geometry=n.Point(position=n.SkyPosition(ra=D("1"), dec=D("2"))),
                confidence=None,
                error_role=None,
                instruments=(),
            ),
            NO_UNIT,
            id="Localization",
        ),
        pytest.param(n.DetectionTime(value=n.TimePoint(hour=1, minute=2), instruments=()), NO_UNIT, id="DetectionTime"),
        pytest.param(n.TimePoint(hour=1, minute=2), NO_UNIT, id="TimePoint"),
        pytest.param(n.TimeInterval(start=n.TimeRelative(offset=D("1"))), NO_UNIT, id="TimeInterval"),
        pytest.param(n.Confidence(kind="percent", value=D("90")), NO_UNIT, id="Confidence"),
        pytest.param(n.Confidence(kind="sigma", value=D("3")), NO_UNIT, id="Confidence"),
        pytest.param(
            n.SystematicMixture(
                components=(
                    n.SystematicMixtureComponent(error=D("1"), weight=D("0.5")),
                    n.SystematicMixtureComponent(error=D("2"), weight=D("0.5")),
                )
            ),
            NO_UNIT,
            id="SystematicMixture",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.Magnitude(
                    value=D("20"),
                    uncertainty=None,
                    band=None,
                    system=None,
                    time=None,
                    time_role=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.HEFlux(
                    value=D("1"),
                    unit=u.UnitFlux.PH_CM2_S,
                    uncertainty=None,
                    is_peak=False,
                    absorption=None,
                    energy_band=None,
                    integration_duration=None,
                    integration_bounds=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.HEFlux(
                    value=D("1"),
                    unit=u.UnitFlux.ERG_CM2_S,
                    uncertainty=None,
                    is_peak=False,
                    absorption=None,
                    energy_band=None,
                    integration_duration=None,
                    integration_bounds=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.HEFlux(
                    value=D("1"),
                    unit=u.UnitFlux.MILLICRAB,
                    uncertainty=None,
                    is_peak=False,
                    absorption=None,
                    energy_band=None,
                    integration_duration=None,
                    integration_bounds=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.RadioFlux(
                    value=D("1"),
                    unit=u.UnitRadioFlux.JANSKY,
                    uncertainty=None,
                    measurement=None,
                    frequency=None,
                    rms=None,
                    time=None,
                    time_role=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
        pytest.param(
            n.UpperLimit(
                quantity=n.RadioFlux(
                    value=D("1"),
                    unit=u.UnitRadioFlux.JANSKY_PER_BEAM,
                    uncertainty=None,
                    measurement=None,
                    frequency=None,
                    rms=None,
                    time=None,
                    time_role=None,
                    confidence=None,
                    instruments=(),
                )
            ),
            NO_UNIT,
            id="UpperLimit",
        ),
    ],
)
def test_unit_contract(value, expected):
    """Each numerical concept exposes its unit; containers delegate to children."""
    if expected is NO_UNIT:
        assert not hasattr(value, "unit")
    else:
        assert value.unit == expected
        assert isinstance(value.unit, type(expected))


@pytest.mark.parametrize(
    "value",
    [
        n.T90(value=D("1"), energy_band=None, uncertainty=None, confidence=None, instruments=()),
        n.T50(value=D("1"), energy_band=None, uncertainty=None, confidence=None, instruments=()),
        n.Magnitude(
            value=D("20"),
            uncertainty=None,
            band=None,
            system=None,
            time=None,
            time_role=None,
            confidence=None,
            instruments=(),
        ),
        n.Redshift(value=D("1"), uncertainty=None, method=None, instruments=()),
        n.HEFluence(
            value=D("1"),
            uncertainty=None,
            energy_band=None,
            integration_duration=None,
            integration_bounds=None,
            confidence=None,
            instruments=(),
        ),
        n.Frequency(value=D("1")),
        n.FrequencyRange(start=D("1"), end=D("2")),
        n.TimeDuration(value=D("1")),
        n.TimeRelative(offset=D("-1")),
        n.EnergyBand(start=D("1")),
        n.SkyPosition(ra=D("1"), dec=D("2")),
        n.Circle(position=n.SkyPosition(ra=D("1"), dec=D("2")), radius=D("1")),
        n.Rectangle(
            position=n.SkyPosition(ra=D("1"), dec=D("2")),
            ra_minus=D("1"),
            ra_plus=D("1"),
            dec_minus=D("1"),
            dec_plus=D("1"),
        ),
        n.Ellipse(
            position=n.SkyPosition(ra=D("1"), dec=D("2")), semi_major=D("2"), semi_minor=D("1"), orientation=None
        ),
        n.Annulus(center=n.SkyPosition(ra=D("1"), dec=D("2")), inner_radius=D("1"), outer_radius=D("2")),
        n.RadialSystematic(error=D("1")),
        n.SystematicMixtureComponent(error=D("1"), weight=D("0.5")),
    ],
    ids=lambda value: type(value).__name__,
)
def test_fixed_units_reject_other_units(value):
    data = value.model_dump()
    data["unit"] = u.UnitTime.MINUTE
    with pytest.raises(ValidationError):
        type(value).model_validate(data)


def test_measurement_uncertainty_roundtrips_in_the_measurement_unit():
    """Bounds share the measurement's unit without storing another unit."""
    value = n.T90(
        value=D("1"),
        energy_band=None,
        uncertainty=n.Uncertainty(upper=D("0.2"), lower=D("0.1")),
        confidence=None,
        instruments=(),
    )
    restored = n.T90.model_validate_json(value.model_dump_json())
    assert restored == value
    assert restored.unit == u.UnitTime.SECOND
    assert restored.uncertainty.model_dump() == {"upper": D("0.2"), "lower": D("0.1")}


@pytest.mark.parametrize("weight", ["0", "-0.1", "1.01", "NaN", "Infinity"])
def test_mixture_weight_is_a_positive_fraction(weight):
    with pytest.raises(ValidationError):
        n.SystematicMixtureComponent(error=D("1"), weight=D(weight))


def test_redshift_normalizes_dimensionless_uncertainty():
    from gcn_circular_parser import reported

    source = reported.Redshift(
        instruments=[],
        value=reported.UnsignedNumericToken(text="0.5", segment_id=0),
        uncertainty=reported.SymmetricUncertainty(
            kind="symmetric",
            magnitude=reported.UnsignedNumericToken(text="0.02", segment_id=0),
        ),
        method=None,
    )
    result = n.normalize(source)
    assert result.uncertainty == n.Uncertainty(upper=D("0.02"), lower=D("0.02"))


@pytest.mark.parametrize(
    ("value", "spelling"),
    [
        pytest.param(n.Frequency(value=D("6")), "gigahertz", id="frequency"),
        pytest.param(n.TimeDuration(value=D("30")), "second", id="duration"),
    ],
)
def test_serialized_units_use_enum_values(value, spelling):
    assert value.model_dump(mode="json")["unit"] == spelling
