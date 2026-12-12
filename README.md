# tgcn

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25138113.svg)](https://doi.org/10.5281/zenodo.25138113)

[Documentation](https://peppedilillo.github.io/tgcn/) ·
[Homepage](https://tgcn.eu) ·
[API](https://tgcn.eu/redoc)

This is a package for
parsing [NASA GCN Circulars](https://gcn.nasa.gov/circulars/) into
structured data with LLMs.

For example, `tgcn` turns this circular:

```text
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

Into this:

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
                id='s.optical_counterpart',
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

## Setup

Python 3.13 or newer is required.
Install from [PyPI](https://pypi.org/project/tgcn/) into a new virtual 
environment with:

```sh
python3.13 -m venv .venv
source .venv/bin/activate  # on Windows: .venv\Scripts\activate
python -m pip install tgcn
```

If you are using uv, then create a project and add tgcn:

```sh
uv init my-project --bare --python 3.13
cd my-project
uv add tgcn
```

See the [installation documentation](https://peppedilillo.github.io/tgcn/install/)
for details and alternative installation methods.

## Quick start

Running the next command, you will pay for model calls.

```sh
LLM_API_KEY=your-openrouter-api-key-here \
python -c "from tgcn import *; print(Parser().parse(Circular.from_web(44430)).to_json())" | \
jq '.' -
```

It should be enough to check everything is working.
For real use, avoid typing the key directly into a command saved in shell
history.

We are parsing circulars and distributing results in real time through our
[REST/SSE API](https://tgcn.eu/redoc). You can use that to avoid model calls
and their cost.

For everything else, refer to our
[documentation](https://peppedilillo.github.io/tgcn/).

## Citing tgcn

If tgcn or its data helped your work, please cite us and spread the word!
Our paper is still in preparation. Until it is out, please cite the software
as [doi:10.5281/zenodo.25138113](https://doi.org/10.5281/zenodo.25138113).
We would also appreciate a link to our homepage, [tgcn.eu](https://tgcn.eu).
