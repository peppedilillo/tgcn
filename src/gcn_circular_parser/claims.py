"""Classification and relations between astrophysical subjects."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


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
    GRAVITATIONAL_WAVE_EVENT = "gravitational_wave_event"
    SN = "supernova"
    TDE = "tidal_disruption_event"
    LFBOT = "luminous_fast_blue_optical_transient"
    SSO = "solar_system_object"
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


class RelationKind(StrEnum):
    """The relationship between two astrophysical subjects."""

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


type Proposition = Class | Relation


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
        Proposition | Not,
        Field(
            description="The classification, relation, or negation concerning the subject.",
        ),
    ]
    qualifier: Annotated[
        Qualifier,
        Field(description="Whether the source asserts the proposition or presents it as uncertain."),
    ] = Qualifier.ASSERTED


class Claim[T](_Model):
    """Measurements, aliases, citations and assertions about one astrophysical subject."""

    # Normalized times contain native tzinfo objects.
    model_config = ConfigDict(arbitrary_types_allowed=True)

    subject: Annotated[str, Field(description="A reference string identifying this claim's subject.")]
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
    citations: list[Annotated[StrictInt, Field(gt=0)]] = Field(
        default_factory=list,
        description=("GCN Circular IDs cited in the current text as reporting or " "discussing this subject."),
    )
