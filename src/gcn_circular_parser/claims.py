"""Classification and relations between astrophysical subjects."""

from collections.abc import Iterable, Iterator, Sequence
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import StrictInt

from ._repr import enum_repr
from ._repr import model_repr
from ._repr import model_rich_repr
from ._repr import model_str
from .classifications import SciClass


class Qualifier(StrEnum):
    """Whether a proposition in the source text is asserted or uncertain."""

    __repr__ = enum_repr

    ASSERTED = "asserted"
    UNCERTAIN = "uncertain"


class _Model(BaseModel):
    __rich_repr__ = model_rich_repr
    __repr__ = model_repr
    __str__ = model_str

    model_config = ConfigDict(extra="forbid", frozen=True)


class Class(_Model):
    """A scientific classification attributed to the claim's subject."""

    kind: Literal["class"] = "class"
    name: Annotated[
        SciClass,
        Field(description="The scientific class attributed to the subject."),
    ]


class RelationKind(StrEnum):
    """The relationship between two astrophysical subjects."""

    __repr__ = enum_repr

    COUNTERPART = "counterpart"
    HOST = "host"
    LOCALIZATION_COMPATIBLE = "localization_compatible"
    OTHER = "other"


class Relation(_Model):
    """A directed relation from the claim's subject to another subject."""

    kind: RelationKind
    to: Annotated[
        str,
        Field(description="Reference to the subject at the other end of the relation."),
    ]


class Not(_Model):
    """Negation of a classification or relation concerning the claim's subject.

    Negation expresses rejection, rather than an absence of evidence.
    """

    kind: Literal["not"] = "not"
    statement: Annotated[
        Class | Relation,
        Field(description="The classification or relation being negated."),
    ]


type Statement = Class | Relation | Not


class Proposition(_Model):
    """A statement with the degree of certainty expressed in the source.

    The qualifier applies to the whole statement, including any negation.
    An uncertain negation expresses tentative rejection.
    """

    statement: Annotated[
        Statement,
        Field(
            description="The classification, relation, or negation concerning the subject.",
        ),
    ]
    qualifier: Annotated[
        Qualifier,
        Field(description="Whether the source asserts the statement or presents it as uncertain."),
    ] = Qualifier.ASSERTED


class Subject(_Model):
    """An astrophysical subject identified within a circular."""

    id: Annotated[str, Field(description="An unique identifier for this subject within the circular.")]
    aliases: Annotated[
        tuple[str, ...],
        Field(
            description=(
                "Names and identifiers used in the circular for this subject. " "Empty when the subject is unnamed."
            )
        ),
    ] = Field(default_factory=tuple)

    citations: tuple[Annotated[StrictInt, Field(gt=0)], ...] = Field(
        default_factory=tuple,
        description=("GCN Circular IDs cited in the current text as reporting or " "discussing this subject."),
    )

    @field_validator("citations")
    @classmethod
    def deduplicate_citations(cls, citations: tuple[int, ...]) -> tuple[int, ...]:
        return tuple(dict.fromkeys(citations))


class Claim[T](_Model):
    """Measurements, aliases, citations and propositions about one astrophysical subject."""

    # Normalized times contain native tzinfo objects.
    model_config = ConfigDict(arbitrary_types_allowed=True)

    subject: Subject
    propositions: Annotated[
        tuple[Proposition, ...], Field(description="A list of classification and relation statements.")
    ]
    quantities: Annotated[
        tuple[T, ...],
        Field(
            description=(
                "Measurements or measurement references concerning this subject. "
                "Empty when the claim has no associated measurements."
            )
        ),
    ] = Field(default_factory=tuple)


def resolve_subject_ids[T](claims: Sequence[Claim[T]], identifier: str) -> set[str]:
    """Resolve an ID or alias, preferring exact IDs over alias matches."""
    subjects = [claim.subject for claim in claims]
    matches = {subject.id for subject in subjects if subject.id == identifier}
    if not matches:
        matches = {subject.id for subject in subjects if identifier in subject.aliases}
    return matches


def subject_references(proposition: Proposition) -> list[str]:
    """Return subject IDs referenced by a relation, including a negated one."""
    statement = proposition.statement
    if isinstance(statement, Not):
        statement = statement.statement
    if isinstance(statement, Relation):
        return [statement.to]
    return []


def relation_pairs[T](
    claims: Iterable[Claim[T]], *, include_uncertain: bool = True, include_negated: bool = True
) -> Iterator[tuple[str, str]]:
    """Yield permitted relations in both directions."""
    for claim in claims:
        for proposition in claim.propositions:
            if not include_uncertain and proposition.qualifier != Qualifier.ASSERTED:
                continue
            if not include_negated and isinstance(proposition.statement, Not):
                continue
            for target in subject_references(proposition):
                yield claim.subject.id, target
                yield target, claim.subject.id


def connected_subject_ids[T](
    claims: Sequence[Claim[T]], roots: set[str], *, include_uncertain: bool = True, include_negated: bool = True
) -> set[str]:
    """Return IDs reachable from roots through relations in either direction.

    The roots themselves are included. By default, uncertain and negated
    relations also connect subjects; set either option to False to exclude them.
    """
    neighbors = {claim.subject.id: set() for claim in claims}
    for source, target in relation_pairs(claims, include_uncertain=include_uncertain, include_negated=include_negated):
        neighbors.setdefault(source, set()).add(target)

    connected = set(roots)
    pending = list(roots)
    while pending:
        current = pending.pop()
        for neighbor in neighbors[current] - connected:
            connected.add(neighbor)
            pending.append(neighbor)
    return connected
