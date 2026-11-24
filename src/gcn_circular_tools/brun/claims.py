from openai import APIError
from pydantic import StrictInt

from gcn_circular_parser import Circular
from gcn_circular_parser import Parser
from gcn_circular_parser.claims import Claim
from gcn_circular_parser.llm import ModelOutputError

from . import logger
from . import Output
from . import sleep_exp
from .quantities import _extract_quantities
from .quantities import QuantitiesData
from .quantities import QuantitiesOutput


class ClaimsData(QuantitiesData):
    """Segments, reported quantities, and indexed claims for one circular."""

    claims: list[Claim[StrictInt]] | None = None


class ClaimsOutput(Output):
    """One JSONL output record from the claims command."""

    data: ClaimsData

    @property
    def success(self) -> bool:
        """Whether all extraction stages completed."""
        return self.data.segments is not None and self.data.quantities is not None and self.data.claims is not None


class DryClaimsOutput(ClaimsOutput):
    """A completed dry run without model calls or extracted claims."""

    @property
    def success(self) -> bool:
        """The dry run completed without needing extracted claims."""
        return True


def _dry_claims(
    circular: Circular,
    *,
    quantity_output: QuantitiesOutput | None = None,
) -> ClaimsOutput:
    """Keep any cached segments and quantities without calling a model."""
    data = ClaimsData(circularId=circular.circularId)
    if quantity_output is not None:
        data.segments = quantity_output.data.segments
        data.quantities = quantity_output.data.quantities
        if data.segments is None or data.quantities is None:
            return ClaimsOutput(data=data)

    sleep_exp()
    return DryClaimsOutput(data=data)


def _extract_claims(
    circular: Circular,
    parser: Parser,
    *,
    quantity_output: QuantitiesOutput | None = None,
) -> ClaimsOutput:
    """Extract indexed claims from supplied or newly extracted quantities.

    Failed quantity output is retained without making a claims call. Metadata
    includes only calls performed during this run.
    """
    meta = []
    if quantity_output is None:
        quantity_output = _extract_quantities(circular, parser)
        meta = quantity_output.meta

    segments = quantity_output.data.segments
    quantities = quantity_output.data.quantities
    data = ClaimsData(circularId=circular.circularId, segments=segments, quantities=quantities)
    if segments is None or quantities is None:
        return ClaimsOutput(meta=meta, data=data)

    try:
        extracted = parser._extract_claims(circular, segments=segments, quantities=quantities, on_call=meta.append)
        data.claims = [
            Claim[StrictInt](
                subject=claim.subject,
                propositions=claim.propositions,
                # if we have multiple, equal quantities, claims will index only the
                # first this shouldn't be a problem since reported quantities are
                # deduped.
                quantities=[quantities.index(quantity) for quantity in claim.quantities],
            )
            for claim in extracted
        ]
    except (APIError, ModelOutputError) as error:
        logger.error("Failed circular %s [claims]: %s", circular.circularId, error)

    return ClaimsOutput(meta=meta, data=data)
