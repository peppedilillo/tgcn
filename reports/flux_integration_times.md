# Flux integration times

## Summary

A flux describes a rate measured or estimated over time. The relevant time can
be reported as two bounds, one bound and a duration, or a duration alone.
Circulars also report observation spans and effective exposures, which are not
necessarily the same as the interval used to estimate a flux.

The development split contains five recurring forms:

- two explicit bounds relative to a trigger;
- a peak-bin start and duration;
- an integration duration ending at a trigger;
- calendar observation bounds and exposure;
- a scan or transit without numerical bounds.

The distinction is scientifically important. GCN 45002 gives three upper
limits for approximately 18 years, one month, and one day. The integration
times identify three different analyses rather than optional context for the
same result.


## Explicit bounds

Several circulars state both bounds of the interval used to estimate a flux.

| Circular | Reported interval | Result |
|---:|---|---|
| 44408 | `T0` to `T0 + 100 s` | photon flux above 100 MeV |
| 44758 | `T0-20.5 s` to `T0+4.5 s` | 4--120 keV photon flux |
| 44960 | `500 - 3000 s after the GBM trigger` | photon flux above 100 MeV |
| 45002 | `2008-08-04 / T0` | approximately 18-year upper limit |
| 45058 | `2008-08-04 / T0` | approximately 18-year upper limit |

The syntax varies:

- each bound can repeat the reference, as in `T0-20.5 s` to `T0+4.5 s`;
- two offsets can share a unit and reference, as in `500 - 3000 s after the
  GBM trigger`;
- a calendar date and a named event time can form one interval;
- the duration can also be stated separately, as in `over the 100-s
  interval`.

The reported duration should not be replaced by a duration calculated from
the bounds. Both are independent statements from the source and can differ
through rounding or data selection.


## Start and duration

Peak-flux reports commonly give the start and length of a measurement bin:

> `64-ms peak flux, measured from T0+82.880 s`

> `1-sec peak photon flux measured starting from T0+8.7 s`

Development examples are GCN 43712, 43740, 43835, 44273, 44286, 44430, 44461,
44722, 44881, 44967, 45124, 45161, and 45181.

The start identifies the bin relative to the event reference. The duration is
the width of the bin. An end time should not be assumed when it is not stated.


## Duration before an event reference

Fermi-LAT upper limits often use an integration ending at `T0`:

> `for a 1-month (1-day) integration time before T0`

The one-month and one-day durations correspond positionally to separate flux
limits. Each duration also locates the beginning of its interval before `T0`.
GCN 45002 and 45058 use this format.

The approximately 18-year interval in the same circulars is written as:

> `for ~18-years (2008-08-04 / T0)`

This combines an approximate duration with explicit calendar and event-relative
bounds. The approximation applies to the duration, not to the written bounds.


## Intervals inherited from an analysis

The interval need not appear in the same sentence as the flux. GCN 44758 first
defines a time-averaged spectrum from `T0-20.5 s` to `T0+4.5 s`, then reports
the photon flux obtained with that spectral fit. The spectral interval
therefore qualifies the flux as well.

Similar prose can introduce a shared energy band, confidence level, or
spectral assumption before reporting several results. The interval belongs to
every result that the circular explicitly derives from that analysis.


## Several values and intervals

Parentheses frequently express parallel values rather than uncertainties:

> `<1.2e-08 (<2.6e-07) ... for a 1-month (1-day) integration time`

The first flux limit belongs to the one-month integration and the
parenthetical flux limit belongs to the one-day integration. This positional
relationship distinguishes two results.

Interval tables use the same principle. Each row or value retains its own
bounds or duration, even when energy bands, units, and confidence levels are
shared.


## Observation bounds and exposure

GCN 43994, 44222, 44749, 44978, 45035, 45148, 45173, 45250, and 45285 place a
flux in the context of an observation with a start and an exposure.

The relationship varies:

- GCN 44978 reports an average spectrum and flux from one WXT observation with
  a 2.7 ks exposure.
- GCN 44222 and 45285 report a non-detection and upper limit immediately after
  the follow-up start and exposure.
- GCN 44749 gives calendar bounds and 7.2 ks of stacked exposure, then reports
  a flux later in the circular.
- GCN 41361 states that the exposure of the analyzed data is incomplete.

Exposure is accumulated live time. It can be shorter than the wall-clock span
of an observation, and only part of an observation may be used in an analysis.
An observation exposure is therefore a flux integration time only when the
circular makes that relationship explicit.


## Scans and transits

GCN 44176 and 44526 report a flux `averaged over the scan`. They also report
upper limits for previous or subsequent transits at stated clock times.

A scan or transit time identifies an observing visit but does not give its
duration. Without numerical bounds or a duration, the integration interval is
unknown.


## Search-bin durations

Some flux limits are qualified only by the length of the search bin. GCN 34327
reports limits for 0.1, 1, and 10 second bins. These durations describe
separate searches and do not imply peak fluxes or known interval bounds.

Wording such as `a 100-second interval around the event` likewise states a
duration without locating either bound. Equal offsets around the event should
not be assumed unless they are written explicitly.


## Discontinuous coverage

Nominal bounds do not guarantee continuous coverage. GCN 45058 says that time
intervals containing the Sun were excluded from a one-month analysis without
enumerating those exclusions.

The reported month remains the nominal integration period, but its effective
coverage is discontinuous. Missing subintervals cannot be reconstructed from
the circular.


## Examples beyond the development split

The public GCN archive shows the same patterns in earlier circulars:

- [GCN 25574](https://gcn.nasa.gov/circulars/25574) gives overlapping relative
  intervals, each with energy-flux and photon-flux limits.
- [GCN 34327](https://gcn.nasa.gov/circulars/34327) gives flux limits for 0.1,
  1, and 10 second search bins.
- [GCN 40696](https://gcn.nasa.gov/circulars/40696) reports separate epochs,
  each with its own observation start, exposure, and flux.
- [GCN 41361](https://gcn.nasa.gov/circulars/41361) reports an exposure but
  warns that the analyzed data are incomplete.
- [GCN 10128](https://gcn.nasa.gov/circulars/10128) names initial and extended
  emission intervals and gives flux and fluence limits for them.

Together, these examples show that bounds, duration, and exposure are distinct
pieces of scientific information and should not be substituted for one
another.
