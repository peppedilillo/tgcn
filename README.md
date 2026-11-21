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
# python -m pip install -e ".[tools,pretty]" --group dev
```

### Tests

```sh
uv run pytest
uv run --extra tools pytest
```

## Quick start

The following command should be enough to check everything is working:

```sh
LLM_API_KEY=your-openrouter-api-key-here \
uv run python -c "from gcn_circular_parser import *; print(Parser().parse(Circular.from_web(44430)).to_json())" | \
jq '.' -
```

For real use, avoid typing the key directly into a command saved in shell history.

## Tools and benchmarks

This package is accompanied by the `gcn_circular_tools` subpackage, a collection of tools for downloading circulars and running parsing stages in bulk.
These tools are:

1. `collect`: downloads JSON circulars in a range of IDs concurrently.
2. `filter`: starting from a collection of circulars, selects a number of circular under diversity (submitter, eventId) constraints.
3. `manifest`: writes a compact circular metadata manifest.
4. `brun`: runs parser stages and stores self-consistent results. Useful for benchmarking parser performances or parsing a large amount of circulars fast.
5. `reference` archives the installed parser’s prompts and schemas and a worked Decisions request.

For usage details, see each command’s help.

```shell
collect --help
filter --help
manifest --help
brun --help
reference --help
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
