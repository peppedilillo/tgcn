# Event names in the development GCN corpus

## Scope and counting

This reference audits the complete development split selected by
`benchmarks/manifest.jsonl`: 170 unique Circulars, made up of 137 records from
`benchmarks/data/benchmark.jsonl` and 33 from
`benchmarks/data/curated.jsonl`. A development record is one whose manifest
entry has `is_devel: true`. Every record was matched by `circularId` and its
subject and body were examined. The archive `eventId` field was not used as
evidence for a name or a relationship between names.

Counts are numbers of distinct Circulars, not raw occurrences. A name repeated
in the subject and body counts once in the **Any** column. **Names** counts
distinct designations using that form. Clearly identifiable changes in spacing
or capitalization count as one designation but remain separate written forms.
Different official designations remain different names even when they describe
the same transient.

The tables treat the core designation separately from surrounding prose. Thus
`the short-duration GRB 260527A` uses the core form `GRB 260527A`; the words
`short-duration` and `the` are context, not part of the designation. Mission or
alert qualifiers that recur as naming conventions are recorded separately.
Sentence-final punctuation is not part of a name. Slashes, parentheses,
hyphens, spaces, capitalization, and question marks that change how names are
presented are retained.

Generic phrases such as *this GRB*, *the burst*, *the transient*, and *the
event* are references to a name already in context, not shortened names. The
corpus does contain genuine shortened designations, most notably `IC260610A`
and bare GRB date codes such as `080319B`; those are included.

## Gamma-ray bursts: `GRB`

`GRB` is by far the largest family. A GRB designation occurs in 107 Circulars.
There are 76 identifiable GRB designations: 71 from 2025--2026 and five older
events cited for comparison. One additional malformed expression,
`GRB260504.40`, is best understood from its Circular as a rendering of
`GRB 260504B`, but the text itself does not say so explicitly.

### Core written forms

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `GRB 260310A` | 100 | 102 | 105 | 71 | Ordinary ASCII space. Examples include `triggered and located GRB 260212A` ([GCN 43740](https://gcn.nasa.gov/circulars/43740)), `The claimed GRB 260312A` ([GCN 43966](https://gcn.nasa.gov/circulars/43966)), and `LONG GRB 260708A` ([GCN 45295](https://gcn.nasa.gov/circulars/45295)). The count includes the older, letterless `GRB 060614` in [GCN 44768](https://gcn.nasa.gov/circulars/44768). |
| `GRB260310A` | 3 | 2 | 3 | 4 | Compact date-and-letter form. The four names are `GRB221009A`, `GRB260310A`, `GRB260402A`, and `GRB260809A`; see [GCN 44096](https://gcn.nasa.gov/circulars/44096), [GCN 44191](https://gcn.nasa.gov/circulars/44191), and [GCN 45338](https://gcn.nasa.gov/circulars/45338). |
| `GRB030329` | 0 | 1 | 1 | 1 | Compact historical name with no final letter: `previous GRB (GRB030329 at z=0.168)` in [GCN 44096](https://gcn.nasa.gov/circulars/44096). |
| `GRB 260415A` | 1 | 1 | 2 | 2 | The gap is a non-breaking space, U+00A0. It occurs in the subject of [GCN 44311](https://gcn.nasa.gov/circulars/44311) and the body of [GCN 44476](https://gcn.nasa.gov/circulars/44476), for `GRB 260415A` and `GRB 260421B`. Both names also occur elsewhere with an ordinary space. |
| `080319B` | 0 | 1 | 1 | 3 | A bare date code after the plural introduction `GRBs such as 080319B, 130427A, and 221009A` in [GCN 44096](https://gcn.nasa.gov/circulars/44096). These are shortened GRB names, not dates in that context. |
| `GRB 060614-like` | 0 | 1 | 1 | 1 | The name is followed directly by `-like` in `GRB 060614-like light-curve pattern`; the same Circular also writes `GRB 060614` separately ([GCN 44768](https://gcn.nasa.gov/circulars/44768)). |
| `GRB260504.40` | 0 | 1 | 1 | 1 written expression | An anomalous compact decimal form in `the SVOM GRB260504.40` ([GCN 44455](https://gcn.nasa.gov/circulars/44455)). Its subject says `SVOM GRB 260504B`, and both refer to the same observation, but the body form is preserved as an apparent error rather than treated as a normal GRB name. |

The compact-form body counts above exclude compact labels that occur only
inside URLs. Those are listed in the URL appendix.

### Recurring qualifiers

The same core name can be preceded by a mission, a class, or both. These words
do not create a new designation, but they are recurring ways of writing the
name and can be important when reading a subject.

| Written expansion | Circulars | Example |
|---|---:|---|
| `Fermi GRB 260421C` | 5 | `Fermi GRB 260421C` in [GCN 44370](https://gcn.nasa.gov/circulars/44370); the fifth case is body prose in [GCN 44368](https://gcn.nasa.gov/circulars/44368). |
| `Fermi LAT GRB 260708A` | 1 | Subject of [GCN 45123](https://gcn.nasa.gov/circulars/45123). |
| `Fermi GBM GRB 260310A` | 1 | Body of [GCN 43980](https://gcn.nasa.gov/circulars/43980). The mission and instrument are separated by a space. |
| `Fermi/GBM gamma-ray burst GRB260310A` | 1 | Body of [GCN 44096](https://gcn.nasa.gov/circulars/44096). This combines a slash-qualified instrument, an expanded class, and a compact name. |
| `SVOM GRB 260504B` or `SVOM GRB260504.40` | 2 | `the field of SVOM GRB 260307B` in [GCN 43947](https://gcn.nasa.gov/circulars/43947) and the inconsistent forms in [GCN 44455](https://gcn.nasa.gov/circulars/44455). |
| `SVOM/ECLAIRs GRB 260509A` | 1 | Body of [GCN 44514](https://gcn.nasa.gov/circulars/44514). |
| `SVOM/ECLAIRs and Fermi/GBM GRB 260510C` | 1 | Joint mission-and-instrument qualification in [GCN 44530](https://gcn.nasa.gov/circulars/44530). |
| `long-duration GRB 260316B` | 6 | [GCN 44111](https://gcn.nasa.gov/circulars/44111) and [GCN 44967](https://gcn.nasa.gov/circulars/44967). |
| `short-duration GRB 260527A` | 3 | [GCN 44286](https://gcn.nasa.gov/circulars/44286), [GCN 44459](https://gcn.nasa.gov/circulars/44459), and [GCN 44722](https://gcn.nasa.gov/circulars/44722). |
| `long GRB 260327A` | 4 | [GCN 44130](https://gcn.nasa.gov/circulars/44130), [GCN 44383](https://gcn.nasa.gov/circulars/44383), [GCN 44608](https://gcn.nasa.gov/circulars/44608), and [GCN 44997](https://gcn.nasa.gov/circulars/44997). |
| `short GRB 260602B` | 2 | [GCN 44736](https://gcn.nasa.gov/circulars/44736) and [GCN 45211](https://gcn.nasa.gov/circulars/45211). |
| `LONG GRB 260708A` | 1 | All-capital class word in [GCN 45295](https://gcn.nasa.gov/circulars/45295). |
| `gamma-ray burst GRB 260516D` | 6 | This redundant but common construction occurs in [GCN 43940](https://gcn.nasa.gov/circulars/43940), [GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44504](https://gcn.nasa.gov/circulars/44504), [GCN 44649](https://gcn.nasa.gov/circulars/44649), and [GCN 45270](https://gcn.nasa.gov/circulars/45270), and once with a compact name in GCN 44096. |
| `claimed GRB 260312A` | 1 | The name of a retracted event in [GCN 43966](https://gcn.nasa.gov/circulars/43966). |

Other one-off prose frames include `bright short burst GRB 260407B`
([GCN 44269](https://gcn.nasa.gov/circulars/44269)), `hard burst GRB 260428A`
([GCN 44423](https://gcn.nasa.gov/circulars/44423)), `burst GRB 260428A`
([GCN 44424](https://gcn.nasa.gov/circulars/44424)), `short burst GRB 260527A`
([GCN 44724](https://gcn.nasa.gov/circulars/44724)), and `possible faint burst
GRB 260807A` ([GCN 45355](https://gcn.nasa.gov/circulars/45355)). Each occurs in
one Circular. They describe the event class; the name itself retains the
ordinary spaced form.

### Designations present

The 71 contemporary names are:

`GRB 251113A`; `GRB 260207B`, `260208A`, `260211A`, `260212A`, `260214A`,
`260216A`, `260222A`, `260223A`, `260303A`, `260305A`, `260307B`, `260310A`,
`260311A`, `260311B`, `260312A`, `260312B`, `260313A`, `260316B`, `260327A`,
`260401A`, `260402A`, `260407B`, `260410A`, `260410B`, `260411A`, `260411C`, `260415A`,
`260421B`, `260421C`, `260428A`, `260429A`, `260429B`, `260504B`, `260509A`,
`260510C`, `260511A`, `260511B`, `260512A`, `260513A`, `260516D`, `260522B`,
`260526A`, `260527A`, `260529A`, `260530C`, `260601B`, `260602B`, `260607B`,
`260608A`, `260609A`, `260614A`, `260616A`, `260616B`, `260617A`, `260618A`,
`260618B`, `260703A`, `260705A`, `260705B`, `260708A`, `260714B`, `260718A`,
`260726A`, `260727A`, `260802A`, `260805A`, `260807A`, `260808A`, `260808C`,
and `260809A`.

The five historical comparison names are `GRB 030329`, `GRB 060614`,
`GRB 080319B`, `GRB 130427A`, and `GRB 221009A`. The source writes the first
and last in compact form, and writes the last three once as bare date codes.

Three names need role qualifications. `GRB 260608A` occurs only in the subject of
a duplicate-submission notice ([GCN 44869](https://gcn.nasa.gov/circulars/44869));
there is no scientific body. `GRB 260312A` is a claimed event explicitly
retracted as a solar flare ([GCN 43966](https://gcn.nasa.gov/circulars/43966)).
`GRB 260216A` is used in an initial localization and then retained in the
subject of a notice saying that the trigger was actually caused by distant
particles ([GCN 43765](https://gcn.nasa.gov/circulars/43765),
[GCN 43766](https://gcn.nasa.gov/circulars/43766)).
The non-GRB trigger notices in GCN 44007 and 44090 do not assign GRB names at
all.

## Einstein Probe transient names and trigger-only events

The normal Einstein Probe transient name is compact: `EP`, a six-digit date,
and a lower-case letter. Named EP transients occur in 51 Circulars and represent
33 identifiable designations. A persistent magnetar with a coordinate-based
`EP J...` name occurs in one more Circular. Three additional Circulars discuss
events only by an EP-WXT trigger number.

### Named EP transients

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `EP260416a` | 50 | 45 | 50 | 34 literal strings | The standard lower-case compact form; examples are `designated EP260405a` ([GCN 44222](https://gcn.nasa.gov/circulars/44222)), `fast X-ray transient EP260623a` ([GCN 45035](https://gcn.nasa.gov/circulars/45035)), and `EP260711a` ([GCN 45148](https://gcn.nasa.gov/circulars/45148)). The 34 strings include the apparent typo `EP260257a`; after resolving that exception, they represent 33 event designations. |
| `EP260227A` | 1 | 2 | 2 | 2 | Upper-case suffixes occur for `EP260227A` in [GCN 43884](https://gcn.nasa.gov/circulars/43884) and `EP260329A` in [GCN 44154](https://gcn.nasa.gov/circulars/44154). Other Circulars write the same names with lower-case `a`. |
| `EP 260214b` | 0 | 2 | 2 | 2 | A space after `EP` occurs in body prose for `EP 260214b` ([GCN 43764](https://gcn.nasa.gov/circulars/43764)) and `EP 260626a` ([GCN 45049](https://gcn.nasa.gov/circulars/45049)); both subjects use compact forms. |
| `EP260329b?` | 1 | 0 | 1 | 1 | A question mark immediately follows the tentative name in the subject of [GCN 44139](https://gcn.nasa.gov/circulars/44139). It marks uncertainty; it is not a suffix in the designation. |
| `EP J223759.5+531421` | 1 | 1 | 1 | 1 source | Coordinate-based persistent-source name in [GCN 45270](https://gcn.nasa.gov/circulars/45270). The body calls it a magnetar associated with `GRB 260802A`; it is not another date-based name for the burst. |

The 33 identifiable date-based EP names are:

`EP260213a`, `EP260214a`, `EP260214b`, `EP260221a`, `EP260223a`,
`EP260224a`, `EP260227a`, `EP260302a`, `EP260316a`, `EP260324a`,
`EP260329a`, `EP260329b`, `EP260405a`, `EP260416a`, `EP260417a`,
`EP260429a`, `EP260502a`, `EP260507a`, `EP260514a`, `EP260518a`,
`EP260527a`, `EP260530a`, `EP260601a`, `EP260602a`, `EP260602d`,
`EP260618a`, `EP260623a`, `EP260626a`, `EP260711a`, `EP260723a`,
`EP260727a`, `EP260728a`, and `EP260809a`.

`EP260257a` occurs once in [GCN 44724](https://gcn.nasa.gov/circulars/44724),
in a citation to the same localization that the next sentence calls
`EP260527a`. The subject and all other related Circulars use `EP260527a`. This
is therefore an apparent transposition error, not evidence for a separate
event, but the literal spelling is part of the corpus.

### EP-WXT trigger numbers

Six EP/WXT numeric identifiers occur in six Circulars. They are instrument
trigger or alert identifiers, not names in the `EP260405a` family.

| Form | Circulars | Identifiers | Meaning |
|---|---:|---:|---|
| `EP-WXT trigger 01709258455` | 5 | 5 | Subject wording in [GCN 43777](https://gcn.nasa.gov/circulars/43777), [GCN 43857](https://gcn.nasa.gov/circulars/43857), [GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44056](https://gcn.nasa.gov/circulars/44056), and [GCN 44139](https://gcn.nasa.gov/circulars/44139). |
| `EP-WXT alert 00199258890` | 1 | 1 | Body wording in [GCN 44027](https://gcn.nasa.gov/circulars/44027), whose subject pairs the trigger with `EP260316a`. |
| `EP/WXT trigger ID: 11900672904` | 1 | 1 | Parenthetical instrument ID following `designated EP260405a` in [GCN 44222](https://gcn.nasa.gov/circulars/44222). |
| `trigger 01709258652 detected by EP/WXT` | 1 | 1 | The body of [GCN 43857](https://gcn.nasa.gov/circulars/43857) omits `EP-WXT` before the number. |
| `triggered EP-WXT (ID: 00199258890)` | 1 | 1 | Another ordering in [GCN 44027](https://gcn.nasa.gov/circulars/44027). |

The six identifiers are `00199258890`, `01709258455`, `01709258652`,
`01709258989`, `01709259209`, and `11900672904`. GCNs 44027, 44139, and 44222
also supply an EP date name. GCNs 43777, 43857, and 44056 do not: their main
events are stellar flares referred to only by trigger number and description.

## IceCube neutrino events

Seven IceCube events occur in ten Circulars: six track alerts and one cascade
alert. The main track-alert subjects consistently use `IceCube-` with no space
after the hyphen. Two Fermi follow-up Circulars shorten that form to `IC` in
their bodies.

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `IceCube-260805A` | 9 | 3 | 9 | 6 | Full track-event form. Initial notices use it only in the subject, for example `IceCube-260217A - IceCube observation...` ([GCN 43768](https://gcn.nasa.gov/circulars/43768)). Follow-up bodies repeat it in [GCN 45142](https://gcn.nasa.gov/circulars/45142) and [GCN 45337](https://gcn.nasa.gov/circulars/45337); [GCN 45058](https://gcn.nasa.gov/circulars/45058) also uses it once in prose. |
| `IceCube-Cascade 260801A` | 1 | 1 | 1 | 1 | `Cascade` is joined to `IceCube` by a hyphen, but a space precedes the date: [GCN 45282](https://gcn.nasa.gov/circulars/45282). |
| `IC260610A` | 0 | 2 | 2 | 2 | Compact shortened aliases `IC260610A` and `IC260622A` occur repeatedly in Fermi-LAT prose ([GCN 45002](https://gcn.nasa.gov/circulars/45002), [GCN 45058](https://gcn.nasa.gov/circulars/45058)). Their subjects use the corresponding full IceCube names. |
| `IceCube-YYMMDDX` | 0 | 4 | 4 | 0 actual events | A literal template explaining the naming convention in [GCN 44017](https://gcn.nasa.gov/circulars/44017), [GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45018](https://gcn.nasa.gov/circulars/45018), and [GCN 45294](https://gcn.nasa.gov/circulars/45294). It is vocabulary about names, not an event mention. |

The track names are `IceCube-260217A`, `IceCube-260315A`,
`IceCube-260610A`, `IceCube-260622A`, `IceCube-260708A`, and
`IceCube-260805A`. The cascade is `IceCube-Cascade 260801A`.

Punctuation after the subject name follows two stable title patterns. Five
initial track notices use a spaced hyphen, as in
`IceCube-260622A - IceCube observation`; two later track-search subjects use a
colon, as in `IceCube-260805A: Upper limits`; and the cascade search also uses
a colon. The title delimiter is not part of the event name.

The strings `ICECUBE_Astrotrack_BRONZE`, `Gold/Bronze track alerts`, Kafka
topic names, and numeric AMON notice paths describe streams or notices. They
are not alternate names for an IceCube event.

## TNS `AT` transient names

Ten `AT` designations occur in 17 Circulars. Both `AT2026fgk` and
`AT 2026fgk` are common. The space changes freely between Circulars and even
between names for related objects; it does not indicate a different naming
authority.

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `AT2026fgk` | 6 | 8 | 9 | 6 | Compact form. Examples: `ZTF26aaglqak/AT2026dbl` ([GCN 43796](https://gcn.nasa.gov/circulars/43796)), `GRB 260310A / AT2026fgk` ([GCN 44022](https://gcn.nasa.gov/circulars/44022)), and `AT2026nik` ([GCN 44749](https://gcn.nasa.gov/circulars/44749)). This row also includes the historical `AT2018cow`. |
| `AT 2026fgk` | 5 | 7 | 8 | 5 | Spaced form. It appears with a GRB in [GCN 43980](https://gcn.nasa.gov/circulars/43980), as `GOTO26fez (AT 2026nuz)` in [GCN 44737](https://gcn.nasa.gov/circulars/44737), as a counterpart candidate in [GCN 44782](https://gcn.nasa.gov/circulars/44782), and as `AT 2026wki` in [GCN 45285](https://gcn.nasa.gov/circulars/45285). |
| `AT 2026FGK` | 0 | 1 | 1 | 1 | All-capital suffix in the body of [GCN 44067](https://gcn.nasa.gov/circulars/44067). The same Circular's subject says `AT2026fgk`, so this is a capitalization variant, not a different transient. |

The ten designations are `AT2018cow`, `AT2026dbl`, `AT2026fgk`,
`AT2026hir`, `AT2026ndp`, `AT2026nik`, `AT2026nuz`, `AT2026nwl`,
`AT2026stf`, and `AT2026wki`. `AT2018cow` is only a historical LFBOT used for
comparison in [GCN 43796](https://gcn.nasa.gov/circulars/43796) and
[GCN 44749](https://gcn.nasa.gov/circulars/44749). The other names refer to a
main transient or a proposed counterpart in the current corpus.

## Survey and counterpart names

These names label optical transients or counterpart candidates. Their presence
in a GRB or EP Circular does not by itself prove that the optical source and
the high-energy event have the same origin.

### ZTF

Three ZTF names occur in three Circulars. All use a compact `ZTF`, two-digit
year, and lower-case string.

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `ZTF26aaglqak` | 2 | 2 | 3 | 3 | `ZTF26aaglqak/AT2026dbl` in [GCN 43796](https://gcn.nasa.gov/circulars/43796), `ZTF26aapviim / AT2026hir` in [GCN 44120](https://gcn.nasa.gov/circulars/44120), and `SN 2026kid (ZTF26aatswhm)` in [GCN 44438](https://gcn.nasa.gov/circulars/44438). |

The names are `ZTF26aaglqak`, `ZTF26aapviim`, and `ZTF26aatswhm`.
In GCN 43796 the ZTF name occurs only in the subject; the body uses the AT
name. In GCN 44438 the ZTF name occurs only parenthetically in the body.

### GOTO

| Form | Subjects | Bodies | Any | Names | Example and role |
|---|---:|---:|---:|---:|---|
| `GOTO26fez` | 0 | 1 | 1 | 1 | `A new optical transient, GOTO26fez (AT 2026nuz)` in [GCN 44737](https://gcn.nasa.gov/circulars/44737). It lies inside the GRB localization, but the authors explicitly retain the possibility of a Galactic flare or cataclysmic variable. |

`GOTO` without a trailing designation is the survey or collaboration, not an
event name.

### MASTER optical transient

| Form | Subjects | Bodies | Any | Names | Example and role |
|---|---:|---:|---:|---:|---|
| `MASTER OT J150237.02-435307.7` | 1 | 2 | 2 | 1 | Named as the optical counterpart of `GRB 260708A` in [GCN 45123](https://gcn.nasa.gov/circulars/45123), then listed with `AT 2026stf` in [GCN 45295](https://gcn.nasa.gov/circulars/45295). The `J` coordinate string and its decimal precision are part of the name. |

The prose phrase `MASTER optical counterpart` is not another designation.
MASTER target and report numbers elsewhere in the corpus are also not names.

## Supernovae: `SN`

Four supernova names occur in four Circulars: two current names and two
historical comparison objects.

| Form | Subjects | Bodies | Any | Names | Examples and notes |
|---|---:|---:|---:|---:|---|
| `SN 2026kid` | 3 | 2 | 3 | 2 | Spaced current form for `SN 2026kid` in [GCN 44438](https://gcn.nasa.gov/circulars/44438) and `SN 2026stf` in [GCN 45283](https://gcn.nasa.gov/circulars/45283) and [GCN 45295](https://gcn.nasa.gov/circulars/45295). |
| `SN1998bw` | 0 | 1 | 1 | 2 | Compact historical names `SN1998bw` and `SN2006aj`, both comparisons in [GCN 44096](https://gcn.nasa.gov/circulars/44096). |

Classification can precede the name: `Type II SN 2026kid`, `type Ic-BL SN
2026stf`, and `benchmark SN1998bw`. The all-capital family prefix remains
unchanged. Generic phrases such as `a possible emerging supernova`, `the SN`,
and `a template Ic-BL SN` are not names.

`SN 2026stf` and `AT 2026stf` are two official forms for the same optical
transient at different classification stages, not merely two spellings of one
prefix. Their relationship to `GRB 260708A` is discussed below.

## Other event and source families

### Fast radio burst

| Form | Subjects | Bodies | Any | Names | Example and role |
|---|---:|---:|---:|---:|---|
| `FRB 20240114A` | 0 | 1 | 1 | 1 | A spaced `FRB` plus eight-digit date and letter. It is a previously studied event mentioned only as the original application of an analysis method in [GCN 44408](https://gcn.nasa.gov/circulars/44408), not the event discussed by that Circular. |

No compact FRB spelling occurs.

### SGR-associated burst

| Form | Subjects | Bodies | Any | Names | Example and role |
|---|---:|---:|---:|---:|---|
| `SGR 1E1841-045` | 1 | 1 | 1 | 1 persistent source | The subject says `a bright burst from SGR 1E1841-045`; the body concludes that the unnamed burst likely originated from that source ([GCN 44448](https://gcn.nasa.gov/circulars/44448)). |

`SGR 1E1841-045` is the name of a persistent soft gamma repeater, not a dated
name assigned to the individual burst. The individual burst is described by
its time and by its source. The URL contains a separate date-and-time label,
listed in the URL appendix.

### Swift coordinate names used as historical events

| Form | Subjects | Bodies | Any | Names | Example and role |
|---|---:|---:|---:|---:|---|
| `Swift J1644+57` | 0 | 1 | 1 | 3 | `Swift J1644+57`, `Swift J2058+05`, and `Swift J1112-82` are cited together as examples of jetted tidal disruption events in [GCN 45105](https://gcn.nasa.gov/circulars/45105). They are comparison events, not candidate names for either GRB in that Circular. |

These names share the `Swift J` mission-and-coordinate style. Other `J`
strings in the corpus often name persistent sources, hosts, or calibrators
rather than events; those cases are separated below.

### Gravitational-wave names

No gravitational-wave event designation occurs in the development split.
`Gravitational-wave` appears in the expansion of the telescope name
*Gravitational-wave Optical Transient Observer* in GOTO Circulars. It does not
introduce a gravitational-wave event. `Gravitational wave` also appears in the
expanded name of the GECAM mission. Neither use is an event-name mention.

## Relationships between names

A slash or pair of parentheses is not enough to decide what two names mean.
The prose establishes several different relationships. The table preserves the
strength of the source wording.

### Different spellings of one designation

| Designation | Written forms | Evidence |
|---|---|---|
| `GRB 260310A` | `GRB 260310A`, `GRB260310A` | The compact form is used throughout [GCN 44096](https://gcn.nasa.gov/circulars/44096); eight other Circulars use the spaced form. |
| `GRB 260809A` | `GRB260809A` in the subject, `GRB 260809A` in the body | Both occur in [GCN 45338](https://gcn.nasa.gov/circulars/45338). |
| `GRB 260415A`, `GRB 260421B` | Ordinary space and non-breaking space | The non-breaking-space forms occur in [GCN 44311](https://gcn.nasa.gov/circulars/44311) and [GCN 44476](https://gcn.nasa.gov/circulars/44476). |
| `EP260227a` | `EP260227a`, `EP260227A` | The lower-case form occurs in GCNs 43875, 43876, and 43881; the upper-case form occurs in [GCN 43884](https://gcn.nasa.gov/circulars/43884). |
| `EP260329a` | `EP260329a`, `EP260329A` | Both occur in [GCN 44154](https://gcn.nasa.gov/circulars/44154). |
| `EP260214b`, `EP260626a` | Compact and `EP 260214b` / `EP 260626a` | The spaced body forms occur in [GCN 43764](https://gcn.nasa.gov/circulars/43764) and [GCN 45049](https://gcn.nasa.gov/circulars/45049). |
| `AT2026fgk` | `AT2026fgk`, `AT 2026fgk`, `AT 2026FGK` | Eight Circulars use the name. [GCN 44067](https://gcn.nasa.gov/circulars/44067) alone contains both compact lower-case and spaced upper-case forms. |
| `IceCube-260610A`, `IceCube-260622A` | Full IceCube name and `IC260610A` / `IC260622A` | Each Fermi-LAT follow-up uses a full subject and shortened body form: [GCN 45002](https://gcn.nasa.gov/circulars/45002) and [GCN 45058](https://gcn.nasa.gov/circulars/45058). |

The compact GRB names `GRB260402A` and `GRB260809A` are ordinary spacing
variants even though only one of the variants may occur for that event in the
split. By contrast, `GRB260504.40` is not regular enough to normalize silently.

### Different official names for the same optical transient

| Names | Circulars | What the corpus says |
|---|---:|---|
| `ZTF26aaglqak` / `AT2026dbl` | 1 | The subject of [GCN 43796](https://gcn.nasa.gov/circulars/43796) joins the names with `/`; the body calls `AT2026dbl` a transient discovered by ZTF. |
| `ZTF26aapviim` / `AT2026hir` | 1 | [GCN 44120](https://gcn.nasa.gov/circulars/44120) explicitly introduces `ZTF26aapviim / AT2026hir` as one optical counterpart. |
| `ZTF26aatswhm` / `SN 2026kid` | 1 | [GCN 44438](https://gcn.nasa.gov/circulars/44438) writes `SN 2026kid (ZTF26aatswhm)` and describes one discovered supernova. |
| `GOTO26fez` / `AT 2026nuz` | 1 | [GCN 44737](https://gcn.nasa.gov/circulars/44737) introduces `A new optical transient, GOTO26fez (AT 2026nuz)`. |
| `AT 2026stf` / `SN 2026stf` / `MASTER OT J150237.02-435307.7` | 3 | MASTER names the optical source in [GCN 45123](https://gcn.nasa.gov/circulars/45123); [GCN 45283](https://gcn.nasa.gov/circulars/45283) calls `AT 2026stf` the GRB counterpart and identifies emerging SN features; [GCN 45295](https://gcn.nasa.gov/circulars/45295) gives the AT and MASTER names parenthetically while using `SN 2026stf` as the classified name. |

These are different survey or registry designations, not formatting variants.
For `AT 2026stf` and `SN 2026stf`, the shared suffix reflects the same TNS
object while the prefix records its classification.

### High-energy event and counterpart associations

| Names | Circulars | Relationship stated in the corpus |
|---|---:|---|
| `EP260214a` and `GRB 260214A` | 1 | The FXT event is `coincident with` the GRB in [GCN 43761](https://gcn.nasa.gov/circulars/43761). This is a cross-band association, not a spelling change. |
| `GRB 260310A` and `AT2026fgk` | 8 | Five subjects use a slash. Bodies range from `possible counterpart` in [GCN 43980](https://gcn.nasa.gov/circulars/43980) to `likely counterpart` in [GCN 43994](https://gcn.nasa.gov/circulars/43994) and `optical counterpart` in [GCN 44067](https://gcn.nasa.gov/circulars/44067). The AT name belongs to the optical transient. |
| `GRB 260429B` and `EP260429a` | 1 | The subject of [GCN 44434](https://gcn.nasa.gov/circulars/44434) joins them with ` / `. The body instead says `the EP GRB 260429A`; because both the letter and wording conflict, the relationship is left uncertain. |
| `GRB 260527A` and `EP260527a` | 3 | [GCN 44722](https://gcn.nasa.gov/circulars/44722) says the two detections may have a common origin; [GCN 44724](https://gcn.nasa.gov/circulars/44724) says the association is strongly supported; [GCN 44736](https://gcn.nasa.gov/circulars/44736) calls it likely. They retain separate official names. |
| `GRB 260601B` and `EP260601a` | 2 | Both [GCN 44768](https://gcn.nasa.gov/circulars/44768) and [GCN 44803](https://gcn.nasa.gov/circulars/44803) repeatedly present the names as one compound target. |
| `GRB 260618A` and `EP260618a` | 1 | [GCN 44978](https://gcn.nasa.gov/circulars/44978) says the EP transient `may be the X-ray afterglow` of the GRB. This is tentative counterpart language, not an alias assertion. |
| `EP260324a`, `ZTF26aapviim`, and `AT2026hir` | 1 | The ZTF/AT object is introduced as the optical counterpart of the EP transient in [GCN 44120](https://gcn.nasa.gov/circulars/44120). ZTF and AT are names for one optical object; the EP name remains the X-ray event name. |
| `EP260518a` and `AT2026ndp` | 1 | [GCN 44695](https://gcn.nasa.gov/circulars/44695) says the optical transient is `associated with` the EP sub-threshold event. |
| `EP260530a` and `AT 2026nwl` | 1 | [GCN 44782](https://gcn.nasa.gov/circulars/44782) calls the AT object an `optical counterpart candidate`. |
| `GRB 260708A`, `AT/SN 2026stf`, and the MASTER name | 3 | The MASTER source is called the optical counterpart in GCN 45123; GCN 45283 confirms an associated broad-lined type-Ic supernova; GCN 45295 says the SN `appears associated` with the GRB. These names cover the gamma-ray event and its optical/SN counterpart, not interchangeable spellings. |

`GOTO26fez` / `AT 2026nuz` is only a transient inside the localization of
`GRB 260529A`; [GCN 44737](https://gcn.nasa.gov/circulars/44737) does not claim
a secure counterpart and explicitly offers unrelated Galactic explanations.

### Associated sources and distinct events

- `GRB 260802A/EP J223759.5+531421` in
  [GCN 45270](https://gcn.nasa.gov/circulars/45270) visually resembles an alias
  pair. The body instead says the named magnetar lies in the error box and may
  be associated with the new burst. One name is an event; the other is a
  persistent source.
- `SGR 1E1841-045` similarly names a persistent source from which an unnamed
  burst likely originated. It is not the burst's second official name.
- `GRB 260705A` and `GRB 260705B` are two detections about 11 hours apart in
  [GCN 45105](https://gcn.nasa.gov/circulars/45105). The authors consider
  whether they came from the same source and form an ultra-long event. The
  corpus does not collapse the two GRB names.
- `GRB 060614`, `GRB 030329`, `GRB 080319B`, `GRB 130427A`, `GRB 221009A`,
  `SN1998bw`, `SN2006aj`, `AT2018cow`, `FRB 20240114A`, and the three
  `Swift J...` events are historical examples or method references. They are
  not aliases or counterparts of the main events in their Circulars.

## Compound presentation and punctuation

The corpus uses several visual conventions for related names. The punctuation
does not guarantee a particular physical relationship.

| Presentation | Circulars | Examples |
|---|---:|---|
| No spaces around `/` | 4 | `ZTF26aaglqak/AT2026dbl` ([GCN 43796](https://gcn.nasa.gov/circulars/43796)); `GRB 260527A/EP260527a` ([GCN 44736](https://gcn.nasa.gov/circulars/44736)); `GRB 260601B/EP260601a` ([GCN 44768](https://gcn.nasa.gov/circulars/44768)); `GRB 260802A/EP J223759.5+531421` ([GCN 45270](https://gcn.nasa.gov/circulars/45270)). |
| Spaces on both sides of `/` | 10 | `GRB 260310A / AT 2026fgk` ([GCN 43980](https://gcn.nasa.gov/circulars/43980)); `EP260530a / AT 2026nwl` ([GCN 44782](https://gcn.nasa.gov/circulars/44782)); `ZTF26aapviim / AT2026hir` ([GCN 44120](https://gcn.nasa.gov/circulars/44120)); `GRB 260601B / EP260601a` ([GCN 44803](https://gcn.nasa.gov/circulars/44803)); `SN 2026stf / GRB 260708A` ([GCN 45295](https://gcn.nasa.gov/circulars/45295)). |
| Space before `/`, none after | 2 | `GRB 260310A / AT2026fgk` in [GCN 44022](https://gcn.nasa.gov/circulars/44022) and [GCN 44067](https://gcn.nasa.gov/circulars/44067). |
| Parenthetical second name | 3 | `EP260518a (AT2026ndp)` ([GCN 44695](https://gcn.nasa.gov/circulars/44695)); `GOTO26fez (AT 2026nuz)` ([GCN 44737](https://gcn.nasa.gov/circulars/44737)); `SN 2026kid (ZTF26aatswhm)` ([GCN 44438](https://gcn.nasa.gov/circulars/44438)). |
| Parenthetical uncertain name | 1 | `EP-WXT trigger 01709259209 (EP260329b?)` in [GCN 44139](https://gcn.nasa.gov/circulars/44139). |
| Comma-separated names in parentheses | 1 | `The optical counterpart (AT 2026stf, MASTER OT J150237.02-435307.7)` in [GCN 45295](https://gcn.nasa.gov/circulars/45295). |
| Name, colon, ASCII space | 138 subjects | The dominant title boundary, for example `GRB 260212A: Fermi GBM Observation` in [GCN 43740](https://gcn.nasa.gov/circulars/43740). The colon is outside the name. |
| Name, colon, non-breaking space | 2 subjects | `GRB 260212A: Glowbug...` in [GCN 43719](https://gcn.nasa.gov/circulars/43719) and `GRB 260415A: Insight-HXMT...` in [GCN 44311](https://gcn.nasa.gov/circulars/44311). |
| Name and colon with no following whitespace | 1 subject | `EP260623a:refined analysis...` in [GCN 45035](https://gcn.nasa.gov/circulars/45035). |

The ten-Circular count for fully spaced slashes counts each Circular once;
several contain more than one occurrence. The colon rows count subjects, not
names; they show title formatting and do not make the colon part of a
designation.

## Similar-looking strings that are not event names

### Persistent sources, hosts, field sources, and calibrators

Coordinate-style names require context. `Swift J1644+57` is used as the name
of a historical transient, while `SDSS J084412.34+820110.9` is a proposed host
galaxy and `J1239-1023` is a radio calibrator.

| Role | Circulars | Distinct strings | Forms and examples |
|---|---:|---:|---|
| Stars associated with EP trigger-only flares | 3 | 3 | `RX J0920.0+3052` ([GCN 43777](https://gcn.nasa.gov/circulars/43777)), `LP 435-538` ([GCN 43857](https://gcn.nasa.gov/circulars/43857)), and `1RXS J073101.9+460030` ([GCN 44056](https://gcn.nasa.gov/circulars/44056)). These are stellar-source names, not names of the individual flares. |
| Fermi catalog sources in IceCube regions | 4 | 4 | `4FGL J2035.0+3632`, `4FGL J2030.0+3641` ([GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45002](https://gcn.nasa.gov/circulars/45002)); `FL16Y 1134.2+0051` ([GCN 45058](https://gcn.nasa.gov/circulars/45058)); and `FL16Y J0402.5+2615` ([GCN 45294](https://gcn.nasa.gov/circulars/45294)). These are cataloged gamma-ray sources, not neutrino-event aliases or newly reported transients. |
| Pulsars associated with catalog sources | 2 | 2 | `PSR J2034+3632` and `PSR J2030+3641` in [GCN 44899](https://gcn.nasa.gov/circulars/44899) and [GCN 45002](https://gcn.nasa.gov/circulars/45002). |
| Host or embedded galaxies | 3 | 4 written strings | `SDSS J084412.34+820110.9` ([GCN 44120](https://gcn.nasa.gov/circulars/44120)); `NGC 5907` ([GCN 44438](https://gcn.nasa.gov/circulars/44438)); and `WISEA J035312.50-313908` / `WISEA J035312.50-313908.7` ([GCN 45105](https://gcn.nasa.gov/circulars/45105)). The two WISEA strings are short and full-precision renderings of the catalog source containing the candidate counterpart. |
| Possible radio counterpart to a catalog source | 1 | 1 | `CRATES J1133+0058` is a tentative counterpart to `FL16Y 1134.2+0051`, not to the IceCube event, in [GCN 45058](https://gcn.nasa.gov/circulars/45058). |
| Radio calibrators | 2 | 2 | `3C286` and `J1239-1023` in [GCN 43952](https://gcn.nasa.gov/circulars/43952) and [GCN 44476](https://gcn.nasa.gov/circulars/44476). |

Catalog names such as `Pan-STARRS DR1`, `Legacy Survey DR10`, `Gaia DR3`,
`USNO-B1.0`, `4FGL-DR4`, `3FHL`, and `5FGL` identify catalogs or releases, not
events. Instrument and telescope names containing digits, such as `GRID-11B`,
`BOOTES-7`, `DeCoR-1`, and `AZT-33IK`, likewise do not name events.

### Trigger and observation identifiers

The following numeric strings often contain a date and can resemble compact
event names. Their surrounding words identify them as instrument or pipeline
records.

| Identifier family | Circulars | Distinct identifiers | Evidence and examples |
|---|---:|---:|---|
| Fermi GBM trigger pair | 23 | 22 underlying triggers, 23 written pairs | `trigger 792611353/260212742` in [GCN 43740](https://gcn.nasa.gov/circulars/43740) and `trigger 803272919/ 260616140` in [GCN 44960](https://gcn.nasa.gov/circulars/44960). The right-hand value is still a trigger component, not a shortened GRB name. Trigger 792969362 appears with and without a decimal fraction in [GCN 43765](https://gcn.nasa.gov/circulars/43765) and [GCN 43766](https://gcn.nasa.gov/circulars/43766), producing 23 literal pairs for 22 triggers. |
| Fermi pipeline token | 1 | 1 | `fermi_801715802` in [GCN 44737](https://gcn.nasa.gov/circulars/44737) is attached to the GBM detection citation, not used as the GRB name. |
| SVOM burst ID | 11 | 10 | Forms such as `SVOM burst-id sb26041001` and `SVOM trigger reference: sb26040702`; see [GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44269](https://gcn.nasa.gov/circulars/44269), and [GCN 45270](https://gcn.nasa.gov/circulars/45270). `sb26080210` occurs in two Circulars about `GRB 260802A`. |
| EP/WXT numeric ID | 6 | 6 | The six trigger and alert numbers cataloged in the EP section. Three events never receive an `EPyymmddx` name in this split. |
| CALET trigger number | 1 | 1 | `trigger #1470192693` accompanies `GRB 260808A` in [GCN 45347](https://gcn.nasa.gov/circulars/45347). |
| MASTER trigger number | 1 | 1 | `trigger No 1777887197` occurs beside the malformed `GRB260504.40` in [GCN 44455](https://gcn.nasa.gov/circulars/44455). |

GCN Circular numbers, `GCN#...` variants, ATel and AstroNote numbers, TNS
report numbers, MJD and calendar dates, `T0` expressions, sky coordinates,
proposal IDs, publication identifiers, and ATLAS table-row observation codes
are also excluded. Some share digits with an event date, but none is presented
as the name of an astrophysical event.

## Inconsistent and exceptional cases

- **GCN 44434:** the subject says `GRB 260429B / EP260429a`, while the body
  says `the EP GRB 260429A`. The Circular does not resolve the `A`/`B`
  difference or explain `EP GRB`. All three literal forms are retained; no
  additional alias claim is made.
- **GCN 44724:** `EP260257a` appears once, followed by the correct
  `EP260527a` in the next sentence. The cited date and all related Circulars
  support a transposition error, but the source spelling remains documented.
- **GCN 44455:** `SVOM GRB 260504B` in the subject becomes
  `SVOM GRB260504.40` in the body. The decimal expression is treated as a
  malformed rendering, not a new naming family.
- **GCN 44154:** the subject and first body use `EP260329a`; the final
  sentence says `EP260329A`. This is a case variant.
- **GCN 43884:** `EP260227A` uses an upper-case suffix throughout, while three
  other Circulars use `EP260227a` for the same Einstein Probe event.
- **GCN 44139:** the subject writes `EP260329b?`, explicitly marking the
  proposed date name as uncertain. The body refers to the trigger number and
  does not repeat the EP name.
- **GCN 44869:** the subject names `GRB 260608A`, but the body is only a
  duplicate-submission notice.
- **GCN 45355:** the name is consistently `GRB 260807A`, but the body gives
  `2025-08-07` as its trigger date. The conflicting calendar date is not an
  alternate event name.
- **GCN 43966:** `GRB 260312A` is a name for a claimed event that the Circular
  retracts as a solar flare. A retracted name is still an observed name.
- **GCN 43766:** the subject retains `GRB 260216A`, while the body says the
  trigger is not a GRB and was likely caused by distant particles.
- **GCNs 44007 and 44090:** the subjects say that a Fermi trigger `is not a
  GRB`, but never assign it a GRB designation. The date-like right half of each
  trigger pair must not be promoted to one.

There are no remaining unclassified event-like strings. The exceptional forms
above are the complete unclassified or malformed set.

## Event-like labels inside URLs and filenames

This section is separate because a URL path is machine-facing text, not prose.
These labels are not included in the subject/body format counts above.

| Embedded form | Circulars | Distinct labels | Meaning and examples |
|---|---:|---:|---|
| `GRB260207_T47529` | 9 | 9 | Konus/IPN paths combine `GRB`, a six-digit date without the event letter, `_T`, and seconds of day. Examples are `GRB260207_T47529` ([GCN 43712](https://gcn.nasa.gov/circulars/43712)), `GRB260212_T64149` ([GCN 43769](https://gcn.nasa.gov/circulars/43769)), and `GRB260616_T12085` ([GCN 44967](https://gcn.nasa.gov/circulars/44967)). These are report-directory labels, not additional prose names. |
| `GRB260207B` and `GRID_GRB260207B_ltcv.pdf` | 1 | 2 forms for 1 event | Directory and filename forms in [GCN 43710](https://gcn.nasa.gov/circulars/43710). Both retain the GRB letter. |
| `GRB260312B` and `GRID_260312B_ltcv.pdf` | 1 | 2 forms for 1 event | The directory retains `GRB`; the filename drops it in [GCN 44018](https://gcn.nasa.gov/circulars/44018). |
| `GRB260310A` | 1 | 1 | A compact directory name in [GCN 44053](https://gcn.nasa.gov/circulars/44053). The same designation also has genuine prose uses elsewhere. |
| `GRB260602B_LC_Avion.png` | 1 | 1 | Image filename in [GCN 45211](https://gcn.nasa.gov/circulars/45211). |
| `gecambgrb260428A`, `svgrb260410B`, `hxmtgrb260415A` | 10 | 10 instrument-event labels for 9 GRBs | Lower-case instrument prefix joined to lower-case `grb` and a date name. Examples: [GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44311](https://gcn.nasa.gov/circulars/44311), [GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44768](https://gcn.nasa.gov/circulars/44768), and [GCN 45174](https://gcn.nasa.gov/circulars/45174). `GRB 260428A` has both GECAM and SVOM labels. Suffixes such as `_amati` and `_xag_pre` describe the plotted product. |
| `/SGRs/260502_T20396/` | 1 | 1 | Date-and-time report directory for the unnamed burst associated with `SGR 1E1841-045` in [GCN 44448](https://gcn.nasa.gov/circulars/44448). |
| `/object/2026stf` | 1 | 1 | TNS object slug linked directly after the MASTER name in [GCN 45123](https://gcn.nasa.gov/circulars/45123). Later Circulars give the prose forms `AT 2026stf` and `SN 2026stf`. |

Several other machine strings contain dates but are not event-name forms:
Fermi `bn260216886`-style URL paths occur for 11 GBM triggers; five IceCube
AMON URLs use pairs such as `142956_64385264`; and AstroSat uses
`ET20260616T070516`. These are data, notice, or observation identifiers. Generic
paths such as `/missions/icecube`, query text such as `?q=grb`, and the domain
`grbspec.eu` contain class words but no event label.

## Compact reference

| Family | Circulars | Distinct names | Observed prose forms |
|---|---:|---:|---|
| GRB | 107 | 76 identifiable GRBs, plus 1 malformed expression | `GRB 260310A`; `GRB260310A`; `GRB 260415A` with a non-breaking space; letterless `GRB 060614` and `GRB030329`; bare `080319B`; derived `GRB 060614-like`; anomalous `GRB260504.40` |
| Einstein Probe dated transient | 51 | 33, plus 1 apparent typo | `EP260416a`; upper-case-suffix `EP260227A`; spaced `EP 260214b`; uncertain `EP260329b?`; erroneous `EP260257a` |
| Einstein Probe coordinate source | 1 | 1 persistent magnetar | `EP J223759.5+531421` |
| EP/WXT trigger-only reference | 6 | 6 trigger IDs; 3 have no date name | `EP-WXT trigger 01709258455`; `EP-WXT alert 00199258890`; `EP/WXT trigger ID: 11900672904`; bare `trigger ... detected by EP/WXT` |
| IceCube | 10 | 7 events | `IceCube-260805A`; `IceCube-Cascade 260801A`; short `IC260610A`; literal template `IceCube-YYMMDDX` is not an event |
| TNS AT | 17 | 10 | `AT2026fgk`; `AT 2026fgk`; `AT 2026FGK` |
| ZTF | 3 | 3 | `ZTF26aaglqak` |
| GOTO transient | 1 | 1 | `GOTO26fez` |
| MASTER optical transient | 2 | 1 | `MASTER OT J150237.02-435307.7` |
| Supernova | 4 | 4 | `SN 2026kid`; compact historical `SN1998bw` |
| Fast radio burst | 1 | 1 historical event | `FRB 20240114A` |
| SGR | 1 | 1 persistent source; individual burst unnamed | `SGR 1E1841-045` |
| Swift coordinate transient | 1 | 3 historical events | `Swift J1644+57`, `Swift J2058+05`, `Swift J1112-82` |
| Gravitational-wave event | 0 | 0 | No event designation; apparent matches are instrument-name expansions |

Counts overlap because one Circular can mention several names, families, or
historical examples. They should not be summed to obtain a corpus total.

## Coverage check

- All 170 `is_devel: true` manifest entries joined to exactly one raw Circular:
  137 randomized records and 33 curated records.
- Every subject and complete body was included, including tables, citations,
  and visible URLs. No name or relationship was taken from `eventId`.
- 165 Circulars contain at least one event or associated-source designation
  documented above.
- The remaining five contain no assigned event name. GCNs
  [43777](https://gcn.nasa.gov/circulars/43777),
  [43857](https://gcn.nasa.gov/circulars/43857), and
  [44056](https://gcn.nasa.gov/circulars/44056) discuss stellar flares only by
  EP-WXT trigger number. GCNs
  [44007](https://gcn.nasa.gov/circulars/44007) and
  [44090](https://gcn.nasa.gov/circulars/44090) report Fermi triggers that are
  explicitly not GRBs and give no event designation.
- Every additional named transient, historical event, candidate counterpart,
  persistent associated source, host, field source, catalog source, and
  calibrator found during the audit is assigned to a documented family or to
  the non-event table.
- Every date-like trigger, alert, notice, observation, and URL label found in
  the same sweep is either cataloged in its boundary section or covered by an
  explicit exclusion rule.
- The only unresolved or malformed event-name strings are the cases listed in
  **Inconsistent and exceptional cases**. There are no leftover unclassified
  event-name mentions in the development split.
