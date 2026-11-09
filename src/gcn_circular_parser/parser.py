"""Configured parsing with independent attempts for each stage."""

from collections.abc import Iterable
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from functools import partial
from typing import Callable, Self

from pydantic import BaseModel
from pydantic import ConfigDict

from . import circulars
from . import claims
from . import llm
from . import normalized
from . import reported
from . import segmenter
from ._repr import parsed_repr
from ._repr import parsed_rich_repr
from .classifications import SciClass
from .config import Configuration
from .config import get_api_key
from .config import RequestSettings
from .instruments import Instrument
from .normalized import UpperLimit


def _run[T](
    operations: dict[str, Callable[..., T]],
    attempts: list[RequestSettings],
    on_call: Callable[[llm.Meta], None] | None,
    *,
    configuration: Configuration,
    api_key: str,
) -> T:
    """Resolve each attempt's operation and connection before calling it."""
    if not attempts:
        raise ValueError("At least one attempt is required")

    def invoke(*, settings: RequestSettings, on_call):
        client = llm.Client(str(configuration.api_urls[settings.api]), api_key)
        return operations[settings.api](client=client, settings=settings, on_call=on_call)

    return llm.retry(invoke, retry_settings=attempts[1:])(
        settings=attempts[0],
        on_call=on_call,
    )


def _eligible_statement(
    proposition: claims.Proposition, include_negated: bool
) -> claims.Class | claims.Relation | None:
    """Return the statement when its polarity is allowed."""
    statement = proposition.statement
    if isinstance(statement, claims.Not):
        return statement.statement if include_negated else None
    return statement


type Claim = claims.Claim[normalized.Quantity]


class _ParsedJSON(BaseModel):
    """The visible claims stored by Parsed's JSON interface."""

    model_config = ConfigDict(extra="forbid")

    claims: tuple[Claim, ...]


# we disable `eq` as these are views, and equality is slippery here:
# should we compare what's actually in view? then completely different circulars
# may resolve as equal, and still reveal differences upon navigations.
# should we compare only the context? then two very different views of the same
# parsed circular would resolve equality.
# should we compare the view and its context? maybe, but the user could be working with
# these and simultaneously be completely unaware of `context`, as we are actively
# choosing not to `repr` it to keep displays short.
# the curious user can, and should, still compare .claims or .context.
@dataclass(frozen=True, eq=False, init=False)
class Parsed:
    """A view of claims with subject selection and navigation.

    Methods select claims or navigate to complete claims from context.
    Quantity properties return fresh lists from the visible claims, preserving
    order and duplicates.
    """

    __rich_repr__ = parsed_rich_repr
    __repr__ = parsed_repr

    claims: tuple[Claim, ...]
    context: tuple[Claim, ...] = field(repr=False, kw_only=True)

    def __init__(self, claims: Iterable[Claim], *, context: Iterable[Claim] | None = None) -> None:
        visible = tuple(claims)
        available = visible if context is None else tuple(context)
        visible_ids = {claim.subject.id for claim in visible}
        context_ids = {claim.subject.id for claim in available}
        missing = visible_ids - context_ids
        if missing:
            raise ValueError(f"Visible subject IDs missing from context: {', '.join(sorted(missing))}")

        object.__setattr__(self, "claims", visible)
        object.__setattr__(self, "context", available)

    def __bool__(self) -> bool:
        return bool(self.claims)

    def to_json(self) -> str:
        """Serialize the visible claims, excluding navigation context."""
        return _ParsedJSON(claims=self.claims).model_dump_json()

    @classmethod
    def from_json(cls, payload: str | bytes) -> Self:
        """Load claims from JSON and use them as the navigation context.

        Args:
            payload: JSON containing a claims array.

        Returns:
            A view of the imported claims.

        Raises:
            ValueError: JSON or its claims are invalid.
        """
        data = _ParsedJSON.model_validate_json(payload)
        return cls(data.claims)

    @property
    def quantities(self) -> list[normalized.Quantity]:
        """Return all visible quantities in order, including duplicates."""
        return [quantity for claim in self.claims for quantity in claim.quantities]

    @property
    def instruments(self) -> list[Instrument]:
        """Return unique visible instruments in first-seen order, including limits."""
        instruments = []
        for quantity in self.quantities:
            value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
            instruments.extend(value.instruments)
        return list(dict.fromkeys(instruments))

    @property
    def localizations(self) -> list[normalized.Localization]:
        """Return visible localizations."""
        return [q for q in self.quantities if isinstance(q, normalized.Localization)]

    @property
    def magnitudes(self) -> list[normalized.Magnitude | UpperLimit[normalized.Magnitude]]:
        """Return visible magnitudes and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.Magnitude)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.Magnitude)
        ]

    @property
    def detections(self) -> list[normalized.DetectionTime]:
        """Return visible detection times."""
        return [q for q in self.quantities if isinstance(q, normalized.DetectionTime)]

    @property
    def redshifts(self) -> list[normalized.Redshift]:
        """Return visible redshifts."""
        return [q for q in self.quantities if isinstance(q, normalized.Redshift)]

    @property
    def fluxes_radio(self) -> list[normalized.RadioFlux | UpperLimit[normalized.RadioFlux]]:
        """Return visible radio flux densities and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.RadioFlux)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.RadioFlux)
        ]

    @property
    def fluxes_he(self) -> list[normalized.HEFlux | UpperLimit[normalized.HEFlux]]:
        """Return visible high-energy fluxes and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.HEFlux)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.HEFlux)
        ]

    @property
    def fluences_he(self) -> list[normalized.HEFluence]:
        """Return visible high-energy fluences."""
        return [q for q in self.quantities if isinstance(q, normalized.HEFluence)]

    @property
    def durations(self) -> list[normalized.T90 | normalized.T50]:
        """Return visible T90 and T50 durations."""
        return [q for q in self.quantities if isinstance(q, (normalized.T90, normalized.T50))]

    def classified(
        self, classification: SciClass, *, include_uncertain: bool = True, include_negated: bool = False
    ) -> Self:
        """Keep complete visible claims mentioning this exact class.

        By default, match positive statements at either certainty. Set
        include_uncertain to False to require an asserted match. Set
        include_negated to True to also match rejections of this class.
        """
        return replace(
            self,
            claims=[
                claim
                for claim in self.claims
                if any(
                    (include_uncertain or proposition.qualifier == claims.Qualifier.ASSERTED)
                    and isinstance(statement := _eligible_statement(proposition, include_negated), claims.Class)
                    and statement.name == classification
                    for proposition in claim.propositions
                )
            ],
        )

    def _select_subjects(self, identifiers: set[str]) -> Self:
        """Keep claims for a specific subject, identified by its id or alias."""
        return replace(self, claims=[claim for claim in self.claims if claim.subject.id in identifiers])

    def subject(self, identifier: str) -> Self:
        """Keep visible claims matching an ID or alias in the context."""
        matches = claims.resolve_subject_ids(self.context, identifier)
        return self._select_subjects(matches)

    def _navigate(self, destinations: set[str]) -> Self:
        """Retrieve complete destination claims from the original context."""
        return replace(self, claims=[claim for claim in self.context if claim.subject.id in destinations])

    def _neighbours_of_kind(
        self, kind: claims.RelationKind, *, include_uncertain: bool = True, include_negated: bool = False
    ) -> Self:
        """Navigate to incoming neighbours with this role."""
        roots = {claim.subject.id for claim in self.claims}
        destinations = {
            claim.subject.id
            for claim in self.context
            for proposition in claim.propositions
            if (include_uncertain or proposition.qualifier == claims.Qualifier.ASSERTED)
            and isinstance(relation := _eligible_statement(proposition, include_negated), claims.Relation)
            and relation.kind == kind
            and relation.to in roots
        }
        return self._navigate(destinations)

    def counterparts(self, *, include_uncertain: bool = True, include_negated: bool = False) -> Self:
        """Retrieve incoming counterparts, optionally including negated relations.

        By default, include uncertain edges and exclude negated ones. A negated
        counterpart relation expresses rejection, not affirmation.
        """
        return self._neighbours_of_kind(
            claims.RelationKind.COUNTERPART, include_uncertain=include_uncertain, include_negated=include_negated
        )

    def hosts(self, *, include_uncertain: bool = True, include_negated: bool = False) -> Self:
        """Retrieve incoming hosts, optionally including negated relations.

        By default, include uncertain edges and exclude negated ones. A negated
        host relation expresses rejection, not affirmation.
        """
        return self._neighbours_of_kind(
            claims.RelationKind.HOST, include_uncertain=include_uncertain, include_negated=include_negated
        )


@dataclass
class Parser:
    """Parse circulars using configured stage attempts.

    Attributes:
        configuration: Connection and ordered settings for each stage.
            Defaults to the bundled configuration.
        api_key: Credential used for all model calls; defaults to LLM_API_KEY.
    """

    configuration: Configuration = field(default_factory=Configuration.default)
    api_key: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.api_key is None or not self.api_key.strip():
            self.api_key = get_api_key()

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
        operations = {
            "responses": partial(circulars.annotate_lines_responses, circular),
            "decisions": partial(circulars.annotate_lines_decisions, circular),
        }
        return _run(
            operations,
            self.configuration.lines,
            on_call,
            configuration=self.configuration,
            api_key=self.api_key,
        )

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
            segments = segmenter.segment_lines(circular.body, lines)
        operation = partial(
            circulars.extract_quantities,
            circular,
            segments,
        )
        return _run(
            {"responses": operation},
            self.configuration.quantities,
            on_call,
            configuration=self.configuration,
            api_key=self.api_key,
        )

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
            segments = segmenter.segment_lines(circular.body, lines)
        if quantities is None:
            quantities = self.extract_quantities(
                circular,
                segments=segments,
                on_call=on_call,
            )
        operation = partial(
            circulars.extract_claims,
            circular,
            segments,
            quantities,
        )
        return _run(
            {"responses": operation},
            self.configuration.claims,
            on_call,
            configuration=self.configuration,
            api_key=self.api_key,
        )

    def parse(
        self,
        circular: circulars.Circular,
        *,
        on_call: Callable[[llm.Meta], None] | None = None,
    ) -> Parsed:
        """Parse a circular into claims with normalized quantities.

        Args:
            circular: Source circular.
            on_call: Optional callback for every model attempt.
                Exceptions propagate.

        Returns:
            Parsed claims containing normalized quantities.

        Raises:
            ValueError: A required stage is not configured or a quantity
                cannot be normalized.
            NotImplementedError: A quantity has no supported normalization.
        """
        if self.configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        if self.configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        lines = self.annotate_lines(circular, on_call)
        segments = segmenter.segment_lines(circular.body, lines)
        extracted = self.extract_claims(
            circular,
            segments=segments,
            on_call=on_call,
        )
        return Parsed(
            claims=normalized.normalize_claims(extracted, reference_year=circular.date.year, segments=segments)
        )
