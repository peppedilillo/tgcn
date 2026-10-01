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

# %%
from dataclasses import fields

# %%
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

LINE_KINDS = ["authoright", "table", "other"]


def repository_root() -> Path:
    """Return the nearest parent directory containing the project config."""
    for path in (Path.cwd().resolve(), *Path.cwd().resolve().parents):
        if (path / "pyproject.toml").is_file():
            return path
    raise RuntimeError("Could not find the repository root.")


ROOT = repository_root()
manifest_path = ROOT / "benchmarks/dataset/manifest.jsonl"
label_path = ROOT / "benchmarks/dataset/labels/quantities.jsonl"
predictions_path = ROOT / "benchmarks/dataset/predictions/quantities.gemini-3.8-flash.jsonl"


sep = lambda s: "\n" + "-" * (80 - len(s))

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
manifest_ids = {record["circularId"] for record in manifest}

labels = [record for record in read_jsonl(label_path) if record["circularId"] in manifest_ids]
assert not any([l["quantities"] is None for l in labels])
prediction_envelopes = read_jsonl(predictions_path)
predictions = [
    record.get("data", record)
    for record in prediction_envelopes
    if record.get("data", record)["circularId"] in manifest_ids
]

# %% [markdown]
# ## Meta summary

# %%
tokens = ["input", "output", "cached_input", "cached_output", "reasoning"]
calls = pd.DataFrame(
    [
        {
            "circularId": record.get("data", record)["circularId"],
            "model": call["settings"]["model"],
            "calls": 1,
            "failures": int(not call["success"]),
            "elapsed_seconds": call["elapsed_seconds"],
            **{token: (call.get("usage") or {}).get(token) for token in tokens},
        }
        for record in prediction_envelopes
        if record.get("data", record)["circularId"] in manifest_ids
        for call in record.get("meta") or []
    ],
    columns=["circularId", "model", "calls", "failures", "elapsed_seconds", *tokens],
)
# Unknown counts stay missing, including currently unreported cached output.
meta_summary = calls.groupby("model")[["calls", "failures", "elapsed_seconds", *tokens]].sum(min_count=1)
print(f"{sep(_s:='COST SUMMARY')}{_s}")
print(
    meta_summary.rename(
        columns={
            "calls": "Calls",
            "failures": "Fail",
            "elapsed_seconds": "Sec",
            "input": "In",
            "output": "Out",
            "cached_input": "C.In",
            "cached_output": "C.Out",
            "reasoning": "Reason",
        }
    ).to_string(formatters={"Sec": "{:.2f}".format}, na_rep="—", line_width=80)
)


# %% [markdown]
# ## Excluding failed predictions from evaluation

# %%
print(f"{sep(_s:='FILTERING')}{_s}")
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

from gcn_circular_tools.benchmarks import central_value
from gcn_circular_tools.benchmarks import match_quantities
from gcn_circular_tools.benchmarks import Quantity
from gcn_circular_parser import normalized
from gcn_circular_parser import reported


def normalize(qr: reported.Quantity):
    """Normalizes a reported quantities with reference year fixed to 2026.
    Returns None for still unsupported reported quantities."""
    try:
        return normalized.normalize(qr, reference_year=2026)
    except NotImplementedError:
        return None


adapter = TypeAdapter(reported.Quantity)
quantities = []
for source, records in (("label", labels), ("prediction", predictions)):
    for record in records:
        for raw in record["quantities"]:
            parsed = adapter.validate_python(raw)
            quantities.append(
                Quantity(
                    id=len(quantities),
                    source=source,
                    circular_id=record["circularId"],
                    type=parsed.type,
                    normalized=normalize(parsed),
                )
            )

print(f"Total quantities: {len(quantities)}.")
_l = len(quantities)
quantities = [q for q in quantities if q.normalized is not None]
print(f"Quantities with unsupported types: {_l - len(quantities)}.")
quantity_df = pd.DataFrame(quantities, columns=Quantity._fields)
quantity_df


# %% [markdown]
# ## Matching


# %%
matches = match_quantities(quantities).pairs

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
matches_df["ambiguous"] = matches_df.ambiguous.astype(bool)
matches_df

# %%
matches_df[matches_df["ambiguous"] == True]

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


exact_stats = match_statistics(quantity_df, matches_df.loc[matches_df.match_rule == "full"])
match_stats = match_statistics(quantity_df, matches_df)

for title, stats in (("EXACT MATCHES", exact_stats), ("CV MATCHES", match_stats)):
    print(f"{sep(title)}{title}:")
    print(stats.to_string(formatters={column: "{:.1%}".format for column in ("precision", "recall", "F1")}, na_rep="—"))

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
attribute_stats = attribute_matches.groupby(["type", "attribute"]).matched.agg(compared="size", matched="sum")
attribute_stats["different"] = attribute_stats.compared - attribute_stats.matched
attribute_stats["agreement"] = attribute_stats.matched / attribute_stats.compared

print(f"{sep(_s:='SEMANTIC MATCHES')}{_s}:")
print(f"Ambiguous pairs excluded: {matches_df.ambiguous.sum()}")
print(attribute_stats.to_string(formatters={"agreement": "{:.1%}".format}))

# %%
