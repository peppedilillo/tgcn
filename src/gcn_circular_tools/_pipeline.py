"""Shared extraction stages with optional repair-model retries."""

from dataclasses import replace
from functools import partial
from typing import Callable

from gcn_circular_parser import circulars, config, llm, reported, segmenter
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.segmenter import AnnotatedLine, Segment

type OnCall = Callable[[str, llm.Meta], None]


def _invoke[**P, T](operation: Callable[P, T], stage: str, on_call: OnCall | None) -> Callable[P, T]:
    """Configure one stage's callback and optional repair attempt."""
    repair_model = config.get_repair_model()
    if repair_model is not None:
        operation = llm.retry(operation, retry_settings=lambda meta: replace(meta.settings, model=repair_model))
    callback = partial(on_call, stage) if on_call is not None else None
    return partial(operation, on_call=callback)


def annotate_lines(circular: Circular, *, on_call: OnCall | None = None) -> list[AnnotatedLine]:
    """Annotate a circular, retrying a failed call once when configured.

    Args:
        circular: Source circular.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        Annotated lines in their original order.
    """
    return _invoke(circulars.annotate_lines, "lines", on_call)(circular)


def segment_circular(
    circular: Circular,
    *,
    lines: list[AnnotatedLine] | None = None,
    on_call: OnCall | None = None,
) -> list[Segment]:
    """Segment supplied annotations or annotate the circular first.

    Args:
        circular: Source circular.
        lines: Saved annotations, or None to annotate the circular.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        Ordered segments retaining tables and prose boundaries.
    """
    if lines is None:
        lines = annotate_lines(circular, on_call=on_call)
    return segmenter.segment_lines(lines)


def extract_quantities(
    circular: Circular,
    *,
    lines: list[AnnotatedLine] | None = None,
    on_call: OnCall | None = None,
) -> tuple[list[Segment], list[reported.Quantity]]:
    """Extract quantities with independent retries for each model stage.

    Args:
        circular: Source circular.
        lines: Saved annotations, or None to annotate the circular.
        on_call: Optional stage and metadata callback. Exceptions propagate.

    Returns:
        All segments and extracted quantities. Quantity retries reuse the
        segments without repeating annotation.
    """
    segments = segment_circular(circular, lines=lines, on_call=on_call)
    quantities = _invoke(circulars.extract_quantities, "quantities", on_call)(circular, segments)
    return segments, quantities
