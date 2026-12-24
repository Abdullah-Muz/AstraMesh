# B4 status on mode change

> **Status:** recorded 2026-12-22 – 23 from commit `4e39642` (`git_dirty: false`; 420 runs; 5.2 h in the last attempt, 214 runs kept from interrupted attempts). Design DL-146. Owner review pending.

> **Current values (note, 2026-12-24, DL-159).** 84 of the 420 recorded runs behind this page were recorded before a change of the code that alters them (84 with the earlier recovery rule (DL-158)). They were rerun. Utility changes in 23 of these runs: B4, 920 to 3 746 recorded and 904 to 3 743 now, a change of −16 to −3. Changed verdicts: none. The text and tables below are as recorded; what changes on this page is listed under [Current values](#current-values-24-december-2026), and every value is in [`RERUN_CURRENT.md`](RERUN_CURRENT.md).

## Setup

- **Question (DL-146 (8)):** does a STATUS sent at once when a B4 spacecraft enters or leaves the tasking modes, besides the 30 s reports, remove the split owner views of [`NEGATIVE_RESULTS.md`](NEGATIVE_RESULTS.md) N1? N1's hand-ons are decided from a view of the successor's mode up to one status interval old.
- **Variants, nothing else differing:** B4 as recorded; B4 + status (`agents.status_on_mode_change: true`); B4 + re-sync (`agents.ownership_sync`, DL-122); and both.
- **Jobs:** as [`RESYNC_COMPARISON.md`](RESYNC_COMPARISON.md) without its B3 reference: 69 development jobs (seed 1; five Phase 5 storms, six held-out storms, the 2 000 and 5 000 km spread formations) and 36 jobs on the two reserved storms (seeds 1 – 3), each under the four variants: 420 runs.
- **Every storm here has been seen before.** "Test storms" keeps the name DL-122 gave the two reserved windows; they are no longer untouched. The results show whether the fix removes the split where it occurs, not how it does on unseen storms. The held-out test is pre-registered for the first qualifying storm after 2026-11-01 (DL-146).
- **Measures:**
  - *Utility*, and the *retention change*: (variant − B4) divided by B4's QUIET utility of the same storm and seed.
  - *Split views*: tasks whose four agents do not name the same owner at the end of the run, whether or not the task was done.
  - *Lost while available*: tasks completed in the storm and seed's B4 QUIET but not here, while some spacecraft was in a tasking mode for a whole window of the task; *of these split*: those also in the split list.
  - *Duplicates*; *bytes* and *messages* sent (all message types).
  - *Protection*: a digest of the mode transitions, the hazard time and the unprotected intervals. Identical digests mean identical protection.
- **Reproduce:** `uv run --locked python scripts/experiments/b4_status_fix.py --out <dir> --workers 2`
  - Files: [`b4_status_runs.csv`](b4_status_runs.csv), [`b4_status_pairs.csv`](b4_status_pairs.csv), [`b4_status_meta.json`](b4_status_meta.json).

## Expectations stated before the runs

Written in the script's header, committed before the run (`19153f7`). DL-146 itself fixes only that protection must be identical. Verdicts are recomputed from the csv files.

|  | Expectation | B4 + status, development | B4 + status, test storms | B4 + status + re-sync, development | B4 + status + re-sync, test storms |
|---|---|---|---|---|---|
| F1 | Fewer split views at the end than B4, in total over the development jobs | **Held** (split views 924 → 609) | **Held** (split views 22 → 18) | **Held** (split views 924 → 549) | **Held** (split views 22 → 18) |
| F1 | Fewer split tasks lost while available, in total over the development jobs | **Held** (split tasks lost while available 248 → 48) | **Nothing to reduce** (split tasks lost while available 0 → 0) | **Held** (split tasks lost while available 248 → 0) | **Nothing to reduce** (split tasks lost while available 0 → 0) |
| F2 | Utility not below B4 in any storm pair (QUIET is F4) | **Held** (56 pairs) | **Held** (30 pairs) | **Held** (56 pairs) | **Held** (30 pairs) |
| F3 | Protection identical in every pair | **Held** (69 pairs) | **Held** (36 pairs) | **Held** (69 pairs) | **Held** (36 pairs) |
| F4 | QUIET utility unchanged | **Held** (13 pairs) | **Held** (6 pairs) | **Held** (13 pairs) | **Held** (6 pairs) |
| F5 | No added duplicates | **Held** (69 pairs) | **Held** (36 pairs) | **Not held** (2 of 69 pairs fail) | **Held** (36 pairs) |
| F6 | Bytes at most 5 % above B4 in every pair | **Held** (69 pairs) | **Held** (36 pairs) | **Not held** (69 of 69 pairs fail) | **Not held** (36 of 36 pairs fail) |

F1 is stated for the development jobs only; its test-storm columns are shown for information. The script applies F6 to both variants. The re-sync alone already sends 8.4 – 25.3 % more bytes than B4 ([`resync_pairs.csv`](resync_pairs.csv)), so for the combined variant F6 mostly measures the re-sync.

### Exceptions

- **F5, B4 + status + re-sync, development, fails (2):** 2 000 km spread, Baseline, seed 1: 15 → 111; 2 000 km spread, QUIET, seed 1: 49 → 65.
- **F6, B4 + status + re-sync, development, fails in every pair (69):** every storm, arm and seed, ×1.0843 to ×1.2529.
- **F6, B4 + status + re-sync, test, fails in every pair (36):** every storm, arm and seed, ×1.0934 to ×1.0974.

## Totals

| Runs | Variant | n | Split views at the end | Lost while available (split) | Duplicates | Bytes against B4, range | Messages against B4, range |
|---|---|---|---|---|---|---|---|
| Test storms | B4 | 36 | 22 | 6 (0) | 0 | — | — |
| Test storms | B4 + status | 36 | 18 | 6 (0) | 0 | 0 to +0.04 % | 0 to +35 |
| Test storms | B4 + re-sync | 36 | 22 | 6 (0) | 0 | +9.34 to +9.74 % | 0 to 0 |
| Test storms | B4 + status + re-sync | 36 | 18 | 6 (0) | 0 | +9.34 to +9.74 % | 0 to +35 |
| Development, 20 km storms | B4 | 65 | 646 | 252 (239) | 0 | — | — |
| Development, 20 km storms | B4 + status | 65 | 331 | 52 (39) | 0 | 0 to +0.17 % | −5 to +206 |
| Development, 20 km storms | B4 + re-sync | 65 | 379 | 14 (0) | 0 | +8.43 to +9.69 % | 0 to 0 |
| Development, 20 km storms | B4 + status + re-sync | 65 | 280 | 14 (0) | 0 | +8.43 to +9.66 % | −5 to +206 |
| Development, spread formations | B4 | 4 | 278 | 9 (9) | 64 | — | — |
| Development, spread formations | B4 + status | 4 | 278 | 9 (9) | 64 | 0 to 0 % | 0 to 0 |
| Development, spread formations | B4 + re-sync | 4 | 269 | 0 (0) | 176 | +16.04 to +25.29 % | 0 to 0 |
| Development, spread formations | B4 + status + re-sync | 4 | 269 | 0 (0) | 176 | +16.04 to +25.29 % | 0 to 0 |

## Utility by storm, arm and seed

Bold where a variant differs from B4.

### Development storms and spread runs

| Storm | Arm | Seed | B4 | B4 + status | B4 + re-sync | B4 + status + re-sync | Retention change against B4 (status / re-sync / both) |
|---|---|---|---|---|---|---|---|
| 6 Jun 2024 | QUIET | 1 | 1 144 | 1 144 | 1 144 | 1 144 | 0 / 0 / 0 |
| 6 Jun 2024 | Baseline | 1 | 1 068 | 1 068 | **1 071** | **1 071** | 0 / +0.0026 / +0.0026 |
| 6 Jun 2024 | Shorter | 1 | 1 071 | **1 074** | **1 078** | **1 078** | +0.0026 / +0.0061 / +0.0061 |
| 6 Jun 2024 | A1 no look-ahead | 1 | 1 068 | 1 068 | **1 071** | **1 071** | 0 / +0.0026 / +0.0026 |
| 6 Jun 2024 | A2 no forecast | 1 | 1 068 | 1 068 | **1 071** | **1 071** | 0 / +0.0026 / +0.0026 |
| 6 Jun 2024 | A3 no hysteresis | 1 | 1 071 | 1 071 | **1 074** | **1 074** | 0 / +0.0026 / +0.0026 |
| 7 Oct 2024 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 7 Oct 2024 | Baseline | 1 | 919 | 919 | 919 | 919 | 0 / 0 / 0 |
| 7 Oct 2024 | Shorter | 1 | 922 | **930** | **950** | **950** | +0.0070 / +0.0246 / +0.0246 |
| 7 Oct 2024 | A1 no look-ahead | 1 | 347 | **919** | **919** | **919** | +0.5035 / +0.5035 / +0.5035 |
| 7 Oct 2024 | A2 no forecast | 1 | 919 | 919 | 919 | 919 | 0 / 0 / 0 |
| 7 Oct 2024 | A3 no hysteresis | 1 | 933 | 933 | 933 | 933 | 0 / 0 / 0 |
| 25 Oct 2024 | QUIET | 1 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 25 Oct 2024 | Baseline | 1 | 867 | 867 | 867 | 867 | 0 / 0 / 0 |
| 25 Oct 2024 | Shorter | 1 | 910 | **918** | **942** | **942** | +0.0071 / +0.0282 / +0.0282 |
| 25 Oct 2024 | A1 no look-ahead | 1 | 921 | **924** | **930** | **927** | +0.0026 / +0.0079 / +0.0053 |
| 25 Oct 2024 | A2 no forecast | 1 | 920 | 920 | 920 | 920 | 0 / 0 / 0 |
| 25 Oct 2024 | A3 no hysteresis | 1 | 920 | 920 | 920 | 920 | 0 / 0 / 0 |
| 30 Mar 2025 | QUIET | 1 | 1 137 | 1 137 | 1 137 | 1 137 | 0 / 0 / 0 |
| 30 Mar 2025 | Baseline | 1 | 1 134 | 1 134 | **1 137** | **1 137** | 0 / +0.0026 / +0.0026 |
| 30 Mar 2025 | Shorter | 1 | 1 134 | 1 134 | **1 137** | **1 137** | 0 / +0.0026 / +0.0026 |
| 30 Mar 2025 | A1 no look-ahead | 1 | 1 134 | 1 134 | **1 137** | **1 137** | 0 / +0.0026 / +0.0026 |
| 30 Mar 2025 | A2 no forecast | 1 | 1 134 | 1 134 | **1 137** | **1 137** | 0 / +0.0026 / +0.0026 |
| 30 Mar 2025 | A3 no hysteresis | 1 | 1 134 | 1 134 | **1 137** | **1 137** | 0 / +0.0026 / +0.0026 |
| 9 Nov 2025 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 9 Nov 2025 | Baseline | 1 | 1 017 | 1 017 | 1 017 | 1 017 | 0 / 0 / 0 |
| 9 Nov 2025 | Shorter | 1 | 1 020 | 1 020 | **1 032** | **1 032** | 0 / +0.0106 / +0.0106 |
| 9 Nov 2025 | A1 no look-ahead | 1 | 1 017 | 1 017 | 1 017 | 1 017 | 0 / 0 / 0 |
| 9 Nov 2025 | A2 no forecast | 1 | 1 017 | 1 017 | 1 017 | 1 017 | 0 / 0 / 0 |
| 9 Nov 2025 | A3 no hysteresis | 1 | 1 020 | 1 020 | 1 020 | 1 020 | 0 / 0 / 0 |
| 17 Jan 2026 | QUIET | 1 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 17 Jan 2026 | Baseline | 1 | 974 | 974 | 974 | 974 | 0 / 0 / 0 |
| 17 Jan 2026 | Shorter | 1 | 992 | 992 | **1 004** | **1 004** | 0 / +0.0106 / +0.0106 |
| 17 Jan 2026 | A1 no look-ahead | 1 | 919 | **994** | **994** | **994** | +0.0662 / +0.0662 / +0.0662 |
| 17 Jan 2026 | A2 no forecast | 1 | 974 | 974 | 974 | 974 | 0 / 0 / 0 |
| 17 Jan 2026 | A3 no hysteresis | 1 | 1 001 | 1 001 | 1 001 | 1 001 | 0 / 0 / 0 |
| 29 Jan 2024 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 29 Jan 2024 | Baseline | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 29 Jan 2024 | Shorter | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 29 Jan 2024 | A1 no look-ahead | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 29 Jan 2024 | A2 no forecast | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 29 Jan 2024 | A3 no hysteresis | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 18 Jul 2023 | QUIET | 1 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 18 Jul 2023 | Baseline | 1 | 1 060 | 1 060 | **1 067** | **1 067** | 0 / +0.0062 / +0.0062 |
| 18 Jul 2023 | Shorter | 1 | 1 075 | 1 075 | **1 078** | **1 078** | 0 / +0.0026 / +0.0026 |
| 18 Jul 2023 | A1 no look-ahead | 1 | 1 064 | 1 064 | **1 067** | **1 067** | 0 / +0.0026 / +0.0026 |
| 18 Jul 2023 | A2 no forecast | 1 | 1 060 | 1 060 | **1 067** | **1 067** | 0 / +0.0062 / +0.0062 |
| 18 Jul 2023 | A3 no hysteresis | 1 | 1 078 | 1 078 | **1 085** | **1 085** | 0 / +0.0062 / +0.0062 |
| 29 Jul 2023 | QUIET | 1 | 1 140 | 1 140 | 1 140 | 1 140 | 0 / 0 / 0 |
| 29 Jul 2023 | Baseline | 1 | 1 131 | 1 131 | 1 131 | 1 131 | 0 / 0 / 0 |
| 29 Jul 2023 | Shorter | 1 | 1 140 | 1 140 | 1 140 | 1 140 | 0 / 0 / 0 |
| 29 Jul 2023 | A1 no look-ahead | 1 | 1 140 | 1 140 | 1 140 | 1 140 | 0 / 0 / 0 |
| 29 Jul 2023 | A2 no forecast | 1 | 1 140 | 1 140 | 1 140 | 1 140 | 0 / 0 / 0 |
| 29 Jul 2023 | A3 no hysteresis | 1 | 1 140 | 1 140 | 1 140 | 1 140 | 0 / 0 / 0 |
| 23 Mar 2024 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 23 Mar 2024 | Baseline | 1 | 969 | 969 | 969 | 969 | 0 / 0 / 0 |
| 23 Mar 2024 | Shorter | 1 | 969 | **981** | **985** | **985** | +0.0106 / +0.0141 / +0.0141 |
| 23 Mar 2024 | A1 no look-ahead | 1 | 973 | 973 | 973 | 973 | 0 / 0 / 0 |
| 23 Mar 2024 | A2 no forecast | 1 | 976 | 976 | 976 | 976 | 0 / 0 / 0 |
| 23 Mar 2024 | A3 no hysteresis | 1 | 972 | 972 | 972 | 972 | 0 / 0 / 0 |
| May 2024 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| May 2024 | Baseline | 1 | 1 129 | 1 129 | **1 136** | **1 136** | 0 / +0.0062 / +0.0062 |
| May 2024 | A1 no look-ahead | 1 | 1 129 | 1 129 | **1 136** | **1 136** | 0 / +0.0062 / +0.0062 |
| May 2024 | A2 no forecast | 1 | 1 129 | 1 129 | **1 136** | **1 136** | 0 / +0.0062 / +0.0062 |
| May 2024 | A3 no hysteresis | 1 | 1 129 | 1 129 | **1 136** | **1 136** | 0 / +0.0062 / +0.0062 |
| 2 000 km spread | QUIET | 1 | 2 549 | 2 549 | 2 549 | 2 549 | 0 / 0 / 0 |
| 2 000 km spread | Baseline | 1 | 2 095 | 2 095 | **2 126** | **2 126** | 0 / +0.0122 / +0.0122 |
| 5 000 km spread | QUIET | 1 | 4 536 | 4 536 | 4 536 | 4 536 | 0 / 0 / 0 |
| 5 000 km spread | Baseline | 1 | 3 746 | 3 746 | 3 746 | 3 746 | 0 / 0 / 0 |

### Test storms

| Storm | Arm | Seed | B4 | B4 + status | B4 + re-sync | B4 + status + re-sync | Retention change against B4 (status / re-sync / both) |
|---|---|---|---|---|---|---|---|
| 19 Nov 2024 | QUIET | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | QUIET | 2 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | QUIET | 3 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | Baseline | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | Baseline | 2 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | Baseline | 3 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | Shorter | 1 | 1 132 | 1 132 | 1 132 | 1 132 | 0 / 0 / 0 |
| 19 Nov 2024 | Shorter | 2 | 1 132 | 1 132 | 1 132 | 1 132 | 0 / 0 / 0 |
| 19 Nov 2024 | Shorter | 3 | 1 132 | 1 132 | 1 132 | 1 132 | 0 / 0 / 0 |
| 19 Nov 2024 | A1 no look-ahead | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | A1 no look-ahead | 2 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | A1 no look-ahead | 3 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | A2 no forecast | 1 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 19 Nov 2024 | A2 no forecast | 2 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 19 Nov 2024 | A2 no forecast | 3 | 1 133 | 1 133 | 1 133 | 1 133 | 0 / 0 / 0 |
| 19 Nov 2024 | A3 no hysteresis | 1 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | A3 no hysteresis | 2 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 19 Nov 2024 | A3 no hysteresis | 3 | 1 136 | 1 136 | 1 136 | 1 136 | 0 / 0 / 0 |
| 30 May 2025 | QUIET | 1 | 1 134 | 1 134 | 1 134 | 1 134 | 0 / 0 / 0 |
| 30 May 2025 | QUIET | 2 | 1 134 | 1 134 | 1 134 | 1 134 | 0 / 0 / 0 |
| 30 May 2025 | QUIET | 3 | 1 134 | 1 134 | 1 134 | 1 134 | 0 / 0 / 0 |
| 30 May 2025 | Baseline | 1 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | Baseline | 2 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | Baseline | 3 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | Shorter | 1 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | Shorter | 2 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | Shorter | 3 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A1 no look-ahead | 1 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A1 no look-ahead | 2 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A1 no look-ahead | 3 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A2 no forecast | 1 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A2 no forecast | 2 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A2 no forecast | 3 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A3 no hysteresis | 1 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A3 no hysteresis | 2 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |
| 30 May 2025 | A3 no hysteresis | 3 | 1 100 | 1 100 | 1 100 | 1 100 | 0 / 0 / 0 |

Storm pairs (QUIET excluded), utility against B4:

| Variant | Higher | Equal | Lower | Not measured |
|---|---|---|---|---|
| B4 + status | 7 | 79 | 0 | 0 |
| B4 + re-sync | 28 | 58 | 0 | 0 |
| B4 + status + re-sync | 28 | 58 | 0 | 0 |

The status fix added to the re-sync (B4 + status + re-sync against B4 + re-sync): utility higher in 0, equal in 85, lower in 1 and not measured in 0 storm pairs. No expectation covers this comparison.

## Reproduction of the recorded runs

B4 and B4 + re-sync against `resync_runs.csv`. The script itself compares only the first three columns, and stops without writing results if one differs.

| Column | Checked by the script | Equal | Different | Not comparable |
|---|---|---|---|---|
| `config_hash` | yes | 210 of 210 | 0 | 0 |
| `utility` | yes | 210 of 210 | 0 | 0 |
| `bytes_sent` | yes | 210 of 210 | 0 | 0 |
| `n_completed` | **no** | 210 of 210 | 0 | 0 |
| `n_duplicates` | **no** | 210 of 210 | 0 | 0 |
| `protection_digest` | **no** | 210 of 210 | 0 | 0 |
| `split` | **no** | 210 of 210 | 0 | 0 |

The lost-while-available counts of B4 and B4 + re-sync equal `resync_pairs.csv` in 105 of 105 pairs.

## Findings

1. **The status fix removes most of the harm, not all of it.** On the development jobs, split tasks lost while available fall from 248 to 48. About two thirds of the split views remain (924 → 609); 561 of them are on tasks not among these losses. Utility rises in 7 of 56 storm pairs and falls in none. Two pairs without look-ahead carry most of the gain: 7 Oct 2024 (347 → 919) and 17 Jan 2026 (919 → 994). The other five gain 3 – 12 points. **The default protection (Baseline) gains nothing in any storm**, and neither do the spread formations.
2. **It is not needed on top of the re-sync.** The re-sync alone (DL-122) already brings split tasks lost while available to 0 and raises utility in 28 storm pairs. Adding the status fix raises utility in none of the 86 storm pairs and lowers it in one (25 Oct 2024 without look-ahead, 930 → 927).
3. **Its advantage is cost.** Alone it adds at most 0.17 % bytes; the re-sync adds 8.4 – 9.7 % at 20 km and 16.0 – 25.3 % in the spread formations. It is the cheaper, partial remedy.
4. **The exceptions come with the re-sync.** B4 + re-sync has the same 176 duplicates in the spread formations as both options together, and it exceeds the 5 % byte limit by itself. [`RECORDED_DIAGNOSTICS.md`](RECORDED_DIAGNOSTICS.md) explains the added duplicates at 2 000 km.
5. **The test storms cannot confirm the benefit.** B4 loses no split task there, so there is nothing to recover; they show only that the fix does no harm. It stays opt-in and off by default.

## Limits

- All storms were seen before; the held-out test is still pending (Setup).
- Every storm here uses different tolerances. When all spacecraft enter protection in the same step, the status fix does not help: the May 2024 replay with one common tolerance keeps 372 with and without it, and 980 with the re-sync (unrecorded, DL-155).
- 84 of the 420 runs would change under the later change to the RECOVERY exit (DL-158), by an unrecorded replay of the supervisor's inputs; DL-159 reruns them.
- Development runs use seed 1 only.
- The csv files keep the counts of tasks lost while available, not their IDs, so the per-pair counts cannot be re-derived from the committed files. The second half of F1 is a sum of those counts.
- Not measured: duplicate-charged utility, the number of STATUS messages by cause (only all messages together), whether a peer received the extra STATUS before it decided a hand-on, and when a split forms. A drop in split tasks is therefore evidence about the outcome, not a trace of the N1 mechanism.
- The script reports the second half of F1 as held when B4 has no such task; this page says "nothing to reduce" instead.
- The meta field `reproduces_recorded_resync_runs` covers configuration hash, utility and bytes only; the table above covers the rest.
- The gain rests on few cases: 572 of the 681 points gained by the status fix come from one run (7 Oct 2024 without look-ahead).

## Current values (24 December 2026)

From the rerun at the current code (DL-159, DL-163). Rows not listed here did not change.

| Where | Recorded | Current |
|---|---|---|
| F1, split views | 924 → 609 (status); 924 → 549 (both) | 924 → 608; 924 → 548 |
| F1, split tasks lost while available | 248 → 48 | 247 → 48 |
| 20 km storms: split views, and lost while available (split) | B4 646, 252 (239); status 331; re-sync 379; both 280 | 646, 251 (238); 330; 381; 279 |
| Spread formations, re-sync, extra bytes | +16.04 to +25.29 % | +16.02 to +25.29 % |
| 25 Oct 2024, A1 (B4 / status / re-sync / both) | 921 / 924 / 930 / 927 | 918 / 921 / 927 / 924 |
| 25 Oct 2024, A2 | 920 in all four | 904 in all four |
| 17 Jan 2026, A1 | 919 / 994 / 994 / 994 | 919 / 991 / 991 / 991; gain +0.0635, recorded +0.0662 |
| 18 Jul 2023, baseline | 1 060 / 1 060 / 1 067 / 1 067 | 1 057 / 1 057 / 1 064 / 1 064 |
| 2 000 km / 5 000 km, baseline | 2 095 / 2 095 / 2 126 / 2 126; 3 746 in all four | 2 092 / 2 092 / 2 123 / 2 123; 3 743 in all four |
| Finding on split views | 561 are on tasks not among the losses | 560 |
| Limit on the gain | 572 of the 681 points | 572 of the 678 points |

F1 – F6 come out as recorded. The table of the reproduction compares two recorded files and stays true of them. The limit that DL-159 would rerun older baselines is settled by this rerun.
