# Propositions

Much of the information in a GCN Circular is qualitative rather than 
quantitative. For example, circulars frequently discuss event 
classifications (e.g., *"we detected a long GRB"*) or relationships between 
sources and events (e.g., *"we suggest this optical transient is a 
counterpart to..."*). The `Proposition` model captures this kind of 
information.

Like [quantities](quantities.md), propositions are attached to 
[subjects](claims.md#gcn_circular_parser.claims.Subject) inside a 
[claim](claims.md#gcn_circular_parser.claims.Claim). Because authors are not 
always certain about their conclusions, each proposition is qualified as either
`asserted` or `uncertain`.

Together, propositions form a small domain-specific language (DSL) that is 
useful for exploring complex circulars or searching across a
large circular corpus. To make this easy, the 
[Parsed](parsing.md#gcn_circular_parser.Parsed) interface provides a few helper 
methods for navigating and filtering them.

::: gcn_circular_parser.claims.Proposition
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: gcn_circular_parser.claims.Qualifier
    options:
      show_bases: true
      show_root_heading: true
      heading_level: 3

::: gcn_circular_parser.claims.Statement
    options:
      show_root_heading: true
      heading_level: 3

::: gcn_circular_parser.claims.Not
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: gcn_circular_parser.claims.Relation
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: gcn_circular_parser.claims.RelationKind
    options:
      show_bases: true
      show_root_heading: true
      heading_level: 3

::: gcn_circular_parser.claims.Classification
    options:
      show_root_heading: true
      heading_level: 3
      unwrap_annotated: true

::: gcn_circular_parser.classifications.SciClass
    options:
      show_source: true
      show_bases: true
      show_root_heading: true
      heading_level: 3

