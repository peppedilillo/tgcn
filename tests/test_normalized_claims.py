"""Claim normalization keeps the surrounding scientific statements intact."""

from decimal import Decimal

from _reported_samples import event_time
from _reported_samples import magnitude
from _reported_samples import redshift
import pytest

from gcn_circular_parser import claims
from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser.segmenter import Segment


def test_normalize_claims_preserves_subjects_propositions_and_order():
    subject = claims.Subject(id="burst", aliases=["GRB example"], citations=[123])
    proposition = claims.Proposition(statement=claims.Relation(kind="host", to="galaxy"))
    original = claims.Claim[reported.Quantity](
        subject=subject, propositions=[proposition], quantities=[magnitude(0), redshift(0), magnitude(0)]
    )
    empty = claims.Claim[reported.Quantity](subject=claims.Subject(id="galaxy"), propositions=[])

    result = normalized.normalize_claims(iter([original, empty]))

    assert [claim.subject.id for claim in result] == ["burst", "galaxy"]
    assert result[0].subject is subject
    assert result[0].propositions == (proposition,)
    assert [type(quantity) for quantity in result[0].quantities] == [
        normalized.Magnitude,
        normalized.Redshift,
        normalized.Magnitude,
    ]
    assert result[1].quantities == ()
    original.quantities[0].value.text = "99"
    assert result[0].quantities[0].value == Decimal("20.1")


def test_normalize_claims_passes_publication_year_and_source_segments():
    quantity = event_time(4)
    quantity.value.date.year.text = "26"
    claim = claims.Claim[reported.Quantity](subject=claims.Subject(id="burst"), propositions=[], quantities=[quantity])
    segment = Segment(id=4, value="observation", kind="other", reference=(10, 21))

    (result,) = normalized.normalize_claims([claim], reference_year=1926, segments=[segment])

    assert result.quantities[0].value.year == 1926
    assert result.quantities[0].references == ((10, 21),)


def test_normalize_claims_accepts_empty_input():
    assert normalized.normalize_claims([]) == []


def test_normalize_claims_propagates_normalization_errors():
    quantity = event_time(0)
    quantity.value.date.year.text = "123"
    claim = claims.Claim[reported.Quantity](subject=claims.Subject(id="burst"), propositions=[], quantities=[quantity])

    with pytest.raises(ValueError, match="two- or four-digit year"):
        normalized.normalize_claims([claim])


def test_normalize_claims_rejects_missing_source_segments():
    claim = claims.Claim[reported.Quantity](
        subject=claims.Subject(id="burst"), propositions=[], quantities=[redshift(0)]
    )

    with pytest.raises(ValueError, match="unknown segment IDs"):
        normalized.normalize_claims([claim], segments=[])
