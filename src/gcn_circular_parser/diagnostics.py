"""Events for information omitted during extraction."""

from dataclasses import dataclass

from .claims import Claim
from .segmenter import Segment


@dataclass(frozen=True)
class OmittedTable:
    """A table excluded from quantity extraction because of its line count."""

    segment: Segment
    line_limit: int


@dataclass(frozen=True)
class PrunedClaim:
    """An extracted claim discarded before quantity references are resolved."""

    claim: Claim[str]


type Diagnostic = OmittedTable | PrunedClaim
