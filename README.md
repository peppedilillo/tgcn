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

## Spell book

```shell
# download 1000 fixtures from nasa as .json
uv run collect 44415 45416

# load your LLM configuration
export $(xargs < .secrets)

# run display, report, and segment tools by GCN circular ID
uv run print 45521
uv run segment 45521
uv run report 45521

# run print and monitor tools on stdin
jq -c 'select(.circularId == 44915)' benchmarks/dataset/data/*.jsonl | uv run segment -

# build randomized benchmark from fixture corpus
uv run benchmark tests/fixtures > benchmarks/dataset/data/benchmark.jsonl

# split randomized and curated benchmarks and outputs manifest
# ! you are supposed to fill the manifest line with `is_devel` set yourself !
uv run bsplit benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  > benchmarks/dataset/manifest.jsonl

# annotate every manifest record with the line classifier
mkdir -p benchmarks/dataset/predictions
uv run brun lines benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.jsonl

# extract quantities using those line annotations; omit --lines to annotate contextually
uv run brun quantities benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl --batch-size 16 > benchmarks/dataset/predictions/quantities.jsonl

# retry failed quantity extractions without reannotating lines
# the file with partial extraction is `benchmarks/dataset/predictions/quantities.tmp.jsonl`
# it contains many circulars with null quantities and segments field.
retry_manifest=/private/tmp/quantities-retry.manifest.jsonl
retry_output=/private/tmp/quantities-retry.jsonl
jq -c --slurpfile previous benchmarks/dataset/predictions/quantities.tmp.jsonl '
  ($previous | map(select(.segments == null or .quantities == null) | .circularId)) as $failed
  | select(.circularId as $id | $failed | index($id))
' benchmarks/dataset/manifest.jsonl > "$retry_manifest"
uv run brun quantities "$retry_manifest" benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/labels/lines.jsonl --batch-size 4 > "$retry_output"
# merge retries back in manifest order, retaining escaped non-ASCII characters
jq -can --slurpfile manifest benchmarks/dataset/manifest.jsonl \
  --slurpfile previous benchmarks/dataset/predictions/quantities.tmp.jsonl \
  --slurpfile retry "$retry_output" '
  ($previous | INDEX(.circularId)) as $old
  | ($retry | INDEX(.circularId)) as $new
  | $manifest[]
  | .circularId as $id
  | ($old[$id | tostring]) as $row
  | if $row.segments == null or $row.quantities == null
    then ($new[$id | tostring] // $row)
    else $row
    end
' > benchmarks/dataset/predictions/quantities.jsonl

# rerun repeated manifest entries to check output stability
uv run brun lines benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --allow-duplicate > benchmarks/dataset/predictions/lines.stability.jsonl

# filter the manifest externally to run one split
jq -c 'select(.is_devel == true)' benchmarks/dataset/manifest.jsonl | \
  uv run brun lines - benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.devel.jsonl
jq -c 'select(.is_devel == false)' benchmarks/dataset/manifest.jsonl | \
  uv run brun quantities - benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl --batch-size 16 \
  > benchmarks/dataset/predictions/quantities.valid.jsonl

# in zsh, filter the manifest externally to run one split
uv run brun lines <(jq -c 'select(.is_devel == true)' benchmarks/dataset/manifest.jsonl) \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/lines.devel.jsonl
uv run brun quantities <(jq -c 'select(.is_devel == false)' benchmarks/dataset/manifest.jsonl) \
  benchmarks/dataset/data/benchmark.jsonl benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/predictions/lines.jsonl \
  --batch-size 16 > benchmarks/dataset/predictions/quantities.valid.jsonl

# review predictions and edit labels in a local browser
# omit the circular ID to start from the first manifest entry
uv run --group tools breview 44370 \
  --manifest benchmarks/dataset/manifest.jsonl \
  --labels benchmarks/dataset/labels/quantities.astra.9b2ccf5b.jsonl \
  --predictions benchmarks/dataset/predictions/quantities.jsonl

# evaluate line segmentation predictions interactively
uv run --group benchmarks jupyter lab benchmarks/notebooks
```
