# Quantities

Quantities are physical measurements extracted from a circular and 
normalized into a consistent, standardized representation. Because every 
field is fully typed, you can insert them straight into a database or build 
robust pipelines around them.

You can inspect the `Quantity` type—a discriminated union—to see all 
quantity types currently supported by the parser:

::: gcn_circular_parser.Quantity
    options:
      show_root_heading: true
      heading_level: 3
      show_docstring_description: false

While most names will feel familiar to astronomers, note that the `HE` 
prefix stands for "High Energy"—for instance, `HEFlux` represents a 
high-energy flux.

Each quantity is composed of smaller, reusable building blocks (primitives). 
For example, a localization combines a `Circle` and a `ConfidenceLevel`, 
among other primitives.

To avoid floating-point rounding artifacts and preserve the exact precision 
reported in the circular, all numeric values use Python's `Decimal` type. 
Every quantity also includes a `reference` field containing the character 
spans where those values were found in the original circular text.


## Core quantity types


::: gcn_circular_parser.normalized.Localization
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.DetectionTime
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.T90
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.T50
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Magnitude
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Redshift
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.HEFlux
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.HEFluence
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.RadioFlux
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.UpperLimit
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

---

## Geometry Primitives

::: gcn_circular_parser.normalized.Geometry
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Point
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true
      show_source: true

::: gcn_circular_parser.normalized.Circle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true
      show_source: true

::: gcn_circular_parser.normalized.Rectangle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true
      show_source: true

::: gcn_circular_parser.normalized.Ellipse
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true
      show_source: true

::: gcn_circular_parser.normalized.Polygon
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Annulus
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true
      show_source: true

---

## Time Primitives

::: gcn_circular_parser.normalized.Time
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.TimePoint
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.TimeRelative
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.TimeDuration
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.TimeInterval
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

---

## Energy and frequency

::: gcn_circular_parser.normalized.EnergyBand
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Frequency
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.FrequencyRange
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

---

## Errors and statistics

::: gcn_circular_parser.normalized.Confidence
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Systematics
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.RadialSystematic
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.SystematicMixture
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.SystematicMixtureComponent
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.ImageRMS
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

