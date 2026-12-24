# Storm results at the current code

> **Status:** recorded 2026-12-24 from clean commit `507bff5` (stage 1) and `e88e938` (stage 2) (`git_dirty: false`; 451 configurations, 604 runs of 15 studies; 5.0 h in the last attempt, 351 configurations kept from interrupted attempts). Design DL-159. Owner review pending.

## What was rerun, and why

- **Recovery rule (DL-158):** a spacecraft now leaves RECOVERY only with valid, low radiation. Every recorded run whose mode history this changes was rerun: 401 runs here.
- **B4 on May 2024 (DL-155):** the B4 rows of `storm_replay.csv` (all ten seeds) and of `per_spacecraft_risk_cases.csv` were recorded before the B4 correction of DL-095: 110 runs. B0 and B4 + re-sync on P-A, P-B and P-C (18 runs) are new references.
- **Unchanged runs:** 60 runs were repeated because a summary needs data their recorded row does not hold, and 15 as controls.
- **All other recorded rows are reused.** A replay of the supervisor predicts the same modes for them, and C1 tests that prediction by full runs.
- **The recorded files, tables and figures stay as they are.** On this page "recorded" is the earlier value and "current" the rerun one. Bold marks a value that changed.
- One simulation serves all studies with the same configuration hash. Each study's own functions give its rows, intervals and verdicts.
- **Reproduce:** `uv run --locked python scripts/experiments/rerun_current.py --out <dir> --stage 1` (and `--stage 2`); this page: `scripts/experiments/build_rerun_page.py`, with the Findings from `scripts/experiments/rerun_current_findings.md`.
- **Files** in `docs/results/rerun_current/`: `rerun_current_runs*.csv` (old and new side by side), the rerun rows and summaries under the recorded names, `storm_replay_reference.csv`, `rerun_current_verdicts*.json` and `rerun_current_meta.json`.

## Expectations stated before the runs

From the header of the script and DL-159. They were not blind: about 50 of the configurations had been run before, unrecorded. C1 – C8 are recomputed from the csv files, C9 with the studies' own functions.

|  | Expectation | Result |
|---|---|---|
| C1 | Unchanged runs give their recorded row again (gate of the script) | **Held where measured** (45 of 75 runs); **30 compared only in part** |
| C2 | No payload step in a protected mode (gate of the script) | **Held where measured** (344 of 604 runs); **260 not measured** |
| C3 | Hazard time as recorded | **Held where measured** (352 of 555 runs); **203 not measured** |
| C4 | Unprotected hazard rises for no spacecraft | **Held where measured** (352 of 555 runs); **203 not measured** |
| C5 | DL-158 runs: protected time falls for no spacecraft and rises for at least one | **Held where measured** (242 of 401 runs); **159 not measured** |
| C6 | DL-155 rows, P-C excepted: protection as recorded | **Held** (110 runs) |
| C7 | DL-158 runs: utility does not rise and falls by at most 20 points | **Held where measured** (358 of 391 runs); **33 not measured** |
| C8 | B4 keeps 366 – 382 points in the May 2024 replays | **Held** (110 runs) |
| C8 | B0 and B4 + re-sync keep at least 900 points there | **Held** (18 runs) |
| C9 | No verdict of a study with a stated rule changes | **Held where measured** (53 of 66 verdicts, those that use rerun rows); **13 not measured**: they use no rerun row |

### What was measured

Counted from the files. A run is one configuration in one study, so a configuration that serves several studies counts in each; it may be measured in one of them and not in another. The last column but one counts the configurations that no study measured.

|  | Runs it covers | Measured | Not measured | Wait for stage 2 | Configurations never measured | Not measured, by study |
|---|---|---|---|---|---|---|
| C1 | 75 | 45 | 30 | 0 | 16 of 46 | Negative results: 27; Storm diagnostics: 3 |
| C2 | 604 | 344 | 260 | 0 | 143 of 451 | Ownership re-sync: 57; B4 status on mode change: 99; Negative results: 52; Storm diagnostics: 5; Forecast handover, May 2024: 31; Recorded diagnostics: 6; Per-spacecraft risk cases: 10 |
| C3 | 555 | 352 | 203 | 0 | 115 of 431 | Negative results: 40; Storm diagnostics: 3; Ownership re-sync: 42; B4 status on mode change: 84; Recorded diagnostics: 6; Per-spacecraft risk cases: 10; May 2024 references: 18 |
| C4 | 555 | 352 | 203 | 0 | 115 of 431 | Negative results: 40; Storm diagnostics: 3; Ownership re-sync: 42; B4 status on mode change: 84; Recorded diagnostics: 6; Per-spacecraft risk cases: 10; May 2024 references: 18 |
| C5 | 401 | 242 | 159 | 0 | 71 of 277 | Ownership re-sync: 42; B4 status on mode change: 84; Negative results: 25; Storm diagnostics: 2; Recorded diagnostics: 6 |
| C6 | 110 | 110 | 0 | 0 | 0 of 110 | – |
| C7 | 391 | 358 | 33 | 0 | 5 of 267 | Negative results: 25; Storm diagnostics: 2; Recorded diagnostics: 6 |
| C8 (B4) | 110 | 110 | 0 | 0 | 0 of 110 | – |
| C8 (references) | 18 | 18 | 0 | 0 | 0 of 18 | – |

- **C1:** "measured" means compared in every recorded column. The others were compared in part (see Limits).
- **C2:** for an unchanged run the value is the recorded one, which C1 shows to be unchanged.
- **C3, C4** cover the runs with a storm. The new references have no recorded run to compare with.

C9, in verdicts:

| Study | Verdicts | Use rerun rows | Use none: not measured | Wait for stage 2 |
|---|---|---|---|---|
| Forecast handover, May 2024 | 2 | 0 | 2 | 0 |
| Forecast handover, four more storms | 12 | 10 | 2 | 0 |
| Shorter protection | 4 | 4 | 0 | 0 |
| Protection tuning | 1 | 1 | 0 | 0 |
| Ownership re-sync | 12 | 10 | 2 | 0 |
| B4 status on mode change | 28 | 24 | 4 | 0 |
| Held-out storms | 7 | 4 | 3 | 0 |

Not measured, because none of their rows is replaced: Forecast handover, May 2024: B3 + timeout / hypothesis, B4 / hypothesis; Forecast handover, four more storms: B3 + timeout / hazard_identical / jan29_2024, B4 / hazard_identical / jan29_2024; Ownership re-sync: test / R5_quiet_unchanged / held, development / R5_quiet_unchanged / held; B4 status on mode change: b4_status / test / F4_quiet_unchanged / held, b4_status / development / F4_quiet_unchanged / held, b4_status_resync / test / F4_quiet_unchanged / held, b4_status_resync / development / F4_quiet_unchanged / held; Held-out storms: E1_handover_no_reliable_gain / held, E3_reconciliation_costs_science / held, E4_ablations_add_hazard_on_most_storms / held / A3 no hysteresis. Found by putting invented values into the replaced rows and judging again (`verdict_inputs.py`). That a verdict uses rerun rows does not mean that they could easily change it: a pooled interval also holds storms that were not rerun.

### Exceptions

None of the measured cases failed.

## Verdicts and intervals

### Changed verdicts

| Study | Verdict | Stated rule | Recorded | Current |
|---|---|---|---|---|
| Ablations | B3 + timeout / interval / A1 no look-ahead | no | includes 0 | **above 0** |
| Ablations | B3 + timeout / interval / A2 no forecast | no | includes 0 | **above 0** |

### Changed details of verdicts

Which runs fail an expectation, and the counts behind it. C9 is judged on the verdicts above, as fixed in DL-159 before the runs.

| Study | Detail | Recorded | Current |
|---|---|---|---|
| Held-out storms | E4_ablations_add_hazard_on_most_storms / storms_with_extra_unprotected / A1 no look-ahead / B3 + timeout | 3 | 2 |
| Held-out storms | E4_ablations_add_hazard_on_most_storms / storms_with_extra_unprotected / A1 no look-ahead / B4 | 3 | 2 |
| B4 status on mode change | b4_status / development / totals / var_split | 609 | 608 |
| B4 status on mode change | b4_status / development / totals / b4_lost_available_split | 248 | 247 |
| B4 status on mode change | b4_status_resync / development / totals / var_split | 549 | 548 |
| B4 status on mode change | b4_status_resync / development / totals / b4_lost_available_split | 248 | 247 |

### Changed intervals

Means with 95 % intervals. The last column says whether the interval's position against zero changed (retention changes and gains only).

| Study | Interval | Recorded | Current | Side of zero changed |
|---|---|---|---|---|
| May 2024 storm replay | B3 + timeout, P-C, utility | 946.0 [946.0, 946.0] | 943.0 [943.0, 943.0] | – |
| May 2024 storm replay | B3 + timeout, P-C, retention | 0.832746 [0.832746, 0.832746] | 0.830106 [0.830106, 0.830106] | – |
| May 2024 storm replay | B4, P-A, utility | 1 036.0 [1 036.0, 1 036.0] | 376.0 [376.0, 376.0] | – |
| May 2024 storm replay | B4, P-A, retention | 0.911972 [0.911972, 0.911972] | 0.330986 [0.330986, 0.330986] | – |
| May 2024 storm replay | B4, P-B, utility | 980.0 [980.0, 980.0] | 372.0 [372.0, 372.0] | – |
| May 2024 storm replay | B4, P-B, retention | 0.862676 [0.862676, 0.862676] | 0.327465 [0.327465, 0.327465] | – |
| May 2024 storm replay | B4, P-C, utility | 946.0 [946.0, 946.0] | 372.0 [372.0, 372.0] | – |
| May 2024 storm replay | B4, P-C, retention | 0.832746 [0.832746, 0.832746] | 0.327465 [0.327465, 0.327465] | – |
| May 2024 storm replay | B4, P-B/q90, utility | 906.0 [906.0, 906.0] | 372.0 [372.0, 372.0] | – |
| May 2024 storm replay | B4, P-B/q90, retention | 0.797535 [0.797535, 0.797535] | 0.327465 [0.327465, 0.327465] | – |
| May 2024 storm replay | B4, P-C/q90, utility | 921.0 [921.0, 921.0] | 372.0 [372.0, 372.0] | – |
| May 2024 storm replay | B4, P-C/q90, retention | 0.810739 [0.810739, 0.810739] | 0.327465 [0.327465, 0.327465] | – |
| May 2024 storm replay | B4, P-A/tol50, utility | 828.0 [828.0, 828.0] | 372.0 [372.0, 372.0] | – |
| May 2024 storm replay | B4, P-A/tol50, retention | 0.728873 [0.728873, 0.728873] | 0.327465 [0.327465, 0.327465] | – |
| May 2024 storm replay | B4, P-B/tol50, utility | 818.0 [818.0, 818.0] | 366.0 [366.0, 366.0] | – |
| May 2024 storm replay | B4, P-B/tol50, retention | 0.720070 [0.720070, 0.720070] | 0.322183 [0.322183, 0.322183] | – |
| May 2024 storm replay | B4, P-C/tol50, utility | 795.0 [795.0, 795.0] | 366.0 [366.0, 366.0] | – |
| May 2024 storm replay | B4, P-C/tol50, retention | 0.699824 [0.699824, 0.699824] | 0.322183 [0.322183, 0.322183] | – |
| May 2024 storm replay | B4, P-A/tol200, utility | 1 122.0 [1 122.0, 1 122.0] | 382.0 [382.0, 382.0] | – |
| May 2024 storm replay | B4, P-A/tol200, retention | 0.987676 [0.987676, 0.987676] | 0.336268 [0.336268, 0.336268] | – |
| May 2024 storm replay | B4, P-B/tol200, utility | 1 122.0 [1 122.0, 1 122.0] | 382.0 [382.0, 382.0] | – |
| May 2024 storm replay | B4, P-B/tol200, retention | 0.987676 [0.987676, 0.987676] | 0.336268 [0.336268, 0.336268] | – |
| May 2024 storm replay | B4, P-C/tol200, utility | 1 118.0 [1 118.0, 1 118.0] | 382.0 [382.0, 382.0] | – |
| May 2024 storm replay | B4, P-C/tol200, retention | 0.984155 [0.984155, 0.984155] | 0.336268 [0.336268, 0.336268] | – |
| Shorter protection | pooled over storms (utility), B3 + timeout | 0.007042 [−0.004902, 0.018985] | 0.007704 [−0.004906, 0.020313] | no |
| Shorter protection | pooled over storms (utility_dup_charged), B3 + timeout | 0.007042 [−0.004902, 0.018985] | 0.007704 [−0.004906, 0.020313] | no |
| Shorter protection | pooled over storms (utility), B4 | 0.005283 [−0.005026, 0.015593] | 0.005945 [−0.006150, 0.018041] | no |
| Shorter protection | pooled over storms (utility_dup_charged), B4 | 0.005283 [−0.005026, 0.015593] | 0.005945 [−0.006150, 0.018041] | no |
| Ablations | pooled over storms, B3 + timeout, A1 no look-ahead | 0.002461 [−0.000465, 0.005387] | 0.002991 [0.000603, 0.005378] | **includes 0 → above 0** |
| Ablations | pooled over storms, B3 + timeout, A2 no forecast | 0.003516 [−0.000914, 0.007945] | 0.004045 [0.000224, 0.007867] | **includes 0 → above 0** |
| Ablations | pooled over storms, B3 + timeout, A3 no hysteresis | 0.004758 [−0.003428, 0.012944] | 0.005288 [−0.004298, 0.014874] | no |
| Ablations | pooled over storms, B3 + timeout, no_reconciliation | −0.055257 [−0.109936, −0.000578] | −0.056485 [−0.111536, −0.001435] | no |
| Ablations | pooled over storms, B4, A1 no look-ahead | 0.002989 [−0.001059, 0.007037] | 0.003519 [−0.000914, 0.007952] | no |
| Ablations | pooled over storms, B4, A2 no forecast | 0.002811 [−0.002029, 0.007651] | 0.003341 [−0.001114, 0.007796] | no |
| Ablations | pooled over storms, B4, A3 no hysteresis | 0.005285 [−0.003093, 0.013662] | 0.005814 [−0.003880, 0.015508] | no |
| Ablations | pooled over storms, B4, no_reconciliation | −0.053493 [−0.107764, 0.000778] | −0.054721 [−0.109442, 0.000000] | no; now ends at zero |
| Held-out storms | pooled: all test storms, B3 + timeout, A1 no look-ahead | 0.010886 [−0.010339, 0.032110] | 0.010003 [−0.010041, 0.030046] | no |
| Held-out storms | pooled: v3-0-2, B3 + timeout, A1 no look-ahead | 0.010062 [−0.017874, 0.037998] | 0.009532 [−0.016933, 0.035998] | no |
| Held-out storms | pooled: all test storms, B3 + timeout, A2 no forecast | 0.008679 [−0.012299, 0.029657] | 0.006325 [−0.008615, 0.021265] | no |
| Held-out storms | pooled: v3-0-2, B3 + timeout, A2 no forecast | 0.009885 [−0.017561, 0.037331] | 0.007061 [−0.012543, 0.026665] | no |
| Held-out storms | pooled: all test storms, B4, A1 no look-ahead | −0.084067 [−0.302066, 0.133931] | −0.084509 [−0.302158, 0.133140] | no |
| Held-out storms | pooled: v3-0-2, B4, A1 no look-ahead | −0.091172 [−0.378533, 0.196189] | −0.091702 [−0.378573, 0.195170] | no |
| Held-out storms | pooled: all test storms, B4, A2 no forecast | 0.007796 [−0.012245, 0.027838] | 0.005443 [−0.008548, 0.019434] | no |
| Held-out storms | pooled: v3-0-2, B4, A2 no forecast | 0.009356 [−0.016620, 0.035331] | 0.006531 [−0.011603, 0.024665] | no |

## Recorded against current, by study

Only runs whose recorded row was out of date. Seeds with equal values share a row; "–" means that the study's table does not hold the quantity.

### May 2024 storm replay

[`STORM_REPLAY.md`](STORM_REPLAY.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| P-A, B4 | 1 – 10 | 1 036 → **376** | 311 → **113** | 0 | – | 9 600 | 58.33 |
| P-B, B4 | 1 – 10 | 980 → **372** | 295 → **112** | 0 | – | 1 200 | 83.33 |
| P-C, B3 + timeout | 1 – 10 | 946 → **943** | 285 → **284** | 0 | – | 0 | 111.00 → **113.33** |
| P-C, B4 | 1 – 10 | 946 → **372** | 285 → **112** | 0 | – | 0 | 111.00 → **113.33** |
| P-B/q90, B4 | 1 – 10 | 906 → **372** | 272 → **112** | 0 | – | 0 | 149.00 |
| P-C/q90, B4 | 1 – 10 | 921 → **372** | 277 → **112** | 0 | – | 0 | 141.67 |
| P-A/tol50, B4 | 1 – 10 | 828 → **372** | 249 → **112** | 0 | – | 9 600 | 194.33 |
| P-B/tol50, B4 | 1 – 10 | 818 → **366** | 246 → **110** | 0 | – | 2 400 | 203.00 |
| P-C/tol50, B4 | 1 – 10 | 795 → **366** | 239 → **110** | 0 | – | 1 200 | 222.00 |
| P-A/tol200, B4 | 1 – 10 | 1 122 → **382** | 337 → **115** | 0 | – | 1 200 | 3.00 |
| P-B/tol200, B4 | 1 – 10 | 1 122 → **382** | 337 → **115** | 0 | – | 1 200 | 3.00 |
| P-C/tol200, B4 | 1 – 10 | 1 118 → **382** | 336 → **115** | 0 | – | 1 200 | 4.67 |

B4 beside the new references, utility:

| Variant | Seeds | B4, recorded | B4, current | B4 + re-sync, current | B0, current |
|---|---|---|---|---|---|
| P-A | 1 – 3 | 1 036 | 376 | 1 036 | 1 036 |
| P-B | 1 – 3 | 980 | 372 | 980 | 980 |
| P-C | 1 – 3 | 946 | 372 | 943 | 943 |

### Per-spacecraft risk cases

[`PER_SPACECRAFT_RISK.md`](PER_SPACECRAFT_RISK.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| `phase4` | 1 | 980 → **372** | 295 → **112** | 0 | – | – | – |
| `position` | 1 | 980 → **372** | 295 → **112** | 0 | – | – | – |
| `position+tolerances` | 1 | 1 122 → **1 115** | 337 → **335** | 170 → **0** | – | – | – |
| `position+outage` | 1 | 1 008 → **476** | 303 → **143** | 137 → **0** | – | – | – |
| `main` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |
| `main/cap8` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |
| `main/nocap` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |
| `main/slope0.5` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |
| `main/slope1.5` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |
| `main/stormer_noshift` | 1 | 1 136 → **1 129** | 341 → **339** | 290 → **0** | – | – | – |

### Forecast handover, May 2024

[`HANDOVER_COMPARISON.md`](HANDOVER_COMPARISON.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| S11-H, P-C, B3 + timeout, Baseline | 1 | 1 132 | 340 | 1 | −0.10 % | 680 | 109.42 → **110.58** |
| S11-H, P-C, B3 + timeout, Baseline | 2 – 5 | 1 132 | 340 | 0 | −0.10 % | 680 | 109.42 → **110.58** |
| S11-H, P-C, B3 + timeout, Forecast handover | 1 | 1 136 | 341 | 1 | −0.10 % | 680 | 109.42 → **110.58** |
| S11-H, P-C, B3 + timeout, Forecast handover | 2 – 5 | 1 136 | 341 | 0 | −0.10 % | 680 | 109.42 → **110.58** |
| S11-H, P-C, B4, Baseline | 1 – 10 | 1 129 | 339 | 0 | −0.21 % | 680 | 109.42 → **110.58** |
| S11-H, P-C, B4, Forecast handover | 1 – 10 | 1 129 | 339 | 0 | −0.20 % | 680 | 109.42 → **110.58** |

### Forecast handover, four more storms

[`MULTI_STORM.md`](MULTI_STORM.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 18 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 067 → **1 064** | 320 → **319** | 0 | – | 1 800 | 75.25 → **75.42** |
| 18 Jul 2023, B3 + timeout, Forecast handover | 1 – 3 | 1 067 → **1 064** | 320 → **319** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 29 Jul 2023, B3 + timeout, Forecast handover | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B3 + timeout, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 23 Mar 2024, B3 + timeout, Forecast handover | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 18 Jul 2023, B4, Baseline | 1 – 3 | 1 060 → **1 057** | 318 → **317** | 0 | – | 1 800 | 75.25 → **75.42** |
| 18 Jul 2023, B4, Forecast handover | 1 – 3 | 1 060 → **1 057** | 318 → **317** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B4, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 29 Jul 2023, B4, Forecast handover | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B4, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 23 Mar 2024, B4, Forecast handover | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |

### Protection tuning

[`PROTECTION_TUNING.md`](PROTECTION_TUNING.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| `pt:300:300:q90` | 1 – 3 | 651 | 195 | 0 | – | 0 | 117.43 → **117.67** |
| `pt:600:300:q90` | 1 – 3 | 648 | 194 | 0 | – | 0 | 137.92 → **138.32** |
| `pt:1200:300:ratio_0.9` | 1 – 3 | 1 063 | 319 | 0 | – | 130 | 156.15 → **156.38** |
| `pt:1200:300:q90` | 1 – 3 | 633 | 190 | 0 | – | 0 | 180.74 → **181.14** |
| `pt:1200:600:none` | 1 – 3 | 1 090 → **1 087** | 327 → **326** | 0 | – | 730 → **0** | 152.34 → **158.81** |
| `pt:1200:600:ratio_0.9` | 1 – 3 | 1 006 | 302 | 0 | – | 130 → **0** | 173.87 → **179.85** |
| `pt:1200:600:q90` | 1 – 3 | 587 | 176 | 0 | – | 0 | 202.09 → **210.74** |

### Shorter protection

[`PROTECTION_COMPARISON.md`](PROTECTION_COMPARISON.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 18 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 067 → **1 064** | 320 → **319** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B3 + timeout, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 18 Jul 2023, B4, Baseline | 1 – 3 | 1 060 → **1 057** | 318 → **317** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B4, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B4, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |

### Ablations

[`ABLATIONS.md`](ABLATIONS.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 18 Jul 2023, B4, Baseline | 1 – 3 | 1 060 → **1 057** | 318 → **317** | 0 | – | 1 800 | 75.25 → **75.42** |
| 18 Jul 2023, B4, A1 no look-ahead | 1 – 3 | 1 064 | 319 | 0 | – | 1 800 | 66.48 → **66.76** |
| 29 Jul 2023, B4, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 29 Jul 2023, B4, A1 no look-ahead | 1 – 3 | 1 140 | 342 | 0 | – | 390 → **0** | 40.72 → **41.12** |
| 29 Jan 2024, B4, A1 no look-ahead | 1 – 3 | 1 136 | 341 | 0 | – | 0 | 11.73 → **12.60** |
| 23 Mar 2024, B4, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 23 Mar 2024, B4, A1 no look-ahead | 1 – 3 | 973 | 292 | 0 | – | 670 → **70** | 130.30 → **131.79** |
| May 2024, B4, A1 no look-ahead | 1 – 3 | 1 129 | 339 | 0 | – | 1 010 | 72.54 → **73.85** |
| 18 Jul 2023, B0, Baseline | 1 – 3 | 1 027 → **1 024** | 308 → **307** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B0, Baseline | 1 – 3 | 1 061 → **1 054** | 318 → **316** | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B0, Baseline | 1 – 3 | 939 | 282 | 0 | – | 0 | 136.17 → **136.75** |
| 18 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 067 → **1 064** | 320 → **319** | 0 | – | 1 800 | 75.25 → **75.42** |
| 29 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 131 | 339 | 0 | – | 0 | 54.17 → **56.67** |
| 23 Mar 2024, B3 + timeout, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 18 Jul 2023, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 067 | 320 | 0 | – | 1 800 | 66.48 → **66.76** |
| 29 Jul 2023, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 137 | 341 | 0 | – | 390 → **0** | 40.72 → **41.12** |
| 29 Jan 2024, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 136 | 341 | 0 | – | 0 | 11.73 → **12.60** |
| 23 Mar 2024, B3 + timeout, A1 no look-ahead | 1 – 3 | 973 | 292 | 0 | – | 670 → **70** | 130.30 → **131.79** |
| May 2024, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 136 | 341 | 0 | – | 1 010 | 72.54 → **73.85** |

### Held-out storms

[`HELDOUT.md`](HELDOUT.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 6 Jun 2024, B4, A1 no look-ahead | 1 – 3 | 1 068 | 320 | 0 | – | 480 | 77.41 → **78.30** |
| 25 Oct 2024, B4, Shorter | 1 – 3 | 910 | 273 | 0 | – | 0 | 189.92 → **190.42** |
| 25 Oct 2024, B4, A1 no look-ahead | 1 – 3 | 921 → **918** | 276 → **275** | 0 | – | 410 → **0** | 235.21 → **236.97** |
| 25 Oct 2024, B4, A2 no forecast | 1 – 3 | 920 → **904** | 276 → **271** | 0 | – | 290 | 253.00 → **255.08** |
| 30 Mar 2025, B4, A1 no look-ahead | 1 – 3 | 1 134 | 340 | 0 | – | 120 | 35.41 → **36.27** |
| 9 Nov 2025, B4, A1 no look-ahead | 1 – 3 | 1 017 | 305 | 0 | – | 520 | 134.86 → **135.72** |
| 17 Jan 2026, B4, A1 no look-ahead | 1 – 3 | 919 | 276 | 0 | – | 1 400 | 132.27 → **133.27** |
| 17 Jan 2026, B4, A2 no forecast | 1 – 3 | 974 | 293 | 0 | – | 1 600 → **1 190** | 133.83 → **134.17** |
| 25 Oct 2024, B3 + timeout, Shorter | 1 – 3 | 942 | 281 | 0 | – | 0 | 189.92 → **190.42** |
| 6 Jun 2024, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 071 | 321 | 0 | – | 480 | 77.41 → **78.30** |
| 25 Oct 2024, B3 + timeout, A1 no look-ahead | 1 – 3 | 924 → **921** | 277 → **276** | 0 | – | 410 → **0** | 235.21 → **236.97** |
| 30 Mar 2025, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 137 | 341 | 0 | – | 120 | 35.41 → **36.27** |
| 9 Nov 2025, B3 + timeout, A1 no look-ahead | 1 – 3 | 1 017 | 305 | 0 | – | 520 | 134.86 → **135.72** |
| 17 Jan 2026, B3 + timeout, A1 no look-ahead | 1 – 3 | 988 → **985** | 297 → **296** | 0 | – | 1 400 | 132.27 → **133.27** |
| 25 Oct 2024, B3 + timeout, A2 no forecast | 1 – 3 | 923 → **907** | 277 → **272** | 0 | – | 290 | 253.00 → **255.08** |
| 17 Jan 2026, B3 + timeout, A2 no forecast | 1, 2 | 974 | 293 | 0 | – | 1 600 → **1 190** | 133.83 → **134.17** |
| 17 Jan 2026, B3 + timeout, A2 no forecast | 3 | 974 | 293 | 0 → **1** | – | 1 600 → **1 190** | 133.83 → **134.17** |

### Spread formation

[`SPREAD_FORMATION.md`](SPREAD_FORMATION.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 20 km, Baseline | 1 – 3 | 969 | 291 | 0 | – | 0 | 136.17 → **136.75** |
| 500 km, Baseline | 1 – 3 | 987 | 296 | 0 | – | 30 | 136.17 → **136.75** |
| 2 000 km, Baseline | 1 – 3 | 2 095 → **2 092** | 629 → **628** | 15 | – | 420 | 136.17 → **136.75** |
| 5 000 km, Baseline | 1 – 3 | 3 746 → **3 743** | 1 124 → **1 123** | 0 | – | 570 | 136.17 → **136.75** |

### Ownership re-sync

[`RESYNC_COMPARISON.md`](RESYNC_COMPARISON.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 18 Jul 2023, Baseline, B4 | 1 | 1 060 → **1 057** | 318 → **317** | 0 | −0.04 % | – | – |
| 18 Jul 2023, Baseline, B4 + re-sync | 1 | 1 067 → **1 064** | 320 → **319** | 0 | −0.04 % | – | – |
| 18 Jul 2023, A1 no look-ahead, B4 | 1 | 1 064 | 319 | 0 | −0.17 % | – | – |
| 18 Jul 2023, A1 no look-ahead, B4 + re-sync | 1 | 1 067 | 320 | 0 | −0.16 % | – | – |
| 29 Jul 2023, Baseline, B4 | 1 | 1 131 | 339 | 0 | −0.61 % | – | – |
| 29 Jul 2023, Baseline, B4 + re-sync | 1 | 1 131 | 339 | 0 | −0.58 % | – | – |
| 29 Jul 2023, A1 no look-ahead, B4 | 1 | 1 140 | 342 | 0 | −0.19 % | – | – |
| 29 Jul 2023, A1 no look-ahead, B4 + re-sync | 1 | 1 140 | 342 | 0 | −0.19 % | – | – |
| 29 Jan 2024, A1 no look-ahead, B4 | 1 | 1 136 | 341 | 0 | −0.55 % | – | – |
| 29 Jan 2024, A1 no look-ahead, B4 + re-sync | 1 | 1 136 | 341 | 0 | −0.52 % | – | – |
| 23 Mar 2024, Baseline, B4 | 1 | 969 | 291 | 0 | −0.14 % | – | – |
| 23 Mar 2024, Baseline, B4 + re-sync | 1 | 969 | 291 | 0 | −0.14 % | – | – |
| 23 Mar 2024, A1 no look-ahead, B4 | 1 | 973 | 292 | 0 | −0.77 % | – | – |
| 23 Mar 2024, A1 no look-ahead, B4 + re-sync | 1 | 973 | 292 | 0 | −0.73 % | – | – |
| May 2024, A1 no look-ahead, B4 | 1 | 1 129 | 339 | 0 | −0.30 % | – | – |
| May 2024, A1 no look-ahead, B4 + re-sync | 1 | 1 136 | 341 | 0 | −0.29 % | – | – |
| 6 Jun 2024, A1 no look-ahead, B4 | 1 | 1 068 | 320 | 0 | −0.53 % | – | – |
| 6 Jun 2024, A1 no look-ahead, B4 + re-sync | 1 | 1 071 | 321 | 0 | −0.51 % | – | – |
| 25 Oct 2024, Shorter, B4 | 1 | 910 | 273 | 0 | 0 % | – | – |
| 25 Oct 2024, Shorter, B4 + re-sync | 1 | 942 | 281 | 0 | 0 % | – | – |
| 25 Oct 2024, A1 no look-ahead, B4 | 1 | 921 → **918** | 276 → **275** | 0 | −0.85 % | – | – |
| 25 Oct 2024, A1 no look-ahead, B4 + re-sync | 1 | 930 → **927** | 279 → **278** | 0 | −0.97 % | – | – |
| 25 Oct 2024, A2 no forecast, B4 | 1 | 920 → **904** | 276 → **271** | 0 | −0.45 % | – | – |
| 25 Oct 2024, A2 no forecast, B4 + re-sync | 1 | 920 → **904** | 276 → **271** | 0 | −0.63 % | – | – |
| 30 Mar 2025, A1 no look-ahead, B4 | 1 | 1 134 | 340 | 0 | −0.50 % | – | – |
| 30 Mar 2025, A1 no look-ahead, B4 + re-sync | 1 | 1 137 | 341 | 0 | −0.48 % | – | – |
| 9 Nov 2025, A1 no look-ahead, B4 | 1 | 1 017 | 305 | 0 | −0.41 % | – | – |
| 9 Nov 2025, A1 no look-ahead, B4 + re-sync | 1 | 1 017 | 305 | 0 | −0.39 % | – | – |
| 17 Jan 2026, A1 no look-ahead, B4 | 1 | 919 | 276 | 0 | −0.29 % | – | – |
| 17 Jan 2026, A1 no look-ahead, B4 + re-sync | 1 | 994 → **991** | 299 → **298** | 0 | −0.32 % | – | – |
| 17 Jan 2026, A2 no forecast, B4 | 1 | 974 | 293 | 0 | −0.06 % | – | – |
| 17 Jan 2026, A2 no forecast, B4 + re-sync | 1 | 974 | 293 | 0 | −0.06 % | – | – |
| 2 000 km spread, Baseline, B4 | 1 | 2 095 → **2 092** | 629 → **628** | 15 | −0.14 % | – | – |
| 2 000 km spread, Baseline, B4 + re-sync | 1 | 2 126 → **2 123** | 638 → **637** | 111 | −0.16 % | – | – |
| 5 000 km spread, Baseline, B4 | 1 | 3 746 → **3 743** | 1 124 → **1 123** | 0 | −0.14 % | – | – |
| 5 000 km spread, Baseline, B4 + re-sync | 1 | 3 746 → **3 743** | 1 124 → **1 123** | 0 | −0.17 % | – | – |
| 19 Nov 2024, A1 no look-ahead, B4 | 1 – 3 | 1 136 | 341 | 0 | −0.19 % | – | – |
| 19 Nov 2024, A1 no look-ahead, B4 + re-sync | 1 | 1 136 | 341 | 0 | −0.19 % | – | – |
| 19 Nov 2024, A1 no look-ahead, B4 + re-sync | 2, 3 | 1 136 | 341 | 0 | −0.18 % | – | – |

### B4 status on mode change

[`B4_STATUS_FIX.md`](B4_STATUS_FIX.md)

| Run | Seeds | Utility | Completed | Duplicates | Bytes | Unprotected hazard, all spacecraft [s] | Protected, all spacecraft [h] |
|---|---|---|---|---|---|---|---|
| 6 Jun 2024, A1 no look-ahead, B4 + status | 1 | 1 068 | 320 | 0 | −0.53 % | – | – |
| 6 Jun 2024, A1 no look-ahead, B4 + status + re-sync | 1 | 1 071 | 321 | 0 | −0.51 % | – | – |
| 25 Oct 2024, A2 no forecast, B4 + status | 1 | 920 → **904** | 276 → **271** | 0 | −0.45 % | – | – |
| 25 Oct 2024, A2 no forecast, B4 + status + re-sync | 1 | 920 → **904** | 276 → **271** | 0 | −0.63 % | – | – |
| 25 Oct 2024, A1 no look-ahead, B4 + status | 1 | 924 → **921** | 277 → **276** | 0 | −0.84 % | – | – |
| 25 Oct 2024, A1 no look-ahead, B4 + status + re-sync | 1 | 927 → **924** | 278 → **277** | 0 | −0.86 % | – | – |
| 25 Oct 2024, Shorter, B4 + status | 1 | 918 | 275 | 0 | 0 % | – | – |
| 25 Oct 2024, Shorter, B4 + status + re-sync | 1 | 942 | 281 | 0 | 0 % | – | – |
| 30 Mar 2025, A1 no look-ahead, B4 + status | 1 | 1 134 | 340 | 0 | −0.50 % | – | – |
| 30 Mar 2025, A1 no look-ahead, B4 + status + re-sync | 1 | 1 137 | 341 | 0 | −0.48 % | – | – |
| 9 Nov 2025, A1 no look-ahead, B4 + status | 1 | 1 017 | 305 | 0 | −0.41 % | – | – |
| 9 Nov 2025, A1 no look-ahead, B4 + status + re-sync | 1 | 1 017 | 305 | 0 | −0.39 % | – | – |
| 17 Jan 2026, A2 no forecast, B4 + status | 1 | 974 | 293 | 0 | −0.06 % | – | – |
| 17 Jan 2026, A2 no forecast, B4 + status + re-sync | 1 | 974 | 293 | 0 | −0.06 % | – | – |
| 17 Jan 2026, A1 no look-ahead, B4 + status | 1 | 994 → **991** | 299 → **298** | 0 | −0.29 % | – | – |
| 17 Jan 2026, A1 no look-ahead, B4 + status + re-sync | 1 | 994 → **991** | 299 → **298** | 0 | −0.32 % | – | – |
| 29 Jan 2024, A1 no look-ahead, B4 + status | 1 | 1 136 | 341 | 0 | −0.54 % | – | – |
| 29 Jan 2024, A1 no look-ahead, B4 + status + re-sync | 1 | 1 136 | 341 | 0 | −0.52 % | – | – |
| 18 Jul 2023, Baseline, B4 + status | 1 | 1 060 → **1 057** | 318 → **317** | 0 | −0.04 % | – | – |
| 18 Jul 2023, Baseline, B4 + status + re-sync | 1 | 1 067 → **1 064** | 320 → **319** | 0 | −0.04 % | – | – |
| 18 Jul 2023, A1 no look-ahead, B4 + status | 1 | 1 064 | 319 | 0 | −0.17 % | – | – |
| 18 Jul 2023, A1 no look-ahead, B4 + status + re-sync | 1 | 1 067 | 320 | 0 | −0.16 % | – | – |
| 29 Jul 2023, Baseline, B4 + status | 1 | 1 131 | 339 | 0 | −0.61 % | – | – |
| 29 Jul 2023, Baseline, B4 + status + re-sync | 1 | 1 131 | 339 | 0 | −0.58 % | – | – |
| 29 Jul 2023, A1 no look-ahead, B4 + status | 1 | 1 140 | 342 | 0 | −0.20 % | – | – |
| 29 Jul 2023, A1 no look-ahead, B4 + status + re-sync | 1 | 1 140 | 342 | 0 | −0.19 % | – | – |
| 23 Mar 2024, Baseline, B4 + status | 1 | 969 | 291 | 0 | −0.14 % | – | – |
| 23 Mar 2024, Baseline, B4 + status + re-sync | 1 | 969 | 291 | 0 | −0.14 % | – | – |
| 23 Mar 2024, A1 no look-ahead, B4 + status | 1 | 973 | 292 | 0 | −0.76 % | – | – |
| 23 Mar 2024, A1 no look-ahead, B4 + status + re-sync | 1 | 973 | 292 | 0 | −0.73 % | – | – |
| May 2024, A1 no look-ahead, B4 + status | 1 | 1 129 | 339 | 0 | −0.30 % | – | – |
| May 2024, A1 no look-ahead, B4 + status + re-sync | 1 | 1 136 | 341 | 0 | −0.29 % | – | – |
| 2 000 km spread, Baseline, B4 + status | 1 | 2 095 → **2 092** | 629 → **628** | 15 | −0.14 % | – | – |
| 2 000 km spread, Baseline, B4 + status + re-sync | 1 | 2 126 → **2 123** | 638 → **637** | 111 | −0.16 % | – | – |
| 5 000 km spread, Baseline, B4 + status | 1 | 3 746 → **3 743** | 1 124 → **1 123** | 0 | −0.14 % | – | – |
| 5 000 km spread, Baseline, B4 + status + re-sync | 1 | 3 746 → **3 743** | 1 124 → **1 123** | 0 | −0.17 % | – | – |
| 19 Nov 2024, A1 no look-ahead, B4 + status | 1 – 3 | 1 136 | 341 | 0 | −0.20 % | – | – |
| 19 Nov 2024, A1 no look-ahead, B4 + status + re-sync | 1 – 3 | 1 136 | 341 | 0 | −0.19 % | – | – |

The 42 rerun rows of B4 and B4 + re-sync in this study equal those of the re-sync study above in every case.

### Owner views and lost tasks

Totals over all pairs of both studies, the unchanged ones included.

| Study | Variant | Pairs | Split views at the end | Lost while available | of these split | Duplicates |
|---|---|---|---|---|---|---|
| Ownership re-sync | B4 | 105 | 946 | 267 → **266** | 248 → **247** | 64 |
| Ownership re-sync | B4 + re-sync | 105 | 670 → **672** | 20 | 0 | 176 |
| B4 status on mode change | B4 + status | 105 | 627 → **626** | 67 | 48 | 64 |
| B4 status on mode change | B4 + status + re-sync | 105 | 567 → **566** | 20 | 0 | 176 |

### `storm_diagnostics.json`

| Value | Recorded | Current |
|---|---|---|
| `lost_tasks/jul18_2023/baseline/n_lost` | 22 | 23 |
| `lost_tasks/jul18_2023/baseline/classes/none in a tasking mode` | 19 | 20 |
| `protection/mar23_2024/baseline/sc02/median_min` | 2 645 | 2 680 |
| `protection/mar23_2024/baseline/sc02/max_min` | 2 645 | 2 680 |

### `negative_results.json`

Hazard times and span counts (N3 – N6) are summed over the spacecraft.

| Value | Recorded | Current |
|---|---|---|
| `prevalence/heldout/20241025/no_forecast/utility` | 920 | 904 |
| `prevalence/heldout/20241025/no_lookahead/utility` | 921 | 918 |
| `prevalence/heldout/20260117/no_lookahead/lost_while_available` | 23 | 22 |
| `prevalence/phase5/jul18_2023/baseline/utility` | 1 060 | 1 057 |
| `prevalence/phase5/jul18_2023/handover/utility` | 1 060 | 1 057 |
| `prevalence/spread/2000km/baseline/utility` | 2 095 | 2 092 |
| `prevalence/spread/5000km/baseline/utility` | 3 746 | 3 743 |
| `N3/phase5/jul29_2023/baseline/all/spans/n_spans` | 6 | 4 |
| `N3/heldout/20260117/no_forecast/all/unprotected_s/onset` | 1 600 | 1 190 |
| `N3/heldout/20260117/no_forecast/all/spans/n_spans` | 13 | 11 |
| `N3/heldout/20260117/no_forecast/all/extra_s/onset` | 1 100 | 690 |
| `N4/phase5/jul29_2023/baseline/all/spans/n_spans` | 6 | 4 |
| `N4/phase5/jul29_2023/no_lookahead/all/unprotected_s/after_release` | 390 | 0 |
| `N4/phase5/jul29_2023/no_lookahead/all/spans/n_spans` | 22 | 20 |
| `N4/phase5/jul29_2023/no_lookahead/all/extra_s/after_release` | 390 | 0 |
| `N4/phase5/mar23_2024/no_lookahead/all/unprotected_s/onset` | 80 | 70 |
| `N4/phase5/mar23_2024/no_lookahead/all/unprotected_s/after_release` | 590 | 0 |
| `N4/phase5/mar23_2024/no_lookahead/all/spans/n_spans` | 13 | 9 |
| `N4/phase5/mar23_2024/no_lookahead/all/extra_s/onset` | 80 | 70 |
| `N4/phase5/mar23_2024/no_lookahead/all/extra_s/after_release` | 590 | 0 |
| `N4/phase5/may2024/no_lookahead/all/spans/n_spans` | 16 | 14 |
| `N4/heldout/20240606/no_lookahead/all/spans/n_spans` | 35 | 34 |
| `N4/heldout/20241025/no_lookahead/all/unprotected_s/onset` | 300 | 0 |
| `N4/heldout/20241025/no_lookahead/all/unprotected_s/after_release` | 110 | 0 |
| `N4/heldout/20241025/no_lookahead/all/spans/n_spans` | 121 | 117 |
| `N4/heldout/20241025/no_lookahead/all/extra_s/onset` | 300 | 0 |
| `N4/heldout/20241025/no_lookahead/all/extra_s/after_release` | 110 | 0 |

### `recorded_diagnostics.json`

No input of its verdicts changed. Message and byte counts are not compared.

## Findings

1. **The recovery rule costs little and only ever removes hazard.** Of the 262 configurations whose utility only this rule can change, 192 keep it, 58 lose 3 points, 3 lose 7 and 9 lose 16; none gains. (A quiet 8-day window holds about 1 136 points.) Unprotected hazard falls in 30 of the 352 runs that measure it, by up to 410 s on one spacecraft, and rises in none. The price is time: each run spends 0.2 – 8.6 h longer in protection, summed over the four spacecraft.
2. **B4 loses the May 2024 storm when all spacecraft share one tolerance.** It keeps 366 – 382 of 1 136 points in all eleven storm variants and on all ten seeds, where 795 – 1 122 were recorded. At the first protective entry it hands every task to spacecraft that enter protection at the same moment, and none comes back (DL-155). B0 and B4 + re-sync, run here for comparison, keep 1 036, 980 and 943 points on P-A, P-B and P-C, like B3 + timeout. The recorded B4 rows were made before the correction of DL-095 and hid this.
3. **Look-ahead prevents less hazard than recorded.** Removing it adds unprotected hazard on 2 of 6 held-out storms and 2 of 5 Phase 5 storms, where 3 and 3 were recorded. On the Phase 5 storms the worst extra time on one spacecraft falls from 390 s to 70 s; on the held-out storms it stays 490 s. Part of what was credited to look-ahead was the earlier recovery rule releasing too soon. The counts for the forecast (5 of 6 and 4 of 5) and for hysteresis (3 and 3) do not change, but the forecast's fifth held-out storm, 9 Nov 2025, counts through a single 10 s step.
4. **Two ablation intervals now lie just above zero, and that rests on one task.** Under B3 + timeout, on the five Phase 5 storms, removing look-ahead gains +0.0030 [+0.0006, +0.0054] and removing the forecast +0.0040 [+0.0002, +0.0079] (Wilcoxon p 0.125 each).
   - The arms did not improve. The baseline of 18 Jul 2023 lost one task more (1 067 to 1 064 points), which raises every difference from it.
   - One point less for either arm on 29 Jan 2024, or leaving out any one storm but that one, brings zero back into its interval.
   - They are 2 of 8 pooled intervals, with no correction for looking at eight, and this study stated no rule in advance.
   - Both arms add unprotected hazard (on 2 and 4 of the 5 storms), so by spec §10.2 neither is better than the baseline. On the held-out storms both intervals still include zero.
5. **Reconciliation still has the largest effect that can be told apart from zero.** Removing it costs 5.5 – 5.6 % of quiet-period utility on the Phase 5 storms (recorded: 5.3 – 5.5 %) and 5.9 – 6.0 % on the held-out storms, as recorded. On the Phase 5 storms the B4 interval ends at zero (−0.0000003 before rounding), so it should be read as touching zero, not as excluding it.
6. **One run has a new duplicate.** On 17 Jan 2026, without the forecast, B3 + timeout with seed 3 observes one task twice; seeds 1 and 2 do not. Its utility stays 974 and is 971 with the duplicate charged. "No run has duplicates" in `HELDOUT.md` is therefore no longer true. E5 still holds, because its rule looks at utility and unprotected hazard only.
7. **No stated verdict changes.** Shorter protection is still rejected on the Phase 5 storms, the chosen protection setting is the same, and E1 – E5, R1 – R6 and F1 – F6 come out as before. The hypothesis verdicts in the report (H1 – H5) do not change either. The study pages keep their recorded text and carry a dated note; the project README and the report quote the current values.

## Limits

- **25 of the 44 unchanged storm and arm groups of the ablation, held-out and shorter-protection tables had no full rerun under any planner:** no hysteresis (10), shorter protection (7), forecast handover (6), and the baseline and no forecast on 7 Oct 2024. That they do not change rests on the supervisor replay of DL-158 and on the controls, all of which matched.
- **Stage 1 was interrupted and resumed.** 351 of its 368 configurations come from the first attempt and 17 from the second, with the same commit, script and lockfile. Stage 2 ran in one piece.
- **The storms are few:** five and six. An interval that starts or ends at zero to three decimals should not be read as a finding in either direction.
- The reuse of the other rows rests on a supervisor replay and on the controls of C1, not on rerunning every configuration.
- **C2 was not measured for 143 of 451 configurations** (132 of 368 in stage 1, 11 of 83 in stage 2): their rows hold no count of payload steps in protected modes. By study, in runs: Ownership re-sync: 57; B4 status on mode change: 99; Negative results: 52; Storm diagnostics: 5; Forecast handover, May 2024: 31; Recorded diagnostics: 6; Per-spacecraft risk cases: 10. The script read the missing count as 0. Its message "C1 and C2 hold for … configurations" therefore counts them as held, and its verdict file does not mention C2.
- **C3 – C5 leave out the runs whose rows hold no hazard or protected time in seconds:** C3 203 of 555 runs (115 of 431 configurations have it in no study); C4 203 of 555 runs (115 of 431 configurations have it in no study); C5 159 of 401 runs (71 of 277 configurations have it in no study). The re-sync and B4 status tables hold only a digest of the mode history. The per-spacecraft risk table holds hours, which C6 compares instead. The script's verdict file shows this only in its number of rows (C3: 252 and 100, C4: 252 and 100, C5: 147 and 95).
- **C9 does not test 13 of its 66 verdicts:** they use no row that is replaced, so they could not change (Forecast handover, May 2024: 2; Forecast handover, four more storms: 2; Ownership re-sync: 2; B4 status on mode change: 4; Held-out storms: 3). For Forecast handover, May 2024 that is every verdict.
- **C1, stage 1:** 24 of 40 unchanged configurations were compared with a recorded row of their own. The other 16 have none; the script compared them with recorded runs of the same configuration: 15 by utility and completed tasks, 1 by completed tasks alone. The output files do not hold these comparisons. That they agreed follows only from the script having finished.
- **C1, stage 2:** 6 of 6 unchanged configurations were compared with a recorded row of their own.
- **C1 takes an empty new cell as equal to a recorded 0,** because the older files hold a 0 where nothing was measured (DL-156). The output files do not say how often that happened.
- **Recorded columns that the rerun tables lack,** although DL-159 promises the recorded columns: `retention` in `storm_replay.csv`. Retention is the utility divided by that of the QUIET run of the same planner and seed in the recorded table; the summary holds its mean.
- **DL-160** (a forecast that never arrived counts as missing): stage 1 (`507bff5`) predates it; stage 2 (`e88e938`) predates it. It matters only if a spacecraft gets no first forecast. Of the 451 configurations here 431 have a forecast service, and none has an outage at the first step (the earliest starts at 231 000 s), so every spacecraft gets one and no run here changes.
- Most seeds of a storm give the same value: they are not independent evidence.
- The expectations were stated after some of these configurations had been seen.
