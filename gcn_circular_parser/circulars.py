from datetime import datetime
from datetime import UTC
import json
from typing import Annotated, Self

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import Field
from pydantic import StrictInt

from .llm import _Segment
from .llm import annotate_lines
from .llm import AnnotatedLine
from .llm import extract_quantities
from .llm import Line
from .quantities import Quantity
from .segmenter import annotated_lines_to_segments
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
    def from_circular(cls, circular: Circular) -> Self:
        annotated = CircularAnnotatedLine.from_circular(circular)
        return cls(
            number=annotated.number,
            subject=annotated.subject,
            date=annotated.date,
            submitter=annotated.submitter,
            body=annotated_lines_to_segments(annotated.body),
        )


class CircularQuantity(BaseModel):
    number: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    body: list[Segment]
    quantities: list[Quantity]

    @classmethod
    def from_circular(cls, circular: Circular) -> Self:
        segments = CircularSegment.from_circular(circular)
        quantity_segments = [
            _Segment(id=segment.id, value=segment.value)
            for segment in segments.body
            if segment.kind != "table" or len(segment.value.splitlines()) <= MAX_QUANTITY_TABLE_LINES
        ]
        return cls(
            number=segments.number,
            subject=segments.subject,
            date=segments.date,
            submitter=segments.submitter,
            body=segments.body,
            quantities=extract_quantities(quantity_segments),
        )
