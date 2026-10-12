"""Tool orchestration using a configured parser."""

from functools import partial
from typing import Callable

from gcn_circular_parser import llm, reported, segmenter
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import AnnotatedLine, Segment

type OnCall = Callable[[str, llm.Meta], None]


def annotate_lines(circular: Circular, *, parser: Parser, on_call: OnCall | None = None) -> list[AnnotatedLine]:
    """Annotate a circular, using its configured attempts.

    Args:
        circular: Source circular.
        parser: Configured stage execution and retries.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        Annotated lines in their original order.
    """
    callback = partial(on_call, "lines") if on_call is not None else None
    return parser.annotate_lines(circular, on_call=callback)


def segment_circular(
    circular: Circular,
    *,
    parser: Parser,
    lines: list[AnnotatedLine] | None = None,
    on_call: OnCall | None = None,
) -> list[Segment]:
    """Segment supplied annotations or annotate the circular first.

    Args:
        circular: Source circular.
        parser: Configured stage execution and retries.
        lines: Saved annotations, or None to annotate the circular.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        Ordered segments retaining tables and prose boundaries.
    """
    if lines is None:
        lines = annotate_lines(circular, parser=parser, on_call=on_call)
    return segmenter.segment_lines(circular.body, lines)


def extract_quantities(
    circular: Circular,
    *,
    parser: Parser,
    lines: list[AnnotatedLine] | None = None,
    on_call: OnCall | None = None,
) -> tuple[list[Segment], list[reported.Quantity]]:
    """Extract quantities with independent retries for each model stage.

    Args:
        circular: Source circular.
        parser: Configured stage execution and retries.
        lines: Saved annotations, or None to annotate the circular.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        All segments and extracted quantities. Quantity retries reuse the
        segments without repeating annotation.
    """
    segments = segment_circular(circular, parser=parser, lines=lines, on_call=on_call)
    callback = partial(on_call, "quantities") if on_call is not None else None
    quantities = parser.extract_quantities(circular, segments=segments, on_call=callback)
    return segments, quantities
