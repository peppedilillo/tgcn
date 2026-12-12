# Propositions

Much of the information in a GCN Circular is qualitative rather than 
quantitative. For example, circulars frequently discuss event 
classifications (e.g., *"we detected a long GRB"*) or relationships between 
sources and events (e.g., *"we suggest this optical transient is a 
counterpart to..."*). The `Proposition` model captures this kind of 
information.

Like [quantities](quantities.md), propositions are attached to 
[subjects](claims.md#tgcn.claims.Subject) inside a
[claim](claims.md#tgcn.claims.Claim). Because authors are not
always certain about their conclusions, each proposition is qualified as either
`asserted` or `uncertain`.

Together, propositions form a small grammar that is useful for exploring 
complex circulars or searching across a large circular corpus. To make this 
easy, the [`View`](typed-circulars.md#tgcn.View) interface provides a few helper
methods for navigating and filtering them.

::: tgcn.claims.Proposition
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: tgcn.claims.Qualifier
    options:
      show_bases: true
      show_root_heading: true
      heading_level: 3

::: tgcn.claims.Statement
    options:
      show_root_heading: true
      heading_level: 3

::: tgcn.claims.Not
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: tgcn.claims.Relation
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: tgcn.claims.RelationKind
    options:
      show_bases: true
      show_root_heading: true
      heading_level: 3

::: tgcn.claims.Classification
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: tgcn.classifications.SciClass
    options:
      show_root_heading: true
      heading_level: 3
      show_bases: true
      show_if_no_docstring: true
      filters: ["!^_"]
      members_order: source
      show_attribute_values: true
      separate_signature: false

