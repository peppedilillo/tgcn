from pathlib import Path

from openai import APIError
from pydantic import BaseModel

from gcn_circular_parser import Circular
from gcn_circular_parser import Parser
from gcn_circular_parser import reported
from gcn_circular_parser import segmenter
from gcn_circular_parser.llm import ModelOutputError
from gcn_circular_parser.segmenter import Segment
from gcn_circular_parser.segmenter import SegmenterError

from . import logger
from . import Output
from . import sleep_exp
from .._jsonl import read_jsonl
from .lines import _annotate_lines
from .lines import LinesOutput


class QuantitiesData(BaseModel):
    """Segments and reported quantities for one circular."""

    circularId: int
    segments: list[Segment] | None = None
    quantities: list[reported.Quantity] | None = None


class QuantitiesOutput(Output):
    """One JSONL output record from the quantities command."""

    data: QuantitiesData

    @property
    def success(self) -> bool:
        """Whether segmentation and quantity extraction completed."""
        return self.data.segments is not None and self.data.quantities is not None


class DryQuantitiesOutput(QuantitiesOutput):
    """A completed dry run without model calls or extracted quantities."""

    @property
    def success(self) -> bool:
        """The dry run completed without needing extracted quantities."""
        return True


def read_quantities(path: Path) -> list[QuantitiesOutput]:
    """Read quantity extraction outputs."""
    return [QuantitiesOutput(**r.content) for r in read_jsonl(path)]


def _segments_from_lines(circular: Circular, line_output: LinesOutput) -> list[Segment] | None:
    """Return segments, or None if annotation or segmentation failed."""
    if line_output.data.lines is None:
        return None

    try:
        return segmenter.segment_lines(circular.body, line_output.data.lines)
    except SegmenterError as error:
        logger.error("Failed circular %s [segmentation]: %s", circular.circularId, error)
        return None


def _dry_quantities(
    circular: Circular,
    *,
    line_output: LinesOutput | None = None,
) -> QuantitiesOutput:
    """Segment any cached annotations without calling a model."""
    data = QuantitiesData(circularId=circular.circularId)
    if line_output is not None:
        data.segments = _segments_from_lines(circular, line_output)
        if data.segments is None:
            return QuantitiesOutput(data=data)

    sleep_exp()
    return DryQuantitiesOutput(data=data)


def _extract_quantities(
    circular: Circular,
    parser: Parser,
    *,
    line_output: LinesOutput | None = None,
) -> QuantitiesOutput:
    """Extract quantities from supplied line output or newly annotated lines.

    If a failed line output is passed in, no LLM call is performed, and a failed
    quantity output is passed out."""
    meta = []
    if line_output is None:
        # the user is not passing in precomputed annotated lines
        line_output = _annotate_lines(circular, parser)
        meta = line_output.meta
    segments = _segments_from_lines(circular, line_output)
    if segments is None:
        return QuantitiesOutput(meta=meta, data=QuantitiesData(circularId=circular.circularId))

    try:
        quantities = parser._extract_quantities(circular, segments=segments, on_call=meta.append)
    except (APIError, ModelOutputError) as error:
        logger.error("Failed circular %s [quantities]: %s", circular.circularId, error)
        quantities = None

    return QuantitiesOutput(
        meta=meta,
        data=QuantitiesData(
            circularId=circular.circularId,
            segments=segments,
            quantities=quantities,
        ),
    )
