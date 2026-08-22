# GCN Circular Parser

```shell
# download 1000 fixtures from nasa as .json
uv run scripts/collect_fixtures.py 44415 45416
# load the openAi API key
export $(xargs < .secrets)
uv run scripts/segment.py path/to/circular.json
```