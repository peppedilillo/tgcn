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

## Collecting parsed values

```python
# Collections read the current view. Equal values appear once, in first-seen order.
redshifts = parsed.redshifts().collect("quantities")       # tuple[normalized.Quantity, ...]
propositions = parsed.classifications().collect("propositions")  # tuple[claims.Proposition, ...]
measured_magnitudes = parsed.magnitudes().measurements().collect("quantities")
connected_redshifts = parsed.subject("burst").connected().redshifts().collect("quantities")

# Proposition filters narrow visible propositions; navigation restricts edges and
# returns complete claims. Uncertain propositions are included by default.
asserted_classes = parsed.classifications(include_uncertain=False).collect("propositions")
asserted_neighbours = parsed.subject("burst").neighbours(include_uncertain=False)
positive_classes = parsed.classifications(include_negated=False).collect("propositions")
positive_component = parsed.subject("burst").connected(include_uncertain=False, include_negated=False)
# Explicitly admitting negation also matches statements that reject a class or role.
mentioned_grbs = parsed.classified(claims.SciClass.GRB, include_negated=True)
mentioned_hosts = parsed.subject("burst").hosts(include_negated=True)

# Grouping returns a fresh dict in first-seen subject order. Each subject ID
# maps to its own deduplicated tuple, including () when it has no values.
citations = parsed.collect("citations", by="subject")        # dict[str, tuple[int, ...]]
relations = parsed.relations().collect("propositions", by="subject")
```

## Stage configuration

```json
{
  "connection": {"base_url": "https://openrouter.ai/api/v1"},
  "lines": [{"model": "deepseek/deepseek-v4.1-flash"}],
  "quantities": [
    {"model": "openai/gpt-6-luna"},
    {"model": "openai/gpt-6-sol"}
  ],
  "claims": [{"model": "openai/gpt-6-luna"}]
}
```

```python
# Each stage tries complete settings in order and stops on success.
# Omit a stage or set it to None when that operation is not needed.
# Annotation needs lines; extraction with supplied segments needs quantities.
# Automatic extraction needs both, checked before model calls begin.
calls = []
quantities = parser.extract_quantities(circular, on_call=calls.append)
```

## Spell book

```shell
# export LLM_API_KEY from your credentials file
set -a
source .secrets
set +a
model_config=benchmarks/configs/gpt-6-luna.json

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
