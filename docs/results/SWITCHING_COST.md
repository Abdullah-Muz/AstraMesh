# A warm-up after every switch-on

> **Status:** recorded 2026-12-26 from clean commit `2a457b6` (`git_dirty: false`; 294 runs, 37 h of computing on 2 workers; low memory stopped the batch several times, and finished runs were kept). Design and rule DL-183, outcome DL-192. **Per-pass protection meets the rule at 5, 15 and 30 min. The gain is +0.055, +0.029 and +0.0007: at 30 min nothing of practical use is left.** Owner review pending.

## Question

Per-pass protection ([`PAST_STORMS.md`](PAST_STORMS.md)) switches each payload off about 55 times in a storm week instead of twice, and that was free in the model. Is it still better than the baseline if a payload needs time after every switch-on before it can observe?

## Method

- **Model:** `supervisor.payload_warmup_s`. After every switch-on the payload cannot observe for this long, and the spacecraft takes no tasks. It applies to both kinds of protection.
- **Runs** (`scripts/experiments/switching_cost.py`): the 49 past storms, B3 + timeout, baseline and per pass, warm-ups of 5, 15 and 30 min. One seed. The runs without a warm-up are the recorded ones.
- **Rule, set before the runs, for each warm-up:** per pass is still better if the 95 % interval of the retention change lies above 0, and no spacecraft on any storm has more unprotected hazard.

## Result

| Warm-up | Kept, baseline | Kept, per pass | Change [95 % interval] | Storms better / equal / worse | Time off, baseline / per pass (spacecraft-hours, warm-up included) | Entries per spacecraft, baseline / per pass |
|---|---|---|---|---|---|---|
| None (recorded before) | 0.851 | 0.910 | +0.060 [+0.043, +0.076] | 40 / 7 / 2 | 172 / 76 | 2 / 55 |
| 5 min | 0.851 | 0.906 | +0.055 [+0.040, +0.071] | 40 / 7 / 2 | 173 / 94 | 2 / 55 |
| 15 min | 0.849 | 0.878 | +0.029 [+0.021, +0.037] | 40 / 7 / 2 | 174 / 131 | 2 / 55 |
| 30 min | 0.847 | 0.848 | +0.0007 [+0.0001, +0.0014] | 9 / 37 / 3 | 176 / 175 | 2 / 2 |

No spacecraft has more unprotected hazard than under the baseline, at any warm-up.

1. **Up to 5 min costs little.** Per pass keeps nine tenths of its advantage.
2. **At 15 min about half of it is left,** still on 40 of 49 storms.
3. **At 30 min the rule is met, but the gain is not worth having:** 0.07 % of the science, and no change on 37 storms. The gaps between dangerous passes are then mostly shorter than the warm-up. The payload stays off through them, and per pass becomes the baseline.
4. **The break-even was visible beforehand.** Each additional switch-off saves 27 min of time off on average (DL-183), so a warm-up of that length uses up the saving.

**Expected beforehand:** better at 5 and 15 min, not at 30 min. The first two hold. At 30 min the rule gives the other answer, by a margin of no practical size.

## What this means for a user

Per-pass protection suits a payload that is ready within about 15 min of switch-on. For one that needs half an hour or more, the simpler baseline does as well.

## Limits

- **Only time is modelled.** Wear, energy, thermal cycling and failures at switching are not. An instrument that allows few power cycles needs a different rule. *(Updated 2026-12-29:)* [`SWITCH_BUDGET.md`](SWITCH_BUDGET.md) counts how many are needed: about a tenth for a payload with few targets, nearly all for one that observes all the time ([`ALWAYS_ON.md`](ALWAYS_ON.md)).
- **One warm-up for all payloads,** known and constant.
- **The rule does not use the warm-up.** It could stay off when a gap is too short to be useful, or warm up during the end of a pass. Neither was tried; designing it on these storms would be tuning on the test data. *(Updated 2026-12-29:)* both were later tried together, in a rule without a number to tune, on the same storms ([`EARLY_WARMUP.md`](EARLY_WARMUP.md)).
- Synthetic spacecraft and tasks, one formation of four, one seed.

## Reproduce

    uv run python scripts/experiments/switching_cost.py --out <dir> --workers 2     # resumes if stopped

Files: [`switching_cost_runs.csv`](switching_cost_runs.csv), [`switching_cost_summary.csv`](switching_cost_summary.csv) (per storm and warm-up), [`switching_cost_meta.json`](switching_cost_meta.json).
