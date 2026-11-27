"""URL and email extraction with original-text character spans."""

from dataclasses import dataclass

from linkify_it import LinkifyIt


@dataclass(frozen=True)
class Match:
    """An extracted value and its character span in the source text.

    The start is inclusive and the end exclusive, measured in Python
    characters. The normalized value may differ from the source slice.
    """

    value: str
    start: int
    end: int


def extract_urls(text: str) -> list[Match]:
    """Return normalized URLs in source order, preserving duplicates.

    Email addresses and mailto links are excluded.
    """
    return [
        Match(value=match.url, start=match.index, end=match.last_index)
        for match in LinkifyIt().match(text) or []
        if match.schema != "mailto:"
    ]


def extract_emails(text: str) -> list[Match]:
    """Return email addresses in source order, preserving duplicates.

    Values omit the mailto prefix. Spans cover the original match,
    including the prefix when present.
    """
    return [
        Match(
            value=match.url.removeprefix("mailto:"),
            start=match.index,
            end=match.last_index,
        )
        for match in LinkifyIt().match(text) or []
        if match.schema == "mailto:"
    ]
