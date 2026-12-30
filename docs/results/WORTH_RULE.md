# When is it worth shutting down around dangerous passes only?

> **Status:** recorded 2026-12-28 from clean commit `095940c` (`git_dirty: false`; 16 random orbits with 14 storms each, and polar satellites on 58 storms). Design and marks DL-213, outcome DL-214. **Three of four marks are met and one failed. A calculator that needs only the orbit and the restart time gives the share of storm time saved to within 0.018 on average, and the same yes or no as the simulator in 141 of 144 cases. The simpler one-line formula for near-polar orbits missed its mark: it is off by up to 0.041, where 0.03 was allowed, and always promises too much.** Owner review pending.

## Question

The earlier pages give the gain of per-pass protection for the orbits and restart times that were run ([`RESTART_TIMES.md`](RESTART_TIMES.md), [`OTHER_ORBITS.md`](OTHER_ORBITS.md)). Can a mission work out from its own orbit, radiation limit and restart time whether it is worth having?

## The rule

A satellite in low orbit meets storm protons only poleward of a magnetic edge. Between two dangerous passes lies a clear stretch. A shutdown around the passes saves that stretch, less the restart time.

- **The line**, for inclinations of 80 – 100° and an orbit of P minutes: clear stretch `G = P · 58.1 / 180 − 4`, share of the storm time saved `(G − W) / (P / 2)`, at least 0, with W the restart time in minutes. 58.1° is the mean edge of the past storms, 63.1°, less the 5° safety margin, and 4 min are the guard times.
- **The calculator**, for any inclination: a circular orbit in a tilted dipole field, over ten equally likely edges, with the look-ahead of an hour that the simulated protection uses.
- **Days saved:** the share times the days in a year at or above the instrument's limit.

Neither has a fitted number. The comparison is with a **shutdown for the whole storm**, as operators do it. The earlier pages compare with a baseline that knows its orbit an hour ahead, so their gains are other numbers.

    uv run python scripts/experiments/worth_rule.py --mission 525 97.5 --limit 20 --restart 15

gives: saves 25 % of a whole-storm shutdown, 3.7 days in an active year, worthwhile.

## Method

- **Test 1, simulator.** Sixteen orbits drawn at random (350 – 1 200 km, eight of 80 – 100° and eight of 45 – 80°), each with seven large and seven small storms drawn at random; limits of 8, 15, 30 and 60 pfu; restarts of 0 – 40 min. The project's own protection code decides when the instrument is on.
- **Test 2, real satellites.** The clear stretches that six polar satellites measured on the 58 storms below 100 pfu of DL-211.
- **Marks, set before the runs:**
  - **C:** the calculator is off by at most 0.02 on average and by at most 0.05 in 90 % of the cases.
  - **L:** near the poles the line is off by at most 0.03 at every restart up to 25 min.
  - **K:** with "worthwhile" meaning at least a tenth of the storm time saved, calculator and simulator agree in at least 95 % of the cases.
  - **R:** at 10, 20 and 40 pfu the measured median clear stretch lies within 3 min of the line's, without margin and guard.

## Result

| Mark | Needed | Found | |
|---|---|---|---|
| C | mean ≤ 0.02; ≤ 0.05 in 90 % | 0.0177; 94.4 % | met |
| **L** | ≤ 0.03 | **0.041** | **failed** |
| K | 95 % | 97.9 % | met |
| R | 35.7 ± 3 min | 36.8, 36.5, 36.3 min | met |

Share of the storm time saved:

| Orbit | Instant: simulator | calculator | line | 15 min: simulator | calculator | line |
|---|---|---|---|---|---|---|
| 1080 km, 95.0° | 0.56 | 0.55 | 0.57 | 0.28 | 0.27 | 0.29 |
| 1198 km, 82.3° | 0.56 | 0.55 | 0.57 | 0.28 | 0.28 | 0.30 |
| 935 km, 91.6° | 0.54 | 0.55 | 0.57 | 0.25 | 0.26 | 0.28 |
| 717 km, 98.4° | 0.56 | 0.56 | 0.56 | 0.25 | 0.26 | 0.26 |
| 572 km, 93.4° | 0.56 | 0.55 | 0.56 | 0.24 | 0.24 | 0.25 |
| 748 km, 83.7° | 0.55 | 0.56 | 0.57 | 0.24 | 0.26 | 0.26 |
| 1158 km, 87.7° | 0.54 | 0.55 | 0.57 | 0.26 | 0.27 | 0.30 |
| 564 km, 87.8° | 0.56 | 0.55 | 0.56 | 0.24 | 0.24 | 0.25 |
| 508 km, 78.1° | 0.58 | 0.58 | – | 0.26 | 0.26 | – |
| 1018 km, 45.9° | 1.00 | 0.99 | – | 0.99 | 0.99 | – |
| 1179 km, 70.8° | 0.62 | 0.63 | – | 0.36 | 0.38 | – |
| 725 km, 62.3° | 0.78 | 0.79 | – | 0.60 | 0.62 | – |
| 756 km, 51.5° | 0.95 | 0.97 | – | 0.90 | 0.94 | – |
| 435 km, 57.4° | 0.89 | 0.87 | – | 0.77 | 0.75 | – |
| 427 km, 71.3° | 0.64 | 0.66 | – | 0.34 | 0.38 | – |
| 562 km, 68.8° | 0.69 | 0.70 | – | 0.44 | 0.46 | – |

1. **Mark L failed** on two of the eight near-polar orbits, at 935 and 1 158 km. On all eight the line promises too much, by 0.018 on average.
2. **Near the poles the cutoff holds.** On all eight near-polar orbits per pass still saves 0.025 to 0.089 at 25 min and nothing at 30 min.
3. **The calculator leans the same way,** by 0.013 on average. Its largest error is 0.072, at 51.5° with a 40-minute restart. As expected the largest lies below 65°, but the next orbit, with 0.057, is at 71.3°.
4. **All three wrong calls are one orbit,** 427 km and 71.3°, with restarts of 30 min or more: the calculator says 0.12 to 0.13, the simulator 0.07 to 0.08. Most of the 144 cases are far from the threshold and easy to call.

## Why the line failed *(added after the result; not a test)*

The line takes the edge as an angle on the ground. The same field line lies closer to the magnetic equator higher up, so a higher orbit reaches the edge sooner. At 1 158 km the edge of 58.1° is met at about 55°. With the edge moved by the dipole formula, and still nothing fitted, the largest error falls from 0.041 to 0.025 and the mean from 0.018 to 0.010, now mostly on the cautious side. This was found on the same runs, so **it does not turn the mark into a pass.** The calculator has the effect already and is the one to use.

## Two things to know about the marks that passed *(added after the result)*

- **Mark C is met narrowly, and for both kinds of storm together.** On large storms alone the mean error is 0.0197, on small ones alone 0.0228, just over the mark's figure. The ten edges come from the 49 large storms, among which the seven of each orbit were drawn. So the small storms are the stricter test.
- **Mark R rests mostly on 10 pfu.** There, 23 storms give 1 755 stretches, with a median of 36.3 to 37.3 min when the storms are resampled. At 20 pfu there are 10 storms (35.5 to 42.1 min). At 40 pfu there are four, one of which gives half of the stretches, and the range of 35.2 to 50.4 min reaches beyond the mark.

## What the satellites add

On these small storms the satellites measured danger in only 7, 4 and 1 % of the time at or above 10, 20 and 40 pfu at GOES. By geometry alone they were poleward of the mean edge for about 30 %. Much of this difference is the channel: the satellites counted protons above 16 MeV, the limits are for protons above 10 MeV, and over the polar caps the flux above 10 MeV is typically 2 to 4 times the other. *(Corrected 2026-12-30: ratios to GOES at 10 MeV that stood here for a few hours are withdrawn. They took off too little for cosmic rays and nothing for fast protons through the detector's walls, so they read high. With both repaired, five satellites gave medians of 0.91 to 1.17 of GOES-16 in four other weak events, DL-240.)* A shutdown that followed the channel above 16 MeV could have saved 0.77 of the time at 10 pfu with a 15-minute restart, if it had known the danger beforehand and kept no margin. The rule describes a protection that trusts the GOES reading and keeps its margins. It does not say how much danger there is.

## What follows

- **A mission can estimate its gain from its orbit and restart time.** For near-polar orbits the restart must be well below about 25 min, whatever the radiation limit: the share saved was nearly the same at all four limits. The limit decides how many days a year it matters.
- **The days are on the low side.** A shutdown lasted 1.16 times the time above the limit, 1.12 times on large storms and 1.40 on small ones.
- **What is not claimed.** The idea is not new. PolarLight switched off around risky passes and used only windows above 15 min ([arXiv 2009.00933](https://arxiv.org/abs/2009.00933)), and break-even times are standard in power management. Our search found no such rule for proton storms, but two older sources that may hold one could not be opened (Stassinopoulos and King 1974; Colosimo 2022). *(Added 2026-12-30:)* the 1972 NASA report behind the first of them could be read ([Stassinopoulos and King, TM X-70433](https://ntrs.nasa.gov/citations/19730022037)). It maps the share of a mission that a circular orbit spends outside a fixed cutoff shell, by altitude and inclination: for a shell of L = 5, none below about 50° under 1000 km, and "approximately 26%" at 200 km to "approximately 32%" at 1000 km for a polar orbit (page 16). It is used there to scale the protons of a mission, and holds no rule for switching a payload off or for a restart time. The journal version of 1974 has still not been read.

## Limits

- Circular orbits, a centred dipole, one edge for all particle energies.
- The South Atlantic is left out. An instrument that must also stay off there saves less ([`WIDER_ZONE.md`](WIDER_ZONE.md)).
- Test 1 shares the model of the edge with the rule. It tests the simplifications, not the physics. Only test 2 is independent of it, and it tests the clear stretch, not the share saved.
- The storm record starts at 10 pfu, so days cannot be given for lower limits. Flux is not dose.

## Reproduce

    uv run python scripts/experiments/worth_rule.py --out <dir>    # about 2.5 h, 1 worker

The satellite files come from `scripts/experiments/wider_zone.py --fetch`. Files: [`worth_rule.csv`](worth_rule.csv) (shares by orbit and restart), [`worth_rule_runs.csv`](worth_rule_runs.csv) (time off by storm and limit), [`worth_rule_satellites.csv`](worth_rule_satellites.csv) (measured stretches), [`worth_rule_meta.json`](worth_rule_meta.json) (marks). `tests/unit/test_worth_rule.py` decides the marks again from the tables.
