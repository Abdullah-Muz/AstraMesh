# How fast a payload must restart, with lower radiation limits

> **Status:** recorded 2026-12-27 from clean commit `74c0c7f` (`git_dirty: false`; replay of 49 storms, 10 full simulations). Design and marks DL-202, outcome DL-203. **Both marks are met. With limits near those at which a real payload was switched off, per-pass protection is worth having for payloads that restart within 20 min. It gains +0.127 at 5 min, +0.069 at 15 min and almost nothing from 25 min.** Owner review pending. A calculator for other missions: [`WORTH_RULE.md`](WORTH_RULE.md) (DL-214).

## Question

With a fifth of the radiation limits (20 / 20 / 10 / 40 pfu), near the flux at which NASA's CALIPSO was typically switched off, per-pass protection gains +0.133 of the science over the baseline ([`LOWER_LIMITS.md`](LOWER_LIMITS.md)). That assumed payloads that restart at once. How much is left if every switch-on needs a warm-up?

## Method

- **Model:** `supervisor.payload_warmup_s`, as in [`SWITCHING_COST.md`](SWITCHING_COST.md). After every switch-on the payload cannot observe for this long. It applies to both kinds of protection.
- **Replay** (`scripts/experiments/restart_times.py`): the 49 past storms with warm-ups of 0 to 180 min, a fifth of the limits and the original ones. It gives the science of the best assignment that sharing could reach.
- **Check:** without a warm-up the replay repeats the recorded rows of `LOWER_LIMITS.md` exactly. With the original limits it repeats the time off, hazard and unprotected time of all 294 simulations of `SWITCHING_COST.md`, and none of them keeps more science than the replay's best.
- **Full simulations** (B3 + timeout, a fifth of the limits, 15 min): every twelfth storm by date (5), baseline and per pass.
- **Marks, set before the runs, for a fifth of the limits:**
  - **R:** at 5 and at 15 min per pass is worth having. The 95 % interval of its gain over the baseline lies above 0, the mean gain is at least 0.02, and no spacecraft on any storm has more unprotected hazard.
  - **C:** every simulation comes within 0.02 of the quiet value of the best assignment, with duplicates charged, and no payload runs in a protected mode.

The 0.02 is new. In `SWITCHING_COST.md` the interval alone called a gain of 0.0007 better.

## Result

Science kept, mean of 49 storms, best assignment (replay):

| Warm-up | Baseline, a fifth of the limits | Per pass | Gain [95 % interval] | Worth having | Off, baseline / per pass (spacecraft-hours per storm, warm-up included) | Gain with the original limits | Worth having |
|---|---|---|---|---|---|---|---|
| None | 0.683 | 0.817 | +0.133 [+0.112, +0.154] | yes | 313 / 137 | +0.062 [+0.045, +0.079] | yes |
| **5 min** | 0.682 | 0.809 | **+0.127 [+0.107, +0.146]** | yes | 313 / 170 | +0.059 [+0.043, +0.075] | yes |
| 10 min | 0.681 | 0.762 | +0.081 [+0.069, +0.093] | yes | 314 / 203 | +0.038 [+0.028, +0.048] | yes |
| **15 min** | 0.680 | 0.749 | **+0.069 [+0.058, +0.079]** | yes | 315 / 237 | +0.032 [+0.023, +0.040] | yes |
| 20 min | 0.679 | 0.710 | +0.031 [+0.026, +0.036] | yes | 316 / 270 | +0.015 [+0.011, +0.019] | no |
| 25 min | 0.678 | 0.685 | +0.007 [+0.006, +0.009] | no | 316 / 303 | +0.003 [+0.002, +0.005] | no |
| 30 min | 0.677 | 0.678 | +0.001 [+0.000, +0.002] | no | 317 / 316 | +0.001 [+0.000, +0.001] | no |
| 45 min | 0.675 | 0.676 | +0.001 [+0.000, +0.002] | no | 319 / 318 | +0.001 [+0.000, +0.001] | no |
| 60 min | 0.673 | 0.673 | +0.001 [+0.000, +0.001] | no | 321 / 320 | +0.001 [+0.000, +0.001] | no |
| 180 min | 0.654 | 0.655 | +0.001 [+0.000, +0.001] | no | 334 / 334 | +0.001 [+0.000, +0.001] | no |

**Marks:** R is met: at 5 and 15 min per pass is better on all 49 storms, and no spacecraft has more unprotected hazard at any warm-up. C is met: 8 of the 10 simulations equal the best assignment, the largest shortfall is 0.0053, nothing was observed twice, and no payload ran in a protected mode. The time off and the unprotected hazard of every spacecraft equal the replay's.

1. **Up to 5 min costs little.** Per pass keeps 95 % of its gain.
2. **At 15 min half of it is left,** +0.069. That is more than an instant restart gains with the original limits (+0.062).
3. **20 min is the longest warm-up of the grid that is still worth having,** with +0.031. With the original limits it is 15 min; at 20 min the gain there is +0.015.
4. **From 25 min almost nothing is left.** Lower limits make storms cost more, but they do not change the time between dangerous passes, which a warm-up has to fit into.
5. **From 30 min a gain of 0.001 remains, at any warm-up.** It does not come from the passes: a payload that is on when an alarm starts stays on until the first dangerous pass. On the four storms where this was looked at afterwards (at 180 min), that accounts for all of the additional time on.

**Expected beforehand:** both marks met, half of the gain left at 15 min, and a longest useful warm-up of 20 or 25 min. These hold for a fifth of the limits. Two expectations do not: with the original limits the longest useful warm-up is 15 min, not 20 or 25, and from 60 min the two kinds of protection are nearly, not exactly, equal (point 5).

## What this means for a user

A payload that is ready within about 5 min gets nearly all of the benefit, one that needs 15 min gets half, and one that needs 25 min or more gets none worth having. CALIPSO's restarts from storm shutdowns took hours ([`CALIPSO_SHUTDOWNS.md`](CALIPSO_SHUTDOWNS.md)), so per-pass protection would not have suited it as it was operated.

## Limits

- **Only time is modelled.** Wear, energy, thermal cycling and failures at switching are not. *(Updated 2026-12-29:)* [`SWITCH_BUDGET.md`](SWITCH_BUDGET.md) counts the switch-ons that are needed: about a tenth for a payload with few targets, nearly all for one that observes all the time ([`ALWAYS_ON.md`](ALWAYS_ON.md)).
- **One warm-up for all payloads,** known and constant, and the rule does not use it to plan ahead. *(Updated 2026-12-29:)* [`EARLY_WARMUP.md`](EARLY_WARMUP.md) tests rules that do. If the payload may warm up inside the danger zone, the gain at 15 min is +0.135; if not, +0.071.
- **The times belong to this orbit** (one formation of four). [`OTHER_ORBITS.md`](OTHER_ORBITS.md) tests seven others: 15 or 20 min on six of them, and little to gain at 51.6°.
- **The limits of [`LOWER_LIMITS.md`](LOWER_LIMITS.md) apply:** the radiation belt over the South Atlantic is left out and the danger zone was checked at 50 pfu and more only ([`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) adds both: +0.107 at 5 min and +0.050 at 15 min with the belt, and one safety mark failed), and storms that peak below 100 pfu are missing ([`SMALL_STORMS.md`](SMALL_STORMS.md) adds them: they cost little).
- Synthetic spacecraft and tasks, one seed, five storms in full simulation.

## Reproduce

    uv run python scripts/experiments/restart_times.py --out <dir> --workers 2             # replay, 49 storms
    uv run python scripts/experiments/restart_times.py --out <dir> --full --workers 2      # 10 simulations

Files: [`restart_times.csv`](restart_times.csv), [`restart_times_meta.json`](restart_times_meta.json) (replay), [`restart_times_full.csv`](restart_times_full.csv), [`restart_times_full_meta.json`](restart_times_full_meta.json) (simulations). `tests/unit/test_restart_times.py` decides the marks again from the two tables.
