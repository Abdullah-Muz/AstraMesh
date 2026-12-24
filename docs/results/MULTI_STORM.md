# Frozen forecast handover on four more storms

> **Status:** recorded 2026-11-12 from clean commit `f25e224` (`git_dirty: false`; 72 runs, 88 min on 12 workers). Phase 5 increment 4, room for methods (DL-098 scope A, DL-099, DL-100). Nothing was tuned: the setting is the one frozen in DL-096 (θ = 0.9, L = 30 min). Approved by the owner 2026-11-12. Wording of the findings and limits revised 2026-11-13 (DL-106 F2, F3); no result changed. Diagnostic now cited from the recorded file, and the 18 Jul onset and spread limits updated, 2026-11-13 (DL-106 F1, DL-108); no number changed.

> **Current values (note, 2026-12-24, DL-159).** 36 of the 72 recorded runs behind this page were recorded before a change of the code that alters them (36 with the earlier recovery rule (DL-158)). They were rerun. Utility changes in 12 of these runs: B3 + timeout, 1 067 recorded and 1 064 now, a change of −3; B4, 1 060 recorded and 1 057 now, a change of −3. Unprotected hazard, summed over the spacecraft, is unchanged. Changed verdicts: none. The text and tables below are as recorded; what changes on this page is listed under [Current values](#current-values-24-december-2026), and every value is in [`RERUN_CURRENT.md`](RERUN_CURRENT.md). `storm_diagnostics.json` was computed again from runs at the current code: 4 of its counts and times change.

## Setup

- **Storms:** four out-of-sample episodes from the training-period fold blocks (DL-098), each an 8-day pinned series with P-B fitted only before its fold's start (DL-099): **18 Jul 2023** (peak 668 pfu), **29 Jul 2023** (166 pfu), **29 Jan 2024** (153 pfu), **23 – 24 Mar 2024** (1 048 pfu, SYM-H −170 nT). Each run is 690 600 s from 00:10 UT on the window's first day.
- **Model:** DL-093 per-spacecraft risk (position-based access, age rule 3600 s, tolerances 100 / 100 / 50 / 200 pfu, no forecast outage), forecast P-B median.
- **Arms:** baseline (no policy; B4 with the DL-094 correction), candidate (DL-078 rule, frozen setting), QUIET (same window without environment, for retention). **Planners:** B3 + timeout, B4. **Seeds:** 1 – 3.
- **Test:** retention gain (candidate − baseline, ÷ QUIET) per storm, then pooled over the four storms (paired over storms, not seeds) with a 95 % t-interval and Wilcoxon test; DL-094's rule rejects the hypothesis when the interval includes 0 or lies below it.
- **Reproduce:** `uv run python scripts/experiments/multi_storm_comparison.py --out <dir>` (about 1.5 h on 12 workers; each B3 run takes 23 – 30 min, each B4 run about 2 min). Files: [`multi_storm_runs.csv`](multi_storm_runs.csv), [`multi_storm_summary.csv`](multi_storm_summary.csv), [`multi_storm_meta.json`](multi_storm_meta.json).

## Results

Every group gave the same outcome on all three seeds, so each cell below is one value.

| Storm | Planner | Baseline | Candidate | QUIET | Baseline retention | Gain | Window releases |
|---|---|---|---|---|---|---|---|
| 18 Jul 2023 | B3 + timeout | 1 067 (320) | 1 067 (320) | 1 133 (340) | 0.942 | 0 | 0 |
| 18 Jul 2023 | B4 | 1 060 (318) | 1 060 (318) | 1 133 (340) | 0.936 | 0 | 1 |
| 29 Jul 2023 | B3 + timeout | 1 131 (339) | 1 131 (339) | 1 140 (342) | 0.992 | 0 | 6 |
| 29 Jul 2023 | B4 | 1 131 (339) | 1 131 (339) | 1 140 (342) | 0.992 | 0 | 1 |
| 29 Jan 2024 | B3 + timeout | 1 136 (341) | 1 136 (341) | 1 136 (341) | 1.000 | 0 | 1 |
| 29 Jan 2024 | B4 | 1 136 (341) | 1 136 (341) | 1 136 (341) | 1.000 | 0 | 2 |
| 23 Mar 2024 | B3 + timeout | 969 (291) | 969 (291) | 1 136 (341) | 0.853 | 0 | 2 |
| 23 Mar 2024 | B4 | 969 (291) | 969 (291) | 1 136 (341) | 0.853 | 0 | 1 |
| **Pooled over storms** | **B3 + timeout** | | | | | **0 [0, 0]**, Wilcoxon p = 1.0 | |
| **Pooled over storms** | **B4** | | | | | **0 [0, 0]**, Wilcoxon p = 1.0 | |

Utilities in points (tasks completed of 345 – 347 in brackets). The duplicate-charging utility gives the same values (no duplicates in any run). Window releases are the candidate's early claim releases per run (0 in every baseline). The baseline count of tasks handed on (B4 `task_taken_over`, 226 – 246 per run) differs from the candidate by at most one.

**Protection (identical in both arms, every storm and planner):** hazard at the spacecraft 17.4 h (18 Jul), 8.8 h, 3.0 h, 37.9 h (23 Mar), summed over the four spacecraft; protected time 75 h, 54 h, 16 h, 136 h. Unprotected hazard is 0 except on 18 Jul 2023: 600 s each on sc00, sc01 and sc02 (0.5 h in all), with 50 s of exposure, in both arms. No payload step ran in a protected mode in any run.

**Why nothing could be recovered (diagnostic, B4, seed 1).** Recorded in [`storm_diagnostics.json`](storm_diagnostics.json) (`scripts/experiments/storm_diagnostics.py`, clean commit `16f038e`, DL-108; first run as an unrecorded script, with the same counts). The script reruns QUIET and baseline and, for each task completed in QUIET but not in the baseline, checked every spacecraft with an access window to that task's region: was it in a tasking mode (NOMINAL or STORM_WATCH) for its whole window? **23 Mar 2024:** 50 tasks lost; for 49, every spacecraft with access was protected for that task's entire window (32 priority 3, 17 priority 4, from the first, unrecorded script; the recorded file has the counts only); for 1, a peer was available throughout. **18 Jul 2023:** 22 lost; 19 with no spacecraft available, 3 with a peer available throughout. Most of the storm loss therefore happens while every spacecraft that can see the region is protected, which fits a close formation (four spacecraft 20 km apart in one train, a few seconds apart) passing through the same radiation environment. No handover rule, learned or not, can move a task to a spacecraft that is also protected.

## Findings

1. **The candidate changes no outcome on any of the four storms, under either planner.** The pooled gain is exactly 0 with a degenerate interval [0, 0]; by DL-094's rule the hypothesis is **rejected for both planners** on these storms. With seeds changing no outcome, the sample is the four storms (n = 4): the result excludes any gain on these storms, not a small gain on storms of other shapes. The candidate does act (0 – 6 early releases per run), but every released task is completed or lost exactly as in the baseline. *(Corrected 2026-12-23: this said 1 – 6. B3 + timeout releases nothing on 18 Jul 2023, as the table shows. The recorded file and the verdicts are unchanged.)*
2. **The May 2024 B3 gain (+1 task, DL-097) does not recur.** On the five storms now measured (May plus these four), the candidate's total effect is one task on one storm under one planner.
3. **These storms do cost science, unlike May.** Retention falls to 0.853 on 23 Mar 2024 and 0.94 on 18 Jul 2023 (against 0.994 – 0.996 on May), so DL-098's search for room worked. But the room sits where no peer can absorb it: 68 of the 72 lost tasks the diagnostic classified (94 %) had no spacecraft in a tasking mode for their whole window.
4. **What remains recoverable is small.** The diagnostic finds 4 tasks across the two costly storms that a peer could in principle have taken; neither arm takes them. Why B4 misses them was not investigated.
5. **18 Jul 2023 leaves 0.5 h of unprotected hazard** (sc00 – sc02, 600 s each) in both arms. The handover rule cannot change protection by design (DL-079); this is a property of the forecast and supervisor on that storm. Located in DL-108 ([`ABLATIONS.md`](ABLATIONS.md)): each spacecraft is in STORM_WATCH when the true flux crosses its tolerance and protects 600 s later, the same in every ablation; 600 s equals the series' data latency.
6. **Seeds again change nothing** (as in DL-096 and DL-097); three seeds per group are effectively one sample, and the variation that matters here is between storms.

## Limits

- Four storms; with zero difference on all of them the pooled test has no spread to measure, and the result says nothing about storms of other shapes.
- The diagnostic is one seed, B4 only (recorded separately, DL-108). The B3 losses were not classified.
- The setting was frozen on B4-only tuning (DL-094); B3 was not tuned.
- The formation geometry (four spacecraft, 20 km along-track spacing) makes simultaneous protection likely. A spread formation was tested afterwards on 23 Mar 2024 only (DL-108).
- **Generality (DL-106 F3):** at 20 km along-track spacing every task has windows on all four spacecraft, and the four cross each hazard region within seconds of each other. The conclusions hold for this close formation, not for constellations in general; a spread formation trades shared hazard for shared tasks (DL-105 preview). The recorded spread run ([`SPREAD_FORMATION.md`](SPREAD_FORMATION.md), DL-108) finds that spreading to 5 000 km does not reduce the 23 Mar 2024 loss under the baseline protection, which protects the same at every spacing.

## Current values (24 December 2026)

From the rerun at the current code (DL-159, DL-163). Rows not listed here did not change.

| Where | Recorded | Current |
|---|---|---|
| 18 Jul 2023, B3 + timeout | 1 067 (320 tasks), retention 0.942 | 1 064 (319), 0.939, both arms |
| 18 Jul 2023, B4 | 1 060 (318), 0.936 | 1 057 (317), 0.933, both arms |
| 29 Jul 2023, B3 + timeout, early releases | 6 | 4 (0 – 4 over all runs) |
| Protected time, four spacecraft | 75, 54, 16 and 136 h | 75, 57, 16 and 137 h |
| 18 Jul 2023, lost tasks | 22; 19 with no spacecraft available | 23; 20 with none |
| Finding on the lost tasks | retention 0.94 on 18 Jul 2023; 68 of 72 classified tasks (94 %) | 0.93; 69 of 73 (95 %) |

The candidate is still rejected under both planners.
