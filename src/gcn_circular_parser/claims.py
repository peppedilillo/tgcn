"""Classification and relations models for astrophysical events and sources."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import StrictInt

from ._repr import enum_repr
from ._repr import model_repr
from ._repr import model_rich_repr
from .classifications import SciClass


class Qualifier(StrEnum):
    """Whether a statement is asserted or uncertain."""

    __repr__ = enum_repr

    ASSERTED = "asserted"
    """The authors present the proposition as fact."""

    UNCERTAIN = "uncertain"
    """The authors express uncertainty to some degree (e.g., using words like "very 
    likely", "likely", "tentatively", "may be")."""


class _Model(BaseModel):
    __rich_repr__ = model_rich_repr
    __repr__ = model_repr
    __str__ = model_repr

    model_config = ConfigDict(extra="forbid", frozen=True, use_attribute_docstrings=True)


class Classification(_Model):
    """A statement classifying an astrophysical subject or event."""

    kind: Literal["class"] = "class"
    name: SciClass
    """The scientific class assigned to the subject."""


class RelationKind(StrEnum):
    """The relationship between two astrophysical subjects."""

    __repr__ = enum_repr

    COUNTERPART = "counterpart"
    """The subject is a counterpart to the target."""

    HOST = "host"
    """The subject is the host of the target."""

    LOCALIZATION_COMPATIBLE = "localization_compatible"
    """The subject's position is consistent with the target's localization."""

    OTHER = "other"
    """The subject is related to the target in a way not covered by the other cases."""


class Relation(_Model):
    """A directed relation from one subject to another."""

    kind: RelationKind
    """The type of the relation."""

    to: str
    """The relation target subject `id`."""


class Not(_Model):
    """Negates a statement about an astrophysical subject or event. A negation
    expresses rejection, rather than an absence of evidence."""

    kind: Literal["not"] = "not"
    statement: Classification | Relation
    """The classification or relation being negated."""


type Statement = Classification | Relation | Not
"""A positive or negative statement about what a subject is or how it relates to 
another."""


class Proposition(_Model):
    """A statement on an astrophysical subject or event, qualified by a degree of
    certainty."""

    statement: Statement
    """A classification, relation, or negation statement concerning a subject."""

    qualifier: Qualifier = Qualifier.ASSERTED
    """Whether the source asserts the statement or presents it as uncertain."""


class Subject(_Model):
    """An astrophysical source or event identified in a circular."""

    id: str
    """A unique identifier for the subject within the circular."""

    aliases: tuple[str, ...] = Field(default_factory=tuple)
    """Names and identifiers used in the circular for the subject. Empty when the 
    subject is unnamed."""

    citations: tuple[Annotated[StrictInt, Field(gt=0)], ...] = Field(default_factory=tuple)
    """GCN Circular IDs cited in the circular as reporting or discussing the subject."""

    @field_validator("citations")
    @classmethod
    def deduplicate_citations(cls, citations: tuple[int, ...]) -> tuple[int, ...]:
        """Remove duplicate citation IDs, preserving first-seen order."""
        return tuple(dict.fromkeys(citations))


class Claim[T](_Model):
    """Measurements, aliases, citations and propositions about one astrophysical
    subject."""

    # Normalized times contain native tzinfo objects.
    model_config = ConfigDict(arbitrary_types_allowed=True)

    subject: Subject
    """The subject this claim is about."""

    propositions: tuple[Proposition, ...]
    """Propositions about what the subject is or how it relates to other subjects."""

    quantities: tuple[T, ...] = Field(default_factory=tuple)
    """Measurements or measurement references for the subject."""


def resolve_subject_ids[T](claims: Sequence[Claim[T]], identifier: str) -> set[str]:
    """Resolve an ID or alias, preferring exact IDs over alias matches.

    Args:
        claims: Claims whose subjects are searched.
        identifier: Subject ID or alias to look up.

    Returns:
        A set containing the exact ID if present, or the IDs of all subjects
        with the alias. The set is empty if no subject matches.
    """
    subjects = [claim.subject for claim in claims]
    matches = {subject.id for subject in subjects if subject.id == identifier}
    if not matches:
        matches = {subject.id for subject in subjects if identifier in subject.aliases}
    return matches


class Edge(NamedTuple):
    """A directed link between subject IDs in one circular.

    Attributes:
        source: Subject ID at the start of the edge.
        target: Subject ID at the end of the edge.
        kind: The type of the relation.
        qualifier: Whether the relation is asserted or uncertain.
        negated: Whether the relation is negated.
    """

    source: str
    target: str
    kind: RelationKind
    qualifier: Qualifier
    negated: bool

    def matches(self, *, include_uncertain: bool, include_negated: bool) -> bool:
        """Return whether this edge passes the certainty and polarity filters.

        Args:
            include_uncertain: Whether to accept uncertain relations.
            include_negated: Whether to accept negated relations.

        Returns:
            True if both filters accept the edge.
        """
        return (include_uncertain or self.qualifier == Qualifier.ASSERTED) and (include_negated or not self.negated)


def as_graph[T](claims: Iterable[Claim[T]]) -> set[Edge]:
    """Return relation edges.

    We consider relations with kind `counterpart` or `host` to be
    one-directional. Relations with kind `other` and `localization_compatible`
    as bi-directional.

    Args:
        claims: Claims containing the relation propositions.

    Returns:
        A set of edges retaining each relation's qualifier and negation.
    """
    edges = set()
    for claim in claims:
        for proposition in claim.propositions:
            match proposition.statement:
                case Relation() as relation:
                    negated = False
                case Not(statement=Relation() as relation):
                    negated = True
                case _:
                    continue

            edge = Edge(claim.subject.id, relation.to, relation.kind, proposition.qualifier, negated)
            edges.add(edge)
            if edge.kind in (RelationKind.LOCALIZATION_COMPATIBLE, RelationKind.OTHER):
                edges.add(edge._replace(source=edge.target, target=edge.source))
    return edges


def connected_subject_ids(
    edges: Iterable[Edge], roots: set[str], *, include_uncertain: bool = True, include_negated: bool = True,
) -> set[str]:
    """Return IDs reachable from roots through relations in either direction.

    By default, uncertain and negated relations also connect subjects; set either
    option to False to exclude them.

    Args:
        edges: Relation edges to traverse.
        roots: Subject IDs to start from.
        include_uncertain: Whether to follow uncertain relations.
        include_negated: Whether to follow negated relations.

    Returns:
        A set of connected subject IDs. The roots themselves are included.
    """
    neighbors: defaultdict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if edge.matches(include_uncertain=include_uncertain, include_negated=include_negated):
            neighbors[edge.source].add(edge.target)
            neighbors[edge.target].add(edge.source)

    connected = set(roots)
    pending = list(roots)
    while pending:
        current = pending.pop()
        for neighbor in neighbors[current] - connected:
            connected.add(neighbor)
            pending.append(neighbor)
    return connected
