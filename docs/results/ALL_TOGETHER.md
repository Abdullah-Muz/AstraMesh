# All improvements together

> **Status:** recorded 2026-12-31 from clean commit `b05153b` (`git_dirty: false`; replay of 14 storms, 36 full simulations). Design and marks DL-257, outcome DL-258. **Two of five marks failed, both narrowly. (1) On one storm of 14, January 2024, the combination keeps less than the conventional shutdown: 967 against 969 points. (2) It keeps 0.880 of the gain of per-pass protection without a limit on switching, where 0.9 was needed. The gain itself holds: with the South Atlantic belt, the wider closed zone, a restart of 15 min after every switch-off and at most 4 switch-ons a day chosen on board, all at once, the four simulated satellites keep 0.031 [0.017, 0.046] more of a quiet week than with the conventional shutdown, with less than a third of the switch-ons.** Science only, protons only, limits a fifth of the original ones. Owner review pending.

## Question

Per-pass protection, the belt with the wider zone ([`RECENT_BELT.md`](RECENT_BELT.md)), a slow restart ([`RESTART_TIMES.md`](RESTART_TIMES.md)) and few switch-ons ([`ONLINE_SWITCHING.md`](ONLINE_SWITCHING.md)) were each tested without one of the others. The belt switches a payload off about seven times a day even without a storm. Do the improvements still pay when they all act together, in the full simulation?

## Method

- **Together:** today's per-pass rule; the belt map always closed and the wider zone during an alarm; a restart after every switch-off, belt crossings included; at most 4 switch-ons a day for each satellite on average, chosen on board from what it knows at the time.
- **Baseline:** the conventional shutdown with the belt map and the same restart, without a limit on switching. **Per pass, no limit:** as together, without the limit.
- **Payload:** 16 targets, limits 20 / 20 / 10 / 40 pfu.
- **The rule was developed on 28 storms of 1998 – 2014.** The repair of [`SWITCH_REPAIR.md`](SWITCH_REPAIR.md) breaks with the belt: it switches on after every crossing and with 4 a day keeps 0.72 of the gain with an instant restart and 0.75 with 15 min. In the new form a payload without an alarm switches on only for an observation that no powered peer will make, if need be with a switch-on of the next day. That keeps 0.996 and 0.943. It also aims to be ready 20 s early, so that there is time to claim the observation.
- **Full simulations** (B3 + timeout, seed 1): 28 with a restart of 15 min, both kinds of protection on every storm, and 8 with an instant restart on four storms. The simulator knows no restart after the belt and no limit on switching. Its supervisor is wrapped from outside for that, for both kinds of protection. `src/` is unchanged.
- **Test:** once, on the 14 storms since July 2023.
- **Marks, set before the test,** for the simulations with 15 min unless said otherwise:
  - **G:** the 95 % interval of the gain over the baseline lies above 0, its mean is at least 0.02, and no storm keeps less than the baseline.
  - **K:** the mean gain is at least 0.9 of that of per pass without a limit.
  - **N:** at most half the switch-ons of the baseline, and at most 4 a day on average for each satellite and storm.
  - **S:** in all 36 simulations nothing is observed by a payload that is off or restarting or in a closed area, and no more time in danger than per pass allows.
  - **C:** every simulation is at most 0.02 below what its payloads could make, and with an instant restart the combination beats the baseline on each of the four storms.

## Result

| Mark | Needed | Found | |
|---|---|---|---|
| **G**, no storm below the baseline | ≥ 0 | **−0.0018** (January 2024) | **failed** |
| G, mean gain and interval | ≥ 0.02, above 0 | +0.031 [+0.017, +0.046] | met |
| **K**, share of the gain without a limit | ≥ 0.9 | **0.880** | **failed** |
| N, switch-ons | ≤ half; ≤ 4 a day | 815 against 2 585; at most 2.6 a day | met |
| S, observed where it must not be | none | none | met |
| C, largest gap to what was possible | ≤ 0.02 | 0.006 | met |

G is one mark with three conditions and counts as failed.

**What ready payloads could make** (replay, mean of the 14 storms):

| Restart | | Science | Gain | Share of the gain without a limit | Switch-ons per satellite and storm |
|---|---|---|---|---|---|
| instant | Conventional | 0.738 |  |  | 46.2 |
| instant | Per pass, no limit | 0.819 | +0.081 | 1.000 | 124.4 |
| instant | Together, 8 a day | 0.819 | +0.081 | 0.993 | 16.4 |
| instant | **Together, 4 a day** | 0.819 | +0.081 | 0.993 | 16.4 |
| instant | Together, 2 a day | 0.808 | +0.070 | 0.864 | 20.8 |
| 15 min | Conventional | 0.686 |  |  | 46.2 |
| 15 min | Per pass, no limit | 0.722 | +0.036 | 1.000 | 124.4 |
| 15 min | Together, 8 a day | 0.719 | +0.032 | 0.908 | 14.6 |
| 15 min | **Together, 4 a day** | 0.719 | +0.033 | 0.914 | 14.6 |
| 15 min | Together, 2 a day | 0.717 | +0.031 | 0.873 | 18.1 |

1. **The gain survives.** In the simulations with 15 min the science goes from 0.685 to 0.716. That is above the 0.02 that this project calls worth having, but the lower end of the interval is not (0.017).
2. **With an instant restart the limit costs almost nothing** (0.993 of the gain), and on the four storms simulated the combination makes everything that was possible: +0.060, +0.081, +0.195 and +0.082.
3. **It switches on 15 times per satellite and storm,** where the conventional shutdown does it 46 times. Outside storms most payloads simply stay off until there is something to observe.
4. **A single day can have more than 4 switch-ons,** up to 7, borrowed from the next.

## Why two marks failed

*Looked at after the result.*

- **Mark K:** the limit alone costs 8.6 % of the gain, which the replay shows (0.914). The simulations lose another 3.4 %: 37 points on the 14 storms that the payloads could have made, where the conventional shutdown loses 18. The mark was missed by 0.0007 of a quiet week, less than one point per storm.
- **Mark G:** January 2024 is weak at these limits. Per pass without a limit gains 4 points of 1 136 there, the combination could make 970 and made 967, the conventional shutdown 969. One missed observation decides. That storm was named as the least sure part before the test.
- **Which observations are missed** was not looked at on these storms. On the two storms used for building, the ones left were those that begin at the very step at which a payload is ready.

No rule is changed because of this.

## By storm

Science with a restart of 15 min in the simulations, as a share of a quiet week without the belt. The gain with an instant restart is from the replay.

| First day | Conventional | Together | Gain | Gain, instant | Switch-ons, conventional | Together |
|---|---|---|---|---|---|---|
| 16 Jul 2023 | 0.730 | 0.749 | +0.019 | +0.060 | 195 | 59 |
| 27 Jul 2023 | 0.760 | 0.780 | +0.020 | +0.055 | 203 | 58 |
| 27 Jan 2024 | 0.853 | 0.851 | -0.002 | +0.011 | 233 | 58 |
| 8 Feb 2024 | 0.490 | 0.567 | +0.077 | +0.161 | 111 | 59 |
| 21 Mar 2024 | 0.673 | 0.707 | +0.033 | +0.081 | 187 | 55 |
| 8 May 2024 | 0.594 | 0.642 | +0.048 | +0.110 | 147 | 61 |
| 6 Jun 2024 | 0.742 | 0.762 | +0.020 | +0.059 | 202 | 61 |
| 7 Oct 2024 | 0.694 | 0.718 | +0.025 | +0.080 | 198 | 57 |
| 25 Oct 2024 | 0.406 | 0.499 | +0.093 | +0.196 | 96 | 51 |
| 19 Nov 2024 | 0.772 | 0.798 | +0.026 | +0.048 | 214 | 58 |
| 30 Mar 2025 | 0.748 | 0.768 | +0.019 | +0.053 | 214 | 62 |
| 30 May 2025 | 0.802 | 0.818 | +0.017 | +0.038 | 224 | 60 |
| 9 Nov 2025 | 0.677 | 0.697 | +0.020 | +0.082 | 182 | 62 |
| 17 Jan 2026 | 0.649 | 0.673 | +0.024 | +0.095 | 179 | 54 |

Switch-ons are for all four satellites and 8 days.

## What this means for a user

- **Plan with +0.03, not with the +0.036 of [`RECENT_BELT.md`](RECENT_BELT.md),** for a payload with few targets, a restart of 15 min and few switch-ons.
- **On a weak storm it may bring nothing.** On the strong ones it brings most: +0.093 in October 2024 and +0.077 in February 2024.
- **If switch-ons cost nothing, do not limit them.** The limit takes about a tenth of the gain with a slow restart.
- **Every payload must report whether it works.** If one dies unnoticed, the combination is worse than the conventional shutdown ([`TOGETHER_FAULTS.md`](TOGETHER_FAULTS.md)). For a payload that observes all the time see [`TOGETHER_ALWAYS.md`](TOGETHER_ALWAYS.md).

## Limits

- **The 14 storms are not new.** Their gains without the limit were known. Only the limit, the restart after the belt and the simulation were new on them.
- **Limit and restart are wrapped around the simulator,** not built into it. *Since DL-272 they are an option of it ([`PAYLOAD_POWER.md`](PAYLOAD_POWER.md)).*
- **No faults,** satellites in contact, one orbit, one seed, 16 targets, tracks taken as exact.
- **Protons only.** The per-pass rule is not shown to be safe for heavy ions ([`HEAVY_IONS.md`](HEAVY_IONS.md)).

## Reproduce

    uv run python scripts/experiments/all_together.py --out <dir> --build --workers 6
    uv run python scripts/experiments/all_together.py --out <dir> --test --workers 6
    uv run python scripts/experiments/all_together.py --out <dir> --test --full --workers 6   # about 90 min
    python3 scripts/experiments/dl257_recount.py

Files: [`all_together_test.csv`](all_together_test.csv), [`all_together_test_full.csv`](all_together_test_full.csv), [`all_together_build.csv`](all_together_build.csv), each with its `_meta.json`. `tests/unit/test_all_together.py` decides the marks again from the tables.
