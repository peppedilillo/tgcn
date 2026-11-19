# Parsing

`Parser` turns a [Circular](circulars.md) into structured data according to an 
optional [Configuration](config.md). It returns a `Parsed` object containing 
the extracted [claims](claims.md), along with a small interface for 
exploring them.

`Parsed` is an immutable view of the output. It holds two sequences: 
`context`, which contains every `Claim` extracted from the circular, and 
`view`, which contains only the currently selected `Claim`s. When you use 
`Parsed` methods to filter or navigate the results, `context` stays the same 
while `view` narrows or moves to different subjects.

For example, consider a circular with a subject for a transient classified as 
`SciClass.GRB` and another subject for its optical counterpart. This 
snippet sets `view` to only the claim about the GRB subject:

```python
from gcn_circular_parser.classifications import SciClass

p = parsed.classified(SciClass.GRB)
```

On the other hand, the next code moves `view` to the claim about the GRB's 
optical counterpart, while `context` stays the same.

```python
from gcn_circular_parser.classifications import SciClass

p = parsed.classified(SciClass.GRB).counterparts()
```

!!! Warning
    Note that order matters, and you should not expect
    `.classified(SciClass.GRB).counterparts()` to output the same view as
    `.counterparts().classified(SciClass.GRB)`. The first will select all 
    claims on subjects classified as counterparts to another subject classified
    as a GRB. The second will select all subjects classified as counterparts, 
    which are also classified as a GRB.

The `Parsed` interface makes it easy to explore a parsed circular with a 
fluent, readable syntax. The next snippet extracts localization quantities, 
if any, for all of the GRB's counterparts:

```python
from gcn_circular_parser.classifications import SciClass

locs = parsed.classified(SciClass.GRB).counterparts().localizations
```


::: gcn_circular_parser.Parsed
    options:
      show_root_heading: true
      heading_level: 2

::: gcn_circular_parser.Parser
    options:
      show_root_heading: true
      heading_level: 2
