# GCN Circular Parser

## Running tests

```shell
uv run pytest
uv run --group tools pytest
uv run --group tools playwright install chromium
uv run --group tools pytest --run-browser
```

## Parsing pipeline

```python
import os
from datetime import UTC
from pathlib import Path

from gcn_circular_parser import circulars, normalized, segmenter
from gcn_circular_parser.config import Configuration
from gcn_circular_parser.parser import Parser

configuration = Configuration.load(Path("config.json"))
parser = Parser(configuration=configuration, api_key=os.environ["LLM_API_KEY"])

# load a circular downloaded as NASA GCN JSON
circular = circulars.Circular.from_json(Path("circular.json").read_bytes())

calls = []
# classify the original lines with an LLM
lines = parser.annotate_lines(circular, on_call=calls.append)
# group annotated lines into segments without an LLM call
segments = segmenter.segment_lines(lines)
# extract using the configured attempts, without repeating annotation
quantities = parser.extract_quantities(circular, segments=segments, on_call=calls.append)
# extract subject classification and subject relations
claims = parser.extract_claims(circular, segments=segments, quantities=quantities, on_call=calls.append)

# normalize reported values and units without an LLM call
normalized_quantities = [
    normalized.normalize(quantity, reference_year=circular.date.astimezone(UTC).year)
    for quantity in quantities
]

# run all stages and return claims with normalized measurements
parsed = parser.parse(circular)
```

## Spell book

```shell
# export LLM_API_KEY from your credentials file
set -a
source .secrets
set +a
model_config=benchmarks/configs/cheap.json

# run display, report, and segment tools by GCN circular ID
uv run print 45521
uv run segment --config "$model_config" 45521
uv run report --config "$model_config" 45521

# run the full pipeline with all three stages configured
uv run parse --config config.json 45521
uv run parse --config config.json - < circular.json

# run print and monitor tools on stdin
jq -c 'select(.circularId == 44915)' benchmarks/dataset/data/*.jsonl | uv run segment --config "$model_config" -

# download and select the randomized benchmark (defaults: 43705 through 45433)
uv run collect > benchmarks/dataset/data/benchmark.jsonl
# optionally specify a different range, diversity target, or seed
# uv run collect 43705 45434 --min-diverse 100 --seed 42

# download every circular in a range in ID order (end excluded)
uv run collect 43705 45434 --dumb > circulars.jsonl

# build a metadata manifest; --curated-benchmark is optional
uv run manifest benchmarks/dataset/data/benchmark.jsonl \
  --curated-benchmark benchmarks/dataset/data/curated.jsonl > benchmarks/dataset/manifest.jsonl

# annotate every manifest record with the line classifier
mkdir -p benchmarks/dataset/predictions
uv run run lines --config "$model_config" benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.jsonl

# saved annotations require only quantities configuration
# omit --lines to annotate first, requiring both stages
uv run run quantities --config "$model_config" benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl --batch-size 16 > benchmarks/dataset/predictions/quantities.jsonl

# parse every circular with all three stages configured
uv run run parse --config config.json benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/parsed.jsonl

# reuse saved annotations; missing entries are annotated using the configuration
uv run run parse --config config.json benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl > benchmarks/dataset/predictions/parsed.from-lines.jsonl

# reuse saved segments and quantities; missing stages are computed using the configuration
uv run run parse --config config.json benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --quantities benchmarks/dataset/predictions/quantities.jsonl > benchmarks/dataset/predictions/parsed.from-quantities.jsonl

# --lines and --quantities are caches in both stdout and --output modes
# checkpoint stages take precedence over cache entries; null or absent stages are computed
# all needed stages must be configured before any model calls
# --output must differ from the manifest, source, configuration, and cache files

# --output saves ordered atomic snapshots every 30 seconds and on completion or Ctrl+C
# a hard interruption loses completed work since the last snapshot
# stdout streams results as before, without periodic snapshots

# start or resume line annotation; complete circulars are skipped
uv run run lines --config "$model_config" benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --output benchmarks/dataset/predictions/lines.jsonl

# resume quantity extraction, retaining segments after failures
uv run run quantities --config "$model_config" benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl \
  --output benchmarks/dataset/predictions/quantities.jsonl

# resume parsing from the last saved stage; rerun this command after failures
uv run run parse --config config.json benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --quantities benchmarks/dataset/predictions/quantities.jsonl \
  --output benchmarks/dataset/predictions/parsed.jsonl

# extend the same run with a manifest containing all previous and added IDs
# the checkpoint is rewritten in the larger manifest's order
uv run run parse --config config.json larger.manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl extra-circulars.jsonl \
  --output benchmarks/dataset/predictions/parsed.jsonl

# retry failed quantity extractions without reannotating lines
# the file with partial extraction is `benchmarks/dataset/predictions/quantities.tmp.jsonl`
# it contains many circulars with null quantities and segments field.
retry_manifest=/private/tmp/quantities-retry.manifest.jsonl
retry_output=/private/tmp/quantities-retry.jsonl
jq -c --slurpfile previous benchmarks/dataset/predictions/quantities.tmp.jsonl '
  ($previous | map((.data // .) | select(.segments == null or .quantities == null) | .circularId)) as $failed
  | select(.circularId as $id | $failed | index($id))
' benchmarks/dataset/manifest.jsonl > "$retry_manifest"
uv run run quantities --config "$model_config" "$retry_manifest" benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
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
uv run run lines --config "$model_config" benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --allow-duplicate > benchmarks/dataset/predictions/lines.stability.jsonl

# filter the manifest externally to annotate only curated circulars
jq -c 'select(.is_curated)' benchmarks/dataset/manifest.jsonl | \
  uv run run lines --config "$model_config" - benchmarks/dataset/data/curated.jsonl \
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
