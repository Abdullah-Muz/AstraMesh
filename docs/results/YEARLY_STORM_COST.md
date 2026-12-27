# What radiation storms cost in a year

> **Status:** complete, 2026-12-26 (DL-196). Recorded runs only, no new simulation. Owner review pending.

**In a typical active year, storms cost the simulated team of four satellites 6.4 working days of science, and 3.8 with per-pass protection. A quiet year has no storm of 100 pfu, and so no cost at that threshold.** Over the 21 years per pass wins back 40 % of the loss.

## Question

How many working days a year do solar radiation storms cost a satellite, in a quiet year and in an active one? How much of that does protection only around the dangerous passes win back?

## Result

| Science days lost in a year | Baseline protection | Per pass | Won back |
|---|---|---|---|
| Quiet year (median of the 7 with the fewest storm hours) | 0 | 0 | 0 |
| Active year (median of the 7 with the most) | **6.4** | **3.8** | 2.6 |
| Median of all 21 years | 1.2 | 0.8 | 0.5 |
| Worst year, 2001 | 13.3 | 8.1 | 5.2 |
| Mean year [95 % interval, n = 21] | 2.8 [1.5, 4.3] | 1.7 [0.9, 2.6] | 1.1 [0.6, 1.7] |
| All 21 years together | 57.9 | 34.8 | 23.2 |

Medians are taken column by column, so a row need not add up.

1. **Seven of the 21 years had no window:** 1999, 2007 – 2011 and 2016.
2. **The loss is small on average and uneven.** The mean year loses 0.8 % of its science with the baseline and 0.5 % per pass. 2001 alone holds 23 % of the loss of all 21 years.
3. **An instrument is off for longer than the science lost,** mostly because another satellite takes over the task: with a fixed schedule, where none does, the loss per storm (1.8 days) is as large as the off time ([`PAST_STORMS.md`](PAST_STORMS.md), 49 storms). In the median active year the instruments are off for 8.4 days with the baseline and 3.7 per pass.
4. **The four satellites differ.** In 2001 the one with the lowest radiation limit was off for 23.6 days with the baseline, the one with the highest for 13.4. Per pass: 10.5 and 6.0.

### Every year

Hours: measured flux of at least 100 pfu inside the windows. Off days: mean of the four satellites (lowest – highest).

| Year | Windows | Hours | Lost, baseline | Lost, per pass | Won back | Off days, baseline | Off days, per pass |
|---|---|---|---|---|---|---|---|
| 1997 | 1 | 31 | 1.2 | 0.7 | 0.5 | 1.6 (1.1 – 2.2) | 0.7 (0.5 – 0.9) |
| 1998 (active) | 5 | 133 | 4.2 | 2.4 | 1.7 | 6.2 (4.2 – 8.4) | 2.6 (1.8 – 3.6) |
| 1999 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2000 (active) | 4 | 172 | 6.4 | 3.8 | 2.6 | 8.4 (6.4 – 10.5) | 3.7 (2.9 – 4.7) |
| 2001 (active) | 8 | 410 | 13.3 | 8.1 | 5.2 | 19.1 (13.4 – 23.6) | 8.5 (6.0 – 10.5) |
| 2002 (active) | 6 | 122 | 3.6 | 2.2 | 1.4 | 6.2 (3.6 – 8.2) | 2.7 (1.5 – 3.5) |
| 2003 (active) | 2 | 128 | 5.1 | 2.9 | 2.1 | 6.2 (5.1 – 7.3) | 2.9 (2.4 – 3.4) |
| 2004 | 3 | 49 | 1.4 | 0.9 | 0.5 | 3.6 (1.5 – 6.2) | 1.7 (0.7 – 3.0) |
| 2005 (active) | 5 | 227 | 7.3 | 4.4 | 2.9 | 10.8 (7.3 – 13.8) | 4.7 (3.2 – 6.0) |
| 2006 | 2 | 116 | 3.7 | 2.1 | 1.6 | 5.2 (3.7 – 6.6) | 2.2 (1.6 – 2.8) |
| 2007 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2008 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2009 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2010 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2011 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2012 (active) | 5 | 204 | 6.9 | 4.2 | 2.7 | 9.9 (7.0 – 12.9) | 4.3 (3.1 – 5.6) |
| 2013 | 3 | 55 | 1.2 | 0.8 | 0.5 | 3.1 (1.2 – 4.4) | 1.3 (0.5 – 1.8) |
| 2014 | 3 | 54 | 2.0 | 1.1 | 0.8 | 3.4 (1.9 – 4.7) | 1.4 (0.8 – 2.0) |
| 2015 | 1 | 18 | 0.7 | 0.4 | 0.3 | 1.0 (0.7 – 1.3) | 0.4 (0.3 – 0.6) |
| 2016 (quiet) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2017 | 1 | 38 | 1.0 | 0.7 | 0.3 | 2.2 (1.0 – 3.0) | 1.0 (0.4 – 1.3) |

## Method (written before any yearly total was computed)

- **Data:** the recorded runs of the 49 storm windows of 1997 – 2017, planner B3 + timeout. No new simulation.
- **Science days lost** in a window: (1 - science with the storm / science of the same window without it) x length of the window (690 600 s, 7.99 days). One lost day is the science that the four satellites together make in one quiet day.
- **Instrument-off days** of a satellite: its time with the instrument switched off by the protection, in days. Given as the mean of the four satellites and their range. An off day is not a lost science day.
- **Won back:** the days with the baseline protection minus the days with per pass.
- **Year:** the year in which the window starts. A window that runs into the next year would be noted.
- **Overlap:** where a window begins before the last one has ended, the shared hours count once, for the earlier window. The recorded files hold totals only, so the later window's days are reduced by the share of its danger that lies in the shared hours: time with the measured flux at or above a satellite's limit, per satellite for off days and summed over the four for science days. Bounds: nothing removed (upper), and up to one science day removed per shared day (lower).
- **Coverage:** a year is complete if at least 95 % of its 5-min GOES records are valid, partial otherwise. A complete year without a window counts as zero.
- **Quiet and active:** no sunspot record of these years is in the repository, so the years are ranked by their hours at or above 100 pfu inside the windows (shared hours once). The seven highest are active, the seven lowest quiet. The contrast is then true by construction; only its size is a result.
- **Mean year:** 95 % percentile bootstrap over the 21 years (10 000 resamples, seed 0). Years follow each other in the solar cycle and are not independent. No trend and no forecast.

The losses of the single storms were already published in [`PAST_STORMS.md`](PAST_STORMS.md) when this was written. No definition was changed afterwards.

## Checks

- **Coverage:** the 5-min GOES files of all 252 months were read. At least 98.4 % of the records of every year are valid, so no year is partial. No quiet year has a record of 100 pfu.
- **Overlaps:** five windows start before the last one has ended and share 7 days in all. No window runs into the next year. The loss over 21 years is 58.4 days if nothing is removed, 57.9 as defined and 54.4 at the lower bound (per pass 35.1, 34.8 and 32.0). The medians in the table do not move.
- **Off time in the shared hours,** from a replay of the supervisor that gives the recorded off time of the five windows exactly: 1.27 days (mean of the four satellites) with the baseline and 0.58 per pass. The rule above removes 1.02 and 0.44, so the off days of all years together are 0.3 to 0.4 % too high.

## Limits

- **Lower bound for storm time.** Windows exist only for storms that reach 100 pfu, but one satellite switches off at 50. Windows also end after 8 days. Of the hours at or above 50 pfu, 300 of 2 715 lie outside the windows, and of those at or above 100 pfu, 110 of 1 869. The largest gaps are in 2017 (46 of 84 hours at 100 pfu: the storm of 10 September outlasts its window) and 2001 (33 of 443).
- **"None" in a quiet year means none at this threshold.** 2011 had 46 hours at or above 50 pfu and 1999 had 2. The other five had none.
- **Quiet and active are ranked by storm hours,** so that active years lose more is no finding.
- **Simulation.** Synthetic satellites and tasks, one orbit, one formation of four, one seed. Only the storms are measured. These are not outages of real satellites.
- **Not included:** the inner radiation belt over the South Atlantic, a separate daily cost ([`RADIATION_BELT.md`](RADIATION_BELT.md)), and any warm-up after a switch-on, which shrinks the gain ([`SWITCHING_COST.md`](SWITCHING_COST.md)).
- **Two solar cycles are too few** for a trend or a forecast. The interval treats the years as independent, which they are not.

## Reproduce

    uv run python scripts/experiments/yearly_storm_cost.py --out <dir>        # seconds
    uv run python scripts/experiments/yearly_storm_cost.py --overlaps         # the replay, 4 min
    uv run python scripts/experiments/yearly_storm_cost.py --out <dir> --goes data/raw/DS-13 <scan>/DS-13

The last line rebuilds the coverage table. `<scan>` is the folder filled by `scripts/data/make_past_storms.py --scan <scan>` (1 GB, not pinned).

Files: [`yearly_storm_cost.csv`](yearly_storm_cost.csv) (by year, with bounds), [`yearly_storm_cost_windows.csv`](yearly_storm_cost_windows.csv) (by window), [`yearly_storm_coverage.csv`](yearly_storm_coverage.csv), [`yearly_storm_cost_meta.json`](yearly_storm_cost_meta.json).
