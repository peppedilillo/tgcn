from datetime import datetime
from datetime import UTC
import json
from typing import Annotated, Self

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import Field
from pydantic import StrictInt

from .llm import annotate_lines
from .llm import extract_quantities
from .quantities import Quantity
from .segmenter import annotated_lines_to_segments
from .segmenter import AnnotatedLine
from .segmenter import Line
from .segmenter import Segment

MAX_QUANTITY_TABLE_LINES = 11


class Circular(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: str

    @classmethod
    def from_json(cls, payload: bytes) -> Self:
        data = json.loads(payload)

        return cls(
            number=data["circularId"],
            subject=data["subject"],
            date=datetime.fromtimestamp(data["createdOn"] / 1000, tz=UTC),
            submitter=data["submitter"],
            body=data["body"],
        )


class _CircularLine(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: list[Line]

    @classmethod
    def from_circular(cls, circular: Circular) -> Self:
        return cls(
            number=circular.number,
            subject=circular.subject,
            date=circular.date,
            submitter=circular.submitter,
            body=[Line(id=i, value=line) for i, line in enumerate(circular.body.splitlines())],
        )


class CircularAnnotatedLine(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: list[AnnotatedLine]

    @classmethod
    def from_circular(cls, circular: Circular) -> Self:
        circular_lines = _CircularLine.from_circular(circular)
        return cls(
            number=circular_lines.number,
            subject=circular_lines.subject,
            date=circular_lines.date,
            submitter=circular_lines.submitter,
            body=annotate_lines(circular_lines.body),
        )


class CircularSegment(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: list[Segment]

    @classmethod
    def from_annotated_lines(cls, circular: Circular, lines: list[AnnotatedLine]) -> Self:
        """Build a segmented circular from precomputed line annotations."""
        return cls(
            number=circular.number,
            subject=circular.subject,
            date=circular.date,
            submitter=circular.submitter,
            body=annotated_lines_to_segments(lines),
        )

    @classmethod
    def from_circular(cls, circular: Circular) -> Self:
        annotated = CircularAnnotatedLine.from_circular(circular)
        return cls.from_annotated_lines(circular, annotated.body)


class CircularQuantity(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: list[Segment]
    quantities: list[Quantity]

    @classmethod
    def from_segmented(cls, circular: CircularSegment) -> Self:
        """Extract quantities from a segmented circular."""
        segments_for_quantities = [
            segment
            for segment in circular.body
            if segment.kind != "table" or len(segment.value.splitlines()) <= MAX_QUANTITY_TABLE_LINES
        ]
        return cls(
            number=circular.number,
            subject=circular.subject,
            date=circular.date,
            submitter=circular.submitter,
            body=circular.body,
            quantities=extract_quantities(
                segments_for_quantities,
                number=circular.number,
                subject=circular.subject,
                date=circular.date,
                submitter=circular.submitter,
            ),
        )

    @classmethod
    def from_circular(cls, circular: Circular) -> Self:
        return cls.from_segmented(CircularSegment.from_circular(circular))
