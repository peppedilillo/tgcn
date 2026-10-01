# GCN Circular Parser

## Running tests

Run the test suite from the repository root. Include the `tools` dependency
group to run the annotation review API tests:

```shell
uv run --group tools pytest
```

Browser tests are skipped by default. Install Chromium once, then explicitly
enable them:

```shell
uv run --group tools playwright install chromium
uv run --group tools pytest --run-browser
```

Use `uv run pytest` for the suite without installing the tools dependencies;
review API tests are skipped when FastAPI is unavailable.

## Parsing pipeline

Set `LLM_API_KEY`, `LLM_BASE_URL`, `LINES_LLM_MODEL`, and
`QUANTITIES_LLM_MODEL` in the environment before running:

```python
from dataclasses import replace
from pathlib import Path

from gcn_circular_parser import circulars, llm, segmenter

# load a circular downloaded as NASA GCN JSON
circular = circulars.Circular.from_json(Path("circular.json").read_bytes())
line_calls = []
quantity_calls = []

# classify the original lines with an LLM
lines = circulars.annotate_lines(circular, on_call=line_calls.append)

# group annotated lines into segments without an LLM call
segments = segmenter.segment_lines(lines)

# choose the initial settings and a fallback model
quantity_settings = ... # llm.default_quantities_settings()
fallback_settings = ... # replace(quantity_settings, model="your-fallback-model")

# extract quantities with one optional retry, without repeating annotation
quantities = llm.retry(
    circulars.extract_quantities,
    retry_settings=fallback_settings,
)(
    circular,
    segments,
    settings=quantity_settings,
    on_call=quantity_calls.append,
)

# callbacks collect timing, usage, and success for each attempted call
# pass settings=... or client=... to override environment defaults
```

`segment`, `report`, and `normalize` append a compact `LLM CALLS:` table to
their output, showing each call's stage, model, status, elapsed time, and token
usage. Unknown token counts appear as `—`. Failed calls retain their summaries;
operations without model calls produce no table.

All model-calling tools (`segment`, `report`, `normalize`, `run lines`, and
`run quantities`) share the same extraction pipeline. Set `REPAIR_LLM_MODEL`
to retry a failed model call once with that model, preserving the other request
settings. Each stage has its own retry allowance; quantity retries reuse
successful line annotations. Both attempts appear in call metadata. With the
variable unset or blank, tools make no additional attempt. Configuration and
callback errors are not retried.

Parser operations remain single-attempt calls; Python callers can explicitly
compose retries with `llm.retry`, as shown above.

## Benchmark output

Both `run lines` and `run quantities` write one JSONL record per circular:
`{"meta": [...], "data": {...}}`. The `data` object contains `circularId` and
`lines`, or `segments` and `quantities`, as before.

Each `meta` entry contains a complete call summary and a `stage` of `lines` or
`quantities`: success, elapsed seconds, response ID, endpoint, request settings
(excluding prompts), and token usage. Unknown values remain null. Failed
jobs retain their summaries alongside null result fields. Saved annotations
contribute no historical calls; jobs without model invocations have empty metadata.

Summaries describe logical invocations. SDK retries share one summary, and token
usage comes from the final response when available. Elapsed time includes retries,
waits, parsing, and validation; summing it across concurrent jobs does not measure
run wall-clock time. Monetary estimates can be calculated separately from usage.

Saved-line input, prediction review, and the analysis scripts accept both this
envelope and older flat records. Labels and manifests keep their existing format.

## Spell book

```shell
# load your LLM configuration
# Optional: export REPAIR_LLM_MODEL to enable one fallback attempt per stage.
export $(xargs < .secrets)

# run display, report, and segment tools by GCN circular ID
uv run print 45521
uv run segment 45521
uv run report 45521

# run print and monitor tools on stdin
jq -c 'select(.circularId == 44915)' benchmarks/dataset/data/*.jsonl | uv run segment -

# download and select the randomized benchmark (defaults: 43705 through 45433)
uv run collect > benchmarks/dataset/data/benchmark.jsonl
# optionally specify a different range, diversity target, or seed
# uv run collect 43705 45434 --min-diverse 100 --seed 42

# build a metadata manifest; --curated-benchmark is optional
uv run manifest benchmarks/dataset/data/benchmark.jsonl \
  --curated-benchmark benchmarks/dataset/data/curated.jsonl > benchmarks/dataset/manifest.jsonl

# annotate every manifest record with the line classifier
mkdir -p benchmarks/dataset/predictions
uv run run lines benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.jsonl

# extract quantities using those line annotations; omit --lines to annotate contextually
uv run run quantities benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl --batch-size 16 > benchmarks/dataset/predictions/quantities.jsonl

# retry failed quantity extractions without reannotating lines
# the file with partial extraction is `benchmarks/dataset/predictions/quantities.tmp.jsonl`
# it contains many circulars with null quantities and segments field.
retry_manifest=/private/tmp/quantities-retry.manifest.jsonl
retry_output=/private/tmp/quantities-retry.jsonl
jq -c --slurpfile previous benchmarks/dataset/predictions/quantities.tmp.jsonl '
  ($previous | map((.data // .) | select(.segments == null or .quantities == null) | .circularId)) as $failed
  | select(.circularId as $id | $failed | index($id))
' benchmarks/dataset/manifest.jsonl > "$retry_manifest"
uv run run quantities "$retry_manifest" benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/labels/lines.jsonl --batch-size 4 > "$retry_output"
# merge retries in manifest order, preserving all calls for cost accounting
# keep escaped non-ASCII characters in the output
jq -can --slurpfile manifest benchmarks/dataset/manifest.jsonl \
  --slurpfile previous benchmarks/dataset/predictions/quantities.tmp.jsonl \
  --slurpfile retry "$retry_output" '
  ($previous | INDEX((.data // .).circularId)) as $old
  | ($retry | INDEX((.data // .).circularId)) as $new
  | $manifest[]
  | .circularId as $id
  | ($old[$id | tostring]) as $row
  | ($row.data // $row) as $data
  | if $data.segments == null or $data.quantities == null
    then ($new[$id | tostring]) as $replacement
      | if $replacement == null then $row
        else {
          meta: (($row.meta // []) + ($replacement.meta // [])),
          data: ($replacement.data // $replacement)
        }
        end
    else $row
    end
' > benchmarks/dataset/predictions/quantities.jsonl

# rerun repeated manifest entries to check output stability
uv run run lines benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --allow-duplicate > benchmarks/dataset/predictions/lines.stability.jsonl

# filter the manifest externally to annotate only curated circulars
jq -c 'select(.is_curated)' benchmarks/dataset/manifest.jsonl | \
  uv run run lines - benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.curated.jsonl

# review predictions and edit labels in a local browser
# omit the circular ID to start from the first manifest entry
uv run --group tools review 44370 \
  --manifest benchmarks/dataset/manifest.jsonl \
  --labels benchmarks/dataset/labels/quantities.astra.9b2ccf5b.jsonl \
  --predictions benchmarks/dataset/predictions/quantities.jsonl

# evaluate line segmentation predictions interactively
uv run --group benchmarks jupyter lab benchmarks/notebooks
```
