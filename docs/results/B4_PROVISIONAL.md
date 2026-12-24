# B4 with a provisional hand-on

> **Status:** recorded 2026-12-24 from clean commit `faf62a6` (`git_dirty: false`; 432 runs; 3.0 h on 2 workers in the last attempt, 36 runs kept from interrupted attempts). Design DL-162. Owner review pending.

## What was run

- **The variant** (`agents.provisional_hand_on`, off by default): a task that a spacecraft hands on when it leaves the tasking modes returns to it if no new owner confirms it. It targets the loss of DL-155: when all spacecraft enter protection in the same step, B4 drops every remaining task.
- **Pairs:** 194 runs of the variant, each paired with B4 at the same commit and seed (development storms 58, May 2024 replay 36, fault scenarios 100); nothing else differs. On the May 2024 replay there are also 33 runs of B0 and 11 of B4 + re-sync.
- **Reproduce:** `uv run --locked python scripts/experiments/b4_provisional.py --out <dir>`; this page: `scripts/experiments/build_b4_provisional_page.py`.
- **Files:** [`b4_provisional_runs.csv`](b4_provisional_runs.csv), [`b4_provisional_pairs.csv`](b4_provisional_pairs.csv), [`b4_provisional_meta.json`](b4_provisional_meta.json).

## Check against the recorded runs

Of the 238 runs of B4, B0 and B4 + re-sync, 206 have a recorded run with the same configuration. Every value that a recorded row holds is equal. **32 have none.** The last four columns count the runs for which a recorded row holds the value.

| Runs | Number | With a recorded run | Without | Utility | Completed | Duplicates | Bytes |
|---|---|---|---|---|---|---|---|
| B4, development storms | 58 | 58 | 0 | 58 | 58 | 58 | 58 |
| B4, May 2024 replay | 36 | 36 | 0 | 36 | 36 | 36 | 0 |
| B4, fault scenarios | 100 | 100 | 0 | 100 | 100 | 0 | 0 |
| B0, May 2024 replay | 33 | 9 | 24 | 9 | 9 | 9 | 0 |
| B4 + re-sync, May 2024 replay | 11 | 3 | 8 | 3 | 3 | 3 | 0 |

Compared with `ablation_runs.csv`, `fault_comparison.csv`, `heldout_runs.csv`, `protection_runs.csv`, `resync_runs.csv`, `spread_runs.csv`, `storm_replay.csv`, `storm_replay_reference.csv`, at the current values (DL-159).

Without a recorded run, so nothing checks them (B0, seed 1 – 3: P-B/q90, P-C/q90, P-A/tol50, P-B/tol50, P-C/tol50, P-A/tol200, P-B/tol200, P-C/tol200; B4 + re-sync, seed 1: P-B/q90, P-C/q90, P-A/tol50, P-B/tol50, P-C/tol50, P-A/tol200, P-B/tol200, P-C/tol200).

## Expectations stated before the runs

Texts from DL-162, judged here from the csv files. An expectation with a missing value and no failure is "not measured", never held. "Blind" says whether the outcome was unseen when it was predicted.

|  | Expectation | Result | Blind |
|---|---|---|---|
| G1 | May 2024: utility at least that of B0 in every variant and seed. | **Held** (33 of 33 cases measured) | yes for 30 cases; no for P-B at 100 pfu (3) |
| G2 | Utility not below B4 in any storm pair. | **Held** (78 of 78 cases measured) | no |
| G3 | No more duplicates than B4 in any 20 km storm pair; at 2 000 km reported only. | **Failed** (2 of 76 measured cases fail) | no |
| G4 | Protection identical to B4 in every pair, and no payload step in a protected mode. | **Held** (194 of 194 cases measured) | no |
| G5 | Outputs byte-identical to B4 where the option has nothing to act on: QUIET, S00 – S05 and 5 000 km. | **Held** (77 of 77 cases measured) | yes for S00 – S05 and 5 000 km (62 cases); no for QUIET (15) |
| G6 | At 20 km no task lost while a spacecraft was available is split, and fewer are lost while available than under B4 in total. | **Held** (90 of 90 cases measured) | no |
| G7 | As many messages as B4 and at most 0.5 % more bytes in every pair. | **Held** (194 of 194 cases measured) | no |
| G8 | S07 – S10: utility not below B4 and duplicates not above it on any seed. | **Held** (40 of 40 cases measured) | yes |
| G9 | May 2024, seed 1: at least the utility of B4 + re-sync, with fewer bytes. | **Held** (11 of 11 cases measured) | yes for 10 cases; no for P-B at 100 pfu (1) |

### Consequence

Fixed in DL-162 before the runs: "If G2, G3, G4 or G8 fails, the variant stays an experiment. If only G1, G5, G6, G7 or G9 fails, it stays an option, off by default, and every description of it names the failure. If all hold, it stays an option, off by default: every storm here was seen before, so the batch can show that it repairs known failures, not that it helps on a new storm."

G3 failed: **the variant stays an experiment.**

### Failing cases

- **G3:** 23 Mar 2024, Baseline, seed 1 (duplicates 43 against 0).
- **G3:** 9 Nov 2025, A1 no look-ahead, seed 1 (duplicates 2 against 0).

### Reported beside the expectations

- **G6, totals:** lost while available 6 072 under B4 and 11 under the variant, of these split 6 061 and 0, over 90 of 90 pairs.
- **Duplicates at 2 000 km** (no pass mark): QUIET 49; Baseline 15 → **86**.
- **G5 runs with an exit from the tasking modes:** 1 of 77. In a run without one, no task is handed on for protection, so it only shows that the option does nothing until it is needed.

## The five storm pairs with expected trouble

Tasks can be doubled when one spacecraft's exit or return is not yet reported while another's report arrives. DL-162: "A replay of the supervisor alone finds such orders only in 5 of the storm pairs at seed 1, all without look-ahead (2024-06-06, 2024-10-07, 2024-10-25, 2026-01-17 and 18 Jul 2023), and in none of the May 2024 replays." The five are shown whatever their result, and are also in the tables below.

| Run | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|
| 6 Jun 2024, A1 no look-ahead, seed 1 | 1 068 → **1 071** | 1 → **0** | 1 → **0** | 9 → **0** | 0 | 26 700 298 | +31 883 (+0.119 %) |
| 7 Oct 2024, A1 no look-ahead, seed 1 | 347 → **919** | 172 → **0** | 172 → **0** | 236 → **0** | 0 | 32 412 412 | +18 619 (+0.057 %) |
| 25 Oct 2024, A1 no look-ahead, seed 1 | 918 → **927** | 2 → **0** | 2 → **0** | 44 → **0** | 0 | 29 862 841 | +15 312 (+0.051 %) |
| 17 Jan 2026, A1 no look-ahead, seed 1 | 919 → **991** | 22 → **1** | 21 → **0** | 63 → **0** | 0 | 33 189 816 | 0 |
| 18 Jul 2023, A1 no look-ahead, seed 1 | 1 064 → **1 067** | 2 → **1** | 1 → **0** | 6 → **0** | 0 | 27 824 632 | +17 182 (+0.062 %) |

| Run | Exits from the tasking modes | Tasks returned | G2 | G3 | G4 | G6 | G7 |
|---|---|---|---|---|---|---|---|
| 6 Jun 2024, A1 no look-ahead, seed 1 | 34 | 1 366 | held | held | held | held | held |
| 7 Oct 2024, A1 no look-ahead, seed 1 | 53 | 2 208 | held | held | held | held | held |
| 25 Oct 2024, A1 no look-ahead, seed 1 | 117 | 1 948 | held | held | held | held | held |
| 17 Jan 2026, A1 no look-ahead, seed 1 | 32 | 242 | held | held | held | held | held |
| 18 Jul 2023, A1 no look-ahead, seed 1 | 21 | 238 | held | held | held | held | held |

More duplicates than under B4 in 0 of the 5 pairs.

## Results by storm

Each cell is B4 → variant, or one number where both are equal; bold marks a change. "Lost while available": tasks that B4 completed in the QUIET run of the same storm and seed and this run did not, though a spacecraft was in a tasking mode for a whole window. "Split views": tasks on whose owner the four spacecraft disagree at the end.

### 18 Jul 2023

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 133 | 0 | 0 | 0 | 0 | 25 331 280 | 0 |
| Baseline | 1 | 1 057 → **1 064** | 3 → **1** | 2 → **0** | 2 → **0** | 0 | 28 709 678 | 0 |
| A1 no look-ahead | 1 | 1 064 → **1 067** | 2 → **1** | 1 → **0** | 6 → **0** | 0 | 27 824 632 | +17 182 (+0.062 %) |
| A2 no forecast | 1 | 1 060 → **1 067** | 3 → **1** | 2 → **0** | 2 → **0** | 0 | 27 886 805 | 0 |
| Shorter | 1 | 1 075 → **1 078** | 2 → **1** | 1 → **0** | 13 → **0** | 0 | 29 242 151 | +37 669 (+0.129 %) |

### 29 Jul 2023

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 140 | 0 | 0 | 0 | 0 | 25 332 243 | 0 |
| Baseline | 1 | 1 131 | 0 | 0 | 0 | 0 | 27 290 099 | 0 |
| A1 no look-ahead | 1 | 1 140 | 0 | 0 | 0 | 0 | 27 238 761 | 0 |
| A2 no forecast | 1 | 1 140 | 0 | 0 | 0 | 0 | 27 865 914 | 0 |
| Shorter | 1 | 1 140 | 0 | 0 | 0 | 0 | 28 142 888 | +19 412 (+0.069 %) |

### 29 Jan 2024

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 331 708 | 0 |
| Baseline | 1 | 1 136 | 0 | 0 | 0 | 0 | 26 069 867 | 0 |
| A1 no look-ahead | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 956 261 | 0 |
| A2 no forecast | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 906 056 | 0 |
| Shorter | 1 | 1 136 | 0 | 0 | 0 | 0 | 26 213 924 | 0 |

### 23 Mar 2024

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 332 344 | 0 |
| Baseline | 1 | 969 | 1 | 0 | 0 → **175** | 0 → **43** | 27 599 134 | 0 |
| A1 no look-ahead | 1 | 973 | 1 | 0 | 0 | 0 | 27 362 330 | 0 |
| A2 no forecast | 1 | 976 | 0 | 0 | 0 | 0 | 27 367 807 | 0 |
| Shorter | 1 | 969 → **985** | 3 → **1** | 2 → **0** | 48 → **0** | 0 | 28 057 612 | +16 431 (+0.059 %) |

### May 2024, four different tolerances

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 332 274 | 0 |
| Baseline | 1 | 1 129 → **1 136** | 2 → **0** | 2 → **0** | 2 → **0** | 0 | 37 945 921 | 0 |
| A1 no look-ahead | 1 | 1 129 → **1 136** | 2 → **0** | 2 → **0** | 2 → **0** | 0 | 38 090 409 | 0 |
| A2 no forecast | 1 | 1 129 → **1 136** | 2 → **0** | 2 → **0** | 2 → **0** | 0 | 38 294 508 | 0 |

### 6 Jun 2024

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 144 | 0 | 0 | 0 | 0 | 25 332 513 | 0 |
| Baseline | 1 | 1 068 → **1 071** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 26 866 488 | 0 |
| Shorter | 1 | 1 071 → **1 078** | 1 → **0** | 1 → **0** | 17 → **0** | 0 | 27 398 467 | +35 194 (+0.128 %) |
| A1 no look-ahead | 1 | 1 068 → **1 071** | 1 → **0** | 1 → **0** | 9 → **0** | 0 | 26 700 298 | +31 883 (+0.119 %) |
| A2 no forecast | 1 | 1 068 → **1 071** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 26 894 216 | 0 |

### 7 Oct 2024

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 332 072 | 0 |
| Baseline | 1 | 919 | 0 | 0 | 0 | 0 | 32 422 058 | 0 |
| Shorter | 1 | 922 → **954** | 6 → **0** | 6 → **0** | 61 → **0** | 0 | 32 773 188 | +21 414 (+0.065 %) |
| A1 no look-ahead | 1 | 347 → **919** | 172 → **0** | 172 → **0** | 236 → **0** | 0 | 32 412 412 | +18 619 (+0.057 %) |
| A2 no forecast | 1 | 919 | 0 | 0 | 0 | 0 | 32 483 488 | 0 |

### 25 Oct 2024

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 133 | 0 | 0 | 0 | 0 | 25 332 195 | 0 |
| Baseline | 1 | 867 | 0 | 0 | 0 | 0 | 30 425 336 | 0 |
| Shorter | 1 | 910 → **942** | 6 → **0** | 6 → **0** | 65 → **0** | 0 | 32 255 563 | +487 (+0.002 %) |
| A1 no look-ahead | 1 | 918 → **927** | 2 → **0** | 2 → **0** | 44 → **0** | 0 | 29 862 841 | +15 312 (+0.051 %) |
| A2 no forecast | 1 | 904 | 1 | 0 | 0 | 0 | 31 102 347 | 0 |

### 30 Mar 2025

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 137 | 0 | 0 | 0 | 0 | 25 332 053 | 0 |
| Baseline | 1 | 1 134 → **1 137** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 28 340 573 | 0 |
| Shorter | 1 | 1 134 → **1 137** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 28 714 460 | +18 998 (+0.066 %) |
| A1 no look-ahead | 1 | 1 134 → **1 137** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 28 082 865 | 0 |
| A2 no forecast | 1 | 1 134 → **1 137** | 1 → **0** | 1 → **0** | 1 → **0** | 0 | 28 750 595 | 0 |

### 9 Nov 2025

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 331 677 | 0 |
| Baseline | 1 | 1 017 | 0 | 0 | 0 | 0 | 27 941 443 | 0 |
| Shorter | 1 | 1 020 → **1 032** | 0 | 0 | 28 → **0** | 0 | 28 893 263 | +1 802 (+0.006 %) |
| A1 no look-ahead | 1 | 1 017 | 0 | 0 | 0 → **49** | 0 → **2** | 27 760 070 | 0 |
| A2 no forecast | 1 | 1 017 | 0 | 0 | 0 | 0 | 27 708 462 | 0 |

### 17 Jan 2026

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 133 | 0 | 0 | 0 | 0 | 25 332 361 | 0 |
| Baseline | 1 | 974 | 1 | 0 | 0 | 0 | 33 046 249 | 0 |
| Shorter | 1 | 992 → **1 004** | 3 → **0** | 3 → **0** | 34 → **0** | 0 | 33 775 253 | +25 432 (+0.075 %) |
| A1 no look-ahead | 1 | 919 → **991** | 22 → **1** | 21 → **0** | 63 → **0** | 0 | 33 189 816 | 0 |
| A2 no forecast | 1 | 974 | 1 | 0 | 0 | 0 | 33 411 075 | 0 |

### 2 000 km spread

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 2 549 | 0 | 0 | 98 | 49 | 25 331 690 | 0 |
| Baseline | 1 | 2 092 → **2 123** | 9 → **0** | 9 → **0** | 180 → **176** | 15 → **86** | 27 598 336 | 0 |

### 5 000 km spread

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 4 536 | 0 | 0 | 0 | 0 | 25 331 559 | 0 |
| Baseline | 1 | 3 743 | 0 | 0 | 0 | 0 | 27 598 036 | 0 |

### May 2024 replay, one tolerance for all four

| Run | Seed | Utility | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|
| QUIET | 1 | 1 136 | 0 | 0 | 0 | 0 | 25 332 274 | 0 |
| QUIET | 2 | 1 136 | 0 | 0 | 0 | 0 | 25 332 383 | 0 |
| QUIET | 3 | 1 136 | 0 | 0 | 0 | 0 | 25 332 631 | 0 |
| P-A | 1 | 376 → **1 036** | 198 → **0** | 198 → **0** | 228 → **0** | 0 | 38 613 133 | +40 072 (+0.104 %) |
| P-A | 2 | 376 → **1 036** | 198 → **0** | 198 → **0** | 228 → **0** | 0 | 38 613 166 | +40 072 (+0.104 %) |
| P-A | 3 | 376 → **1 036** | 198 → **0** | 198 → **0** | 228 → **0** | 0 | 38 613 662 | +40 072 (+0.104 %) |
| P-B | 1 | 372 → **980** | 183 → **0** | 183 → **0** | 229 → **0** | 0 | 37 948 695 | 0 |
| P-B | 2 | 372 → **980** | 183 → **0** | 183 → **0** | 229 → **0** | 0 | 37 948 808 | +8 108 (+0.021 %) |
| P-B | 3 | 372 → **980** | 183 → **0** | 183 → **0** | 229 → **0** | 0 | 37 949 157 | +8 108 (+0.021 %) |
| P-C | 1 | 372 → **943** | 172 → **0** | 172 → **0** | 229 → **0** | 0 | 36 469 541 | +52 754 (+0.145 %) |
| P-C | 2 | 372 → **943** | 172 → **0** | 172 → **0** | 229 → **0** | 0 | 36 469 669 | +52 754 (+0.145 %) |
| P-C | 3 | 372 → **943** | 172 → **0** | 172 → **0** | 229 → **0** | 0 | 36 469 983 | +52 007 (+0.143 %) |
| P-B/q90 | 1 | 372 → **906** | 160 → **0** | 160 → **0** | 229 → **0** | 0 | 35 036 656 | +52 186 (+0.149 %) |
| P-B/q90 | 2 | 372 → **906** | 160 → **0** | 160 → **0** | 229 → **0** | 0 | 35 036 804 | +52 186 (+0.149 %) |
| P-B/q90 | 3 | 372 → **906** | 160 → **0** | 160 → **0** | 229 → **0** | 0 | 35 037 095 | +52 186 (+0.149 %) |
| P-C/q90 | 1 | 372 → **921** | 163 → **0** | 163 → **0** | 229 → **0** | 0 | 36 338 428 | +58 178 (+0.160 %) |
| P-C/q90 | 2 | 372 → **921** | 163 → **0** | 163 → **0** | 229 → **0** | 0 | 36 338 609 | +58 178 (+0.160 %) |
| P-C/q90 | 3 | 372 → **921** | 163 → **0** | 163 → **0** | 229 → **0** | 0 | 36 338 988 | +57 151 (+0.157 %) |
| P-A/tol50 | 1 | 372 → **828** | 137 → **0** | 137 → **0** | 229 → **0** | 0 | 37 901 797 | +43 412 (+0.115 %) |
| P-A/tol50 | 2 | 372 → **828** | 137 → **0** | 137 → **0** | 229 → **0** | 0 | 37 901 881 | +43 412 (+0.115 %) |
| P-A/tol50 | 3 | 372 → **828** | 137 → **0** | 137 → **0** | 229 → **0** | 0 | 37 902 198 | +43 412 (+0.115 %) |
| P-B/tol50 | 1 | 366 → **818** | 136 → **0** | 136 → **0** | 231 → **0** | 0 | 37 746 033 | +43 852 (+0.116 %) |
| P-B/tol50 | 2 | 366 → **818** | 136 → **0** | 136 → **0** | 231 → **0** | 0 | 37 746 143 | +43 852 (+0.116 %) |
| P-B/tol50 | 3 | 366 → **818** | 136 → **0** | 136 → **0** | 231 → **0** | 0 | 37 746 404 | +43 852 (+0.116 %) |
| P-C/tol50 | 1 | 366 → **795** | 129 → **0** | 129 → **0** | 231 → **0** | 0 | 35 428 617 | +40 636 (+0.115 %) |
| P-C/tol50 | 2 | 366 → **795** | 129 → **0** | 129 → **0** | 231 → **0** | 0 | 35 428 649 | +40 636 (+0.115 %) |
| P-C/tol50 | 3 | 366 → **795** | 129 → **0** | 129 → **0** | 231 → **0** | 0 | 35 429 031 | +40 636 (+0.115 %) |
| P-A/tol200 | 1 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 625 560 | 0 |
| P-A/tol200 | 2 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 625 568 | 0 |
| P-A/tol200 | 3 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 625 786 | 0 |
| P-B/tol200 | 1 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 783 927 | 0 |
| P-B/tol200 | 2 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 783 923 | 0 |
| P-B/tol200 | 3 | 382 → **1 122** | 222 → **0** | 222 → **0** | 226 → **0** | 0 | 37 784 157 | 0 |
| P-C/tol200 | 1 | 382 → **1 118** | 221 → **0** | 221 → **0** | 226 → **0** | 0 | 39 164 232 | 0 |
| P-C/tol200 | 2 | 382 → **1 118** | 221 → **0** | 221 → **0** | 226 → **0** | 0 | 39 164 226 | 0 |
| P-C/tol200 | 3 | 382 → **1 118** | 221 → **0** | 221 → **0** | 226 → **0** | 0 | 39 164 589 | 0 |

**Beside B0 and B4 + re-sync.** Each cell is B4 / variant / B0 / B4 + re-sync. A dash means that the run is not in the design (re-sync at seeds 2 and 3). B0 holds no owner view, so its split views are n/a.

| Run | Seed | Utility | Lost while available | Split views | Duplicates | Bytes |
|---|---|---|---|---|---|---|
| P-A | 1 | 376 / 1 036 / 1 036 / 1 036 | 198 / 0 / 0 / 0 | 228 / 0 / n/a / 30 | 0 / 0 / 0 / 0 | 38 613 133 / 38 653 205 / 38 613 133 / 42 211 529 |
| P-A | 2 | 376 / 1 036 / 1 036 / – | 198 / 0 / 0 / – | 228 / 0 / n/a / – | 0 / 0 / 0 / – | 38 613 166 / 38 653 238 / 38 613 166 / – |
| P-A | 3 | 376 / 1 036 / 1 036 / – | 198 / 0 / 0 / – | 228 / 0 / n/a / – | 0 / 0 / 0 / – | 38 613 662 / 38 653 734 / 38 613 662 / – |
| P-B | 1 | 372 / 980 / 980 / 980 | 183 / 0 / 0 / 0 | 229 / 0 / n/a / 46 | 0 / 0 / 0 / 0 | 37 948 695 / 37 948 695 / 37 948 695 / 41 489 557 |
| P-B | 2 | 372 / 980 / 980 / – | 183 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 37 948 808 / 37 956 916 / 37 948 808 / – |
| P-B | 3 | 372 / 980 / 980 / – | 183 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 37 949 157 / 37 957 265 / 37 949 157 / – |
| P-C | 1 | 372 / 943 / 943 / 943 | 172 / 0 / 0 / 0 | 229 / 0 / n/a / 57 | 0 / 0 / 0 / 0 | 36 469 541 / 36 522 295 / 36 469 541 / 39 803 816 |
| P-C | 2 | 372 / 943 / 943 / – | 172 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 36 469 669 / 36 522 423 / 36 469 669 / – |
| P-C | 3 | 372 / 943 / 943 / – | 172 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 36 469 983 / 36 521 990 / 36 469 983 / – |
| P-B/q90 | 1 | 372 / 906 / 906 / 906 | 160 / 0 / 0 / 0 | 229 / 0 / n/a / 69 | 0 / 0 / 0 / 0 | 35 036 656 / 35 088 842 / 35 036 656 / 38 193 540 |
| P-B/q90 | 2 | 372 / 906 / 906 / – | 160 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 35 036 804 / 35 088 990 / 35 036 804 / – |
| P-B/q90 | 3 | 372 / 906 / 906 / – | 160 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 35 037 095 / 35 089 281 / 35 037 095 / – |
| P-C/q90 | 1 | 372 / 921 / 921 / 921 | 163 / 0 / 0 / 0 | 229 / 0 / n/a / 64 | 0 / 0 / 0 / 0 | 36 338 428 / 36 396 606 / 36 338 428 / 39 654 830 |
| P-C/q90 | 2 | 372 / 921 / 921 / – | 163 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 36 338 609 / 36 396 787 / 36 338 609 / – |
| P-C/q90 | 3 | 372 / 921 / 921 / – | 163 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 36 338 988 / 36 396 139 / 36 338 988 / – |
| P-A/tol50 | 1 | 372 / 828 / 828 / 828 | 137 / 0 / 0 / 0 | 229 / 0 / n/a / 92 | 0 / 0 / 0 / 0 | 37 901 797 / 37 945 209 / 37 901 797 / 41 270 544 |
| P-A/tol50 | 2 | 372 / 828 / 828 / – | 137 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 37 901 881 / 37 945 293 / 37 901 881 / – |
| P-A/tol50 | 3 | 372 / 828 / 828 / – | 137 / 0 / 0 / – | 229 / 0 / n/a / – | 0 / 0 / 0 / – | 37 902 198 / 37 945 610 / 37 902 198 / – |
| P-B/tol50 | 1 | 366 / 818 / 818 / 818 | 136 / 0 / 0 / 0 | 231 / 0 / n/a / 95 | 0 / 0 / 0 / 0 | 37 746 033 / 37 789 885 / 37 746 033 / 41 081 047 |
| P-B/tol50 | 2 | 366 / 818 / 818 / – | 136 / 0 / 0 / – | 231 / 0 / n/a / – | 0 / 0 / 0 / – | 37 746 143 / 37 789 995 / 37 746 143 / – |
| P-B/tol50 | 3 | 366 / 818 / 818 / – | 136 / 0 / 0 / – | 231 / 0 / n/a / – | 0 / 0 / 0 / – | 37 746 404 / 37 790 256 / 37 746 404 / – |
| P-C/tol50 | 1 | 366 / 795 / 795 / 795 | 129 / 0 / 0 / 0 | 231 / 0 / n/a / 102 | 0 / 0 / 0 / 0 | 35 428 617 / 35 469 253 / 35 428 617 / 38 515 482 |
| P-C/tol50 | 2 | 366 / 795 / 795 / – | 129 / 0 / 0 / – | 231 / 0 / n/a / – | 0 / 0 / 0 / – | 35 428 649 / 35 469 285 / 35 428 649 / – |
| P-C/tol50 | 3 | 366 / 795 / 795 / – | 129 / 0 / 0 / – | 231 / 0 / n/a / – | 0 / 0 / 0 / – | 35 429 031 / 35 469 667 / 35 429 031 / – |
| P-A/tol200 | 1 | 382 / 1 122 / 1 122 / 1 122 | 222 / 0 / 0 / 0 | 226 / 0 / n/a / 4 | 0 / 0 / 0 / 0 | 37 625 560 / 37 625 560 / 37 625 560 / 41 226 245 |
| P-A/tol200 | 2 | 382 / 1 122 / 1 122 / – | 222 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 37 625 568 / 37 625 568 / 37 625 568 / – |
| P-A/tol200 | 3 | 382 / 1 122 / 1 122 / – | 222 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 37 625 786 / 37 625 786 / 37 625 786 / – |
| P-B/tol200 | 1 | 382 / 1 122 / 1 122 / 1 122 | 222 / 0 / 0 / 0 | 226 / 0 / n/a / 4 | 0 / 0 / 0 / 0 | 37 783 927 / 37 783 927 / 37 783 927 / 41 401 944 |
| P-B/tol200 | 2 | 382 / 1 122 / 1 122 / – | 222 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 37 783 923 / 37 783 923 / 37 783 923 / – |
| P-B/tol200 | 3 | 382 / 1 122 / 1 122 / – | 222 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 37 784 157 / 37 784 157 / 37 784 157 / – |
| P-C/tol200 | 1 | 382 / 1 118 / 1 118 / 1 118 | 221 / 0 / 0 / 0 | 226 / 0 / n/a / 5 | 0 / 0 / 0 / 0 | 39 164 232 / 39 164 232 / 39 164 232 / 42 903 896 |
| P-C/tol200 | 2 | 382 / 1 118 / 1 118 / – | 221 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 39 164 226 / 39 164 226 / 39 164 226 / – |
| P-C/tol200 | 3 | 382 / 1 118 / 1 118 / – | 221 / 0 / 0 / – | 226 / 0 / n/a / – | 0 / 0 / 0 / – | 39 164 589 / 39 164 589 / 39 164 589 / – |

## Results by fault scenario

B4 → variant. Utility is the mean over the seeds; the other columns are sums. A sum or mean with a missing value is n/a.

| Scenario | Seeds | Utility, mean | Seeds lower / equal / higher | Lost while available | Of these split | Split views | Duplicates | Bytes, B4 | Bytes, change |
|---|---|---|---|---|---|---|---|---|---|
| S00 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 0 | 0 | 31 249 829 | 0 |
| S01 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 82 | 0 | 25 593 207 | 0 |
| S02 | 1 – 10 | 143.7 | 0 / 10 / 0 | 1 | 0 | 138 | 0 | 21 892 261 | 0 |
| S03 | 1 – 10 | 126.2 | 0 / 10 / 0 | 54 | 0 | 0 | 0 | 31 249 829 | 0 |
| S04 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 331 | 331 | 30 272 636 | 0 |
| S05 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 331 | 331 | 31 249 829 | 0 |
| S07 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 0 | 0 | 31 273 329 | 0 |
| S08 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 0 | 0 | 31 252 329 | 0 |
| S09 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 331 | 331 | 31 273 329 | 0 |
| S10 | 1 – 10 | 144.0 | 0 / 10 / 0 | 0 | 0 | 0 | 0 | 31 257 729 | 0 |

"Lost while available" takes the B4 run of S00 with the same seed as the reference. This is a definition of this page, not of DL-162, and no expectation uses it. It goes by the mode alone: a spacecraft in a tasking mode can still be switched off, or have a payload that gives no valid observation (S01 – S03), so there it does not mean that the loss could be avoided.

Bytes aside, no seed has another outcome than under B4.

## Findings

Terms: B4 is the planner in which a spacecraft that stops observing hands its tasks to another by a fixed rule. B0 is a schedule fixed before the run. B4 + re-sync is B4 with task lists in the status reports, so that the spacecraft can settle who owns a task. sc00 – sc03 are the four simulated spacecraft. A "plan version" is a counter that rises when a spacecraft's plan changes. The "prototype" is an earlier, unrecorded build of the variant.

1. **The variant repairs the loss of DL-155 and scores below B4 in no run of this batch.** On the May 2024 replay with one tolerance it reaches 795 – 1 122 points where B4 keeps 366 – 382. On the 20 km development storms it is higher in 23 of 43 storm pairs, by 3 – 572 points; the largest gain is 7 Oct 2024 without look-ahead (347 → 919), the next 72. It changes nothing in the fault scenarios, where B4 already keeps what S00 does or loses it for other reasons.

   ![F11. B4 on the May 2024 storm, with and without its experimental repair](../figures/f11_b4_repair.png)

   *May 2024, P-B, 100 pfu, seed 1 (F11). The trace is a repeat of the two recorded runs and equals them ([`b4_repair_trace.json`](b4_repair_trace.json)).*

2. **On May 2024 its utility equals that of B0 and of B4 + re-sync; it does not beat them.** Its utility is the same as B0's in all 33 storm runs and as the re-sync's in all 11. The re-sync sends 9 – 10 % more bytes. So the variant restores what the static schedule keeps; it adds nothing to it on this storm.
3. **The added duplicates came where they were not expected.** None of the five pairs named in DL-162 has one. The two 20 km pairs that do, 23 Mar 2024 baseline (43) and 9 Nov 2025 without look-ahead (2), are not on that list, because it was made from the order of the mode changes and their cause is a lost message (finding 4). The repeated work changes no utility, completion, hazard, message count or byte count. It costs one spacecraft 2 580 s and 120 s of extra payload time *(from the traces of finding 4, unrecorded)*.
4. **Both failures have one cause: the code departs from the written rule when one exit report is lost** *(traced in repeated, unrecorded runs, 2026-12-24)*.
   - **What happens:** sc02 is already protected when sc00 and sc01 enter protection in the same step. sc01 hands its tasks to sc00, which it still believes available. sc00's first report of its own exit is lost to sc01 only. sc03 hears both exits and takes all the tasks over. sc01 hears of sc00's exit from the next report, 30 s after the lost one on both storms, and hands its tasks on again, now to sc03. By then sc03 has made its takeover, which raised its plan version.
   - **The departure:** DL-162 compares a confirmation with the version the new owner reported before the holder's exit was reported. The code starts the comparison again when sc01 hands the task on again, and by two routes it ends up with a version that already includes the takeover. On 9 Nov 2025 sc01 already knows sc03's new version and stores it (`_respond_to_loss` in `agent.py`). On 23 Mar 2024 it stores the old one, but sc03's first report after the takeover arrives in the same step. That report was made one second before sc01 handed the task on, so it does not confirm; it only raises the stored version (`_confirm`). After that sc03's version does not rise again, and none of its later reports confirms anything.
   - **The effect comes hours later:** when sc03 enters protection (3.5 h later on 23 Mar 2024, 11.8 h on 9 Nov 2025), sc01 takes its tasks back while the other three agents give them to sc03. After recovery both do some of them.
   - **Evidence:** without message loss, or with only that one message delivered, both pairs have 0 duplicates. With no loss except that one message, 23 Mar 2024 has 43 again. Without the plan-version condition both pairs are byte-identical to B4. That condition was added in review (DL-162, change (b)); the prototype did not have it and did not fail here.
   - **At 2 000 km the cause is another one:** sc00 and sc03 never hear each other, so both keep the same tasks (15 → 86 duplicates, also without message loss).

## Limits

- **All storms were seen before.** None is a held-out test: the batch can show that the variant repairs known failures, not that it helps on a new storm.
- **The development storms have one seed** (1). Messages are lost at random, and one lost report at the wrong moment can cost or double tasks. One seed can miss such a case, or show a rare one.
- **11 storm pairs are left out,** the runs without hysteresis (18 Jul 2023; 29 Jul 2023; 29 Jan 2024; 23 Mar 2024; May 2024; 6 Jun 2024; 7 Oct 2024; 25 Oct 2024; 30 Mar 2025; 9 Nov 2025; 17 Jan 2026). They set `recovery_min_dwell_s` to 0, which the option refuses. G2, G3, G4, G6 and G7 say nothing about them.
- **S06 (stale status reports) was not run.** The option acts on what the reports say, so it should not help there. Whether it does harm is not known.
- **Known cases of double work and loss** (DL-162): "one lost report at the wrong moment can still cost or double the tasks of one entry (with 1 % loss, as configured, 3 of 4 000 tasks lost and 11 doubled in 1 000 random agent-level cases of two entries each; B4 loses 1 848 in the same cases); a task that the new owner skips because it overlaps another can still be lost, as in B4; spacecraft that share tasks without hearing each other gain nothing; when a radio goes silent during such an entry, the option can double tasks where B4 loses them (of 2 000 random tasks 62 doubled and 0 lost, against 0 and 508 under B4; in a second check, written independently with other settings, 129 and 0 against 16 and 1 369); and with every message delivered tasks can still be doubled when one spacecraft's exit or return is not yet reported while another's report arrives, because an agent judges itself by its own mode and its peers by its last report." These numbers come from unrecorded agent-level tests, not from this batch.
- **More duplicates than under B4 in this batch:** 23 Mar 2024, Baseline, seed 1 (0 → **43**); 9 Nov 2025, A1 no look-ahead, seed 1 (0 → **2**); 2 000 km spread, Baseline, seed 1 (15 → **86**).
- **G8, utility:** B4 already reaches the utility of S00 in 40 of the 40 runs of S07 – S10. There the variant can only equal it or lose.
- **What the files cannot show:** which tasks were done twice, and when; whether a failure comes from a lost message or from the order of the reports; how protection differs if G4 fails, because they hold only a digest of the mode history and hazard times; and in what the outputs differ if G5 fails.
- **The check against recorded runs** leaves out the duplicates of the fault scenarios, whose recorded rows predate DL-095, and the bytes of the May 2024 replay and the fault scenarios. Its table counts what was compared.
- **The code was not corrected after these runs.** The results are those of the variant as built. A correction would be a new variant, with its own decision entry and its own runs, and cannot change the outcome of G3 (DL-164).
- **Corrections to DL-162** (DL-164): DL-162 says that spacecraft which cannot hear each other "gain nothing". That is wrong: at 2 000 km the baseline gains 31 points, with 71 more duplicates. DL-162 also limits the effect of one lost report to the entry into protection at which it is lost. It can appear at a later entry, hours afterwards.
