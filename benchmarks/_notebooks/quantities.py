# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.5
#   kernelspec:
#     display_name: Python 3 (ipykernel)
#     language: python
#     name: python3
# ---

from collections import Counter
from collections import defaultdict
from dataclasses import fields

# %%
import json
from pathlib import Path
from typing import NamedTuple

import matplotlib.pyplot as plt
import pandas as pd

SHOW_VALID = False
LINE_KINDS = ["authoright", "table", "other"]


def repository_root() -> Path:
    """Return the nearest parent directory containing the project config."""
    for path in (Path.cwd().resolve(), *Path.cwd().resolve().parents):
        if (path / "pyproject.toml").is_file():
            return path
    raise RuntimeError("Could not find the repository root.")


ROOT = repository_root()
manifest_path = ROOT / "benchmarks/manifest.jsonl"
label_path = ROOT / "benchmarks/labels/quantities.astra.9b2ccf5b.jsonl"
predictions_path = ROOT / "benchmarks/predictions/quantities.jsonl"


sep = lambda s: "\n" + "-" * (80 - len(s))

datasets = ("devel", "valid") if SHOW_VALID else ("devel",)

# %% [markdown]
# # Quantities extraction evaluation
#
# ## Loading data

# %%
print(f"{sep(_s:='INPUT SUMMARY')}{_s}:")
for name, path in {"manifest": manifest_path, "labels": label_path, "predictions": predictions_path}.items():
    print(f"{name:12} {path.relative_to(ROOT)}")
print()


# %% [markdown]
# ## Filtering


# %%
def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


manifest = read_jsonl(manifest_path)
dataset_by_circular = {record["circularId"]: "devel" if record["is_devel"] else "valid" for record in manifest}

labels = read_jsonl(label_path)
assert not any([l["quantities"] is None for l in labels])
predictions = read_jsonl(predictions_path)
# these are the
predictions_missing_ids = [
    *map(
        lambda l: l["circularId"],
        filter(lambda l: l["quantities"] is None, [l for l in predictions]),
    )
]

print(f"Found {len(labels)} labels with non-null `quantities`.")
print(f"Found {len(predictions)} predictions.")
print(f"Drop predictions with invalid quantities:\n * {'\n * '.join(map(str, predictions_missing_ids))}")
predictions = [*filter(lambda l: l["circularId"] not in predictions_missing_ids, predictions)]

# %%
from pydantic import TypeAdapter

from gcn_circular_parser import normalized
from gcn_circular_parser import reported


def normalize(qr: reported.Quantity):
    """Normalizes a reported quantities with reference year fixed to 2026.
    Returns None for still unsupported reported quantities."""
    try:
        return normalized.normalize(qr, reference_year=2026)
    except NotImplementedError:
        return None


class Quantity(NamedTuple):
    id: int
    source: str
    circular_id: int
    type: str
    normalized: normalized.Quantity | None


adapter = TypeAdapter(reported.Quantity)
quantities = []
for source, records in (("label", labels), ("prediction", predictions)):
    for record in records:
        for raw in record["quantities"]:
            quantities.append(
                Quantity(
                    id=len(quantities),
                    source=source,
                    circular_id=record["circularId"],
                    type=raw["type"],
                    normalized=normalize(adapter.validate_python(raw)),
                )
            )

print(f"Total quantities: {len(quantities)}.")
_l = len(quantities)
quantities = [q for q in quantities if q.normalized is not None]
print(f"Quantities with unsupported types: {_l - len(quantities)}.")
quantity_df = pd.DataFrame(quantities, columns=Quantity._fields)
quantity_df["dataset"] = [dataset_by_circular[q.circular_id] for q in quantities]
quantity_df


# %% [markdown]
# ## Matching


# %%
def central_value(quantity):
    """Return the exact central value, ignoring ancillary attributes."""
    match quantity:
        case normalized.UpperLimit(quantity=base):
            return central_value(base)
        case normalized.Flux(value=value, unit=unit):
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


def match_quantities(quantities: list[Quantity]) -> list[Match]:
    """Match full normalized quantities before falling back to central values."""
    groups = defaultdict(lambda: {"label": [], "prediction": []})
    for q in quantities:
        groups[q.circular_id, q.type][q.source].append(q)
    matches = []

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
        for label in remaining_labels:
            value = central_value(label.normalized)
            for i, prediction in enumerate(remaining_predictions):
                if value == central_value(prediction.normalized):
                    ambiguous = label_counts[value] > 1 or prediction_counts[value] > 1
                    matches.append(Match(label.id, prediction.id, "central", ambiguous))
                    remaining_predictions.pop(i)
                    break

    return matches


matches = match_quantities(quantities)

# %%
quantities_by_id = {q.id: q for q in quantities}
matches_df = pd.DataFrame(
    [
        {
            "circular_id": quantities_by_id[pair.label_id].circular_id,
            "type": quantities_by_id[pair.label_id].type,
            "label_id": pair.label_id,
            "prediction_id": pair.prediction_id,
            "label": quantities_by_id[pair.label_id].normalized,
            "prediction": quantities_by_id[pair.prediction_id].normalized,
            "match_rule": pair.match_rule,
            "ambiguous": pair.ambiguous,
        }
        for pair in matches
    ],
    columns=[
        "circular_id",
        "type",
        "label_id",
        "prediction_id",
        "label",
        "prediction",
        "match_rule",
        "ambiguous",
    ],
)
matches_df["dataset"] = matches_df.circular_id.map(dataset_by_circular)
matches_df["ambiguous"] = matches_df.ambiguous.astype(bool)
matches_df

# %% [markdown]
# Equality between normalized values takes priority over central-value equality.
# Identical duplicates are interchangeable for attribute comparisons.
# After removing full matches, a fallback pair is ambiguous if its central
# value repeats on either remaining side within the circular and quantity type.
# These pairs count toward central recovery but not attribute statistics.

# %% [markdown]
# ## Matches stats


# %%
def match_statistics(quantity_df, pairs):
    """Summarize recovery by quantity type, including an overall total."""
    stats = (
        quantity_df.groupby(["type", "source"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=["label", "prediction"], fill_value=0)
        .rename(columns={"label": "labels", "prediction": "predictions"})
    )
    stats.columns.name = None
    stats["matched"] = pairs.groupby("type").size().reindex(stats.index, fill_value=0)
    stats.loc["total"] = stats.sum()
    stats["precision"] = stats.matched / stats.predictions.replace(0, float("nan"))
    stats["recall"] = stats.matched / stats.labels.replace(0, float("nan"))
    stats["F1"] = 2 * stats.matched / (stats.labels + stats.predictions).replace(0, float("nan"))
    return stats


exact_stats = {}
match_stats = {}
for dataset in datasets:
    dataset_quantities = quantity_df.loc[quantity_df.dataset == dataset]
    dataset_matches = matches_df.loc[matches_df.dataset == dataset]
    exact_stats[dataset] = match_statistics(
        dataset_quantities,
        dataset_matches.loc[dataset_matches.match_rule == "full"],
    )
    match_stats[dataset] = match_statistics(dataset_quantities, dataset_matches)

for title, tables in (("EXACT MATCHES", exact_stats), ("CV MATCHES", match_stats)):
    print(f"{sep(title)}{title}:")
    for dataset, stats in tables.items():
        print(f"\n{dataset}:")
        print(
            stats.to_string(
                formatters={column: "{:.1%}".format for column in ("precision", "recall", "F1")}, na_rep="—"
            )
        )

# %% [markdown]
# ## Non-central attribute agreement
#
# Compare attributes only within central-value matches. Both-absent attributes
# are omitted; one-sided omissions count as disagreements. Instruments are
# unordered sets, and other attributes use exact equality. Geometry comparison
# excludes the position, vertices, or annulus radii already used for matching.
# Ambiguous fallback pairs are excluded here, but still count toward
# central-value recovery above. Full matches participate in these statistics;
# their attributes also determined their pairing.


# %%
def noncentral_values(quantity):
    """Return non-central attributes for comparison within matched pairs."""
    upper_limit = isinstance(quantity, normalized.UpperLimit)
    base = quantity.quantity if upper_limit else quantity
    values = {f.name: getattr(base, f.name) for f in fields(base) if f.name not in {"value", "unit"}}
    values["instruments"] = frozenset(base.instruments) or None
    if isinstance(base, (normalized.Magnitude, normalized.Flux)):
        values["upper_limit"] = upper_limit
    if isinstance(base, normalized.Localization):
        geometry = base.geometry
        central = {"position", "vertices", "inner_radius", "outer_radius"}
        if isinstance(geometry, normalized.Annulus):
            central.add("center")
        values["geometry"] = type(geometry), tuple(
            (f.name, getattr(geometry, f.name)) for f in fields(geometry) if f.name not in central
        )
    return values


attribute_rows = []
for pair in matches_df.loc[~matches_df.ambiguous].itertuples(index=False):
    label, prediction = noncentral_values(pair.label), noncentral_values(pair.prediction)
    for attribute in sorted(label.keys() | prediction.keys()):
        lv, pv = label.get(attribute), prediction.get(attribute)
        if lv is not None or pv is not None:
            attribute_rows.append((pair.label_id, pair.prediction_id, pair.type, attribute, lv, pv, lv == pv))
attribute_matches = pd.DataFrame(
    attribute_rows,
    columns=[
        "label_id",
        "prediction_id",
        "type",
        "attribute",
        "label",
        "prediction",
        "matched",
    ],
)
attribute_matches["dataset"] = attribute_matches.label_id.map(quantity_df.set_index("id").dataset)
attribute_stats = {}

print(f"{sep(_s:='SEMANTIC MATCHES')}{_s}:")
for dataset in datasets:
    dataset_attributes = attribute_matches.loc[attribute_matches.dataset == dataset]
    stats = dataset_attributes.groupby(["type", "attribute"]).matched.agg(compared="size", matched="sum")
    stats["different"] = stats.compared - stats.matched
    stats["agreement"] = stats.matched / stats.compared
    attribute_stats[dataset] = stats
    ambiguous_count = matches_df.loc[matches_df.dataset == dataset, "ambiguous"].sum()
    print(f"\n{dataset}:")
    print(f"Ambiguous pairs excluded: {ambiguous_count}")
    print(stats.to_string(formatters={"agreement": "{:.1%}".format}))

# %%
