# Examples

!!! warning
    Both tgcn and tgcn-web (our REST/SSE API) are currently in beta. Among other 
    things, this means we are reprocessing data far more frequently than we 
    would like, which gets expensive. Because of that, and because this 
    sideshow is run by one broke researcher, typed circulars available from the 
    API are currently restricted to a subset of the NASA GCN Circular archive 
    and computed with less capable models. As the project matures (and we find 
    proper funding), we will release and maintain more and better data. Stay 
    tuned and tread lightly!

In the following examples, we will use what we learned in our 
["Getting started"](getting-started.md) guide to answer a few questions about a 
sample of 1000 typed circulars drawn from our API.

## Best Score

Telescopes around the world race to identify counterparts to gamma-ray 
bursts. In our sample, which facility was first most often?

This snippet downloads 1000 typed circulars and groups them by event. For 
each event, it finds the first circular localizing a GRB counterpart, and 
counts the instruments behind that localization:

```python
import json
from collections import Counter
from urllib.request import urlopen

from tgcn import SciClass, TypedCircular


def download_tcirculars(before, limit):
    url = f"https://tgcn.eu/v1/circulars?before={before}&limit={limit}"
    with urlopen(url) as response:
        return [TypedCircular(**item) for item in json.load(response)]


def counterpart_localizations(circular):
    return circular.view().classified(SciClass.GRB).counterparts().localizations


tcirculars = download_tcirculars(before=46433, limit=1000)

first_reporters = {}
for circular in reversed(tcirculars):  # The API returns newest first.
    event = circular.info.eventId
    if not event or event in first_reporters:
        continue

    locs = counterpart_localizations(circular)
    if locs:
        first_reporters[event] = {inst for loc in locs for inst in loc.instruments}

counts = Counter()
for instruments in first_reporters.values():
    counts.update(instruments)

for instrument, count in counts.most_common(3):
    print(count, instrument)
```

It prints:

```text
5 TELESCOPE_COLIBRI
3 TELESCOPE_GOTO
2 TELESCOPE_NOT
```

And the counterpart hunter award goes to… 
[COLIBRI](https://www.researchgate.net/publication/363019004_COLIBRI_a_wide-field_13_m_robotic_telescope_dedicated_to_the_transient_sky), congratulations!

Please don't take this result too seriously. MASTER, another excellent 
robotic telescope, often does not report the coordinates of the counterparts 
it discovers but rather links to an external page. We don't follow these
links, so we can't parse a localization from its circulars. Some other
instruments (DECam, PRIME, Xinglong 2.16m, SYSU 80cm, and LCO-CTIO 1m) are not
yet in our curated list of supported instruments, so their localizations carry
no instrument tag.

## Fifteen seconds of fame

Typed circulars carry little of their original circular's content. For many
applications like checking references or submission times, you will need the
original circular from the NASA archive.

In this example we will download 1000 GCN circulars from the NASA archive,
read their `eventId` field and answer a simple question: which GRB got talked
about the most? This will show you how to download many circulars quickly with
tgcn, and introduce a few GRBs that will come up again in later examples.

```python
from collections import Counter

from tgcn_tools.collect import download_circulars

circulars = download_circulars(start=45433, end=46433)  # May take a bit..

counts = Counter()
for circular in circulars:
    event = circular.eventId
    if event and event.startswith("GRB "):
        counts[event] += 1

for event, count in counts.most_common(5):
    print(f"{event}: {count} circulars")
```

It prints:

```text
GRB 261029A: 38 circulars
GRB 261113A: 35 circulars
GRB 261011A: 30 circulars
GRB 260924A: 29 circulars
GRB 261007A: 25 circulars
```

GRB 261029A sure drew a lot of attention. Why?

## Extremely Loud & Incredibly Far

What were the most energetic GRBs in our sample?

To find out, this snippet pairs each GRB's spectroscopic redshift with its 
fluence, often reported in different circulars, and uses 
[Astropy](https://www.astropy.org/) to estimate the isotropic energy released 
by each burst. It's a rough estimate: we take the largest reported fluence, 
which usually covers the widest energy band, and skip k-corrections.

This example requires SciPy, which you can install with 
`python -m pip install scipy`.

```python
import json
from math import pi
from urllib.request import urlopen

from astropy.cosmology import Planck18
from tgcn import SciClass, TypedCircular
from tgcn.normalized import HEFluence, Redshift


def download_tcirculars(before, limit):
    url = f"https://tgcn.eu/v1/circulars?before={before}&limit={limit}"
    with urlopen(url) as response:
        return [TypedCircular(**item) for item in json.load(response)]


def grb_quantities(circular):
    grb = circular.view().classified(SciClass.GRB)
    yield from grb.quantities
    yield from grb.counterparts().quantities
    yield from grb.hosts().quantities


def isotropic_energy(redshift, fluence):
    """Estimate E_iso in erg from observed fluence in erg/cm²."""
    distance_cm = Planck18.luminosity_distance(redshift).to_value("cm")
    return 4 * pi * distance_cm**2 * fluence / (1 + redshift)


tcirculars = download_tcirculars(before=46433, limit=1000)

redshifts = {}
fluences = {}
for circular in tcirculars:
    event = circular.info.eventId
    if not event:
        continue
    for quantity in grb_quantities(circular):
        match quantity:
            case Redshift(value=z, method="spectroscopic"):
                redshifts.setdefault(event, []).append(float(z))
            case HEFluence(value=fluence):
                fluences.setdefault(event, []).append(float(fluence))

estimates = []
for event in redshifts.keys() & fluences.keys():
    z = max(redshifts[event])
    energy = isotropic_energy(z, max(fluences[event]))
    estimates.append((energy, event, z))

for energy, event, z in sorted(estimates, reverse=True)[:3]:
    print(f"{event}  z = {z}  E_iso = {energy:.1e} erg")
```

It prints:

```text
GRB 260924A  z = 3.51  E_iso = 1.0e+55 erg
GRB 261029A  z = 3.27  E_iso = 4.6e+54 erg
GRB 261007A  z = 2.101  E_iso = 1.0e+54 erg
```

[GRB 261029A](https://www.svom.eu/en/grb-261029a-a-monster-among-monsters/) was 
both very energetic and distant. It's no surprise it got discussed a lot!
GRB 260924A was even more energetic and distant, though. Indeed, it was
[one of the most energetic GRBs ever observed](https://arxiv.org/abs/2610.32861).
Why was it discussed less?

## Late to the party

Why was GRB 260924A discussed less than GRB 261029A? We can't tell how
energetic a GRB is without knowing how far away it is. So how long did we wait
for this one?

This snippet reads each GRB's trigger time from the typed circulars and finds
the first circular reporting its redshift. Then it downloads that circular from
the NASA archive, to measure the wait:

```python
import json
from datetime import UTC, timedelta
from urllib.request import urlopen

from tgcn import Circular, SciClass, TypedCircular


def download_tcirculars(before, limit):
    url = f"https://tgcn.eu/v1/circulars?before={before}&limit={limit}"
    with urlopen(url) as response:
        return [TypedCircular(**item) for item in json.load(response)]


def grb_redshifts(grb):
    return grb.redshifts + grb.counterparts().redshifts + grb.hosts().redshifts


tcirculars = download_tcirculars(before=46433, limit=1000)

triggers, first_redshift = {}, {}
for circular in reversed(tcirculars):  # The API returns newest first.
    event = circular.info.eventId
    if not event:
        continue

    grb = circular.view().classified(SciClass.GRB)
    for detection in grb.detections:
        if detection.value.is_complete:
            triggers.setdefault(event, detection.value.datetime(default_tz=UTC))
    if event not in first_redshift and grb_redshifts(grb):
        first_redshift[event] = circular.info.circularId

waits = {}
for event, number in first_redshift.items():
    if event in triggers:
        waits[event] = Circular.from_web(number).datetime() - triggers[event]

for event, wait in sorted(waits.items(), key=lambda item: item[1]):
    hours = wait / timedelta(hours=1)
    print(f"{event}: redshift after {hours:.1f} hours")
```

It prints:

```text
GRB 261007A: redshift after 4.0 hours
GRB 261029A: redshift after 4.2 hours
GRB 261113A: redshift after 13.1 hours
GRB 261011A: redshift after 17.8 hours
GRB 260914A: redshift after 21.6 hours
GRB 261114A: redshift after 24.8 hours
GRB 260924A: redshift after 31.5 hours
GRB 261205A: redshift after 34.0 hours
GRB 261010A: redshift after 50.0 hours
```

The redshift of GRB 261029A was known just a few hours after the trigger. 
For GRB 260924A, we had to wait more than a day. GCN 45718 gives us
a hint. There, NOT astronomers report:

> The target had only a short visibility window from La Palma.

Indeed, the burst sat not far from the Sun
in the sky (try confirming that from our data!), and observatories could only
catch it briefly before dawn. Late to the party, but not for lack of trying.

## Family picture

How do the light curves of GRB 261029A and GRB 260924A compare with those
of the other GRBs in our sample?

This snippet plots the magnitudes reported for GRB counterparts against the
time since the trigger, highlighting GRB 261029A and GRB 260924A. As in the
previous example, trigger times come from the typed circulars. To keep the
script short, we mix all bands and skip upper limits. It needs
[matplotlib](https://matplotlib.org/), which you can install with
`python -m pip install matplotlib`:

```python
import json
from datetime import UTC, timedelta
from urllib.request import urlopen

import matplotlib.pyplot as plt

from tgcn import SciClass, TypedCircular
from tgcn.normalized import Magnitude, TimePoint, TimeRelative


def download_tcirculars(before, limit):
    url = f"https://tgcn.eu/v1/circulars?before={before}&limit={limit}"
    with urlopen(url) as response:
        return [TypedCircular(**item) for item in json.load(response)]


def hours_since(trigger, magnitude):
    match magnitude:
        case Magnitude(time=TimeRelative(offset=seconds, t0=None)):
            return float(seconds) / 3600
        case Magnitude(time=TimePoint() as time) if trigger and time.is_complete:
            return (time.datetime(default_tz=UTC) - trigger) / timedelta(hours=1)


tcirculars = download_tcirculars(before=46433, limit=1000)

triggers = {}
for circular in reversed(tcirculars):  # The API returns newest first.
    event = circular.info.eventId
    if not event:
        continue

    grb = circular.view().classified(SciClass.GRB)
    for detection in grb.detections:
        if detection.value.is_complete:
            triggers.setdefault(event, detection.value.datetime(default_tz=UTC))

curves = {}
for circular in tcirculars:
    event = circular.info.eventId
    if not event:
        continue

    grb = circular.view().classified(SciClass.GRB)
    for magnitude in grb.counterparts().magnitudes:
        hours = hours_since(triggers.get(event), magnitude)
        if hours is not None and hours > 0:
            curves.setdefault(event, []).append((hours, float(magnitude.value)))

highlight = {"GRB 261029A": "tab:red", "GRB 260924A": "tab:blue"}

fig, ax = plt.subplots()
for event, points in curves.items():
    hours, magnitudes = zip(*points)
    if event in highlight:
        ax.scatter(hours, magnitudes, color=highlight[event], label=event, zorder=2)
    else:
        ax.scatter(hours, magnitudes, color="lightgray")

ax.set(xscale="log", xlabel="Hours since trigger", ylabel="Magnitude")
ax.invert_yaxis()
ax.legend()
plt.show()
```

It shows:

![Magnitudes of GRB counterparts against hours since trigger](assets/lightcurves-light.svg#only-light)
![Magnitudes of GRB counterparts against hours since trigger](assets/lightcurves-dark.svg#only-dark)

GRB 261029A was a bright one, at magnitude 13 just ten minutes after the
trigger. But look at GRB 260924A: between half a day and three days after the
trigger, it was still among the brightest afterglows in our sample, long after
most others had faded.

## Spoiler alert

Or, how to query external archives using data from typed circulars. You may 
not know it, but this is why we started developing tgcn in the first place. 
They grow up so fast!

At 06:31 UTC on 7 October 2026, GCN circular 45824 from the SVOM team 
informed the community of the detection of GRB 261007A. The burst had 
triggered SVOM/ECLAIRs almost an hour before the circular was issued, at 
05:42. Thirteen hours later, at 19:34, circular 45843 reported that the
optical counterpart had also been identified in ZTF data as ZTF26abzxgsr.

This snippet reads the trigger time and the ECLAIRs localization from the 
typed circular, then asks the [ALeRCE](https://alerce.online/) broker for 
ZTF objects first detected in that circle between the trigger and the 
circular's publication:

```python
import json
from datetime import UTC
from urllib.parse import urlencode
from urllib.request import urlopen

from astropy.time import Time
from tgcn import Circular, Instrument, SciClass, TypedCircular
from tgcn.normalized import Circle


def download_tcircular(circular_id):
    with urlopen(f"https://tgcn.eu/v1/circulars/{circular_id}", timeout=15) as response:
        return TypedCircular.from_json(response.read())


def search_ztf(circle: Circle, start, end):
    """Ask ALeRCE for ZTF objects first seen in a circle between two times."""
    params = {
        "ra": circle.ra,
        "dec": circle.dec,
        "radius": circle.radius * 3600,  # Degrees to arcseconds
        "firstmjd": [Time(start).mjd, Time(end).mjd],
    }
    query = urlencode(params, doseq=True)
    with urlopen(f"https://api.alerce.online/ztf/v1/objects/?{query}", timeout=15) as response:
        page = json.load(response)
    if page["has_next"]:
        raise RuntimeError("The search returned multiple pages. Narrow the search window.")
    return page["items"]


circular_id = 45824
grb = download_tcircular(circular_id).view().classified(SciClass.GRB)
eclairs = grb.by(Instrument.SVOM_ECLAIRs)
(detection,) = eclairs.detections
(localization,) = eclairs.localizations
circle = localization.geometry
if not isinstance(circle, Circle):
    raise ValueError("Expected a circular ECLAIRs localization.")

trigger = detection.value.datetime(default_tz=UTC)
published = Circular.from_web(circular_id).datetime()

objects = search_ztf(circle, trigger, published)
print(*(item["oid"] for item in objects))
```

It prints:

```text
ZTF26abzxgsr
```

The counterpart is the only object returned by the query. ZTF first 
detected it at 06:02, twenty minutes after the trigger and 
half an hour before circular 45824 was even published.

## Turn on, tune in, drop out

Let's finish with a real-time monitor for candidate counterparts of GRBs
and X-ray transients.

This snippet listens for new circulars on our
[API stream](https://tgcn.eu/redoc#tag/Typed-Circulars/operation/streamCirculars)
and prints the coordinates of candidate counterparts with a circular
localization less than one arcsecond in radius.

While idle, the API sends a heartbeat every 20 seconds. If nothing arrives
for a minute, the script assumes the connection was lost. It waits ten seconds
and reconnects, picking up where it left off.

You'll need [httpx2](https://pypi.org/project/httpx2/), which you can install
with `python -m pip install httpx2`.

```python
import time

import httpx2
from rich.console import Console
from tgcn import SciClass, TypedCircular
from tgcn.normalized import Circle, Localization, Rectangle

console = Console()
position = {}


def check(circular):
    transients = circular.view().classified(SciClass.GRB, SciClass.XRAY_TRANSIENT)
    for localization in transients.counterparts().localizations:
        match localization:
            case Localization(geometry=Circle(ra=ra, dec=dec, radius=radius)) if radius * 3600 < 1:
                event = circular.info.eventId or "unknown event"
                console.print(
                    f"GCN {circular.info.circularId} | {event}\n"
                    f"Candidate counterpart at RA {ra:.6f}°, Dec {dec:.6f}° "
                    f"(radius {radius * 3600:.2f}″)"
                )
            case Localization(geometry=Rectangle()):
                # Add your precision criterion for rectangles here.
                ...
            case _:
                # Add cases for other geometries above this one.
                ...


with httpx2.Client(timeout=60) as client:
    while True:
        try:
            with client.sse("https://tgcn.eu/v1/stream", params=position) as events:
                events.response.raise_for_status()
                with console.status("[green]Connected, waiting for circulars"):
                    for event in events:
                        # The initial event only gives us a position to resume from.
                        if event.data:
                            check(TypedCircular.from_json(event.data))
                        position["after"] = event.id
        except httpx2.HTTPError as error:
            console.print(f"Connection error: {error}", style="red", markup=False)

        console.print("Reconnecting in 10 seconds")
        time.sleep(10)
```

It might take a while to see an alert. If you're impatient, have a look at 
the stream API documentation and try starting the stream from an earlier 
position.


----

That's all, folks!
Now it's up to you to come up with interesting questions. Good luck.
