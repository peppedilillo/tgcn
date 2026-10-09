"""Tests for deterministic GCN citation extraction."""

import pytest

from gcn_circular_parser.citations import extract_citations


@pytest.mark.parametrize(
    ("citation", "expected"),
    [
        ("GCN 45123", [45123]),
        ("GCN Circulars #12312", [12312]),
        ("GCN Circ. 12312", [12312]),
        ("GCN Circ=12312", [12312]),
        ("GCN#12312; GCN # 12313", [12312, 12313]),
        ("GCN12312 and GCN=12313", [12312, 12313]),
        ("GCNs 12312, 12313", [12312, 12313]),
        ("GCNs 12312, 12313 and 12314", [12312, 12313, 12314]),
        ("GCNs 12312, 12313, and 12314", [12312, 12313, 12314]),
        ("GCNs 12312, and GCN 12313", [12312, 12313]),
        ("GCNC #12312 and 12313", [12312, 12313]),
        ("GCN #44548, #44548", [44548]),
    ],
)
def test_extract_citations_recognizes_supported_forms(citation, expected):
    assert extract_citations(citation) == expected


def test_extract_citations_does_not_continue_through_ampersand():
    assert extract_citations("GCN 2364 & 2369") == [2364]


def test_extract_citations_does_not_match_unrelated_numbers():
    body = " ".join(
        [
            "The year is 2026 and the circulars URL ends in /45123.",
            "GCN Circular has no identifier.",
            "notGCN 45124 and GCN 45125abc are not citations.",
            "GCN 45126.5 is a measurement, not an identifier.",
            "GCN 45127 is cited.",
        ]
    )

    assert extract_citations(body) == [45127]
