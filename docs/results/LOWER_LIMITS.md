# The storms with lower radiation limits

> **Status:** recorded 2026-12-27 from clean commit `e3f8b44` (`git_dirty: false`; replay of 49 storms, 10 full simulations). Design and marks DL-200, outcome DL-201. **All marks are met. With limits near those at which a real payload was switched off, storms cost about twice as much science, per-pass protection gains about twice as much, and sharing work still wins.** Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

## Question

The limits used so far, 100 / 100 / 50 / 200 pfu, are synthetic. The payload of NASA's CALIPSO was typically switched off near 21 pfu ([`CALIPSO_SHUTDOWNS.md`](CALIPSO_SHUTDOWNS.md)), below all of them. Do the results on the 49 past storms hold with lower limits?

## Method

- **Cases:** all four limits divided by 2, 5 and 10. One fifth is the main case, because its middle limit, 20 pfu, is near CALIPSO's.
- **Replay** (49 storms): each spacecraft's supervisor is replayed on its recorded inputs. This gives the time off, the unprotected hazard, the science of the static schedule and that of the best assignment that sharing could reach. With the present limits it repeats the recorded values exactly.
- **Full simulations** (B3 + timeout, main case): every twelfth storm by date (5), baseline and per pass.
- **Marks, set before the runs:**
  - **P** (each case): per pass is still better. The 95 % interval of its gain over the baseline lies above 0, and no spacecraft on any storm has more unprotected hazard.
  - **S** (each case): sharing still wins. The interval of best assignment minus static schedule (baseline) lies above 0.
  - **C** (main case): every simulation comes within 0.02 of the quiet value of the best assignment, with duplicates charged, and no payload runs in a protected mode.

## Result

Science kept, mean of 49 storms, best assignment (replay):

| Limits (pfu) | Baseline | Per pass | Gain of per pass [95 % interval] | Storms better / equal / worse | Off only in danger |
|---|---|---|---|---|---|
| 100 / 100 / 50 / 200 (present) | 0.851 | 0.913 | +0.062 [+0.045, +0.079] | 40 / 9 / 0 | 0.963 |
| 50 / 50 / 25 / 100 | 0.773 | 0.869 | +0.095 [+0.076, +0.115] | 47 / 2 / 0 | 0.945 |
| **20 / 20 / 10 / 40 (main case)** | **0.683** | **0.817** | **+0.133 [+0.112, +0.154]** | 49 / 0 / 0 | 0.918 |
| 10 / 10 / 5 / 20 | 0.598 | 0.767 | +0.169 [+0.148, +0.191] | 49 / 0 / 0 | 0.896 |

| Limits (pfu) | Static schedule, baseline | Advantage of sharing, baseline [95 % interval] | In danger (spacecraft-hours per storm) | Off, baseline / per pass |
|---|---|---|---|---|
| 100 / 100 / 50 / 200 (present) | 0.776 | +0.075 [+0.063, +0.087] | 43 | 172 / 76 |
| 50 / 50 / 25 / 100 | 0.701 | +0.073 [+0.061, +0.084] | 59 | 229 / 101 |
| **20 / 20 / 10 / 40 (main case)** | **0.595** | **+0.088 [+0.074, +0.103]** | 81 | 313 / 137 |
| 10 / 10 / 5 / 20 | 0.503 | +0.095 [+0.078, +0.111] | 100 | 383 / 167 |

**Marks:** P and S are met in all three cases. C is met: 8 of the 10 simulations equal the best assignment, the largest shortfall is 0.0053, nothing was observed twice, and no payload ran in a protected mode. The time off and the unprotected hazard of every spacecraft equal the replay's.

1. **Storms cost more than the earlier results say if payloads are as sensitive as CALIPSO's was operated.** In the main case the baseline loses 32 % of the science instead of 15 %.
2. **Per pass avoids about 42 % of the loss at every set of limits.** Its gain grows because the loss does.
3. **Neither protection leaves more hazard than the other.** Both leave about 0.1 to 0.2 spacecraft-hours per storm unprotected, at sharp onsets.
4. **Sharing keeps its advantage,** a little larger at the lowest limits. The limits still differ from each other by the same ratios, and the advantage rests on that ([`FLEET_SIZE.md`](FLEET_SIZE.md)).

**Expected beforehand:** all marks met, more science lost, a larger gain for per pass, and little change for sharing. All hold.

## Limits

- **Restarts are free here.** With the present limits the gain halves with a warm-up of 15 min and vanishes at 30 ([`SWITCHING_COST.md`](SWITCHING_COST.md)). *(Updated 2026-12-27:)* with a fifth of the limits it is +0.127 at 5 min, +0.069 at 15 min and +0.007 at 25 min ([`RESTART_TIMES.md`](RESTART_TIMES.md)). CALIPSO's own restarts took hours.
- **The switch-off flux is not a tolerance.** CALIPSO's operators acted near 21 pfu; what its payload could stand is not known.
- **The storms were chosen for the present limits:** peaks of 100 pfu or more, in windows of 8 days. At the main case's 20 pfu, 5 of the 49 windows start and 7 end above the limit, so part of a storm is missing. Smaller events, which count at lower limits, are not in the set. A yearly cost at lower limits therefore cannot be read from this page.
- **The danger zone is the same model** at every limit. Its check against polar satellites used 50 pfu and more ([`POLAR_CHECK.md`](POLAR_CHECK.md)), and the radiation belt over the South Atlantic, which matters most at low limits ([`RADIATION_BELT.md`](RADIATION_BELT.md)), is left out. *(Added 2026-12-27:)* [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) adds both at these limits: with the belt the gain is +0.118, the zone holds down to 10 pfu away from the South Atlantic, and near it a safety mark fails.
- Synthetic spacecraft and tasks, one formation of four, one seed, five storms in full simulation.

## Reproduce

    uv run python scripts/experiments/lower_limits.py --out <dir> --workers 2             # replay, 49 storms
    uv run python scripts/experiments/lower_limits.py --out <dir> --full --workers 2      # 10 simulations

Files: [`lower_limits.csv`](lower_limits.csv), [`lower_limits_meta.json`](lower_limits_meta.json) (replay), [`lower_limits_full.csv`](lower_limits_full.csv), [`lower_limits_full_meta.json`](lower_limits_full_meta.json) (simulations). `tests/unit/test_lower_limits.py` decides the marks again from the two tables.
