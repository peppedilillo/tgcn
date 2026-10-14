"""Shared benchmark evaluation code."""

from collections import Counter
from collections import defaultdict
from typing import NamedTuple

from gcn_circular_parser import normalized


class Quantity(NamedTuple):
    id: int
    source: str
    circular_id: int
    type: str
    normalized: normalized.Quantity | None


def central_value(quantity):
    """Return the exact central value, ignoring ancillary attributes."""
    match quantity:
        case normalized.UpperLimit(quantity=base):
            return central_value(base)
        case normalized.HEFlux(value=value, unit=unit) | normalized.RadioFlux(value=value, unit=unit):
            return type(quantity), value, unit
        case normalized.Localization(geometry=normalized.Polygon(vertices=points)):
            vertices = tuple((point.ra, point.dec) for point in points)
            cycles = [order[i:] + order[:i] for order in (vertices, vertices[::-1]) for i in range(len(order))]
            return "polygon", min(cycles)
        case normalized.Localization(
            geometry=normalized.Annulus(
                center=center,
                inner_radius=inner_radius,
                outer_radius=outer_radius,
            )
        ):
            return "annulus", center, inner_radius, outer_radius
        case normalized.Localization(geometry=geometry):
            return "position", geometry.position
        case _:
            return type(quantity), quantity.value, None


class Match(NamedTuple):
    label_id: int
    prediction_id: int
    match_rule: str
    ambiguous: bool


class CandidateGroup(NamedTuple):
    label_ids: list[int]
    prediction_ids: list[int]


class MatchResult(NamedTuple):
    pairs: list[Match]
    ambiguous_groups: list[CandidateGroup]


def match_quantities(quantities: list[Quantity]) -> MatchResult:
    """Match full normalized quantities before falling back to central values."""
    groups = defaultdict(lambda: {"label": [], "prediction": []})
    for q in quantities:
        groups[q.circular_id, q.type][q.source].append(q)
    matches = []
    ambiguous_groups = []

    for group in groups.values():
        remaining_labels = []
        remaining_predictions = list(group["prediction"])
        for label in group["label"]:
            for i, prediction in enumerate(remaining_predictions):
                if label.normalized == prediction.normalized:
                    matches.append(Match(label.id, prediction.id, "full", False))
                    remaining_predictions.pop(i)
                    break
            else:
                remaining_labels.append(label)

        label_counts = Counter(central_value(q.normalized) for q in remaining_labels)
        prediction_counts = Counter(central_value(q.normalized) for q in remaining_predictions)
        candidates = defaultdict(lambda: {"label": [], "prediction": []})
        for source, remaining in (("label", remaining_labels), ("prediction", remaining_predictions)):
            for quantity in remaining:
                candidates[central_value(quantity.normalized)][source].append(quantity.id)
        ambiguous_groups.extend(
            CandidateGroup(group["label"], group["prediction"])
            for group in candidates.values()
            if group["label"] and group["prediction"] and (len(group["label"]) > 1 or len(group["prediction"]) > 1)
        )
        for label in remaining_labels:
            value = central_value(label.normalized)
            for i, prediction in enumerate(remaining_predictions):
                if value == central_value(prediction.normalized):
                    ambiguous = label_counts[value] > 1 or prediction_counts[value] > 1
                    matches.append(Match(label.id, prediction.id, "central", ambiguous))
                    remaining_predictions.pop(i)
                    break

    return MatchResult(matches, ambiguous_groups)
