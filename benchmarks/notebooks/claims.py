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
label_path = ROOT / "benchmarks/dataset/labels/claims.jsonl"
predictions_path = ROOT / "benchmarks/dataset/predictions/claims.gpt-6-luna.jsonl"


sep = lambda s: "\n" + "-" * (80 - len(s))

# %% [markdown]
# # Propositions evaluation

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

# %%
print(f"{sep(_s:='FILTERING')}{_s}")
predictions_missing_ids = [
    *map(
        lambda l: l["circularId"],
        filter(lambda l: l["claims"] is None, [l for l in predictions]),
    )
]

print(f"Found {len(labels)} labels.")
print(f"Found {len(predictions)} predictions.")
print(f"Drop predictions with invalid claims:\n * {'\n * '.join(map(str, predictions_missing_ids))}")
predictions = [*filter(lambda l: l["circularId"] not in predictions_missing_ids, predictions)]

# %% [markdown]
# Let's build claims from the labels and the predictions

# %%
from tgcn.claims import Claim

claims_predictions: dict[int, Claim] = {
    p["circularId"]: tuple(
        [
            Claim(
                subject=c["subject"],
                quantities=c["quantities"],
                propositions=c["propositions"],
            )
            for c in p["claims"]
        ]
    )
    for p in predictions
}

claims_labels: dict[int, Claim] = {
    l["circularId"]: tuple(
        [
            Claim(
                subject=c["subject"],
                quantities=c["quantities"],
                propositions=c["propositions"],
            )
            for c in l["claims"]
        ]
    )
    for l in labels
}

# %%
from collections import Counter
from collections import defaultdict
from dataclasses import dataclass
from itertools import chain
from itertools import permutations
from itertools import product

from tgcn.claims import as_graph
from tgcn.claims import Edge
from tgcn.claims import Qualifier
from tgcn.claims import RelationKind


@dataclass(frozen=True)
class _ComparisonEdge:
    """A directed edge with the labels selected for comparison."""

    source: str
    target: str
    label: tuple[RelationKind | None, Qualifier | None, bool | None]


def isomorphic(
    g1: set[Edge],
    g2: set[Edge],
    *,
    qualified: bool = True,
    kind: bool = True,
    negated: bool = True,
) -> bool:
    """Check whether two relation graphs match after renaming subject IDs.

    Args:
        g1: Relation edges from the first graph.
        g2: Relation edges from the second graph.
        qualified: Compare certainty qualifiers when true.
        kind: Compare relation kinds when true.
        negated: Compare negation when true.

    Returns:
        Whether a subject ID mapping preserves direction and the fields
        selected for comparison.
    """

    def project(edges: set[Edge]) -> set[_ComparisonEdge]:
        """Collapse edges that differ only in ignored fields."""
        return {
            _ComparisonEdge(
                edge.source,
                edge.target,
                (
                    edge.kind if kind else None,
                    edge.qualifier if qualified else None,
                    edge.negated if negated else None,
                ),
            )
            for edge in edges
        }

    left, right = project(g1), project(g2)
    if len(left) != len(right):
        return False

    s1s = {e.source for e in left} | {e.target for e in left}
    s2s = {e.source for e in right} | {e.target for e in right}
    if len(s1s) != len(s2s):
        # different vertex count
        return False

    in1, out1 = Counter(e.target for e in left), Counter(e.source for e in left)
    in2, out2 = Counter(e.target for e in right), Counter(e.source for e in right)

    deg1 = sorted((in1[v], out1[v]) for v in s1s)
    deg2 = sorted((in2[v], out2[v]) for v in s2s)
    if deg1 != deg2:
        # different (in-degree, out-degree) sequences
        return False

    groups1 = defaultdict(list)
    groups2 = defaultdict(list)
    for vertex in s1s:
        groups1[in1[vertex], out1[vertex]].append(vertex)
    for vertex in s2s:
        groups2[in2[vertex], out2[vertex]].append(vertex)

    # factorial. it's ok for our very small graphs
    vertices = list(chain.from_iterable(groups1.values()))
    assignments = product(*(permutations(groups2[degree]) for degree in groups1))
    for assignment in assignments:
        mapping = dict(zip(vertices, chain.from_iterable(assignment), strict=True))
        renamed = {_ComparisonEdge(mapping[edge.source], mapping[edge.target], edge.label) for edge in left}
        if renamed == right:
            return True
    return False


# %%
paired_ids = claims_predictions.keys() & claims_labels.keys()
direction_matches, attribute_matches = 0, 0
for circular_id in paired_ids:
    graph_predictions = as_graph(claims_predictions[circular_id])
    graph_labels = as_graph(claims_labels[circular_id])
    direction_matches += isomorphic(graph_predictions, graph_labels, qualified=False, kind=False, negated=False)
    attribute_matches += isomorphic(graph_predictions, graph_labels)

total_circulars = len(manifest_ids)
print(f"{sep(_s:='GRAPH MATCH SUMMARY')}{_s}")
print(f"{'Comparison':20} {'Matches':>11} {'Match %':>8}")
for comparison, matches in (("Direction only", direction_matches), ("All edge attributes", attribute_matches)):
    count = f"{matches}/{total_circulars}"
    percentage = f"{matches / total_circulars:.1%}" if total_circulars else "—"
    print(f"{comparison:20} {count:>11} {percentage:>8}")

# %%

# %%

# %%

# %%

# %%

# %%

# %%

# %%

# %%

# %%
