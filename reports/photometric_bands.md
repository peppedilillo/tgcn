# Photometric band labels in the benchmark corpus

This inventory covers all 250 unique GCN Circulars selected by
`benchmarks/manifest.jsonl`. Every manifest entry was matched to one raw
Circular body in `benchmarks/data/benchmark.jsonl` or
`benchmarks/data/curated.jsonl` and examined. Counts are numbers of distinct
Circulars with a qualifying use, not numbers of occurrences. The examples are
representative citations; each row has between one and five.

The table catalogs labels as written rather than attempting to equate their
instrumental response curves. Generic words such as *band* and *filter* are not
treated as part of a label. System or instrument qualifiers and embedded forms
are retained in the alternatives column when useful.

| Band label | Alternative forms in corpus | Number of GCNs | Example GCN Circulars |
| ---------- | --------------------------- | -------------: | --------------------- |
| `B` | Component of `E(B-V)` | 2 | GCN 44334, GCN 44797 |
| `Bp` | `Gaia Bp` | 1 | GCN 43715 |
| `C` | Explicitly described as `clear` and `unfiltred` | 8 | GCN 43803, GCN 44127, GCN 44370, GCN 44708, GCN 45221 |
| `c` | — | 1 | GCN 45295 |
| `clear` | `clear band`; `clear (roughly R)` | 12 | GCN 43715, GCN 44062, GCN 44370, GCN 44510, GCN 45149 |
| `CR` | Described as `unfiltered` in the same Circular | 1 | GCN 44592 |
| `g` | `g-band`; `SDSS g`; `ZTF-g`; `A_g` | 19 | GCN 43764, GCN 43947, GCN 44084, GCN 44797, GCN 45380 |
| `g’` | `SDSS g’` | 2 | GCN 43875, GCN 45202 |
| `Hs` | `Hs band`; component of `YJHs` | 1 | GCN 44589 |
| `i` | `i-band`; `SDSS i`; `Sloan i` | 20 | GCN 43857, GCN 44061, GCN 44623, GCN 45189, GCN 45338 |
| `i’` | `SDSS i’` | 1 | GCN 43875 |
| `J` | `J-band`; `near-infrared J`; component of `YJHs` | 9 | GCN 43881, GCN 44163, GCN 44589, GCN 44830, GCN 45406 |
| `Ks` | `Ks band` | 1 | GCN 44061 |
| `L` | `L-band`; `GOTO L-band` | 4 | GCN 44169, GCN 44301, GCN 44737, GCN 45431 |
| `Luminance` | `Luminance band`; `Luminance filter` | 1 | GCN 44438 |
| `o` | `m_o`; `ATLAS orange` | 2 | GCN 44737, GCN 45295 |
| `R` | `R-band`; `R filter`; `M_R`; `clear (roughly R)` | 14 | GCN 43733, GCN 44082, GCN 44339, GCN 44865, GCN 45283 |
| `r` | `r-band`; `SDSS r`; `SDSS-r`; `sdss-r`; `Sloan r`; `ZTF-r`; `A_r` | 62 | GCN 43761, GCN 44067, GCN 44120, GCN 44926, GCN 45396 |
| `r'` | `r’`; `SDSS r'`; `SDSS r’` | 11 | GCN 43750, GCN 43831, GCN 43875, GCN 44191, GCN 45202 |
| `R2` | `R2 magnitudes`; `R2-magnitudes` | 2 | GCN 44563, GCN 44803 |
| `Rc` | `Rc band` | 2 | GCN 44563, GCN 45396 |
| `Red` | `Red band`; `Red filter` | 1 | GCN 44438 |
| `u` | `u-band`; `u band` | 2 | GCN 43947, GCN 44096 |
| `unfiltered` | Misspelled `unfiltred`; truncated `unfiltere` | 10 | GCN 43803, GCN 44592, GCN 44708, GCN 45123 |
| `V` | `A_V`; `M_V`; component of `E(B-V)` | 4 | GCN 44096, GCN 44334, GCN 44797, GCN 45105 |
| `v` | `v band` | 1 | GCN 43947 |
| `VT_B` | `VT_B (400-650 nm)`; `VT_B (400nm-650nm)` | 4 | GCN 44781, GCN 45027, GCN 45268, GCN 45318 |
| `VT_R` | `VT_R (650-1000 nm)`; `VT_R (650nm-1000nm)` | 4 | GCN 44781, GCN 45027, GCN 45268, GCN 45318 |
| `w` | `w-band`; `w band` | 3 | GCN 44139, GCN 44441, GCN 44910 |
| `W1` | Component of WISE color `W1-W2` | 3 | GCN 44120, GCN 45099, GCN 45105 |
| `W2` | Component of WISE color `W1-W2` | 3 | GCN 44120, GCN 45099, GCN 45105 |
| `Y` | `Y-band`; component of `YJHs` | 2 | GCN 44589, GCN 45338 |
| `y` | `y filter`; component of `grizy` | 2 | GCN 43980, GCN 44797 |
| `z` | `z-band`; `SDSS z`; `SDSS-z` | 23 | GCN 43830, GCN 43947, GCN 44530, GCN 45257, GCN 45380 |
| `z’` | `SDSS z’` | 4 | GCN 43831, GCN 43875, GCN 44495, GCN 45303 |

# Ambiguities and normalization decisions

- Capitalization is significant. In particular, `R` and `r`, `Y` and `y`,
  and the distinct `C` and `c` labels were evaluated separately.
  The lower-case `c` row is supported by the ATLAS filter column in GCN 45295;
  it was not expanded to *cyan* because that word does not occur in the
  Circular.
- Unprimed and primed filters are distinct. Straight `r'` and curly `r’` are
  grouped because the difference is typographic; `r` remains separate. The
  corpus uses only the curly form for `g’`, `i’`, and `z’`.
- `R`, `Rc`, `R2`, `r`, and `r'` remain separate. Likewise, `J`, `Hs`, and
  `Ks` are not normalized to their unsuffixed neighbors.
- Compact filter lists were expanded only when their context made the
  components explicit: `ugi`, `vrz`, `gri`, `griz`, `grizy`, and `YJHs`.
  The compact strings are not additional passbands of their own.
- `B` and `V` count when they occur in the color excess `E(B-V)`; `V` also
  occurs in `A_V` and `M_V`. Similarly, `A_g`, `A_r`, `M_R`, `m_o`, and the
  color `W1-W2` establish the corresponding component bands. These are not
  arbitrary single-letter matches.
- `C`, `clear`, `unfiltered`, and `CR` are retained as separate labels because
  clear-band responses are instrument-dependent. Their explicit relationships
  are shown in the alternatives column. The source spellings `unfiltred` and
  `unfiltere` are preserved as variants of `unfiltered` rather than silently
  corrected.
- `L` and `Luminance`, and `R` and `Red`, are separate: the corpus does not
  establish them as identical filters. The phrase *Red camera* in GCN 45105 is
  an instrument description and is not a use of the `Red` filter.
- System-qualified spellings such as `SDSS-r`, `ZTF-g`, and `Gaia Bp` are
  recorded as corpus forms, without asserting that identically lettered
  passbands from different instruments have identical response curves.
- Numerical radio frequencies and X-ray/gamma-ray energy intervals are outside
  this named-filter inventory. The GRB spectral `Band` model, telemetry
  `X-band`, spectroscopic absorption `G band`, redshift `z`, photometric systems
  `AB` and `Vega`, coordinates, and unrelated initials were also excluded.
