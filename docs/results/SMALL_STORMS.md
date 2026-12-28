# The storms below 100 pfu, and what all storms cost in a year

> **Status:** recorded 2026-12-27 from clean commit `5cadb70` (`git_dirty: false`; replay of 62 storms, 12 full simulations). Data, design and marks DL-207, outcome DL-208. **All three marks are met, but the smaller storms matter little: with a fifth of the radiation limits they cost 2.5 % of the science each, against 32 % for the 49 larger ones, and the gain of per-pass protection is not worth having there. All 111 storms together cost 11.9 days of science in a typical active year with the baseline, 7.0 per pass with an instant restart and 9.5 with a restart of 15 min.** Owner review pending.

## Question

The 49 past storms all peak at 100 pfu or more. With limits near the flux at which NASA's CALIPSO was switched off (20 / 20 / 10 / 40 pfu, [`LOWER_LIMITS.md`](LOWER_LIMITS.md)), smaller storms count too. What do they cost, does per-pass protection help there, and what do all storms cost in a year?

## Method

- **Storms** (`scripts/data/make_small_storms.py`): every solar proton event of 1997 – 2017 by NOAA's threshold of 10 pfu that has no record in the 49 windows and stays below 100 pfu in its own window of 8 days. 62 windows, peaks 10.6 to 96.4 pfu. Six more are left out and listed in [`events.json`](../../configs/data/small_storms/events.json): four hold a record of 100 pfu or more, two have too few valid records.
- **Replay** (`scripts/experiments/small_storms.py`): as in [`RESTART_TIMES.md`](RESTART_TIMES.md), a fifth of the limits, warm-ups of 0 to 30 min. The science is that of the best assignment that sharing could reach.
- **Check:** two recorded storms repeat the rows of `RESTART_TIMES.md` exactly.
- **Full simulations** (B3 + timeout, 15 min): every twelfth of these storms by date (6), both kinds of protection.
- **Year:** the definitions of [`YEARLY_STORM_COST.md`](YEARLY_STORM_COST.md). Science days lost are (1 - science kept) x window length, and hours that two windows share count once.
- **Marks, set before the runs, for the small storms:**
  - **H:** no spacecraft has more unprotected hazard per pass than with the baseline, at any warm-up.
  - **G:** the 95 % interval of the gain lies above 0 at 5 and at 15 min.
  - **C:** every simulation comes within 0.02 of the quiet value of the best assignment, with duplicates charged, and its time off and hazard equal the replay's.

## Result

Science kept, mean of the 62 small storms:

| Warm-up | Baseline | Per pass | Gain [95 % interval] | Storms better / equal / worse | Gain on the 49 larger storms |
|---|---|---|---|---|---|
| None | 0.975 | 0.986 | +0.0110 [+0.0057, +0.0164] | 21 / 41 / 0 | +0.133 |
| 5 min | 0.974 | 0.985 | +0.0111 [+0.0057, +0.0164] | 21 / 41 / 0 | +0.127 |
| 10 min | 0.974 | 0.981 | +0.0075 [+0.0039, +0.0112] | 21 / 41 / 0 | +0.081 |
| 15 min | 0.973 | 0.980 | +0.0065 [+0.0034, +0.0096] | 21 / 41 / 0 | +0.069 |
| 20 min | 0.973 | 0.976 | +0.0036 [+0.0017, +0.0054] | 19 / 43 / 0 | +0.031 |
| 25 min | 0.973 | 0.974 | +0.0012 [+0.0004, +0.0019] | 11 / 51 / 0 | +0.007 |
| 30 min | 0.972 | 0.973 | +0.0003 [-0.0001, +0.0006] | 3 / 59 / 0 | +0.001 |

Science days lost in a year, all 111 storms:

| | Baseline | Per pass, instant restart | Per pass, 5 min | Per pass, 15 min |
|---|---|---|---|---|
| **Active year** (median of the seven of DL-196) | 11.9 | 7.0 | 7.3 | 9.5 |
| Median of all 21 years | 4.7 | 2.7 | 2.7 | 3.6 |
| Mean year | 6.3 | 3.7 | 3.8 | 5.0 |
| Worst year, 2001 | 25.2 | 14.6 | 15.4 | 20.3 |
| All 21 years together | 133.2 | 76.9 | 80.0 | 105.7 |

**Marks:** H, G and C are met. Eleven of the 12 simulations equal the best assignment, the largest shortfall is 0.0026, and nothing was observed twice.

1. **Smaller storms cost little.** 40 of the 62 cost nothing at all with the baseline. The 25 that peak below 20 pfu are all among them: they reach only the spacecraft with the lowest limit, and the others take over its tasks. The 20 storms from 40 to 100 pfu cost 7.7 % on average.
2. **Per pass is better there, but not worth having** by the rule of DL-202 (at least 0.02): +0.011 without a warm-up, +0.0065 at 15 min. It is never worse.
3. **The larger storms make the loss.** The 62 smaller ones hold a tenth of the days lost in 21 years. So the 49 larger storms were the ones to study.
4. **The year.** With the baseline, storms cost 11.9 days of science in a typical active year, near twice the 6.4 with the original limits. Per pass gives back 4.9 of them with an instant restart, 4.6 with 5 min and 2.5 with 15 min.
5. **Five years lost nothing.** 2007 – 2009 and 2016 had no storm by this rule, and 2010 had one that cost nothing. 2011 had no storm of 100 pfu and still lost 4.6 days.

**Expected beforehand:** all marks met. **Not as expected:** a small storm costs about a twelfth of a large one, not a third; the gain at 15 min is a third of the 0.02 expected; and the small storms add a tenth to the yearly loss, not a quarter to a third.

### Every year

Science days lost:

| Year | Baseline | Per pass, instant restart | Per pass, 15 min |
|---|---|---|---|
| 1997 | 2.4 | 1.4 | 1.8 |
| 1998 | 9.0 | 5.1 | 7.1 |
| 1999 | 1.2 | 0.7 | 0.9 |
| 2000 | 11.9 | 7.0 | 9.5 |
| 2001 | 25.2 | 14.6 | 20.3 |
| 2002 | 10.5 | 6.0 | 8.3 |
| 2003 | 7.8 | 4.5 | 6.3 |
| 2004 | 7.2 | 4.2 | 6.0 |
| 2005 | 16.1 | 9.3 | 12.6 |
| 2006 | 6.5 | 3.6 | 5.0 |
| 2007 | 0.0 | 0.0 | 0.0 |
| 2008 | 0.0 | 0.0 | 0.0 |
| 2009 | 0.0 | 0.0 | 0.0 |
| 2010 | 0.0 | 0.0 | 0.0 |
| 2011 | 4.6 | 2.5 | 3.5 |
| 2012 | 14.1 | 8.4 | 11.4 |
| 2013 | 4.7 | 2.7 | 3.6 |
| 2014 | 7.0 | 4.0 | 5.5 |
| 2015 | 1.5 | 0.9 | 1.3 |
| 2016 | 0.0 | 0.0 | 0.0 |
| 2017 | 3.5 | 2.0 | 2.7 |

## Limits

- **The yearly numbers are somewhat low.** About a tenth of the hours at or above 20 pfu (425 of 4 287) lie in no window, before or after those studied.
- **They are not directly comparable with `YEARLY_STORM_COST.md`,** which sums full simulations. The replay gives the best assignment; full simulations came within 0.02 of it wherever this was checked.
- **The full simulations say little here.** Five of the six storms drawn cost nothing, so only one tests a loss.
- **That the smallest storms cost nothing depends on the mix of limits.** If all four spacecraft had a limit of 10 pfu, no other could take over.
- The danger zone was checked at 50 pfu and more only, and the radiation belt over the South Atlantic is left out. [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) adds both for the 49 larger storms, not for these. One orbit, one seed, synthetic spacecraft and tasks.

## Reproduce

    uv run python scripts/data/make_small_storms.py --fetch                              # data
    uv run python scripts/data/make_small_storms.py                                      # the 62 series
    uv run python scripts/experiments/small_storms.py --out <dir> --workers 3             # replay
    uv run python scripts/experiments/small_storms.py --out <dir> --full --workers 2      # 12 simulations

Files: [`small_storms.csv`](small_storms.csv), [`small_storms_meta.json`](small_storms_meta.json) (replay), [`small_storms_full.csv`](small_storms_full.csv), [`small_storms_full_meta.json`](small_storms_full_meta.json) (simulations). `tests/unit/test_small_storms.py` decides the marks again from the two tables.
