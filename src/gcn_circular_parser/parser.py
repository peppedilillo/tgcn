"""Configured parsing with independent attempts for each stage."""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Callable, Literal, Self, overload

from pydantic import BaseModel, ConfigDict

from . import circulars, llm, reported, segmenter, claims, normalized
from .classifications import SciClass
from .instruments import Instrument
from .config import Configuration, RequestSettings, get_api_key
from .normalized import UpperLimit
from ._repr import parsed_repr, parsed_rich_repr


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
        return operations[settings.api](client=client, settings=settings.settings, on_call=on_call)

    return llm.retry(invoke, retry_settings=attempts[1:])(
        settings=attempts[0],
        on_call=on_call,
    )


def _including_upper_limits(*types: type) -> Callable[[normalized.Quantity], bool]:
    """Match quantity types, including those wrapped in upper limits."""

    def matches(quantity: normalized.Quantity) -> bool:
        value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
        return isinstance(value, types)

    return matches


def _eligible_statement(
    proposition: claims.Proposition, include_negated: bool
) -> claims.Class | claims.Relation | None:
    """Return the statement when its polarity is allowed."""
    statement = proposition.statement
    if isinstance(statement, claims.Not):
        return statement.statement if include_negated else None
    return statement


type Claim = claims.Claim[normalized.Quantity]
type CollectedValue = Claim | claims.Subject | normalized.Quantity | claims.Proposition | str | int | Instrument


class _ParsedJSON(BaseModel):
    """The visible claims stored by Parsed's JSON interface."""

    model_config = ConfigDict(extra="forbid")

    claims: tuple[Claim, ...]


# fmt: off
@overload
def _collect[T](claims: tuple[Claim, ...], extract: Callable[[Claim], Iterable[T]], by: None = None) -> tuple[T, ...]: ...
@overload
def _collect[T](claims: tuple[Claim, ...], extract: Callable[[Claim], Iterable[T]], by: Literal["subject"]) -> dict[str, tuple[T, ...]]: ...
@overload
def _collect[T](claims: tuple[Claim, ...], extract: Callable[[Claim], Iterable[T]], by: str | None) -> tuple[T, ...] | dict[str, tuple[T, ...]]: ...
# fmt: on


def _collect[T](
    claims: tuple[Claim, ...], extract: Callable[[Claim], Iterable[T]], by: str | None = None
) -> tuple[T, ...] | dict[str, tuple[T, ...]]:
    """Collect distinct values from visible claims in first-seen order."""
    if by is None:
        return tuple(dict.fromkeys(value for claim in claims for value in extract(claim)))
    if by != "subject":
        raise ValueError(f"Unsupported collection grouping: {by!r}")

    grouped: dict[str, list[T]] = {}
    for claim in claims:
        grouped.setdefault(claim.subject.id, []).extend(extract(claim))
    return {identifier: tuple(dict.fromkeys(values)) for identifier, values in grouped.items()}


def _claim_instruments(claim: Claim) -> Iterable[Instrument]:
    """Yield instruments from quantities, including upper limits."""
    for quantity in claim.quantities:
        value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
        yield from value.instruments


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
    """A view of claims with filters and subject navigation.

    Quantity and proposition filters narrow visible contents and drop claims
    without matches. Navigation starts from visible subjects and retrieves
    complete claims from context, so it can restore filtered quantities and
    propositions. ``collect()`` reads only the current view.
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

    # fmt: off
    @overload
    def collect(self, field: Literal["claims"], *, by: None = None) -> tuple[Claim, ...]: ...
    @overload
    def collect(self, field: Literal["claims"], *, by: Literal["subject"]) -> dict[str, tuple[Claim, ...]]: ...
    @overload
    def collect(self, field: Literal["subjects"], *, by: None = None) -> tuple[claims.Subject, ...]: ...
    @overload
    def collect(self, field: Literal["subjects"], *, by: Literal["subject"]) -> dict[str, tuple[claims.Subject, ...]]: ...
    @overload
    def collect(self, field: Literal["quantities"], *, by: None = None) -> tuple[normalized.Quantity, ...]: ...
    @overload
    def collect(self, field: Literal["quantities"], *, by: Literal["subject"]) -> dict[str, tuple[normalized.Quantity, ...]]: ...
    @overload
    def collect(self, field: Literal["propositions"], *, by: None = None) -> tuple[claims.Proposition, ...]: ...
    @overload
    def collect(self, field: Literal["propositions"], *, by: Literal["subject"]) -> dict[str, tuple[claims.Proposition, ...]]: ...
    @overload
    def collect(self, field: Literal["aliases"], *, by: None = None) -> tuple[str, ...]: ...
    @overload
    def collect(self, field: Literal["aliases"], *, by: Literal["subject"]) -> dict[str, tuple[str, ...]]: ...
    @overload
    def collect(self, field: Literal["citations"], *, by: None = None) -> tuple[int, ...]: ...
    @overload
    def collect(self, field: Literal["citations"], *, by: Literal["subject"]) -> dict[str, tuple[int, ...]]: ...
    @overload
    def collect(self, field: Literal["instruments"], *, by: None = None) -> tuple[Instrument, ...]: ...
    @overload
    def collect(self, field: Literal["instruments"], *, by: Literal["subject"]) -> dict[str, tuple[Instrument, ...]]: ...
    @overload
    def collect(self, field: str, *, by: str | None = None) -> tuple[CollectedValue, ...] | dict[str, tuple[CollectedValue, ...]]: ...
    # fmt: off

    def collect(
        self, field: str, *, by: str | None = None
    ) -> tuple[CollectedValue, ...] | dict[str, tuple[CollectedValue, ...]]:
        """Collect distinct values from the visible claims.

        Args:
            field: One of claims, subjects, quantities, propositions, aliases,
                citations, or instruments.
            by: Group by subject ID when set to ``"subject"``.

        Returns:
            A tuple in first-seen order, or a fresh dictionary of subject IDs
            to tuples. Every visible subject has a group, even if it has no values.

        Raises:
            ValueError: The field or grouping option is unsupported.
        """
        match field:
            case "claims":
                return _collect(self.claims, lambda claim: (claim,), by)
            case "subjects":
                return _collect(self.claims, lambda claim: (claim.subject,), by)
            case "quantities":
                return _collect(self.claims, lambda claim: claim.quantities, by)
            case "propositions":
                return _collect(self.claims, lambda claim: claim.propositions, by)
            case "aliases":
                return _collect(self.claims, lambda claim: claim.subject.aliases, by)
            case "citations":
                return _collect(self.claims, lambda claim: claim.subject.citations, by)
            case "instruments":
                return _collect(self.claims, _claim_instruments, by)
            case _:
                raise ValueError(f"Unsupported collection field: {field!r}")

    def _filter_quantities(self, predicate: Callable[[normalized.Quantity], bool]) -> Self:
        selected = []
        for claim in self.claims:
            quantities = tuple(q for q in claim.quantities if predicate(q))
            if quantities:
                selected.append(claim.model_copy(update={"quantities": quantities}))
        return replace(self, claims=selected)

    def _filter_propositions(self, predicate: Callable[[claims.Proposition], bool]) -> Self:
        selected = []
        for claim in self.claims:
            propositions = tuple(proposition for proposition in claim.propositions if predicate(proposition))
            if propositions:
                selected.append(claim.model_copy(update={"propositions": propositions}))
        return replace(self, claims=selected)

    def classifications(self, *, include_uncertain: bool = True, include_negated: bool = True) -> Self:
        """Keep classification propositions with the permitted certainty and polarity.

        Drop claims without matches. By default, include uncertain and negated
        propositions; set either option to False to exclude them.
        """
        return self._filter_propositions(
            lambda proposition: (include_uncertain or proposition.qualifier == claims.Qualifier.ASSERTED)
            and isinstance(_eligible_statement(proposition, include_negated), claims.Class)
        )

    def relations(self, *, include_uncertain: bool = True, include_negated: bool = True) -> Self:
        """Keep relation propositions with the permitted certainty and polarity.

        Drop claims without matches. By default, include uncertain and negated
        propositions; set either option to False to exclude them.
        """
        return self._filter_propositions(
            lambda proposition: (include_uncertain or proposition.qualifier == claims.Qualifier.ASSERTED)
            and isinstance(_eligible_statement(proposition, include_negated), claims.Relation)
        )

    def measurements(self) -> Self:
        """Keep non-upper limit quantities, dropping claims with no matches."""
        return self._filter_quantities(lambda q: not isinstance(q, UpperLimit))

    def upper_limits(self) -> Self:
        """Keep upper-limit quantities, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, UpperLimit))

    def localizations(self) -> Self:
        """Keep localizations, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.Localization))

    def magnitudes(self) -> Self:
        """Keep magnitudes and their upper limits, dropping claims with no matches."""
        return self._filter_quantities(_including_upper_limits(normalized.Magnitude))

    def detections(self) -> Self:
        """Keep detection times, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.DetectionTime))

    def redshifts(self) -> Self:
        """Keep redshifts, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.Redshift))

    def radio_fluxes(self) -> Self:
        """Keep radio flux densities and their upper limits."""
        return self._filter_quantities(_including_upper_limits(normalized.RadioFlux))

    def he_fluxes(self) -> Self:
        """Keep high-energy fluxes and their upper limits."""
        return self._filter_quantities(_including_upper_limits(normalized.HEFlux))

    def he_fluences(self) -> Self:
        """Keep high-energy fluences, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, normalized.HEFluence))

    def durations(self) -> Self:
        """Keep T90 and T50 durations, dropping claims with no matches."""
        return self._filter_quantities(lambda q: isinstance(q, (normalized.T90, normalized.T50)))

    def by(self, instrument: Instrument) -> Self:
        """Keep measurements perfomed by an instrument, dropping claims with no matches."""

        def matches(quantity: normalized.Quantity) -> bool:
            value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
            return instrument in value.instruments

        return self._filter_quantities(matches)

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

    def neighbours(self, *, include_uncertain: bool = True, include_negated: bool = True) -> Self:
        """Follow one relation in either direction from visible subjects.

        Set either option to False to exclude uncertain or negated edges.
        """
        roots = {claim.subject.id for claim in self.claims}
        destinations = {
            target
            for source, target in claims.relation_pairs(
                self.context, include_uncertain=include_uncertain, include_negated=include_negated
            )
            if source in roots
        }
        return self._navigate(destinations)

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

    def connected(self, *, include_uncertain: bool = True, include_negated: bool = True) -> Self:
        """Navigate to all claims connected to the current subjects.

        Include the starting subjects and follow relations in either direction,
        including negated ones by default. Set either option to False to exclude
        uncertain or negated edges. Retrieve complete claims from the context.
        """
        roots = {claim.subject.id for claim in self.claims}
        connected = claims.connected_subject_ids(
            self.context, roots, include_uncertain=include_uncertain, include_negated=include_negated
        )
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
