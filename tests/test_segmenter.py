"""Tests for sentence segmentation."""

from gcn_circular_parser.segmenter import _Segmenter


def test_uses_astronomy_abbreviations():
    """Astronomy abbreviations do not end a sentence."""
    segmenter = _Segmenter(clean=True, language="en")

    sentences = segmenter.segment("The galactic latitude is 50 deg., longitude is 281 deg.")

    assert sentences == ["The galactic latitude is 50 deg., longitude is 281 deg."]


def test_uses_astronomy_abbreviations_in_measurements_and_references():
    """Astronomy abbreviations do not divide measurements or references."""
    segmenter = _Segmenter(clean=True, language="en")
    text = "The area is 561 sq. arcmin. [1] Grove et al. 2020, Proc. Yamada Conf. LXXI, vol. 8(5)."

    sentences = segmenter.segment(text)

    assert sentences == [
        "The area is 561 sq. arcmin.",
        "[1] Grove et al. 2020, Proc. Yamada Conf. LXXI, vol. 8(5).",
    ]


def test_preserves_a_url_with_a_query_string():
    """A URL query does not become a sentence boundary."""
    segmenter = _Segmenter(clean=True, language="en")
    url = "https://master.sai.msu.ru/site/master2/observ.php?id=3281929"

    sentences = segmenter.segment(f"The cover map is available at {url}. We continue observing.")

    assert sentences == [f"The cover map is available at {url}.", "We continue observing."]


def test_preserves_bare_www_urls_but_not_other_dotted_text():
    """Only the selected bare URL form receives URL protection."""
    segmenter = _Segmenter(clean=True, language="en")

    sentences = segmenter.segment("See www.pereplet.ru/lipunov/625.html. A.Li wrote the note.")

    assert sentences == ["See www.pereplet.ru/lipunov/625.html.", "A.Li wrote the note."]


def test_preserves_declination_coordinate_labels():
    """Declination labels followed by assignments do not split sentences."""
    segmenter = _Segmenter(clean=True, language="en")
    text = "The source is at Dec. = -10.2136 deg and Decl. = -10.2136 deg."

    sentences = segmenter.segment(text)

    assert sentences == [text]


def test_preserves_declination_labels_with_parenthesized_epochs():
    """Declination labels with a coordinate epoch do not split sentences."""
    segmenter = _Segmenter(clean=True, language="en")
    text = "The source is at Decl.(2000.0) = -10.2136 deg and Decl. (J2000) = -10.2136 deg."

    sentences = segmenter.segment(text)

    assert sentences == [text]


def test_does_not_protect_month_abbreviations():
    """A month abbreviation outside assignment syntax keeps pysbd behavior."""
    segmenter = _Segmenter(clean=True, language="en")
    text = "The observation was made in Dec. 2026."

    sentences = segmenter.segment(text)

    assert sentences == [text]


def test_restores_multiple_urls_without_touching_existing_placeholders():
    """Every protected URL is restored exactly once."""
    segmenter = _Segmenter(clean=True, language="en")
    first_url = "https://example.org/first?value=1"
    second_url = "www.example.org/second"

    sentences = segmenter.segment(f"@PYSBD-0@ {first_url}. Then see {second_url}.")

    assert sentences == [f"@PYSBD-0@ {first_url}.", f"Then see {second_url}."]
