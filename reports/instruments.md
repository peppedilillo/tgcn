# Observing facilities and instruments in the benchmark GCN corpus

This catalogue is derived only from the 250 unique GCN Circulars listed in
`benchmarks/manifest.jsonl`. Every manifest record was joined to its raw body in
`benchmarks/data/benchmark.jsonl` or `benchmarks/data/curated.jsonl` and examined.
A facility is included only when a Circular reports a scientific result from it;
mere citations, catalog values, calibration data, future plans, and contextual
mentions do not qualify.

Counts are numbers of unique qualifying Circulars, not numbers of measurements.
A Circular can count for more than one facility or instrument when it reports a
genuine multi-facility result. The example links are a representative subset of
at most five Circulars; the count uses the complete qualifying set.

# Summary table

| Type | Observatory / Telescope | Instrument | Qualifying GCNs in corpus | Example GCN Circulars |
| ---- | ----------------------- | ---------- | ------------------------: | --------------------- |
| Space observatory | AstroSat | Cadmium Zinc Telluride Imager (CZTI) | 4 | [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44130](https://gcn.nasa.gov/circulars/44130), [GCN 44608](https://gcn.nasa.gov/circulars/44608), [GCN 44997](https://gcn.nasa.gov/circulars/44997) |
| Space observatory | Avion | DeCoR-1 | 1 | [GCN 45211](https://gcn.nasa.gov/circulars/45211) |
| Space observatory | Einstein Probe | Follow-up X-ray Telescope (FXT) | 14 | [GCN 43994](https://gcn.nasa.gov/circulars/43994), [GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44222](https://gcn.nasa.gov/circulars/44222), [GCN 44305](https://gcn.nasa.gov/circulars/44305), [GCN 44566](https://gcn.nasa.gov/circulars/44566) |
| Space observatory | Einstein Probe | Wide-field X-ray Telescope (WXT) | 9 | [GCN 43777](https://gcn.nasa.gov/circulars/43777), [GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44222](https://gcn.nasa.gov/circulars/44222), [GCN 44613](https://gcn.nasa.gov/circulars/44613), [GCN 44814](https://gcn.nasa.gov/circulars/44814) |
| Space observatory | Fermi | Gamma-ray Burst Monitor (GBM) | 36 | [GCN 43740](https://gcn.nasa.gov/circulars/43740), [GCN 43765](https://gcn.nasa.gov/circulars/43765), [GCN 43766](https://gcn.nasa.gov/circulars/43766), [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 43804](https://gcn.nasa.gov/circulars/43804) |
| Space observatory | Fermi | Large Area Telescope (LAT) | 6 | [GCN 43844](https://gcn.nasa.gov/circulars/43844), [GCN 44277](https://gcn.nasa.gov/circulars/44277), [GCN 44408](https://gcn.nasa.gov/circulars/44408), [GCN 44960](https://gcn.nasa.gov/circulars/44960), [GCN 45002](https://gcn.nasa.gov/circulars/45002) |
| Space observatory | GECAM-B | Instrument not specified | 6 | [GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44724](https://gcn.nasa.gov/circulars/44724), [GCN 44768](https://gcn.nasa.gov/circulars/44768), [GCN 44893](https://gcn.nasa.gov/circulars/44893), [GCN 44940](https://gcn.nasa.gov/circulars/44940) |
| Space observatory | GRID-09B | Instrument not specified | 1 | [GCN 43710](https://gcn.nasa.gov/circulars/43710) |
| Space observatory | GRID-10B | Instrument not specified | 1 | [GCN 43710](https://gcn.nasa.gov/circulars/43710) |
| Space observatory | GRID-11B | Instrument not specified | 2 | [GCN 43710](https://gcn.nasa.gov/circulars/43710), [GCN 44018](https://gcn.nasa.gov/circulars/44018) |
| Space observatory | Insight-HXMT | High Energy X-ray Telescope (HE), CsI detectors | 2 | [GCN 44311](https://gcn.nasa.gov/circulars/44311), [GCN 44320](https://gcn.nasa.gov/circulars/44320) |
| Space observatory | International Space Station | CALET Gamma-ray Burst Monitor (CGBM) | 2 | [GCN 44893](https://gcn.nasa.gov/circulars/44893), [GCN 45347](https://gcn.nasa.gov/circulars/45347) |
| Space observatory | International Space Station | Glowbug | 2 | [GCN 43719](https://gcn.nasa.gov/circulars/43719), [GCN 44066](https://gcn.nasa.gov/circulars/44066) |
| Space observatory | International Space Station | TElluride Radiation Imager (TERI) | 2 | [GCN 44679](https://gcn.nasa.gov/circulars/44679), [GCN 44684](https://gcn.nasa.gov/circulars/44684) |
| Space observatory | Mars Odyssey | High Energy Neutron Detector (HEND) | 3 | [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44459](https://gcn.nasa.gov/circulars/44459) |
| Space observatory | MASS-Cube | Instrument not specified | 1 | [GCN 44583](https://gcn.nasa.gov/circulars/44583) |
| Space observatory | MAXI | Gas Slit Camera (GSC) | 2 | [GCN 44176](https://gcn.nasa.gov/circulars/44176), [GCN 44526](https://gcn.nasa.gov/circulars/44526) |
| Space observatory | NuSTAR | CsI anti-coincidence shields | 4 | [GCN 44064](https://gcn.nasa.gov/circulars/44064), [GCN 44302](https://gcn.nasa.gov/circulars/44302), [GCN 44672](https://gcn.nasa.gov/circulars/44672), [GCN 44986](https://gcn.nasa.gov/circulars/44986) |
| Space observatory | NuSTAR | CZT detectors | 4 | [GCN 44064](https://gcn.nasa.gov/circulars/44064), [GCN 44302](https://gcn.nasa.gov/circulars/44302), [GCN 44672](https://gcn.nasa.gov/circulars/44672), [GCN 44986](https://gcn.nasa.gov/circulars/44986) |
| Space observatory | SVOM | ECLAIRs | 12 | [GCN 43723](https://gcn.nasa.gov/circulars/43723), [GCN 43841](https://gcn.nasa.gov/circulars/43841), [GCN 43909](https://gcn.nasa.gov/circulars/43909), [GCN 43940](https://gcn.nasa.gov/circulars/43940), [GCN 44504](https://gcn.nasa.gov/circulars/44504) |
| Space observatory | SVOM | Gamma-Ray Monitor (GRM) | 12 | [GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44269](https://gcn.nasa.gov/circulars/44269), [GCN 44270](https://gcn.nasa.gov/circulars/44270), [GCN 44424](https://gcn.nasa.gov/circulars/44424), [GCN 44448](https://gcn.nasa.gov/circulars/44448) |
| Space observatory | SVOM | Microchannel X-ray Telescope (MXT) | 3 | [GCN 43940](https://gcn.nasa.gov/circulars/43940), [GCN 44938](https://gcn.nasa.gov/circulars/44938), [GCN 45270](https://gcn.nasa.gov/circulars/45270) |
| Space observatory | SVOM | Visible Telescope (VT) | 4 | [GCN 44781](https://gcn.nasa.gov/circulars/44781), [GCN 45027](https://gcn.nasa.gov/circulars/45027), [GCN 45268](https://gcn.nasa.gov/circulars/45268), [GCN 45318](https://gcn.nasa.gov/circulars/45318) |
| Space observatory | Swift | Burst Alert Telescope (BAT) | 5 | [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 43965](https://gcn.nasa.gov/circulars/43965), [GCN 43966](https://gcn.nasa.gov/circulars/43966), [GCN 43971](https://gcn.nasa.gov/circulars/43971), [GCN 43985](https://gcn.nasa.gov/circulars/43985) |
| Space observatory | Wind | Konus | 14 | [GCN 43712](https://gcn.nasa.gov/circulars/43712), [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44286](https://gcn.nasa.gov/circulars/44286), [GCN 44448](https://gcn.nasa.gov/circulars/44448) |
| Telescope | 13 cm telescope at Yanchi | — | 1 | [GCN 44438](https://gcn.nasa.gov/circulars/44438) |
| Telescope | 28 cm telescope at Castillejar | — | 1 | [GCN 44438](https://gcn.nasa.gov/circulars/44438) |
| Telescope | Abastumani Observatory 1.5 m telescope (AbAO-T1.5m) | — | 1 | [GCN 44865](https://gcn.nasa.gov/circulars/44865) |
| Telescope | ABObservatory Rosarno (telescope not specified) | — | 1 | [GCN 44067](https://gcn.nasa.gov/circulars/44067) |
| Telescope | Antarctic Search for Transiting ExoPlanets 40 cm telescope (ASTEP-40cm) | — | 1 | [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | ATLAS (unit not specified) | — | 2 | [GCN 44737](https://gcn.nasa.gov/circulars/44737), [GCN 45295](https://gcn.nasa.gov/circulars/45295) |
| Telescope | ATLAS-Teide | — | 1 | [GCN 44910](https://gcn.nasa.gov/circulars/44910) |
| Telescope | AZT-33IK telescope | — | 3 | [GCN 43733](https://gcn.nasa.gov/circulars/43733), [GCN 44353](https://gcn.nasa.gov/circulars/44353), [GCN 44803](https://gcn.nasa.gov/circulars/44803) |
| Telescope | BOOTES-7 | — | 1 | [GCN 44056](https://gcn.nasa.gov/circulars/44056) |
| Telescope | BTA 6 m telescope | — | 1 | [GCN 45396](https://gcn.nasa.gov/circulars/45396) |
| Telescope | Calapai Observatory 14-inch telescope | — | 1 | [GCN 44592](https://gcn.nasa.gov/circulars/44592) |
| Telescope | CDK17 telescope | — | 1 | [GCN 44402](https://gcn.nasa.gov/circulars/44402) |
| Telescope | Chinese Ground Follow-up Telescope (C-GFT) | — | 1 | [GCN 43857](https://gcn.nasa.gov/circulars/43857) |
| Telescope | COLIBRÍ (FM-GFT) | — | 11 | [GCN 43796](https://gcn.nasa.gov/circulars/43796), [GCN 43830](https://gcn.nasa.gov/circulars/43830), [GCN 43980](https://gcn.nasa.gov/circulars/43980), [GCN 44037](https://gcn.nasa.gov/circulars/44037), [GCN 44154](https://gcn.nasa.gov/circulars/44154) |
| Telescope | D50 telescope at Ondřejov | — | 1 | [GCN 45254](https://gcn.nasa.gov/circulars/45254) |
| Telescope | Devasthal Fast Optical Telescope (1.3 m DFOT) | — | 2 | [GCN 43925](https://gcn.nasa.gov/circulars/43925), [GCN 44022](https://gcn.nasa.gov/circulars/44022) |
| Telescope | Devasthal Optical Telescope (3.6 m DOT) | — | 1 | [GCN 43884](https://gcn.nasa.gov/circulars/43884) |
| Telescope | ESO Very Large Telescope (unit not specified) | — | 1 | [GCN 44736](https://gcn.nasa.gov/circulars/44736) |
| Telescope | ESO Very Large Telescope UT1 (Antu) | — | 3 | [GCN 44082](https://gcn.nasa.gov/circulars/44082), [GCN 44339](https://gcn.nasa.gov/circulars/44339), [GCN 45283](https://gcn.nasa.gov/circulars/45283) |
| Telescope | ESO Very Large Telescope UT3 (Melipal) | — | 3 | [GCN 44368](https://gcn.nasa.gov/circulars/44368), [GCN 44876](https://gcn.nasa.gov/circulars/44876), [GCN 45256](https://gcn.nasa.gov/circulars/45256) |
| Telescope | ESO Very Large Telescope UT4 (Yepun) | — | 1 | [GCN 44082](https://gcn.nasa.gov/circulars/44082) |
| Telescope | Fraunhofer Telescope at Wendelstein (FTW) | — | 2 | [GCN 43881](https://gcn.nasa.gov/circulars/43881), [GCN 44061](https://gcn.nasa.gov/circulars/44061) |
| Telescope | Gemini South | — | 3 | [GCN 44695](https://gcn.nasa.gov/circulars/44695), [GCN 45105](https://gcn.nasa.gov/circulars/45105), [GCN 45189](https://gcn.nasa.gov/circulars/45189) |
| Telescope | GMG 2.4 m telescope | — | 1 | [GCN 44334](https://gcn.nasa.gov/circulars/44334) |
| Telescope | GoT1 0.4 m telescope | — | 1 | [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | Gran Telescopio Canarias (GTC) | — | 4 | [GCN 43876](https://gcn.nasa.gov/circulars/43876), [GCN 44565](https://gcn.nasa.gov/circulars/44565), [GCN 44915](https://gcn.nasa.gov/circulars/44915), [GCN 45302](https://gcn.nasa.gov/circulars/45302) |
| Telescope | Gravitational-wave Optical Transient Observer (GOTO; node not specified) | — | 4 | [GCN 44169](https://gcn.nasa.gov/circulars/44169), [GCN 44301](https://gcn.nasa.gov/circulars/44301), [GCN 44737](https://gcn.nasa.gov/circulars/44737), [GCN 45431](https://gcn.nasa.gov/circulars/45431) |
| Telescope | GROWTH-India Telescope | — | 3 | [GCN 44191](https://gcn.nasa.gov/circulars/44191), [GCN 44344](https://gcn.nasa.gov/circulars/44344), [GCN 44619](https://gcn.nasa.gov/circulars/44619) |
| Telescope | JinShan 100B telescope | — | 1 | [GCN 44623](https://gcn.nasa.gov/circulars/44623) |
| Telescope | Karl G. Jansky Very Large Array (VLA) | — | 2 | [GCN 43952](https://gcn.nasa.gov/circulars/43952), [GCN 44476](https://gcn.nasa.gov/circulars/44476) |
| Telescope | Katzman Automatic Imaging Telescope (KAIT) | — | 3 | [GCN 44062](https://gcn.nasa.gov/circulars/44062), [GCN 44510](https://gcn.nasa.gov/circulars/44510), [GCN 45149](https://gcn.nasa.gov/circulars/45149) |
| Telescope | Kottamia Astronomical Observatory 1.88 m telescope (KAO-1.88m) | — | 1 | [GCN 44865](https://gcn.nasa.gov/circulars/44865) |
| Telescope | Large Array Survey Telescope (LAST) | — | 2 | [GCN 43715](https://gcn.nasa.gov/circulars/43715), [GCN 44836](https://gcn.nasa.gov/circulars/44836) |
| Telescope | Large Binocular Telescope (LBT) | — | 1 | [GCN 44104](https://gcn.nasa.gov/circulars/44104) |
| Telescope | Las Cumbres Observatory 1 m telescopes at Cerro Tololo | — | 6 | [GCN 43842](https://gcn.nasa.gov/circulars/43842), [GCN 43904](https://gcn.nasa.gov/circulars/43904), [GCN 44079](https://gcn.nasa.gov/circulars/44079), [GCN 44441](https://gcn.nasa.gov/circulars/44441), [GCN 44695](https://gcn.nasa.gov/circulars/44695) |
| Telescope | Las Cumbres Observatory 1 m telescopes at McDonald Observatory | — | 3 | [GCN 43750](https://gcn.nasa.gov/circulars/43750), [GCN 44328](https://gcn.nasa.gov/circulars/44328), [GCN 45274](https://gcn.nasa.gov/circulars/45274) |
| Telescope | Las Cumbres Observatory 1 m telescopes at Siding Spring Observatory | — | 2 | [GCN 44139](https://gcn.nasa.gov/circulars/44139), [GCN 44383](https://gcn.nasa.gov/circulars/44383) |
| Telescope | Las Cumbres Observatory 1 m telescopes at the South African Astronomical Observatory | — | 2 | [GCN 43842](https://gcn.nasa.gov/circulars/43842), [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | Liverpool Telescope | — | 9 | [GCN 43764](https://gcn.nasa.gov/circulars/43764), [GCN 43831](https://gcn.nasa.gov/circulars/43831), [GCN 43875](https://gcn.nasa.gov/circulars/43875), [GCN 44495](https://gcn.nasa.gov/circulars/44495), [GCN 44843](https://gcn.nasa.gov/circulars/44843) |
| Telescope | Lulin One-meter Telescope (LOT) | — | 2 | [GCN 44081](https://gcn.nasa.gov/circulars/44081), [GCN 44301](https://gcn.nasa.gov/circulars/44301) |
| Telescope | MASTER-Kislovodsk | — | 1 | [GCN 43803](https://gcn.nasa.gov/circulars/43803) |
| Telescope | MASTER-OAFA | — | 4 | [GCN 43803](https://gcn.nasa.gov/circulars/43803), [GCN 44127](https://gcn.nasa.gov/circulars/44127), [GCN 44455](https://gcn.nasa.gov/circulars/44455), [GCN 45123](https://gcn.nasa.gov/circulars/45123) |
| Telescope | MASTER-OAGH | — | 3 | [GCN 44359](https://gcn.nasa.gov/circulars/44359), [GCN 44370](https://gcn.nasa.gov/circulars/44370), [GCN 45067](https://gcn.nasa.gov/circulars/45067) |
| Telescope | MASTER-SAAO | — | 2 | [GCN 45123](https://gcn.nasa.gov/circulars/45123), [GCN 45221](https://gcn.nasa.gov/circulars/45221) |
| Telescope | MASTER-Tavrida | — | 1 | [GCN 44708](https://gcn.nasa.gov/circulars/44708) |
| Telescope | MDM 1.3 m telescope | — | 1 | [GCN 44589](https://gcn.nasa.gov/circulars/44589) |
| Telescope | Multi-channel Photometric Survey Telescope (Mephisto) | — | 1 | [GCN 43947](https://gcn.nasa.gov/circulars/43947) |
| Telescope | Nordic Optical Telescope (NOT) | — | 5 | [GCN 44336](https://gcn.nasa.gov/circulars/44336), [GCN 44514](https://gcn.nasa.gov/circulars/44514), [GCN 44902](https://gcn.nasa.gov/circulars/44902), [GCN 45329](https://gcn.nasa.gov/circulars/45329), [GCN 45340](https://gcn.nasa.gov/circulars/45340) |
| Telescope | Observatoire de Haute-Provence 1.93 m telescope (T193) | — | 2 | [GCN 45085](https://gcn.nasa.gov/circulars/45085), [GCN 45338](https://gcn.nasa.gov/circulars/45338) |
| Telescope | OPD 0.6 m telescope | — | 1 | [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | OPD 1.6 m telescope | — | 1 | [GCN 44865](https://gcn.nasa.gov/circulars/44865) |
| Telescope | Palomar 1 m telescope (WINTER) | — | 5 | [GCN 44163](https://gcn.nasa.gov/circulars/44163), [GCN 44830](https://gcn.nasa.gov/circulars/44830), [GCN 45231](https://gcn.nasa.gov/circulars/45231), [GCN 45335](https://gcn.nasa.gov/circulars/45335), [GCN 45406](https://gcn.nasa.gov/circulars/45406) |
| Telescope | Palomar 60-inch telescope | — | 3 | [GCN 44084](https://gcn.nasa.gov/circulars/44084), [GCN 44096](https://gcn.nasa.gov/circulars/44096), [GCN 44120](https://gcn.nasa.gov/circulars/44120) |
| Telescope | Remote Observatory Atacama Desert 14-inch telescope (ROAD) | — | 1 | [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | Rubin Observatory (telescope not specified) | — | 1 | [GCN 44084](https://gcn.nasa.gov/circulars/44084) |
| Telescope | Samuel Oschin 48-inch Telescope | — | 3 | [GCN 44084](https://gcn.nasa.gov/circulars/44084), [GCN 44120](https://gcn.nasa.gov/circulars/44120), [GCN 45099](https://gcn.nasa.gov/circulars/45099) |
| Telescope | Seisi/SLT 40 cm telescope at Lulin Observatory | — | 2 | [GCN 43761](https://gcn.nasa.gov/circulars/43761), [GCN 44772](https://gcn.nasa.gov/circulars/44772) |
| Telescope | Shajn 2.6 m telescope | — | 1 | [GCN 44353](https://gcn.nasa.gov/circulars/44353) |
| Telescope | SOAR Telescope | — | 3 | [GCN 44898](https://gcn.nasa.gov/circulars/44898), [GCN 45105](https://gcn.nasa.gov/circulars/45105), [GCN 45189](https://gcn.nasa.gov/circulars/45189) |
| Telescope | TEC160FL telescope | — | 1 | [GCN 44402](https://gcn.nasa.gov/circulars/44402) |
| Telescope | Thai Robotic Telescope 0.7 m telescope at Cerro Tololo | — | 1 | [GCN 44533](https://gcn.nasa.gov/circulars/44533) |
| Telescope | TRAPPIST-South | — | 1 | [GCN 45128](https://gcn.nasa.gov/circulars/45128) |
| Telescope | Two-meter Twin Telescope (TTT) | — | 1 | [GCN 44865](https://gcn.nasa.gov/circulars/44865) |
| Telescope | UBAI AZT-22 telescope | — | 1 | [GCN 44865](https://gcn.nasa.gov/circulars/44865) |
| Telescope | Xinglong 2.16 m telescope | — | 1 | [GCN 44782](https://gcn.nasa.gov/circulars/44782) |
| Telescope | Zeiss-1000 telescope | — | 2 | [GCN 44563](https://gcn.nasa.gov/circulars/44563), [GCN 45396](https://gcn.nasa.gov/circulars/45396) |
| Telescope | Zwicky Transient Facility (telescope not specified) | — | 1 | [GCN 44737](https://gcn.nasa.gov/circulars/44737) |
| Other observing facility | IceCube Neutrino Observatory | — | 9 | [GCN 43768](https://gcn.nasa.gov/circulars/43768), [GCN 44017](https://gcn.nasa.gov/circulars/44017), [GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45018](https://gcn.nasa.gov/circulars/45018), [GCN 45142](https://gcn.nasa.gov/circulars/45142) |

# Space Observatories

## AstroSat

### Cadmium Zinc Telluride Imager (CZTI)

Gamma-ray detections, light curves, durations, count rates, and an IPN localization; the circulars identify both CZT and CsI veto detector data. Supporting Circulars: [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44130](https://gcn.nasa.gov/circulars/44130), [GCN 44608](https://gcn.nasa.gov/circulars/44608), [GCN 44997](https://gcn.nasa.gov/circulars/44997).

## Avion

### DeCoR-1

Detected a short GRB and reported its light curve, duration, photon count, fluence, and peak flux. Supporting Circulars: [GCN 45211](https://gcn.nasa.gov/circulars/45211).

## Einstein Probe

### Follow-up X-ray Telescope (FXT)

Follow-up X-ray detections and non-detections, refined positions, spectra, light curves, fluxes, and upper limits. Supporting Circulars: [GCN 43994](https://gcn.nasa.gov/circulars/43994), [GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44222](https://gcn.nasa.gov/circulars/44222), [GCN 44305](https://gcn.nasa.gov/circulars/44305), [GCN 44566](https://gcn.nasa.gov/circulars/44566).

### Wide-field X-ray Telescope (WXT)

Discovered and localized fast X-ray transients and reported timing, spectra, fluxes, and source classifications. Supporting Circulars: [GCN 43777](https://gcn.nasa.gov/circulars/43777), [GCN 44027](https://gcn.nasa.gov/circulars/44027), [GCN 44222](https://gcn.nasa.gov/circulars/44222), [GCN 44613](https://gcn.nasa.gov/circulars/44613), [GCN 44814](https://gcn.nasa.gov/circulars/44814).

## Fermi

### Gamma-ray Burst Monitor (GBM)

Triggered on and localized bursts, supplied light curves, durations, spectra, fluences and fluxes, reclassified false triggers, and contributed to IPN localizations. Supporting Circulars: [GCN 43740](https://gcn.nasa.gov/circulars/43740), [GCN 43765](https://gcn.nasa.gov/circulars/43765), [GCN 43766](https://gcn.nasa.gov/circulars/43766), [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 43804](https://gcn.nasa.gov/circulars/43804).

### Large Area Telescope (LAT)

Detected or constrained high-energy gamma-ray emission and reported localizations, photon fluxes, and upper limits. Supporting Circulars: [GCN 43844](https://gcn.nasa.gov/circulars/43844), [GCN 44277](https://gcn.nasa.gov/circulars/44277), [GCN 44408](https://gcn.nasa.gov/circulars/44408), [GCN 44960](https://gcn.nasa.gov/circulars/44960), [GCN 45002](https://gcn.nasa.gov/circulars/45002).

## GECAM-B

### Instrument not specified

Detected and characterized bursts through timing, light curves, spectra, fluences, classifications, and an IPN localization. Supporting Circulars: [GCN 44423](https://gcn.nasa.gov/circulars/44423), [GCN 44724](https://gcn.nasa.gov/circulars/44724), [GCN 44768](https://gcn.nasa.gov/circulars/44768), [GCN 44893](https://gcn.nasa.gov/circulars/44893), [GCN 44940](https://gcn.nasa.gov/circulars/44940).

## GRID-09B

### Instrument not specified

Detected GRB 260207B as one of three GRID nanosatellites contributing timing and a joint light curve. Supporting Circulars: [GCN 43710](https://gcn.nasa.gov/circulars/43710).

## GRID-10B

### Instrument not specified

Detected GRB 260207B as one of three GRID nanosatellites and contributed timing and directional consistency. Supporting Circulars: [GCN 43710](https://gcn.nasa.gov/circulars/43710).

## GRID-11B

### Instrument not specified

Detected two GRBs and contributed durations, timing, a reconstructed direction, and light curves. Supporting Circulars: [GCN 43710](https://gcn.nasa.gov/circulars/43710), [GCN 44018](https://gcn.nasa.gov/circulars/44018).

## Insight-HXMT

### High Energy X-ray Telescope (HE), CsI detectors

Detected long gamma-ray bursts and measured light curves, durations, peak rates, and total counts with the HE CsI detectors. Supporting Circulars: [GCN 44311](https://gcn.nasa.gov/circulars/44311), [GCN 44320](https://gcn.nasa.gov/circulars/44320).

## International Space Station

### CALET Gamma-ray Burst Monitor (CGBM)

Detected gamma-ray bursts, measured light-curve durations with its SGM data, and contributed to an IPN localization. Supporting Circulars: [GCN 44893](https://gcn.nasa.gov/circulars/44893), [GCN 45347](https://gcn.nasa.gov/circulars/45347).

### Glowbug

Detected gamma-ray bursts and reported onset times, durations, significances, and light-curve morphology. Supporting Circulars: [GCN 43719](https://gcn.nasa.gov/circulars/43719), [GCN 44066](https://gcn.nasa.gov/circulars/44066).

### TElluride Radiation Imager (TERI)

Detected gamma-ray bursts and reported peak timing and excess count rates with its CdZnTe detectors. Supporting Circulars: [GCN 44679](https://gcn.nasa.gov/circulars/44679), [GCN 44684](https://gcn.nasa.gov/circulars/44684).

## Mars Odyssey

### High Energy Neutron Detector (HEND)

Contributed burst arrival-time information to three IPN triangulations. Supporting Circulars: [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44459](https://gcn.nasa.gov/circulars/44459).

## MASS-Cube

### Instrument not specified

Detected GRB 260507A and reported its trigger time, duration, and light curve. Supporting Circulars: [GCN 44583](https://gcn.nasa.gov/circulars/44583).

## MAXI

### Gas Slit Camera (GSC)

Detected and localized X-ray counterparts, measured scan-averaged fluxes, and reported adjacent-scan non-detections. Supporting Circulars: [GCN 44176](https://gcn.nasa.gov/circulars/44176), [GCN 44526](https://gcn.nasa.gov/circulars/44526).

## NuSTAR

### CsI anti-coincidence shields

Detected prompt gamma-ray emission and reported durations, count-rate light curves, and burst morphology. Supporting Circulars: [GCN 44064](https://gcn.nasa.gov/circulars/44064), [GCN 44302](https://gcn.nasa.gov/circulars/44302), [GCN 44672](https://gcn.nasa.gov/circulars/44672), [GCN 44986](https://gcn.nasa.gov/circulars/44986).

### CZT detectors

Provided contemporaneous non-detections of emission above 100 keV during shield-detected bursts. Supporting Circulars: [GCN 44064](https://gcn.nasa.gov/circulars/44064), [GCN 44302](https://gcn.nasa.gov/circulars/44302), [GCN 44672](https://gcn.nasa.gov/circulars/44672), [GCN 44986](https://gcn.nasa.gov/circulars/44986).

## SVOM

### ECLAIRs

Triggered on, detected, localized, and spectrally characterized gamma-ray and X-ray bursts, including offline searches and refined analyses. Supporting Circulars: [GCN 43723](https://gcn.nasa.gov/circulars/43723), [GCN 43841](https://gcn.nasa.gov/circulars/43841), [GCN 43909](https://gcn.nasa.gov/circulars/43909), [GCN 43940](https://gcn.nasa.gov/circulars/43940), [GCN 44504](https://gcn.nasa.gov/circulars/44504).

### Gamma-Ray Monitor (GRM)

Detected and characterized bursts through timing, light curves, durations, spectra, fluences, classifications, and IPN triangulation. Supporting Circulars: [GCN 44257](https://gcn.nasa.gov/circulars/44257), [GCN 44269](https://gcn.nasa.gov/circulars/44269), [GCN 44270](https://gcn.nasa.gov/circulars/44270), [GCN 44424](https://gcn.nasa.gov/circulars/44424), [GCN 44448](https://gcn.nasa.gov/circulars/44448).

### Microchannel X-ray Telescope (MXT)

Detected and localized uncatalogued X-ray counterparts during rapid spacecraft follow-up. Supporting Circulars: [GCN 43940](https://gcn.nasa.gov/circulars/43940), [GCN 44938](https://gcn.nasa.gov/circulars/44938), [GCN 45270](https://gcn.nasa.gov/circulars/45270).

### Visible Telescope (VT)

Detected and monitored optical counterparts, reporting positions, multiband photometry, fading, and color evolution. Supporting Circulars: [GCN 44781](https://gcn.nasa.gov/circulars/44781), [GCN 45027](https://gcn.nasa.gov/circulars/45027), [GCN 45268](https://gcn.nasa.gov/circulars/45268), [GCN 45318](https://gcn.nasa.gov/circulars/45318).

## Swift

### Burst Alert Telescope (BAT)

Triggered on and localized transient events, supplied timing for an IPN localization, and identified several triggers as solar flares. Supporting Circulars: [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 43965](https://gcn.nasa.gov/circulars/43965), [GCN 43966](https://gcn.nasa.gov/circulars/43966), [GCN 43971](https://gcn.nasa.gov/circulars/43971), [GCN 43985](https://gcn.nasa.gov/circulars/43985).

## Wind

### Konus

Detected and characterized gamma-ray and magnetar bursts with timing, light curves, spectra, fluences, peak fluxes, and IPN localizations. Supporting Circulars: [GCN 43712](https://gcn.nasa.gov/circulars/43712), [GCN 43769](https://gcn.nasa.gov/circulars/43769), [GCN 44111](https://gcn.nasa.gov/circulars/44111), [GCN 44286](https://gcn.nasa.gov/circulars/44286), [GCN 44448](https://gcn.nasa.gov/circulars/44448).

# Telescopes

## 13 cm telescope at Yanchi

Measured multiepoch optical photometry of SN 2026kid and its early brightening. Supporting Circulars: [GCN 44438](https://gcn.nasa.gov/circulars/44438).

## 28 cm telescope at Castillejar

Measured multiepoch optical photometry of SN 2026kid and its early brightening. Supporting Circulars: [GCN 44438](https://gcn.nasa.gov/circulars/44438).

## Abastumani Observatory 1.5 m telescope (AbAO-T1.5m)

Contributed optical monitoring that indicated possible rebrightening of GRB 260604C. Supporting Circulars: [GCN 44865](https://gcn.nasa.gov/circulars/44865).

## ABObservatory Rosarno (telescope not specified)

Measured Sloan-r photometry of the GRB 260310A optical counterpart. Supporting Circulars: [GCN 44067](https://gcn.nasa.gov/circulars/44067).

## Antarctic Search for Transiting ExoPlanets 40 cm telescope (ASTEP-40cm)

Provided an optical non-detection and upper limit for GRB 260706A. Supporting Circulars: [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## ATLAS (unit not specified)

Provided archival pre-trigger limits and forced-photometry detections tracing an afterglow and supernova evolution. Supporting Circulars: [GCN 44737](https://gcn.nasa.gov/circulars/44737), [GCN 45295](https://gcn.nasa.gov/circulars/45295).

## ATLAS-Teide

Obtained pre-trigger upper limits and a very early optical detection of GRB 260610B/AT2026owq. Supporting Circulars: [GCN 44910](https://gcn.nasa.gov/circulars/44910).

## AZT-33IK telescope

Provided optical non-detections, upper limits, and late-time monitoring from the Mondy/Sayan site. Supporting Circulars: [GCN 43733](https://gcn.nasa.gov/circulars/43733), [GCN 44353](https://gcn.nasa.gov/circulars/44353), [GCN 44803](https://gcn.nasa.gov/circulars/44803).

## BOOTES-7

Measured fading optical photometry that confirmed an Einstein Probe trigger as a stellar flare. Supporting Circulars: [GCN 44056](https://gcn.nasa.gov/circulars/44056).

## BTA 6 m telescope

Measured multicolor photometry and color evolution of the EP260806a counterpart. Supporting Circulars: [GCN 45396](https://gcn.nasa.gov/circulars/45396).

## Calapai Observatory 14-inch telescope

Detected and measured the optical transient associated with GRB 260511B. Supporting Circulars: [GCN 44592](https://gcn.nasa.gov/circulars/44592).

## CDK17 telescope

Provided an optical upper limit for the afterglow of GRB 260421B. Supporting Circulars: [GCN 44402](https://gcn.nasa.gov/circulars/44402).

## Chinese Ground Follow-up Telescope (C-GFT)

Obtained multiband time-series photometry confirming a stellar flare counterpart. Supporting Circulars: [GCN 43857](https://gcn.nasa.gov/circulars/43857).

## COLIBRÍ (FM-GFT)

Provided optical detections, upper limits, multiband photometry, candidate positions, fading behavior, and a photometric redshift. Supporting Circulars: [GCN 43796](https://gcn.nasa.gov/circulars/43796), [GCN 43830](https://gcn.nasa.gov/circulars/43830), [GCN 43980](https://gcn.nasa.gov/circulars/43980), [GCN 44037](https://gcn.nasa.gov/circulars/44037), [GCN 44154](https://gcn.nasa.gov/circulars/44154).

## D50 telescope at Ondřejov

Measured a fading optical excess that supported a stellar-flare interpretation and constrained other counterparts. Supporting Circulars: [GCN 45254](https://gcn.nasa.gov/circulars/45254).

## Devasthal Fast Optical Telescope (1.3 m DFOT)

Provided optical detections, photometry, and upper limits for GRB afterglows. Supporting Circulars: [GCN 43925](https://gcn.nasa.gov/circulars/43925), [GCN 44022](https://gcn.nasa.gov/circulars/44022).

## Devasthal Optical Telescope (3.6 m DOT)

Detected and measured the optical afterglow of EP260227a. Supporting Circulars: [GCN 43884](https://gcn.nasa.gov/circulars/43884).

## ESO Very Large Telescope (unit not specified)

Provided X-shooter spectroscopy and a tentative redshift for EP260527a. Supporting Circulars: [GCN 44736](https://gcn.nasa.gov/circulars/44736).

## ESO Very Large Telescope UT1 (Antu)

Provided imaging and spectroscopy, transient and host redshifts, supernova classification, and counterpart photometry. Supporting Circulars: [GCN 44082](https://gcn.nasa.gov/circulars/44082), [GCN 44339](https://gcn.nasa.gov/circulars/44339), [GCN 45283](https://gcn.nasa.gov/circulars/45283).

## ESO Very Large Telescope UT3 (Melipal)

Provided optical/near-infrared spectroscopy, redshifts, photometry, and transient classifications. Supporting Circulars: [GCN 44368](https://gcn.nasa.gov/circulars/44368), [GCN 44876](https://gcn.nasa.gov/circulars/44876), [GCN 45256](https://gcn.nasa.gov/circulars/45256).

## ESO Very Large Telescope UT4 (Yepun)

Provided integral-field spectroscopy and a redshift for the EP260321a optical counterpart. Supporting Circulars: [GCN 44082](https://gcn.nasa.gov/circulars/44082).

## Fraunhofer Telescope at Wendelstein (FTW)

Measured optical/near-infrared counterparts and constrained their multiband evolution. Supporting Circulars: [GCN 43881](https://gcn.nasa.gov/circulars/43881), [GCN 44061](https://gcn.nasa.gov/circulars/44061).

## Gemini South

Provided imaging, counterpart limits, spectroscopy, redshifts, and the evidence retracting a spurious counterpart. Supporting Circulars: [GCN 44695](https://gcn.nasa.gov/circulars/44695), [GCN 45105](https://gcn.nasa.gov/circulars/45105), [GCN 45189](https://gcn.nasa.gov/circulars/45189).

## GMG 2.4 m telescope

Detected and measured the optical counterpart of EP260416a. Supporting Circulars: [GCN 44334](https://gcn.nasa.gov/circulars/44334).

## GoT1 0.4 m telescope

Provided an optical non-detection and upper limit for GRB 260706A. Supporting Circulars: [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## Gran Telescopio Canarias (GTC)

Provided optical imaging and spectroscopy, redshifts or redshift constraints, and transient/host photometry. Supporting Circulars: [GCN 43876](https://gcn.nasa.gov/circulars/43876), [GCN 44565](https://gcn.nasa.gov/circulars/44565), [GCN 44915](https://gcn.nasa.gov/circulars/44915), [GCN 45302](https://gcn.nasa.gov/circulars/45302).

## Gravitational-wave Optical Transient Observer (GOTO; node not specified)

Discovered or detected fast optical transients and GRB counterparts, measured photometry and fading, and supplied pre-trigger limits. Supporting Circulars: [GCN 44169](https://gcn.nasa.gov/circulars/44169), [GCN 44301](https://gcn.nasa.gov/circulars/44301), [GCN 44737](https://gcn.nasa.gov/circulars/44737), [GCN 45431](https://gcn.nasa.gov/circulars/45431).

## GROWTH-India Telescope

Provided optical non-detections and calibrated upper limits for high-energy transient fields. Supporting Circulars: [GCN 44191](https://gcn.nasa.gov/circulars/44191), [GCN 44344](https://gcn.nasa.gov/circulars/44344), [GCN 44619](https://gcn.nasa.gov/circulars/44619).

## JinShan 100B telescope

Detected a varying optical counterpart candidate to GRB 260515A. Supporting Circulars: [GCN 44623](https://gcn.nasa.gov/circulars/44623).

## Karl G. Jansky Very Large Array (VLA)

Provided a radio counterpart detection and multifrequency non-detection limits. Supporting Circulars: [GCN 43952](https://gcn.nasa.gov/circulars/43952), [GCN 44476](https://gcn.nasa.gov/circulars/44476).

## Katzman Automatic Imaging Telescope (KAIT)

Detected and monitored optical counterparts and measured stellar-flare and afterglow evolution. Supporting Circulars: [GCN 44062](https://gcn.nasa.gov/circulars/44062), [GCN 44510](https://gcn.nasa.gov/circulars/44510), [GCN 45149](https://gcn.nasa.gov/circulars/45149).

## Kottamia Astronomical Observatory 1.88 m telescope (KAO-1.88m)

Contributed optical monitoring that indicated possible rebrightening of GRB 260604C. Supporting Circulars: [GCN 44865](https://gcn.nasa.gov/circulars/44865).

## Large Array Survey Telescope (LAST)

Provided optical upper limits and corrected time-series photometry of a counterpart candidate. Supporting Circulars: [GCN 43715](https://gcn.nasa.gov/circulars/43715), [GCN 44836](https://gcn.nasa.gov/circulars/44836).

## Large Binocular Telescope (LBT)

Detected the GRB 260310A counterpart and measured late-time optical photometry. Supporting Circulars: [GCN 44104](https://gcn.nasa.gov/circulars/44104).

## Las Cumbres Observatory 1 m telescopes at Cerro Tololo

Provided optical detections, multiband photometry, non-detections, and upper limits for transient counterparts. Supporting Circulars: [GCN 43842](https://gcn.nasa.gov/circulars/43842), [GCN 43904](https://gcn.nasa.gov/circulars/43904), [GCN 44079](https://gcn.nasa.gov/circulars/44079), [GCN 44441](https://gcn.nasa.gov/circulars/44441), [GCN 44695](https://gcn.nasa.gov/circulars/44695).

## Las Cumbres Observatory 1 m telescopes at McDonald Observatory

Detected optical counterparts, monitored fading, and provided calibrated upper limits. Supporting Circulars: [GCN 43750](https://gcn.nasa.gov/circulars/43750), [GCN 44328](https://gcn.nasa.gov/circulars/44328), [GCN 45274](https://gcn.nasa.gov/circulars/45274).

## Las Cumbres Observatory 1 m telescopes at Siding Spring Observatory

Discovered or detected optical counterparts and measured their brightness. Supporting Circulars: [GCN 44139](https://gcn.nasa.gov/circulars/44139), [GCN 44383](https://gcn.nasa.gov/circulars/44383).

## Las Cumbres Observatory 1 m telescopes at the South African Astronomical Observatory

Provided optical non-detections and upper limits for transient fields. Supporting Circulars: [GCN 43842](https://gcn.nasa.gov/circulars/43842), [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## Liverpool Telescope

Provided optical counterpart detections, multiband photometry, colors, and upper limits. Supporting Circulars: [GCN 43764](https://gcn.nasa.gov/circulars/43764), [GCN 43831](https://gcn.nasa.gov/circulars/43831), [GCN 43875](https://gcn.nasa.gov/circulars/43875), [GCN 44495](https://gcn.nasa.gov/circulars/44495), [GCN 44843](https://gcn.nasa.gov/circulars/44843).

## Lulin One-meter Telescope (LOT)

Measured transient and stellar-source photometry, an optical counterpart, and field upper limits. Supporting Circulars: [GCN 44081](https://gcn.nasa.gov/circulars/44081), [GCN 44301](https://gcn.nasa.gov/circulars/44301).

## MASTER-Kislovodsk

Surveyed an X-ray transient error region and reported optical upper limits. Supporting Circulars: [GCN 43803](https://gcn.nasa.gov/circulars/43803).

## MASTER-OAFA

Detected an optical GRB counterpart and reported wide-field optical upper limits. Supporting Circulars: [GCN 43803](https://gcn.nasa.gov/circulars/43803), [GCN 44127](https://gcn.nasa.gov/circulars/44127), [GCN 44455](https://gcn.nasa.gov/circulars/44455), [GCN 45123](https://gcn.nasa.gov/circulars/45123).

## MASTER-OAGH

Surveyed Fermi error regions and reported optical upper limits. Supporting Circulars: [GCN 44359](https://gcn.nasa.gov/circulars/44359), [GCN 44370](https://gcn.nasa.gov/circulars/44370), [GCN 45067](https://gcn.nasa.gov/circulars/45067).

## MASTER-SAAO

Contributed to an optical counterpart detection and reported a wide-field upper limit. Supporting Circulars: [GCN 45123](https://gcn.nasa.gov/circulars/45123), [GCN 45221](https://gcn.nasa.gov/circulars/45221).

## MASTER-Tavrida

Surveyed a Fermi error region and reported optical upper limits. Supporting Circulars: [GCN 44708](https://gcn.nasa.gov/circulars/44708).

## MDM 1.3 m telescope

Detected a GRB counterpart in the near-infrared J and Hs bands and measured its magnitudes. Supporting Circulars: [GCN 44589](https://gcn.nasa.gov/circulars/44589).

## Multi-channel Photometric Survey Telescope (Mephisto)

Obtained simultaneous six-band imaging and upper limits for GRB 260307B. Supporting Circulars: [GCN 43947](https://gcn.nasa.gov/circulars/43947).

## Nordic Optical Telescope (NOT)

Provided optical detections, multiband photometry, spectroscopy, and redshift measurements or limits. Supporting Circulars: [GCN 44336](https://gcn.nasa.gov/circulars/44336), [GCN 44514](https://gcn.nasa.gov/circulars/44514), [GCN 44902](https://gcn.nasa.gov/circulars/44902), [GCN 45329](https://gcn.nasa.gov/circulars/45329), [GCN 45340](https://gcn.nasa.gov/circulars/45340).

## Observatoire de Haute-Provence 1.93 m telescope (T193)

Provided optical/near-infrared imaging, spectroscopy, a galaxy redshift and classification, and GRB afterglow photometry. Supporting Circulars: [GCN 45085](https://gcn.nasa.gov/circulars/45085), [GCN 45338](https://gcn.nasa.gov/circulars/45338).

## OPD 0.6 m telescope

Provided an optical non-detection and upper limit for GRB 260706A. Supporting Circulars: [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## OPD 1.6 m telescope

Contributed optical monitoring that indicated possible rebrightening of GRB 260604C. Supporting Circulars: [GCN 44865](https://gcn.nasa.gov/circulars/44865).

## Palomar 1 m telescope (WINTER)

Provided near-infrared detections, non-detections, and J-band upper limits. Supporting Circulars: [GCN 44163](https://gcn.nasa.gov/circulars/44163), [GCN 44830](https://gcn.nasa.gov/circulars/44830), [GCN 45231](https://gcn.nasa.gov/circulars/45231), [GCN 45335](https://gcn.nasa.gov/circulars/45335), [GCN 45406](https://gcn.nasa.gov/circulars/45406).

## Palomar 60-inch telescope

Provided optical detections and late-time photometry through ZTF-related and targeted observations. Supporting Circulars: [GCN 44084](https://gcn.nasa.gov/circulars/44084), [GCN 44096](https://gcn.nasa.gov/circulars/44096), [GCN 44120](https://gcn.nasa.gov/circulars/44120).

## Remote Observatory Atacama Desert 14-inch telescope (ROAD)

Provided an optical non-detection and upper limit for GRB 260706A. Supporting Circulars: [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## Rubin Observatory (telescope not specified)

Supplied alert-stream detections and pre-event optical variability measurements for an X-ray transient candidate. Supporting Circulars: [GCN 44084](https://gcn.nasa.gov/circulars/44084).

## Samuel Oschin 48-inch Telescope

Discovered and monitored optical transients with ZTF and constrained a neutrino counterpart search. Supporting Circulars: [GCN 44084](https://gcn.nasa.gov/circulars/44084), [GCN 44120](https://gcn.nasa.gov/circulars/44120), [GCN 45099](https://gcn.nasa.gov/circulars/45099).

## Seisi/SLT 40 cm telescope at Lulin Observatory

Provided optical non-detections and calibrated upper limits for Einstein Probe transients. Supporting Circulars: [GCN 43761](https://gcn.nasa.gov/circulars/43761), [GCN 44772](https://gcn.nasa.gov/circulars/44772).

## Shajn 2.6 m telescope

Detected and measured the fading optical transient AT2026jpw. Supporting Circulars: [GCN 44353](https://gcn.nasa.gov/circulars/44353).

## SOAR Telescope

Provided optical imaging, photometry, upper limits, and evidence that a candidate counterpart was spurious. Supporting Circulars: [GCN 44898](https://gcn.nasa.gov/circulars/44898), [GCN 45105](https://gcn.nasa.gov/circulars/45105), [GCN 45189](https://gcn.nasa.gov/circulars/45189).

## TEC160FL telescope

Marginally detected and measured the optical afterglow of GRB 260421B. Supporting Circulars: [GCN 44402](https://gcn.nasa.gov/circulars/44402).

## Thai Robotic Telescope 0.7 m telescope at Cerro Tololo

Detected and localized an optical counterpart candidate to GRB 260511A. Supporting Circulars: [GCN 44533](https://gcn.nasa.gov/circulars/44533).

## TRAPPIST-South

Provided an optical non-detection and upper limit for GRB 260706A. Supporting Circulars: [GCN 45128](https://gcn.nasa.gov/circulars/45128).

## Two-meter Twin Telescope (TTT)

Contributed optical monitoring that indicated possible rebrightening of GRB 260604C. Supporting Circulars: [GCN 44865](https://gcn.nasa.gov/circulars/44865).

## UBAI AZT-22 telescope

Contributed optical monitoring that indicated possible rebrightening of GRB 260604C. Supporting Circulars: [GCN 44865](https://gcn.nasa.gov/circulars/44865).

## Xinglong 2.16 m telescope

Obtained optical spectroscopy that classified the EP260530a counterpart as a Galactic stellar flare. Supporting Circulars: [GCN 44782](https://gcn.nasa.gov/circulars/44782).

## Zeiss-1000 telescope

Provided optical detections and multiepoch photometry of high-energy transient counterparts. Supporting Circulars: [GCN 44563](https://gcn.nasa.gov/circulars/44563), [GCN 45396](https://gcn.nasa.gov/circulars/45396).

## Zwicky Transient Facility (telescope not specified)

Provided an archival pre-trigger non-detection constraining the onset of an optical transient. Supporting Circulars: [GCN 44737](https://gcn.nasa.gov/circulars/44737).

# Other Observing Facilities

## IceCube Neutrino Observatory

Detected and localized high-energy neutrino candidates and reported searches, non-detections, p-values, sensitivities, and fluence-like limits for additional events. Supporting Circulars: [GCN 43768](https://gcn.nasa.gov/circulars/43768), [GCN 44017](https://gcn.nasa.gov/circulars/44017), [GCN 44899](https://gcn.nasa.gov/circulars/44899), [GCN 45018](https://gcn.nasa.gov/circulars/45018), [GCN 45142](https://gcn.nasa.gov/circulars/45142).

# Ambiguities and normalization decisions

- The manifest contains exactly 250 Circulars. GCN 44869 is only a duplicate-submission notice and contributes no result. GCN 43981 computes an Amati-diagram position from values cited from earlier Circulars rather than reporting a new instrumental observation or reanalysis, so it contributes no facility entry.
- IPN is a coordination and triangulation network, not an observing instrument. For IPN Circulars, only the spacecraft instruments represented as participants in the new triangulation were counted; instruments mentioned only through earlier detection citations were excluded.
- Hosted instruments explicitly tied to the International Space Station in the corpus are grouped under that platform. MAXI is retained as the corpus-stated observatory in `MAXI/GSC`, because the supplied Circulars do not state its host platform.
- GECAM-B, the GRID nanosatellites, and MASS-Cube are spacecraft or space telescopes for which the contributing onboard instrument is not separately named in the corpus. GRID-09B, GRID-10B, and GRID-11B remain separate physical spacecraft.
- NuSTAR results are assigned to the named data-producing detector systems: the CsI anti-coincidence shields detected the bursts, while the CZT detectors supplied contemporaneous high-energy non-detections. AstroSat's CZT and CsI veto results remain grouped under their named parent scientific instrument, CZTI.
- Physical nodes are separated when the Circular identifies them: this applies to LCO, MASTER, VLT unit telescopes, GRANDMA members, and the two Kilonova-Catcher telescopes. GOTO, ATLAS, ZTF, Rubin, and the VLT retain a clearly marked unspecified-node or unspecified-unit entry when the relevant Circular does not identify a physical member.
- ATLAS-Teide is separate from the unspecified ATLAS entry. Newly reported archival ATLAS or ZTF constraints qualify, but catalog photometry, calibration surveys, templates, and results merely cited from earlier work do not.
- ZTF Circulars that explicitly say their observations were obtained with both the Samuel Oschin 48-inch and Palomar 60-inch telescopes count for both. A separate ZTF unspecified-telescope entry is used only for a Circular whose archival constraint cannot be assigned more narrowly from the corpus.
- ABObservatory Rosarno is retained as the narrowest stated observing identity in GCN 44067; no physical telescope is named. NOCTIS is treated as the collaboration rather than an additional facility.
- Cameras, spectrographs, filters, detector packages mounted on ground telescopes, data pipelines, catalogs, and collaborations are not separate telescope entries. The 40 cm Lulin telescope is kept as `SLT` because the corpus does not provide a consistent expansion of that acronym.
