from datetime import datetime
from datetime import UTC
import json
from typing import Annotated, Callable, Self

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import Field
from pydantic import StrictInt

from . import reported
from . import llm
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


def annotate_lines(
    circular: Circular,
    *,
    client: llm.Client | None = None,
    settings: llm.RequestSettings | None = None,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[AnnotatedLine]:
    """Annotate the original body lines of a circular.

    Args:
        circular: Source circular.
        client: Credentials, or None to read environment defaults.
        settings: Request settings, or None to load annotation defaults.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Annotated lines preserving their original order, IDs, and text.
    """
    lines = [Line(id=index, value=value) for index, value in enumerate(circular.body.splitlines())]
    return llm.annotate_lines(lines, client=client, settings=settings, on_call=on_call)


def extract_quantities(
    circular: Circular,
    segments: list[Segment],
    *,
    client: llm.Client | None = None,
    settings: llm.RequestSettings | None = None,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[reported.Quantity]:
    """Extract quantities using the circular header and supplied segments.

    Tables longer than MAX_QUANTITY_TABLE_LINES are excluded from the
    model input. The supplied segments and their IDs remain unchanged.

    Args:
        circular: Source circular supplying header context.
        segments: Segments derived from this circular's annotated lines.
        client: Credentials, or None to read environment defaults.
        settings: Request settings, or None to load extraction defaults.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Validated quantities whose tokens reference the supplied segments.
    """
    # Exclude large tables without renumbering the remaining segments.
    model_segments = [
        segment
        for segment in segments
        if segment.kind != "table" or len(segment.value.splitlines()) <= MAX_QUANTITY_TABLE_LINES
    ]
    return llm.extract_quantities(
        model_segments,
        number=circular.number,
        subject=circular.subject,
        date=circular.date,
        submitter=circular.submitter,
        client=client,
        settings=settings,
        on_call=on_call,
    )
