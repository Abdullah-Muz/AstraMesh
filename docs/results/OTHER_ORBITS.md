# How fast a payload must restart, on other orbits

> **Status:** recorded 2026-12-27 from clean commit `09cea58` (`git_dirty: false`; replay of 49 storms on eight orbits, 8 full simulations). Design and marks DL-204, outcome DL-205. **All three marks are met. On seven of the eight orbits per-pass protection is worth having for payloads that restart within 15 to 20 min, and from 25 min almost nothing is left on any of them. At 51.6° storms cost so little that it is barely worth having even without a warm-up.** Owner review pending. A calculator for other missions: [`WORTH_RULE.md`](WORTH_RULE.md) (DL-214).

## Question

With limits near those at which a real payload was switched off, per-pass protection is worth having for payloads that restart within 20 min ([`RESTART_TIMES.md`](RESTART_TIMES.md)). That was one orbit, 525 km and 97.5°. Does it hold on others?

## Method

- **Replay** (`scripts/experiments/other_orbits.py`): as in `RESTART_TIMES.md`, with a fifth of the limits (20 / 20 / 10 / 40 pfu), the 49 past storms and warm-ups of 0 to 180 min. Only the height, inclination and node of the orbit change. The four spacecraft stay 20 km apart.
- **Check:** the present orbit repeats the recorded rows of `RESTART_TIMES.md` exactly.
- **Full simulations** (B3 + timeout, 15 min): 700 km and 51.6°, the storms of October 2003 and January 2012, baseline and per pass.
- **"Worth having"** is the rule of DL-202: the 95 % interval of the gain over the baseline lies above 0, the mean gain is at least 0.02, and no spacecraft has more unprotected hazard.
- **Marks, set before the runs:**
  - **H:** no spacecraft on any orbit and storm has more unprotected hazard per pass than with the baseline, at any warm-up.
  - **N:** on the four other near-polar orbits (400 km, 700 km, the other node, 82°) per pass is worth having at 5 and at 15 min.
  - **C:** every simulation comes within 0.02 of the quiet value of the best assignment, with duplicates charged, and its time off and hazard equal the replay's.

The regions that a spacecraft can observe change with the orbit. Compare the gains within an orbit, not the science between orbits.

## Result

Gain of per pass over the baseline, as a share of the quiet science [95 % interval], by warm-up:

| Orbit | None | 5 min | 15 min | 20 min | 25 min | Longest warm-up worth having |
|---|---|---|---|---|---|---|
| **525 km, 97.5° (as before)** | +0.133 [+0.112, +0.154] | +0.127 [+0.107, +0.146] | +0.069 [+0.058, +0.079] | +0.031 [+0.026, +0.036] | +0.007 [+0.006, +0.009] | 20 min |
| 400 km, 97.0° | +0.134 [+0.113, +0.155] | +0.127 [+0.107, +0.147] | +0.067 [+0.057, +0.078] | +0.020 [+0.016, +0.024] | +0.008 [+0.006, +0.010] | 15 min |
| 700 km, 98.2° | +0.133 [+0.112, +0.154] | +0.126 [+0.106, +0.146] | +0.069 [+0.058, +0.080] | +0.035 [+0.030, +0.041] | +0.007 [+0.006, +0.009] | 20 min |
| 525 km, 97.5°, node 90° away | +0.134 [+0.113, +0.155] | +0.128 [+0.108, +0.148] | +0.069 [+0.058, +0.080] | +0.031 [+0.026, +0.037] | +0.008 [+0.006, +0.010] | 20 min |
| 525 km, 82° | +0.133 [+0.112, +0.154] | +0.121 [+0.103, +0.140] | +0.063 [+0.054, +0.073] | +0.017 [+0.014, +0.019] | +0.002 [+0.001, +0.003] | 15 min |
| 525 km, 70° | +0.095 [+0.079, +0.111] | +0.088 [+0.073, +0.102] | +0.049 [+0.041, +0.057] | +0.028 [+0.023, +0.032] | +0.010 [+0.008, +0.012] | 20 min |
| 525 km, 60° | +0.070 [+0.058, +0.083] | +0.062 [+0.051, +0.072] | +0.032 [+0.026, +0.038] | +0.020 [+0.016, +0.023] | +0.003 [+0.002, +0.004] | 15 min |
| 525 km, 51.6° | +0.020 [+0.011, +0.029] | +0.019 [+0.011, +0.027] | +0.012 [+0.007, +0.017] | +0.010 [+0.007, +0.014] | +0.002 [+0.001, +0.003] | none; only without one |

What storms do on each orbit, without a warm-up (hours are spacecraft-hours per storm):

| Orbit | Kept, baseline | Kept, per pass | In danger (h) | Off, baseline / per pass (h) | Typical clear stretch | Unprotected if the true edge lay 3° nearer the equator, baseline / per pass (h) |
|---|---|---|---|---|---|---|
| **525 km, 97.5° (as before)** | 0.683 | 0.817 | 81.2 | 313 / 137 | 27 min | 0.16 / 0.16 |
| 400 km, 97.0° | 0.683 | 0.817 | 80.6 | 313 / 137 | 26 min | 0.11 / 0.11 |
| 700 km, 98.2° | 0.683 | 0.816 | 81.8 | 313 / 137 | 28 min | 0.14 / 0.14 |
| 525 km, 97.5°, node 90° away | 0.683 | 0.817 | 81.2 | 313 / 137 | 27 min | 0.14 / 0.14 |
| 525 km, 82° | 0.682 | 0.815 | 80.8 | 313 / 136 | 27 min | 0.16 / 0.16 |
| 525 km, 70° | 0.736 | 0.831 | 51.8 | 257 / 101 | 30 min | 3.24 / 3.24 |
| 525 km, 60° | 0.840 | 0.910 | 23.5 | 152 / 54 | 443 min | 1.78 / 1.78 |
| 525 km, 51.6° | 0.968 | 0.988 | 3.1 | 27 / 9 | 940 min | 4.24 / 4.24 |

The typical clear stretch is the length up to which half of all clear time lies.

**Marks:** H, N and C are met. Six of the 8 simulations equal the best assignment, the largest shortfall is 0.0029, and nothing was observed twice.

1. **Height and node hardly matter.** On the near-polar orbits the gain at 15 min is +0.063 to +0.069.
2. **The longest warm-up worth having is 15 or 20 min on seven orbits.** The difference between the two is small: at 20 min the gain on 400 km (+0.0198) and at 60° (+0.0196) falls just short of the 0.02 that was set.
3. **From 25 min at most about a tenth of the gain is left,** on every orbit.
4. **At 51.6° there is little to gain.** Storms cost 3 % of the science there, and 21 of the 49 storms put no spacecraft in danger. Without a warm-up the gain is right at the 0.02 that was set, and any warm-up brings it below.
5. **Lower inclination depends more on the model's edge.** If the danger zone reached 3° further towards the equator, the spacecraft would spend 1.8 to 4.2 h per storm unprotected at 70° and below, against 0.1 to 0.2 h on the near-polar orbits. Both kinds of protection are affected alike. At 51.6° that is more than all the time in danger that the model has.

**Expected beforehand:** all marks met, and 15 to 25 min on the near-polar orbits; both hold. **Not as expected:** the longest useful warm-up does not grow towards lower inclination.

## Why it does not grow

This was looked at after the results, on the storms of October 2003 and January 2005. It is not part of the marks, and its output is not recorded.

- **While an orbit reaches the danger zone at all, it does so about every half revolution,** near one pole and then near the other. The clear stretches in between last mostly 20 to 35 min, at every inclination tested.
- **At lower inclination the passes stop for hours** when the orbit's longitude is unfavourable. The payload is then on with either kind of protection, so these long stretches add no gain. They are also why the typical clear stretch in the table is so long at 60° and 51.6°.
- **The baseline's own waiting time does not explain it.** The baseline switches on again only after 30 min below its threshold and 5 min of recovery. Without both, on five orbits, per pass still saves about the same hours, and nearly all of that saving is gone at a warm-up of 30 min.

## What this means for a user

A restart within 5 min keeps about nine tenths of the benefit on these orbits, and 15 min keeps about half. For low orbits that pass near the poles, 15 min is a sound target. At the inclination of the space station, a faster restart is worth little against solar proton storms.

## Limits

- **The radiation belt over the South Atlantic is left out.** It matters more at lower inclination and at 700 km. [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) adds it for the usual orbit only.
- **Eight circular orbits between 400 and 700 km,** one formation and one set of 16 regions.
- **The limits of [`RESTART_TIMES.md`](RESTART_TIMES.md) and [`LOWER_LIMITS.md`](LOWER_LIMITS.md) apply:** only time is modelled, one known warm-up for all payloads, the danger zone was checked at 50 pfu and more only, and storms that peak below 100 pfu are missing ([`SMALL_STORMS.md`](SMALL_STORMS.md) adds them: they cost little).
- Synthetic spacecraft and tasks, one seed, two storms in full simulation.

## Reproduce

    uv run python scripts/experiments/other_orbits.py --out <dir> --workers 3             # replay, 392 jobs
    uv run python scripts/experiments/other_orbits.py --out <dir> --full --workers 2      # 8 simulations

Files: [`other_orbits.csv`](other_orbits.csv), [`other_orbits_meta.json`](other_orbits_meta.json) (replay), [`other_orbits_full.csv`](other_orbits_full.csv), [`other_orbits_full_meta.json`](other_orbits_full_meta.json) (simulations). `tests/unit/test_other_orbits.py` decides the marks again from the two tables.
