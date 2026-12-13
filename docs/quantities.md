# Quantities

Quantities are physical measurements extracted from GCN Circulars. Each
quantity type has its own schema—so a redshift, for example, always has the
same fields regardless of how the circular reports it. This makes it much
easier to write code around them or store them in a database.

You can inspect the `Quantity` type itself to see all kinds of measurements
currently supported:

::: tgcn.Quantity
    options:
      show_root_heading: true
      heading_level: 3
      show_docstring_description: false

Each quantity is composed of smaller, reusable building blocks called
primitives. For example, a `Circle` and a `ConfidenceLevel` primitive may
combine into a `Localization` quantity describing where an event occurred on
the sky. Each primitive has its own schema, with types for geometry, time,
statistics, and more.

To avoid floating-point rounding artifacts and preserve the exact precision
reported in the circular, all numeric values use Python's `Decimal` type.
The `references` field records the character spans in the circular body
where the reported values were found.
Before normalizing a quantity, the parser validates every numerical value
extracted by the model against the specific passage it cites. If even one
value is missing from its cited passage, the parser rejects the model's
response.

## Core quantity types

::: tgcn.normalized.Localization
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.DetectionTime
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.T90
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.T50
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Magnitude
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Redshift
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.HEFlux
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.HEFluence
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.RadioFlux
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.UpperLimit
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

---

## Geometry Primitives

::: tgcn.normalized.Geometry
    options:
      show_root_heading: true
      heading_level: 3

::: tgcn.normalized.Point
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Circle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Rectangle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Ellipse
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: tgcn.normalized.Polygon
    options:
      show_root_heading: true
      heading_level: 3

::: tgcn.normalized.Annulus
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

---

## Time Primitives

::: tgcn.normalized.Time
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.TimePoint
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.TimeRelative
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.TimeDuration
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.TimeInterval
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

---

## Energy and frequency

::: tgcn.normalized.EnergyBand
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.Frequency
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.FrequencyRange
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

---

## Errors and statistics

::: tgcn.normalized.Confidence
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.Systematics
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.RadialSystematic
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.SystematicMixture
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.SystematicMixtureComponent
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: tgcn.normalized.ImageRMS
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

---

## Instruments

::: tgcn.Instrument
    options:
      show_root_heading: true
      heading_level: 3
      show_bases: true
      show_if_no_docstring: true
      filters: ["!^_"]
      members_order: source
      show_attribute_values: true
      separate_signature: false
