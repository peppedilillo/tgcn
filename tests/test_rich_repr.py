"""Rich lays out the same compact fields without changing stored objects."""

from decimal import Decimal

import pytest

pytest.importorskip("rich")
from rich.pretty import pretty_repr

from gcn_circular_parser import claims
from gcn_circular_parser import normalized
from gcn_circular_parser.instruments import Instrument
from gcn_circular_parser.parser import Parsed


def test_rich_preserves_compact_values_and_expands_sequences():
    value = normalized.Magnitude(
        value=Decimal("19.123456789"),
        band="r",
        system="ab",
        time=normalized.TimeRelative(offset=Decimal("3600")),
        time_role="start",
        confidence=None,
        instruments=(Instrument.TELESCOPE_NOT, Instrument.TELESCOPE_VLT),
        reference=((0, 4),),
    )
    claim = claims.Claim[normalized.Quantity](
        subject=claims.Subject(id="s.transient", aliases=["Example transient"], citations=[123, 456]),
        propositions=[],
        quantities=[normalized.UpperLimit(quantity=value)],
    )
    parsed = Parsed([claim])
    original = claim.model_dump()

    text = pretty_repr(parsed, max_width=60)

    assert "\n    claims=(\n" in text
    assert "UpperLimit(" in text
    assert "value=≈19.1235" in text
    assert "time=..." in text
    assert "TimeRelative(" not in text
    assert "Instrument.TELESCOPE_NOT" in text
    assert "Instrument.TELESCOPE_VLT" in text
    assert text.index("value=") < text.index("instruments=") < text.index("reference=")
    assert "123" in text and "456" in text
    assert "Decimal(" not in text
    assert claim.model_dump() == original
    assert value.value == Decimal("19.123456789")


def test_rich_keeps_proposition_qualifiers_and_negation():
    proposition = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="counterpart", to="s.grb")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )

    text = pretty_repr([proposition], max_width=50)

    assert "Not(" in text
    assert "RelationKind.COUNTERPART" in text
    assert "Qualifier.UNCERTAIN" in text
    assert "to='s.grb'" in text


def test_rich_preserves_empty_subject_aliases():
    subject = claims.Subject(id="s.unnamed")

    assert pretty_repr(subject) == repr(subject)
    assert pretty_repr(Parsed([])) == "Parsed(claims=())"
