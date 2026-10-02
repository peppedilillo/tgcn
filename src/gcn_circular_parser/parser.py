"""Configured parsing with independent attempts for each stage."""

from dataclasses import dataclass, field
from functools import partial
from typing import Callable

from . import circulars, llm, reported, segmenter
from .config import Configuration


def _run[T](
    operation: Callable[..., T],
    attempts: list[llm.RequestSettings],
    on_call: Callable[[llm.Meta], None] | None,
) -> T:
    """Try complete settings in order, retrying only reported call failures."""
    if not attempts:
        raise ValueError("At least one attempt is required")
    return llm.retry(operation, retry_settings=attempts[1:])(
        settings=attempts[0],
        on_call=on_call,
    )


@dataclass
class Parser:
    """Parse circulars using configured stage attempts and explicit credentials.

    Attributes:
        configuration: Connection and ordered settings for each stage.
        api_key: Credential used for all model calls.
    """

    configuration: Configuration
    api_key: str = field(repr=False)

    def annotate_lines(
        self,
        circular: circulars.Circular,
        on_call: Callable[[llm.Meta], None] | None = None,
    ) -> list[segmenter.AnnotatedLine]:
        """Annotate body lines, trying the configured settings in order.

        Args:
            circular: Source circular.
            on_call: Optional callback for every attempt. Exceptions propagate.

        Returns:
            Annotated lines in their original order.

        Raises:
            ValueError: Line annotation is not configured.
        """
        if self.configuration.lines is None:
            raise ValueError("Line annotation is not configured.")
        client = llm.Client(str(self.configuration.connection.base_url), self.api_key)
        operation = partial(circulars.annotate_lines, circular, client=client)
        return _run(operation, self.configuration.lines, on_call)

    def extract_quantities(
        self,
        circular: circulars.Circular,
        *,
        segments: list[segmenter.Segment] | None = None,
        on_call: Callable[[llm.Meta], None] | None = None,
    ) -> list[reported.Quantity]:
        """Extract quantities, computing segments only when not supplied.

        Quantity attempts reuse the same supplied or computed segments.

        Args:
            circular: Source circular.
            segments: Existing segments, or None to annotate and segment the
                circular. An empty list is used as supplied.
            on_call: Optional callback for every attempt in executed stages.
                Exceptions propagate.

        Returns:
            Validated quantities extracted from the circular.

        Raises:
            ValueError: Quantity extraction is not configured, or segments
                are omitted and line annotation is not configured.
        """
        if self.configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        if segments is None:
            lines = self.annotate_lines(circular, on_call)
            segments = segmenter.segment_lines(lines)
        client = llm.Client(str(self.configuration.connection.base_url), self.api_key)
        operation = partial(circulars.extract_quantities, circular, segments, client=client)
        return _run(operation, self.configuration.quantities, on_call)
