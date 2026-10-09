"""Configured parsing with independent attempts for each stage."""

from dataclasses import dataclass, field
from functools import partial
from typing import Callable

from . import circulars, llm, reported, segmenter, claims, normalized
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

    def extract_claims(
        self,
        circular: circulars.Circular,
        *,
        segments: list[segmenter.Segment] | None = None,
        quantities: list[reported.Quantity] | None = None,
        on_call: Callable[[llm.Meta], None] | None = None,
    ) -> list[claims.Claim[reported.Quantity]]:
        """Extract claims, computing segments and quantities when omitted.

        Args:
            circular: Source circular.
            segments: Existing segments, or None to annotate and segment.
                An empty list is used as supplied.
            quantities: Existing quantities, or None to extract them.
                An empty list is used as supplied.
            on_call: Optional callback for every attempt in executed stages.
                Exceptions propagate.

        Returns:
            Claims containing the associated quantities.

        Raises:
            ValueError: Claims extraction or a required earlier stage is
                not configured.
        """
        if self.configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        if quantities is None and self.configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        if segments is None:
            lines = self.annotate_lines(circular, on_call)
            segments = segmenter.segment_lines(lines)
        if quantities is None:
            quantities = self.extract_quantities(circular, segments=segments, on_call=on_call)
        client = llm.Client(str(self.configuration.connection.base_url), self.api_key)
        operation = partial(circulars.extract_claims, circular, segments, quantities, client=client)
        return _run(operation, self.configuration.claims, on_call)

    def parse(
        self,
        circular: circulars.Circular,
        *,
        on_call: Callable[[llm.Meta], None] | None = None,
    ) -> list[claims.Claim[normalized.Quantity]]:
        """Parse a circular into claims with normalized quantities.

        Args:
            circular: Source circular.
            on_call: Optional callback for every model attempt.
                Exceptions propagate.

        Returns:
            Claims containing normalized quantities.

        Raises:
            ValueError: A required stage is not configured or a quantity
                cannot be normalized.
            NotImplementedError: A quantity has no supported normalization.
        """
        extracted = self.extract_claims(circular, on_call=on_call)
        return [
            claims.Claim[normalized.Quantity](
                subject=claim.subject,
                assertions=claim.assertions,
                measures=[
                    normalized.normalize(quantity, reference_year=circular.date.year) for quantity in claim.measures
                ],
                aliases=claim.aliases,
                citations=claim.citations,
            )
            for claim in extracted
        ]
