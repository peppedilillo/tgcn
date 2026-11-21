# Output

[`Parser`](parsing.md) turns a circular into `Output`, an object containing 
extracted [claims](claims.md) along with metadata about the circular and the 
parser run. You can serialize `Output` with `to_json()` and restore it later 
with `Output.from_json()`. `Output.info.calls` records every model call in 
execution order—including any failed attempts—along with details such as the 
parsing stage, model, and timestamps.

Starting from `Output`, you can obtain a `View`, an object useful for 
exploring a parsed circular's content:

```python
from gcn_circular_parser.parser import Output

output = Output.from_json(...)
view = output.view()
```

Each `View` holds two collections: `context`, which contains every claim
extracted from the circular, and `selected`, which contains the currently
selected claims. Filtering and navigation return a new view with the same
context.

For example, consider a circular with a subject for a transient classified as
`SciClass.GRB` and another subject for its optical counterpart. This snippet
selects the claim about the GRB subject:

```python
from gcn_circular_parser import SciClass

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

The `View` interface makes it easy to explore a parsed circular with a fluent, 
readable syntax. The next snippet extracts localization quantities, if any, 
for all of the GRB's counterparts:

```python
from gcn_circular_parser import SciClass

locs = view.classified(SciClass.GRB).counterparts().localizations
```

::: gcn_circular_parser.Output
    options:
      show_root_heading: true
      heading_level: 2

::: gcn_circular_parser.View
    options:
      show_root_heading: true
      heading_level: 2

::: gcn_circular_parser.parser.Info
    options:
      show_root_heading: true
      heading_level: 2

::: gcn_circular_parser.parser.InfoCall
    options:
      show_root_heading: true
      heading_level: 2