# GCN Circular Parser

## Spell book

```shell
# download 1000 fixtures from nasa as .json
uv run collect 44415 45416

# load your LLM configuration
export $(xargs < .secrets)

# run display, quantity, and segment tools by GCN circular ID
uv run print 45521
uv run segment 45521
uv run quantity 45521

# run print and monitor tools on stdin
jq -c 'select(.circularId == 44915)' benchmarks/data/*.jsonl | uv run segment -

# build randomized benchmark from fixture corpus
uv run benchmark tests/fixtures > benchmarks/data/benchmark.jsonl

# split randomized and curated benchmarks and outputs manifest
# ! you are supposed to fill the manifest line with `is_devel` set yourself !
uv run bsplit benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl > benchmarks/manifest.jsonl

# create empty templates for manual benchmark labels
uv run btemplates quantities benchmarks/manifest.jsonl > benchmarks/labels/quantities.template.jsonl
uv run btemplates lines benchmarks/manifest.jsonl benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  > benchmarks/labels/lines.template.jsonl

# annotate every manifest record with the line classifier
mkdir -p benchmarks/predictions
uv run brun lines benchmarks/manifest.jsonl benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --batch-size 16 > benchmarks/predictions/lines.jsonl

# extract quantities using those line annotations; omit --lines to annotate contextually
uv run brun quantities benchmarks/manifest.jsonl benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --lines benchmarks/predictions/lines.jsonl --batch-size 16 > benchmarks/predictions/quantities.jsonl

# retry failed quantity extractions without reannotating lines
# the file with partial extraction is `benchmarks/predictions/quantities.tmp.jsonl`
# it contains many circulars with null quantities and segments field.
retry_manifest=/private/tmp/quantities-retry.manifest.jsonl
retry_output=/private/tmp/quantities-retry.jsonl
jq -c --slurpfile previous benchmarks/predictions/quantities.tmp.jsonl '
  ($previous | map(select(.segments == null or .quantities == null) | .circularId)) as $failed
  | select(.circularId as $id | $failed | index($id))
' benchmarks/manifest.jsonl > "$retry_manifest"
uv run brun quantities "$retry_manifest" benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --lines benchmarks/labels/lines.jsonl --batch-size 4 > "$retry_output"
# merge retries back in manifest order, retaining escaped non-ASCII characters
jq -can --slurpfile manifest benchmarks/manifest.jsonl \
  --slurpfile previous benchmarks/predictions/quantities.tmp.jsonl \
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
' > benchmarks/predictions/quantities.jsonl

# rerun repeated manifest entries to check output stability
uv run brun lines benchmarks/manifest.jsonl benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --allow-duplicate > benchmarks/predictions/lines.stability.jsonl

# filter the manifest externally to run one split
jq -c 'select(.is_devel == true)' benchmarks/manifest.jsonl | \
  uv run brun lines - benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --batch-size 16 > benchmarks/predictions/lines.devel.jsonl
jq -c 'select(.is_devel == false)' benchmarks/manifest.jsonl | \
  uv run brun quantities - benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl \
  --lines benchmarks/predictions/lines.jsonl --batch-size 16 > benchmarks/predictions/quantities.valid.jsonl

# in zsh, filter the manifest externally to run one split
uv run brun lines <(jq -c 'select(.is_devel == true)' benchmarks/manifest.jsonl) \
  benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl --batch-size 16 > benchmarks/predictions/lines.devel.jsonl
uv run brun quantities <(jq -c 'select(.is_devel == false)' benchmarks/manifest.jsonl) \
  benchmarks/data/benchmark.jsonl benchmarks/data/curated.jsonl --lines benchmarks/predictions/lines.jsonl \
  --batch-size 16 > benchmarks/predictions/quantities.valid.jsonl
  

# evaluate development and validation predictions against gold line labels
uv run beval lines benchmarks/manifest.jsonl benchmarks/labels/lines.jsonl benchmarks/predictions/lines.jsonl
```
