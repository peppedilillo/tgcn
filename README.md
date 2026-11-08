# GCN Circular Parser

## Setup

Git clone, `cd`, then install with:

```sh
# install package with no tools nor extra dependency
uv sync

# install notebooks and tool dependencies
uv sync --extra tools
# install rich for pretty reprs
uv sync --extra pretty
# alternatively install all extra deps
uv sync --all-extras
# pip equivalent to the above:
# python -m pip install -e ".[tools,display]" --group dev
```

## Tests

```sh
uv run pytest
uv run --extra tools pytest
uv run --extra tools playwright install chromium
uv run --extra tools pytest --run-browser
```

## Quick start

Running the parser requires you define an environment variable `LLM_API_KEY` and set it to your provider API key.

### One-line test
Fill in your open router API key and run the following command to check everything it's working:

```sh
LLM_API_KEY=your-openrouter-api-key-here \
    uv run python -c "from gcn_circular_parser import *; print(Parser().parse(Circular.from_web(44430)).to_json())" | \
    jq '.' -
```

### Workflow

This snippet runs the full parsing with a custom configuration `config.json`:

```python
## for REPL pretty prints install with `pretty` extras and execute next line first: 
# from rich.pretty import install; install()
from gcn_circular_parser import Circular, Configuration, Parser

configuration = Configuration.load("config.json")
circular = Circular.from_web(44430) # 45283
parser = Parser(configuration=configuration)
parsed = parser.parse(circular, on_call=(calls := []).append)
```

### Configurations

This is an example configuration, routed towards open router:

```json
{
  "api_urls": {
      "responses": "https://openrouter.ai/api/v1",
      "decisions": "https://openrouter.ai/api/alpha/decisions"
  },
  "lines": [
    {
      "api": "decisions",
      "model": "typesafe/jev-1.13",
      "parameters": {}
    },
    {
      "api": "responses",
      "model": "openai/gpt-6-luna",
      "parameters": {
        "max_output_tokens": 8192,
        "reasoning": {
          "effort": "medium"
        },
        "text": {
          "verbosity": "low"
        }
      }
    }
  ],
  "quantities": [
    {
      "api": "responses",
      "model": "openai/gpt-6-luna",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "medium"
        }
      }
    },
    {
      "api": "responses",
      "model": "openai/gpt-6.1-sol",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "high"
        }
      }
    }
  ],
  "claims": [
    {
      "api": "responses",
      "model": "openai/gpt-6-luna",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "medium"
        }
      }
    }
  ]
}
```

The `api_urls` map defines the provider routing. 
The `responses` URL points to an OpenAI-compatible base URL, while `decisions` points to the decisions endpoint.
In a future release we will likely unify these under an unique `base_url` definitions. Unfortunately, this is not possible at present without us taking some opaque decision in code.

Settings in the `lines`, `quantities` and `claims` lists defines request attempts and retry strategies. Request attempts are executed in order until a request succeed.
Routing towards System One models (through `"api": "decisions"`) is only possible for the `lines` stage. 
The `parameters` map defines extra request parameters, check the provider model page for more info on setting `parameters`.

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
uv run --extra tools review 44430 \
  --manifest benchmarks/dataset/manifest.jsonl \
  --labels benchmarks/dataset/labels/quantities.jsonl \
  --predictions benchmarks/dataset/predictions/quantities.gpt-6.1-sol.jsonl

uv run --extra tools jupyter lab benchmarks/notebooks
```

## Tests

```sh
uv run pytest
uv run --extra tools pytest
uv run --extra tools playwright install chromium
uv run --extra tools pytest --run-browser
```
