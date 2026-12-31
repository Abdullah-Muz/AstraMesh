# How much could any shutdown rule keep?

> **Status:** recorded 2026-12-25 from clean commit `86cd434` (`git_dirty: false`). Design and reading DL-184, outcome DL-185. **Reading by the rule set before the run: there is room, 0.052 of the science [0.040, 0.065], and most of it is the price of the safety margin, not of the planner or the forecast.** Owner review pending.

## Question

Protection only around the dangerous passes keeps 0.910 of the science on 49 measured storms ([`PAST_STORMS.md`](PAST_STORMS.md)). How much would remain with a perfect rule, and what takes the rest?

## Method

No planner runs. Track, observation slots and danger times are computed as in the simulator, and the project's own supervisor is replayed on the recorded inputs. For each case the best assignment of observations to the four spacecraft is then found exactly (integer program). Energy, storage and messages are left out, so these are upper bounds.

**Checks before the bounds were read, all passed on all 49 storms:** without a storm the best assignment equals the recorded quiet utility; the replayed supervisors have exactly the recorded protected, hazard and unprotected seconds on every spacecraft; no recorded utility exceeds its bound.

## Result

| Case (payload off ...) | Science kept, mean of 49 storms |
|---|---|
| Recorded, per-pass protection | 0.910 |
| ... as recorded, with the best possible sharing | 0.913 |
| ... while the flux is over the limit, same margin and guard | 0.927 |
| ... the same with no margin, guard only *(added after the first run)* | 0.947 |
| **... only in danger: the ceiling** | **0.963** |
| Ceiling, with free timing inside each window | 0.981 |

| Where the lost science goes | All 49 | 23 storms of 1 000 pfu or more | 26 others |
|---|---|---|---|
| Sharing that is not perfect | 0.003 | 0.004 | 0.002 |
| Late or long alarms (forecast, dwell times) | 0.013 | 0.018 | 0.010 |
| The 5° margin | 0.021 | 0.037 | 0.006 |
| The 120 s guard | 0.015 | 0.028 | 0.004 |
| Danger itself: no safe rule can avoid it | 0.037 | 0.068 | 0.009 |

1. **The spacecraft already share almost perfectly.** Given the shutdowns, consensus bidding with a timeout loses 0.003 against the best assignment that knows everything beforehand. With the baseline protection it reaches the best assignment on 48 of the 49 storms. A better planner has nothing to gain here.
2. **A perfect storm warning would add 0.013.** That is the most that a better forecast or shorter dwell times could bring to per-pass protection.
3. **The margin and the guard cost 0.036 together.** They are there because the real edge moves: 5 % of the measured edges lie more than 5.12° nearer the equator than the model ([`POLAR_CHECK.md`](POLAR_CHECK.md)). The margin earns its cost: in the region that the rule would clear without it, the polar satellites measured 15 824 s at or above 50 pfu, against 176 s with it. Most of what is left to gain therefore needs better knowledge of the edge, not another rule. Choosing a smaller margin from these storms would be tuning on the test data. *(Added 2026-12-29:)* [`REAL_FIELD_MAP.md`](REAL_FIELD_MAP.md) tried it with a better placed edge, on separate storms, and failed its safety mark (DL-225). *(Added 2026-12-31:)* a learned edge was safe for protons on 14 recent storms but gained only 0.009 ([`LEARNED_EDGE.md`](LEARNED_EDGE.md), DL-256).
4. **On the 26 weaker storms there is little left:** 0.969 recorded, 0.991 at the ceiling.

## Limits

- **The ceiling takes the model as truth:** the modelled edge, and the flux at geostationary orbit everywhere poleward of it. It says nothing about errors of that model.
- **Not reachable in practice.** The ceiling knows the flux and the edge at every moment and restarts at once.
- **The recorded runs leave payloads unprotected for 5.7 h in total at storm onsets,** the ceiling for none. The room is therefore slightly understated.
- One formation of four spacecraft, one seed, and the B3 + timeout planner.

## Reproduce

    uv run python scripts/experiments/shutdown_ceiling.py --out <dir>     # about 20 min, 2 workers

Files: [`shutdown_ceiling.csv`](shutdown_ceiling.csv) (per storm), [`shutdown_ceiling_meta.json`](shutdown_ceiling_meta.json).
