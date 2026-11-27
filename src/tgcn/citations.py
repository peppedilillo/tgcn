"""Deterministic citation extraction from NASA GCN Circulars."""

import re

# Match a GCN citation introducer and its first ID, allowing common spelling,
# spacing, and marker variations (for example, ``GCN Circ. #123``).
_CITATION_START = re.compile(
    r"""
    (?<!\w)
    GCN
    (?:s|C)?
    (?:\s*(?:Circulars?|Circ\.?))?
    \s*(?:\#\s*|=\s*)?
    (?P<id>\d+)
    (?!\w|\.\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Continue a citation through commas, semicolons or ``and`` (including
# comma-and lists), optionally repeating the GCN introducer.
_CITATION_LIST_ITEM = re.compile(
    r"""
    \s*(?:[,;]\s*(?:\band\b)?|\band\b)\s*
    (?:
        GCN
        (?:s|C)?
        (?:\s*(?:Circulars?|Circ\.?))?
        \s*(?:\#\s*|=\s*)?
      | [\#=]\s*
    )?
    (?P<id>\d+)
    (?!\w|\.\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)


def extract_citations(text: str) -> list[int]:
    """Extract unique GCN Circular IDs cited in a circular text, deduplicated and in
    mention order.

    Args:
        text: A string input.

    Returns:
        Cited Circular IDs, in first-mention order.
    """
    citations = []
    seen = set()
    for match in _CITATION_START.finditer(text):
        # Start at each explicit GCN marker, then consume only directly linked
        # list items so nearby, unrelated numbers are not treated as citations.
        citation_ids = [match.group("id")]
        position = match.end()

        while list_item := _CITATION_LIST_ITEM.match(text, position):
            citation_ids.append(list_item.group("id"))
            position = list_item.end()

        # Order-preserving deduplication.
        for citation_id in citation_ids:
            citation = int(citation_id)
            if citation not in seen:
                seen.add(citation)
                citations.append(citation)

    return citations
