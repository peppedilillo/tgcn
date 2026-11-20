"""Tests for normalized links and their original source spans."""

import pytest

from gcn_circular_parser import link


@pytest.mark.parametrize(
    "source, expected",
    [
        ("www.example.org", "http://www.example.org"),
        ("example.org/data?x=1", "http://example.org/data?x=1"),
        ("https://example.org/data", "https://example.org/data"),
        ("ftp://example.org/data", "ftp://example.org/data"),
    ],
)
def test_urls_normalize_values_and_preserve_source_spans(source, expected):
    text = f"🌟 See ({source})."

    assert link.extract_urls(text) == [link.Match(expected, 7, 7 + len(source))]
    match = link.extract_urls(text)[0]
    assert text[match.start : match.end] == source


@pytest.mark.parametrize("source", ["team@example.org", "mailto:team@example.org"])
def test_emails_omit_mailto_from_values_but_preserve_source_spans(source):
    text = f"🌟 Contact <{source}>."

    assert link.extract_emails(text) == [link.Match("team@example.org", 11, 11 + len(source))]
    match = link.extract_emails(text)[0]
    assert text[match.start : match.end] == source


@pytest.mark.parametrize(
    "extract, first, second",
    [
        (link.extract_urls, "https://example.org/a", "https://example.org/b"),
        (link.extract_emails, "first@example.org", "second@example.org"),
    ],
)
def test_matches_preserve_order_and_duplicate_occurrences(extract, first, second):
    text = f"{first} {second} {first}"

    matches = extract(text)

    assert [match.value for match in matches] == [first, second, first]
    assert [match.start for match in matches] == [0, len(first) + 1, len(first) + len(second) + 2]


def test_urls_exclude_email_addresses_and_mailto_links():
    assert link.extract_urls("Contact observer@example.org or mailto:team@example.org.") == []


def test_emails_exclude_web_urls():
    assert link.extract_emails("See https://example.org or www.example.org.") == []


@pytest.mark.parametrize("extract", [link.extract_urls, link.extract_emails])
@pytest.mark.parametrize("text", ["", "No links here."])
def test_missing_matches_return_an_empty_list(extract, text):
    assert extract(text) == []
