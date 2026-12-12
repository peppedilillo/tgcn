# Getting started

This page introduces typed circulars and shows how to get started with tgcn.
To save you from paying for model calls, we will use our
[REST API](https://tgcn.eu/redoc).

Before starting, make sure that tgcn is [installed](install.md).

## Downloading a NASA GCN Circular

Download circular 44104 from the NASA GCN Circular archive:

```python
import tgcn

circular = tgcn.Circular.from_web(44104)
```

Now we have a [`Circular`](circulars.md) object. Take a look at its subject and body:

```python
import tgcn

circular = tgcn.Circular.from_web(44104)
print(f"{circular.subject}\n\n{circular.body}")
```

It prints:

```txt
GRB 260310A: LBT optical observations

Niccolo’ Passaleva, Yu-Han Yang, Narges Shahamt, Eleonora Troja (U Rome) report 
on behalf of the ERC BHianca team:

Following the detection of GRB 260310A by Fermi/GBM and AstroSat CZTI (Fermi 
GBM team, GCN 43951,43975; AstroSat CZTI collaboration, GCN 43958), we observed 
the likely counterpart AT2026fgk (discovered by GOTO; O’Neill et al. 2026, TNS 
Discovery Report 294132) in r and z filters with the Large Binocular Camera 
(LBC) mounted on the Large Binocular Telescope (LBT). Observations started at 
2026-03-18T09:25:06 (~ 8.2 d after the GBM trigger) with an average airmass of 
1.3. 

We detect the source with a preliminary magnitude of r~18.7 AB mag, calibrated 
using nearby stars from the Legacy Survey DR10 (Dey et al. 2019) catalogue, 
uncorrected for Galactic extinction. 

Our measurement is consistent with those at the same observing time reported by 
Perley et al. (GCN 44096), Volnova et al. (GCN 44060).

We acknowledge excellent support from the LBTO and LBT-INAF staff.
```

## What is a typed circular?

Using our REST API, download the data we parsed for circular 44104 and load it into
a `TypedCircular` object:

```python
from urllib.request import urlopen
from tgcn import TypedCircular


def download_tcircular(circular_id):
    with urlopen(f"https://tgcn.eu/v1/circulars/{circular_id}") as response:
        return TypedCircular.from_json(response.read())


tcircular = download_tcircular(44104)
print(tcircular)
```

It should print this:

```python
TypedCircular(
    claims=(
        Claim[Quantity](
            subject=Subject(
                id='s.grb',
                aliases=('GRB 260310A',),
                citations=(43951, 43975, 43958)
            ),
            propositions=(
                Proposition(
                    statement=Classification(kind='class', name=SciClass.GRB),
                    qualifier=Qualifier.ASSERTED
                ),
            ),
            quantities=()
        ),
        Claim[Quantity](
            subject=Subject(
                id='s.optical_candidate',
                aliases=('AT2026fgk',),
                citations=(44096, 44060)
            ),
            propositions=(
                Proposition(
                    statement=Relation(
                        kind=RelationKind.COUNTERPART,
                        to='s.grb'
                    ),
                    qualifier=Qualifier.UNCERTAIN
                ),
            ),
            quantities=(
                Magnitude(
                    value=Decimal('18.7'),
                    unit=UnitDimensionless.MAGNITUDE,
                    band='r',
                    system='ab',
                    time=TimePoint(
                        year=2026,
                        month=3,
                        day=18,
                        hour=9,
                        minute=25,
                        second=Decimal('6')
                    ),
                    time_role='start',
                    instruments=(Instrument.TELESCOPE_LBT,),
                    references=((482, 589), (592, 783))
                ),
            )
        )
    )
)
```

That's your first typed circular! Let's break down what's inside.

`TypedCircular` wraps a list of [`Claim`](claims.md) objects. Each claim is
about one astrophysical [subject](claims.md#tgcn.claims.Subject) discussed in
the circular. In this typed circular, we find a
subject for a gamma-ray burst, and another for its optical counterpart.
Every subject is linked to collections of aliases and citations. Aliases are
the names the authors use for that subject, copied verbatim.
Circular authors often refer to a subject discussed in earlier circulars by 
citing those circulars' IDs; these are collected under the `citations` field.

Subjects have unique IDs, which are used to put subjects in
[relation](proposition.md#tgcn.claims.Relation) with each other. In this
circular for example, we see that the subject with ID `s.optical_candidate`
is called a [counterpart](proposition.md#tgcn.claims.RelationKind) to the
subject with ID `s.grb`. Relations are one kind of qualitative statement we 
capture from what the authors write.
[Classifications](proposition.md#tgcn.claims.Classification) are another. 
Statements are wrapped in [proposition](proposition.md) objects, together with
a confidence [qualifier](proposition.md#tgcn.claims.Qualifier). Look back at 
the output: the GRB classification is qualified as asserted, while the 
counterpart relation is qualified as uncertain, since the authors wrote "...we 
observed the _likely_ counterpart AT2026fgk".

The most important information reported by a claim is a list of measurements
or, as we call them, [quantities](quantities.md). There are quantity types for
localizations, detection times, magnitudes, fluxes, redshifts and more. Each
comes with context: the magnitude above, for example, also records its band,
photometric system, time and observing instrument. Quantities follow a clearly
defined schema, so your code always knows exactly what to expect from one. They
also carry references, character spans in the circular body where the numbers 
come from. Try printing the text behind the magnitude's references:

```python
from urllib.request import urlopen
from tgcn import Circular, TypedCircular


def download_tcircular(circular_id):
    with urlopen(f"https://tgcn.eu/v1/circulars/{circular_id}") as response:
        return TypedCircular.from_json(response.read())


circular = Circular.from_web(44104)
tcircular = download_tcircular(44104)

m, *_ = tcircular.view().magnitudes
for start, end in m.references:
    print(f"* ref {start}-{end}: {circular.body[start:end]}\n")
```

It prints:

```txt
* ref 482-589: Observations started at 2026-03-18T09:25:06 (~ 8.2 d after the GBM trigger) with an average airmass of 1.3.

* ref 592-783: We detect the source with a preliminary magnitude of r~18.7 AB mag, calibrated using nearby stars from the Legacy Survey DR10 (Dey et al. 2019) catalogue, uncorrected for Galactic extinction.
```

## Parsing a circular yourself

In the examples above, we downloaded typed circulars from our API. You can
parse a circular from scratch yourself (after all, that is the whole point of
tgcn), but keep in mind that it requires a few paid model calls. If that is ok
with you, take a look at our [parsing guide](parsing.md).

## Exploring typed circulars

In our last example you may have noticed we used the `view()` method of
`TypedCircular`. This method allows you to [explore](typed-circulars.md) a
typed circular's content with a readable and fluent syntax. This snippet checks
whether any magnitude was reported for a counterpart of a GRB:

```python
from urllib.request import urlopen
from tgcn import TypedCircular, SciClass


def download_tcircular(circular_id):
    with urlopen(f"https://tgcn.eu/v1/circulars/{circular_id}") as response:
        return TypedCircular.from_json(response.read())


tcircular = download_tcircular(44104)

print(
    any(
        tcircular.view()
        .classified(SciClass.GRB)
        .counterparts()
        .magnitudes
    )
)
# True
```

Now it's time to have some fun: head to our [examples](examples.md) collection!
