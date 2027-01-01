# A missing radiation feed as an alarm

> **Status:** recorded 2026-12-31 from clean commit `bed9a98` (`git_dirty: false`; replay of 35 storms). Design and marks DL-264, published before the test; outcome DL-265. **All four marks are met, for each of three kinds of protection.** If a satellite acts as in an alarm after 40 min without a new proton reading, a feed that fails before a storm no longer leaves instruments on in danger. What is left is the 40 min themselves. A day without data in calm costs 10 % of a week's science.

## Question

If the feed of proton readings fails before a storm, no kind of protection tried here raises an alarm, the conventional shutdown included ([`TOGETHER_FAULTS.md`](TOGETHER_FAULTS.md)). Can a missing feed itself count as an alarm, after how long, and what does a false one cost?

## Method

- **Rule:** a spacecraft without a new valid proton reading for 40 min acts as in an alarm until the next one comes. It is off only near the danger zone, with the edge where it is taken without a magnetic reading, the widest the storm model knows. The rule can only close, never open.
- **Chosen** on 8 large storms of even years, out of waits of 20, 40, 70 and 120 min and two forms, off everywhere or off near the zone ([`feed_watch_build.csv`](feed_watch_build.csv)).
- **Tested once** on 35 other storms: the 21 large ones of odd years and the 14 since July 2023.
- **Protections:** the conventional shutdown, per pass, and [all improvements together](ALL_TOGETHER.md). A fifth of the limits, belt map, wider zone in alarms, 15 min restart.
- **Outages:** the whole feed gone for all four spacecraft. For 24 h from 12, 2 or 1 h before the first alarm, from the alarm itself, or from 6 h after it. And for 2, 6 or 24 h on the first day, before any storm.

## Result

| Mark, set before the test, for each protection | Needed | Found (worst of the three) | |
|---|---|---|---|
| **D** Added danger that is left, start from 12 h before the alarm to the alarm | at most 3 % on the mean | 1.9 % | met |
| on any storm, four spacecraft together | at most 7 200 s | 5 200 s | met |
| **N** Own science kept without an outage | at least 0.995 | 0.9997 | met |
| lost on any storm | at most 0.02 of a quiet week | 0.006 | met |
| **C** Outage in calm of 2, 6 and 24 h | at most 0.02, 0.04, 0.125 | 0.007, 0.024, 0.099 | met |
| **G** Together minus conventional, with outages and the rule | interval above 0 | +0.031 [+0.022, +0.040] | met |

Power on in danger that the outage adds, seconds per storm, four spacecraft together:

| Feed fails | Conventional, today | with the rule | Per pass, today | with the rule | Together, today | with the rule |
|---|---|---|---|---|---|---|
| 12 h before the alarm | 37 493 | −68 | 37 539 | −80 | 8 485 | 160 |
| 2 h before | 72 496 | −59 | 72 530 | −71 | 16 245 | 160 |
| 1 h before | 75 751 | −68 | 75 745 | −80 | 16 948 | 160 |
| with the alarm | 79 233 | 773 | 79 221 | 761 | 17 628 | 322 |
| 6 h after it (no mark) | 6 008 | −19 | 6 022 | −5 | 3 037 | 9 |

1. **The gap is closed.** Today a feed that fails 2 h before a conventional alarm leaves each satellite on in danger for about 5 h per storm. With the rule nothing is added on the mean. It is slightly below zero because the rule is off already when the real alarm would come.
2. **What is left is the wait.** If the feed fails with the alarm, 40 min pass first: about 3 min of danger per satellite and storm on the mean.
3. **The two worst storms had already begun.** In September 2001 (3 520 s) and at the end of October 2003 (5 200 s) the first alarm is at the very start of the replay. "12 h before" is then the start as well, so the 40 min fall into the storm. On the other 33 storms no danger is added if the feed fails an hour or more before the alarm.
4. **Ordinary gaps raise no false alarm** that costs anything. Conventional shutdown and per pass are unchanged on all 35 storms. For the combination one storm changes, by 0.006 of a week and 300 s more danger, because it switches at other times.
5. **The rule costs science where the feed is really gone.** Against no outage, 0.014 to 0.061 of a week. Today's supervisor loses nothing in these cases, but only because it works on in danger.

**Recount:** a script without shared code gives the same numbers from the table ([`feed_watch_recount.py`](../../scripts/experiments/feed_watch_recount.py)).

**Expected beforehand:** all four, since the building storms met them. A little danger left if the feed fails with the alarm.

## In the simulator

*Added 2026-12-31; design and marks DL-266, outcome DL-267, clean commit `336076e`.* The rule is now built into the supervisor. Two things were checked: that it is the rule tested above, and that it works in full simulations. **All four marks are met.**

| Mark | Needed | Found |
|---|---|---|
| **A** Same steps with science allowed as the tested rule, 43 storms | all | all of 102 million |
| **B** The same in 16 full simulations | never on where the rule is off; off where it is on in at most 0.1 % | no difference |
| **D** Observed in danger with the option | no more than today without an outage (0 s) | 0 s |
| **U** Science below the most that the permissions allow | at most 0.02 of a quiet week | 0.004 |

Full simulations, feed gone for 24 h from 2 h before the alarm. Science in points; a quiet week has 1 151 and 1 153.

| Storm | Protection | No outage | Outage, today | Outage, with the option | Observed in danger, today | with the option |
|---|---|---|---|---|---|---|
| July 2000 | conventional | 542 | 671 | 547 | 690 s | 0 |
| July 2000 | per pass | 610 | 716 | 592 | 690 s | 0 |
| March 2012 | conventional | 363 | 476 | 351 | 590 s | 0 |
| March 2012 | per pass | 482 | 575 | 450 | 590 s | 0 |

- **Without an outage the option changes nothing** in these two storms.
- **Observed is less than powered.** The seconds here count observations only, four spacecraft together. The table under *Result* counts the power.
- **The extra science of today's supervisor in an outage** is made without knowing of the danger.
- **Two storms, one planner** (B3 with timeout). The combination is not checked here, because its limit on switch-ons was not part of the simulator. *Checked since, with both built in: [`PAYLOAD_POWER.md`](PAYLOAD_POWER.md).*

## As the default, with four more planners

*Added 2026-12-31; design and marks DL-268, outcome DL-269, clean commit `1db5b43`.* Under `schema_version: 2` the rule works in every storm replay whose configuration says nothing about it. It was checked in 32 full simulations: November 2001 with the conventional shutdown and May 2024 per pass, each with B0, B1, B2 and B3. **All three marks are met.**

| Mark | Needed | Found |
|---|---|---|
| **P** Same steps with science allowed as the tested rule | never on where it is off; off where it is on in at most 0.1 % | no difference |
| **D** Observed in danger with the default | no more than without an outage (0 s) | 0 s in all 16 runs |
| **N** Cost without an outage | at most 0.02 of a quiet week | none |

Feed gone for 24 h from 2 h before the alarm. Science in points; a quiet week has 1 146 and 1 153 in all.

| Storm | Planner | No outage | Outage, without the rule | Outage, with the default | Observed in danger, without | with |
|---|---|---|---|---|---|---|
| November 2001, conventional | B0 | 438 | 567 | 437 | 700 s | 0 |
| | B1 | 448 | 580 | 450 | 730 s | 0 |
| | B2 | 448 | 580 | 450 | 730 s | 0 |
| | B3 | 487 | 616 | 486 | 730 s | 0 |
| May 2024, per pass | B0 | 639 | 727 | 609 | 690 s | 0 |
| | B1 | 599 | 695 | 577 | 690 s | 0 |
| | B2 | 599 | 695 | 577 | 690 s | 0 |
| | B3 | 788 | 846 | 728 | 690 s | 0 |

- **What an outage costs with the default:** 0.10 to 0.11 of a quiet week against the same outage without the rule, and at most 0.05 against no outage.
- **P says little about the planners.** The supervisor does not know which one runs, so agreement was expected. D is the mark that could have shown a planner observing where it should not.
- **Each kind of protection had one storm here.** B3 with timeout has two more of each ([above](#in-the-simulator)).

## What this means

- **It can be recommended for every kind of protection,** the conventional one included.
- **It is the default for new storm configurations,** those with `schema_version: 2` ([above](#as-the-default-with-four-more-planners)). Under version 1, which all recorded studies use, it is an option, `supervisor.missing_feed_s: 2400`, off unless set.
- **It is no replacement for a second source.** With one, a gap would cost neither danger nor science.

## Limits

- **The four marks of the test rest on a replay.** Full simulations were made for four storms only.
- **The whole feed fails, for all satellites, once.** A feed that repeats an old value with a new time stamp would not be noticed.
- **The wait was chosen for a feed with a reading every 5 min.** A slower one needs its own.
- **For G the means of five outages are taken for each storm.** Three storms are below zero, by at most 0.004. On the 14 recent storms the lead is +0.020, on the 21 older ones +0.038.
- **How it was run:** the test was stopped once for lack of memory. It was continued with fewer workers from the finished storms, with the same commit. No result was looked at in between.
- Tracks taken as exact, one formation, the modelled edge taken as true, protons only.

## Reproduce

    uv run python scripts/experiments/feed_watch.py --out <dir> --build --workers 7
    uv run python scripts/experiments/feed_watch.py --out <dir> --test --workers 2      # about 2 h
    uv run python scripts/experiments/feed_watch_recount.py
    uv run python scripts/experiments/feed_watch_option.py --out <dir> --workers 3      # about 1 h 40 min
    uv run python scripts/experiments/feed_default.py --out <dir> --workers 8           # about 25 min

Files: [`feed_watch_build.csv`](feed_watch_build.csv), [`feed_watch_test.csv`](feed_watch_test.csv), each with its `_meta.json`; [`feed_watch_option.csv`](feed_watch_option.csv) (replay) and [`feed_watch_option_full.csv`](feed_watch_option_full.csv) (simulations) with `feed_watch_option_meta.json`; [`feed_default.csv`](feed_default.csv) with `feed_default_meta.json`.
