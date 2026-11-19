from pathlib import Path

import click
from openai import APIError
from pydantic import BaseModel

from gcn_circular_parser import Circular
from gcn_circular_parser import Parser
from gcn_circular_parser.llm import ModelOutputError
from gcn_circular_parser.segmenter import AnnotatedLine

from . import logger
from . import Output
from . import sleep_exp
from .._jsonl import read_jsonl


class LinesData(BaseModel):
    """Annotations for one circular, or null if annotation did not finish."""

    circularId: int
    lines: list[AnnotatedLine] | None = None


class LinesOutput(Output):
    """One JSONL output record from the lines command."""

    data: LinesData

    @property
    def success(self) -> bool:
        """Whether line annotation completed, including an empty result."""
        return self.data.lines is not None


class DryLinesOutput(LinesOutput):
    """A completed dry run without model calls or annotations."""

    @property
    def success(self) -> bool:
        """The dry run completed without needing annotations."""
        return True


def read_lines(path: Path) -> list[LinesOutput]:
    """Read line annotation outputs."""
    return [LinesOutput(**r.content) for r in read_jsonl(path)]


def _annotate_lines(
    circular: Circular,
    parser: Parser,
) -> LinesOutput:
    """Annotate a circular, retaining call metadata if annotation fails."""
    meta = []
    try:
        lines = parser._annotate_lines(circular, on_call=meta.append)
    except (APIError, ModelOutputError) as error:
        logger.error("Failed circular %s [lines]: %s", circular.circularId, error)
        lines = None
    return LinesOutput(
        meta=meta,
        data=LinesData(
            circularId=circular.circularId,
            lines=lines,
        ),
    )


def _dry_lines(circular: Circular) -> DryLinesOutput:
    """Record a circular without calling a model."""
    sleep_exp()
    return DryLinesOutput(data=LinesData(circularId=circular.circularId, lines=None))
