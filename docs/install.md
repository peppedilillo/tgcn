# Install tgcn

tgcn requires Python 3.13 or newer.

To install tgcn, create a virtual environment and install it there:

```sh
python3.13 -m venv .venv
source .venv/bin/activate  # on Windows: .venv\Scripts\activate
python -m pip install tgcn
```

If you are using uv, then create a project and add tgcn:

```sh
uv init my-project --bare --python 3.13
cd my-project
uv add tgcn
```

## From source code

The source is [on GitHub](https://github.com/peppedilillo/tgcn).
To install the latest unreleased version with pip, from a virtual environment
with Python 3.13 or newer, run:

```sh
python -m pip install git+https://github.com/peppedilillo/tgcn.git
```

With uv, inside a project:

```sh
uv add git+https://github.com/peppedilillo/tgcn.git
```

### Editable install

If you want to change the code, clone the repository and install it in
editable mode:

```sh
git clone https://github.com/peppedilillo/tgcn.git
cd tgcn
```

With pip:

```sh
python3.13 -m venv .venv
source .venv/bin/activate  # on Windows: .venv\Scripts\activate
python -m pip install -e .
```

With uv, which also installs the development dependencies:

```sh
uv sync
```

See also our guide [for developers](develop.md).

### Installing benchmarks

To run the [benchmarks](tools.md), install the `benchmark` extra from the
repository directory.

With pip, inside the virtual environment:

```sh
python -m pip install -e ".[benchmark]"
```

With uv:

```sh
uv sync --extra benchmark
```
