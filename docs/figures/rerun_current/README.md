# Report figures F2 - F7 at the current code (DL-159)

Drawn by `scripts/figures/make_figures.py --current` from the rerun in `docs/results/rerun_current/`, described in [`RERUN_CURRENT.md`](../../results/RERUN_CURRENT.md). They show the current values that the project README and the report quote. The same figures as first recorded are in the [folder above](../README.md), which also holds F1 and F8 - F13.

Regenerate with `uv run python scripts/figures/make_figures.py --current`. The rerun replaced only runs that the changed code affects; the other points are the recorded ones. The captions were checked against these data.

## F2. Held-out storms: retention change by arm

![F2. Held-out storms: retention change by arm](f2_heldout_retention.png)

Simulated: pooled change in retention against the baseline protection over the six held-out storms (mean and 95 % t-interval, n = 6), for both planners, driven by measured storm data (HELDOUT.md, DL-115). Retention is utility divided by the same planner's utility in the same window without the storm. The wide B4 interval under A1 measures B4's ownership-split defect, not the value of look-ahead.

Sources: `docs/results/rerun_current/heldout_summary.csv`

## F3. Ablations: science against hazard

![F3. Ablations: science against hazard](f3_ablations.png)

Simulated: what each part of the protection is worth. (a, c) Pooled change in retention when the part is removed (mean and 95 % t-interval). (b, d) Worst extra unprotected hazard on any spacecraft and storm in the same runs; it is equal for both planners, because protection does not depend on the planner. (a, b) The five Phase 5 storms (ABLATIONS.md, DL-108); (c, d) the six held-out storms (HELDOUT.md, DL-115). By spec §10.2 a gain that adds unprotected hazard is not better. In (a) the B3 + timeout intervals of A1 and A2 lie just above zero, and the B4 interval of A4 ends at zero; Findings 4 and 5 of RERUN_CURRENT.md say how fragile that is.

Sources: `docs/results/rerun_current/ablation_summary.csv`, `docs/results/rerun_current/heldout_summary.csv`

## F4. Protection tuning on the February 2024 storm

![F4. Protection tuning on the February 2024 storm](f4_protection_tuning.png)

Simulated: retention (mean of seeds 1 - 3) of each protection arm, planner B4, on the tuning storm (PROTECTION_TUNING.md). (a) Against the worst extra unprotected hazard. Arms right of the 600 s limit were not eligible (DL-101). At H = 1 200 s and D = 600 s no arm adds hazard, whatever its margin. Of the other arms, those with a ratio margin all add 70 s and those with a quantile margin none, and some points coincide. (b) The same arms by look-ahead H and release dwell D, which separates them; the dashed line is the baseline protection. The ring marks the chosen arm and the stroke the arms that were not eligible. The retention axis does not start at 0.

Sources: `docs/results/rerun_current/protection_tuning_summary.csv`

## F5. Spread formation on 23 - 24 March 2024

![F5. Spread formation on 23 - 24 March 2024](f5_spread_formation.png)

Simulated: (a) retention against QUIET at the same spacing, and (b) hours with all four spacecraft out of the tasking modes at once, against along-track spacing (B4, seeds 1 - 3 identical; SPREAD_FORMATION.md). The retention axis does not start at 0. Duplicates are not charged here: at 2 000 km shorter protection makes 108 duplicates and, charged, falls below the baseline.

Sources: `docs/results/rerun_current/spread_summary.csv`

## F6. Data latency and onset hazard

![F6. Data latency and onset hazard](f6_latency.png)

Simulated: baseline unprotected hazard (summed over the four spacecraft; all of it at onsets) against the latency of the measured-data series, on the four storms whose baseline has unprotected hazard (NEGATIVE_RESULTS.md N6). Open symbols, reached by dotted lines: 0 s is non-causal (the 5-min average is not yet complete) and is a bound only.

Sources: `docs/results/rerun_current/negative_results.json`

## F7. B4 ownership re-sync: tasks lost while available

![F7. B4 ownership re-sync: tasks lost while available](f7_resync_lost.png)

Simulated: tasks completed in the storm's B4 QUIET but lost while some spacecraft was in a tasking mode for a whole window, summed over the storm's arms, B4 against B4 + re-sync, on the development storms (five Phase 5 and six held-out storms) and the two spread runs (2 000 and 5 000 km) (seed 1; RESYNC_COMPARISON.md, DL-124). The number at each bar is its total; the upper bar of each pair is B4. The horizontal axis is broken where the slanted strokes are; both parts have the same scale. Solid: tasks whose owner views were split. These storms were used to develop the re-sync; on the two test storms nothing changed. Not shown: in the 2 000 km spread run the re-sync raised duplicates from 15 to 111.

Sources: `docs/results/rerun_current/resync_pairs.csv`
