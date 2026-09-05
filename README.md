# GCN Circular Parser

## Spell book

```shell
# download 1000 fixtures from nasa as .json
uv run collect 44415 45416

# load your LLM configuration
export $(xargs < .secrets)

# run print and monitor tools on json files
uv run print path/to/circular.json
uv run report path/to/circular.json
uv run segment path/to/circular.json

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
