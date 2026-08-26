# GCN quantities formats - V2

# Quantity formats in the development benchmark

## Executive summary

This report audits the complete development split selected by
`benchmarks/manifest.jsonl`: 170 unique circulars, made up of 137 records from
`data/benchmark.jsonl` and 33 from `data/curated.jsonl`. The raw circular bodies
were treated as the source of truth. Existing report labels could not be used
because every entry in `benchmarks/labels/reports.jsonl` is currently `null`.

The audit includes every mention of a quantity represented by `Report`, not
only values that the current extraction prompt would accept. Examples are
therefore marked as contributed, cited, catalog, assumed, superseded, or
currently excluded where that distinction matters. Classifications are outside
the scope of this report because they are categorical rather than quantities.
`Anchor` is also excluded because it is extraction metadata rather than a
source quantity.

The main finding is that all current numeric fields are normalized fields, not
source-preserving fields. Even a decimal value already in the desired unit is
parsed into a `float`, which loses spelling, trailing zeroes, signs on zero, and
scientific notation. More substantial work is also required from the LLM:

- RA and Dec are converted from sexagesimal notation to degrees.
- Angular radii and errors are converted from degrees, arcminutes, or
arcseconds to degrees.
- Percentages and sigma levels are converted to probabilities. The prompt also
turns the words “statistical uncertainty” into an implicit one-sigma value.
- Calendar fragments, MJD, seconds since midnight, and relative times are
combined or converted into UTC datetimes.
- Symmetric errors are duplicated into `error_plus` and `error_minus`;
asymmetric errors are split and sometimes reordered.
- Approximation, bounds, ranges, multi-component systematic errors, and
alternate equivalent representations are usually discarded.
- Annuli, probability maps, magnitude limits, absolute or differential
magnitudes, and redshift bounds cannot be represented directly.

The smallest adequate alternative is a two-stage model. The LLM produces a
source-facing `Report` whose numeric tokens, units, relations, uncertainties,
and notation-specific parts are separate fields. Deterministic code then
produces a `NormalizedReport`. Exact source fragments remain attached for
auditing, but downstream code never has to parse natural-language text.

This requires more structure than a generic source-expression string. Shared
scalar, uncertainty, range, unit, and statistical-level types cover most
quantities. Separate variants are needed only when the parsing procedure is
genuinely different, such as sexagesimal coordinates, MJD, relative times,
time intervals, or a HEALPix map. The LLM labels and copies source parts, but
does no arithmetic, unit conversion, probability conversion, or datetime
construction.

### Audit checks

- All 170 manifest-selected development circulars were joined successfully and
had unique IDs.
- Explicit RA or Dec occurs in 64 circulars.
- Explicit magnitude wording occurs in 66 circulars; additional magnitude
values occur in band-only prose and tables.
- Redshift occurs in 24 circulars after removing `z`band false matches.
- T90 occurs in 26 circulars.
- MJD occurs in 9 circulars; relative time occurs in 84; a calendar time occurs
in 158. These counts include event, observation, cited, and search-window
times.
- GCN 44869 is only a duplicate-submission notice, and GCN 43966 is a
classification-only retraction. They contain no numerical `Report` quantity.

## Per-quantity format catalog

### Localization: RA and Dec

All explicit celestial frames in the split are forms of J2000: `J2000`,
`J2000.0`, or `2000`. The current model does not retain the frame.

#### C1. Decimal degrees

RA and Dec appear as decimal numbers with a shared `deg`, `degree`, or
`degrees` label. The unit may follow each value or the pair.

> `RA = 214.2, Dec = 34.1 (J2000 degrees)`
> 

Examples: GCN 45319, 44599, 43995, 43804, and 43765. These are both contributed
and cited positions. `deg`, `degree`, and `degrees` can share one schema form:
they differ lexically, but each is a decimal angle whose exact unit spelling can
remain in the source expression.

Current representation: the semantic value can be copied without angular
conversion, but parsing to `float` loses the original precision and spelling.
The frame is lost.

#### C2. Decimal degrees with degree symbols

The catalog positions in IceCube circulars use a degree symbol on each value.

> `RA = 60.647° and Dec = 26.267° (J2000)`
> 

Examples: GCN 45294 and 44899. This can use the same decimal-angle form as C1;
the source text keeps the distinction between `°` and `deg`.

Current representation: same as C1.

#### C3. Sexagesimal with unit letters or symbols

RA is an hour angle using hours, minutes, and seconds. Dec uses degrees,
arcminutes, and arcseconds. Both ASCII and typographic unit marks occur.

> `R.A. (J2000) = 15h35m23.71s`
> 
> 
> `Decl. (J2000.0) +04° 03' 10.2"`
> 

Examples: GCN 44649, 44758, 45270, and 44139.

Current representation: the LLM must interpret RA as an hour angle and convert
both coordinates to degrees. The original components and notation are lost.

#### C4. Colon-separated sexagesimal

The same hour-angle and angular components also appear separated by colons.
Signs may be explicit, including a leading plus sign.

> `RA = 11:22:52.1`
> 
> 
> `Dec = -06:13:21.7`
> 

Examples: GCN 44749, 45202, 44530, 44533, and 45105. One apparent typo also
occurs as `10:31:45:49` in GCN 44530; a source-preserving model can retain it
for deterministic validation instead of silently guessing a correction.

Current representation: requires sexagesimal conversion and loses the source
form.

#### C5. Space-separated sexagesimal

IPN and MAXI tables omit the unit letters and use whitespace-separated
components.

> `(14 40 06, -17 23 27) (J2000)`
> 

Examples: GCN 44176, 44526, 44459, and 43769. Context identifies the first
coordinate as an hour angle and the second as degrees.

Current representation: requires the same conversion as C3, plus contextual
interpretation of the components.

#### C6. Parallel decimal and sexagesimal representations

Many circulars explicitly give equivalent forms. Neither is merely an
uncertainty or explanatory aside; both are source representations of the same
coordinate.

> `(R.A., Dec) = (157.881 deg, 2.824 deg) = (10 31 31, +02 49 26) (J2000)`
> 

Examples: GCN 44526, 44176, 44649, 44758, and 44459.

Current representation: forces the extractor to choose or convert to one
degree value. It cannot retain both forms.

### Localization: uncertainty and geometry

#### L1. Point position without a stated uncertainty

Decimal or sexagesimal coordinates sometimes appear without an uncertainty.
For example, GCN 45202 gives `RA 2.97513 (00:11:54.03)` and
`Dec -12.09839 (-12:05:54.2)` for an optical source.

Examples: GCN 45202, 44592, 44960, and 45337.

Current representation: `LocalizationPoint` can represent the semantic point
after coordinate conversion, but not its notation, frame, or parallel forms.

#### L2. Circular radius in degrees, arcminutes, or arcseconds

The central position is followed by one radial value. The wording includes
`statistical uncertainty`, `uncertainty ... in radius`, `error radius`, and
`C.L. radius`. Units observed are degrees, `deg`, arcminutes, `arcmin`,
arcseconds, `arcsec`, and the quote symbol.

> `with a 90% C.L. radius of 43.83 arcseconds`
> 

Examples: GCN 43940, 44649, 44027, 44978, and 44408.

Current representation: `LocalizationCircle` is the right geometry, but the
LLM must convert the radius to degrees and normalize its confidence. It also
loses whether the source called the value an error, uncertainty, or radius.

#### L3. Approximate circular radius

Approximation can apply to the radius itself.

> `uncertainty of about 10 arcsec (radius, 90% C.L. statistical and systematic)`
> 

Examples: GCN 45035. Similar exact `10 arcsec` forms occur in GCN 45250 and
45148.

Current representation: the degree value is representable after conversion,
but `about` is lost.

#### L4. Asymmetric rectangular errors on RA and Dec

Each coordinate carries independent positive and negative angular errors.
Separators vary between slash and comma.

> `RA: 60.47 (+0.91/-0.8 deg 90% PSF containment)`
> 
> 
> `Dec: 26.07 (+0.54/-0.56 deg 90% PSF containment)`
> 

Examples: GCN 45294, 45018, 44899, 44017, and 43768.

Current representation: `LocalizationRectangular` can hold the four magnitudes
after the LLM splits them, converts the units, and removes their signs. It loses
the source grouping and confidence wording.

#### L5. Symmetric coordinate errors in coordinate-native units

Errors may be attached directly to each sexagesimal coordinate. An RA error in
this form is in seconds of time, while a Dec error is angular.

> `RA: 13:38:55.595 +- 0.001`
> 
> 
> `Dec: +33:48:06.12 +- 0.01`
> 

Examples: GCN 43952 and 45105.

Current representation: requires both unit interpretation and conversion. A
single `+-` value must also be duplicated into plus and minus fields.

#### L6. Ellipse with two radii and an oriented axis

The observed ellipses state long and short radii, not full widths. The angle is
defined counterclockwise from north.

> `long and short radii of 0.17 deg and 0.14 deg ... roll angle ... 73.0 deg counterclockwise from the north`
> 

Examples: GCN 44526 and 44176. Both also state an additional `0.1 deg`
systematic uncertainty at 90% containment.

Current representation: `LocalizationElliptical` can store the axes and angle,
but drops the angle reference and additional systematic circle. The current
prompt says to halve stated full widths, but no full-width ellipse was found in
the development split.

#### L7. Polygonal error box

Four ordered corners are given as coordinate pairs. Decimal and sexagesimal
versions may be present together. IPN boxes also state `3 sigma`, area, maximum
dimension, and minimum dimension.

> `Corners: 281.115 ... +17.444 ...` followed by three more vertices
> 

Examples: GCN 43769, 44459, 44526, and 44176.

Current representation: `LocalizationPolygon` can store the vertices after
coordinate conversion. It loses parallel coordinate forms, area and dimension
descriptions, and source sigma notation after probability conversion.

#### L8. Annulus

An annulus is described by a center and a radius with a symmetric error.

> `radius is 39.329 +/- 0.068 deg (3 sigma)`
> 

Example: GCN 44448.

Current representation: no localization variant represents an annulus. The
prompt therefore requires `Localization(value=None)`, which discards the
center, radius, error, and confidence.

#### L9. Probability-map representation

IPN circulars describe a multi-order HEALPix map in units of probability
density. IceCube circulars also refer to a probability distribution and a
multi-order map rather than only the simplified rectangular box.

> `The HEALPix triangulation map is the multi-order HEALPix in units of probability density.`
> 

Examples: GCN 43769, 44459, 45294, 44899, and 43768.

Current representation: there is no map geometry. A polygon or rectangle can
represent a separately printed simplification, but not the map representation
itself.

#### L10. Multi-component statistical and systematic uncertainty

Three forms occur:

- one radius described as including statistical and systematic errors;
- a named systematic term added in quadrature;
- a statistical radius plus a systematic mixture of two Gaussian radii and
weights.

> `systematic error of 2 arcmin added in quadrature`
> 
> 
> `one with a radius of 1.8 degrees (52% contribution) and one ... 4.1 degrees (47% contribution)`
> 

Examples: GCN 44649, 44758, 45270, 44430, and 43804.

Current representation: only one normalized geometry and one confidence float
are available. Separate components, their combination rule, and mixture weights
are lost.

### Localization confidence

#### LC1. Explicit percentage

Observed levels are principally 68% and 90%. Wording includes `confidence`,
`confidence level`, `C.L.`, `containment`, `PSF containment`, and `confidence contour`.

> `68% containment statistical error radius`
> 

Examples: GCN 44408, 44649, 45294, 45018, and 44978.

Current representation: the LLM converts the percentage to a probability
between zero and one. The wording and whether it is a confidence, PSF
containment, or contour statement are lost.

#### LC2. Sigma level

Localization regions use `1-sigma` and `3 sigma`.

> `preliminary, 3 sigma error box`
> 

Examples: GCN 43769, 44459, 44448, 44430, and 43804.

Current representation: the prompt converts sigma to a two-sided,
one-dimensional Gaussian probability. This is a semantic choice, especially
for a two-dimensional sky region, and the source convention is lost.

#### LC3. Implied one sigma

Fermi positions sometimes say only `statistical uncertainty`. The current
prompt assigns one sigma even though the source does not write a level.

> `with a statistical uncertainty of 13.2 degrees`
> 

Examples: GCN 45319, 44599, 43995, 43804, and 43765.

Current representation: requires an LLM-side inference and cannot distinguish
an explicit one-sigma statement from the implied convention.

### Event time

The current `EventTime.value` is an aware UTC `datetime`. Source times are more
varied, and the same formats also occur in `Magnitude.time`.

#### T1. ISO date and time

Forms use `T` between date and time, preserve between zero and three fractional
second digits in this split, and may append `UTC`, parenthesized `(UTC)`, `Z (UTC)`, or no zone.

> `2026-04-28T14:20:35.850 UTC`
> 
> 
> `T0=2026-06-23T02:52:27Z (UTC)`
> 

Examples: GCN 44423, 45035, 44649, 44269, and 44027.

Current representation: parsing to `datetime` loses the exact precision,
separator, and zone spelling. A timezone-less ISO value is treated as UTC by
prompt instruction rather than by information in the source. No numeric UTC
offset was observed in the development split.

#### T2. Numeric calendar date plus clock time

Date and time are separated by whitespace or the word `at`; the zone follows
the time or appears in parentheses.

> `2026-06-16 07:05:27.69`
> 
> 
> `2026-07-28 16:50:26 UTC`
> 

Examples: GCN 44997, 45250, 45123, 44191, and 44565.

Current representation: parsing is required and an absent zone may be assumed
to be UTC.

#### T3. Natural-language calendar order

The clock may precede or follow a day-month-year or year-month-day date.

> `At 02:24:27 UT on 4 Jun 2026`
> 
> 
> `At 05:08:16 UT on 2026 April 22`
> 

Examples: GCN 43804, 44476, 44430, 44526, and 43952.

Current representation: the LLM must reorder and combine the calendar pieces.

#### T4. Date and time on separate lines or columns

IceCube circulars use separate `Date:` and `Time:` lines. Photometry tables
also split date and start time into columns.

> `Date: 26-08-05` / `Time: 14:01:39.70 UT`
> 

Examples: GCN 45294, 45018, 44899, 43768, and 44438.

Current representation: the LLM must recombine fields. The two-digit year also
requires interpretation.

#### T5. Seconds since midnight UT plus a clock equivalent

Konus and IPN circulars use a seconds-of-day count, often with a parenthetical
clock value. The date may be nearby or only available from the event name.

> `T0=12085.625 s UT (03:21:25.625)`
> 

Examples: GCN 44967, 44881, 44286, 44722, and 43769.

Current representation: requires division and date inference. The prompt
explicitly refuses MET and GPS, but neither representation was found in this
development split.

#### T6. MJD

MJD appears as a decimal value, with `start` or `mid` semantics in table
headings or prose.

> `MJD (mid) 61132.590`
> 

Examples: GCN 44191, 43764, 44344, 44772, and 45295.

Current representation: the LLM converts MJD to a UTC datetime and loses the
MJD spelling and whether the source called it a start or midpoint.

#### T7. Relative time

Offsets are measured from `T0`, a trigger, detection, discovery, or notice.
Units include seconds, minutes, hours, and days. Forms include `T0+14.5`,
`T-T0 = 178 s`, `1.283 h`, `3.84 days after trigger`, and signed values before
the trigger.

> `+0.23 h and +1.3 h post-trigger`
> 

Examples: GCN 44737, 44169, 45027, 43715, and 44695.

Current representation: magnitude extraction calculates an absolute datetime
when an exact reference is available. This loses the source reference and
offset. Event-time extraction rejects relative values.

#### T8. Time interval

Absolute or relative start and end values describe an observation or search
window.

> `from 2026-03-17 07:56:51 to 10:00:54 UTC`
> 
> 
> `T0-20.5 s to T0+4.5 s`
> 

Examples: GCN 44037, 45049, 44749, 45142, and 44758.

Current representation: a single datetime cannot preserve an interval. For
magnitudes, the prompt chooses a start or computes a midpoint, which is a
lossy transformation.

#### T9. Approximate, corrected, and malformed forms

Approximation applies to absolute or relative values. Corrected circulars may
state both the wrong and right value. The corpus also contains malformed input
such as `2025-11-13T17:37:28.512ZZ`.

Examples: GCN 44027 (corrected), 43769 (`about 64148 s UT`), 43925
(`~8.88` hours), and 44679 (`ZZ`).

Current representation: approximation and the original form are lost. A
malformed value must be guessed or omitted instead of being preserved for a
deterministic validator.

### Magnitude

#### M1. Point value without uncertainty

A value appears after a band and equals sign, in a table cell, or in prose.
The system may be stated elsewhere.

> `r = 18.85`
> 

Examples: GCN 44592, 44120, 44191, and 45189. Some are detections and some are
limits identified only by a heading or surrounding sentence.

Current representation: an apparent point value is representable as a float,
but its precision and contextual relation are lost.

#### M2. Symmetric uncertainty inline

`+/-`, `±`, and spacing variants such as `+/ -` occur. Parentheses may enclose
the system rather than the error.

> `r = 19.30 ± 0.05 (AB)`
> 

Examples: GCN 44565, 44695, 43764, 44589, and 44737. These surface variants can
share one representation because the exact complete expression is retained.

Current representation: the LLM must split the expression and duplicate the
single uncertainty into `error_plus` and `error_minus`.

#### M3. Value and error in separate columns

Tables may put magnitude and error in distinct fields.

> `Magnitude 20.14 | Error 0.15`
> 

Examples: GCN 44120, 44592, 43733, 44803, and 45295.

Current representation: the LLM recombines columns and duplicates the error.
`n/d`, `--`, and separate limiting-magnitude columns also require row-level
interpretation.

#### M4. Approximate point or evolution range

Approximation is written with `~`, `approximately`, or prose. A sequence can be
summarized by two approximate endpoints.

> `r~18.7 AB mag`
> 
> 
> `decline from ~13.8 to ~15.4 mag in g-band`
> 

Examples: GCN 44104, 44438, 43857, and 44533.

Current representation: a single approximate point can be coerced to a float,
but the approximation is lost. A range or evolution cannot be represented by
one `Magnitude` without decomposition.

#### M5. Explicit inequality limit

Because larger magnitudes are fainter, upper-limit prose commonly accompanies
a `>` relation. The relation is explicit in the value or table cell.

> `g > 22.25`
> 

Examples: GCN 45202, 45274, 43875, 43947, and 44772.

Current representation: limits are excluded by the prompt and there is no
relation field.

#### M6. Limit stated only by context

The number itself may use `=` or no operator. A heading or sentence supplies
`upper limit`, `limiting magnitude`, `depth`, `down to`, or `U.L.`. Significance
is often 3 or 5 sigma.

> `5-sigma upper limit: J = 19.37 mag (AB)`
> 

Examples: GCN 45335, 44441, 44344, 45189, and 43733.

Current representation: excluded. Turning this into a physical `>` relation
would itself be a semantic conversion; the alternative model should preserve
both the written expression and the fact that the source calls it a limit.

#### M7. Absolute, differential, color, and rate values

The source contains magnitude-like quantities that are not apparent point
measurements:

- absolute magnitude: `M_V ~ -19.7`;
- change: `faded by approximately 0.18 AB mag`;
- color: `W1-W2=0.2`;
- rate: `0.7 mag per day`;
- per-band changes: `decreasing 0.9, 0.5 and 0.4 mag in g, r and i`.

Examples: GCN 44096, 44328, 44120, and 44056.

Current representation: the prompt excludes absolute magnitudes and colors,
and the schema has no field identifying difference or rate. Treating them as
ordinary apparent magnitudes would be incorrect.

#### M8. Signed forced-photometry convention

ATLAS reports magnitude values with a negative sign when the fitted flux is
negative. This is a data convention, not an extremely bright physical
magnitude. Zero also occurs.

> `61203.260575 -18.648 0.712 -126.0 ...`
> 

Example: GCN 45295.

Current representation: a negative float is accepted, but the meaning of the
sign is lost. The current prompt deliberately skips this oversized table.

#### M9. Composite values

Several bands or epochs can share one sentence, system statement, or timing
statement.

> `J = 19.64 ± 0.16, Hs = 19.42 ± 0.24`
> 

Examples: GCN 44589, 44737, 45027, 43980, and 43796.

Current representation: one report per measurement is adequate, but the LLM
must distribute shared system and timing context and correctly pair each value
with its band and time.

#### Magnitude band and system forms

Observed band labels include `u`, `v`, `g`, `r`, `i`, `z`, `y`, their straight
and curly prime variants, `R`, `I`, `J`, `H`, `Hs`, `K`, `Ks`, `Y`, `C`, `CR`,
`L`, `Luminance`, `Red`, `VT_B`, `VT_R`, and ATLAS `o` and `c`. These are names,
not units, and should remain verbatim. The current free-string `band` can do
this, apart from stripping outer whitespace.

Systems are explicit `AB`, explicit `Vega`, `AB-equivalent`, or unstated.
Examples of Vega are GCN 45347 and 44339; `AB-equivalent` occurs in GCN 44438.
The current `Literal["AB", "Vega"]` cannot preserve `AB-equivalent`.

#### Magnitude time forms

Magnitude times use T1-T9 above. The most important semantic distinctions are
start, midpoint, median, an observing interval, and a relative epoch. A row may
provide calendar time, MJD, and relative time together. Examples include GCN
44191, 43764, 44592, 44737, and 45295.

Current representation: one UTC datetime cannot preserve these parallel forms
or their start/midpoint semantics. Converting a relative epoch, converting MJD,
or calculating a midpoint is LLM-side normalization.

### Redshift

#### R1. Point estimate

The common forms are `z = value`, `z=value`, `redshift z = value`, and
`redshift of value`.

> `redshift z = 2.714`
> 

Examples: GCN 43876, 44368, 45256, 45283, and 44336.

Current representation: semantically representable as a float, but exact
precision and spacing are lost.

#### R2. Approximate point estimate

Approximation uses `~`, `≈`, or tentative/likely prose.

> `z ~ 0.80`
> 
> 
> `photo-z ≈ 0.11`
> 

Examples: GCN 44736 and 43980. Tentative or likely point values also occur in
GCN 44336, 44695, and 44749.

Current representation: the float can hold the central value, but approximation
and the qualifier are lost.

#### R3. Symmetric uncertainty

The uncertainty may follow `z`, `redshift of`, or `photo-z`, with spacing
variants of `+/-`.

> `redshift of 2.006 +/- 0.001`
> 

Examples: GCN 44565, 45189, 45202, 45105, and 44530.

Current representation: the LLM must split and duplicate the error. The schema
does not retain photometric versus spectroscopic method.

#### R4. Explicit upper or lower bound

Bounds use `<`, `>`, or `≥`.

> `redshift z < 1.95`
> 
> 
> `it has to be at z ≥ 0.7`
> 

Examples: GCN 44514, 44695, and 43981.

Current representation: bounds are excluded and cannot be stored.

#### R5. Point described as a limit plus a second bound

A value can be reported as the likely redshift while the prose says it is
strictly a lower limit and gives a separate upper limit.

> `z=2.28 ... strictly speaking a lower limit ... z < 2.75`
> 

Example: GCN 44695.

Current representation: emitting only `2.28` drops both the lower-limit meaning
and upper constraint. Omitting it drops the authors’ preferred estimate.

#### R6. Contextual kinds

Observed values are spectroscopic, photometric, tentative, likely, assumed,
cited, catalog, host/source, or intervening-system redshifts. For example, GCN
44565 gives both the GRB redshift and an intervening `z = 1.437`; GCN 45035 fixes
an assumed/cited `z = 0.703`; GCN 45105 gives a catalog photometric redshift.

Current representation: extraction policy decides which values to omit, but
the `Redshift` model cannot record method or qualifier. This is a semantic loss
even when no numeric conversion occurs.

### T90

All observed T90 durations use `s` or `seconds`; no other duration unit was
found. Energy bands are often stated and affect the meaning of T90, but the
current model does not store them.

#### D1. Point duration

> `T_90 = 86 s`
> 

Examples: GCN 44053 and the cited catalog value in GCN 44408.

Current representation: the value is semantically copyable because seconds
are assumed, but the exact spelling and explicit unit are lost.

#### D2. Approximate duration

`about`, `approximately`, and `~` occur.

> `duration (T90) of about 19 s`
> 

Examples: GCN 45181, 44273, 45161, 45211, and 43835.

Current representation: approximation is lost.

#### D3. Symmetric uncertainty

The source uses `+/-` or `±`, sometimes together with approximation.

> `T90 = 0.42 ± 0.08 s`
> 

Examples: GCN 43710, 45347, 44504, 44018, and 44940.

Current representation: the LLM must duplicate the uncertainty into plus and
minus fields. Approximation, where present, is lost.

#### D4. Asymmetric uncertainty

Observed forms are `+a/-b`, `(+a, -b)`, and reversed `(-a/+b)`.

> `T90 of 21.5 +2.5/-10.0 s`
> 
> 
> `T90 duration of about 18 (-6/+10) s`
> 

Examples: GCN 45174, 44997, 44270, 44504, and 44423.

Current representation: the LLM must split signs and reorder the reversed
form into positive and negative fields.

#### D5. Shared unit or context in a composite sentence

T90 can be paired with T50, or two instruments can report separate T90 values.
The unit may appear only after both values.

> `T90 and T50 ... 13.4 +/- 0.9 s and 7.1 +/- 0.6 s ... respectively`
> 

Examples: GCN 45347, 44997, 44608, and 44504.

Current representation: separate T90 reports are adequate, but the LLM must
pair values and distribute shared unit and energy-band context. The energy band
and any statement that all errors are at 68% confidence are lost.

## Cross-cutting representation patterns

### Numeric spelling is information

The split uses integers, decimals with meaningful trailing zeroes, explicit
signs, signed zero, and scientific notation. Each number is therefore stored
as a validated `NumericToken`, not as a `float`. Deterministic code can parse
the token with `Decimal` without losing its source spelling.

### Syntax and source meaning are separate

The written operator and the source’s description do not always agree. For
example, `J = 19.37` may be called an upper limit. A scalar therefore records
both its written comparison and whether the source calls it a measurement,
upper limit, or lower limit. Downstream magnitude rules can then interpret the
limit direction without reading the source sentence again.

### Uncertainty is structured but not normalized

A symmetric error is stored once. An asymmetric error stores the positive and
negative tokens in semantic fields while preserving their signs and original
order in `raw`. This covers inline and separate-column errors without asking
the LLM to duplicate, reorder, or convert them.

### Exact text is evidence, not parser input

Every value keeps the shortest useful source fragment in `raw`. All information
needed for parsing also has a typed field. A normalizer must never inspect
`raw`; it is retained for audits, display, and error reports only.

### Confidence is not always a probability

Percent, sigma, confidence, containment, PSF containment, contour, and limit
significance have different meanings. They share a `StatisticalLevel` union,
but sigma remains sigma unless a later policy supplies the required statistical
model. Wording such as `statistical uncertainty` with no written level is
represented explicitly and is not silently changed to one sigma.

### Equivalent representations stay paired

Parallel coordinate forms are lists of complete RA/Dec pairs, rather than
independent RA and Dec lists that could be paired incorrectly. Parallel time
forms use the same pattern. A localization can also have several region
representations, such as a polygon and a HEALPix probability map.

### Different time systems need different parsers

Calendar, MJD, seconds-since-midnight, relative, interval, and correction forms
are discriminated variants. Each variant contains the components and context
references its parser needs. Missing context and malformed source values remain
representable, but normalization returns an issue instead of guessing.

## Maximal reference model

The model below records every parsing-distinct catalog case. It is retained as
a reference for future expansion, but it is intentionally broader than the v1
model in `gcn_circular_parser/reports.py`. V1 follows `REPORTS_PROMPT` and omits
map-only regions, detailed systematic mixtures, magnitude evolution, and other
excluded quantities. Apparent-magnitude upper limits and redshift bounds use a
semantic report role alongside the written numeric relation. Deterministic
normalization is implemented separately in
`gcn_circular_parser/normalization.py`.

```python
from typing import Annotated, Literal

from pydantic import Field

NumericText = Annotated[
    str,
    Field(pattern=r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$"),
]

class NumericToken(_Model):
    """One number copied exactly from the source."""

    text: NumericText

class SourceUnit(_Model): # rename to units
    """A source unit and its unambiguous meaning."""

    text: str | None
    kind: Literal[
        "degree",
        "arcminute",
        "arcsecond",
        "second_of_time", # rename second_time
        "second",         # rename second_angular
        "minute",
        "hour",
        "day",
        "magnitude",
        "kiloelectronvolt",
        "square_arcminute",
        "percent",
        "dimensionless",
    ]
    source: Literal[      # we can likely remove this
        "explicit",
        "shared",
        "coordinate_convention",
        "quantity_convention",
    ]

class SymmetricUncertainty(_Model):
    kind: Literal["symmetric"]
    raw: str
    value: NumericToken

class AsymmetricUncertainty(_Model):
    kind: Literal["asymmetric"]
    raw: str
    positive: NumericToken
    negative: NumericToken

Uncertainty = Annotated[
    SymmetricUncertainty | AsymmetricUncertainty,
    Field(discriminator="kind"),
]

class ScalarValue(_Model):
    """One source scalar, before parsing or conversion."""

    kind: Literal["scalar"] = "scalar"
    raw: str
    value: NumericToken
    unit: SourceUnit
    qualifier: Literal["exact", "approximate"] = "exact"
    comparison: Literal[
        "not_written",
        "equal",
        "less_than",
        "less_or_equal",
        "greater_than",
        "greater_or_equal",
    ] = "not_written"
    reported_role: Literal[
        "measurement",
        "upper_limit",
        "lower_limit",
    ] = "measurement"
    uncertainty: Uncertainty | None = None

class NumericRange(_Model):
    """Two source values that form a range or an ordered evolution."""

    kind: Literal["range"] = "range"
    raw: str
    start: ScalarValue
    end: ScalarValue
    # `evolution` is intended to cover expression like
    # > magnitude declined from r ~ .. to r ~ ...
    # consider removing
    ordering: Literal["interval", "evolution"]
    # maybe not needed since ScalarValue are qualified to?
    qualifier: Literal["exact", "approximate"] = "exact"

NumericValue = Annotated[
    ScalarValue | NumericRange,
    Field(discriminator="kind"),
]

class PercentLevel(_Model):
    kind: Literal["percent"]
    raw: str
    value: NumericToken
    # maybe remove
    meaning: Literal[
        "confidence",
        "containment",
        "psf_containment",
        # maybe project this word choice onto `containment`
        # as a prompt rule
        "confidence_contour",
        "uncertainty_confidence",
    ]

class SigmaLevel(_Model):
    kind: Literal["sigma"]
    raw: str
    value: NumericToken
    # maybe remove
    meaning: Literal[
        "confidence",
        "containment",
        "uncertainty_confidence",
        "limit_significance",
    ]

class UnstatedLevel(_Model):
    kind: Literal["unstated"]
    raw: str
    meaning: Literal["statistical_uncertainty"]

StatisticalLevel = Annotated[
    PercentLevel | SigmaLevel | UnstatedLevel,
    Field(discriminator="kind"),
]

class CoordinateFrame(_Model):
    raw: str
    kind: Literal["j2000"]

class DecimalCoordinatePair(_Model):
    notation: Literal["decimal"]
    raw: str
    ra: ScalarValue
    dec: ScalarValue

class SexagesimalCoordinate(_Model):
    """Ordered source components; RA and Dec give them their meaning."""

    raw: str
    sign: Literal["+", "-"] | None
    components: Annotated[list[NumericToken], Field(min_length=2)]

class SexagesimalCoordinatePair(_Model):
    notation: Literal["sexagesimal"]
    raw: str
    ra: SexagesimalCoordinate
    dec: SexagesimalCoordinate

CoordinatePair = Annotated[
    DecimalCoordinatePair | SexagesimalCoordinatePair,
    Field(discriminator="notation"),
]

class SkyPosition(_Model):
    """All written representations of one equatorial position."""

    representations: Annotated[list[CoordinatePair], Field(min_length=1)]
    frame: CoordinateFrame | None

class CoordinateAxisError(_Model):
    raw: str
    unit: SourceUnit
    uncertainty: Uncertainty

class RadialErrorComponent(_Model):
    """One reported statistical or systematic radial component."""

    raw: str
    radius: ScalarValue
    # why unspecified instead of None?
    role: Literal["statistical", "systematic", "combined", "unspecified"]
    # maybe remove
    relation_to_primary: Literal[
        "added_in_quadrature",
        "additional_region",
        "mixture_component",
    ]
    # why unspecified instead of None?
    profile: Literal["gaussian", "unspecified"] = "unspecified"
    weight: ScalarValue | None = None
    level: StatisticalLevel | None = None

class PositionAngle(_Model):
    raw: str
    angle: ScalarValue
    zero_direction: Literal["north"]
    rotation: Literal["counterclockwise"]

LocalizationErrorRole = Literal[
    "statistical",
    "systematic",
    "combined",
    "unspecified",
]

class LocalizationPoint(_Model):
    kind: Literal["point"]
    position: SkyPosition

class LocalizationCircle(_Model):
    kind: Literal["circle"]
    position: SkyPosition
    radius: ScalarValue
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None
    additional_components: list[RadialErrorComponent] = []

class LocalizationRectangle(_Model):
    kind: Literal["rectangle"]
    position: SkyPosition
    ra_error: CoordinateAxisError
    dec_error: CoordinateAxisError
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None

class LocalizationEllipse(_Model):
    kind: Literal["ellipse"]
    position: SkyPosition
    semi_major: ScalarValue
    semi_minor: ScalarValue
    position_angle: PositionAngle | None
    error_role: LocalizationErrorRole
    level: StatisticalLevel | None
    additional_components: list[RadialErrorComponent] = []

class LocalizationPolygon(_Model):
    kind: Literal["polygon"]
    center: SkyPosition | None
    vertices: Annotated[list[SkyPosition], Field(min_length=3)]
    level: StatisticalLevel | None
    area: ScalarValue | None
    maximum_dimension: ScalarValue | None
    minimum_dimension: ScalarValue | None

class LocalizationAnnulus(_Model):
    kind: Literal["annulus"]
    center: SkyPosition
    radius: ScalarValue
    level: StatisticalLevel | None

class LocalizationMap(_Model):
    kind: Literal["map"]
    raw: str
    pixelization: Literal["healpix"]
    ordering: Literal["multi_order"]
    values: Literal["probability_density"]
    links: list[str] = []
    level: StatisticalLevel | None = None

LocalizationRepresentation = Annotated[
    LocalizationPoint
    | LocalizationCircle
    | LocalizationRectangle
    | LocalizationEllipse
    | LocalizationPolygon
    | LocalizationAnnulus
    | LocalizationMap,
    Field(discriminator="kind"),
]

class Localization(_Model):
    type: Literal["localization"] = "localization"
    value: Annotated[
        list[LocalizationRepresentation],
        Field(min_length=1),
    ]
    anchor: Anchor

class MonthToken(_Model):
    text: str
    kind: Literal["number", "name"]

class CalendarDate(_Model):
    raw: str
    year: NumericToken
    year_form: Literal["two_digit", "four_digit"]
    month: MonthToken
    day: NumericToken

class ClockTime(_Model):
    raw: str
    hour: NumericToken
    minute: NumericToken
    second: NumericToken

class SourceTimeZone(_Model):
    text: str | None
    kind: Literal["utc", "unstated", "unrecognized"]

TimeRole = Literal[
    "instant",
    "trigger",
    "detection",
    "occurrence",
    "start",
    "midpoint",
    "median",
    "peak",
]

class CalendarInstant(_Model):
    kind: Literal["calendar"]
    raw: str
    date: CalendarDate | None
    clock: ClockTime
    zone: SourceTimeZone
    role: TimeRole
    qualifier: Literal["exact", "approximate"] = "exact"

class MjdInstant(_Model):
    kind: Literal["mjd"]
    raw: str
    value: NumericToken
    scale: Literal["utc", "unstated"]
    role: Literal["instant", "start", "midpoint", "median"]
    qualifier: Literal["exact", "approximate"] = "exact"

class SecondsOfDayInstant(_Model):
    kind: Literal["seconds_of_day"]
    raw: str
    value: ScalarValue
    date: CalendarDate | None
    zone: SourceTimeZone
    clock_equivalent: ClockTime | None
    role: TimeRole

class TimeReference(_Model):
    raw: str
    kind: Literal[
        "t0",
        "trigger",
        "detection",
        "discovery",
        "notice",
    ]

class RelativeInstant(_Model):
    kind: Literal["relative"]
    raw: str
    offset: ScalarValue
    direction: Literal["signed", "before", "after"]
    reference: TimeReference
    role: TimeRole

TimeInstant = Annotated[
    CalendarInstant | MjdInstant | SecondsOfDayInstant | RelativeInstant,
    Field(discriminator="kind"),
]

class TimeInterval(_Model):
    kind: Literal["interval"]
    raw: str
    start: TimeInstant
    end: TimeInstant
    shared_date: CalendarDate | None = None
    shared_zone: SourceTimeZone | None = None
    role: Literal["observation", "search_window"]
    qualifier: Literal["exact", "approximate"] = "exact"

class TimeCorrection(_Model):
    kind: Literal["correction"]
    raw: str
    superseded: TimeInstant
    replacement: TimeInstant

TimeExpression = Annotated[
    CalendarInstant
    | MjdInstant
    | SecondsOfDayInstant
    | RelativeInstant
    | TimeInterval
    | TimeCorrection,
    Field(discriminator="kind"),
]

class TimeRepresentations(_Model):
    """All written representations of one semantic time or interval."""

    values: Annotated[list[TimeExpression], Field(min_length=1)]

class EventTime(_Model):
    type: Literal["event_time"] = "event_time"
    value: TimeRepresentations
    anchor: Anchor

class PhotometricSystem(_Model):
    raw: str
    kind: Literal["ab", "vega", "ab_equivalent"]

class MagnitudeConvention(_Model):
    raw: str
    kind: Literal["negative_sign_marks_negative_flux"]

class Magnitude(_Model):
    type: Literal["magnitude"] = "magnitude"
    value: NumericValue
    measurement_kind: Literal[
        "apparent",
        "absolute",
        "difference",
        "rate",
    ]
    band: str | None
    reference_band: str | None
    system: PhotometricSystem | None
    time: TimeRepresentations | None
    statistical_level: StatisticalLevel | None
    rate_period: SourceUnit | None
    convention: MagnitudeConvention | None
    anchor: Anchor

class RedshiftStatement(_Model):
    role: Literal["measurement", "preferred_estimate", "constraint"]
    value: ScalarValue

class Redshift(_Model):
    type: Literal["redshift"] = "redshift"
    values: Annotated[list[RedshiftStatement], Field(min_length=1)]
    method: Literal["spectroscopic", "photometric", "unspecified"]
    certainty: Literal["stated", "tentative", "likely"]
    provenance: Literal["contributed", "assumed", "cited", "catalog"]
    subject: Literal["source", "host", "transient", "intervening_system"]
    context_raw: str | None
    anchor: Anchor

class T90(_Model):
    type: Literal["t90"] = "t90"
    value: ScalarValue
    energy_band: NumericRange | None
    statistical_level: StatisticalLevel | None
    anchor: Anchor

Report = (
    Localization
    | Classification
    | EventTime
    | Magnitude
    | Redshift
    | T90
)
```

The few open strings above are labels or evidence, not parser inputs. Band
names must remain open because the split contains many instrument-specific
names. For a color, `band` and `reference_band` store the ordered subtraction;
for example, `W1-W2` becomes `band="W1"` and `reference_band="W2"`.
`context_raw` and every `raw` field explain a semantic label but are never
needed to calculate a value. List defaults may use `Field(default_factory=list)`
in production code.

Parent-model validation restricts units by field: coordinate sizes are angular;
RA coordinate-native errors may use seconds of time; magnitude values use
magnitudes; magnitude rate periods use time; redshift is dimensionless; T90 is
in seconds; T90 energy bands are in keV; and mixture weights are percentages.
The unit remains explicit in each `ScalarValue`, even when its source is a
shared heading or a quantity convention.

### Why these types are the minimum adequate set

`NumericToken`, `SourceUnit`, `ScalarValue`, the two uncertainty types,
`NumericRange`, and `StatisticalLevel` are shared across all report kinds. They
replace quantity-specific point, error, limit, confidence, and range classes.

Coordinates and times have separate variants because their component rules are
different. A notation tag plus an opaque string would still require a heuristic
parser. Complete coordinate pairs prevent incorrect pairing of parallel RA and
Dec forms. Complete time variants state which parser and context are required.

The analytic localization variants match genuinely different geometries.
`RadialErrorComponent` is shared by the additional circle on an ellipse, a
quadrature-added systematic term, and a Gaussian mixture. A list of localization
representations is required because an analytic region and a map can both be
reported for the same localization. Independently contributed positions still
produce separate `Localization` reports.

Magnitude, redshift, and T90 reuse the shared numeric types. Their remaining
fields describe domain meaning that changes downstream behavior: magnitude
kind and sign convention, redshift method and subject, and the T90 energy band.

### Deterministic normalization contract

Normalization has a separate input context and never mutates or replaces the
source report:

```python
normalize(
    report: Report,
    context: NormalizationContext,
) -> NormalizationResult[NormalizedReport]
```

`NormalizationContext` supplies the circular date, event ID, named exact times
such as `T0` or the trigger, and any policies for an unstated timezone or MJD
time scale.
`NormalizationResult` retains the source report, an optional normalized report,
and structured issues.

`NormalizedReport` mirrors the semantic report variants but uses `Decimal`
values and canonical units: degrees for angles, seconds for durations, and UTC
instants where time context is complete. It keeps ranges, bounds, uncertainty
shape, and statistical-level kind rather than forcing every result into one
number. The source `Report` remains attached as provenance.

The normalizer follows these rules:

- parse `NumericToken.text` with `Decimal`;
- convert units only from `SourceUnit.kind`;
- let a scalar uncertainty inherit its scalar’s unit, while a coordinate-axis
uncertainty uses `CoordinateAxisError.unit`;
- convert sexagesimal RA as an hour angle and Dec as an angle;
- accept two or three sexagesimal components and reject the observed
four-component typo without trying to repair it;
- parse a numeric or named `MonthToken` with a fixed calendar lookup;
- expand a two-digit year using the circular date’s century;
- use `TimeInterval.shared_date` for a date-less interval endpoint;
- for seconds since midnight with no date, use an unambiguous date-bearing
event ID, otherwise return a missing-date issue;
- leave an unstated timezone unresolved unless the context explicitly provides
a default;
- leave an unstated MJD scale unresolved unless the context explicitly provides
a default;
- resolve relative times only from the named reference in the context;
- preserve approximation, comparisons, limits, ranges, and error shape;
- keep sigma as sigma unless an explicit statistical policy converts it; and
- return an issue for an unrecognized zone, missing context, invalid component,
or inconsistent parallel representation.

The unit map is closed and mechanical:

| `SourceUnit.kind` | Canonical value |
| --- | --- |
| `degree` | degrees, unchanged |
| `arcminute` | degrees, divide by 60 |
| `arcsecond` | degrees, divide by 3600 |
| `second_of_time` | RA degrees, multiply by 15/3600 |
| `second`, `minute`, `hour`, `day` | seconds, using 1, 60, 3600, or 86400 |
| `magnitude` | magnitudes, unchanged |
| `kiloelectronvolt` | keV, unchanged |
| `square_arcminute` | square degrees, divide by 3600 |
| `percent` | a fraction when requested, divide by 100 |
| `dimensionless` | unchanged |

For sexagesimal coordinates, missing seconds mean zero. The deterministic
formulas are `RA = 15 * (hours + minutes/60 + seconds/3600)` and
`Dec = sign * (degrees + minutes/60 + seconds/3600)`. The declination sign
applies to the complete value.

### Example source values

Parallel coordinates retain complete pairs:

```json
{
  "representations": [
    {
      "notation": "decimal",
      "raw": "(157.881 deg, 2.824 deg)",
      "ra": {
        "kind": "scalar",
        "raw": "157.881 deg",
        "value": {"text": "157.881"},
        "unit": {"text": "deg", "kind": "degree", "source": "explicit"}
      },
      "dec": {
        "kind": "scalar",
        "raw": "2.824 deg",
        "value": {"text": "2.824"},
        "unit": {"text": "deg", "kind": "degree", "source": "explicit"}
      }
    },
    {
      "notation": "sexagesimal",
      "raw": "(10 31 31, +02 49 26)",
      "ra": {
        "raw": "10 31 31",
        "sign": null,
        "components": [
          {"text": "10"}, {"text": "31"}, {"text": "31"}
        ]
      },
      "dec": {
        "raw": "+02 49 26",
        "sign": "+",
        "components": [
          {"text": "02"}, {"text": "49"}, {"text": "26"}
        ]
      }
    }
  ],
  "frame": {"raw": "(J2000)", "kind": "j2000"}
}
```

Fields with model defaults are omitted from this example.

A contextual magnitude limit keeps syntax and source meaning separate:

```json
{
  "kind": "scalar",
  "raw": "J = 19.37 mag",
  "value": {"text": "19.37"},
  "unit": {"text": "mag", "kind": "magnitude", "source": "explicit"},
  "comparison": "equal",
  "reported_role": "upper_limit",
  "qualifier": "exact",
  "uncertainty": null
}
```

The redshift in GCN 44695 becomes three statements: a preferred point at
`2.28`, a lower-bound constraint at `2.28` whose written comparison is `equal`,
and an upper-bound constraint at `2.75` whose comparison is `less_than`. No
prose must be re-read to intersect the bounds.

The other parsing-distinct cases use the same fields:

- GCN 44649 has a combined circle and a systematic radial component whose
`relation_to_primary` is `added_in_quadrature`.
- GCN 44430 has a statistical circle and two systematic radial components.
Each component has `profile="gaussian"`,
`relation_to_primary="mixture_component"`, and its own percent weight.
- GCN 44459 stores the polygon and the multi-order HEALPix map as two entries
in the same localization value list.
- GCN 44027 stores the incorrect and corrected trigger times in
`TimeCorrection`; GCN 44679 stores `ZZ` as an unrecognized zone.
- The reversed T90 error `(-6/+10)` stores `6` in `negative`, `+10` in
`positive`, and keeps the original order in `raw`.

## Mapping and coverage check

Every row below answers the question: can downstream code choose the correct
parser and conversion using the structured value alone?

| Format | Structured representation | Deterministic downstream action |
| --- | --- | --- |
| C1 decimal degrees | `DecimalCoordinatePair`; degree `SourceUnit` | Parse both tokens and convert the declared unit. |
| C2 degree symbols | Same as C1; unit text is `°` | Use unit kind `degree`; retain the symbol only as evidence. |
| C3 unit-letter sexagesimal | `SexagesimalCoordinatePair` with ordered components | Convert RA components as hours and Dec components as degrees. |
| C4 colon sexagesimal | Same structured components as C3 | The separator is irrelevant to conversion; reject four components. |
| C5 space sexagesimal | Same structured components as C3 | Axis fields supply hour-angle versus degree meaning. |
| C6 parallel forms | Two complete pairs in `SkyPosition.representations` | Normalize both pairs and compare at their printed precision. |
| `J2000`, `J2000.0`, and `2000` frames | `CoordinateFrame` with exact `raw` and `kind="j2000"` | Use the declared J2000 frame without parsing its spelling. |
| L1 point | `LocalizationPoint` | Normalize its position; do not invent an uncertainty. |
| L2 circular radius | `LocalizationCircle.radius` with angular unit | Convert the radius from degrees, arcminutes, or arcseconds. |
| L3 approximate radius | Circle radius with `qualifier="approximate"` | Convert the number and retain approximation. |
| L4 asymmetric coordinate errors | `LocalizationRectangle` with two asymmetric axis errors | Convert each signed side using its declared angular unit. |
| L5 coordinate-native symmetric errors | Symmetric axis errors with `second_of_time` for RA and `arcsecond` for Dec | Convert by axis without inferring units from prose. |
| L6 ellipse radii | `LocalizationEllipse` with semi-major and semi-minor scalars | Convert both stated radii; do not halve them. |
| L6 oriented axis | Structured `PositionAngle` | Convert the angle using north as zero and counterclockwise rotation. |
| L6 additional systematic circle | `RadialErrorComponent` with `additional_region` | Normalize it as a separate systematic circle. |
| L7 polygon vertices | `LocalizationPolygon.vertices` | Normalize every paired vertex in order. |
| L7 center, area, and dimensions | Polygon center and typed scalar fields | Convert area and angular dimensions from their units. |
| L8 annulus | `LocalizationAnnulus` with radius uncertainty | Normalize center, radius, symmetric width, and sigma level. |
| L9 multi-order HEALPix map | `LocalizationMap` with fixed map fields | Dispatch to a multi-order HEALPix probability-density reader. |
| L9 analytic region plus map | Several values in `Localization.value` | Preserve and normalize each representation independently. |
| L10 combined statistical/systematic radius | Circle with `error_role="combined"` | Treat the reported radius as already combined. |
| L10 quadrature term | Component with `added_in_quadrature` | Convert the term, then combine only when requested. |
| L10 Gaussian mixture | Gaussian mixture components with percent weights | Normalize each radius and weight; do not collapse the mixture. |
| LC1 percentage | `PercentLevel` with explicit meaning | Divide by 100 only when a probability is requested. |
| LC2 sigma | `SigmaLevel` | Preserve sigma or apply an explicit geometry-aware policy. |
| LC3 implied convention | `UnstatedLevel` | Preserve the unstated level; policy may resolve it later. |
| T1 ISO date and time | `CalendarInstant` with date, clock, and zone parts | Build a datetime while retaining printed precision and zone status. |
| T2 numeric date and clock | Same calendar parts as T1 | Field labels remove date-order ambiguity. |
| T3 natural-language date | Same calendar parts with a named month token | Use a fixed month-name lookup; source word order is irrelevant. |
| T4 separate date/time fields | One `CalendarInstant` whose `raw` spans both fields | Combine already-labelled parts; resolve a two-digit year by policy. |
| T5 seconds since midnight | `SecondsOfDayInstant` and optional clock equivalent | Add seconds to the declared or contextual date and cross-check the clock. |
| T6 MJD | `MjdInstant` with source role and stated/unstated scale | Convert with an astronomy time library only when the scale is known by source or policy. |
| T7 signed relative offset | `RelativeInstant` with `direction="signed"` | Apply the signed duration to its named reference. |
| T7 before/after prose | `RelativeInstant` with `before` or `after` | Apply the direction and converted duration to the reference. |
| T8 absolute interval | `TimeInterval` with calendar endpoints | Normalize both endpoints, applying structured shared date or zone. |
| T8 relative interval | `TimeInterval` with relative endpoints | Resolve both against their named reference; do not take a midpoint. |
| T9 approximate time | Time or its scalar offset with `qualifier="approximate"` | Normalize while retaining approximation. |
| T9 corrected time | `TimeCorrection` | Normalize replacement and superseded values; select replacement explicitly. |
| T9 malformed `ZZ` | Calendar zone with `kind="unrecognized"` | Preserve the token and return a validation issue. |
| M1 point magnitude | Apparent `Magnitude` with `ScalarValue` | Parse the token and its magnitude unit. |
| M2 inline symmetric error | `SymmetricUncertainty` on the scalar | Parse one error; do not duplicate it in the source model. |
| M3 separate error column | Same uncertainty type with separate `raw` evidence | Pair the labelled value and error without parsing the row text. |
| M3 `--` or `n/d` | No numeric report | Treat as absence; a separate numeric limit cell can still produce a report. |
| M4 approximate point | Scalar with `qualifier="approximate"` | Preserve approximation after parsing. |
| M4 evolution range | `NumericRange` with `ordering="evolution"` | Parse ordered endpoints; do not replace them with one value. |
| M5 explicit inequality | Scalar with written comparison and limit role | Apply the quantity’s magnitude-direction rule. |
| M6 contextual limit | Scalar with `comparison="equal"` or `not_written` and limit role | Use the explicit source role; do not infer it from `raw`. |
| M6 3/5-sigma significance | `SigmaLevel` with `limit_significance` | Retain the stated detection threshold as sigma. |
| M7 absolute magnitude | `measurement_kind="absolute"` | Route separately from apparent magnitude. |
| M7 magnitude difference | `measurement_kind="difference"` | Treat the value as a change, not an absolute measurement. |
| M7 color | Difference with ordered `band` and `reference_band` | Preserve the two bands without parsing a combined label. |
| M7 magnitude rate | `measurement_kind="rate"` plus `rate_period` | Normalize magnitude per declared time unit. |
| M7 per-band changes | One difference report per value and band | Pair each copied value with its labelled band. |
| M8 negative forced magnitude | Typed negative-flux convention plus signed token | Interpret the sign according to the convention, not as brightness. |
| M8 zero and signed zero | Same convention and exact numeric token | Preserve zero spelling and relate it to the reported flux convention. |
| M9 composite bands/epochs | One report per value with copied shared typed context | Pair each value, band, unit, time, and system before normalization. |
| Magnitude band forms | Verbatim `band` | No numerical parsing; preserve capitalization and prime marks. |
| AB, Vega, and AB-equivalent | `PhotometricSystem` enum plus `raw` | Dispatch by system kind without normalizing its source spelling. |
| Parallel magnitude times | `TimeRepresentations` | Normalize every explicit time and check equivalence where appropriate. |
| Magnitude start/midpoint/median/interval/relative times | Time role and typed time variant | Preserve the reported epoch meaning; never choose or calculate a midpoint during extraction. |
| R1 point redshift | Measurement statement with a `dimensionless` unit | Parse as a dimensionless decimal. |
| R2 approximate or tentative point | Scalar qualifier plus redshift certainty | Preserve numeric approximation separately from prose certainty. |
| R3 symmetric uncertainty | Shared `SymmetricUncertainty` | Parse one attached dimensionless error. |
| R4 explicit bound | Constraint statement with comparison and limit role | Normalize the written inequality directly. |
| R5 preferred value plus bounds | Preferred statement and separate constraint statements | Intersect constraints without re-reading the prose. |
| R6 spectroscopic/photometric | Redshift `method` | Route by the explicit method enum. |
| R6 tentative/likely | Redshift `certainty` | Preserve claim strength without changing the number. |
| R6 assumed/cited/catalog | Redshift `provenance` | Apply eligibility policy separately from parsing. |
| R6 host/source/intervening | Redshift `subject` | Keep the scientific subject explicit. |
| D1 point T90 | `T90.value` scalar with seconds unit | Parse directly in seconds. |
| D2 approximate T90 | Scalar with approximate qualifier | Retain approximation. |
| D3 symmetric error | Shared `SymmetricUncertainty` | Parse the error once. |
| D4 `+a/-b` or `(+a,-b)` | `AsymmetricUncertainty` | Parse positive and negative fields without changing signs. |
| D4 reversed `(-a/+b)` | Same semantic fields with original order in `raw` | Use field roles; do not reorder source text. |
| D5 shared unit | T90 scalar with unit source `shared` | Convert using the copied semantic unit. |
| D5 energy band | Exact or approximate `NumericRange` with keV units | Normalize both endpoints and retain range approximation. |
| D5 shared 68% error confidence | `PercentLevel` with `uncertainty_confidence` | Attach the level to the T90 error without probability inference. |

The table covers every catalog code and each parsing-distinct sub-form in the
development split. No successful normalization path needs `raw`. The only
non-normalizing paths are explicit: missing table values produce no numerical
report, missing context produces an unresolved issue, and malformed syntax
produces a validation issue. None asks the LLM to invent or convert a number.
