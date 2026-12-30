# Protons met with the power on

> **Status:** recorded 2026-12-29 from clean commit `3ebb3bf` (`git_dirty: false`). Design and marks DL-226, outcome DL-227. **All three marks are met.** On 18 large storms that had no part in setting the marks, per-pass protection adds at most 0.13 % of a storm's protons to those met with the power on, and at most 1.35 % on any storm strong enough to count. That is less than the conventional shutdown itself lets through. **Over the South Atlantic this needs the wider closed zone:** without a zone, per pass adds 3.6 ordinary days of belt protons per storm at 10 pfu. These are counts, not dose. Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

## Question

Every other result counts time above a flux limit. Some parts are harmed by what builds up instead, and some of those more while they are powered. Switching off keeps no proton out, so every kind of protection takes the same total. They differ in what arrives with the power on. Per pass switches payloads on again near the equator during a storm, and the most energetic protons, which matter most behind a shield, reach nearest to the equator. How much does that add?

## Method

- **Measured, not modelled.** The omnidirectional detectors of the POES and MetOp satellites above 16, 35 and 70 MeV, at 807 – 870 km. Each satellite is flown through each storm twice: with the conventional shutdown, its alarm replayed for limits of 10, 20, 40, 50, 100 and 200 pfu, and with per pass, which adds what its rule clears on the satellite's own track.
- **Net of the cosmic background,** measured by the same satellite in the quiet hours of the same week. Where a week has too few quiet hours (5 of the 56 satellite-storms), the fixed background of [`POLAR_CHECK.md`](POLAR_CHECK.md) is used.
- **An upper value.** Cosmic rays weaken after a storm, which can hide a small excess. The marks therefore add up only the 80-s blocks that lie above the background. Noise alone makes this larger than 0.
- **The belt** over the South Atlantic is kept apart and given in *belt days*, the counts of an ordinary quiet day there. Three cases: no closed zone, the zone of the belt map ([`RADIATION_BELT.md`](RADIATION_BELT.md)), and the wider zone closed during alarms ([`WIDER_ZONE.md`](WIDER_ZONE.md)).
- **Storms.** The marks were set on the 26 large storms of even years and tested on the 18 of odd years. The 58 smaller storms of DL-207 are reported without a mark.

## Result

| Mark, set before the test | Allowed | Found | |
|---|---|---|---|
| **S** Added with the power on, share of all storm protons, at each energy and limit | 1 % | at most 0.130 % (70 MeV, 10 pfu) | met |
| **W** The same on every storm with 10⁶ counts or more | 5 % | at most 1.35 % (20 May 2013, 70 MeV, 10 pfu) | met |
| **B** Belt counts added with the wider zone, against those added without a zone, 10 to 40 pfu | a tenth | none at any energy | met |

Storm protons met with the power on, as a share of all that arrived, 18 large test storms:

| Limit | > 16 MeV: conventional | per pass adds, upper value | > 35 MeV: conventional | per pass adds | > 70 MeV: conventional | per pass adds |
|---|---|---|---|---|---|---|
| 10 pfu | 0.13 % | 0.021 % | 0.12 % | 0.043 % | 0.18 % | 0.130 % |
| 20 pfu | 0.35 % | 0.019 % | 0.28 % | 0.038 % | 0.30 % | 0.110 % |
| 40 pfu | 0.59 % | 0.018 % | 0.49 % | 0.035 % | 0.59 % | 0.098 % |
| 50 pfu | 0.71 % | 0.018 % | 0.63 % | 0.034 % | 0.85 % | 0.094 % |
| 100 pfu | 1.51 % | 0.017 % | 1.34 % | 0.031 % | 1.85 % | 0.079 % |
| 200 pfu | 3.37 % | 0.015 % | 3.22 % | 0.025 % | 4.48 % | 0.055 % |

Belt protons met with the power on, in ordinary belt days per satellite and storm (window of 8 days; above 16 MeV, the other energies agree within 0.02):

| Limit | Conventional | Per pass adds: no zone | belt map's zone | wider zone during alarms |
|---|---|---|---|---|
| 10 pfu | 3.98 | 3.61 | 0.014 | 0.000 |
| 20 pfu | 4.70 | 2.89 | 0.016 | 0.000 |
| 40 pfu | 5.10 | 2.50 | 0.020 | 0.000 |
| 200 pfu | 6.39 | 1.20 | 0.047 | 0.000 |

1. **Away from the South Atlantic, per pass adds almost nothing,** at every energy. What the conventional shutdown lets through before its alarm and after it is larger at every limit and energy, by a factor of 1.4 in the closest case (70 MeV, 10 pfu).
2. **Most of the added share is noise.** Above 70 MeV the upper value comes to about 1 000 counts per day switched off, on weak storms (992) and strong ones (979) alike. The plain sum, which noise does not inflate, is at most 0.010 % at any energy and limit, and below 0 above 70 MeV.
3. **The belt matters more than the storm.** A large storm brings 13.2, 4.2 and 1.3 ordinary belt days of protons above 16, 35 and 70 MeV. Without a closed zone, per pass at 10 pfu would add 3.6 belt days with the power on. Above 70 MeV that is almost three times the whole storm. The conventional shutdown skips those passes by accident. A payload that works through the belt on ordinary days meets the same there every day. *(Added 2026-12-30, DL-239:)* all this is for about 840 km. At 525 km the belt has only a tenth to a third as many protons, so there a large storm is worth about three to ten times as many belt days.
4. **The belt map's zone is nearly enough for this,** and the wider zone leaves nothing.
5. **Smaller storms (no mark):** on the 58 storms that peak below 100 pfu the upper value stays within 0.52 % above 16 MeV, but at 10 pfu it is 1.5 % above 35 MeV and 6.4 % above 70 MeV, **more than the 1 % allowed for large storms**. It is again about 1 100 counts per day switched off, over totals that are far smaller, and the plain sums at 10 pfu are below 0 at all three energies. A real excess of a few per cent above 70 MeV could not be told from this noise. The conventional shutdown lets through 20 to 47 % of these storms' protons at 10 pfu, because its alarm is on for only 1.2 of the 8 days. The script prints mark S as failed for this set; it was not a mark there (DL-226).
6. **Expected beforehand:** all three marks met, which holds, and January 2005 as the hardest case, which does not. Its very fast protons add 0.08 % above 70 MeV. The largest shares are on weak storms, where the noise weighs most.

## Limits

- **Counts are not dose.** No shield, no part and no damage is modelled, and nothing here says how much the power matters for any real part. *(Added 2026-12-29:)* [`SHIELD_DOSE.md`](SHIELD_DOSE.md) turns the counts into dose behind 10 and 20 mm of aluminium: the shares stay as small (DL-233).
- **Mark W leaves out weak storms:** 1, 4 and 7 of the 18 at 16, 35 and 70 MeV have fewer than 10⁶ counts. Their upper values reach 1.2 %, 3.1 % and 52 %. Together their plain sums are below 0, so this is noise over a small total, but an excess of that size could not be ruled out on them one by one.
- **Mark B is nearly bound to hold,** because the wider zone was drawn to cover the belt. It shows that the zone does so for energetic protons as well.
- **The large test storms were seen before** as danger times above 16 MeV (DL-181, DL-225). Their counts above 35 and 70 MeV were new.
- **Above 16 MeV,** counts that only electrons can explain are left out, by the filter of [`POLAR_CHECK.md`](POLAR_CHECK.md). *(Added 2026-12-29:)* a comparison with GOES-18 shows that it also drops real protons in storms of slow protons, so the counts above 16 MeV are too low there. Those above 35 and 70 MeV are not affected (DL-233).
- **Height.** The satellites flew at 807 – 870 km, the formation at 525 km, where the belt is weaker.
- **An early warm-up is not covered.** There the payload is powered inside the danger zone on purpose ([`EARLY_WARMUP.md`](EARLY_WARMUP.md)), so these shares do not apply to it.

## Reproduce

    uv run python scripts/experiments/powered_dose.py --out <dir> --set choose
    uv run python scripts/experiments/powered_dose.py --out <dir> --set large
    uv run python scripts/experiments/powered_dose.py --out <dir> --set small

The first and last took 14 and 17 min side by side, with 4 and 7 workers; the second about 6 min with 4, without the time that the laptop slept.

Files: [`powered_dose_large.csv`](powered_dose_large.csv) (test), [`powered_dose_choose.csv`](powered_dose_choose.csv), [`powered_dose_small.csv`](powered_dose_small.csv), counts by storm, satellite, energy and limit, each with its `_meta.json`. The satellite files are those of DL-180 and DL-211.
