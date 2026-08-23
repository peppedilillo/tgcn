# Report extraction benchmark

`report_gold.json` is the manually reviewed reference corpus for report
extraction. It contains 35 circulars: 27 development cases for tuning and 8
holdout cases for final comparison.

Each case records the circular number, its split, and the expected normalized
reports. The corresponding source fixture is
`tests/fixtures/<number>_circular.json`.

Labels follow these rules:

- Include numerical results and classifications contributed or corrected by
  the circular's authors.
- Exclude values and labels that are only cited, adopted, or taken from a
  catalog.
- Anchor each report to the smallest inclusive segment range that supplies all
  emitted fields.

Anchor IDs refer to the segments produced by the current circular segmentation
logic. Review affected labels whenever segmentation changes. Treat holdout
cases as sealed during prompt or model tuning, and update gold labels only after
checking them against the source fixture rather than model output.
