"""Nested representations expose fields without changing scientific data."""

from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

from _llm_samples import COMPLETED_AT
from _reported_samples import event_time
from _reported_samples import flux
from _reported_samples import magnitude

from tgcn import claims
from tgcn.circulars import Circular
from tgcn import normalized
from tgcn.config import Configuration
from tgcn.instruments import Instrument
from tgcn.parser import Info
from tgcn.parser import TypedCircular
from tgcn.parser import View
from tgcn.units import UnitFlux


def test_coordinates_display_full_precision_without_mutation():
    """The original repeating Decimal remains available after rendering."""
    radius = Decimal("0.0001388888888888888888888888889")
    circle = normalized.Circle(ra=Decimal("58.30204"), dec=Decimal("-31.65239"), radius=radius)
    before = circle.model_dump()

    displayed = str(circle)

    assert "radius=Decimal('0.0001388888888888888888888888889')" in displayed
    assert "ra=Decimal('58.30204')" in displayed
    assert "dec=Decimal('-31.65239')" in displayed
    assert circle.model_dump() == before
    assert circle.radius is radius


def test_measurement_str_displays_error_magnitudes():
    value = normalized.Redshift(
        value=Decimal("0.5"), err_lower=Decimal("0.01"), err_upper=Decimal("0.02"), method=None, instruments=()
    )

    displayed = str(value)

    assert "err_lower=Decimal('0.01')" in displayed
    assert "err_upper=Decimal('0.02')" in displayed


def test_nested_fields_are_visible_and_absent_fields_are_hidden():
    value = normalized.normalize(magnitude(0, band="r"))
    value = normalized.Magnitude(
        value=value.value,
        band="r",
        system=None,
        time=normalized.TimeRelative(offset=Decimal("60")),
        time_role="start",
        confidence=None,
        instruments=(Instrument.SWIFT_BAT,),
        references=((0, 4),),
    )

    displayed = str(value)

    assert "\n    time=TimeRelative(" in displayed
    assert "offset=Decimal('60')" in displayed
    assert "time_role='start'" in displayed
    assert "instruments=(Instrument.SWIFT_BAT,)" in displayed
    assert "references=((0, 4),)" in displayed
    assert "err_lower=" not in displayed
    assert "system=" not in displayed
    assert "type=" not in displayed


def test_upper_limit_remains_explicit():
    """A limit never looks like an ordinary detection or an inverted magnitude."""
    limit = normalized.normalize(magnitude(0, is_upper_limit=True))

    displayed = str(limit)
    assert displayed.startswith("UpperLimit(")
    assert "\n    quantity=Magnitude(" in displayed


def test_false_and_zero_fields_remain_visible():
    """Boolean and numeric fields retain their values."""
    value = normalized.normalize(flux(0, text="0"))

    assert "value=Decimal('0')" in str(value)
    assert "is_peak=False" in str(value)


def test_partial_time_does_not_invent_components():
    """Missing years, dates, and timezones remain unspecified."""
    time = normalized.TimePoint(hour=0, minute=0)

    assert "year=" not in str(time)
    assert "hour=0" in str(time)


def test_claim_preview_preserves_serialization_and_subject_str():
    """Claim collections stay visible while serialization remains unchanged."""
    subject = claims.Subject(id="s.grb", aliases=["GRB example"], citations=[123])
    claim = claims.Claim[normalized.Quantity](
        subject=subject,
        propositions=[claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB))],
        quantities=[normalized.normalize(event_time(0))],
    )
    before = claim.model_dump()

    displayed = str(claim)

    assert "\n    subject=Subject(" in displayed
    assert "propositions=(" in displayed and "Proposition(" in displayed
    assert "quantities=(" in displayed and "DetectionTime(" in displayed
    assert "citations=(123,)" in displayed
    assert claim.model_dump() == before
    assert str(subject) == "Subject(id='s.grb', aliases=('GRB example',), citations=(123,))"


def test_proposition_preview_keeps_negation_and_uncertainty_visible():
    """Compact display must not turn a rejected or uncertain relation into a fact."""
    proposition = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="counterpart", to="s.grb")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )

    displayed = str(proposition)

    assert "Not(" in displayed
    assert "RelationKind.COUNTERPART" in displayed
    assert "to='s.grb'" in displayed
    assert "Qualifier.UNCERTAIN" in displayed


def test_enum_lists_are_readable_without_changing_wire_values():
    """Names identify members in the shell while serialization retains values."""
    assert repr([Instrument.FERMI_GBM]) == "[Instrument.FERMI_GBM]"
    assert repr([claims.SciClass.LONG_GRB]) == "[SciClass.LONG_GRB]"
    assert str(Instrument.FERMI_GBM) == "FERMI_GBM"
    assert claims.Classification(name=claims.SciClass.LONG_GRB).model_dump(mode="json")["name"] == "long_grb"


def test_parsed_displays_claims():
    """The top-level representation includes the claim sequence."""
    claim = claims.Claim[str](subject=claims.Subject(id="s.grb"), propositions=[])

    assert "\n    selected=(\n        Claim" in str(View((claim,), context=(claim,)))
    assert str(View((), context=())) == "View(selected=())"


def test_tcircular_displays_claims_and_hides_info():
    claim = claims.Claim[normalized.Quantity](subject=claims.Subject(id="s.grb"), propositions=[])
    info = Info(
        id=UUID("00000000-0000-4000-8000-000000000001"),
        circularId=1,
        completed_at=COMPLETED_AT,
        version="test",
        version_parser="test",
        calls=(),
    )
    tcircular = TypedCircular(claims=(claim,), info=info)

    rendered = str(tcircular)

    assert "\n    claims=(\n        Claim" in rendered
    assert "info=" not in rendered


FIXTURES = Path(__file__).parent / "fixtures"


def _tcircular():
    return TypedCircular.from_json((FIXTURES / "readmetc.json").read_bytes())


def _circular():
    return Circular.from_json((FIXTURES / "circulars.jsonl").read_text().splitlines()[0].encode())


PUBLIC_OBJECTS = {
    "TypedCircular": _tcircular,
    "View": lambda: _tcircular().view(),
    "Info": lambda: _tcircular().info,
    "Configuration": Configuration.default,
    "Circular": _circular,
}


@pytest.mark.parametrize("name", PUBLIC_OBJECTS)
def test_print_is_indented_while_repr_stays_on_one_line(name):
    """`print` is for reading, `repr` stays compact for logs and tracebacks."""
    value = PUBLIC_OBJECTS[name]()

    assert str(value).startswith(f"{name}(\n")
    assert "\n" not in repr(value)


@pytest.mark.parametrize("name", PUBLIC_OBJECTS)
def test_ipython_shows_the_printed_layout(name):
    """Typing an object's name in Jupyter shows the same text as `print`."""
    pretty = pytest.importorskip("IPython.lib.pretty").pretty
    value = PUBLIC_OBJECTS[name]()

    assert pretty(value) == str(value)


def test_geometry_sequences_show_every_element():
    """Every polygon vertex appears in the rendered sequence."""
    vertices = tuple(normalized.Point(ra=Decimal(ra), dec=Decimal(dec)) for ra, dec in [(1, 2), (3, 4), (5, 6)])
    polygon = normalized.Polygon(vertices=vertices, center=None)

    assert str(polygon).count("Point(") == len(vertices)
    assert "..." not in str(polygon)


def test_flux_displays_measurement_before_provenance():
    flux = normalized.HEFlux(
        value=Decimal("69"),
        unit=UnitFlux.PH_CM2_S,
        err_lower=Decimal("2"),
        err_upper=Decimal("2"),
        is_peak=True,
        energy_band=normalized.EnergyBand(start=Decimal("10"), end=Decimal("1000")),
        instruments=(Instrument.FERMI_GBM,),
        references=((10, 20),),
    )

    text = str(flux)
    fields = [
        "value=Decimal('69')",
        "unit=UnitFlux.PH_CM2_S",
        "err_lower=",
        "err_upper=",
        "energy_band=EnergyBand(",
        "start=Decimal('10')",
        "end=Decimal('1000')",
        "unit=UnitEnergy.KILOELECTRONVOLT",
        "instruments=",
        "references=",
    ]
    positions = [text.index(field) for field in fields]
    assert positions == sorted(positions)
