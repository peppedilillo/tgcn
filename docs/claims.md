# Claims

In the final stage of the parser, [quantities](quantities.md) and 
[propositions](proposition.md) are assigned to `Subject` models representing 
astrophysical events or sources, and grouped into one `Claim` model or more.
Each claim has a single subject.

Every subject has a unique identifier used to link it to other subjects via 
[relations](proposition.md#gcn_circular_parser.claims.Relation), along with a 
list of `aliases` recording the names used for it in the text. When discussing 
a subject, authors frequently cite earlier circulars where it was mentioned; 
those circular IDs are collected in the subject's `citations` field.

::: gcn_circular_parser.claims.Claim
    options:
      show_root_heading: true
      heading_level: 2
      unwrap_annotated: true
      members: [subject, propositions, quantities]

::: gcn_circular_parser.claims.Subject
    options:
      show_root_heading: true
      heading_level: 2
      unwrap_annotated: true
      show_attribute_values: false
      members: [id, aliases, citations]
