"""Parser pipeline and typed circular interface."""

from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from datetime import datetime
from datetime import UTC
from functools import partial
from typing import Annotated, Callable, Self
from uuid import uuid4

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import StrictInt
from pydantic import UUID4

from . import claims
from . import normalized
from . import reported
from ._repr import Pretty
from ._repr import view_rich_repr
from ._version import __version__
from ._version import __version_parser__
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
from .llm import Stage
from .normalized import UpperLimit
from .segmenter import AnnotatedLine
from .segmenter import Segment
from .segmenter import segment_lines

type Claim = claims.Claim[normalized.Quantity]


# we disable `eq` as these are views, and equality is slippery here:
# should we compare what's actually in view? then completely different circulars
# may resolve as equal, and still reveal differences upon navigations.
# should we compare only the context? then two very different views of the same
# typed circular would resolve equality.
# should we compare the view and its context? maybe, but the user could be working with
# these and simultaneously be completely unaware of `context`, as we are actively
# choosing not to `repr` it to keep displays short.
# the curious user can, and should, still compare .selected or .context.
@dataclass(frozen=True, eq=False)
class View(Pretty):
    """An immutable view of claims parsed from a circular.

    Read quantities from the current selection or navigate to related subjects.
    Filtering by instrument can leave claims with only some of their quantities.
    Navigation retrieves complete destination claims from the original context.

    Attributes:
        selected: Claims in the current selection.
        context: Claims available for navigation.

    Examples:
        Extract all X-ray and gamma fluxes, if any, from a typed circular:
        ```python
        view.he_fluxes
        ```

        Get redshifts reported for host subjects:
        ```python
        view.hosts().redshifts
        ```

        Get magnitudes for counterparts to subjects classified as long GRBs:
        ```python
        from tgcn import SciClass

        view.classified(SciClass.LONG_GRB).counterparts().magnitudes
        ```
    """

    __rich_repr__ = view_rich_repr
    # IPython prefers the dataclass `__repr__` to an inherited hook, so restate it here.
    _repr_pretty_ = Pretty._repr_pretty_

    selected: tuple[Claim, ...]
    context: tuple[Claim, ...] = field(repr=False, kw_only=True)

    def __post_init__(self) -> None:
        """Check input to be a tuple and that each selected subject is present in the
        context."""
        if not isinstance(self.selected, tuple):
            raise TypeError("`selected` must be a tuple")
        if not isinstance(self.context, tuple):
            raise TypeError("`context` must be a tuple")

        visible_ids = {claim.subject.id for claim in self.selected}
        context_ids = {claim.subject.id for claim in self.context}
        missing = visible_ids - context_ids
        if missing:
            raise ValueError(f"Visible subject IDs missing from context: {', '.join(sorted(missing))}")

    def __bool__(self) -> bool:
        return bool(self.selected)

    @property
    def quantities(self) -> list[normalized.Quantity]:
        """Return all quantities in claims order."""
        return [quantity for claim in self.selected for quantity in claim.quantities]

    @property
    def instruments(self) -> list[Instrument]:
        """Return unique instruments in first-seen order, including limits."""
        return list(dict.fromkeys(instrument for q in self.quantities for instrument in q.instruments))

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

    def by(self, instrument: Instrument | str, *others: Instrument | str) -> Self:
        """Select measurements attributed to any of the given instruments.

        Args:
            instrument: An instrument or its string value.
            *others: Additional instruments or their string values.

        Returns:
            A view of claims with matching measurements. Each claim keeps its
            subject, propositions and only the matching measurements.

        Raises:
            ValueError: An instrument value is unknown.

        Examples:
            ```python
            view.by("SWIFT_XRT", "SWIFT_UVOT")  # Either instrument
            view.by("SWIFT_XRT").by("SWIFT_UVOT")  # Both on the same measurement
            ```
        """
        instruments = {Instrument(value) for value in (instrument, *others)}
        selected = []
        for claim in self.selected:
            quantities = tuple(q for q in claim.quantities if not instruments.isdisjoint(q.instruments))
            if quantities:
                selected.append(claim.model_copy(update={"quantities": quantities}))
        return replace(self, selected=tuple(selected))

    def classified(
        self,
        classification: SciClass | str,
        *others: SciClass | str,
        include_uncertain: bool = True,
        include_negated: bool = False,
    ) -> Self:
        """Select claims matching any requested class or its subtypes.

        Negated classifications match only explicitly requested classes.

        Args:
            classification: Scientific class or its string value.
            *others: Additional scientific classes or their string values.
            include_uncertain: Whether to match uncertain classifications.
            include_negated: Whether to match negated classifications.

        Returns:
            A view containing matching claims from the current selection.

        Raises:
            ValueError: A classification value is unknown.

        Examples:
            ```python
            view.classified("grb", "xray_transient")  # Either class
            view.classified("grb").classified("xray_transient")  # Both on one claim
            ```
        """
        classifications = {SciClass(value) for value in (classification, *others)}

        def matches(proposition: claims.Proposition) -> bool:
            if not include_uncertain and proposition.qualifier != claims.Qualifier.ASSERTED:
                return False

            match proposition.statement:
                case claims.Classification(name=name):
                    return name in classifications or any(is_classification_subtype(name, c) for c in classifications)
                case claims.Not(statement=claims.Classification(name=name)):
                    # Ruling out a long GRB still leaves a short GRB possible.
                    return include_negated and name in classifications
                case _:
                    return False

        return replace(self, selected=tuple(claim for claim in self.selected if any(map(matches, claim.propositions))))

    def _select_subjects(self, identifiers: set[str]) -> Self:
        """Select claims in the current view by subject ID."""
        return replace(self, selected=tuple(claim for claim in self.selected if claim.subject.id in identifiers))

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
        return replace(self, selected=tuple(claim for claim in self.context if claim.subject.id in destinations))

    def related_by(
        self,
        kind: claims.RelationKind | str,
        *,
        include_uncertain: bool = True,
        include_negated: bool = False,
    ) -> Self:
        """Navigate one hop to subjects linked by the given relation kind.

        Host and counterpart queries return the subjects in those roles.
        Localization compatibility can be followed in either direction.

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
        roots = {claim.subject.id for claim in self.selected}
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


class InfoCall(Pretty, BaseModel):
    """Safe for export metadata for one model call."""

    model_config = ConfigDict(frozen=True)

    stage: Stage
    """Parsing stage that made the call."""

    success: bool
    """Whether the response was parsed and processed successfully."""

    completed_at: AwareDatetime
    """A datetime ISO 8601, UTC timestamp for when the call completed."""

    model: str
    """Request settings used for the call."""


class Info(Pretty, BaseModel):
    """Provenance of a typed circular."""

    model_config = ConfigDict(frozen=True)

    id: UUID4
    """A unique identifier for the typed circular."""

    circularId: Annotated[StrictInt, Field(ge=0)]
    """GCN circular number."""

    circular_version: Annotated[StrictInt, Field(ge=0)] | None = None
    """GCN circular version."""

    eventId: str | None = None
    """GCN event ID, such as `GRB 260101A`, or `None` if the circular has none."""

    completed_at: AwareDatetime
    """A datetime ISO 8601 timestamp for when the parser completed."""

    version: str
    """Package version that produced the typed circular."""

    version_parser: str
    """Parser version that produced the typed circular."""

    calls: tuple[InfoCall, ...]
    """Model call records in attempt order, including failed attempts."""


class TypedCircular(Pretty, BaseModel):
    """Claims extracted from a circular, with info on parser and model calls.

    Provide methods for importing and exporting in JSON format, and to opt-in a view.

    Attributes:
        info: versions for software and parser, circular ID and a recap on model calls.
        claims: the claims parsed from the circular.
    """

    model_config = ConfigDict(extra="forbid")

    info: Info = Field(repr=False, kw_only=True)
    claims: tuple[Claim, ...]

    def to_json(self) -> str:
        """Serialize the typed circular to JSON.

        Returns:
            A JSON string containing the claims and their provenance.
        """
        return self.model_dump_json()

    @classmethod
    def from_json(cls, payload: str | bytes) -> Self:
        """Loads a typed circular from JSON.

        Args:
            payload: JSON produced by `to_json`, as text or bytes.

        Returns:
            A typed circular with the input claims and info.

        Raises:
            pydantic.ValidationError: The payload is invalid JSON or does not
                match the serialized claims schema.

        Examples:
            ```python
            from pathlib import Path
            from tgcn import TypedCircular

            circular = TypedCircular.from_json(Path("typed_circular.json").read_bytes())
            ```
        """
        return cls.model_validate_json(payload)

    def view(self) -> View:
        """Returns a view interface for exploring the typed circular's content.

        Returns:
            A `View` object.
        """
        return View(self.claims, context=self.claims)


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
    ) -> TypedCircular:
        """Parse a circular into claims with normalized quantities.

        If a stage exhausts its configured retries, the last error propagates
        with earlier failures chained.

        Args:
            circular: Source circular.
            on_call: Optional callback that receives a summary after each model
                attempt. When it raises, exceptions propagates.

        Returns:
            A typed circular with the normalized claims, circular identity,
            versions, and call history.

        Raises:
            ValueError: A required stage has no configured attempts, or a
                quantity has an invalid value or references an unknown segment.
            OverflowError: The publication timestamp is outside the range of
                `datetime`.
            llm.ModelOutputError: The model response is invalid.
            openai.APIError: A model API request fails.
            segmenter.SegmenterError: Annotations differ from the circular body
                or sentence spans are invalid.
        """
        if self.configuration.claims is None:
            raise ValueError("Claims extraction is not configured.")
        if self.configuration.quantities is None:
            raise ValueError("Quantity extraction is not configured.")
        calls: list[InfoCall] = []

        def record_call(meta: Meta) -> None:
            # `RequestSettings` and the parameter dict in it are mutable
            calls.append(
                InfoCall(
                    stage=meta.stage,
                    success=meta.success,
                    completed_at=meta.completed_at,
                    model=meta.settings.model,
                )
            )
            if on_call is not None:
                on_call(meta)

        lines = self._annotate_lines(circular, record_call)
        segments = segment_lines(circular.body, lines)
        extracted = self._extract_claims(
            circular,
            segments=segments,
            on_call=record_call,
        )
        normalized_claims = normalized.normalize_claims(
            extracted,
            reference_year=circular.datetime().year,
            segments=segments,
        )
        return TypedCircular(
            claims=normalized_claims,
            info=Info(
                id=uuid4(),
                circularId=circular.circularId,
                circular_version=circular.extras.get("version"),
                eventId=circular.eventId,
                completed_at=datetime.now(UTC),
                version=__version__,
                version_parser=__version_parser__,
                calls=tuple(calls),
            ),
        )
