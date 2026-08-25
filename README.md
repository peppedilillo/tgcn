# GCN Circular Parser

```shell
# download 1000 fixtures from nasa as .json
uv run collect 44415 45416
# load the openAI API key
export $(xargs < .secrets)
uv run print path/to/circular.json
uv run report path/to/circular.json
uv run segment path/to/circular.json
# build randomized benchmark from fixture corpus
uv run benchmark
# split randomized and curated benchmarks and outputs manifest
uv run bsplit
# running `segment`on benchmark 
jq -c 'select(.circularId == 44915)' benchmarks/*.jsonl | uv run segment -
```