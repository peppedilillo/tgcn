"""Scientific classifications of astrophysical events and sources."""

from enum import StrEnum

from ._repr import enum_repr


class SciClass(StrEnum):
    """Scientific classifications of events, sources and their origin."""

    __repr__ = enum_repr

    GRB = "grb"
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
    SN_IA = "supernova_type_ia"
    SN_IBC = "supernova_type_ibc"
    SN_II = "supernova_type_ii"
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


_SUBTYPES = {
    SciClass.GRB: (
        SciClass.SHORT_GRB,
        SciClass.LONG_GRB,
        SciClass.ULTRALONG_GRB,
        SciClass.TYPE_I_GRB,
        SciClass.TYPE_II_GRB,
    ),
    SciClass.LONG_GRB: (SciClass.ULTRALONG_GRB,),
    SciClass.SN: (SciClass.SN_IA, SciClass.SN_IBC, SciClass.SN_II),
    SciClass.NEUTRINO_EVENT: (SciClass.ASTROPHYSICAL_NEUTRINO,),
}


def is_classification_subtype(subtype: SciClass, classification: SciClass) -> bool:
    """Return whether `subtype` is a strict subtype of `classification`.

    Args:
        subtype: Classification to check.
        classification: Candidate broader classification.

    Returns:
        True if `subtype` is a subtype of `classification`.
        Equal classifications return False.
    """
    return subtype in _SUBTYPES.get(classification, ())
