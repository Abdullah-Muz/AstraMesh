# Report figures

Drawn by `scripts/figures/make_figures.py` from committed files only (`docs/results/` and the pinned `configs/data/` series); the script computes no new result. The PNGs are not byte-reproducible, so they are not hashed. Regenerate with:

    uv run python scripts/figures/make_figures.py

The style is set in `scripts/figures/paper_style.py`. `--pdf <folder>` also writes vector PDFs, which are not committed. A planner has the same colour and symbol in every figure.

**Two sets.** This folder holds every figure as first recorded; the dated results and gate pages use it. [`rerun_current/`](rerun_current/README.md) holds F2 - F7 drawn from the rerun at the current code (DL-159); the project README and the report use those. F1 and F8 - F13 have one version: the rerun replaced none of their data.

Simulated: the formation, utility, hazard and protection. Measured: GOES proton flux and OMNI SYM-H. No figure shows a real mission.

Data credits (GOES-18 SGPS: NOAA NCEI and GOES-R SEISS; OMNI: NASA/GSFC SPDF OMNIWeb, with the data citation) are in the project [README](../../README.md#external-data).

## F1. The March 2024 storm window (21 - 28 March)

![F1. The March 2024 storm window (21 - 28 March)](f1_storm_mar2024.png)

(a) Measured GOES ≥ 10 MeV proton flux (5-min records) and the P-B forecasts of the next-hour maximum, plotted at their issue time (record start + 600 s latency), with the three modelled spacecraft tolerances (dashed). (b) Measured OMNI SYM-H. The forecasts are model outputs from the pinned series; the tolerances are synthetic limits, not properties of a real payload. The whole 8-day pinned window is shown (21 - 28 Mar 2024); the onset is on 23 Mar.

Sources: `configs/data/fold_mar23_2024_series.json`

## F2. Held-out storms: retention change by arm

![F2. Held-out storms: retention change by arm](f2_heldout_retention.png)

Simulated: pooled change in retention against the baseline protection over the six held-out storms (mean and 95 % t-interval, n = 6), for both planners, driven by measured storm data (HELDOUT.md, DL-115). Retention is utility divided by the same planner's utility in the same window without the storm. The wide B4 interval under A1 measures B4's ownership-split defect, not the value of look-ahead.

Sources: `docs/results/heldout_summary.csv`

## F3. Ablations: science against hazard

![F3. Ablations: science against hazard](f3_ablations.png)

Simulated: what each part of the protection is worth. (a, c) Pooled change in retention when the part is removed (mean and 95 % t-interval). (b, d) Worst extra unprotected hazard on any spacecraft and storm in the same runs; it is equal for both planners, because protection does not depend on the planner. (a, b) The five Phase 5 storms (ABLATIONS.md, DL-108); (c, d) the six held-out storms (HELDOUT.md, DL-115). By spec §10.2 a gain that adds unprotected hazard is not better.

Sources: `docs/results/ablation_summary.csv`, `docs/results/heldout_summary.csv`

## F4. Protection tuning on the February 2024 storm

![F4. Protection tuning on the February 2024 storm](f4_protection_tuning.png)

Simulated: retention (mean of seeds 1 - 3) of each protection arm, planner B4, on the tuning storm (PROTECTION_TUNING.md). (a) Against the worst extra unprotected hazard. Arms right of the 600 s limit were not eligible (DL-101). The arms with a release margin share one hazard value per margin, and some points coincide. (b) The same arms by look-ahead H and release dwell D, which separates them; the dashed line is the baseline protection. The ring marks the chosen arm and the stroke the arms that were not eligible. The retention axis does not start at 0.

Sources: `docs/results/protection_tuning_summary.csv`

## F5. Spread formation on 23 - 24 March 2024

![F5. Spread formation on 23 - 24 March 2024](f5_spread_formation.png)

Simulated: (a) retention against QUIET at the same spacing, and (b) hours with all four spacecraft out of the tasking modes at once, against along-track spacing (B4, seeds 1 - 3 identical; SPREAD_FORMATION.md). The retention axis does not start at 0. Duplicates are not charged here: at 2 000 km shorter protection makes 108 duplicates and, charged, falls below the baseline.

Sources: `docs/results/spread_summary.csv`

## F6. Data latency and onset hazard

![F6. Data latency and onset hazard](f6_latency.png)

Simulated: baseline unprotected hazard (summed over the four spacecraft; all of it at onsets) against the latency of the measured-data series, on the four storms whose baseline has unprotected hazard (NEGATIVE_RESULTS.md N6). Open symbols, reached by dotted lines: 0 s is non-causal (the 5-min average is not yet complete) and is a bound only.

Sources: `docs/results/negative_results.json`

## F7. B4 ownership re-sync: tasks lost while available

![F7. B4 ownership re-sync: tasks lost while available](f7_resync_lost.png)

Simulated: tasks completed in the storm's B4 QUIET but lost while some spacecraft was in a tasking mode for a whole window, summed over the storm's arms, B4 against B4 + re-sync, on the development storms (five Phase 5 and six held-out storms) and the two spread runs (2 000 and 5 000 km) (seed 1; RESYNC_COMPARISON.md, DL-124). The number at each bar is its total; the upper bar of each pair is B4. The horizontal axis is broken where the slanted strokes are; both parts have the same scale. Solid: tasks whose owner views were split. These storms were used to develop the re-sync; on the two test storms nothing changed. Not shown: in the 2 000 km spread run the re-sync raised duplicates from 15 to 111.

Sources: `docs/results/resync_pairs.csv`

## F8. AstraMesh against Basilisk

![F8. AstraMesh against Basilisk](f8_basilisk.png)

Simulated: daily differences between AstraMesh and Basilisk propagations of the same cases over 8 days (BASILISK_COMPARISON.md, DL-118), on one logarithmic scale. (a) Position difference |Δr| for K1 - K3; dashed, drag's own effect under K3 for scale. (b) Difference |Δs| in the along-track spacing for K4; dashed, the spacing change it is compared with. Day 0 is left out: both programs start from the same state.

Sources: `docs/results/basilisk_daily.csv`

## F9. Proton forecast skill against horizon

![F9. Proton forecast skill against horizon](f9_forecast_skill.png)

Forecasts (P-B, P-C) and persistence (P-A) scored against measured GOES flux on the held-out storm week, 8 - 15 May 2024: (a) pinball loss of the median (lower is better) and (b) row-wise probability of detection at 100 pfu, with 95 % day-bootstrap intervals (STORM_FORECAST.md, DL-073). The three models are drawn side by side at each horizon. One storm week; intervals are coarse.

Sources: `docs/results/storm_forecast.csv`

## F10. Fault scenarios: science kept by planner

![F10. Fault scenarios: science kept by planner](f10_fault_retention.png)

Simulated: retention, the utility under each synthetic fault divided by the same planner's utility without it (mean and 95 % t-interval over 10 seeds; no bar where all ten runs are equal), for all nine scenarios of the recorded comparison (FAULT_COMPARISON.md, DL-058). Means below 0.985 are printed. No run can keep more than 1.00 (vertical line). The intervals are symmetric about the mean and are drawn as recorded, so three of them cross that line. Reacting to a fault does not always help. In S03 no planner notices the bad payload: B4 keeps as little as the static schedule, and B3 + timeout has a higher mean only because it gives all tasks to one spacecraft, which was the faulty one in one seed of ten. In S04 and S05 nothing is lost to begin with, and the reacting planners add 6 to 33 duplicate observations a run, which utility does not charge. Recorded at commit 311477a. The later changes to protection and to B4 (DL-095, DL-158) do not change the values shown, only B4's duplicates in S07 - S10. B1, B2 and B3 without a timeout are on the results page.

Sources: `docs/results/fault_comparison_summary.csv`

## F12. Twenty years of storms: protection only around the dangerous passes

![F12. Twenty years of storms: protection only around the dangerous passes](f12_past_storms.png)

Simulated: retention of B3 + timeout on each of 47 storms of 1997 - 2017 with the baseline protection and with protection only around the dangerous passes, joined by a line, against the peak of the measured GOES ≥ 10 MeV proton flux (PAST_STORMS.md, DL-176). One seed. No spacecraft has more unprotected hazard with the option, within the model of where protons reach. The retention axis does not start at 0.

Sources: `docs/results/past_storms_summary.csv`

## F13. The edge of the storm danger zone, measured by polar satellites

![F13. The edge of the storm danger zone, measured by polar satellites](f13_polar_check.png)

Measured: the invariant latitude at which NOAA POES and MetOp satellites saw the rate of protons above 16 MeV fall to half its polar value, for 15 888 crossings in 44 storms of 1998 - 2014 (points), with the median and the 5 - 95 % range in seven ranges of SYM-H, against the edge that the access model uses and the line 5° below it, under which per-pass protection lets a payload work (POLAR_CHECK.md, DL-181). The upper tail was not analysed.

Sources: `docs/results/polar_check_crossings.csv`

## F11. B4 on the May 2024 storm, with and without its experimental repair

![F11. B4 on the May 2024 storm, with and without its experimental repair](f11_b4_repair.png)

(a) Measured GOES ≥ 10 MeV proton flux, 8 - 15 May 2024. (b, c) Simulated, with one tolerance of 100 pfu for all four spacecraft (P-B, seed 1): the mode of each spacecraft, the same in both runs, and the priority points of the tasks completed so far. At the dashed line all four enter protection in the same step and B4 loses every remaining task (DL-155). With the provisional hand-on the tasks return to the spacecraft they came from. The repair is an experiment that failed one of its nine expectations: in two other storm runs at 20 km it repeats work that B4 does not (B4_PROVISIONAL.md, DL-164). This storm had been seen before.

Drawn by `scripts/figures/make_b4_repair.py`. Source: `docs/results/b4_repair_trace.json`

## Diagrams

[`d1_agent.png`](d1_agent.png) and [`d2_protection_modes.png`](d2_protection_modes.png), used in the project README, are drawn by `scripts/figures/make_diagrams.py`. They show how the code works and hold no results.
