from itertools import groupby
import re
from typing import Annotated, Literal

from linkify_it import LinkifyIt
from pydantic import BaseModel
from pydantic import Field
from pydantic import StrictInt
import pysbd
from pysbd.lang.english import English

LineKind = Literal["authors", "table", "other"]


class Line(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    value: str


class AnnotatedLine(Line):
    kind: LineKind


class Segment(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    value: str
    kind: LineKind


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
    """Segment English prose while preserving supported URLs."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.language_module = _AstronomyEnglish
        self._linkifier = LinkifyIt()

    def segment(self, text: str) -> list[str]:
        """Split TEXT into sentences without splitting URLs.

        Args:
            text: Prose to split into sentences.

        Returns:
            Sentences with the original URL text restored.

        Raises:
            ValueError: If character spans are requested.
        """
        if self.char_span:
            raise ValueError("_Segmenter does not support character spans")

        protected_text, replacements = self._protect_fragments(text)
        sentences = super().segment(protected_text)
        return [self._restore_fragments(sentence, replacements) for sentence in sentences]

    def _protect_fragments(self, text: str) -> tuple[str, dict[str, str]]:
        """Replace URLs and coordinate labels with sentence-safe
        placeholders."""
        spans = [(match.start(), match.end(), match.group()) for match in _COORDINATE_LABEL.finditer(text)]
        spans.extend(
            (match.index, match.last_index, match.raw)
            for match in self._linkifier.match(text) or []
            if self._is_supported_url(match)
        )
        if not spans:
            return text, {}

        parts: list[str] = []
        replacements: dict[str, str] = {}
        cursor = 0
        placeholder_id = 0
        for start, end, value in sorted(spans, key=lambda span: (span[0], -span[1])):
            if start < cursor:
                continue

            placeholder = f"@PYSBD-{placeholder_id}@"
            while placeholder in text:
                placeholder_id += 1
                placeholder = f"@PYSBD-{placeholder_id}@"

            parts.extend((text[cursor:start], placeholder))
            replacements[placeholder] = value
            cursor = end
            placeholder_id += 1

        parts.append(text[cursor:])
        return "".join(parts), replacements

    @staticmethod
    def _is_supported_url(match) -> bool:
        """Return whether MATCH is a URL form used in GCN circulars."""
        return match.schema in {"http:", "https:"} or match.raw.lower().startswith("www.")

    @staticmethod
    def _restore_fragments(sentence: str, replacements: dict[str, str]) -> str:
        """Restore protected placeholders in SENTENCE."""
        for placeholder, value in replacements.items():
            sentence = sentence.replace(placeholder, value)
        return sentence


def annotated_lines_to_segments(lines: list[AnnotatedLine]) -> list[Segment]:
    """Convert annotated lines into typed sentence segments.

    Author and table groups retain their line structure; other lines are split
    into sentences within each paragraph.

    Args:
        lines: Body lines classified by their content kind.

    Returns:
        Ordered segments with their classified kind.
    """
    sentence_segmenter = _Segmenter(clean=True, language="en")
    values: list[tuple[str, LineKind]] = []

    for kind, grouped_lines in groupby(lines, key=lambda line: line.kind):
        grouped_lines = list(grouped_lines)
        if kind == "authors":
            values.append(("\n".join(line.value for line in grouped_lines), kind))
        elif kind == "table":
            values.append(("\n".join(line.value for line in grouped_lines), kind))
        else:
            prose: list[str] = []
            for line in [*grouped_lines, None]:
                # `None` acts as a sentinel, without it we would not flush
                # the final paragraph. Checking for blank lines will hold
                # paragraph separation in segments too.
                if line is not None and line.value.strip():
                    prose.append(line.value.strip())
                    continue
                if prose:
                    sentences = sentence_segmenter.segment(" ".join(prose))
                    values.extend((sentence.strip(), kind) for sentence in sentences)
                    prose.clear()

    return [Segment(id=id_, value=value, kind=kind) for id_, (value, kind) in enumerate(values)]
