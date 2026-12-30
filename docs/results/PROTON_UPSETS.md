# Upsets by single protons in a storm

> **Status:** recorded 2026-12-30 from clean commit `f661114` (`git_dirty: false`). Design and marks DL-236, outcome DL-237. **The study does not answer its question. The check against real memories in orbit failed at both thicknesses:** beside an ordinary day in the radiation belt, the method makes a storm day 3.9 times (behind 10 mm of aluminium) and 2.5 times (20 mm) heavier than the recorders of OrbView-2 did, where a factor of 2 was allowed. So nothing is said here on whether a storm matters beside the belt. A second check, against GOES-18, failed for one of 16 cases, which gets no number. For the other 15 the number of upsets per storm is given. In a typical large storm it is about one or less for all parts but two commercial memories. Owner review pending.

## Question

A single proton can flip a bit or crash a computer, but only while the part is powered. [`SHIELD_DOSE.md`](SHIELD_DOSE.md) found total dose a weak reason to switch a payload off behind 10 mm of aluminium or more. Are such upsets a better one? How many does a storm bring to a real part, compared with an ordinary day in the belt over the South Atlantic?

## Method

- **One proton** slows down in 10 or 20 mm of aluminium, as in [`SHIELD_DOSE.md`](SHIELD_DOSE.md), and meets the part with the energy it has left. The part's published cross-section at that energy is the chance of an upset.
- **Eight parts,** each read at its source ([`parts.csv`](../../configs/data/upsets/parts.csv)): three memories that are also upset by the track of a slow proton itself, ESA's SEU monitor, two memories of an FPGA, and two small computers running Linux, for which an upset is a crash. With two thicknesses that makes 16 cases.
- **Storms:** the proton counts of [`POWERED_DOSE.md`](POWERED_DOSE.md), measured by POES and MetOp satellites at about 840 km. Three ranges of energy get one fixed weight each. The weights were chosen on 46 made-up spectra.
- **Marks, fixed before any result:**
  - **R:** on 58 published storm spectra the weights are right within 30 % behind 10 mm and 50 % behind 20 mm, for at least 90 % of the spectra.
  - **G:** over the polar caps in the 14 storms of 2023 – 2026 the upsets agree with those from the energy bands of GOES-18: the median ratio within a factor of 1.5, at least 80 % of the storms within a factor of 2.
  - **L:** on 7 storm days of 2000 and 2001 the extra bit flips in the recorders of OrbView-2 ([Ladbury 2013, NASA](https://nepp.nasa.gov/files/24662/Ladbury_2013_n224_SSR%20Update.pdf)), in days of its ordinary belt flips, agree with the method within a factor of 2 in the median.
  - **D:** at least 5 of the 7 days lie within a factor of 1.5 of that median.
  - **A case that fails R or G gets no number. A thickness that fails L or D gets no comparison with the belt.** The script reads the recorded marks and writes nothing that they forbid.

## Does the method work?

**Against real memories in orbit: no.** Extra flips of a day, in ordinary belt days at 705 km:

| Day | Flown | 10 mm: method | ratio | 20 mm: method | ratio |
|---|---|---|---|---|---|
| 2000-07-14 | 6.1 | 14.8 | 2.4 | 12.4 | 2.0 |
| 2000-07-15 | 2.6 | 11.5 | 4.3 | 6.7 | 2.5 |
| 2000-11-09 | 6.1 | 21.6 | 3.5 | 16.8 | 2.7 |
| 2001-04-15 | 1.7 | 1.6 | 0.9 | 1.5 | 0.9 |
| 2001-09-25 | 0.9 | 3.7 | 3.9 | 2.6 | 2.7 |
| 2001-11-05 | 2.0 | 8.1 | 4.1 | 5.3 | 2.7 |
| 2001-11-06 | 2.0 | 8.3 | 4.0 | 5.2 | 2.5 |
| **Median (L)** | | | **3.95: failed** | | **2.55: failed** |
| **Days within a factor of 1.5 of it (D)** | | | 5 of 7: met | | 6 of 7: met |

The method ranks the days about as the recorders did, but puts the storms too high beside the belt. Heavy ions flip bits too and are missing from the method, so with them the gap would be wider.

**Against the published spectra and GOES-18:** R is met in all 16 cases, G in 15.

| Part | | R: spectra within the error | largest error | G: median ratio to GOES-18 | storms within a factor of 2 | |
|---|---|---|---|---|---|---|
| Research memory at 0.3 V, 32 kbit | 10 mm | 100 % | 11 % | 0.74 | 14 of 14 | both met |
| | 20 mm | 100 % | 49 % | 0.69 | 8 of 9 | both met |
| Cypress memory, 16 Mbit | 10 mm | 100 % | 10 % | 0.74 | 14 of 14 | both met |
| | 20 mm | 100 % | 44 % | 0.73 | 9 of 9 | both met |
| ISSI memory, 32 Mbit | 10 mm | 100 % | 9 % | 0.74 | 14 of 14 | both met |
| | 20 mm | 100 % | 46 % | 0.71 | 9 of 9 | both met |
| ESA's SEU monitor, 16 Mbit | 10 mm | 100 % | 20 % | 0.85 | 9 of 9 | both met |
| | 20 mm | 100 % | 18 % | 1.05 | 6 of 6 | both met |
| FPGA, block memory, 38.9 Mbit | 10 mm | 100 % | 16 % | 0.86 | 9 of 9 | both met |
| | 20 mm | 100 % | 8 % | 0.95 | 6 of 6 | both met |
| FPGA, configuration memory, 202 Mbit | 10 mm | 97 % | 33 % | 1.00 | 6 of 6 | both met |
| | 20 mm | 92 % | 58 % | **0.54** | 5 of 9 | **G failed** |
| Raspberry Pi Zero 2 W | 10 mm | 100 % | 20 % | 0.81 | 9 of 9 | both met |
| | 20 mm | 100 % | 15 % | 0.88 | 7 of 7 | both met |
| NXP i.MX 8M Plus | 10 mm | 100 % | 24 % | 0.81 | 9 of 9 | both met |
| | 20 mm | 100 % | 13 % | 0.89 | 7 of 7 | both met |

A storm is left out of G where the background of cosmic rays would bring more upsets than the storm, so some cases rest on 6 storms.

## Result

**Upsets of a part that stays on for the whole storm,** at about 840 km. "By slow protons" is the share of protons with less than 20 MeV left at the part, from the second count below.

| Part | | Large storm, median of 44 | Largest, July 2000 | By slow protons |
|---|---|---|---|---|
| Cypress memory, 16 Mbit | 10 mm | 64 | 7 000 | 95 % |
| | 20 mm | 10 | 1 100 | 91 % |
| ISSI memory, 32 Mbit | 10 mm | 31 | 3 400 | 96 % |
| | 20 mm | 4.9 | 500 | 93 % |
| ESA's SEU monitor, 16 Mbit | 10 mm | 0.93 | 98 | 0 % |
| | 20 mm | 0.51 | 52 | 0 % |
| Research memory at 0.3 V, 32 kbit | 10 mm | 0.47 | 52 | 96 % |
| | 20 mm | 0.074 | 7.3 | 93 % |
| FPGA, block memory, 38.9 Mbit | 10 mm | 0.17 | 18 | 5 % |
| | 20 mm | 0.084 | 8.5 | 3 % |
| FPGA, configuration memory, 202 Mbit | 10 mm | 0.0055 | 0.56 | 1 % |
| | 20 mm | *no number: G failed* | | |
| Raspberry Pi Zero 2 W *(crashes)* | 10 mm | 0.015 | 1.4 | 31 % |
| | 20 mm | 0.0049 | 0.49 | 23 % |
| NXP i.MX 8M Plus *(crashes)* | 10 mm | 0.0013 | 0.13 | 10 % |
| | 20 mm | 0.00052 | 0.052 | 7 % |

1. **Whether that is much beside the belt stays open.** By the design a storm "matters" if it brings as many upsets as 8 ordinary belt days. With L failed, no storm is held against that rule for any part.
2. **Proton crashes of the two computers are rare.** One Raspberry Pi would crash about once in 70 typical large storms behind 10 mm, and once or twice in the largest.
3. **The three memories that slow protons upset have the least certain numbers.** More than nine tenths of their upsets come from slow protons, and there published methods disagree. The source of these cross-sections finds 4 to 12 times more slow upsets by two other methods than this one does, for two of the memories, and 1 to 6 times for Cypress. The median storm would then bring 4 to 11 times the upsets of the research and ISSI memories, and 1 to 6 times those of Cypress.
4. **GOES-18 gives more.** For most cases the counts give 0.7 to 0.9 of its upsets. If GOES is right, the median storm brings 87 flips instead of 64 to the Cypress memory behind 10 mm, and 0.018 crashes instead of 0.015 to the Raspberry Pi.
5. **Switched off for the storm or per pass** (this follows from [`POWERED_DOSE.md`](POWERED_DOSE.md), so it is no finding): on the 18 large test storms the conventional shutdown lets 0.09 to 0.18 % of a storm's upsets through at 10 pfu and 2.5 to 3.8 % at 200 pfu. Per pass adds at most 0.12 %. That holds only with the wider zone closed over the South Atlantic. What happens without it is not given, because it is a comparison with the belt.

**The worst single day of each storm cannot be given.** The recorded counts are sums over 8 days. Upsets by day exist only for the 8 days used in L and D ([`proton_upsets_days.csv`](proton_upsets_days.csv)). They were chosen by what NASA's report prints and are not each storm's worst.

**Expected beforehand, and wrong in four of five points:** R was expected to fail for the FPGA's configuration memory and is met. G was expected to be met everywhere and failed there behind 20 mm. L was expected to be met behind 20 mm and failed. D was expected to fail behind 10 mm and is met, just. The likely answer *rarely* was not reached.

## Found after the result, without a mark

- **Thicker walls around the recorders would explain the gap.** Their shield is not published. In the second count the median ratio falls to 1.4 behind 30 mm and 0.9 behind 40 mm. This does not turn L into a pass: a wrong method and a thick wall look the same here.
- **The height of the belt does not explain it.** The mark scales the belt from about 840 to 705 km with a published growth. The project's own belt map gives a weaker belt at 705 km, which makes the ratio larger: 3.2 instead of 2.4 behind 20 mm in the second count.
- **What the recorders counted, without this method.** The storm days that the report prints, in ordinary belt days. The last two columns assume that a storm brings the same at each height. The range comes from the two ways to scale the belt, the published growth and the belt map:

  | Days | At 705 km, flown | At 840 km | At the formation's 525 km |
  |---|---|---|---|
  | 14 and 15 July 2000 | 8.7 | 3.9 to 5.3 | 17 to 39 |
  | 9 and 10 November 2000 | 6.3 | 2.8 to 3.8 | 12 to 28 |
  | 5 and 6 November 2001 | 4.0 | 1.8 to 2.4 | 8 to 18 |

  A belt day at 525 km is only 0.10 to 0.31 of one at 840 km. **So a storm weighs three to ten times more beside the belt at 525 km.** That holds for every comparison with a belt day made at 840 km, also on earlier pages. The map counts protons above 16 MeV; faster ones may change differently with height.

## A second count

A separate script that shares no code with the first ([`proton_upsets_recount.py`](../../scripts/experiments/proton_upsets_recount.py)) uses no weights. It lays a smooth spectrum through the counts above 35 and 70 MeV of each storm. Three storms have too few counts above 70 MeV for that and are left out on both sides. For the median of the other 41 storms:

| Part | 10 mm: second count | first | 20 mm: second count | first |
|---|---|---|---|---|
| Cypress memory | 74 | 68 | 21 | 13 |
| ISSI memory | 36 | 33 | 10 | 6.4 |
| Research memory | 0.54 | 0.50 | 0.15 | 0.096 |
| ESA's SEU monitor | 1.3 | 1.1 | 0.54 | 0.63 |
| FPGA, block memory | 0.26 | 0.21 | 0.10 | 0.10 |
| FPGA, configuration memory | 0.0051 | 0.0068 | — | — |
| Raspberry Pi Zero 2 W | 0.022 | 0.019 | 0.0059 | 0.0056 |
| NXP i.MX 8M Plus | 0.0022 | 0.0017 | 0.00061 | 0.00060 |

They agree within a third behind 10 mm. **Behind 20 mm the second count is about 1.6 times higher for the three memories upset by slow protons.** The first count is probably too low there. For L it gives 5.6 and 2.4 instead of 3.9 and 2.5, which fails at both thicknesses as well.

## What this means for a user

- **This page gives no reason to switch off, and no reason not to.** The test that would have allowed an answer failed.
- **Use the numbers for scale only,** and for the three memories upset by slow protons not even for the first digit.
- **Protons are not the whole danger.** NASA's report on CALIPSO names heavy ions as the reason for its shutdowns ([`CALIPSO_SHUTDOWNS.md`](CALIPSO_SHUTDOWNS.md)). Nothing in this project covers them.

## Limits

- **Protons only.** No heavy ions, neutrons or electrons, and no damage that stays.
- **A point inside a sphere of one metal,** 10 or 20 mm thick. A real part sits behind walls of different thickness.
- **One sample of each part,** tested by others, and many points are read off figures, within about 10 %. The Cypress memory was tested with its error correction off.
- **The computers were tested from 20 to 58 MeV only.** Outside that range the last value is kept. So at least 7 to 31 % of their crashes rest on the guess that slower protons do as much as those of 20 MeV.
- **The flips of OrbView-2 are read off figures,** and four fifths of its ordinary flips are taken as the belt's.
- **Hindsight:** D was not blind, as DL-236 says.
- **NOAA-18's last days** (the audit's point on DL-229) change nothing here: without that satellite every G has the same outcome. The filter for electrons has no effect either, because the lowest channel has weight 0 in all cases.

## Reproduce

    uv run python scripts/experiments/shield_dose.py --fetch
    uv run python scripts/experiments/proton_upsets.py --out <dir> --weights
    uv run python scripts/experiments/proton_upsets.py --out <dir> --orbit --workers 2
    uv run python scripts/experiments/proton_upsets.py --out <dir> --goes --workers 2
    uv run python scripts/experiments/proton_upsets.py --out <dir> --upsets
    uv run python scripts/experiments/proton_upsets_recount.py <dir>

The first start of `--orbit` stopped with an import error before any result; the path was repaired and the run repeated. The satellite files are those of DL-180 and DL-228.

Files: [`proton_upsets_published.csv`](proton_upsets_published.csv) (R), [`proton_upsets_goes.csv`](proton_upsets_goes.csv) (G), [`proton_upsets_orbit.csv`](proton_upsets_orbit.csv) and [`proton_upsets_orbit_counts.csv`](proton_upsets_orbit_counts.csv) (L and D), [`proton_upsets_storms.csv`](proton_upsets_storms.csv) (upsets by storm and limit; the columns on the belt are empty because L failed), [`proton_upsets_days.csv`](proton_upsets_days.csv), [`proton_upsets_recount.json`](proton_upsets_recount.json); four with a `_meta.json`. `tests/unit/test_proton_upsets.py` decides the marks again from the tables.
