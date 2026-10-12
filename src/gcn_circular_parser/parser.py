"""Configured parsing with independent attempts for each stage."""

from dataclasses import dataclass, field, replace
from functools import partial
from typing import Callable, Self

from . import circulars, llm, reported, segmenter, claims, normalized
from .claims import SciClass
from .instruments import Instrument
from .config import Configuration, get_api_key
from .normalized import UpperLimit
from ._repr import parsed_repr, parsed_rich_repr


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


def _including_upper_limits(*types: type) -> Callable[[normalized.Quantity], bool]:
    """Match quantity types, including those wrapped in upper limits."""

    def matches(quantity: normalized.Quantity) -> bool:
        value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
        return isinstance(value, types)

    return matches


type Claim = claims.Claim[normalized.Quantity]


# we disable `eq` as these are views, and equality is slippery here:
# should we compare what's actually in view? then completely different circulars
# may resolve as equal, and still reveal differences upon navigations.
# should we compare only the context? then two very different views of the same
# parsed circular would resolve equality.
# should we compare the view and its context? maybe, but the user could be working with
# these and simultaneously be completely unaware of `context`, as we are actively
# choosing not to `repr` it to keep displays short.
@dataclass(frozen=True, eq=False)
class Parsed:
    """A view of claims with filters and subject navigation."""

    __rich_repr__ = parsed_rich_repr
    __repr__ = parsed_repr

    claims: tuple[Claim, ...]
    context: tuple[Claim, ...] | None = field(default=None, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        # keep this an init field so replace() preserves it across views.
        object.__setattr__(self, "claims", tuple(self.claims))
        object.__setattr__(self, "context", self.claims if self.context is None else tuple(self.context))

    def __bool__(self) -> bool:
        return bool(self.claims)

    @property
    def quantities(self) -> tuple[normalized.Quantity, ...]:
        """Returns all extracted quantities in claims."""
        return tuple(q for claim in self.claims for q in claim.quantities)

    @property
    def assertions(self) -> tuple[claims.Assertion, ...]:
        """Returns all assertions in claims."""
        return tuple(assertion for claim in self.claims for assertion in claim.assertions)

    @property
    def subjects(self) -> tuple[claims.Subject, ...]:
        """Returns all claims subjects."""
        return tuple(c.subject for c in self.claims)

    @property
    def aliases(self) -> tuple[str, ...]:
        """Returns all claims subjects' aliases."""
        return tuple(dict.fromkeys(alias for subject in self.subjects for alias in subject.aliases))

    @property
    def instruments(self) -> tuple[Instrument, ...]:
        """Returns all different instruments for the claims extracted quantities.."""
        insts = []
        seen = set()
        for q in self.quantities:
            qinsts = q.quantity.instruments if isinstance(q, normalized.UpperLimit) else q.instruments
            for inst in qinsts:
                if inst not in seen:
                    insts.append(inst)
                    seen.add(inst)
        return tuple(insts)

    def _filter_quantities(self, predicate: Callable[[normalized.Quantity], bool]) -> Self:
        selected = []
        for claim in self.claims:
            quantities = tuple(q for q in claim.quantities if predicate(q))
            if quantities:
                selected.append(claim.model_copy(update={"quantities": quantities}))
        return replace(self, claims=selected)

    @property
    def measurements(self) -> Self:
        """Keep non-upper limit quantities, dropping claims with no matches."""
        return self._filter_quantities(lambda q: not isinstance(q, UpperLimit))

    @property
    def upper_limits(self) -> Self:
        """Keep upper-limit quantities, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, UpperLimit))

    @property
    def localizations(self) -> Self:
        """Keep localizations, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.Localization))

    @property
    def magnitudes(self) -> Self:
        """Keep magnitudes and their upper limits, dropping claims with no matches."""
        return self._filter_quantities(_including_upper_limits(normalized.Magnitude))

    @property
    def detections(self) -> Self:
        """Keep detection times, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.DetectionTime))

    @property
    def redshifts(self) -> Self:
        """Keep redshifts, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.Redshift))

    @property
    def fluxes(self) -> Self:
        """Keep fluxes and their upper limits, dropping claims with no matches."""
        return self._filter_quantities(_including_upper_limits(normalized.Flux))

    @property
    def fluences(self) -> Self:
        """Keep fluences, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.Fluence))

    @property
    def durations(self) -> Self:
        """Keep T90 and T50 durations, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, (normalized.T90, normalized.T50)))

    def by(self, instrument: Instrument) -> Self:
        """Keep measurements perfomed by an instrument, dropping claims with no matches."""

        def matches(quantity: normalized.Quantity) -> bool:
            value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
            return instrument in value.instruments

        return self._filter_quantities(matches)

    def classified(self, classification: SciClass) -> Self:
        """Keep current claims positively asserting this classification."""
        return replace(
            self,
            claims=[
                claim
                for claim in self.claims
                if any(
                    isinstance(assertion.proposition, claims.Class) and assertion.proposition.name == classification
                    for assertion in claim.assertions
                )
            ],
        )

    def _select_subjects(self, identifiers: set[str]) -> Self:
        """Keep claims for a specific subject, identified by its id or alias."""
        return replace(self, claims=[claim for claim in self.claims if claim.subject.id in identifiers])

    def subject(self, identifier: str) -> Self:
        """Keep visible claims matching an ID or alias in the context."""
        assert self.context is not None
        matches = claims.resolve_subject_ids(self.context, identifier)
        return self._select_subjects(matches)

    def _navigate(self, destinations: set[str]) -> Self:
        """Retrieve complete destination claims from the original context."""
        assert self.context is not None
        return replace(self, claims=[claim for claim in self.context if claim.subject.id in destinations])

    @property
    def neighbours(self) -> Self:
        """Navigate one relation in either direction, including negated ones, for current claim subjects."""
        assert self.context is not None
        roots = {claim.subject.id for claim in self.claims}
        destinations = {target for source, target in claims.relation_pairs(self.context) if source in roots}
        return self._navigate(destinations)

    def _neighbours_of_kind(self, kind: claims.RelationKind) -> Self:
        """Navigate to neighbours with this role, excluding those under negations."""
        assert self.context is not None
        roots = {claim.subject.id for claim in self.claims}
        destinations = {
            claim.subject.id
            for claim in self.context
            for assertion in claim.assertions
            if isinstance(relation := assertion.proposition, claims.Relation)
            and relation.kind == kind
            and relation.to in roots
        }
        return self._navigate(destinations)

    @property
    def counterparts(self) -> Self:
        """Retrieve claims for direct, non-negated counterparts, for current claim subjects."""
        return self._neighbours_of_kind(claims.RelationKind.COUNTERPART)

    @property
    def hosts(self) -> Self:
        """Retrieve claims for direct, non-negated hosts, for current claim subjects."""
        return self._neighbours_of_kind(claims.RelationKind.HOST)

    @property
    def connected(self) -> Self:
        """Navigate to all claims connected to the current subjects.

        Include the starting subjects and follow relations in either direction,
        including negated ones. Retrieve complete claims from the context;
        apply quantity filters afterward to limit the result.
        """
        assert self.context is not None
        roots = {claim.subject.id for claim in self.claims}
        connected = claims.connected_subject_ids(self.context, roots)
        return self._navigate(connected)


@dataclass
class Parser:
    """Parse circulars using configured stage attempts.

    Attributes:
        configuration: Connection and ordered settings for each stage.
        api_key: Credential used for all model calls; defaults to LLM_API_KEY.
    """

    configuration: Configuration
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
        extracted = self.extract_claims(circular, on_call=on_call)
        return Parsed(
            claims=[
                claims.Claim[normalized.Quantity](
                    subject=claim.subject,
                    assertions=claim.assertions,
                    quantities=[
                        normalized.normalize(quantity, reference_year=circular.date.year)
                        for quantity in claim.quantities
                    ],
                )
                for claim in extracted
            ]
        )
