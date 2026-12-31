# An always-observing payload with everything at once

> **Status:** recorded 2026-12-31 from clean commit `3dfc788` (`git_dirty: false`; replay of 14 storms). Design and marks DL-259, outcome DL-260. **Five of six marks are met and one failed. With only 4 switch-ons a day and an instant restart the rule on board keeps 0.898 of what hindsight keeps, where 0.9 was needed, so 4 a day is not dependable. With 8 a day, per-pass protection still pays with the South Atlantic belt, the wider closed zone, a restart after every switch-off and switch-ons chosen on board all at once: a team of four keeps 0.100 more of the time with an instant restart and 0.035 more with 15 min. The price: three of the four payloads are off most of the time when there is no storm.** Owner review pending.

## Question

Per-pass protection pays for a payload that observes all the time ([`ALWAYS_ON.md`](ALWAYS_ON.md)), also with switch-ons chosen on board ([`SWITCH_REPAIR.md`](SWITCH_REPAIR.md)). Near the South Atlantic it needs a wider closed zone ([`WIDER_ZONE.md`](WIDER_ZONE.md)). Each was tested without the others. The belt also switches a payload off on calm days, and every return costs a switch-on and a restart. Does the gain survive all of it together?

## Method

- **Replay** of [`RECENT_BELT.md`](RECENT_BELT.md) with a fifth of the limits (20 / 20 / 10 / 40 pfu). The belt map is closed at any time, the wider zone during a storm alarm. A payload restarts at once or in 15 min after every switch-off, belt crossings included.
- **What counts** is the team's time: at least one of the four payloads is on. It is given as a share of the whole window of 8 days. The time on of all four is reported too.
- **Budget:** 8 switch-ons per payload and day, or 4, chosen step by step from what a satellite knows at the time. 1 % of the reports between satellites are lost.
- **The rule.** *Without an alarm* one powered payload is enough. The one with the highest limit goes first, if need be with a switch-on of the next day. *In an alarm* the payloads take turns, longest stretches first.
- **Chosen** on 28 storms of 1998 – 2014. The repaired rule of [`SWITCH_REPAIR.md`](SWITCH_REPAIR.md) switches all four on again after each belt crossing. With 8 a day it kept 0.98 / 0.96 of the gain there, with 4 a day only 0.34 / 0.50.
- **Test:** once, on the 14 storms of July 2023 to January 2026. No rule had run on them with the belt.
- **Safety:** a rule may only power a payload where per pass with map and zone would. The script stops if it does not.
- **Marks, set before the test,** each for both restart times:
  - **G:** with 8 a day the 95 % interval of the gain over the conventional shutdown lies above 0 and the mean is at least 0.02.
  - **K:** with 8 a day at least 0.95 of the gain of per pass without a budget is kept.
  - **H:** with 4 a day at least 0.9 of the gain with hindsight and the same budget.
  - **B:** with 8 and with 4 a day no storm keeps less than with the conventional shutdown.
  - **N:** with 8 a day at most 4 switch-ons per payload and day on average, and never more than 10 on one day.
  - **R:** as K, with 30 % of the reports lost.

## Result

| Mark | Needed | Instant | 15 min | |
|---|---|---|---|---|
| **H**, share of hindsight, 4 a day | ≥ 0.9 | **0.898** | 0.982 | **failed** |
| G, gain with 8 a day | ≥ 0.02, interval above 0 | +0.100 [+0.065, +0.135] | +0.035 [+0.022, +0.048] | met |
| K, share of the full gain | ≥ 0.95 | 0.989 | 0.985 | met |
| B, least gain on a storm, 8 / 4 a day | ≥ 0 | +0.022 / +0.019 | +0.007 / +0.007 | met |
| N, switch-ons a day, mean / most | ≤ 4 / ≤ 10 | 3.1 / 9 | 2.5 / 9 | met |
| R, share of the full gain, 30 % lost | ≥ 0.95 | 0.976 | 0.985 | met |

**The team's time,** mean of the 14 storms, instant / 15 min:

| | Kept | Gain | Share of the full gain | Switch-ons per payload and day |
|---|---|---|---|---|
| No storm, belt only | 0.952 / 0.885 | | | |
| Conventional shutdown | 0.742 / 0.688 | | | 5.8 |
| Per pass, no budget | 0.844 / 0.724 | +0.101 / +0.036 | 1 | 15.6 |
| **New rule, 8 a day** | 0.842 / 0.723 | **+0.100 / +0.035** | 0.989 / 0.985 | 3.1 / 2.5 |
| Repaired rule of DL-246, 8 a day | 0.840 / 0.722 | +0.098 / +0.034 | 0.964 / 0.954 | 7.5 / 6.8 |
| New rule, 4 a day | 0.808 / 0.716 | +0.065 / +0.028 | 0.645 / 0.789 | 2.2 / 2.2 |
| Repaired rule of DL-246, 4 a day | 0.756 / 0.695 | +0.013 / +0.007 | 0.132 / 0.208 | 6.0 / 6.0 |
| New rule, 8 a day, no contact | 0.785 / 0.706 | +0.043 / +0.018 | 0.421 / 0.495 | 8.3 / 8.0 |

1. **The gain holds with everything at once,** at about three quarters of its size on the older building storms (+0.131 / +0.048).
2. **With 15 min it is modest.** The interval ends just above 0.02, and three of the 14 storms gain less than 0.02 (0.0073, 0.0150 and 0.0199).
3. **The belt breaks the older rule at 4 a day.** It uses 6 instead of 4 and its gain is no longer clearly above 0.
4. **Without contact** less than half of the gain is left.

**Expected beforehand:** gains near +0.100 and +0.036, G, K and the mean of N met; H with an instant restart, B and the 10 of N open. All hold. **Not foreseen:** the belt costs more switch-ons today than on the building storms (below).

**Recount:** a separate program without shared code (`dl259_recount.py`) gives the same marks.

## The price

**All four payloads together are on for less time than with the conventional shutdown:** 0.446 less of the window with an instant restart, 0.416 less with 15 min. Without an alarm one payload does the work and three stay off. The rule is only for a team that sees the same ground. If each payload measures something of its own, the repaired rule of DL-246 with 8 a day gains +0.025 / +0.009 in the time of all four, for about 7 switch-ons a day.

**The conventional shutdown could save switch-ons in the same way.** If one payload is enough, it needs 1.3 a day, not 5.8, and keeps the same time. So the new rule costs about twice as many switch-ons as a conventional shutdown that shares, not fewer.

## Why mark H failed

*Looked at after the result.* The rule spends the switch-ons it lacks later on the calm days.

| With 4 a day, mean of a storm | Instant | 15 min |
|---|---|---|
| Behind hindsight during alarms | 2.0 h | 0.64 h |
| Of it on days that began with borrowed switch-ons to pay back | 88 % | 96 % |
| Ahead of hindsight without an alarm | 0.5 h | 0.54 h |
| Share of hindsight, as tested | 0.898 | 0.982 |
| Share if switch-ons without an alarm did not count | 1.03 | 1.10 |

- **The debt comes from the belt.** Without an alarm the payload that does the work switches on after every crossing, more often than 4 times a day, and borrows. On a day with an alarm the team then starts with about 3 of its 16 switch-ons missing. Hindsight never borrows: it gives up some calm time and has all 16. The last row is no fair comparison, because hindsight still pays for its calm days. It shows only that the counting of calm switch-ons is enough to explain the gap.
- **The belt is crossed more often than on the building storms:** a payload leaves the closed map 7.9 times a day here and 6.4 times there. By year of the storm the number grows steadily, from 5.9 in 1998 to 7.0 in 2014 and 8.1 in 2025. The map is the same for all years, but it is laid on the magnetic field of the year. This was not foreseen. It fits the fall from 0.934 on the building storms to 0.898, but how much of it this explains was not separated.
- **With 8 a day it does not matter:** five payload-days in all go over the budget with an instant restart, and nothing is owed at the end.

No rule is changed because of this. Sharing the calm days among the four, or giving up short calm stretches, would have to be tested on other storms.

## What this means for a user

- **Plan with 8 switch-ons a day** for four satellites in turns. On most days a payload needs far fewer, but the one that carries the calm days needs up to 9.
- **4 a day is not dependable.** It beat the conventional shutdown on every storm, but it is not kept as a limit: on 20 % of the payload-days more are used, up to 9.
- **Let one payload work on calm days** if all see the same ground. That halves the switch-ons and costs the team nothing.
- **The satellites must be in contact.** Three in ten reports may be lost, not all.

## By storm

Gain of the team's time over the conventional shutdown, new rule with 8 a day:

| First day | Instant | 15 min |
|---|---|---|
| 16 Jul 2023 | +0.082 | +0.029 |
| 27 Jul 2023 | +0.068 | +0.025 |
| 27 Jan 2024 | +0.022 | +0.007 |
| 8 Feb 2024 | +0.198 | +0.074 |
| 21 Mar 2024 | +0.104 | +0.034 |
| 8 May 2024 | +0.129 | +0.041 |
| 6 Jun 2024 | +0.074 | +0.029 |
| 7 Oct 2024 | +0.097 | +0.034 |
| 25 Oct 2024 | +0.253 | +0.093 |
| 19 Nov 2024 | +0.055 | +0.020 |
| 30 Mar 2025 | +0.069 | +0.027 |
| 30 May 2025 | +0.043 | +0.015 |
| 9 Nov 2025 | +0.094 | +0.030 |
| 17 Jan 2026 | +0.114 | +0.038 |

## Limits

- **A count on the replay, not a simulation.** The simulator has no payload that observes all the time and does not restart one after a belt crossing.
- **14 storms,** weaker than the older ones. Their gains without the belt and the science with it were known before.
- **Mark H is kind to the rule,** because hindsight may not borrow from the next day.
- **A payload that fails without saying so** would keep its peers off. That was not tried.
- **Belt and tracks are taken as exact.** The belt map comes from satellite data of 2000 to 2005; only the field is that of the storm's year.
- **Protons only.** The per-pass rule is not shown to be safe for heavy ions ([`HEAVY_IONS.md`](HEAVY_IONS.md)).
- One orbit (525 km, 97.5°), one formation, one ratio between the limits.

## Reproduce

    uv run python scripts/experiments/together_always.py --out <dir> --build --workers 4   # about 25 min
    uv run python scripts/experiments/together_always.py --out <dir> --test --workers 4    # about 10 min
    uv run python scripts/experiments/together_always_after.py --out <dir> --workers 4
    python3 scripts/experiments/dl259_recount.py test

Files: [`together_always_test.csv`](together_always_test.csv), [`together_always_test_meta.json`](together_always_test_meta.json) (test), [`together_always_build.csv`](together_always_build.csv), [`together_always_build_meta.json`](together_always_build_meta.json) (building storms), [`together_always_after.csv`](together_always_after.csv), [`together_always_after_meta.json`](together_always_after_meta.json) (why mark H failed). `tests/unit/test_together_always.py` decides the marks again from the tables.
