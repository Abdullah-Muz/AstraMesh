# Few switch-ons, chosen on board

> **Status:** recorded 2026-12-30 from clean commit `7f709e4` (`git_dirty: false`; test on 21 storms). Design and marks DL-235, outcome DL-238. **Three of four marks are met and one failed. With the full number of switch-ons, simple rules that know nothing of the future keep 98 to 99.8 % of what a choice with hindsight keeps. With half of them they do not hold up at a restart of 15 min: one rule keeps 86 % where 90 % was needed, and the other does worse than the conventional shutdown on one storm. Without contact between the satellites both rules fail: they keep 27 to 59 % of the gain. And simply using switch-ons until the day's are gone is mostly worse than not having per-pass protection at all.** Owner review pending.
>
> *(Added 2026-12-30:)* on 76 other storms a repair of the rules passed: a payload always switches on when the alarm is over, if need be with a switch-on of the next day. With half the switch-ons it keeps 0.96 to 0.99 of the gain with hindsight. The fixed turns tried below failed their test in one of four cases ([`SWITCH_REPAIR.md`](SWITCH_REPAIR.md), DL-247).

## Question

Per-pass protection switches a payload on about 99 times per storm with low radiation limits. Two pages say that far fewer would do: 4 a day for a payload with few targets ([`SWITCH_BUDGET.md`](SWITCH_BUDGET.md)), and 8 a day each for four satellites that take turns ([`ALWAYS_ON.md`](ALWAYS_ON.md)). Both choose with the whole storm known. How much is left if a satellite must choose as it flies?

## Method

- **What was replayed:** the past storms with a fifth of the limits (20 / 20 / 10 / 40 pfu), with an instant restart and with one of 15 min, as on those two pages.
- **What a rule knows:** the predicted tracks and observation times of all four satellites, the newest magnetic reading (5 to 10 min old), its own storm alarm, and its switch-ons left today. From each peer it knows whether it is powered, its alarm and its switch-ons left, as last reported. Reports go out every 10 s and 1 % are lost. A test changes everything after a moment and checks that no decision before it changes.
- **Safety is unchanged.** A rule may only power a payload where the present per-pass rule would. On no storm is there more unprotected time in danger.
- **The two rules:**
  - **`due_best`, few targets:** switch on only for an observation that is due and that no powered peer will make, and only if fewer better chances are still to come today than the team has switch-ons left.
  - **`turns_keep`, always observing:** switch on only if no peer is powered. The satellite with the highest limit, whose alarm ends first, keeps its last switch-on of the day for the end of the alarm.
- **Compared with:** `naive`, which takes every chance until the day's switch-ons are gone; the conventional shutdown (baseline), which has no limit on switching; and the choice with hindsight.
- **Storms:** the rules were chosen on 28 large storms of even years and tested once on the 21 of odd years. All 49 had been used by earlier studies.
- **Marks, set before the test,** for `due_best` with 4 a day and `turns_keep` with 8. Each must hold for both rules and both restart times:
  - **H:** at least 0.95 of the gain with hindsight is kept.
  - **E:** on every storm at most 0.01 of a quiet week less is kept than with hindsight.
  - **L:** with half the switch-ons, at least 0.9 of the gain with hindsight is kept, and on no storm less than the baseline keeps.
  - **R:** with 30 % of the reports lost, at least 0.95 of the gain with hindsight is kept.

## Result

| Mark | Needed | Few targets: instant | 15 min | Always observing: instant | 15 min | |
|---|---|---|---|---|---|---|
| **L**, share of hindsight | ≥ 0.9 | 0.952 | 0.947 | 0.930 | **0.862** | **failed** |
| **L**, storms below the baseline | 0 | 0 | **1** | 0 | 0 | **failed** |
| H | ≥ 0.95 | 0.998 | 0.995 | 0.995 | 0.982 | met |
| E, worst storm | ≤ 0.01 | 0.0053 | 0.0027 | 0.0056 | 0.0058 | met |
| R | ≥ 0.95 | 0.997 | 0.993 | 0.969 | 0.969 | met |

**Share of the full per-pass gain that is kept,** mean of the 21 test storms, instant / 15 min. Below 0 is worse than the baseline.

*Few targets, science:*

| Switch-ons a day | Hindsight | `naive` | `due_best` | `due_best`, no contact |
|---|---|---|---|---|
| 1 | 0.61 / 0.65 | −0.38 / −0.79 | 0.53 / 0.37 | −0.14 / −0.42 |
| 2 | 0.91 / 1.00 | −0.33 / −0.73 | 0.86 / 0.94 | 0.14 / −0.05 |
| **4** | 1.00 / 1.00 | −0.17 / −0.54 | **0.998 / 0.995** | 0.59 / 0.46 |
| 8 | 1.00 / 1.00 | 0.02 / −0.28 | 0.998 / 0.995 | 0.91 / 1.00 |

*Always observing, time with at least one of the four on:*

| Switch-ons a day, each | Hindsight | `naive` | `turns_keep` | `turns_keep`, no contact |
|---|---|---|---|---|
| 2 | 0.36 / 0.38 | −0.24 / −0.62 | 0.27 / 0.19 | 0.03 / −0.03 |
| 4 | 0.66 / 0.68 | −0.12 / −0.47 | 0.61 / 0.58 | 0.12 / 0.05 |
| **8** | 1.00 / 1.00 | 0.10 / −0.20 | **0.993 / 0.978** | 0.31 / 0.27 |
| 16 | 1.00 / 1.00 | 0.52 / 0.37 | 0.99 / 0.98 | 0.64 / 0.63 |

1. **Hindsight was not needed at the full number.** `due_best` gains +0.152 [+0.120, +0.184] of the science with an instant restart and +0.077 [+0.060, +0.093] with 15 min. `turns_keep` gains +0.201 [+0.158, +0.244] and +0.089 [+0.070, +0.107] of the team's coverage.
2. **They switch far less often:** 7.8 times per satellite and storm for few targets (5.5 with 15 min) and 22 times when always observing. The present rule makes 106 on these storms.
3. **Fewer than that is risky.** With half of it both rules still beat the baseline on average, but the one for few targets not on every storm. With 1 a day it falls below on 1 storm with an instant restart and on 5 with 15 min.
4. **A payload that observes for itself,** with no peer to share with, gains little with a few switch-ons, as [`ALWAYS_ON.md`](ALWAYS_ON.md) found: with 8 a day the best rule keeps 0.30 to 0.32 of the gain, and hindsight 0.35 to 0.37.

**Expected beforehand:** H and R met, E and L open, `naive` below the baseline for few targets, and most of the lead lost without contact. All hold. **Not foreseen:** `due_best` also broke L. On the building storms it had kept 0.98 of the hindsight gain there and was never below the baseline; only `turns_keep` was named as tight. E, named as one of the two most likely to fail, was met with room to spare.

**Recount:** a separate script that shares no code with the study gives the same marks and shares from the published tables.

## Why mark L failed

*Looked at after the result.* On the worst storms the same thing happened. The alarm of the satellite with the highest limit ended, **came back, and ended again on the same day.** Each end costs a switch-on, and by then the day's were gone. The payload stayed off for hours, mostly until midnight, although its alarm was over. The baseline simply switched on.

| Storm | Rule, 15 min | Kept, against hindsight | Alarm of that satellite, hours from the start | The team was off without need |
|---|---|---|---|---|
| Jun 2015 | `due_best`, 2 a day | 0.798 against 0.838; **baseline 0.815** | ended at 75.6 h, back at 77.1 – 78.2 h and 80.8 – 84.5 h | most of 84.8 – 97.1 h |
| Aug 2005 | `turns_keep`, 4 a day | 0.789 against 0.826; baseline 0.787 | ended at 84.7 h, back at 87.2 – 89.2 h | 89.4 – 96.2 h |
| 31 Oct 2003 | `turns_keep`, 4 a day | 0.525 against 0.558; baseline 0.463 | ended at 159.4 h, back at 160.2 – 161.4 h | 161.7 – 168.2 h |

It was the same in April, August and December 2001. These three and the last two of the table make up 73 % of what `turns_keep` loses against hindsight at 15 min. A day ends at 96 h and at 168 h. `turns_keep` keeps one switch-on back, which covers one end of an alarm but not two. `due_best` keeps none. With the full number there are enough left for this. On the worst storms for mark E (August and September 2001, October 2003) the loss is about half a percent of a week.

No rule is changed because of this. A repair, such as not counting the switch-on at the end of an alarm, would have to be tested on other storms.

## Why the simple way is worse than the baseline

`naive` spends the day's switch-ons on the first clear stretches, about half an hour each. When the alarm ends, it has none left for the one switch-on that would bring many hours. On the test storms, with 4 a day and an instant restart, it wins 6.9 h per storm with at least one payload on during alarms, and loses 11.6 h after them. All of the lost hours fall where every payload that may be on has used up its switch-ons. With 15 min it wins 3.0 h and loses 11.2 h.

**So a daily limit on switching must never be a plain counter.** For few targets with a 15 min restart it is worse than the conventional shutdown even with 8 a day.

## What if the satellites lose contact?

**Both rules need it.** They stand a poor link: with 30 % of the reports lost mark R is met. With no reports at all, every satellite acts alone, all four switch on for the same stretch, and the switch-ons are wasted: 0.59 / 0.46 of the gain for few targets and 0.31 / 0.27 when always observing. Mark H would have failed in all four cases. For few targets twice the switch-ons make up for it: with 8 a day and no contact `due_best` keeps 0.91 / 1.00. When always observing not even 16 a day do (0.64 / 0.63).

**Turns agreed in advance look like a good fallback.** *This was tried after the result, on the 28 building storms only. It has no mark and was not run on a test storm.* The passes from pole to pole are counted, and during an alarm each satellite uses only every fourth one. That needs no message.

| Building storms, share of the full gain, instant / 15 min | With contact | No contact | No contact, fixed turns |
|---|---|---|---|
| Few targets, 4 a day | 0.997 / 0.990 | 0.58 / 0.47 | **0.989 / 0.980** |
| Few targets, 2 a day | 0.89 / 0.98 | 0.17 / −0.04 | 0.60 / 0.64 |
| Always observing, 8 a day | 0.993 / 0.977 | 0.36 / 0.37 | **0.969 / 0.960** |
| Always observing, 4 a day | 0.63 / 0.63 | 0.17 / 0.16 | 0.51 / 0.50 |

With the full number of switch-ons fixed turns lose 0.8 to 2.4 points against the rules with contact, so most of what contact buys there could be had without it. They assume that all four satellites work: the turn of one that has failed stays empty.

## Does the planner use the powered payload?

The counts above take for granted that an observation is made if a powered payload passes over the target. In the simulator the satellites share out observations among themselves, and nothing tells them which payload will be powered. Checked with full simulations of two building storms, `due_best`, 4 a day (after the result, no mark):

| Storm | Restart | Science the rule makes possible | Planner not told: made by a powered payload | Planner told |
|---|---|---|---|---|
| Nov 2004 | instant | 750 | **542** | 747 |
| Jan 2012 | instant | 749 | **426** | 749 |
| Nov 2004 | 15 min | 589 | – | 581 |
| Jan 2012 | 15 min | 621 | – | 621 |

- **Left as it is, the planner would lose a quarter to almost half of the science,** because it gives observations to satellites whose payload is off.
- **If a payload that the rule keeps off is reported as unavailable, the loss is gone** (at most 8 of 589), with no observation made twice. The existing sharing then does the rest within the 90 s that the rule leaves.
- The simulator has no such option. For this check its supervisor was wrapped from outside, with the rule's choice taken from the replay. A real option would need the rule inside the agent, and its switch-ons left in the status message.

## What this means for a user

- **4 switch-ons a day for few targets and 8 each for four satellites in turns are realistic numbers,** not only a limit in theory, as long as the satellites can talk to each other and the planner knows which payload is on.
- **Leave a reserve.** At half those numbers one returning alarm can cost half a day.
- **Do not count switch-ons without a plan for the end of the storm.**

## Limits

- **The test shows that the rules carry over to other storms, not to other missions.** Orbit, targets, limits and formation are the same in both sets.
- **All 49 storms were used before,** and the results with hindsight were known for the test storms.
- **A count on the replay.** Only two storms were simulated in full, and only for few targets. The simulator has no payload that observes all the time.
- **Tracks and observation times are taken as predicted without error.** How much an error costs was not tried. It would matter most for a 60 s observation after a 15 min restart.
- **Contact is all or nothing or evenly poor.** One satellite that drops out for an hour was not tried.
- **What a switch-on costs is not modelled,** so 4 or 8 a day are choices, not needs of a real payload.
- **Without the radiation belt** over the South Atlantic.

## Reproduce

    uv run python scripts/experiments/online_switching.py --out <dir> --build --workers 3
    uv run python scripts/experiments/online_switching.py --out <dir> --test --workers 3
    uv run python scripts/experiments/online_switching_recount.py test
    uv run python scripts/experiments/online_switching_hours.py --out <dir> --workers 2
    uv run python scripts/experiments/online_switching_worst.py --out <dir>
    uv run python scripts/experiments/online_switching_fallback.py --out <dir> --workers 3
    uv run python scripts/experiments/online_switching_sim.py --out <dir> --workers 2

Files: [`online_switching_test.csv`](online_switching_test.csv) (the test), [`online_switching_build.csv`](online_switching_build.csv) (building storms, run again from the published commit with the same result as before the design), [`online_switching_hours.csv`](online_switching_hours.csv) (hours lost and won), [`online_switching_fallback.csv`](online_switching_fallback.csv) (fixed turns), [`online_switching_sim.csv`](online_switching_sim.csv) (simulations), each with a `_meta.json`, and [`online_switching_worst_meta.json`](online_switching_worst_meta.json). `tests/unit/test_online_switching.py` decides the marks again from the tables.
