# Quantity formats in the development benchmark

## Summary

This report audits the complete development split selected by
`benchmarks/manifest.jsonl`: 170 unique circulars, made up of 137 records from
`data/benchmark.jsonl` and 33 from `data/curated.jsonl`. The raw circular bodies
were treated as the source of truth. Existing report labels could not be used
because every entry in `benchmarks/labels/reports.jsonl` is currently `null`.

The audit includes every mention of times, angles, sky coordinates, magnitudes,
redshifts, X-ray or gamma-ray fluxes and fluences, and physical event
durations. Examples are marked as contributed, cited, catalog, assumed,
superseded, or currently excluded where that distinction matters.
Classifications are outside the scope of this report because they are
categorical rather than quantities.


### Audit checks

- All 170 manifest-selected development circulars were joined successfully and
had unique IDs.
- Explicit RA or Dec occurs in 64 circulars.
- Explicit magnitude wording occurs in 66 circulars; additional magnitude
values occur in band-only prose and tables.
- Redshift occurs in 24 circulars after removing `z`band false matches.
- An X-ray or gamma-ray flux occurs in 31 circulars, including peak fluxes and
  upper limits. Fluence occurs in 21 circulars. The union is 37 circulars.
- Peak flux occurs in 15 circulars. A flux upper limit occurs in 7 circulars;
  no fluence upper limit was found.
- T90 occurs in 26 circulars and T50 in one. A directly reported physical
  event, pulse, or emission duration occurs in 12 circulars. Their union is 37
  circulars because GCN 45211 reports both a generic duration and T90.
- MJD occurs in 9 circulars; relative time occurs in 84; a calendar time occurs
in 158. These counts include event, observation, cited, and search-window
times.
- GCN 44869 is only a duplicate-submission notice, and GCN 43966 is a
classification-only retraction. 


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


#### C2. Decimal degrees with degree symbols

The catalog positions in IceCube circulars use a degree symbol on each value.

> `RA = 60.647° and Dec = 26.267° (J2000)`
> 

Examples: GCN 45294 and 44899. This can use the same decimal-angle form as C1;
the source text keeps the distinction between `°` and `deg`.

#### C3. Sexagesimal with unit letters or symbols

RA is an hour angle using hours, minutes, and seconds. Dec uses degrees,
arcminutes, and arcseconds. Both ASCII and typographic unit marks occur.

> `R.A. (J2000) = 15h35m23.71s`
> 
> 
> `Decl. (J2000.0) +04° 03' 10.2"`
> 

Examples: GCN 44649, 44758, 45270, and 44139.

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

#### C5. Space-separated sexagesimal

IPN and MAXI tables omit the unit letters and use whitespace-separated
components.

> `(14 40 06, -17 23 27) (J2000)`
> 

Examples: GCN 44176, 44526, 44459, and 43769. Context identifies the first
coordinate as an hour angle and the second as degrees.

#### C6. Parallel decimal and sexagesimal representations

Many circulars explicitly give equivalent forms. Neither is merely an
uncertainty or explanatory aside; both are source representations of the same
coordinate.

> `(R.A., Dec) = (157.881 deg, 2.824 deg) = (10 31 31, +02 49 26) (J2000)`
> 

Examples: GCN 44526, 44176, 44649, 44758, and 44459.

### Localization: uncertainty and geometry

#### L1. Point position without a stated uncertainty

Decimal or sexagesimal coordinates sometimes appear without an uncertainty.
For example, GCN 45202 gives `RA 2.97513 (00:11:54.03)` and
`Dec -12.09839 (-12:05:54.2)` for an optical source.

Examples: GCN 45202, 44592, 44960, and 45337.

#### L2. Circular radius in degrees, arcminutes, or arcseconds

The central position is followed by one radial value. The wording includes
`statistical uncertainty`, `uncertainty ... in radius`, `error radius`, and
`C.L. radius`. Units observed are degrees, `deg`, arcminutes, `arcmin`,
arcseconds, `arcsec`, and the quote symbol.

> `with a 90% C.L. radius of 43.83 arcseconds`
> 

Examples: GCN 43940, 44649, 44027, 44978, and 44408.

#### L3. Approximate circular radius

Approximation can apply to the radius itself.

> `uncertainty of about 10 arcsec (radius, 90% C.L. statistical and systematic)`
> 

Examples: GCN 45035. Similar exact `10 arcsec` forms occur in GCN 45250 and
45148.

#### L4. Asymmetric rectangular errors on RA and Dec

Each coordinate carries independent positive and negative angular errors.
Separators vary between slash and comma.

> `RA: 60.47 (+0.91/-0.8 deg 90% PSF containment)`
> 
> 
> `Dec: 26.07 (+0.54/-0.56 deg 90% PSF containment)`
> 

Examples: GCN 45294, 45018, 44899, 44017, and 43768.

#### L5. Symmetric coordinate errors in coordinate-native units

Errors may be attached directly to each sexagesimal coordinate. An RA error in
this form is in seconds of time, while a Dec error is angular.

> `RA: 13:38:55.595 +- 0.001`
> 
> 
> `Dec: +33:48:06.12 +- 0.01`
> 

Examples: GCN 43952 and 45105.

#### L6. Ellipse with two radii and an oriented axis

The observed ellipses state long and short radii, not full widths. The angle is
defined counterclockwise from north.

> `long and short radii of 0.17 deg and 0.14 deg ... roll angle ... 73.0 deg counterclockwise from the north`
> 

Examples: GCN 44526 and 44176. Both also state an additional `0.1 deg`
systematic uncertainty at 90% containment.

#### L7. Polygonal error box

Four ordered corners are given as coordinate pairs. Decimal and sexagesimal
versions may be present together. IPN boxes also state `3 sigma`, area, maximum
dimension, and minimum dimension.

> `Corners: 281.115 ... +17.444 ...` followed by three more vertices
> 

Examples: GCN 43769, 44459, 44526, and 44176.

#### L8. Annulus

An annulus is described by a center and a radius with a symmetric error.

> `radius is 39.329 +/- 0.068 deg (3 sigma)`
> 

Example: GCN 44448.

#### L9. Probability-map representation

IPN circulars describe a multi-order HEALPix map in units of probability
density. IceCube circulars also refer to a probability distribution and a
multi-order map rather than only the simplified rectangular box.

> `The HEALPix triangulation map is the multi-order HEALPix in units of probability density.`
> 

Examples: GCN 43769, 44459, 45294, 44899, and 43768.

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

### Localization confidence

#### LC1. Explicit percentage

Observed levels are principally 68% and 90%. Wording includes `confidence`,
`confidence level`, `C.L.`, `containment`, `PSF containment`, and `confidence contour`.

> `68% containment statistical error radius`
> 

Examples: GCN 44408, 44649, 45294, 45018, and 44978.

#### LC2. Sigma level

Localization regions use `1-sigma` and `3 sigma`.

> `preliminary, 3 sigma error box`
> 

Examples: GCN 43769, 44459, 44448, 44430, and 43804.

#### LC3. Implied one sigma

Fermi positions sometimes say only `statistical uncertainty`.

> `with a statistical uncertainty of 13.2 degrees`
> 

Examples: GCN 45319, 44599, 43995, 43804, and 43765.

### Event time

#### T1. ISO date and time

Forms use `T` between date and time, preserve between zero and three fractional
second digits in this split, and may append `UTC`, parenthesized `(UTC)`, `Z (UTC)`, or no zone.

> `2026-04-28T14:20:35.850 UTC`
> 
> 
> `T0=2026-06-23T02:52:27Z (UTC)`
> 

Examples: GCN 44423, 45035, 44649, 44269, and 44027.

#### T2. Numeric calendar date plus clock time

Date and time are separated by whitespace or the word `at`; the zone follows
the time or appears in parentheses.

> `2026-06-16 07:05:27.69`
> 
> 
> `2026-07-28 16:50:26 UTC`
> 

Examples: GCN 44997, 45250, 45123, 44191, and 44565.

#### T3. Natural-language calendar order

The clock may precede or follow a day-month-year or year-month-day date.

> `At 02:24:27 UT on 4 Jun 2026`
> 
> 
> `At 05:08:16 UT on 2026 April 22`
> 

Examples: GCN 43804, 44476, 44430, 44526, and 43952.

#### T4. Date and time on separate lines or columns

IceCube circulars use separate `Date:` and `Time:` lines. Photometry tables
also split date and start time into columns.

> `Date: 26-08-05` / `Time: 14:01:39.70 UT`
> 

Examples: GCN 45294, 45018, 44899, 43768, and 44438.

#### T5. Seconds since midnight UT plus a clock equivalent

Konus and IPN circulars use a seconds-of-day count, often with a parenthetical
clock value. The date may be nearby or only available from the event name.

> `T0=12085.625 s UT (03:21:25.625)`
> 

Examples: GCN 44967, 44881, 44286, 44722, and 43769.

#### T6. MJD

MJD appears as a decimal value, with `start` or `mid` semantics in table
headings or prose.

> `MJD (mid) 61132.590`
> 

Examples: GCN 44191, 43764, 44344, 44772, and 45295.

#### T7. Relative time

Offsets are measured from `T0`, a trigger, detection, discovery, or notice.
Units include seconds, minutes, hours, and days. Forms include `T0+14.5`,
`T-T0 = 178 s`, `1.283 h`, `3.84 days after trigger`, and signed values before
the trigger.

> `+0.23 h and +1.3 h post-trigger`
> 

Examples: GCN 44737, 44169, 45027, 43715, and 44695.

#### T8. Time interval

Absolute or relative start and end values describe an observation or search
window.

> `from 2026-03-17 07:56:51 to 10:00:54 UTC`
> 
> 
> `T0-20.5 s to T0+4.5 s`
> 

Examples: GCN 44037, 45049, 44749, 45142, and 44758.

#### T9. Approximate, corrected, and malformed forms

Approximation applies to absolute or relative values. Corrected circulars may
state both the wrong and right value. The corpus also contains malformed input
such as `2025-11-13T17:37:28.512ZZ`.

Examples: GCN 44027 (corrected), 43769 (`about 64148 s UT`), 43925
(`~8.88` hours), and 44679 (`ZZ`).

### Magnitude

#### M1. Point value without uncertainty

A value appears after a band and equals sign, in a table cell, or in prose.
The system may be stated elsewhere.

> `r = 18.85`
> 

Examples: GCN 44592, 44120, 44191, and 45189. Some are detections and some are
limits identified only by a heading or surrounding sentence.

#### M2. Symmetric uncertainty inline

`+/-`, `±`, and spacing variants such as `+/ -` occur. Parentheses may enclose
the system rather than the error.

> `r = 19.30 ± 0.05 (AB)`
> 

Examples: GCN 44565, 44695, 43764, 44589, and 44737. These surface variants can
share one representation because the exact complete expression is retained.

#### M3. Value and error in separate columns

Tables may put magnitude and error in distinct fields.

> `Magnitude 20.14 | Error 0.15`
> 

Examples: GCN 44120, 44592, 43733, 44803, and 45295.

#### M4. Approximate point or evolution range

Approximation is written with `~`, `approximately`, or prose. A sequence can be
summarized by two approximate endpoints.

> `r~18.7 AB mag`
> 
> 
> `decline from ~13.8 to ~15.4 mag in g-band`
> 

Examples: GCN 44104, 44438, 43857, and 44533.

#### M5. Explicit inequality limit

Because larger magnitudes are fainter, upper-limit prose commonly accompanies
a `>` relation. The relation is explicit in the value or table cell.

> `g > 22.25`
> 

Examples: GCN 45202, 45274, 43875, 43947, and 44772.

#### M6. Limit stated only by context

The number itself may use `=` or no operator. A heading or sentence supplies
`upper limit`, `limiting magnitude`, `depth`, `down to`, or `U.L.`. Significance
is often 3 or 5 sigma.

> `5-sigma upper limit: J = 19.37 mag (AB)`
> 

Examples: GCN 45335, 44441, 44344, 45189, and 43733.

#### M7. Absolute, differential, color, and rate values

The source contains magnitude-like quantities that are not apparent point
measurements:

- absolute magnitude: `M_V ~ -19.7`;
- change: `faded by approximately 0.18 AB mag`;
- color: `W1-W2=0.2`;
- rate: `0.7 mag per day`;
- per-band changes: `decreasing 0.9, 0.5 and 0.4 mag in g, r and i`.

Examples: GCN 44096, 44328, 44120, and 44056.

#### M8. Signed forced-photometry convention

ATLAS reports magnitude values with a negative sign when the fitted flux is
negative. This is a data convention, not an extremely bright physical
magnitude. Zero also occurs.

> `61203.260575 -18.648 0.712 -126.0 ...`
> 

Example: GCN 45295.

#### M9. Composite values

Several bands or epochs can share one sentence, system statement, or timing
statement.

> `J = 19.64 ± 0.16, Hs = 19.42 ± 0.24`
> 

Examples: GCN 44589, 44737, 45027, 43980, and 43796.

#### Magnitude band and system forms

Observed band labels include `u`, `v`, `g`, `r`, `i`, `z`, `y`, their straight
and curly prime variants, `R`, `I`, `J`, `H`, `Hs`, `K`, `Ks`, `Y`, `C`, `CR`,
`L`, `Luminance`, `Red`, `VT_B`, `VT_R`, and ATLAS `o` and `c`. These are names,
not units, and should remain verbatim.

Systems are explicit `AB`, explicit `Vega`, `AB-equivalent`, or unstated.
Examples of Vega are GCN 45347 and 44339; `AB-equivalent` occurs in GCN 44438.

#### Magnitude time forms

Magnitude times use T1-T9 above. The most important semantic distinctions are
start, midpoint, median, an observing interval, and a relative epoch. A row may
provide calendar time, MJD, and relative time together. Examples include GCN
44191, 43764, 44592, 44737, and 45295.

### Redshift

#### R1. Point estimate

The common forms are `z = value`, `z=value`, `redshift z = value`, and
`redshift of value`.

> `redshift z = 2.714`
> 

Examples: GCN 43876, 44368, 45256, 45283, and 44336.

#### R2. Approximate point estimate

Approximation uses `~`, `≈`, or tentative/likely prose.

> `z ~ 0.80`
> 
> 
> `photo-z ≈ 0.11`
> 

Examples: GCN 44736 and 43980. Tentative or likely point values also occur in
GCN 44336, 44695, and 44749.

#### R3. Symmetric uncertainty

The uncertainty may follow `z`, `redshift of`, or `photo-z`, with spacing
variants of `+/-`.

> `redshift of 2.006 +/- 0.001`
> 

Examples: GCN 44565, 45189, 45202, 45105, and 44530.

#### R4. Explicit upper or lower bound

Bounds use `<`, `>`, or `≥`.

> `redshift z < 1.95`
> 
> 
> `it has to be at z ≥ 0.7`
> 

Examples: GCN 44514, 44695, and 43981.

#### R5. Point described as a limit plus a second bound

A value can be reported as the likely redshift while the prose says it is
strictly a lower limit and gives a separate upper limit.

> `z=2.28 ... strictly speaking a lower limit ... z < 2.75`
> 

Example: GCN 44695.

#### R6. Contextual kinds

Observed values are spectroscopic, photometric, tentative, likely, assumed,
cited, catalog, host/source, or intervening-system redshifts. For example, GCN
44565 gives both the GRB redshift and an intervening `z = 1.437`; GCN 45035 fixes
an assumed/cited `z = 0.703`; GCN 45105 gives a catalog photometric redshift.

### X-ray and gamma-ray flux

The split contains energy flux, photon flux, and flux expressed in mCrab.
These are different physical quantities and remain different after parsing.
The exact unit spelling varies, but its structured meaning must not: for
example, `erg/cm^2/s`, `erg cm^-2 s^-1`, and `erg/s/cm^2` are all energy-flux
units, while `ph/cm2/s` is a photon-flux unit. No count rate is treated as a
flux.

#### F1. Energy flux without a written uncertainty

Point values use inline `e` notation or a coefficient followed by a power of
ten. They are often approximate. Wording includes `estimated`, `around`, and
`approximately`; only the last two make the numeric relation approximate.

> `estimated flux of the flare is around 8e-11 erg/s/cm^2`
>
> `absorbed X-ray flux of approximately 5.8e-14 erg/cm2/s`

Examples: GCN 43777, 44749, and 45148. The first two state no integration
interval. GCN 45148 associates the average flux with an approximately 4.4 ks
observation, but does not state that the entire exposure was used for the
spectrum; that association must therefore remain optional.

#### F2. Energy flux with a symmetric uncertainty

A value and one error can appear inside parentheses before a shared power of
ten. Unit factors can be written in any order.

> `(5.51 ± 0.22) x 10^-12 erg/s/cm^2`
>
> `7.33 (-/+ 0.10) × 10^-9 erg/s/cm^2`

Examples: GCN 43994 and 45035. The unusual `-/+` form in GCN 45035 still
describes one symmetric error; its spelling remains in `raw`.

#### F3. Energy flux with an asymmetric uncertainty

The error can be written as `(-a, +b)`, `(-a/+b)`, or `+b/-a`, followed by a
shared power of ten.

> `4.2 (-0.9, +1.2) x 10^-10 erg/cm^2/s`
>
> `1.22 (-0.12/+0.14) x 10^-12 erg cm^-2 s^-1`

Examples: GCN 44222, 44978, 45035, and 45250. These examples also show average
and unabsorbed fluxes and 1-sigma or 90% uncertainty context.

#### F4. Ordinary photon flux

Photon flux is not interchangeable with energy flux. It can have a symmetric
or asymmetric error and can use a bounded or threshold energy band.

> `4-120 keV photon flux is 0.26 +0.02/-0.08 ph/cm^2/s`
>
> `photon flux above 100 MeV ... is (1.8 ± 0.6)E-6 ph/cm2/s`

Examples: GCN 44758, 44408, 44960, and 45058. Their measurement windows range
from a relative interval such as `T0+500` to `T0+3000 s` to a one-month
integration before `T0`.

#### F5. Peak energy flux

Konus-Wind reports a millisecond peak timescale, a relative start, an
asymmetric error, and a band shared with the fluence in the same sentence.

> `64-ms peak flux, measured from T0+82.880 s, of
> 7.35(-1.24,+1.23)x10^-6 erg/cm2/s`

Examples: GCN 43712, 44286, 44722, 44967, and 45035. The last example gives a
point peak energy flux with a band shared from the preceding WXT spectrum but
no uncertainty or peak timescale. The missing timescale must remain explicit.

#### F6. Peak photon flux

Fermi/GBM reports 1-second or 64-millisecond peak photon flux with a relative
start, energy band, and symmetric uncertainty. A less formal source calls the
same role `maximum flux` and gives neither an error nor a separate peak window.

> `64-ms peak photon flux measured starting from T0+0.0 s ...
> 69 +/- 2 ph/s/cm^2`
>
> `maximum flux of ~2.3 phot/(cm^2*s)`

Examples: GCN 43740, 44273, 44430, 45124, and 45211.

#### F7. Energy-flux upper limit stated through context

The number itself need not contain `<`. `Upper limit`, a non-detection, or both
supply the semantic role. Approximation and a confidence level may also apply.

> `yielding an upper limit of 5 x 10^-14 erg/cm^2/s (90% C.L.)`
>
> `upper limit ... is about 5.0e-14 ergs/cm^2/s (90% C.L.)`

Examples: GCN 44222, 45173, and 45285. GCN 44222 does not state an FXT energy
band for the limit, so the preceding WXT band must not be copied to it.

#### F8. Explicit photon-flux limits and multiple values

LAT upper limits combine an explicit `<`, a threshold band, a confidence
level, and several integration times. Shared context must be copied into one
structured report per value.

> `< 2.7e-9 ph cm^-2 s^-1 for ~18-years ...,
> <1.2e-08 (<2.6e-07) ... for a 1-month (1-day) integration time`

Examples: GCN 45002 and 45058. The three values are the approximately 18-year,
one-month, and one-day limits respectively. The parentheses do not make the
last value an uncertainty.

#### F9. Flux in mCrab

mCrab is retained as its own flux unit. Converting it to energy flux would
require an instrument response and an assumed spectrum.

> `X-ray flux averaged over the scan was 5700 +- 200 mCrab`
>
> `upper limit of 20 mCrab`

Examples: GCN 44176 and 44526. GCN 44176 gives the same contextual upper limit
for two separate transits; these are two reports even though their values are
equal. The 4-10 keV band is shared from the scan context where the source makes
that association clear.

#### F10. Shared context and prose layout

Bands, units, confidence levels, and integration windows can precede or follow
the value, or apply to several values through words such as `both`. A report's
anchor may therefore span several lines or paragraphs, but each structured
field is copied onto the measurement that it qualifies.

Examples: GCN 43712, 44176, 45002, and 45035. All in-scope fluxes are reported
in prose in this split. The flux table in GCN 45295 is optical ATLAS photometry
and is not an X-ray or gamma-ray flux format.

### X-ray and gamma-ray fluence

All observed fluences are energy fluences in `erg/cm^2` or an equivalent
spelling. No photon fluence and no fluence upper limit was found. Those absences
must not be filled by interpreting a photon count or by converting a flux.

#### FL1. Point or approximate fluence without uncertainty

> `fluence F = 1.74e-5 erg cm^-2`
>
> `fluence of ~1.1*10^(-7) erg/cm^2`

Examples: GCN 44053 and 45211. The latter explicitly associates the value with
40-500 keV and marks it approximate.

#### FL2. Symmetric uncertainty with a shared exponent

The exponent follows the parenthesized value and error, with or without
spacing. It applies to both numbers.

> `(1.03 +/-0.02)E-04 erg/cm^2`
>
> `(1.4+/-0.3)e-6 erg/cm^2`

Examples: GCN 43740, 43835, 44768, 45181, and 45355. The exact spelling of the
exponent is evidence; the structured exponent supplies the scale used during
normalization.

#### FL3. Asymmetric uncertainty with a shared exponent

Two main layouts occur. GECAM places `+a/-b` inside parentheses before `E-n`.
Konus-Wind places `(-a,+b)` immediately after the coefficient and before
`x10^-n`.

> `(6.06 +0.64/-0.67) E-06 erg/cm^2`
>
> `2.77(-0.09,+0.09)x10^-4 erg/cm2`

Examples: GCN 44423, 44758, 44967, 45174, and 43712. The negative and positive
source order is retained in `raw`, while semantic error fields remove any need
for the normalizer to interpret that order.

#### FL4. Whole-event and component fluences

A whole burst, an initial pulse, and extended emission are distinct integration
targets even when their units and band are identical.

> `initial pulse had the fluence of 2.66...x10^-6 erg/cm2`
>
> `total EE fluence is 5.02...x10^-6 erg/cm2`

Examples: GCN 43712, 44286, 44461, 44722, and 44881. A structured component
field prevents downstream code from treating these as duplicate measurements.

#### FL5. Energy bands and integration intervals

The band may be parenthesized after `fluence`, written before it, or shared with
a peak flux. Bounds can use the same unit or mixed keV and MeV units. The
integration interval may be stated earlier as the time-averaged spectrum.

> `event fluence (10-1000 keV) in this time interval`
>
> `in the 20 keV - 10 MeV energy range`

Examples: GCN 44053, 44273, 44758, 44768, and 45355. Extraction copies an
explicit interval such as `T0-8 s` to `T0+90 s`; it never constructs one from
a duration or from unrelated timestamps.

### Physical event duration

This catalog covers T90, T50, and directly stated durations of a burst, flare,
pulse, or emission episode. It excludes observing exposures, search windows,
and trigger or detection-window lengths. Those remain time or integration
metadata, not physical event durations.

#### D1. Point T90

> `T_90 = 86 s`

Examples: GCN 44053 and the cited Fermi GBM catalog value in GCN 44408. The
catalog provenance of the latter remains explicit.

#### D2. Approximate T90

`about`, `approximately`, and `~` occur. Approximation applies to the duration
even when the label and unit are exact.

> `duration (T90) of about 19 s`

Examples: GCN 45181, 44273, 45161, 45211, and 43835.

#### D3. T90 with a symmetric uncertainty

The source uses `+/-` or `±`, sometimes together with approximation.

> `T90 = 0.42 ± 0.08 s`

Examples: GCN 43710, 45347, 44504, 44018, and 44940.

#### D4. T90 with an asymmetric uncertainty

Observed forms are `+a/-b`, `(+a, -b)`, and reversed `(-a/+b)`.

> `T90 of 21.5 +2.5/-10.0 s`
>
> `T90 duration of about 18 (-6/+10) s`

Examples: GCN 45174, 44997, 44270, 44504, and 44423.

#### D5. T50 and several durations in one statement

T90 can be paired with T50, or two instruments can report separate T90 values.
The unit and energy band may appear only after all values.

> `T90 and T50 ... 13.4 +/- 0.9 s and 7.1 +/- 0.6 s ... respectively`

Examples: GCN 45347, 44997, 44608, and 44504. These produce one `Duration`
report per value, with `definition="t90"` or `definition="t50"` and copied
shared context.

#### D6. Generic whole-event duration

Physical duration also appears without a T90 or T50 definition. Wording
includes `duration`, `total duration`, and `lasted for`.

> `X-ray flare ... with a duration of about 150s`
>
> `event ... lasted for 103 s`

Examples: GCN 44222, 44613, 44758, 44881, and 45035. These remain generic
reported durations rather than being relabeled as T90.

#### D7. Pulse or emission-episode duration

A duration can describe only one component of the event. Milliseconds and
seconds both occur.

> `initial pulse ... has a duration of ~220 ms`
>
> `single episode of ~0.5 sec duration`

Examples: GCN 43712, 45035, and 45211. The component is structured so a pulse
duration cannot be confused with the duration of the whole event.

#### D8. Explicit start or interval associated with a duration

A directly reported duration can be accompanied by a relative start or by
explicit start and end instants.

> `starts at ~T0-63 s and has a total duration of ~292 s`
>
> `starts at ~T0-6.8 s and ends at ~T0+50 s ... total duration ... ~209.8 s`

Examples: GCN 43712, 44286, 44461, 44881, and 44967. The start or interval is
stored independently. The normalizer never derives an end from the duration or
recalculates the reported duration from the endpoints.

#### D9. Duration energy band and missing context

T90, T50, and generic durations can have a bounded energy band. Bands include
30-2000 keV, 15-5000 keV, 50-300 keV, 40-1000 keV, and 4-120 keV. Other
durations have no stated band.

Examples: GCN 43710, 44257, 44758, 45174, and 45347. A nearby statement that
emission was seen up to some energy is not silently turned into a duration
band.

#### D10. Interval-only event descriptions

Some prose gives two event-relative instants but no duration value. For
example, GCN 43712 says that extended emission starts at `T0+9 s` and lasts to
about `T0+95 s`; GCN 45355 says the burst is detected from `T0-20 s` to `T0`.
These map to time intervals and do not produce `Duration` reports. No direct
duration inequality was found; the bound-like phrase `lasting up to` applies
to an endpoint, not to a duration scalar.

#### D11. Operational windows and qualitative labels

Trigger windows in GCN 43940, 44504, 44649, 44758, and 45270 are kept distinct
from event durations. Observation exposures are included only when they
explicitly qualify a flux or limit. Qualitative labels such as `long-duration
GRB` contain no numerical duration.
