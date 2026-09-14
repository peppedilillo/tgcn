# Benchmark corpus

These JSONL files provide circular inputs for accuracy evaluation:

- `dataset/data/benchmark.jsonl` is a deterministic, representative sample selected for
  event and submitter diversity.
- `dataset/data/curated.jsonl` is a disjoint challenge set covering rare and difficult
  extraction behavior.

## Usage

Select a circular exactly with `jq` and send it to any circular command through
standard input:

```shell
jq -c 'select(.circularId == 45035)' benchmarks/dataset/data/*.jsonl | uv run segment -
```

## Curated circulars

| Circular | Motivation |
|---:|---|
| 43712 | Date-from-name event time with unsupported fluence and energy-flux peak distractors. |
| 43740 | Baseline T90 with unsupported fluence and photon peak flux. |
| 43766 | Particle-trigger reclassification of an event initially called a GRB. |
| 43768 | Neutrino classification with an asymmetric rectangular 90% localization. |
| 43769 | Four-vertex, 3-sigma IPN error-box polygon and date-from-event-name timing. |
| 43777 | Stellar-flare classification with precise timing but unsupported energy flux. |
| 43835 | 39-s T90 with unsupported fluence and photon peak flux. |
| 43843 | Circular localization with separate statistical and systematic uncertainties. |
| 43857 | Stellar-flare confirmation supported by approximate evolving magnitudes. |
| 43875 | Mixed detection/upper-limit table with AB magnitudes and relative epochs. |
| 43876 | Contributed AB magnitude and spectroscopic redshift tied to a relative epoch. |
| 43909 | X-ray-flash classification with unsupported fluence and non-T90 duration. |
| 43966 | Retraction replacing a claimed GRB with a solar-flare classification. |
| 43985 | Concise negative-GRB and solar-flare classification without usable event timing. |
| 44027 | Corrected trigger time plus two independently contributed circular localizations. |
| 44053 | Own-data long-GRB and T90 results with unsupported fluence and a cited redshift. |
| 44062 | Stellar-flare confirmation from approximate time-series photometry. |
| 44082 | Source redshift and apparent magnitude amid an unsupported absolute magnitude and uncertain class. |
| 44118 | Baseline T90 with unsupported fluence and photon peak flux. |
| 44120 | Markdown table mixing detections, missing values, limits, and a pre-trigger epoch. |
| 44257 | Short-GRB classification with a very small asymmetric T90. |
| 44266 | 33-s T90 with unsupported fluence and photon peak flux. |
| 44269 | Magnetar X-ray-burst conclusion paired with an asymmetric subsecond T90. |
| 44301 | Tentative afterglow with calendar, relative, and MJD photometry plus a limit. |
| 44336 | Tentative spectroscopic redshift that still counts as a point estimate. |
| 44408 | Own LAT localization and ordinary photon flux beside cited timing and T90. |
| 44423 | Conflicting long-duration and Type-I language with asymmetric T90 and unsupported fluence. |
| 44424 | Short/Type-I conclusion with extended emission, cited localization, T90, and unsupported fluence. |
| 44430 | Statistical circle with a systematic-error mixture and unsupported photon peak flux. |
| 44448 | Konus–GRM annulus requiring null geometry, plus a magnetar-burst conclusion. |
| 44475 | Magnetar burst with event time and unsupported fluence and energy-flux peak. |
| 44514 | Redshift upper bound that must not become a redshift quantity. |
| 44526 | Elliptical localization and rotated rectangular error box represented as a four-vertex polygon. |
| 44565 | Measured redshift with uncertainty plus an intervening system to ignore. |
| 44589 | Two near-infrared magnitudes with separate sequence start times. |
| 44722 | Short-GRB timing with unsupported fluence and energy-flux peak. |
| 44737 | Tentative afterglow with detections, a prior limit, and a competing stellar origin. |
| 44749 | LFBOT classification and localization with a cited, assumed redshift. |
| 44753 | Conditional X-ray-flash conclusion with own results and an externally assumed redshift. |
| 44797 | Five magnitudes and a photometric redshift beside unrelated catalog values. |
| 44814 | X-ray-transient time/localization with unsupported energy peak and average fluxes. |
| 44836 | Correction-only magnitude table whose relative epochs lack an in-circular trigger. |
| 44876 | Supernova classification, host redshift, magnitude, and rejection of a GRB association. |
| 44893 | Coordinate-free 3-sigma IPN/HEALPix probability region requiring null localization geometry. |
| 44931 | Baseline GRB measurements with a cited redshift that must not be extracted. |
| 45035 | Valid time/localization beside a cited redshift, non-T90 duration, and energy peak flux. |
| 45085 | Own galaxy redshift and AGN/LINER conclusion beside catalog photometry. |
| 45099 | AGN candidate explicitly rejected as the neutrino counterpart. |
| 45189 | Spurious-source retraction with magnitude limits and a measured host redshift. |
| 45254 | Stellar-flare conclusion supported by fading excess while a counterpart limit is excluded. |
| 45270 | Possible magnetar association with exact event time and two circular localizations. |
| 45295 | Oversized noisy photometry table, including negative magnitudes, deliberately skipped. |
| 45302 | Own magnitude/redshift plus a possible AGN interpretation and second-galaxy distractor. |
| 45318 | Localization correction plus simultaneous two-band magnitudes at one epoch. |
| 45358 | Tentative magnetar association with localization, event time, and unsupported fluence. |
| 45396 | Eight-row multiband table with absolute dates and an AGN-outburst conclusion. |
| 45406 | Pure upper-limit case with catalog classifications and redshift to ignore. |

## Review quantity annotations

Start the local browser reviewer with explicit input files:

```shell
uv run --group tools breview 44812 \
  --manifest benchmarks/dataset/manifest.jsonl \
  --labels benchmarks/dataset/labels/quantities.astra.9b2ccf5b.jsonl \
  --predictions benchmarks/dataset/predictions/quantities.jsonl
```

Omit the circular ID to open the first manifest entry. The command prints its
local URL and opens a browser; Ctrl-C stops the server. Use `--port` to choose
a port and `--reference-year` to change the normalization year (default 2026).

Filter circulars by dataset or differences, then select label and prediction
quantities to compare. Exact normalized matches take priority over central-value
matches. Ambiguous groups show all candidates. Reported comparisons also reveal
token and source-reference differences hidden by normalization.

The source panel highlights references for the selected side. Label and
prediction segments are kept separate when they differ. The JSON editor supports
adding, duplicating, deleting, reverting, and copying prediction quantities into
the label draft. Copying a prediction appends a quantity; it does not replace the
selected label. All changes remain drafts until saved.

Choose **Validate & preview**, inspect the changes against the source, then
**Save label**. The entire label must satisfy the current quantity schema and
source-token checks. Normalization failures are diagnostics and do not block
saving. These checks cannot establish scientific correctness.

Saving replaces only that circular's quantities in the labels file. Other record
fields and unrelated JSONL lines are preserved. Predictions, source segments, and
the manifest are read-only. If the labels file changes externally, saving reports
a conflict: copy the complete draft JSON before reloading.

Reviewer processes coordinate saves with an advisory sidecar lock beside the
labels file. The sidecar remains on disk when unlocked, so its presence is normal
and does not indicate an active save. Unrelated editors do not honor this lock.

Drafts exist only while the page remains open. The page warns before discarding
unsaved changes; it does not restore drafts after closure. Unknown quantity types
and outdated fields remain inspectable and editable, but every quantity in the
circular must pass the current schema before saving. The current JSON Schema is
available below the editor. Missing label records or unusable label segments are
read-only; existing null quantity lists can be replaced with valid annotations.

The reviewer works from the supplied files and does not call extraction models
or download circulars. No database, frontend build, or automatic commit is needed.

## Development and verification

Shared evaluation code lives in `src/gcn_circular_benchmarks` and is imported as
`gcn_circular_benchmarks`. The distinct package name avoids collisions with
unrelated dependencies that also ship a benchmarks package. Notebooks remain in
`benchmarks/notebooks`; data, labels, predictions, and the manifest live in
`benchmarks/dataset`.

The reviewer uses FastAPI and Uvicorn. Its HTTP transport is separate from pure
inspection, matching, and snapshot-based file operations. Manual comparisons and
edit previews use the same Python diff implementation. A file revision accompanies
validation as well as saving, so an external edit invalidates the draft's baseline.

Install the optional tools dependencies and run the tests:

~~~shell
uv sync --group tools --group benchmarks
uv run --group tools pytest
~~~

Browser tests are opt-in and use temporary annotation files:

~~~shell
uv run --group tools playwright install chromium
uv run --group tools pytest --run-browser
~~~
