# Quantities

Quantities are measurements extracted from a circular and converted to
standard units, documented below for each field. Numeric measurement values
use `Decimal` or decimal arithmetic to preserve original notation. Missing 
information is represented by `None`. A non-detection is represented by an
[`UpperLimit`](#gcn_circular_parser.normalized.UpperLimit), which wraps the
measurement describing the limit.

Uncertainty bounds use the associated measurement's unit. An `Uncertainty`
stores only its upper and lower bounds; inspect the measurement's `.unit`
to interpret them.


## Core types

::: gcn_circular_parser.Quantity
    options:
      show_root_heading: true
      heading_level: 3


::: gcn_circular_parser.normalized.Localization
    options:
      show_root_heading: true
      heading_level: 3

::: gcn_circular_parser.normalized.DetectionTime
    options:
      show_root_heading: true
      heading_level: 3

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

::: gcn_circular_parser.normalized.SkyPosition
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Point
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Circle
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Rectangle
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

::: gcn_circular_parser.normalized.Ellipse
    options:
      show_root_heading: true
      heading_level: 3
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

::: gcn_circular_parser.normalized.Uncertainty
    options:
      show_root_heading: true
      heading_level: 3
      show_source: true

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

