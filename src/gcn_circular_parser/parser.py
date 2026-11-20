"""Parser pipeline and parsed output interface."""

from collections.abc import Iterable
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from functools import partial
from typing import Callable, Self

from pydantic import BaseModel
from pydantic import ConfigDict

from . import claims
from . import normalized
from . import reported
from ._repr import model_repr
from ._repr import parsed_rich_repr
from ._version import __version__, __version_parser__
from .circulars import annotate_lines_decisions
from .circulars import annotate_lines_responses
from .circulars import Circular
from .circulars import extract_claims
from .circulars import extract_quantities
from .classifications import is_classification_subtype
from .classifications import SciClass
from .config import Configuration
from .config import get_api_key
from .config import RequestSettings
from .instruments import Instrument
from .llm import Client
from .llm import Meta
from .llm import retry
from .normalized import UpperLimit
from .segmenter import AnnotatedLine
from .segmenter import Segment
from .segmenter import segment_lines


def _run[T](
    operations: dict[str, Callable[..., T]],
    attempts: list[RequestSettings],
    on_call: Callable[[Meta], None] | None,
    *,
    configuration: Configuration,
    api_key: str,
) -> T:
    """Resolve each attempt's operation and connection before calling it."""
    if not attempts:
        raise ValueError("At least one attempt is required")

    def invoke(*, settings: RequestSettings, on_call):
        client = Client(str(configuration.api_urls[settings.api]), api_key)
        return operations[settings.api](client=client, settings=settings, on_call=on_call)

    return retry(invoke, retry_settings=attempts[1:])(
        settings=attempts[0],
        on_call=on_call,
    )


type Claim = claims.Claim[normalized.Quantity]


class _ParsedJSON(BaseModel):
    """A JSON output model for `Parsed.to_json()`."""

    model_config = ConfigDict(extra="forbid")

    version: str | None = None
    """Package version that produced the claims."""

    version_parser: str | None = None
    """Parser revision that produced the claims."""

    claims: tuple[Claim, ...]


# we disable `eq` as these are views, and equality is slippery here:
# should we compare what's actually in view? then completely different circulars
# may resolve as equal, and still reveal differences upon navigations.
# should we compare only the context? then two very different views of the same
# parsed circular would resolve equality.
# should we compare the view and its context? maybe, but the user could be working with
# these and simultaneously be completely unaware of `context`, as we are actively
# choosing not to `repr` it to keep displays short.
# the curious user can, and should, still compare .view or .context.
@dataclass(frozen=True, eq=False, init=False)
class Parsed:
    """An immutable view of claims parsed from a circular.

    Read quantities from the current selection or navigate to related subjects.

    Attributes:
        view: Claims in the current selection.
        context: Claims available for navigation.
        version: Producing package version, if known.
        version_parser: Producing parser revision, if known.

    Examples:
        Extract all X-ray and gamma fluxes, if any, from a parsed circular:
        ```python
        parsed.he_fluxes
        ```

        Get redshifts reported for host subjects:
        ```python
        parsed.hosts().redshifts
        ```

        Get magnitudes for counterparts to subjects classified as long GRBs:
        ```python
        from gcn_circular_parser import SciClass

        parsed.classified(SciClass.LONG_GRB).counterparts().magnitudes
        ```
    """

    __rich_repr__ = parsed_rich_repr
    __repr__ = model_repr

    view: tuple[Claim, ...]
    context: tuple[Claim, ...] = field(repr=False, kw_only=True)

    version: str | None = field(kw_only=True)
    version_parser: str | None = field(kw_only=True)

    def __init__(
        self,
        view: Iterable[Claim],
        *,
        context: Iterable[Claim] | None = None,
        version: str | None = None,
        version_parser: str | None = None,
    ) -> None:
        """Create a view of parsed claims.

        Args:
            view: Claims in the initial selection.
            context: Claims available for navigation. Defaults to `view`.
            version: Producing package version, if known.
            version_parser: Producing parser revision, if known.

        Raises:
            ValueError: A subject ID in `view` is missing from `context`.
        """
        visible = tuple(view)
        available = visible if context is None else tuple(context)
        visible_ids = {claim.subject.id for claim in visible}
        context_ids = {claim.subject.id for claim in available}
        missing = visible_ids - context_ids
        if missing:
            raise ValueError(f"Visible subject IDs missing from context: {', '.join(sorted(missing))}")

        object.__setattr__(self, "view", visible)
        object.__setattr__(self, "context", available)
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "version_parser", version_parser)

    def __bool__(self) -> bool:
        return bool(self.view)

    def to_json(self) -> str:
        """Serialize the selected claims to JSON.

        Navigation context is not included. After loading the JSON, navigation
        is limited to the saved claims.

        Returns:
            A JSON string containing the selected claims in order.
        """
        return _ParsedJSON(claims=self.view, version=self.version, version_parser=self.version_parser).model_dump_json()

    @classmethod
    def from_json(cls, payload: str | bytes) -> Self:
        """Loads a parsed circular from JSON.

        Args:
            payload: JSON produced by `to_json`, as text or bytes.

        Returns:
            A parsed circular with the saved claims as its view and context.

        Raises:
            pydantic.ValidationError: The payload is invalid JSON or does not
                match the serialized claims schema.
        """
        data = _ParsedJSON.model_validate_json(payload)
        return cls(data.claims, version=data.version, version_parser=data.version_parser)

    @property
    def quantities(self) -> list[normalized.Quantity]:
        """Return all quantities in claims order."""
        return [quantity for claim in self.view for quantity in claim.quantities]

    @property
    def instruments(self) -> list[Instrument]:
        """Return unique instruments in first-seen order, including limits."""
        instruments = []
        for quantity in self.quantities:
            value = quantity.quantity if isinstance(quantity, UpperLimit) else quantity
            instruments.extend(value.instruments)
        return list(dict.fromkeys(instruments))

    @property
    def localizations(self) -> list[normalized.Localization]:
        """Return all claims localizations."""
        return [q for q in self.quantities if isinstance(q, normalized.Localization)]

    @property
    def magnitudes(self) -> list[normalized.Magnitude | UpperLimit[normalized.Magnitude]]:
        """Return claims magnitudes and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.Magnitude)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.Magnitude)
        ]

    @property
    def detections(self) -> list[normalized.DetectionTime]:
        """Return claims detection times."""
        return [q for q in self.quantities if isinstance(q, normalized.DetectionTime)]

    @property
    def redshifts(self) -> list[normalized.Redshift]:
        """Return claims redshifts."""
        return [q for q in self.quantities if isinstance(q, normalized.Redshift)]

    @property
    def radio_fluxes(self) -> list[normalized.RadioFlux | UpperLimit[normalized.RadioFlux]]:
        """Return claims radio flux densities and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.RadioFlux)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.RadioFlux)
        ]

    @property
    def he_fluxes(self) -> list[normalized.HEFlux | UpperLimit[normalized.HEFlux]]:
        """Return claims high-energy fluxes and their upper limits."""
        return [
            q
            for q in self.quantities
            if isinstance(q, normalized.HEFlux)
            or isinstance(q, UpperLimit)
            and isinstance(q.quantity, normalized.HEFlux)
        ]

    @property
    def he_fluences(self) -> list[normalized.HEFluence]:
        """Return claims high-energy fluences."""
        return [q for q in self.quantities if isinstance(q, normalized.HEFluence)]

    @property
    def durations(self) -> list[normalized.T90 | normalized.T50]:
        """Return claims T90 and T50 durations."""
        return [q for q in self.quantities if isinstance(q, (normalized.T90, normalized.T50))]

    def classified(
        self, classification: SciClass, *, include_uncertain: bool = True, include_negated: bool = False
    ) -> Self:
        """Select this class and its subtypes. Negated classes match exactly.

        Args:
            classification: Scientific class to match.
            include_uncertain: Whether to match uncertain classifications.
            include_negated: Whether to match negated classifications.

        Returns:
            A view containing matching claims from the current selection.
        """

        def matches(proposition: claims.Proposition) -> bool:
            if not include_uncertain and proposition.qualifier != claims.Qualifier.ASSERTED:
                return False

            match proposition.statement:
                case claims.Classification(name=name):
                    return name == classification or is_classification_subtype(name, classification)
                case claims.Not(statement=claims.Classification(name=name)):
                    # this prevents `Not(SciClass.LONG_GRB)` from matching with
                    # `classified(SciClass.GRB, include_negated=true)`, the event
                    # could still be a short GRB, hence in the GRB superclass
                    return include_negated and name == classification
                case _:
                    return False

        return replace(self, view=[claim for claim in self.view if any(map(matches, claim.propositions))])

    def _select_subjects(self, identifiers: set[str]) -> Self:
        """Select claims in the current view by subject ID."""
        return replace(self, view=[claim for claim in self.view if claim.subject.id in identifiers])

    def subject(self, identifier: str) -> Self:
        """Select claims matching an ID or alias.

        Args:
            identifier: Subject ID or alias. Exact IDs take precedence over
                aliases in the full circular context.

        Returns:
            A view containing matching claims from the current selection.
        """
        matches = claims.resolve_subject_ids(self.context, identifier)
        return self._select_subjects(matches)

    def _navigate(self, destinations: set[str]) -> Self:
        """Retrieve complete destination claims from the original context."""
        return replace(self, view=[claim for claim in self.context if claim.subject.id in destinations])

    def related_by(
        self,
        kind: claims.RelationKind | str,
        *,
        include_uncertain: bool = True,
        include_negated: bool = False,
    ) -> Self:
        """Navigate one hop to subjects linked by the given relation kind.

        Host and counterpart queries return the subjects in those roles.
        Localization compatibility and other relations can be followed in
        either direction.

        Args:
            kind: Relation kind or its string value.
            include_uncertain: Whether to follow uncertain relations.
            include_negated: Whether to follow negated relations.

        Returns:
            A view containing destination claims from the full circular context.

        Raises:
            ValueError: `kind` is an unknown relation kind.
        """
        kind = claims.RelationKind(kind)
        roots = {claim.subject.id for claim in self.view}
        destinations = {
            edge.source
            for edge in claims.as_graph(self.context)
            if edge.target in roots
            and edge.kind == kind
            and edge.matches(include_uncertain=include_uncertain, include_negated=include_negated)
        }
        return self._navigate(destinations)

    def counterparts(self, *, include_uncertain: bool = True, include_negated: bool = False) -> Self:
        """Navigates to counterparts, optionally including negated and uncertain
        relations.

        Args:
            include_uncertain: Whether to follow uncertain relations.
            include_negated: Whether to follow negated relations.

        Returns:
            A view containing counterpart claims from the full circular context.
        """
        return self.related_by(
            claims.RelationKind.COUNTERPART,
            include_uncertain=include_uncertain,
            include_negated=include_negated,
        )

    def hosts(self, *, include_uncertain: bool = True, include_negated: bool = False) -> Self:
        """Navigates to hosts, optionally including negated and uncertain
        relations.

        Args:
            include_uncertain: Whether to follow uncertain relations.
            include_negated: Whether to follow negated relations.

        Returns:
            A view containing host claims from the full circular context.
        """
        return self.related_by(
            claims.RelationKind.HOST,
            include_uncertain=include_uncertain,
            include_negated=include_negated,
        )

    def localization_compatible(self, *, include_uncertain: bool = True, include_negated: bool = False) -> Self:
        """Follow localization compatibility one hop in either direction,
        optionally including negated and uncertain relations.

        Args:
            include_uncertain: Whether to follow uncertain relations.
            include_negated: Whether to follow negated relations.

        Returns:
            A view containing claims for localization-compatible subjects from
            the full circular context.
        """
        return self.related_by(
            claims.RelationKind.LOCALIZATION_COMPATIBLE,
            include_uncertain=include_uncertain,
            include_negated=include_negated,
        )


@dataclass
class Parser:
    """Parse circulars using configured stage attempts.

    Attributes:
        configuration: Connection and ordered settings for each stage.
            Defaults to the bundled configuration.
        api_key: API key for all model calls. If omitted or blank, read the
            key from `LLM_API_KEY`.

    Raises:
        config.MissingAPIKeyError: No API key is available.
    """

    configuration: Configuration = field(default_factory=Configuration.default)
    api_key: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.api_key is None or not self.api_key.strip():
            self.api_key = get_api_key()

    def _annotate_lines(
        self,
        circular: Circular,
        on_call: Callable[[Meta], None] | None = None,
    ) -> list[AnnotatedLine]:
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
            "responses": partial(annotate_lines_responses, circular),
            "decisions": partial(annotate_lines_decisions, circular),
        }
        return _run(
            operations,
            self.configuration.lines,
            on_call,
            configuration=self.configuration,
            api_key=self.api_key,
        )

    def _extract_quantities(
        self,
        circular: Circular,
        *,
        segments: list[Segment] | None = None,
        on_call: Callable[[Meta], None] | None = None,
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
            lines = self._annotate_lines(circular, on_call)
            segments = segment_lines(circular.body, lines)
        operation = partial(
            extract_quantities,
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

    def _extract_claims(
        self,
        circular: Circular,
        *,
        segments: list[Segment] | None = None,
        quantities: list[reported.Quantity] | None = None,
        on_call: Callable[[Meta], None] | None = None,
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
            lines = self._annotate_lines(circular, on_call)
            segments = segment_lines(circular.body, lines)
        if quantities is None:
            quantities = self._extract_quantities(
                circular,
                segments=segments,
                on_call=on_call,
            )
        operation = partial(
            extract_claims,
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
        circular: Circular,
        *,
        on_call: Callable[[Meta], None] | None = None,
    ) -> Parsed:
        """Parse a circular into claims with normalized quantities.

        If a stage exhausts its configured retries, the last error propagates
        with earlier failures chained.

        Args:
            circular: Source circular.
            on_call: Optional callback that receives a summary after each model
                attempt. If it raises, parsing stops and the exception propagates.

        Returns:
            A `Parsed` view of the claims and their normalized quantities.

        Raises:
            ValueError: A required stage has no configured attempts, or a
                quantity has an invalid value or references an unknown segment.
            OverflowError: The publication timestamp is outside the range of
                `datetime`.
            llm.ModelOutputError: A model response cannot be used.
            openai.APIError: A model API request fails.
            segmenter.SegmenterError: Annotations differ from the circular body
                or sentence spans are invalid.
        """
        if self.configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        if self.configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        lines = self._annotate_lines(circular, on_call)
        segments = segment_lines(circular.body, lines)
        extracted = self._extract_claims(
            circular,
            segments=segments,
            on_call=on_call,
        )
        return Parsed(
            normalized.normalize_claims(extracted, reference_year=circular.date.year, segments=segments,),
            version=__version__,
            version_parser=__version_parser__,
        )
