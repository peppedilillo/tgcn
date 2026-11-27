# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: Python 3 (ipykernel)
#     language: python
#     name: python3
# ---

# %%
from collections import defaultdict
# %%
import json
from pathlib import Path
from typing import NamedTuple

import pandas as pd


def repository_root() -> Path:
    """Return the nearest parent directory containing the project config."""
    for path in (Path.cwd().resolve(), *Path.cwd().resolve().parents):
        if (path / "pyproject.toml").is_file():
            return path
    raise RuntimeError("Could not find the repository root.")


ROOT = repository_root()
manifest_path = ROOT / "benchmarks/dataset/manifest.jsonl"
label_path = ROOT / "benchmarks/dataset/labels/quantities.jsonl"
predictions_path = ROOT / "benchmarks/dataset/predictions/quantities.gpt-6.2-sol.jsonl"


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
    return [json.loads(line) for line in path.read_text().split("\n") if line]


manifest = read_jsonl(manifest_path)
manifest_ids = {record["circularId"] for record in manifest}

label_records = [record["data"] for record in read_jsonl(label_path)]
labels = [record for record in label_records if record["circularId"] in manifest_ids]
assert not any([l["quantities"] is None for l in labels])
prediction_envelopes = read_jsonl(predictions_path)
predictions = [record["data"] for record in prediction_envelopes if record["data"]["circularId"] in manifest_ids]

# %% [markdown]
# ## Meta summary

# %%
tokens = ["input", "output", "cached_input", "cache_writes", "reasoning"]
calls = pd.DataFrame(
    [
        {
            "circularId": record["data"]["circularId"],
            "model": call["settings"]["model"],
            "calls": 1,
            "failures": int(not call["success"]),
            "elapsed_seconds": call["elapsed_seconds"],
            **{token: (call["usage"] or {}).get(token) for token in tokens},
        }
        for record in prediction_envelopes
        if record["data"]["circularId"] in manifest_ids
        for call in record["meta"]
    ],
    columns=["circularId", "model", "calls", "failures", "elapsed_seconds", *tokens],
)
# Unknown token counts stay missing in the summary.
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
            "cache_writes": "C.Write",
            "reasoning": "Reason",
        }
    ).to_string(formatters={"Sec": "{:.2f}".format}, na_rep="—", line_width=80)
)


# %% [markdown]
# Failed predictions contribute no quantities, but their labels remain and count as misses.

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

from gcn_circular_parser import normalized
from gcn_circular_parser import reported


class Quantity(NamedTuple):
    id: int
    source: str
    circular_id: int
    type: str
    normalized: normalized.Quantity | None


def normalize(qr: reported.Quantity):
    """Normalize with reference year 2026, returning None for unsupported types."""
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
def match_quantities(quantities: list[Quantity]) -> list[tuple[int, int]]:
    """Pair equal normalized quantities once within each circular and type."""
    groups = defaultdict(lambda: {"label": [], "prediction": []})
    for quantity in quantities:
        groups[quantity.circular_id, quantity.type][quantity.source].append(quantity)
    matches = []
    for group in groups.values():
        remaining = list(group["prediction"])
        for label in group["label"]:
            for i, prediction in enumerate(remaining):
                if label.normalized == prediction.normalized:
                    matches.append((label.id, prediction.id))
                    remaining.pop(i)
                    break
    return matches


matches = match_quantities(quantities)

# %%
quantities_by_id = {q.id: q for q in quantities}
matches_df = pd.DataFrame(
    [
        {
            "circular_id": quantities_by_id[label_id].circular_id,
            "type": quantities_by_id[label_id].type,
            "label_id": label_id,
            "prediction_id": prediction_id,
            "label": quantities_by_id[label_id].normalized,
            "prediction": quantities_by_id[prediction_id].normalized,
        }
        for label_id, prediction_id in matches
    ],
    columns=[
        "circular_id",
        "type",
        "label_id",
        "prediction_id",
        "label",
        "prediction",
    ],
)
matches_df

# %% [markdown]
# Matches require equality of the full normalized quantity, including attributes.
# Each prediction can match at most one label in the same circular and quantity type.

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


exact_stats = match_statistics(quantity_df, matches_df)
print(f"{sep(_s:='EXACT MATCHES')}{_s}:")
print(
    exact_stats.to_string(formatters={column: "{:.1%}".format for column in ("precision", "recall", "F1")}, na_rep="—")
)

# %%
