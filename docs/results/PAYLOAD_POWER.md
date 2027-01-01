# Few switch-ons and both repairs in the simulator

> **Status:** recorded 2027-01-01 from clean commit `e0bd9c0` (`git_dirty: false`; replay of 43 storms, 16 full simulations). Design and marks DL-272, published before the test; outcome DL-273. **One of six marks failed: on three of 35 storms the combination has its power on in danger 90 to 300 s longer than the conventional shutdown, where 60 s was allowed.** The count leaves out restarts of the conventional shutdown that were broken off; with them both are equal on these three storms. On the mean it is in danger for less time than the conventional shutdown with every fault. The other five marks are met. The option stays off by default. Owner review pending.

## Question

The combination of [`ALL_TOGETHER.md`](ALL_TOGETHER.md) and the payload check of [`PAYLOAD_CHECK.md`](PAYLOAD_CHECK.md) ran only with the supervisor replaced from outside. Does the simulator do the same when both are built in? And do the two repairs, for a payload that dies unnoticed and for a missing radiation feed ([`FEED_WATCH.md`](FEED_WATCH.md)), work when both faults happen together?

## Method

- **Option** `supervisor.payload_power` ([`PROTECTION_MODES.md`](../PROTECTION_MODES.md)): the spacecraft chooses when its payload is on, at most 4 times a day in an alarm, and checks it. With `missing_feed_s: 2400`.
- **Faults:** none; the payload with the highest limit dead from the alarm on; two dead; each also with the radiation feed gone for 24 h from 2 h before the alarm.
- **Compared with** the conventional shutdown with the same restart of 15 min, the same faults and the same alarm for a missing feed, and with the combination without either repair.
- **Replay** of 43 storms, with the marks on the 35 test storms. **Full simulations** of November 2001 and May 2024, B3 with timeout.
- **Not new data:** each repair was tested alone on these 35 storms. Only their meeting is new.

## Result

Science as a share of a quiet week, means of 35 storms. Time in danger is the power on, per storm, four spacecraft together.

| Dead | Feed | Conventional | No repairs | Option | Gain of the option over the conventional shutdown | Worst storm | In danger: conventional | No repairs | Option |
|---|---|---|---|---|---|---|---|---|---|
| none | there | 0.606 | 0.650 | 0.650 | +0.045 [+0.035, +0.054] | +0.001 | 503 s | 147 s | 155 s |
| none | gone | 0.587 | 0.715 | 0.618 | +0.031 [+0.022, +0.040] | -0.005 | 444 s | 16 449 s | 307 s |
| one | there | 0.547 | 0.514 | 0.601 | +0.053 [+0.043, +0.063] | +0.014 | 503 s | 147 s | 123 s |
| one | gone | 0.540 | 0.574 | 0.577 | +0.036 [+0.027, +0.046] | -0.003 | 444 s | 16 449 s | 234 s |
| two | there | 0.547 | 0.395 | 0.596 | +0.049 [+0.038, +0.059] | +0.008 | 503 s | 147 s | 97 s |
| two | gone | 0.540 | 0.436 | 0.572 | +0.032 [+0.022, +0.041] | -0.006 | 444 s | 16 449 s | 167 s |

| Mark | Needed | Result |
|---|---|---|
| **A** Same as the studied rule | same power in every step; ready in the same steps but for a second restart, none of them in danger | met: 0 of 71 269 920 steps differ |
| **W** Same observations as when built in from outside | in 4 pairs of simulations | met |
| **G** Better than the conventional shutdown with both faults | interval above 0, mean at least 0.02, no storm more than 0.01 below | met, worst 0.006 below |
| **D** No more danger | on no storm and with no fault more than 60 s above the conventional shutdown | **failed** on three storms |
| **N** No cost without a fault | 0.995 kept, at most 0.02 on a storm | met, 0.006 on the worst |
| **C** Full simulations | see below | met |

Expected beforehand: all but G met for certain, G in doubt. **Expected wrongly:** D.

## Why D failed

*Looked at after the result.*

| Storm | Feed | Conventional | No repairs | Option |
|---|---|---|---|---|
| June 2015 | there | 300 s | 600 s | 600 s |
| March 2025 | there | 0 s | 120 s | 120 s |
| December 2001 | gone | 0 s | 20 570 s | 90 s |

- **It is not the repairs.** In June 2015 and March 2025 the combination has the same seconds without them. In December 2001 they take away all but 90 s.
- **All of it is the payload with the highest limit,** when protons rise past that limit before the next reading shows it.
- **The count is unfair to the combination.** For the conventional shutdown it leaves out restarts that were broken off because protons rose, although the power was on. For the option it counts them. With every restart counted the conventional shutdown has 600 s, 120 s and 90 s on these three storms, the same as the option.
- **The mark stays failed.** It was fixed with this way of counting, and only these three storms were counted again. [`FEED_WATCH.md`](FEED_WATCH.md) and [`TOGETHER_FAULTS.md`](TOGETHER_FAULTS.md) count the conventional shutdown in the same way; [`PAYLOAD_CHECK.md`](PAYLOAD_CHECK.md) counts every restart.

## Full simulations

Science in points. *Possible* is the most that the payloads could make while they were ready.

| Storm | Dead | Feed | Conventional: made | possible | Option: made | possible |
|---|---|---|---|---|---|---|
| November 2001 | none | there | 487 | 487 | 549 | 549 |
| November 2001 | one | gone | 450 | 450 | 490 | 490 |
| November 2001 | two | gone | 354 | 450 | 478 | 486 |
| May 2024 | none | there | 728 | 728 | 733 | 733 |
| May 2024 | one | gone | 513 | 513 | 537 | 537 |
| May 2024 | two | gone | 340 | 513 | 521 | 525 |

- **Nothing was observed** in danger or by a payload that was off, and with the option none with a dead payload.
- **The conventional shutdown is favoured here.** In the simulator it does not restart its payload after the South Atlantic, the option does. With that restart May 2024 is 675 against 729 points ([`ALL_TOGETHER.md`](ALL_TOGETHER.md)). The replay above counts it for both.

## What this means

- **The combination now runs as one piece,** with both repairs, and is still better than the conventional shutdown when two payloads are dead and the feed is gone.
- **The repairs do not get in each other's way.** Without them a missing feed leaves the power on in danger for 16 449 s per storm, with them for 167 to 307 s.
- **The gain is smaller with the feed gone,** 0.03 to 0.04: a day without data is spent as in an alarm.
- **It stays off by default.** D failed as registered, and it runs with one planner only.

## Limits

- **How often the check errs is assumed,** 2 % missed and 0.1 % false, each time independently.
- **One difference from the studied rule:** at the end of an alarm that one waited for a second restart although the payload was warm. The option does not: 8 181 steps on 43 storms and six faults, none in danger.
- Energy for a payload that is on and waiting is not modelled. One formation, one seed, tracks taken as exact, protons only.
- **How it was run:** the first start stopped at the first storm after 2017, because the script did not know the recent storms. It was corrected and everything was run again. The 24 storms and 7 simulations that had finished came out the same. Seven simulations had been seen before the second start, no storm of the replay.

## Reproduce

    uv run python scripts/experiments/payload_power_option.py --out <dir> --replay --workers 6    # about 75 min
    uv run python scripts/experiments/payload_power_option.py --out <dir> --full --workers 4      # about 40 min
    uv run python scripts/experiments/payload_power_recount.py

Files: [`payload_power_replay.csv`](payload_power_replay.csv), [`payload_power_full.csv`](payload_power_full.csv), each with its `_meta.json`. The recount gives all six marks without shared code.
