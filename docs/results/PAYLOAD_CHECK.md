# A payload check on board

> **Status:** recorded 2027-01-01 from clean commit `9643d20` (`git_dirty: false`; replay of 35 storms, 12 full simulations). Design and marks DL-270, published before the test; outcome DL-271. **One of five marks failed: with a poor check and two dead payloads, one storm is 0.039 of a quiet week below the conventional shutdown, where 0.01 was allowed.** There the check called a sound payload dead. The other four marks are met, and with a good check all five. Without a check, a payload that dies unnoticed makes the combination worse than the conventional shutdown on the mean; with one, 0.04 to 0.05 of a quiet week better. Owner review pending.

## Question

With few switch-ons a day the satellites leave an observation to a peer whose payload is on. If that payload is dead and nobody knows, nobody makes it ([`TOGETHER_FAULTS.md`](TOGETHER_FAULTS.md)). Does a check on board repair this, also when the check itself errs?

## Method

- **The check:** when a restart is over, and every 5 min while the payload is on. After two bad results in a row, a minute apart, the payload is switched off for 24 h and reported as off, with no switch-on left. Then the rule may try again, but the others do not count on it until it has passed a check.
- **It errs,** independently each time. *Good:* misses 2 % of dead payloads and calls 0.1 % of sound ones dead. *Poor:* 10 % and 1 %. *Very poor:* 30 % and 5 %, without a mark. These are assumed values, not measured ones.
- **Combined protection** as in [`ALL_TOGETHER.md`](ALL_TOGETHER.md): 15 min restart, a fifth of the limits, at most 4 switch-ons a day.
- **Compared with** the conventional shutdown and the combination without a check, each with the same dead payload, and with a bound: all know at once which payloads work.
- **Chosen** among 18 versions on eight building storms. **Tested once** on 35 others, not used for this question before. Some were used for others, 14 of them for the combination.

## Result

Science as a share of a quiet week, means of 35 storms.

| Dead | Conventional | Combined, no check | Good check | Poor check | Very poor check | All know at once |
|---|---|---|---|---|---|---|
| Nothing | 0.615 | 0.660 | 0.660 | 0.660 | 0.648 | 0.660 |
| Best payload, from the alarm on | 0.556 | 0.522 | 0.609 | 0.608 | 0.597 | 0.611 |
| The same, all week | 0.555 | 0.486 | 0.610 | 0.609 | 0.593 | 0.610 |
| The same, from a day later | 0.569 | 0.538 | 0.618 | 0.618 | 0.603 | 0.621 |
| The same, for one day only | 0.602 | 0.643 | 0.646 | 0.646 | 0.637 | 0.649 |
| Payload with the lowest limit, from the alarm on | 0.615 | 0.574 | 0.655 | 0.655 | 0.633 | 0.659 |
| Two payloads, from the alarm on | 0.555 | 0.401 | 0.604 | 0.601 | 0.557 | 0.609 |

Gain over the conventional shutdown with the same dead payload, with its 95 % interval, and the worst storm:

| Dead | Good check | Worst storm | Poor check | Worst storm |
|---|---|---|---|---|
| Best payload, from the alarm on | +0.053 [+0.043, +0.063] | +0.014 | +0.053 [+0.042, +0.063] | +0.014 |
| The same, all week | +0.055 [+0.044, +0.065] | +0.014 | +0.054 [+0.044, +0.064] | +0.014 |
| The same, from a day later | +0.050 [+0.040, +0.060] | +0.001 | +0.049 [+0.039, +0.059] | -0.002 |
| The same, for one day only | +0.045 [+0.035, +0.054] | +0.003 | +0.044 [+0.035, +0.054] | +0.003 |
| Payload with the lowest limit, from the alarm on | +0.041 [+0.031, +0.050] | -0.003 | +0.040 [+0.031, +0.050] | -0.003 |
| Two payloads, from the alarm on | +0.048 [+0.038, +0.059] | +0.008 | +0.046 [+0.035, +0.057] | -0.039 |

| Mark | Needed | Good check | Poor check |
|---|---|---|---|
| **G** Better than the conventional shutdown | interval above 0, mean at least 0.02, no storm more than 0.01 below | met | **failed**: one storm 0.039 below, with two dead |
| **K** Close to what knowing at once would keep | at most 0.01 below | met, 0.005 | met, 0.008 |
| **N** No cost when nothing is dead | 0.995 kept, at most 0.02 on a storm | met, nothing lost | met, nothing lost |
| **D** No more danger | on no storm more than 60 s above the conventional shutdown, on the mean at most 60 s above no check | met | met |
| **C** Full simulations | see below | met | not run |

Expected beforehand: all met, K closest. **Expected wrongly:** G.

## Why G failed

*Looked at after the result.* In January 2026 two payloads were dead. 68 h after the alarm, when it was over for three of the satellites, the poor check called the sound payload of one of them dead, and it stayed off for 24 h. The only other satellite with a sound payload, the one with the lowest limit, was in its own alarm for another 16 h. 22 observations were lost that the good check kept. The combination made 638 points, the conventional shutdown can make 682, and without a check the combination makes 403.

**So false alarms matter more than missed faults.** A shorter pause after the first finding would soften this. It was not chosen on the building storms, where 6 h and 24 h were equally good, and is not tested here.

## Full simulations

Two storms, good check, B3 with timeout. Science in points.

| Storm | Dead payloads | Protection | Simulated | Possible in the replay | Made with a dead payload |
|---|---|---|---|---|---|
| November 2001 | one | conventional | 416 | 416 | 12 |
| November 2001 | one | combined, no check | 486 | 486 | 18 |
| November 2001 | one | combined, with the check | 511 | 511 | 0 |
| November 2001 | two | conventional | 334 | 416 | 37 |
| November 2001 | two | combined, no check | 427 | 427 | 34 |
| November 2001 | two | combined, with the check | 503 | 507 | 0 |
| May 2024 | one | conventional | 483 | 483 | 58 |
| May 2024 | one | combined, no check | 516 | 516 | 64 |
| May 2024 | one | combined, with the check | 559 | 559 | 0 |
| May 2024 | two | conventional | 323 | 483 | 107 |
| May 2024 | two | combined, no check | 421 | 421 | 92 |
| May 2024 | two | combined, with the check | 548 | 552 | 1 |

- **The others take over in the plan as well.** With the check the simulations are at most 4 points below the replay, and one observation in all was made with a dead payload.
- **The conventional shutdown suffers, too.** With two dead payloads it makes 334 and 323 points of 416 and 483 that are possible, because its plan gives observations to the dead ones. The replay does not see this. The gains above are therefore rather too small than too large when two payloads are dead.

## What was learned on the building storms

- **One bad result must not be enough.** With a poor check every 5 min, acting on a single one is worse than no check.
- **Trying again matters.** If a payload that was dead for one day is never tried again, 0.06 of a quiet week is lost.
- **When it is checked matters little** if the check is good: after each restart only, every 30 min or every 5 min.

## What this means

- **Few switch-ons with sharing should only be used with such a check.** It needs two bad results and fewer than about 1 % false alarms for each.
- **A very poor check is not worth having for two dead payloads:** the gain is then 0.002, with an interval around 0. For one it still is.
- **The simulator had no such check** for this study. It was added from outside, as the limit on switch-ons was. *Both are options since DL-272 ([`PAYLOAD_POWER.md`](PAYLOAD_POWER.md)).*

## Limits

- **The errors are independent.** A check that is wrong for hours, always in the same way, is a payload lost or a fault unseen, and two results in a row do not help.
- **False alarms were rare here.** Payloads are mostly off, so there are few checks. With nothing dead the good check raised none on the 35 storms, the poor one two, which cost nothing, and the very poor one 128. That a poor check costs nothing then rests on two events.
- **The check sees only whether the payload works.** One that gives plausible but wrong data was not looked at.
- **A dead payload still takes its restart** each time it is tried, about 16 min of power a day.
- Replay for most of it, one formation, one seed for the errors, tracks taken as exact, protons only.
- **How it was run:** the test was stopped once for lack of memory, with 24 storms done, and continued from them with fewer processes and the same commit. The simulations were stopped with it and started anew. No result was looked at in between.
- **Mark D was reworded before the test:** see DL-270.

## Reproduce

    uv run python scripts/experiments/payload_check.py --out <dir> --build --workers 4
    uv run python scripts/experiments/payload_check.py --out <dir> --test --workers 4
    uv run python scripts/experiments/payload_check.py --out <dir> --full --workers 4      # about 40 min
    uv run python scripts/experiments/payload_check_recount.py

Files: [`payload_check_build.csv`](payload_check_build.csv), [`payload_check_test.csv`](payload_check_test.csv), [`payload_check_full.csv`](payload_check_full.csv), each with its `_meta.json`. The recount gives the same marks G, K, N and D without shared code.
