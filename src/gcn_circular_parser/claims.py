"""Classification and relations between astrophysical subjects."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class SciClass(StrEnum):
    """Scientific classifications of events, sources and their origin."""

    SHORT_GRB = "short_grb"
    LONG_GRB = "long_grb"
    ULTRALONG_GRB = "ultralong_grb"
    TYPE_I_GRB = "type_i_grb"
    TYPE_II_GRB = "type_ii_grb"
    XRAY_TRANSIENT = "xray_transient"
    ORPHAN_AFTERGLOW = "orphan_afterglow"
    NEUTRINO_EVENT = "neutrino_event"
    ASTROPHYSICAL_NEUTRINO = "astrophysical_neutrino"
    SN = "supernova"
    TDE = "tidal_disruption_event"
    LFBOT = "luminous_fast_blue_optical_transient"
    STAR = "star"
    CV = "cataclysmic_variables"
    GALAXY = "galaxy"
    AGN = "active_galactic_nucleus"
    MAGNETAR = "magnetar"
    GAMMA_RAY_SOURCE = "gamma_ray_source"
    RADIO_SOURCE = "radio_source"
    SOLAR_FLARE = "solar_flare"
    STELLAR_FLARE = "stellar_flare"
    PARTICLE = "particle"
    SPURIOUS = "spurious"


class Qualifier(StrEnum):
    """Whether a proposition in the source text is asserted or uncertain."""

    ASSERTED = "asserted"
    UNCERTAIN = "uncertain"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Class(_Model):
    """A scientific classification attributed to the claim's subject."""

    kind: Literal["class"] = "class"
    name: Annotated[
        SciClass,
        Field(description="The scientific class attributed to the subject."),
    ]


class Relation(_Model):
    """An unspecified directed relation, from the claim's subject to another subject."""

    kind: Literal["attributed"] = "attributed"
    to: Annotated[
        str,
        Field(description="Reference to the subject at the other end of the relation."),
    ]


class Counterpart(Relation):
    """The claim's subject is a counterpart of the referenced event or source."""

    kind: Literal["counterpart"] = "counterpart"


class Host(Relation):
    """The claim's subject hosts the referenced event or source."""

    kind: Literal["host"] = "host"


class LocalizationCompatible(Relation):
    """The subject's position is compatible with the reference localization.

    This is a positional relation and carries no claim of physical association.
    """

    kind: Literal["localization_compatible"] = "localization_compatible"


class CommonOrigin(_Model):
    """The claim's subject is a proposed common origin of the listed subjects."""

    kind: Literal["common_origin"] = "common_origin"
    of_: Annotated[
        list[str],
        Field(description="References to the events or sources sharing this origin."),
    ]


# fmt: off
type Proposition = (
    Class
    | Relation
    | Counterpart
    | Host
    | LocalizationCompatible
    | CommonOrigin
)
# fmt: on


class Not(_Model):
    """Negation of a classification or relation concerning the claim's subject.

    Negation expresses rejection, rather than an absence of evidence.
    """

    kind: Literal["not"] = "not"
    proposition: Annotated[
        Proposition,
        Field(description="The classification or relation being negated."),
    ]


class Assertion(_Model):
    """A proposition with the degree of certainty expressed in the source.

    The qualifier applies to the whole proposition, including any negation.
    An uncertain negation expresses tentative rejection.
    """

    proposition: Annotated[
        Class | Relation | Counterpart | Host | LocalizationCompatible | CommonOrigin | Not,
        Field(
            description="The classification, relation, or negation concerning the subject.",
        ),
    ]
    qualifier: Annotated[
        Qualifier,
        Field(description="Whether the source asserts the proposition or presents it as uncertain."),
    ] = Qualifier.ASSERTED


class Claim[T](_Model):
    """Measurements, aliases and assertions concerning one astrophysical subject."""

    # Normalized times contain native tzinfo objects.
    model_config = ConfigDict(arbitrary_types_allowed=True)

    of_: Annotated[str, Field(description="A reference string identifying this claim's subject.")]
    assertions: Annotated[list[Assertion], Field(description="A list of classification and relation statements.")]
    measures: Annotated[
        list[T],
        Field(
            description=(
                "Measurements or measurement references concerning this subject. "
                "Empty when the claim has no associated measurements."
            )
        ),
    ] = Field(default_factory=list)
    aliases: Annotated[
        list[str],
        Field(
            description=(
                "Names and identifiers used in the circular for this subject. " "Empty when the subject is unnamed."
            )
        ),
    ] = Field(default_factory=list)
