# For developers

## Setup

Install the full dependency tree:

```shell
uv sync --all-extras --all-groups
```

## Tests

Assuming you synced the whole dependency tree:

```shell
uv run pytest
```

Smoke tests require internet access. Use `--smoke` to enable them.

```shell
uv run pytest --smoke tests/test_smoke.py
```

## Versioning

The parser and package versions are decoupled. A dedicated test checks if 
the current prompts and schemas match a reference for the installed package
and parser versions.

When shipping remember to:

  1. bump the software version in `pyproject.toml`
  2. if a change in the parser requires migrating or reprocessing existing data,
     bump the parser version in `_version.py`.
  3. generate and review a new parser reference in the dedicated directory with 
     `uv run reference tests/parser_reference`
  4. commit and tag with the new package version.


 

