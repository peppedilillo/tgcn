"""Compact previews expose omissions without changing scientific data."""

from decimal import Decimal

from _reported_samples import event_time
from _reported_samples import flux
from _reported_samples import magnitude
import pytest

from gcn_circular_parser import claims
from gcn_circular_parser import normalized
from gcn_circular_parser._repr import decimal_repr
from gcn_circular_parser.instruments import Instrument
from gcn_circular_parser.parser import Parsed


@pytest.mark.parametrize(
    "value, expected",
    [
        ("0.0001388888888888888888888888889", "≈0.000138889"),
        ("58.30204", "≈58.3020"),
        ("-31.65239", "≈-31.6524"),
        ("0.111", "0.111"),
        ("1.2E-8", "1.2e-8"),
        ("0.000000", "0.000000"),
        ("1.23000000", "1.23000"),
        ("NaN", "NaN"),
        ("sNaN", "sNaN"),
        ("Infinity", "Infinity"),
    ],
)
def test_decimal_preview_marks_only_numeric_rounding(value, expected):
    """Significant-digit formatting preserves scale for small measurements."""
    assert decimal_repr(Decimal(value)) == expected


def test_coordinates_are_abbreviated_without_mutation():
    """The original repeating Decimal remains available after rendering."""
    radius = Decimal("0.0001388888888888888888888888889")
    circle = normalized.Circle(ra=Decimal("58.30204"), dec=Decimal("-31.65239"), radius=radius)
    before = circle.model_dump()

    displayed = repr(circle)

    assert "radius=≈0.000138889" in displayed
    assert "ra=≈58.3020" in displayed
    assert "dec=≈-31.6524" in displayed
    assert "Decimal(" not in displayed
    assert circle.model_dump() == before
    assert circle.radius is radius


def test_measurement_repr_displays_error_magnitudes():
    value = normalized.Redshift(
        value=Decimal("0.5"), err_lower=Decimal("0.01"), err_upper=Decimal("0.02"), method=None, instruments=()
    )

    displayed = repr(value)

    assert "err_lower=0.01" in displayed
    assert "err_upper=0.02" in displayed


def test_populated_details_are_named_but_absent_fields_are_omitted():
    """Collapsed details stay discoverable and do not resemble absent data."""
    value = normalized.normalize(magnitude(0, band="r"))
    assert repr(value) == "Magnitude(value=20.1, band='r', unit=UnitDimensionless.MAGNITUDE)"
    value = normalized.Magnitude(
        value=value.value,
        band="r",
        system=None,
        time=normalized.TimeRelative(offset=Decimal("60")),
        time_role="start",
        confidence=None,
        instruments=(Instrument.SWIFT_BAT,),
        reference=((0, 4),),
    )

    displayed = repr(value)

    assert "time=..." in displayed
    assert "time_role=..." in displayed
    assert "instruments=(Instrument.SWIFT_BAT,)" in displayed
    assert displayed.index("value=") < displayed.index("instruments=") < displayed.index("reference=")
    assert "err_lower=" not in displayed
    assert "err_upper=" not in displayed
    assert "system=" not in displayed


def test_upper_limit_remains_explicit_in_list_repr():
    """A limit never looks like an ordinary detection or an inverted magnitude."""
    limit = normalized.normalize(magnitude(0, is_upper_limit=True))

    assert repr([limit]) == "[UpperLimit(quantity=Magnitude(value=20.1, unit=UnitDimensionless.MAGNITUDE))]"


def test_false_and_zero_fields_remain_visible():
    """Only missing values are omitted, not meaningful false or zero values."""
    value = normalized.normalize(flux(0, text="0"))

    assert "value=0" in repr(value)
    assert "is_peak=False" in repr(value)


def test_partial_time_does_not_invent_components():
    """Missing years, dates, and timezones remain unspecified."""
    time = normalized.TimePoint(hour=0, minute=0)

    assert repr(time) == "TimePoint(hour=0, minute=0)"


def test_claim_preview_preserves_serialization_and_subject_repr():
    """Claim collections stay visible while serialization remains unchanged."""
    subject = claims.Subject(id="s.grb", aliases=["GRB example"], citations=[123])
    claim = claims.Claim[normalized.Quantity](
        subject=subject,
        propositions=[claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB))],
        quantities=[normalized.normalize(event_time(0))],
    )
    before = claim.model_dump()

    displayed = repr(claim)

    assert displayed.startswith("Claim(subject=Subject(")
    assert f"propositions={claim.propositions!r}" in displayed
    assert f"quantities={claim.quantities!r}" in displayed
    assert "citations=(123,)" in displayed
    assert str(claim) == displayed
    assert claim.model_dump() == before
    assert repr(subject) == "Subject(id='s.grb', aliases=('GRB example',), citations=(123,))"
    assert str(subject) == "id='s.grb' aliases=('GRB example',) citations=(123,)"


def test_proposition_preview_keeps_negation_and_uncertainty_visible():
    """Compact display must not turn a rejected or uncertain relation into a fact."""
    proposition = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="counterpart", to="s.grb")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )

    displayed = repr(proposition)

    assert "Not(" in displayed
    assert "RelationKind.COUNTERPART" in displayed
    assert "to='s.grb'" in displayed
    assert "Qualifier.UNCERTAIN" in displayed


def test_enum_lists_are_readable_without_changing_wire_values():
    """Names identify members in the shell while serialization retains values."""
    assert repr([Instrument.FERMI_GBM]) == "[Instrument.FERMI_GBM]"
    assert repr([claims.SciClass.LONG_GRB]) == "[SciClass.LONG_GRB]"
    assert str(Instrument.FERMI_GBM) == "FERMI_GBM"
    assert claims.Class(name=claims.SciClass.LONG_GRB).model_dump(mode="json")["name"] == "long_grb"


def test_parsed_displays_claims():
    """The top-level representation includes the claim sequence."""
    claim = claims.Claim[str](subject=claims.Subject(id="s.grb"), propositions=[])

    assert repr(Parsed([claim])) == f"Parsed(claims=({claim!r},))"
    assert repr(Parsed([])) == "Parsed(claims=())"


def test_geometry_sequences_show_every_element():
    """Sequence fields expand even when the type's policy hides their details."""
    vertices = tuple(normalized.Point(ra=Decimal(ra), dec=Decimal(dec)) for ra, dec in [(1, 2), (3, 4), (5, 6)])
    polygon = normalized.Polygon(vertices=vertices, center=None)

    assert f"vertices={vertices!r}" in repr(polygon)
    assert "..." not in repr(polygon)
