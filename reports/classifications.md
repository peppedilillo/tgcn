# Event classifications in the development GCN corpus

## Scope and counting

This reference audits the complete development split selected by
`benchmarks/manifest.jsonl`: 170 unique Circulars, made up of 137 records from
`benchmarks/data/benchmark.jsonl` and 33 from
`benchmarks/data/curated.jsonl`. Every development record was matched by
`circularId`, and its complete subject and body were examined. The manifest
`eventId` field was used only to select records, not as evidence for a class.

The inventory starts from the words used in the Circulars. It does not impose
an outside taxonomy. A class is included when the text assigns it to an event
or object, proposes it as a possibility, rejects it, retracts it, or discusses
it as a comparison. A class embedded in an event designation, such as `GRB`
or `SN`, is also an explicit class statement. By contrast, `EP260416a` and
`AT2026fgk` are names whose prefixes do not determine a physical class.

Counts are numbers of distinct Circulars, not raw occurrences. Repetition in
the subject and body counts once. Event counts combine spelling variants only
when the corpus establishes that they are the same event. A Circular can count
under several rows: `a possible long-duration Type I GRB`, for example, is a
GRB, a long-duration claim, a Type I claim, and a tentative claim.

The **target** of a classification is kept explicit:

- **Main event** means the burst, transient, trigger, or neutrino alert that is
  the principal subject of the Circular.
- **Counterpart** means an optical, X-ray, or other source proposed or accepted
  as emission associated with the main event.
- **Host** means a galaxy or other object proposed as the environment of the
  event or counterpart.
- **Field source** means a catalogued or newly detected object in the search
  region that is not claimed to be the main event.
- **Known or comparison object** means a persistent source, historical event,
  or example introduced to support or contrast with a current interpretation.

Representative quotations are short, and each row cites no more than five
Circulars. Counts can therefore be larger than the displayed reference set.

## How classification strength is expressed

The corpus does not use one controlled confidence scale. This report preserves
the source wording rather than translating it into probabilities.

| Kind of claim | Observed wording | How it is treated |
|---|---|---|
| Direct | `is a GRB`, `the long-duration GRB`, `Type II SN` | An asserted class. |
| Strong or confirmed | `well classified`, `clearly`, `confirms`, `we conclude` | An asserted class with explicit support. |
| Likely | `likely LONG GRB`, `likely a stellar flare`, `likely originated` | A positive but non-final claim. |
| Tentative | `possible`, `possibly`, `candidate`, `could be`, `may be` | A class or association retained as uncertain. |
| Compatible | `consistent with Type I GRBs`, `features consistent with ... Ic-BL` | A class claim only when the complement is a class. A matching position, flux, or redshift is evidence, not a class. |
| Suggested by evidence | `suggest a magnetar X-ray burst`, `support the classification` | The Circular explicitly converts observations into a proposed class. |
| Negative | `not a GRB`, `disfavor ... as an AGN`, `not yet ruled out` | The rejected or still-open class is retained with its polarity. |
| Superseded | `initially classified`, `in fact`, `actually`, `retraction` | Both the earlier and replacement classes are retained in order. |
| Comparison only | `reminiscent of`, `comparable to`, `prototypical` | The comparison class is recorded, but is not assigned to the current event. |

Words such as `likely` can qualify a measurement rather than a class. For
example, a `likely redshift` is not a likely event class. Likewise, a source
whose position is `consistent with` an error circle has not thereby been
classified.

## Gamma-ray bursts

### Broad GRB class

`GRB` is both a class abbreviation and part of an event name. A GRB
designation occurs in 107 Circulars. These contain 76 identifiable GRB names:
71 contemporary events and five historical comparison events. The anomalous
body form `GRB260504.40` is additional source text, apparently referring to
`GRB 260504B`, but is not counted as a new event.

This footprint is not a count of secure GRBs. It includes a claimed event that
is retracted as a solar flare and a named Fermi trigger later attributed to
particles.

| Observed form | Circulars | Events or targets | Meaning and examples |
|---|---:|---:|---|
| `GRB 260310A`, including compact and spacing variants | 107 | 76 named GRBs, plus one malformed expression | Broad GRB designation. `triggered and located GRB 260212A` ([GCN 43740](https://gcn.nasa.gov/circulars/43740)); `gamma-ray burst GRB 260802A` ([GCN 45270](https://gcn.nasa.gov/circulars/45270)). |
| `gamma-ray burst GRB ...` | 6 | 6 | Redundant expanded class plus designation, for example `gamma-ray burst GRB 260516D` ([GCN 44649](https://gcn.nasa.gov/circulars/44649)). |
| `claimed GRB` | 1 | 1 | The prior claim is named only to retract it: `The claimed GRB 260312A` ([GCN 43966](https://gcn.nasa.gov/circulars/43966)). |
| `tentatively classified as a GRB` | 3 | 3 triggers | All three are immediately rejected in the same Circular ([GCN 43766](https://gcn.nasa.gov/circulars/43766), [GCN 44007](https://gcn.nasa.gov/circulars/44007), [GCN 44090](https://gcn.nasa.gov/circulars/44090)). |
| `not a GRB` / `not due to a GRB` | 3 | 3 triggers | Explicit negative classification in the same three Circulars. |
| `initially classified as Distant Particles ... in fact a GRB` | 1 | 1 | A reversal in the other direction for GRB 260805A ([GCN 45286](https://gcn.nasa.gov/circulars/45286)). |

The expanded phrase `gamma-ray burst(s)` occurs more widely in instrument
descriptions and generic mission text. Those uses are not extra event
classifications. Generic later references such as `the burst` or `this GRB`
inherit an already stated class and are not separate forms.

### Long-family wording

Long-family wording occurs in 24 Circulars and applies to 23 current event
targets. The difference is GRB 260310A, discussed in both GCN 43981 and 44053.
The proposed `ultra-long GRB` applies jointly to the possible common source of
GRB 260705A and GRB 260705B.

| Observed form | Circulars | Events | Strength and examples |
|---|---:|---:|---|
| `long-duration GRB` | 6 | 6 | Direct: `The long-duration GRB 260212A` ([GCN 43769](https://gcn.nasa.gov/circulars/43769)); also [GCN 44018](https://gcn.nasa.gov/circulars/44018), [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44461](https://gcn.nasa.gov/circulars/44461), and [GCN 44967](https://gcn.nasa.gov/circulars/44967). |
| lower-case `long GRB` | 6 | 6 | Direct, although one case calls the class unusual in its diagnostic context: `detection of a long GRB 260327A` ([GCN 44130](https://gcn.nasa.gov/circulars/44130)); `unusual for a long GRB` ([GCN 43981](https://gcn.nasa.gov/circulars/43981)). |
| upper-case `LONG GRB` | 8 | 8 | Seven say `likely LONG GRB`; one calls GRB 260708A `the LONG GRB` ([GCN 43765](https://gcn.nasa.gov/circulars/43765), [GCN 45295](https://gcn.nasa.gov/circulars/45295)). |
| `long burst` | 2 | 2 | Direct instrument wording: `detected a long burst, GRB 260415A` ([GCN 44311](https://gcn.nasa.gov/circulars/44311)). GCN 44130 also says `long GRB`, so the rows overlap. |
| `possible long duration Type I burst` / `possible long-duration Type I GRB` | 2 | 2 | Tentative and intentionally cross-cutting the duration and origin systems ([GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44768](https://gcn.nasa.gov/circulars/44768)). |
| `ultra-long GRB` | 1 | 1 proposed combined event | Conditional: `If these bursts are connected ... a possible identification as an ultra-long GRB` ([GCN 45105](https://gcn.nasa.gov/circulars/45105)). |

The seven `likely LONG GRB` notices are all Fermi/GBM classifications. Their
capitalization is a stable notice style, not a stronger class than lower-case
`long`.

### Short-family wording

Short-family wording occurs in 14 Circulars and applies to 12 GRBs. Three
Circulars independently call GRB 260527A short.

| Observed form | Circulars | Events | Strength and examples |
|---|---:|---:|---|
| `short-duration GRB` | 4 | 4 | Direct: `The short-duration GRB with extended emission` ([GCN 43712](https://gcn.nasa.gov/circulars/43712)); also [GCN 44286](https://gcn.nasa.gov/circulars/44286), [GCN 44459](https://gcn.nasa.gov/circulars/44459), and [GCN 44722](https://gcn.nasa.gov/circulars/44722). |
| lower-case `short GRB` | 3 | 3 | Direct, for GRB 260313A, GRB 260527A, and GRB 260602B ([GCN 43995](https://gcn.nasa.gov/circulars/43995), [GCN 44736](https://gcn.nasa.gov/circulars/44736), [GCN 45211](https://gcn.nasa.gov/circulars/45211)). |
| upper-case `SHORT GRB` | 3 | 3 | All are `likely SHORT GRB` Fermi notices ([GCN 43957](https://gcn.nasa.gov/circulars/43957), [GCN 44969](https://gcn.nasa.gov/circulars/44969), [GCN 45319](https://gcn.nasa.gov/circulars/45319)). |
| `short burst` | 4 | 4 | Includes `short faint burst`, `bright short burst`, a `possible short burst`, and an unqualified short burst ([GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44269](https://gcn.nasa.gov/circulars/44269), [GCN 44424](https://gcn.nasa.gov/circulars/44424), [GCN 44724](https://gcn.nasa.gov/circulars/44724)). |
| `short/hard` | 2 | 2 | Parenthetical title label; both bodies say `short-duration GRB` ([GCN 44286](https://gcn.nasa.gov/circulars/44286), [GCN 44722](https://gcn.nasa.gov/circulars/44722)). |

`Short`, `hard`, and `soft` can also describe a pulse or observed morphology.
They are retained as event qualifiers only when the wording attaches them to
the burst. A measured short duration alone is not normalized to `short GRB`.

### Type I, Type II, and extended-emission language

The corpus uses two partly independent GRB systems. `Long` and `short` refer
to duration families. `Type I` and `Type II` are used as merger and collapsar
regions or interpretations. The Circulars themselves show that these systems
must not be treated as exact synonyms.

| Classification or feature | Circulars | Events | What is actually claimed |
|---|---:|---:|---|
| Type I discussion | 5 | 3 GRBs | GRB 260310A, GRB 260428A, and GRB 260601B are placed in, compatible with, or discussed against Type I regions ([GCN 43981](https://gcn.nasa.gov/circulars/43981), [GCN 44053](https://gcn.nasa.gov/circulars/44053), [GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44424](https://gcn.nasa.gov/circulars/44424), [GCN 44768](https://gcn.nasa.gov/circulars/44768)). |
| `Type I (mergers) region` | 1 | 1 | At an assumed redshift, GRB 260310A `clearly lies` there, but the same sentence calls it a long GRB ([GCN 43981](https://gcn.nasa.gov/circulars/43981)). |
| `consistent with Type I GRBs` | 2 | 2 | Compatibility in the Amati diagram, not an unconditional origin claim ([GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44768](https://gcn.nasa.gov/circulars/44768)). |
| `falls into the Type I region` | 1 | 1 | Diagnostic placement for GRB 260428A ([GCN 44424](https://gcn.nasa.gov/circulars/44424)). |
| Type II long-GRB framework | 2 | 1 | GCN 43981 gives a condition for the `Type II (collapsars) region`; GCN 44053 later says the event is `well classified as type II (long) burst`. |
| Extended emission | 3 | 2 GRBs | It `appears to be present` for GRB 260207B, is asserted as `extended emission (EE)` in another Circular, and appears as `soft weak extended emission` for GRB 260428A ([GCN 43710](https://gcn.nasa.gov/circulars/43710), [GCN 43712](https://gcn.nasa.gov/circulars/43712), [GCN 44424](https://gcn.nasa.gov/circulars/44424)). |
| `GRB 060614-like` | 1 | 1 current plus 1 comparison GRB | A light-curve resemblance supporting the possible long-duration Type I interpretation of GRB 260601B ([GCN 44768](https://gcn.nasa.gov/circulars/44768)). |

Other explicit one-Circular qualifiers are `hard burst` for GRB 260428A
([GCN 44423](https://gcn.nasa.gov/circulars/44423)), `possible faint burst`
for GRB 260807A ([GCN 45355](https://gcn.nasa.gov/circulars/45355)), and
`possible detection of a burst` for GRB 260516D
([GCN 44649](https://gcn.nasa.gov/circulars/44649)). These qualify the
detection or observed burst and do not define additional physical families.

## X-ray and optical transients

### X-ray transient wording

Sixteen Circulars spell out their target as an X-ray transient. Each applies
to a different current event. One additional Circular uses `FXT` as the event
label without expanding it. The subtypes below are literal corpus forms, not
inferred duration bins.

| Observed form | Circulars | Events | Target and examples |
|---|---:|---:|---|
| `fast X-ray transient` | 11 | 11 | Main events, normally Einstein Probe detections: `a fast X-ray transient EP260213a` ([GCN 43733](https://gcn.nasa.gov/circulars/43733)); `designated EP260405a` ([GCN 44222](https://gcn.nasa.gov/circulars/44222)); also [GCN 44613](https://gcn.nasa.gov/circulars/44613), [GCN 45035](https://gcn.nasa.gov/circulars/45035), and [GCN 45202](https://gcn.nasa.gov/circulars/45202). |
| `long-lived X-ray transient` | 1 | 1 | EP260324a, which triggered several times over a day ([GCN 44120](https://gcn.nasa.gov/circulars/44120)). |
| unqualified `X-ray transient` or `X-ray transient source` | 4 | 4 | EP260316a and EP260618a, plus MAXI sources associated with GRB 260401A and GRB 260510C ([GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44176](https://gcn.nasa.gov/circulars/44176), [GCN 44526](https://gcn.nasa.gov/circulars/44526), [GCN 44978](https://gcn.nasa.gov/circulars/44978)). |
| `Einstein Probe transient` | 1 | 1 | A generic description of EP260530a, without a physical subtype ([GCN 44782](https://gcn.nasa.gov/circulars/44782)). |
| `Einstein Probe sub-threshold event` | 1 | 1 | Detection-status description of EP260518a ([GCN 44695](https://gcn.nasa.gov/circulars/44695)). |
| event-label `FXT` | 1 | 1 | `the FXT EP260602a`; the same Circular refers to `FXTs discovered` by Einstein Probe, but never expands the abbreviation ([GCN 44772](https://gcn.nasa.gov/circulars/44772)). This is kept separate from the 11 fully written `fast X-ray transient` cases. |

GCN 44222 also calls the onset an `X-ray flare`. That describes the observed
emission of the already classified fast X-ray transient; it does not say that
the event is a stellar flare. Similarly, the `flaring phase` in the title of
GCN 44328 describes optical variability and is not a stellar classification.

### Optical transients and LFBOTs

The generic phrase `optical transient` occurs in six Circulars and applies to
six objects. It is a broad observational description, not a physical origin:
AT2026fgk, the EP260329b counterpart, AT2026ndp, GOTO26fez/AT 2026nuz,
AT2026nik, and AT 2026wki. Representative uses are
`A new optical transient` ([GCN 44737](https://gcn.nasa.gov/circulars/44737))
and `the optical transient AT 2026wki`
([GCN 45285](https://gcn.nasa.gov/circulars/45285)).

Luminous fast blue optical transient language occurs in two Circulars:

| Observed form | Circulars | Current objects | Strength and role |
|---|---:|---:|---|
| `LFBOT candidate` | 1 | 1 | AT2026dbl was `identified as a LFBOT candidate` by a cited Einstein Probe notice ([GCN 43796](https://gcn.nasa.gov/circulars/43796)). |
| `luminous fast blue optical transient (LFBOT)` | 1 | 1 | The authors say the spectrum and X-ray counterpart `support the classification` of AT2026nik ([GCN 44749](https://gcn.nasa.gov/circulars/44749)). |
| `prototypical LFBOT` / `AT2018cow and other LFBOTs` | 2 | 1 named comparison object | AT2018cow is a comparison, not another current target ([GCN 43796](https://gcn.nasa.gov/circulars/43796), [GCN 44749](https://gcn.nasa.gov/circulars/44749)). |

## Stellar, solar, magnetar, and SGR events

### Stellar and solar flares

| Observed class | Circulars | Events or objects | Strength and target |
|---|---:|---:|---|
| `stellar flare` | 4 | 4 possible flare events | Three EP-WXT triggers receive this class; a fourth optical transient retains it as an unexcluded alternative. |
| `likely a flaring star` / `likely a stellar flare` | 1 | 1 | The main EP-WXT trigger is associated with RX J0920.0+3052 ([GCN 43777](https://gcn.nasa.gov/circulars/43777)). |
| `confirmation of a stellar flare` / `confirms ... associated with a stellar flare` | 1 | 1 | The main trigger and the suggested flare star LP 435-538 ([GCN 43857](https://gcn.nasa.gov/circulars/43857)). |
| `confirming ... as due to a stellar flare` | 1 | 1 | The main trigger and the star 1RXS J073101.9+460030 ([GCN 44056](https://gcn.nasa.gov/circulars/44056)). |
| `cannot exclude ... a stellar flare or a CV` | 1 | 1 | Competing Galactic possibilities for GOTO26fez/AT 2026nuz, a tentative GRB counterpart ([GCN 44737](https://gcn.nasa.gov/circulars/44737)). |
| `solar flare` | 1 | 1 | Replacement class for the retracted GRB 260312A claim ([GCN 43966](https://gcn.nasa.gov/circulars/43966)). |

`CV` is not expanded in the Circular. It is therefore retained exactly as a
possible class rather than silently rewritten as *cataclysmic variable*.

### Magnetar and SGR-related bursts

| Observed class or relationship | Circulars | Events | Strength and target |
|---|---:|---:|---|
| `possible magnetar X-ray burst` | 1 | 1 | Main event GRB 260407B; the body says its soft spectrum and short duration `suggest a magnetar X-ray burst` ([GCN 44269](https://gcn.nasa.gov/circulars/44269)). |
| `possible magnetar burst` | 1 | 1 | Main event GRB 260802A; the burst is suggested to be associated with the named magnetar EP J223759.5+531421 ([GCN 45270](https://gcn.nasa.gov/circulars/45270)). |
| burst `likely originated from SGR 1E1841-045` | 1 | 1 unnamed burst | A likely source association based on position, time history, and softness ([GCN 44448](https://gcn.nasa.gov/circulars/44448)). |
| `magnetar EP J223759.5+531421` | 1 | 1 persistent source | Classification of the known source, not a second name for GRB 260802A ([GCN 45270](https://gcn.nasa.gov/circulars/45270)). |
| `known SGRs` / `SGR 1E1841-045` | 1 | 1 persistent source | Source-family wording, distinct from the individual unnamed burst ([GCN 44448](https://gcn.nasa.gov/circulars/44448)). |

The GRB and magnetar interpretations are preserved together. Neither
magnetar Circular retracts the GRB designation.

## Supernovae

Four Circulars contain genuine supernova classification discussion after
excluding survey and program names. They concern three current targets and two
named historical comparison supernovae.

| Observed class or wording | Circulars | Objects | Strength and target |
|---|---:|---:|---|
| broad `SN` / `supernova` | 4 | 3 current, 2 historical | SN 2026kid, a possible SN associated with GRB 260310A, and SN 2026stf; SN1998bw and SN2006aj are comparisons ([GCN 44096](https://gcn.nasa.gov/circulars/44096), [GCN 44438](https://gcn.nasa.gov/circulars/44438), [GCN 45283](https://gcn.nasa.gov/circulars/45283), [GCN 45295](https://gcn.nasa.gov/circulars/45295)). |
| `Type II SN` | 1 | 1 | Direct classification of SN 2026kid ([GCN 44438](https://gcn.nasa.gov/circulars/44438)). |
| `possible emerging supernova` | 1 | 1 | Earlier, cited interpretation of AT 2026stf reported while introducing the target ([GCN 45283](https://gcn.nasa.gov/circulars/45283)). |
| `broad-lined type Ic (Ic-BL) supernova` | 1 | 1 | Clear features are said to be consistent with this class; the title calls it confirmation ([GCN 45283](https://gcn.nasa.gov/circulars/45283)). |
| `type Ic-BL SN` / `SN Ic-BL phase` | 1 | 1 | Subsequent wording for SN 2026stf ([GCN 45295](https://gcn.nasa.gov/circulars/45295)). |
| associated SN `likely ... significantly dimmer than` SN1998bw | 1 | 1 hypothetical current SN | A conditional property, not a detection. A fainter SN like SN2006aj is `not yet ruled out` ([GCN 44096](https://gcn.nasa.gov/circulars/44096)). |

GCN 44096 also says there is `no SN-like rebrightening yet`. That is evidence
against a visible SN component at that epoch, not a negative supernova
classification. `Superluminous Supernovae surveys` in GCNs 43750 and 44383 is
a program name and is excluded.

## High-energy neutrino events

Seven named IceCube events occur in ten Circulars: six track alerts and one
cascade alert. Five initial alert Circulars explicitly classify their event as
a high-energy neutrino candidate and a track-like event.

| Observed form | Circulars | Events | Strength and target |
|---|---:|---:|---|
| `high-energy neutrino candidate track-like event` | 5 | 5 | Main alert class in the subjects of [GCN 43768](https://gcn.nasa.gov/circulars/43768), [GCN 44017](https://gcn.nasa.gov/circulars/44017), [GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45018](https://gcn.nasa.gov/circulars/45018), and [GCN 45294](https://gcn.nasa.gov/circulars/45294). |
| `moderate probability of being of astrophysical origin` | 4 | 4 | Four Bronze track alerts. The text also states a 30% average purity for Bronze alerts where that detail is given. |
| `high probability of being of astrophysical origin` / `strong candidate for an astrophysical neutrino event` | 1 | 1 | The Gold alert IceCube-260610A ([GCN 44899](https://gcn.nasa.gov/circulars/44899)). |
| `high-energy ... neutrino event` | 2 | 2 previously announced events | Fermi follow-ups use the shorter, non-`candidate` form for IceCube-260610A and IceCube-260622A ([GCN 45002](https://gcn.nasa.gov/circulars/45002), [GCN 45058](https://gcn.nasa.gov/circulars/45058)). |
| `additional track-like muon neutrino events` | 3 | 3 searches around alerts | Search target, not a new positive classification; no additional events are found ([GCN 45142](https://gcn.nasa.gov/circulars/45142), [GCN 45282](https://gcn.nasa.gov/circulars/45282), [GCN 45337](https://gcn.nasa.gov/circulars/45337)). |
| `IceCube-Cascade 260801A` | 1 | 1 | The topology is carried by the event designation; the development Circular is a follow-up search rather than the initial classification ([GCN 45282](https://gcn.nasa.gov/circulars/45282)). |

Atmospheric background rates and alert-stream purity quantify the chance that
a track is astrophysical. They do not create a second class called an
`atmospheric event` for any individual alert in this split.

## Non-astrophysical, particle, and spurious events

The corpus contains explicit negative and replacement classifications. These
are not discarded just because a prior label was wrong.

| Observed class or outcome | Circulars | Targets | Final status |
|---|---:|---:|---|
| `distant particles` / `Distant Particles` | 2 | 2 triggers | Final likely cause for GRB 260216A in GCN 43766; an initial flight-software class rejected in favor of GRB for GRB 260805A in GCN 45286. |
| `particle event` | 1 | 1 trigger | Likely final cause for Fermi trigger 795918973/260323025 ([GCN 44090](https://gcn.nasa.gov/circulars/44090)). |
| `likely accidental` | 1 | 1 trigger | Final description of Fermi trigger 795185313/260314534 ([GCN 44007](https://gcn.nasa.gov/circulars/44007)). The Circular does not specify an instrumental mechanism. |
| `likely spurious` | 1 | 1 candidate source | Retraction of the proposed optical counterpart to GRB 260705A ([GCN 45189](https://gcn.nasa.gov/circulars/45189)). |
| `solar flare` | 1 | 1 trigger | Final astrophysical replacement for a claimed GRB ([GCN 43966](https://gcn.nasa.gov/circulars/43966)). |

The words `instrumental`, `artifact`, and `artefact` do not occur as event
classifications in the development split. It would therefore be inaccurate to
rename `likely accidental` or `likely spurious` as an instrumental event.

## Counterparts and afterglows

### Counterpart is an association role

`Counterpart` says how one detection relates to another; by itself it is not a
physical event class. It nevertheless matters because a physical class can
apply to the counterpart rather than the main event.

| Association wording | Circulars | Interpretation |
|---|---:|---|
| any scientific use of `counterpart` | 50 | Covers detected, cited, rejected, and candidate counterparts. Counts are not a claim that all 50 associations are secure. Four occurrences inside GECAM's expanded mission name are excluded. |
| `optical counterpart` | 42 | The dominant role phrase; examples include EP260214b ([GCN 43750](https://gcn.nasa.gov/circulars/43750)) and GRB 260708A ([GCN 45123](https://gcn.nasa.gov/circulars/45123)). |
| `counterpart candidate` or `candidate ... counterpart` | 5 | Explicit uncertainty for sources related to EP260316a, EP260329b, GRB 260510C, EP260530a, and GRB 260705A ([GCN 44037](https://gcn.nasa.gov/circulars/44037), [GCN 44530](https://gcn.nasa.gov/circulars/44530), [GCN 45105](https://gcn.nasa.gov/circulars/45105)). |
| `likely ... counterpart` | 4 | Three Circulars concern AT2026fgk/GRB 260310A; one concerns EP260723a ([GCN 43994](https://gcn.nasa.gov/circulars/43994), [GCN 44022](https://gcn.nasa.gov/circulars/44022), [GCN 44104](https://gcn.nasa.gov/circulars/44104), [GCN 45202](https://gcn.nasa.gov/circulars/45202)). |
| `possible counterpart` | 1 | AT 2026fgk relative to GRB 260310A ([GCN 43980](https://gcn.nasa.gov/circulars/43980)). |
| `tentative counterpart` | 1 | CRATES J1133+0058 relative to a Fermi gamma-ray source, not to the IceCube event ([GCN 45058](https://gcn.nasa.gov/circulars/45058)). |
| retracted, `likely spurious` counterpart | 1 | The GRB 260705A optical source ([GCN 45189](https://gcn.nasa.gov/circulars/45189)). |

The plain phrase `optical candidate`, as in GCN 44781, marks a candidate
detection but does not classify it as an afterglow or other physical source.
GCN 44037 goes further and says the authors `cannot fully conclude whether or
not this source is a transient`.

### Afterglow is a physical interpretation

`Afterglow` occurs in 15 Circulars. Fourteen classify or cite an observed
source; one discusses a predicted soft X-ray afterglow. The observed claims
apply to ten distinct current counterpart sources.

| Observed form | Circulars | Meaning |
|---|---:|---|
| any `afterglow` wording | 15 | Includes observed, tentative, cited, and predicted cases. |
| `optical afterglow` | 8 | Includes direct detections and one tentative candidate ([GCN 43884](https://gcn.nasa.gov/circulars/43884), [GCN 44067](https://gcn.nasa.gov/circulars/44067), [GCN 44565](https://gcn.nasa.gov/circulars/44565), [GCN 45149](https://gcn.nasa.gov/circulars/45149), [GCN 45340](https://gcn.nasa.gov/circulars/45340)). |
| `tentative optical afterglow candidate` | 1 | GOTO26fez/AT 2026nuz; the body preserves Galactic flare and CV alternatives ([GCN 44737](https://gcn.nasa.gov/circulars/44737)). |
| observed or proposed `X-ray afterglow` | 2 | `likely X-ray afterglow` for AT2026fgk and `may be the X-ray afterglow` for EP260618a ([GCN 43994](https://gcn.nasa.gov/circulars/43994), [GCN 44978](https://gcn.nasa.gov/circulars/44978)). |
| `predicted soft X-ray afterglow` | 1 | A model prediction for GRB 260428A, not a detected counterpart ([GCN 44424](https://gcn.nasa.gov/circulars/44424)). |
| `fading afterglow` | 1 | The early component associated with GRB 260708A/SN 2026stf ([GCN 45295](https://gcn.nasa.gov/circulars/45295)). |

Other unqualified uses include `we detected the afterglow` and `the afterglow
is detected`. They are direct classifications of the counterpart, not
duration or morphology evidence.

## Hosts, field sources, and source activity

### Host and galaxy language

`Host` or `host galaxy` occurs in nine Circulars. Much of this is a role, not
a new galaxy classification. Three Circulars explicitly retain a candidate or
possible host: GCN 44530 says a faint galaxy `may be the host`, GCN 45202 says
a Legacy Survey source `could be the host galaxy`, and GCN 45283 refers to a
`candidate host galaxy`.

One Circular gives a direct catalog and author classification:

> `classified as a ‘high-confidence galaxy’ ... therefore we conclude the
> source is a galaxy`

This applies to WISEA J035312.50-313908.7, the catalogued source containing the
candidate optical counterpart to GRB 260705A
([GCN 45105](https://gcn.nasa.gov/circulars/45105)). It is a host or embedded
source classification, not a classification of the GRB.

Two Circulars discuss nuclear positions and reject an AGN interpretation:

| Wording | Circulars | Target |
|---|---:|---|
| `may be nuclear`; host has no obvious evidence of being an AGN | 1 | AT2026hir and its proposed host ([GCN 44120](https://gcn.nasa.gov/circulars/44120)). |
| `consistent with a nuclear origin`; `We disfavor this counterpart as an AGN` | 1 | The later-retracted GRB 260705A optical candidate ([GCN 45105](https://gcn.nasa.gov/circulars/45105)). |

There is no positive AGN classification or AGN outburst in the development
split. Nuclear position is not treated as synonymous with AGN activity.

### Unrelated or previously known sources

| Class or state | Circulars | Objects | Role and wording |
|---|---:|---:|---|
| catalogued gamma-ray source | 4 | 4 | Field sources in IceCube regions, not neutrino counterparts ([GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45002](https://gcn.nasa.gov/circulars/45002), [GCN 45058](https://gcn.nasa.gov/circulars/45058), [GCN 45294](https://gcn.nasa.gov/circulars/45294)). |
| `PSR` source association | 2 | 2 | The same two 4FGL sources are paired with PSR J2034+3632 and PSR J2030+3641 ([GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45002](https://gcn.nasa.gov/circulars/45002)). |
| `flat-spectrum radio source` | 1 | 1 | CRATES J1133+0058, a tentative counterpart to FL16Y 1134.2+0051 rather than to IceCube-260622A ([GCN 45058](https://gcn.nasa.gov/circulars/45058)). |
| `not in high state` | 1 | 1 | Activity-state conclusion for 4FGL J2030.0+3641 ([GCN 45002](https://gcn.nasa.gov/circulars/45002)). This is not an event class. |
| `Galactic M-dwarf` | 1 | 1 | A point-like Legacy Survey field source observed on the same slit as AT2026ndp ([GCN 44695](https://gcn.nasa.gov/circulars/44695)). It is not the transient. |
| `High Proper Motion Star` / `star` | 2 | 2 | LP 435-538 and 1RXS J073101.9+460030, the sources associated with confirmed stellar flares ([GCN 43857](https://gcn.nasa.gov/circulars/43857), [GCN 44056](https://gcn.nasa.gov/circulars/44056)). |

## Comparisons and borderline cases

The following classes occur only as comparisons, unresolved alternatives, or
method references. They must not be promoted to final classes of the main
event.

| Class | Circulars | Objects | What the text says |
|---|---:|---:|---|
| jetted TDE | 1 | 3 historical examples | The duration and nuclear location of the possible combined GRB 260705A/B event are `reminiscent of jetted TDEs`; Swift J1644+57, Swift J2058+05, and Swift J1112-82 are examples ([GCN 45105](https://gcn.nasa.gov/circulars/45105)). The current event is not classified as a TDE. |
| CV | 1 | 1 current candidate | An unexcluded Galactic alternative for GOTO26fez/AT 2026nuz ([GCN 44737](https://gcn.nasa.gov/circulars/44737)). |
| FRB | 1 | 1 historical event | FRB 20240114A is mentioned only as the earlier application of an analysis method ([GCN 44408](https://gcn.nasa.gov/circulars/44408)). |
| LFBOT | 2 | 1 historical example | AT2018cow is the prototype or comparison object for two current LFBOT discussions ([GCN 43796](https://gcn.nasa.gov/circulars/43796), [GCN 44749](https://gcn.nasa.gov/circulars/44749)). |
| supernova | 1 | 2 historical examples | SN1998bw and SN2006aj bound possible supernova brightness for GRB 260310A ([GCN 44096](https://gcn.nasa.gov/circulars/44096)). |
| older GRB | 2 | 5 historical GRBs | GRB 060614 supplies a light-curve analogy; GRB 030329, GRB 080319B, GRB 130427A, and GRB 221009A supply brightness comparisons. GRB 221009A appears twice in one Circular ([GCN 44096](https://gcn.nasa.gov/circulars/44096), [GCN 44768](https://gcn.nasa.gov/circulars/44768)). |

No nova is classified in the development split. `MAXI/GSC nova alert system`
in GCNs 44176 and 44526 is a pipeline name; both detected objects are called
X-ray transient sources. Likewise, `Kilonova-Catcher` in GCN 44402 is a
program name, not a kilonova claim. The expanded names of GOTO and GECAM
contain `Gravitational-wave`, but no gravitational-wave event is classified.

Several other borderline expressions are deliberately excluded from the
physical class counts:

- GCN 44782 reports narrow hydrogen and helium emission from AT 2026nwl but
  does not turn those features into a stellar-flare or other class statement.
- GCN 44037 cannot establish whether its faint source is a transient. This is
  an explicit unresolved detection status, not a class.
- GCN 45148 says it is unclear whether a weak FXT source is associated with
  EP260711a. Association uncertainty is not a source class.
- Absorption systems, emission lines, redshifts, colors, duration, hardness,
  morphology, and nuclear offsets remain evidence unless the Circular
  explicitly draws a classification conclusion.
- `Band` in `GRB (Band) model` is a spectral model, not an event class.

## Conflicts, retractions, and changes over time

### GRB 260216A: likely long GRB to particles

1. [GCN 43765](https://gcn.nasa.gov/circulars/43765) reports a `likely LONG
   GRB` and assigns the name GRB 260216A.
2. [GCN 43766](https://gcn.nasa.gov/circulars/43766) says the trigger was
   `tentatively classified as a GRB`, is `in fact not due to a GRB`, and is
   `likely due to distant particles`.

The particle conclusion supersedes the long-GRB notice; both claims remain in
the corpus record.

### GRB 260312A: claimed GRB to solar flare

[GCN 43966](https://gcn.nasa.gov/circulars/43966) retracts GCN 43965, which is
outside the development split. It preserves the earlier `claimed GRB
260312A`, then concludes that the event is `due to a solar flare`. The
retracted GRB name remains observed vocabulary but is not the final class.

### Two unnamed Fermi triggers: tentative GRB to non-GRB

- [GCN 44007](https://gcn.nasa.gov/circulars/44007): tentative GRB, then `not
  due to a GRB` and `likely accidental`.
- [GCN 44090](https://gcn.nasa.gov/circulars/44090): tentative GRB, then `not
  due to a GRB` and `likely due to particle event`.

Neither trigger receives a GRB designation in the development corpus.

### GRB 260805A: particles to GRB

[GCN 45286](https://gcn.nasa.gov/circulars/45286) records the reverse change:
the flight software initially used `Distant Particles`, but the team says the
trigger `is in fact a GRB` and reports a `likely LONG GRB`.

### GRB 260310A: Type I diagnostic tension, Type II conclusion

1. [GCN 43981](https://gcn.nasa.gov/circulars/43981) says that at redshift
   0.153 the event clearly lies in the `Type I (mergers) region` of the Amati
   plot, unusual for a long GRB. Reaching the Type II collapsar region would
   require a larger redshift and rejection of the nearby-galaxy association.
2. [GCN 44053](https://gcn.nasa.gov/circulars/44053) says the event lies within
   the two-sigma regions for both Type I and Type II in that diagram, but is
   `well classified as type II (long) burst` in a second diagram.

This is competing diagnostic evidence followed by an explicit Type II claim,
not a clean retraction.

### GRB 260428A: long Type I and short with extended emission

- [GCN 44423](https://gcn.nasa.gov/circulars/44423) calls it a `possible long
  duration Type I burst` and says it is consistent with Type I GRBs.
- [GCN 44424](https://gcn.nasa.gov/circulars/44424) calls the same event a
  `possible short burst with extended emission` and places it in the Type I
  region.

The Type I interpretation is shared; the duration wording differs and both
forms are retained.

### GRB 260601B: deliberately mixed duration and origin labels

[GCN 44768](https://gcn.nasa.gov/circulars/44768) calls the event a `possible
long-duration Type I GRB`, supported by a GRB 060614-like light curve, hard
spectrum, and Amati placement. The report does not rewrite this as either a
normal long or normal short GRB.

### GRB 260705A/B: proposed class and retracted counterpart

1. [GCN 45105](https://gcn.nasa.gov/circulars/45105) proposes that the two
   bursts could be one ultra-long GRB, notes resemblance to jetted TDEs, and
   reports a nuclear candidate optical counterpart while disfavoring AGN.
2. [GCN 45189](https://gcn.nasa.gov/circulars/45189) retracts the optical
   candidate as `likely spurious`.

The retraction applies to the optical source. The later Circular does not
explicitly retract or confirm the ultra-long GRB or TDE comparison.

### GRB 260708A / SN 2026stf: tentative SN to Ic-BL

[GCN 45283](https://gcn.nasa.gov/circulars/45283) cites a prior `possible
emerging supernova`, then reports clear features consistent with a
broad-lined Type Ic supernova and calls the result a confirmation.
[GCN 45295](https://gcn.nasa.gov/circulars/45295) uses `type Ic-BL SN` and says
it `appears associated with` the long GRB. The class becomes firmer while the
physical GRB association retains explicit caution.

## Compact reference

| Family | Circulars | Distinct targets | Observed forms and status |
|---|---:|---:|---|
| Broad GRB designation | 107 | 76 named GRBs, plus 1 malformed expression | `GRB`; expanded `gamma-ray burst`; claimed, tentative, rejected, and restored GRB labels |
| Long GRB family | 24 | 23 current targets | `long-duration GRB`; `long GRB`; `LONG GRB`; `long burst`; possible long-duration Type I; ultra-long |
| Short GRB family | 14 | 12 GRBs | `short-duration GRB`; `short GRB`; `SHORT GRB`; `short burst`; `short/hard` |
| Type I GRB discussion | 5 | 3 GRBs | merger region, Type I region, consistent with Type I, possible long-duration Type I |
| Type II long-GRB discussion | 2 | 1 GRB | conditional collapsar region; well classified Type II (long) |
| Extended emission | 3 | 2 GRBs | appears present; `extended emission (EE)`; soft weak extended emission |
| X-ray transient | 17 | 17 events | 16 written as fast, long-lived, or unqualified X-ray transient; 1 abbreviated event-label `FXT` |
| Generic optical transient | 6 | 6 objects | `optical transient`; no implied physical origin |
| LFBOT | 2 | 2 current objects, 1 comparison | candidate; supported luminous fast blue optical transient; prototypical comparison |
| Afterglow | 15 | 10 observed sources, plus 1 prediction | optical, X-ray, likely, may be, tentative candidate, fading, predicted |
| Stellar flare | 4 | 4 possible flare events | likely flaring star; likely or confirmed stellar flare; unexcluded alternative |
| Solar flare | 1 | 1 event | final replacement for a claimed GRB |
| Magnetar or SGR-related burst | 3 | 3 bursts | possible magnetar X-ray burst; possible magnetar burst; likely SGR origin |
| Supernova | 4 | 3 current objects, 2 comparisons | Type II; possible emerging; broad-lined Type Ic/Ic-BL; conditional faint SN |
| Particle classification | 3 | 3 triggers | distant particles; particle event; one particle label later rejected as GRB |
| Accidental or spurious | 2 | 2 detections | likely accidental trigger; likely spurious optical candidate |
| IceCube neutrino family | 10 | 7 events | high-energy neutrino candidate; track-like; astrophysical probability; cascade |
| Galaxy/host interpretation | 9 host mentions | several objects | high-confidence galaxy; concluded galaxy; likely, candidate, or possible host |
| AGN interpretation | 2 | 2 objects | no obvious evidence; disfavored; no positive AGN class |
| Jetted TDE | 1 | 3 historical examples | resemblance only; not assigned to the current event |
| CV | 1 | 1 current candidate | unexcluded Galactic alternative |
| FRB | 1 | 1 historical event | method reference only |
| Field-source classes | 7 | 10 objects | gamma-ray sources, PSR associations, flat-spectrum radio source, M-dwarf, stars |

Counts overlap and must not be summed. The `Distinct targets` column separates
current event targets from known comparison objects where that distinction is
useful and reliable.

## Coverage check

- All 170 `is_devel: true` manifest entries joined to exactly one raw Circular:
  137 randomized records and 33 curated records.
- Every subject and complete body was reviewed. Titles, prose, tables, cited
  classifications, negation, and retraction language were included.
- The broad GRB designation audit covers 107 Circulars. Every one of the other
  63 Circulars was checked independently rather than assumed to be an EP,
  IceCube, AT, or other class from its manifest label.
- Circulars that only add an EP name, photometry, a generic counterpart role,
  or evidence without a physical conclusion were not forced into a class.
  Important boundary cases such as the unclassified spectrum in GCN 44782,
  the unresolved transient status in GCN 44037, the event-label `FXT` in GCN
  44772, and the unclear association in GCN 45148 are documented explicitly.
- Every occurrence of classification verbs, class nouns, confidence words,
  negation, comparison language, and retraction language was checked against
  its surrounding statement. Non-class uses such as a matching position,
  likely redshift, spectral model, survey name, or alert-system name are
  explicitly excluded or covered by the stated rules.
- Every explicit event or source classification found in the development
  split is represented in a family table, the conflict chronology, or the
  comparison and borderline section. No classification statement remains
  unassigned.
