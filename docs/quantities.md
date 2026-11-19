# Quantities

Quantities are physical measurements extracted from GCN Circulars. Each 
quantity type has its own schema—so a redshift, for example, always has the 
same fields regardless of how the circular reports it. This makes it much 
easier to write code around them or store them in a database.

You can inspect the `Quantity` type itself to see all kind of measurements 
currently supported:

::: gcn_circular_parser.Quantity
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
Every quantity also includes an `instruments` and a `references`field: 
`instruments` identifies the instruments or observatories behind that 
measurement, while `references` records the character spans where those 
values were found in the original circular text.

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

::: gcn_circular_parser.normalized.Point
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Circle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Rectangle
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Ellipse
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

::: gcn_circular_parser.normalized.Polygon
    options:
      show_root_heading: true
      heading_level: 3

::: gcn_circular_parser.normalized.Annulus
    options:
      show_root_heading: true
      heading_level: 3
      inherited_members: true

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

---

## Instruments

::: gcn_circular_parser.instruments.Instrument
    options:
      show_source: true
      show_bases: true
      show_root_heading: true
      heading_level: 3
