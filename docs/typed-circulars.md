# Typed circulars

[`Parser`](parsing.md) turns a circular into a `TypedCircular`. A typed
circular holds the [claims](claims.md) extracted from the circular, along 
with metadata about the input and the parser run.
You can serialize it with `to_json()` and restore it later with
`TypedCircular.from_json()`. `TypedCircular.info.calls` records every model
call in execution order—including any failed attempts—along with details such
as the parsing stage, model, and timestamps.

Starting from a typed circular, you can obtain a `View`, an object useful for
exploring its content:

```python
from pathlib import Path

from tgcn import TypedCircular

path = Path("typed_circular.json")
tcircular = TypedCircular.from_json(path.read_bytes())
view = tcircular.view()
```

Each `View` holds two collections: `context`, which contains every claim
extracted from the circular, and `selected`, which contains the currently
selected claims. Filtering and navigation return a new view with the same
context.

For example, consider a circular with a subject for a transient classified as
`SciClass.GRB` and another subject for its optical counterpart. This snippet
selects the claim about the GRB subject:

```python
from tgcn import SciClass

grbs = view.classified(SciClass.GRB)
```

The next snippet moves from the GRB to its optical counterpart:

```python
counterparts = view.classified(SciClass.GRB).counterparts()
```

!!! warning
    Order matters: `.classified(SciClass.GRB).counterparts()` does not produce 
    the same view as `.counterparts().classified(SciClass.GRB)`. The first 
    selects claims about counterparts of subjects classified as a GRB. The 
    second selects claims about subjects that are counterparts of any subject 
    and are themselves classified as a GRB.

The `View` interface makes it easy to explore a typed circular with a fluent, 
readable syntax. The next snippet extracts localization quantities, if any, 
for all of the GRB's counterparts:

```python
from tgcn import SciClass

locs = view.classified(SciClass.GRB).counterparts().localizations
```

::: tgcn.TypedCircular
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn.View
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn.parser.Info
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn.parser.InfoCall
    options:
      show_root_heading: true
      heading_level: 2
