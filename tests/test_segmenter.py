"""Tests for sentence segmentation and original-body offsets."""

from pysbd.utils import TextSpan
import pytest

from gcn_circular_parser import segmenter
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import segment_lines
from gcn_circular_parser.segmenter import SegmenterError


def split_sentences(text):
    return [segment.value for segment in source_segments(text)]


def source_segments(body, kinds=None):
    values = body.splitlines()
    kinds = kinds or ["other"] * len(values)
    lines = [AnnotatedLine(id=index, value=value, kind=kinds[index]) for index, value in enumerate(values)]
    return segment_lines(body, lines)


def test_rejects_annotations_for_an_old_body():
    """A changed source line is identified separately from segmentation errors."""
    lines = [AnnotatedLine(id=0, value="Old text", kind="other")]

    with pytest.raises(SegmenterError, match="original circular body"):
        segment_lines("New text", lines)


def test_uses_astronomy_abbreviations():
    """Astronomy abbreviations do not end a sentence."""

    sentences = split_sentences("The galactic latitude is 50 deg., longitude is 281 deg.")

    assert sentences == ["The galactic latitude is 50 deg., longitude is 281 deg."]


def test_uses_astronomy_abbreviations_in_measurements_and_references():
    """Astronomy abbreviations do not divide measurements or references."""
    text = "The area is 561 sq. arcmin. [1] Grove et al. 2020, Proc. Yamada Conf. LXXI, vol. 8(5)."

    sentences = split_sentences(text)

    assert sentences == [
        "The area is 561 sq. arcmin.",
        "[1] Grove et al. 2020, Proc. Yamada Conf. LXXI, vol. 8(5).",
    ]


def test_preserves_a_url_with_a_query_string():
    """A URL query does not become a sentence boundary."""
    url = "https://master.sai.msu.ru/site/master2/observ.php?id=3281929"

    sentences = split_sentences(f"The cover map is available at {url}. We continue observing.")

    assert sentences == [f"The cover map is available at {url}.", "We continue observing."]


def test_preserves_bare_www_urls_but_not_other_dotted_text():
    """Bare URLs are protected while unrelated dotted text remains intact."""

    sentences = split_sentences("See www.pereplet.ru/lipunov/625.html. A.Li wrote the note.")

    assert sentences == ["See www.pereplet.ru/lipunov/625.html.", "A.Li wrote the note."]


@pytest.mark.parametrize("url", ["example.org/data?value=1", "ftp://example.org/data?value=1"])
def test_preserves_bare_domains_and_ftp_urls_with_source_offsets(url):
    body = f"See {url}. We continue observing."

    segments = source_segments(body)

    assert [segment.value for segment in segments] == [f"See {url}.", "We continue observing."]
    assert [body[start:end] for start, end in (segment.reference for segment in segments)] == [
        segment.value for segment in segments
    ]


def test_preserves_declination_coordinate_labels():
    """Declination labels followed by assignments do not split sentences."""
    text = "The source is at Dec. = -10.2136 deg and Decl. = -10.2136 deg."

    sentences = split_sentences(text)

    assert sentences == [text]


def test_preserves_declination_labels_with_parenthesized_epochs():
    """Declination labels with a coordinate epoch do not split sentences."""
    text = "The source is at Decl.(2000.0) = -10.2136 deg and Decl. (J2000) = -10.2136 deg."

    sentences = split_sentences(text)

    assert sentences == [text]


def test_does_not_protect_month_abbreviations():
    """A month abbreviation outside assignment syntax keeps pysbd behavior."""
    text = "The observation was made in Dec. 2026."

    sentences = split_sentences(text)

    assert sentences == [text]


def test_preserves_multiple_urls_without_touching_placeholder_like_text():
    """Protected URLs and unrelated text remain intact."""
    first_url = "https://example.org/first?value=1"
    second_url = "www.example.org/second"

    sentences = split_sentences(f"@PYSBD-0@ {first_url}. Then see {second_url}.")

    assert sentences == [f"@PYSBD-0@ {first_url}.", f"Then see {second_url}."]


def test_wrapped_crlf_sentences_keep_original_slices():
    body = "  First sentence wraps\r\n  onto a second line.  Next sentence.  \r\n"

    segments = source_segments(body)

    assert [segment.value for segment in segments] == [
        "First sentence wraps\r\n  onto a second line.",
        "Next sentence.",
    ]
    assert [body[start:end] for start, end in (segment.reference for segment in segments)] == [
        segment.value for segment in segments
    ]


def test_repeated_sentences_on_one_line_have_distinct_offsets():
    body = "Same sentence. Same sentence."

    segments = source_segments(body)

    assert [segment.value for segment in segments] == ["Same sentence.", "Same sentence."]
    assert [segment.reference for segment in segments] == [(0, 14), (15, 29)]


def test_unicode_offsets_count_python_characters():
    body = "🌟 Café is bright. 次の観測 follows."

    segments = source_segments(body)

    assert [segment.value for segment in segments] == ["🌟 Café is bright.", "次の観測 follows."]
    assert segments[1].reference[0] == body.index("次")
    assert [body[start:end] for start, end in (segment.reference for segment in segments)] == [
        segment.value for segment in segments
    ]


def test_protected_urls_and_coordinate_labels_keep_source_offsets():
    body = "See https://example.org/a?x=1. The source is at Decl. (J2000) = -10 deg."

    segments = source_segments(body)

    assert [segment.value for segment in segments] == [
        "See https://example.org/a?x=1.",
        "The source is at Decl. (J2000) = -10 deg.",
    ]
    assert [body[start:end] for start, end in (segment.reference for segment in segments)] == [
        segment.value for segment in segments
    ]


def test_author_and_table_groups_keep_original_line_boundaries():
    body = "Alice\r\nBob\r\nA sentence.\r\nkey | value\r\n\r\none | two"

    segments = source_segments(body, ["authors", "authors", "other", "table", "table", "table"])

    assert [segment.kind for segment in segments] == ["authors", "other", "table"]
    assert [segment.value for segment in segments] == [
        "Alice\r\nBob",
        "A sentence.",
        "key | value\r\n\r\none | two",
    ]
    assert [body[start:end] for start, end in (segment.reference for segment in segments)] == [
        segment.value for segment in segments
    ]


def test_rejects_sentence_spans_that_omit_non_whitespace(monkeypatch):
    monkeypatch.setattr(segmenter.pysbd.Segmenter, "segment", lambda self, text: [TextSpan("First.", 0, 6)])

    with pytest.raises(SegmenterError, match="omit non-whitespace"):
        source_segments("First. Lost.")
