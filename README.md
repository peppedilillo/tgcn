# GCN Circular Parser

## Setup

```sh
uv sync --extra display
set -a & source .secrets.openrouter & set +a
uv run python
```

## Pipeline

```python
from rich.pretty import install; install()
from gcn_circular_parser import Circular, Configuration, Parser

configuration = Configuration.load("benchmarks/configs/expensive.json")
circular = Circular.from_web(44430) # 44797
parser = Parser(configuration=configuration)
parsed = parser.parse(circular, on_call=(calls := []).append)
```

## CLI

```sh
uv run print 44430

uv run segment --config benchmarks/configs/expensive.json 44430
uv run report --config benchmarks/configs/expensive.json 44430
uv run normalize --config benchmarks/configs/expensive.json 44430
uv run parse --config benchmarks/configs/expensive.json 44430

jq -c 'select(.circularId == 44430)' benchmarks/dataset/data/curated.jsonl | \
  uv run parse --config benchmarks/configs/expensive.json -
```

## Benchmarks

```sh
# Collect a sample, or every circular in a range (end excluded)
uv run collect > sample.jsonl
uv run collect 45950 45960 --dumb > circulars.jsonl
uv run manifest circulars.jsonl > manifest.jsonl

# Run a stage: lines, quantities, or parse; rerun to resume
uv run run parse --config benchmarks/configs/cheap.json manifest.jsonl circulars.jsonl \
  --batch-size 4 --output parsed.jsonl

# Reuse saved annotations or extractions with --lines / --quantities
uv run run quantities --config benchmarks/configs/cheap.json benchmarks/dataset/manifest.jsonl \
  benchmarks/dataset/data/benchmark.jsonl \
  benchmarks/dataset/data/curated.jsonl \
  --lines benchmarks/dataset/labels/lines.jsonl --output quantities.jsonl

# Review saved results
uv run --group tools review 44430 \
  --manifest benchmarks/dataset/manifest.jsonl \
  --labels benchmarks/dataset/labels/quantities.jsonl \
  --predictions benchmarks/dataset/predictions/quantities.gpt-6.1-sol.jsonl

uv run --group tools jupyter lab benchmarks/notebooks
```

## Tests

```sh
uv run pytest
uv run --group tools pytest
uv run --group tools playwright install chromium
uv run --group tools pytest --run-browser
```
