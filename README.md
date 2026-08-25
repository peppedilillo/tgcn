# GCN Circular Parser

```shell
# download 1000 fixtures from nasa as .json
uv run collect 44415 45416
# load the openAI API key
export $(xargs < .secrets)
uv run print path/to/circular.json
uv run report path/to/circular.json
uv run segment path/to/circular.json
# running `segment`on benchmark 
jq -c 'select(.circularId == 44915)' benchmarks/*.jsonl | uv run segment -
```