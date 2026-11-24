# GCN Circular Parser

A package for LLM-assisted NASA GCN circular parsing into typed quantities and a small grammar of propositions on astrophysical subjects and events.

## Setup

Clone the repository and run one of these commands from its root.

```sh
# Include development dependencies to run the tests.
uv sync
# Install the package and its five CLI tools.
uv sync --no-dev
# Include development dependencies and the benchmark notebooks' dependencies.
uv sync --extra benchmark

# Equivalent pip install
# python -m pip install -e ".[benchmark]" --group dev
```

## Quick start

The following command should be enough to check everything is working:

```sh
LLM_API_KEY=your-openrouter-api-key-here \
uv run python -c "from gcn_circular_parser import *; print(Parser().parse(Circular.from_web(44430)).to_json())" | \
jq '.' -
```

For real use, avoid typing the key directly into a command saved in shell history.
