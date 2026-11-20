"""Chops circular text in meaningful chunks used as reference."""

from itertools import groupby
import re
from typing import Annotated, Literal
import warnings

from pydantic import BaseModel
from pydantic import Field
from pydantic import StrictInt

from . import link

# pysbd 0.3.4 uses invalid escapes and eagerly imports all languages.
# There is no way to disable this from the public API.
# TODO: replace this dep with a small in-house segmenter we can maintain.
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"invalid escape sequence",
        category=SyntaxWarning,
    )
    import pysbd
    from pysbd.lang.english import English


LineKind = Literal["authors", "table", "other"]


class Line(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    value: str


class AnnotatedLine(Line):
    kind: LineKind


class SegmenterError(ValueError):
    """Line annotations or sentence spans cannot form valid segments."""


class Segment(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    value: str
    kind: LineKind
    reference: tuple[int, int]


_COORDINATE_LABEL = re.compile(
    r"\b(?:dec|decl)\.(?=\s*(?:=|\(\s*(?:j?2000(?:\.0)?)\s*\)))",
    re.IGNORECASE,
)


class _AstronomyEnglish(English):

    class Abbreviation(English.Abbreviation):
        ABBREVIATIONS = [
            *English.Abbreviation.ABBREVIATIONS,
            "deg",
            "circ",
            "et al",
            "sq",
            "conf",
            "proc",
            "vol",
        ]
        PREPOSITIVE_ABBREVIATIONS = [
            *English.Abbreviation.PREPOSITIVE_ABBREVIATIONS,
            "conf",
            "proc",
        ]


class _Segmenter(pysbd.Segmenter):
    """Return source-relative sentence spans while protecting astronomy text."""

    def __init__(self) -> None:
        super().__init__(clean=False, char_span=True, language="en")
        self.language_module = _AstronomyEnglish

    def segment(self, text: str) -> list[tuple[int, int]]:
        prepared = re.sub(r"\s", " ", text)
        protected = [(match.start(), match.end()) for match in _COORDINATE_LABEL.finditer(prepared)]
        protected.extend((match.start, match.end) for match in link.extract_urls(prepared))
        characters = list(prepared)
        cursor = 0
        for start, end in sorted(protected, key=lambda span: (span[0], -span[1])):
            if start < cursor:
                continue
            characters[start:end] = "x" * (end - start)
            cursor = end

        spans = []
        cursor = 0
        for sentence in super().segment("".join(characters)):
            start, end = sentence.start, sentence.end
            if not cursor <= start <= end <= len(text) or text[cursor:start].strip():
                raise SegmenterError("Sentence spans overlap, are out of order, or omit non-whitespace text")
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if start < end:
                spans.append((start, end))
            cursor = sentence.end
        if text[cursor:].strip():
            raise SegmenterError("Sentence spans omit non-whitespace text at the end of a paragraph")
        return spans


def segment_lines(body: str, lines: list[AnnotatedLine]) -> list[Segment]:
    """Split annotated body lines into source-backed segments.

    Author and table groups keep their line boundaries. Prose is split into
    sentences within each paragraph.

    Args:
        body: Original circular body.
        lines: Body lines classified by content kind.

    Returns:
        Ordered segments with original-body character spans.

    Raises:
        SegmenterError: Annotations differ from the body, or sentence spans
            overlap, are out of order, or omit non-whitespace text.
    """
    if [(line.id, line.value) for line in lines] != list(enumerate(body.splitlines())):
        raise SegmenterError("Annotated lines must match the original circular body")

    positions = []
    offset = 0
    for raw_line, line in zip(body.splitlines(keepends=True), lines, strict=True):
        positions.append((offset, offset + len(line.value)))
        offset += len(raw_line)

    sentence_segmenter = _Segmenter()
    values: list[tuple[str, LineKind, tuple[int, int]]] = []

    def add_group(group: list[AnnotatedLine], kind: LineKind) -> None:
        start = positions[group[0].id][0]
        end = positions[group[-1].id][1]
        paragraph = body[start:end]
        spans = sentence_segmenter.segment(paragraph) if kind == "other" else [(0, len(paragraph))]
        values.extend(
            (body[start + left : start + right], kind, (start + left, start + right)) for left, right in spans
        )

    for kind, grouped in groupby(lines, key=lambda line: line.kind):
        group = list(grouped)
        if kind != "other":
            add_group(group, kind)
            continue
        paragraph: list[AnnotatedLine] = []
        for line in [*group, None]:
            if line is not None and line.value.strip():
                paragraph.append(line)
            elif paragraph:
                add_group(paragraph, kind)
                paragraph.clear()

    return [
        Segment(id=index, value=value, kind=kind, reference=reference)
        for index, (value, kind, reference) in enumerate(values)
    ]
