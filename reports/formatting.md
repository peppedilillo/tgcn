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

## Maximal reference model

The model below records every parsing-distinct catalog case. It is a maximal
reference rather than a requirement to expose every field in one production
model. Apparent magnitude, flux limits, and redshift bounds use a semantic
report role alongside the written numeric relation.

```python
from typing import Annotated, Literal

from pydantic import Field

NumericText = Annotated[
    str,
    Field(pattern=r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$"),
]

IntegerText = Annotated[str, Field(pattern=r"^[+-]?\d+$")]

class NumericToken(_Model):
    """One number copied exactly from the source."""

    text: NumericText

class PowerOfTen(_Model):
    """A written base-ten scale shared by a value and its uncertainty."""

    raw: str
    exponent: IntegerText

class SourceUnit(_Model):
    """A source unit and its unambiguous meaning."""

    text: str | None
    kind: Literal[
        "degree",
        "arcminute",
        "arcsecond",
        "second_of_time",
        "millisecond",
        "second",
        "kilosecond",
        "minute",
        "hour",
        "day",
        "month",
        "year",
        "magnitude",
        "kiloelectronvolt",
        "megaelectronvolt",
        "energy_flux",
        "photon_flux",
        "energy_fluence",
        "millicrab",
        "square_arcminute",
        "percent",
        "dimensionless",
    ]
    source: Literal[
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
    scale: PowerOfTen | None = None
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
    ordering: Literal["interval", "evolution"]
    qualifier: Literal["exact", "approximate"] = "exact"

NumericValue = Annotated[
    ScalarValue | NumericRange,
    Field(discriminator="kind"),
]

class PercentLevel(_Model):
    kind: Literal["percent"]
    raw: str
    value: NumericToken
    meaning: Literal[
        "confidence",
        "containment",
        "psf_containment",
        "confidence_contour",
        "uncertainty_confidence",
    ]

class SigmaLevel(_Model):
    kind: Literal["sigma"]
    raw: str
    value: NumericToken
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
    role: Literal["statistical", "systematic", "combined", "unspecified"]
    relation_to_primary: Literal[
        "added_in_quadrature",
        "additional_region",
        "mixture_component",
    ]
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
    role: Literal["observation", "search_window", "measurement"]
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

TimeEndpoint = TimeInstant | CalendarDate | TimeReference

class MeasurementWindow(_Model):
    """Only the integration details explicitly reported by the source."""

    raw: str
    duration: ScalarValue | None
    start: TimeEndpoint | None
    end: TimeEndpoint | None
    placement: Literal["before", "after", "centered_on"] | None
    reference: TimeReference | None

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

class Flux(_Model):
    type: Literal["flux"] = "flux"
    value: ScalarValue
    quantity_kind: Literal["energy", "photon", "crab"]
    temporal_role: Literal["ordinary", "average", "peak"]
    absorption: Literal["absorbed", "unabsorbed", "unspecified"]
    energy_band: NumericValue | None
    integration: MeasurementWindow | None
    statistical_level: StatisticalLevel | None
    provenance: Literal["contributed", "cited", "catalog"]
    anchor: Anchor

class Fluence(_Model):
    type: Literal["fluence"] = "fluence"
    value: ScalarValue
    quantity_kind: Literal["energy"] = "energy"
    component: Literal[
        "whole_event",
        "initial_pulse",
        "extended_emission",
        "unspecified",
    ]
    energy_band: NumericValue | None
    integration: MeasurementWindow | None
    statistical_level: StatisticalLevel | None
    provenance: Literal["contributed", "cited", "catalog"]
    anchor: Anchor

class Duration(_Model):
    type: Literal["duration"] = "duration"
    value: ScalarValue
    definition: Literal["t90", "t50", "reported"]
    component: Literal[
        "whole_event",
        "pulse",
        "emission_episode",
        "unspecified",
    ]
    energy_band: NumericValue | None
    time: MeasurementWindow | None
    statistical_level: StatisticalLevel | None
    provenance: Literal["contributed", "cited", "catalog"]
    anchor: Anchor

Report = (
    Localization
    | Classification
    | EventTime
    | Magnitude
    | Redshift
    | Flux
    | Fluence
    | Duration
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
magnitudes; magnitude rate periods use time; redshift is dimensionless; event
durations use milliseconds or seconds; energy bands use keV or MeV; flux and
fluence values use the unit matching their physical kind; and mixture weights
are percentages. A unit remains explicit in every `ScalarValue`, even when it
comes from a shared heading, following sentence, or quantity convention.

The split uses integers, decimals with meaningful trailing zeroes, explicit
signs, signed zero, and several forms of scientific notation. A
`NumericToken` stores an unscaled decimal coefficient. `PowerOfTen` stores an
optional written exponent that applies to the value and its uncertainty. Thus
`(5.51 +/- 0.22) x 10^-12` is represented as two coefficients and one exponent,
without asking the LLM to calculate `5.51e-12` or `2.2e-13`. Deterministic code
parses the coefficients with `Decimal` and applies the structured scale.

The written operator and the source’s description do not always agree. For
example, `J = 19.37` may be called an upper limit. A scalar therefore should
record both its written comparison and whether the source calls it a
measurement, upper limit, or lower limit. Quantity-specific rules can then
interpret a magnitude or flux limit without reading the source sentence again.

A symmetric error is stored once. An asymmetric error stores the positive and
negative tokens in semantic fields while preserving their signs and original
order in `raw`. This covers inline and separate-column errors without asking
the LLM to duplicate, reorder, or convert them.

`energy_flux`, `photon_flux`, `energy_fluence`, and `millicrab` are separate
unit kinds. Equivalent spellings of one kind normalize to the same canonical
unit. They are never converted into one another. MeV band bounds convert to
keV, and millisecond or kilosecond windows convert to seconds. Month and year
integration times retain their units because a fixed conversion to seconds
would invent a calendar convention.

An energy band uses `NumericValue`: a `NumericRange` represents two bounds, and
a `ScalarValue` with a greater-than comparison represents a threshold such as
`>100 MeV`. Missing bounds remain `None`; an instrument's nominal range is not
substituted for an unstated measurement band.

`MeasurementWindow` holds only explicit temporal context. It can contain a
duration, a start, an end, or a placement such as one month before `T0`.
Date-only and named-reference endpoints remain structured endpoints rather
than being rounded to timestamps. Validation requires at least one populated
temporal field. The normalizer converts every supplied part independently and
never derives a missing endpoint.

Several values in one sentence produce several reports. Each receives the
unit, band, statistical level, and window that the source explicitly shares
with it. Parentheses used to align several values, such as the LAT one-month
and one-day limits, are captured by those separate reports rather than treated
as uncertainties.

Every value keeps the shortest useful source fragment in `raw`. All information
needed for parsing also has a typed field. A normalizer must never inspect
`raw`; it is retained for audits, display, and error reports only.

Percent, sigma, confidence, containment, PSF containment, contour, and limit
significance have different meanings. They share a `StatisticalLevel` union,
but sigma remains sigma unless a later policy supplies the required statistical
model. Wording such as `statistical uncertainty` with no written level is
represented explicitly and is not silently changed to one sigma.

Parallel coordinate forms are lists of complete RA/Dec pairs, rather than
independent RA and Dec lists that could be paired incorrectly. Parallel time
forms use the same pattern. A localization can also have several region
representations, such as a polygon and a HEALPix probability map.

Calendar, MJD, seconds-since-midnight, relative, interval, and correction forms
are discriminated variants. Each variant contains the components and context
references its parser needs. Missing context and malformed source values remain
representable, but normalization returns an issue instead of guessing.

Flux normalization preserves energy versus photon meaning, ordinary versus
average versus peak role, absorption state, approximation, and limits. Fluence
normalization also preserves the event component. Duration normalization
converts only the directly reported scalar and retains its T90, T50, or generic
definition. No rule infers a spectral model, calculates a bolometric value,
converts photon quantities to energy quantities, or calculates a duration from
two times.

## Mapping and coverage check

Every row below answers the question: can downstream code choose the correct
parser and conversion using the structured value alone?

| Format | Structured representation | Deterministic downstream action |
| --- | --- | --- |
| Decimal numeric token | `NumericToken` | Parse the coefficient with `Decimal`; preserve its source precision. |
| Scientific notation | Scalar `PowerOfTen` shared by its value and uncertainty | Multiply each coefficient by `10 ** exponent`; never parse the notation from `raw`. |
| Shared unit or band | Typed unit or `NumericValue` copied onto each qualified report | Normalize each report independently; use `source="shared"` only as provenance. |
| Partial measurement window | `MeasurementWindow` with only written duration/start/end/reference fields | Normalize supplied parts and leave all other parts missing; derive no endpoint. |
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
| F1 point or approximate energy flux | `Flux` with `quantity_kind="energy"` and exact/approximate scalar | Apply the structured scale and canonicalize the energy-flux unit. |
| F2 symmetric energy-flux error | `SymmetricUncertainty` plus one scalar scale | Apply the same power of ten to the value and error. |
| F3 asymmetric energy-flux error | `AsymmetricUncertainty` plus one scalar scale | Scale both semantic error fields; source order remains evidence only. |
| F4 ordinary photon flux | Photon `Flux` with ordinary or average role | Canonicalize the photon-flux unit and retain it as photon flux. |
| F4 threshold band | Scalar energy band with greater-than comparison | Normalize the threshold energy; do not invent an upper bound. |
| F5 peak energy flux | Energy `Flux` with `temporal_role="peak"` | Normalize the value, explicit peak duration, start, and band independently. |
| F5 peak without timescale | Peak `Flux` with no integration duration | Preserve the missing duration; do not borrow a spectral interval. |
| F6 peak or maximum photon flux | Photon `Flux` with peak role | Treat `maximum` as the reported peak role while preserving its wording in `raw`. |
| F7 contextual energy-flux limit | Energy `Flux`; scalar role `upper_limit`; comparison may be unwritten | Use the semantic limit role without manufacturing a `<` operator. |
| F7 missing limit band | Limit with `energy_band=None` | Normalize the value and report the band as missing. |
| F8 explicit photon-flux limits | Photon `Flux`; upper-limit role and less-than comparison | Preserve both the source role and written operator. |
| F8 several LAT limits | One `Flux` per value with its own `MeasurementWindow` | Pair the 18-year, month, and day values by structured context, not parentheses. |
| F9 mCrab measurement or limit | Crab `Flux` with `millicrab` unit | Normalize the decimal and relation while retaining mCrab as canonical. |
| F10 composite prose | Several reports with copied typed context and shared anchors | Normalize reports separately; never parse a multi-line sentence downstream. |
| FL1 point energy fluence | Energy `Fluence` without uncertainty | Apply any scale and canonicalize the energy-fluence unit. |
| FL1 approximate fluence | Fluence scalar with approximate qualifier | Retain approximation; do not replace it with an inequality. |
| FL2 symmetric shared exponent | `SymmetricUncertainty` and scalar `PowerOfTen` | Apply the exponent to both coefficients. |
| FL3 asymmetric shared exponent | `AsymmetricUncertainty` and scalar `PowerOfTen` | Apply one scale to the value and both errors. |
| FL4 event component | Structured fluence `component` | Keep whole-event, initial-pulse, and extended-emission values separate. |
| FL5 bounded or mixed-unit band | `NumericRange` with keV or MeV endpoints | Convert MeV endpoints to keV and retain the stated range. |
| FL5 integration interval | Fluence `MeasurementWindow` with relative endpoints | Resolve explicit endpoints when their reference is known; calculate no interval. |
| D1 point T90 | `Duration` with `definition="t90"` and seconds unit | Parse the directly reported scalar in seconds. |
| D2 approximate T90 | Duration scalar with approximate qualifier | Retain approximation. |
| D3 symmetric duration error | Shared `SymmetricUncertainty` | Parse the error once and apply the duration unit. |
| D4 asymmetric duration error | `AsymmetricUncertainty` | Use semantic positive and negative fields without reading their source order. |
| D5 T50 | Separate `Duration` with `definition="t50"` | Normalize independently from the adjacent T90. |
| D5 several durations and shared context | One `Duration` per value with copied unit and band | Pair values by labels and `respectively`; do not combine them. |
| D6 generic event duration | `Duration` with `definition="reported"` and whole-event component | Preserve the source definition instead of relabeling it T90. |
| D7 pulse or episode duration | Reported `Duration` with structured component | Keep component duration distinct from whole-event duration. |
| D7 millisecond duration | Duration scalar with `millisecond` unit | Convert deterministically to seconds. |
| D8 associated start or interval | Duration `MeasurementWindow` | Normalize only explicit times; do not derive an end or recompute the duration. |
| D9 bounded energy band | Duration `energy_band` as `NumericRange` | Normalize the endpoints and retain missing bands as missing. |
| D10 interval without duration | `TimeInterval`, no `Duration` | Preserve the interval and emit no calculated duration report. |
| D11 trigger/detection or exposure window | Time or flux-integration context, no `Duration` | Keep operational windows outside the physical-duration report type. |
| Qualitative `long-duration` or `short-duration` | No numeric duration report | Preserve classification prose elsewhere; invent no value. |
| X-ray/gamma count rate | No `Flux` report | Do not treat counts per second as energy, photon, or mCrab flux. |
| Optical or radio flux | Outside this high-energy catalog | Leave existing magnitude or other quantity handling unchanged. |

The table covers every catalog code and each parsing-distinct sub-form in the
development split. The high-energy re-audit accounts for all 37 circulars with
flux or fluence and all 37 circulars with a directly stated physical duration.
It also accounts for the unit-only flux limit in GCN 45173 and the interval-only
event descriptions that a label search alone can miss.

No successful normalization path needs `raw`. The only non-normalizing paths
are explicit: missing table values produce no numerical report, missing
context stays missing or produces an unresolved issue, malformed syntax
produces a validation issue, and interval-only event timing produces no
duration. None asks the LLM to invent or convert a number.
