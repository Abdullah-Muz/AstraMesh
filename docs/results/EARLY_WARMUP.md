# Starting the warm-up before the danger is over

> **Status:** recorded 2026-12-29 from clean commit `e0cfe7b` (`git_dirty: false`; replay of 49 storms, 10 full simulations). Design and marks DL-220, outcome DL-221. **All three marks are met. A payload that may be powered, but not used, inside the danger zone keeps almost the whole gain of per-pass protection with a restart of up to 25 min: +0.135 at 15 min instead of +0.069. A payload that must stay off until it has left the zone gains little: +0.023 more at 10 and 20 min, +0.003 at 15 min, and its longest useful restart stays 20 min.** Owner review pending.

## Question

Per-pass protection switches a payload on once the track is clear, and only then does its warm-up begin. At 15 min half of the gain is gone and at 25 min nearly all of it ([`RESTART_TIMES.md`](RESTART_TIMES.md)). The passes are known ahead. How much comes back if the warm-up starts earlier?

## Method

- **The rule** (`supervisor.per_pass.early_warmup`, off by default): a warm-up starts if the predicted track is clear for one observation (60 s) from the moment the payload would be ready. None starts for a stretch that is too short. The payload observes on a clear track only, as before. The rule adds no number to tune.
- **Two versions:**
  - **`edge`** warms up only outside the estimated danger zone, so within the safety margin around it (5° and 2 min).
  - **`zone`** also warms up inside it. It suits only a payload that can be powered there while not in use.
- **Replay** (`scripts/experiments/early_warmup.py`): the 49 past storms, warm-ups of 5 to 180 min, a fifth of the radiation limits (20 / 20 / 10 / 40 pfu) and the original ones. It gives the science of the best assignment that sharing could reach.
- **Check before any result was read:** the baseline and the present rule repeat the recorded rows of `RESTART_TIMES.md` on every storm.
- **Full simulations** (B3 + timeout, a fifth of the limits, 15 min): every twelfth storm by date (5), both versions.
- **Marks, set before the runs, for a fifth of the limits:**
  - **E:** at 10, 15 and 20 min the 95 % interval of `edge` minus the present rule lies above 0, no spacecraft on any storm has more unprotected hazard than with the baseline, and at most 1 % of the time in danger is spent warming up.
  - **Z:** at 10, 15 and 20 min `zone` is on average at most 0.01 below an instant restart, with the same condition on unprotected hazard.
  - **C:** every simulation comes within 0.02 of the quiet value of the best assignment, with duplicates charged, no payload runs in a protected mode, and its time off, in danger, unprotected, warming up and warming up in danger equals the replay's.

## Result

Gain over the baseline in science kept, with a fifth of the limits, mean of 49 storms, best assignment (replay). An instant restart gains +0.133.

| Warm-up | Present rule | `edge` | `edge` minus present [95 % interval] | `zone` | `zone` below an instant restart | Time in danger that `zone` spends warming up |
|---|---|---|---|---|---|---|
| 5 min | +0.127 | +0.133 | +0.007 [+0.004, +0.009] | +0.134 | 0.000 | 11 % |
| **10 min** | +0.081 | +0.104 | **+0.023 [+0.018, +0.027]** | +0.134 | **0.001** | 47 % |
| **15 min** | +0.069 | +0.071 | **+0.003 [+0.001, +0.004]** | +0.135 | **0.002** | 83 % |
| **20 min** | +0.031 | +0.054 | **+0.023 [+0.019, +0.027]** | +0.135 | **0.003** | 99 % |
| 25 min | +0.007 | +0.009 | +0.002 [+0.001, +0.003] | +0.134 | 0.005 | 100 % |
| 30 min | +0.001 | +0.007 | +0.006 [+0.005, +0.008] | +0.091 | 0.049 | 100 % |
| 45 min | +0.001 | +0.001 | 0.000 | +0.009 | 0.133 | 100 % |
| 60 min | +0.001 | +0.001 | 0.000 | +0.119 | 0.025 | 82 % |
| 180 min | +0.001 | +0.001 | 0.000 | +0.032 | 0.130 | 99 % |

The gains of `zone` exceed +0.133 because the baseline, with which each is compared, also loses a little to its own warm-ups. "Below an instant restart" compares the science itself.

**Marks:** all three are met. Neither version keeps less than the present rule on any storm, at any warm-up. Every spacecraft has the same unprotected hazard as with the present rule, to the second. `edge` spends 0.12 % of the time in danger warming up. Of the 10 simulations 7 equal the best assignment and the largest shortfall is 0.0053; all five times equal the replay's for every spacecraft, and no payload ran in a protected mode.

1. **`zone` removes the cost of a slow restart up to 25 min.** At 15 min it doubles the gain, from +0.069 to +0.135.
2. **The price is a payload powered in danger.** At 15 min it is warming up for 83 % of the time in danger, 67 of 81 spacecraft-hours per storm, and from 20 min for nearly all of it. The unprotected hazard above does not count this, because the payload is not observing. For a payload that protons can harm whenever it is powered, `zone` is no protection.
3. **`edge` saves about 3.5 min of each warm-up,** the width of the margin. That is worth +0.023 at 10 and at 20 min but almost nothing at 15 min, where 38 of the 49 storms keep exactly the same science.
4. **The longest useful warm-up** (gain of at least 0.02 at it and at all shorter ones) is 20 min for `edge`, as for the present rule, and 30 min for `zone`. With the original limits it moves from 15 to 20 min with `edge` and is 30 min with `zone`.

**Expected beforehand:** all marks met, 3 to 4 min saved by `edge`, and `zone` warming up during most of each pass from 15 min on. These hold, and so does a longest useful warm-up of 30 min for `zone`. **One expectation does not:** `edge` was expected to move it from 20 to 25 min. It gains only +0.009 at 25 min.

## Why the gain is uneven

This was looked at after the results were known (`scripts/experiments/early_warmup_gaps.py`). A clear stretch lasts 26.8 min and the closed time between two of them 20.7 min (medians of the 49 storms).

- **`edge` at 15 min.** The targets of this scenario come up at fixed times after a pass: most observations begin 4 to 7, 8 to 11, 15 to 18 or 19 to 22 min into a clear stretch. `edge` makes the payload ready after 11.6 min instead of 15. Only 157 of 9 554 observations begin between minute 11 and minute 15. The payload is ready for 57 % of the clear time instead of 44 %, but there is little to observe in what it gains. Other targets would give other steps.
- **`zone` at 45 and 60 min.** A pass and the stretch after it last about 47 min together. With 45 min the rule uses the last 2.7 min of nearly every stretch, 11 % of the clear time. With 60 min it misses one stretch and uses the next in full, 50 % of the clear time. So the rule is greedy: at 45 min waiting for the next full stretch would be better. That was not tried.

## What this means for a user

- **Ask which part of the payload must be off.** If a cooler, a heater or a computer may run through the pass and only the high voltage or the detector must be off, count only the last part as the restart time. This is not a new idea: the team of the SpIRIT CubeSat began its start-up a few minutes before leaving the region of high background ([`PUBLISHED_RESTART_TIMES.md`](PUBLISHED_RESTART_TIMES.md)).
- **A cooled infrared camera that needs 20 min** gains +0.031 with the present rule and would gain +0.135 if its cooler may run through the pass.
- **A payload that must be off throughout** should use `edge`. It never did worse, but it does not make a slow payload worth cycling.

## Limits

- **Whether a payload may be powered in danger is an assumption about the instrument.** The simulation counts time, not dose or damage, and has no evidence for any real instrument.
- **The 49 storms were used before,** for the present rule. The new rule has no fitted number, but its idea came from results on the same storms.
- **Only time is modelled,** not wear, energy or heat. `zone` keeps the payload powered longer.
- **One warm-up for all payloads,** known and constant. A payload that takes longer than stated would be late, not in danger.
- **Not combined with the radiation belt** over the South Atlantic ([`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md)), and only on this orbit.
- **The limits of [`LOWER_LIMITS.md`](LOWER_LIMITS.md) apply.** Synthetic spacecraft and tasks, one seed, five storms in full simulation.

## Reproduce

    uv run python scripts/experiments/early_warmup.py --out <dir> --workers 4             # replay, 49 storms
    uv run python scripts/experiments/early_warmup.py --out <dir> --full --workers 4      # 10 simulations
    uv run python scripts/experiments/early_warmup_gaps.py --out <dir> --workers 5        # the clear stretches

Files: [`early_warmup.csv`](early_warmup.csv), [`early_warmup_meta.json`](early_warmup_meta.json) (replay), [`early_warmup_full.csv`](early_warmup_full.csv), [`early_warmup_full_meta.json`](early_warmup_full_meta.json) (simulations), [`early_warmup_gaps.json`](early_warmup_gaps.json) (clear stretches, from clean commit `a1d4ebe`). `tests/unit/test_early_warmup.py` decides the marks again from the two tables.
