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
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

LINE_KINDS = ["authors", "table", "other"]


def repository_root() -> Path:
    """Return the nearest parent directory containing the project config."""
    for path in (Path.cwd().resolve(), *Path.cwd().resolve().parents):
        if (path / "pyproject.toml").is_file():
            return path
    raise RuntimeError("Could not find the repository root.")


ROOT = repository_root()
manifest_path = ROOT / "benchmarks/dataset/manifest.jsonl"
label_path = ROOT / "benchmarks/dataset/labels/lines.jsonl"
predictions_path = ROOT / "benchmarks/dataset/predictions/lines.gpt-6-luna.jsonl"


sep = lambda s: "\n" + "-" * (80 - len(s))

# %% [markdown]
# # Line annotation evaluation
# ## Input summary

# %%
paths = {"manifest": manifest_path, "labels": label_path, "predictions": predictions_path}
print(f"{sep(_s:='INPUT SUMMARY')}{_s}:")
for name, path in paths.items():
    print(f"{name:12} {path.relative_to(ROOT)}")
print()

# %% [markdown]
# ## Loading data


# %%
def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def lines_frame(records: pd.DataFrame) -> pd.DataFrame:
    """Flatten successful circular line labels into a data frame."""
    rows = [
        {"circularId": record.circularId, **line}
        for record in records.itertuples(index=False)
        for line in record.lines or []
    ]
    frame = pd.DataFrame(rows, columns=["circularId", "id", "value", "kind"])
    return frame


manifest = pd.DataFrame(read_jsonl(manifest_path))
manifest_ids = set(manifest["circularId"])
label_records = pd.DataFrame(read_jsonl(label_path))
prediction_envelopes = read_jsonl(predictions_path)
prediction_records = pd.DataFrame([record.get("data", record) for record in prediction_envelopes])
label = lines_frame(label_records)
prediction = lines_frame(prediction_records)

# %% jupyter={"outputs_hidden": true}
prediction_envelopes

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
# ## Filtering summary

# %%
print(f"{sep(_s:='FILTERING')}{_s}")
print("\nLOADED LINES:")
for name, records, lines in [("labels", label_records, label), ("predictions", prediction_records, prediction)]:
    kinds = ", ".join(f"{kind}={count:,}" for kind, count in lines["kind"].value_counts().items())
    print(f"{name:12} {len(records):,} circulars, {len(lines):,} lines ({kinds})")

print("\nMISSING FROM MANIFEST:")
for name, records in [("gold", label_records), ("predictions", prediction_records)]:
    print(f"{name:12} {len(manifest_ids - set(records['circularId'])):,} circulars")

# %% [markdown]
# We now merge labels and predictions into a single dataframe.

# %%
circulars = label.merge(manifest, on="circularId").merge(
    prediction.drop(columns=["value"]), on=("circularId", "id"), suffixes=("_label", "_predictions")
)
circulars = circulars[
    [
        "circularId",
        "eventId",
        "value",
        "kind_label",
        "kind_predictions",
    ]
]
circulars


# %% [markdown]
# ## Confusion matrix

# %%
from sklearn.metrics import confusion_matrix

cm = confusion_matrix(circulars["kind_label"], circulars["kind_predictions"], labels=LINE_KINDS)
confusion = pd.DataFrame(cm, index=LINE_KINDS, columns=LINE_KINDS)
confusion.index.name = "gold"
confusion.columns.name = "predicted"
print(f"{sep(_s:='CONFUSION MATRIX')}{_s}:")
print(confusion.to_string())

# %% [markdown]
# ## Precision, recall, F1

# %%
from sklearn.metrics import f1_score
from sklearn.metrics import precision_score
from sklearn.metrics import recall_score

print(f"{sep(_s:='SCORE RECAP')}{_s}:")
for mode in ("macro", "micro", "weighted"):
    y_true, y_pred = circulars["kind_label"], circulars["kind_predictions"]
    precision = precision_score(y_true, y_pred, average=mode)
    recall = recall_score(y_true, y_pred, average=mode)
    f1 = f1_score(y_true, y_pred, average=mode)

    print(f"{mode} precision: {100 * precision:.2f}%")
    print(f"{mode} recall:    {100 * recall:.2f}%")
    print(f"{mode} f1:        {100 * f1:.2f}%\n")

# %%
