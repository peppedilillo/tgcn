# GCN Circular Parser

A package for LLM-assisted NASA GCN circular parsing into typed quantities and a small grammar of propositions on astrophysical subjects and events.

## Setup

Git clone, `cd`, then install with:

```sh
# install package with no tools nor extra dependency
uv sync

# install notebooks and tool dependencies
uv sync --extra tools
# install rich for pretty reprs in shell
uv sync --extra pretty
# alternatively install all extra deps
uv sync --all-extras
# pip-equivalent to the above:
# python -m pip install -e ".[tools,display]" --group dev
```

### Tests

```sh
uv run pytest
uv run --extra tools pytest
```

## Quick start

Running the parser requires you define an environment variable `LLM_API_KEY` and set it to your provider API key.

### One-line test

The following command should be enough to check everything is working:

```sh
LLM_API_KEY=your-openrouter-api-key-here \
    uv run python -c "from gcn_circular_parser import *; print(Parser().parse(Circular.from_web(44430)).to_json())" | \
    jq '.' -
```

For real use, avoid typing the key directly into a command saved in shell history.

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

## Tools and benchmarks

This package is accompanied by the `gcn_circular_tools` subpackage, a collection of tools for downloading circulars and running parsing stages in bulk.
These tools are:
1. `collect`: downloads JSON circulars in a range of IDs concurrently.
2. `filter`: starting from a collection of circulars, selects a number of circular under diversity (submitter, eventId) constraints.
3. `manifest`: writes a compact circular metadata manifest.
4. `brun`: runs parser stages and stores self-consistent results. Useful for benchmarking parser performances or parsing a large amount of circulars fast.

For more informations on tools usage, check their helpers:
```shell
collect --help
filter --help
manifest --help
brun --help
```

### Building the paper benchmark

Follow these instructions from the repository root to build the paper benchmark
and evaluate a parsing pipeline specified by a `config.json` file.

```shell
# Collect and filter circulars using the paper benchmark defaults.
uv run collect | uv run filter > benchmark.jsonl

# Copy the hand-picked challenge set, or create your own curated.jsonl.
cp benchmarks/dataset/data/curated.jsonl curated.jsonl

uv run manifest benchmark.jsonl \
    --curated curated.jsonl > manifest.jsonl

# Run each parsing stage, reusing the previous stage's results.
uv run brun lines --config config.json \
    --manifest manifest.jsonl \
    benchmark.jsonl curated.jsonl > lines.jsonl

uv run brun quantities --config config.json \
    --manifest manifest.jsonl --lines-cache lines.jsonl \
    benchmark.jsonl curated.jsonl > quantities.jsonl

uv run brun claims --config config.json \
    --manifest manifest.jsonl --quantities-cache quantities.jsonl \
    benchmark.jsonl curated.jsonl > claims.jsonl
```

In `benchmarks/notebooks` you will find notebooks for performance evaluation.
Configurations used in the paper are collected in `benchmarks/configs/quantities`.
