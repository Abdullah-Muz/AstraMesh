# A repair of the switching rules, and turns without contact

> **Status:** recorded 2026-12-30 from clean commit `5997bf2` (`git_dirty: false`; replay of 76 storms). The tables of the building storms and of the borrowed switch-ons were made afterwards from clean commit `ef0d123`, with the same rules. Design and marks DL-246, outcome DL-247. **Three of four marks are met and one failed. Turns fixed in advance, for satellites without any contact, failed: with few targets and a restart of 15 min they keep 0.936 of what hindsight keeps, where 0.95 was needed. In the other three cases they are met with 0.966 to 0.977. The repair holds: with half the switch-ons the rules now keep 0.96 to 0.99 of it, and no storm is worse than with the conventional shutdown. It costs about one more switch-on per satellite and storm, and single days above the budget.** Owner review pending.

## Question

[`ONLINE_SWITCHING.md`](ONLINE_SWITCHING.md) left two things open. With half the switch-ons and a restart of 15 min the rules on board were not dependable. And turns fixed in advance looked good for satellites that have lost contact, but had been tried only on the storms used for building. Does a repair of the first hold on new storms, and do the fixed turns?

## Method

- **The repair, one change to both rules:** when no alarm is up, a payload is always switched on. If the day's switch-ons are gone it borrows one from the next day, which then has one less, and a debt is carried on. The conventional shutdown makes this switch-on too, and it brings the most hours. In the failed cases it was the one that was missing.
- **What follows by construction:** no storm can be worse than with the conventional shutdown. The script checks it; it is no result.
- **Chosen** on the 28 building storms among five repairs, by the measure of DL-235. Holding switch-ons back instead of borrowing did worse there than no repair.
- **Fixed turns:** unchanged. During an alarm each satellite uses only every fourth pass from pole to pole, so no message is needed.
- **Test:** once, on 76 storms on which no switching rule had run: the 14 of 2023 – 2026 and the 62 below 100 pfu of [`SMALL_STORMS.md`](SMALL_STORMS.md), with a fifth of the limits. The storms that suggested the repair are left out.
- **Marks, set before the test,** each for both kinds of payload and both restart times. The full number is 4 switch-ons a day for few targets and 8 each for four satellites in turns.
  - **L:** with half of it the repaired rule keeps at least 0.9 of the gain with hindsight, on all 76 storms and on the 14 recent ones alone.
  - **P:** with half of it, it keeps on average no less than the old rule.
  - **H:** with all of it at least 0.95 of the gain with hindsight, and on every storm at most 0.01 of a quiet week less than hindsight.
  - **T:** fixed turns, without contact and with the full number, keep at least 0.95 of the gain with hindsight, on all storms and on the 14 alone.

## Result

| Mark | Needed | Few targets: instant | 15 min | Always observing: instant | 15 min | |
|---|---|---|---|---|---|---|
| **T**, all 76 storms | ≥ 0.95 | 0.971 | **0.936** | 0.977 | 0.966 | **failed** |
| T, 14 recent storms | ≥ 0.95 | 0.983 | 0.962 | 0.974 | 0.963 | met |
| L, all 76 storms | ≥ 0.9 | 0.986 | 0.981 | 0.974 | 0.961 | met |
| L, 14 recent storms | ≥ 0.9 | 1.003 | 0.991 | 0.977 | 0.957 | met |
| P, change in quiet weeks | ≥ 0 | +0.0007 | +0.00005 | +0.0006 | +0.0009 | met |
| H, share | ≥ 0.95 | 0.999 | 0.994 | 0.996 | 0.987 | met |
| H, worst storm | ≤ 0.01 | 0.0026 | 0.0035 | 0.0010 | 0.0053 | met |

A share above 1 is possible because hindsight here keeps to the budget on every day and does not borrow.

**Half the switch-ons, before and after,** share of the gain with hindsight [95 % interval over the storms]:

| | Old rule | Repaired | Storms below the conventional shutdown | Switch-ons per satellite and storm | Most on one day |
|---|---|---|---|---|---|
| Few targets, instant | 0.959 [0.92, 0.99] | 0.986 [0.96, 1.00] | 0 → 0 | 1.4 → 2.1 | 2 → 4 |
| Few targets, 15 min | 0.978 [0.95, 1.00] | 0.981 [0.96, 1.00] | 0 → 0 | 1.1 → 1.9 | 2 → 3 |
| Always observing, instant | 0.949 [0.91, 0.98] | 0.974 [0.96, 0.98] | 0 → 0 | 2.9 → 3.7 | 4 → 6 |
| Always observing, 15 min | **0.886** [0.80, 0.95] | **0.961** [0.95, 0.98] | **2** → 0 | 2.8 → 3.7 | 4 → 6 |

1. **The repair holds where the old rule failed again.** When always observing with 15 min, the old rule falls short on these storms too: 0.886, and two storms below the conventional shutdown (August 2012 and May 2025). The repaired one keeps 0.961.
2. **For few targets it changes little.** With 15 min one storm is better, one is worse and 74 are the same.
3. **Fixed turns are close, but not good enough** for few targets with a slow restart. One storm there falls below the conventional shutdown.

**Expected beforehand:** H met; L and P open when always observing, T open when always observing with 15 min. **Expected wrongly:** T failed elsewhere, for few targets, where the building storms had given 0.980.

**Recount:** a separate script gives the same shares and marks from the table.

## Recent and small storms apart

*Not a mark, except where stated above.* Share of the gain with hindsight, instant / 15 min:

| | 14 recent storms | 62 small storms |
|---|---|---|
| Gain to be had, few targets | 0.093 / 0.048 | 0.011 / 0.007 |
| Repaired, half, few targets | 1.003 / 0.991 | 0.955 / 0.965 |
| Repaired, half, always observing | 0.977 / 0.957 | 0.970 / 0.967 |
| Fixed turns, few targets | 0.983 / 0.962 | 0.949 / **0.893** |
| Fixed turns, always observing | 0.974 / 0.963 | 0.983 / 0.972 |

40 of the small storms cost nothing with either shutdown for few targets, so they say nothing here. 36 of the 76 carry the result.

## How often a switch-on is borrowed

*Counted after the result.*

| | Storms with a day over the budget, recent / small | Such days, all payloads | Largest debt of a payload | Switch-ons still owed at the end, of all made |
|---|---|---|---|---|
| Few targets, 2 a day, instant | 6 of 14 / 7 of 62 | 19 | 2 | 0 of 649 |
| Few targets, 2 a day, 15 min | 2 of 14 / 5 of 62 | 13 | 2 | 0 of 579 |
| Few targets, 4 a day, instant | 0 of 14 / 0 of 62 | 0 | 0 | 0 of 690 |
| Few targets, 4 a day, 15 min | 0 of 14 / 0 of 62 | 0 | 0 | 0 of 586 |
| Always observing, 4 a day, instant | 4 of 14 / 4 of 62 | 14 | 2 | 0 of 1127 |
| Always observing, 4 a day, 15 min | 4 of 14 / 4 of 62 | 14 | 2 | 0 of 1116 |
| Always observing, 8 a day, instant | 0 of 14 / 0 of 62 | 0 | 0 | 0 of 1439 |
| Always observing, 8 a day, 15 min | 0 of 14 / 0 of 62 | 0 | 0 | 0 of 1423 |

With the full number nothing is ever borrowed. With half of it a day over the budget occurs on 14 of the 76 storms, and every debt is paid back. Borrowing does not explain all of the extra switch-ons: most of them are ends of an alarm within the budget, where the old rule waited for something to observe or for its turn.

## Why the fixed turns failed

*Looked at after the result.* One storm makes 38 % of the loss: the end of August 2012. It is the same fault as before. The alarm of the satellite with the highest limit ended three times on one day. Its four switch-ons were gone before the last end, and it stayed off for five hours, until midnight, although its alarm was over. The other three were still in alarm and waiting for their own passes. Without this storm the share would be 0.960. The fixed turns do not have the repair. Both together would be the next thing to try, on other storms. That is not done here, and the mark stays failed.

## What this means for a user

- **Always switch on when the alarm is over,** whatever the counter says. With that, half the switch-ons are enough: 2 a day for few targets and 4 each for four satellites in turns, on average and not as a hard limit. If a day may never have more, plan with the full number.
- **Half the switch-ons still cost something when always observing:** even with hindsight 4 a day keep only about three quarters of the whole gain.
- **Satellites that take turns need contact.** Fixed turns are a stopgap. They come close, but have not passed.

## Limits

- **Few storms matter,** and the small ones bring little gain, so their shares are uncertain.
- **A count on the replay.** The planner must be told which payload is powered ([`ONLINE_SWITCHING.md`](ONLINE_SWITCHING.md)).
- **Debts are paid late.** On these storms every borrowed switch-on was paid back within the window. The rule does not guarantee that.
- **The comparison is kind to the repair,** because hindsight may not borrow.
- **One orbit, one set of targets, tracks taken as exact, protons only,** without the radiation belt. *(Added 2026-12-31:)* with the belt this repair does not work with 4 switch-ons a day: it switches on after every crossing and keeps 0.72 of the gain with an instant restart and 0.75 with 15 min on the building storms. A form that fits is in [`ALL_TOGETHER.md`](ALL_TOGETHER.md) (DL-257, DL-258).

## Reproduce

    uv run python scripts/experiments/switch_repair.py --out <dir> --build --workers 3
    uv run python scripts/experiments/switch_repair.py --out <dir> --test --workers 3
    uv run python scripts/experiments/switch_repair_borrowed.py --out <dir> --workers 3
    uv run python scripts/experiments/dl246_recount.py

Files: [`switch_repair_test.csv`](switch_repair_test.csv), [`switch_repair_test_meta.json`](switch_repair_test_meta.json) (test), [`switch_repair_build.csv`](switch_repair_build.csv), [`switch_repair_build_meta.json`](switch_repair_build_meta.json) (building storms), [`switch_repair_borrowed.csv`](switch_repair_borrowed.csv), [`switch_repair_borrowed_meta.json`](switch_repair_borrowed_meta.json) (borrowed switch-ons). `tests/unit/test_switch_repair.py` decides the marks again from the table.
