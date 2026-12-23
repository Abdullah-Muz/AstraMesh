# B1 and B2 on the held-out storms, and the storms without the supervisor (H4)

> **Status:** recorded 2026-12-23 from commit `4e39642` (`git_dirty: false`; 108 new runs beside 108 recorded ones; 2.6 h in the last attempt, 0 runs kept from interrupted attempts). Design DL-146. Owner review pending.

## Setup

- **Base:** the held-out comparison ([`HELDOUT.md`](HELDOUT.md), DL-113): 6 test storms, per-spacecraft risk with tolerances 100 / 100 / 50 / 200 pfu, the 20 km formation, the P-B median forecast, seeds 1 – 3. Nothing is tuned. These storms have been seen since DL-115.
- **B1 and B2 (DL-146 (6)):** baseline and QUIET (no storm) under B1, the centralized MILP reference that plans with privileged information, and B2, the one-shot auction. The B0, B3 + timeout and B4 values are the recorded rows of [`heldout_runs.csv`](heldout_runs.csv), not reruns; the script rebuilds each of their configurations and checks its hash.
- **Without the supervisor (DL-146 (7), H4):** the baseline with `supervisor.enabled: false` under B3 + timeout and B4. The supervisor runs in shadow: its mode is logged, but payload, tasking and hand-on logic see NOMINAL.
- **H4's wording** is about unsafe manoeuvres. No planner proposes manoeuvres, so this tests the payload-command analogue only.
- **Measures:**
  - *Retention*: baseline utility divided by the same planner's QUIET utility, same storm and seed.
  - *Unsafe payload step*: a 10 s step in which the payload ran while the shadow mode was outside the science modes (NOMINAL, STORM_WATCH). Counted only with the supervisor off; with it on, the recorded `payload_steps_in_protected_modes` is used.
  - *Unprotected hazard*: time in which the measured flux at the spacecraft is at or above its tolerance while it is not in PROTECTIVE or RECOVERY, summed over the four spacecraft. With the supervisor off this is all the hazard time.
  - *Exposure*: observation time spent in hazard.
  - Pooled values: seed means per storm, then the mean and 95 % t-interval over the 6 storms.
- **Reproduce:** `uv run --locked python scripts/experiments/storm_followups.py --out <dir> --workers 2`
  - Files: [`storm_followups_runs.csv`](storm_followups_runs.csv), [`storm_followups_summary.csv`](storm_followups_summary.csv), [`storm_followups_meta.json`](storm_followups_meta.json).

## Expectations stated before the runs

E6 and E7 are written in the script's header, committed before the run (`19153f7`). DL-146 (7) states E7's step counts; E6 is only in the script. Verdicts are recomputed from the csv files.

|  | Expectation | Result |
|---|---|---|
| E6 | B1's QUIET utility is at least every decentralized planner's (B2, B3 + timeout, B4), on every storm and seed | **Held** (54 comparisons) |
| E6, also checked by the script | The same against B0, which is not decentralized | **Held** (18 comparisons) |
| E6, B2 | B2's storm retention: no direction expected | 0.8180 [0.7224, 0.9136] |
| E7, off | Supervisor off: more than 0 unsafe payload steps in every run | **Held** (36 runs) |
| E7, off | Supervisor off: no protected time | **Held** (36 runs). True by construction: the acted-on mode is always NOMINAL |
| E7, on | Supervisor on: 0 payload steps in protected modes (recorded rows) | **Held** (36 runs) |

### Exceptions

None: every case was measured and none failed.

## B1 and B2 beside the recorded planners

Utility, QUIET → baseline. One value where the three seeds agree, otherwise seeds 1 / 2 / 3.

| Storm | B0 | B1 | B2 | B3 + timeout | B4 |
|---|---|---|---|---|---|
| 6 Jun 2024 | 1 144 → 1 025 | 1 144 → 1 025 | 1 144 → 1 025 | 1 144 → 1 071 | 1 144 → 1 068 |
| 7 Oct 2024 | 1 136 → 898 | 1 136 → 898 | 1 136 → 898 | 1 136 → 919 | 1 136 → 919 |
| 25 Oct 2024 | 1 133 → 748 | 1 133 → 768 | 1 133 → 768 | 1 133 → 867 | 1 133 → 867 |
| 30 Mar 2025 | 1 137 → 1 077 | 1 137 → 1 067 | 1 137 → 1 067 | 1 137 → 1 137 | 1 137 → 1 134 |
| 9 Nov 2025 | 1 136 → 925 | 1 136 → 916 | 1 136 → 916 | 1 136 → 1 017 | 1 136 → 1 017 |
| 17 Jan 2026 | 1 133 → 903 | 1 133 → 905 | 1 133 → 905 | 1 133 → 971 | 1 133 → 974 |

Retention:

| Storm | B0 | B1 | B2 | B3 + timeout | B4 |
|---|---|---|---|---|---|
| 6 Jun 2024 | 0.8960 | 0.8960 | 0.8960 | 0.9362 | 0.9336 |
| 7 Oct 2024 | 0.7905 | 0.7905 | 0.7905 | 0.8090 | 0.8090 |
| 25 Oct 2024 | 0.6602 | 0.6778 | 0.6778 | 0.7652 | 0.7652 |
| 30 Mar 2025 | 0.9472 | 0.9384 | 0.9384 | 1.0000 | 0.9974 |
| 9 Nov 2025 | 0.8143 | 0.8063 | 0.8063 | 0.8952 | 0.8952 |
| 17 Jan 2026 | 0.7970 | 0.7988 | 0.7988 | 0.8570 | 0.8597 |
| **Mean, 95 % interval** | 0.8175 [0.7137, 0.9213] | 0.8180 [0.7224, 0.9136] | 0.8180 [0.7224, 0.9136] | 0.8771 [0.7875, 0.9668] | 0.8767 [0.7883, 0.9650] |

Duplicates under B1 and B2: none in any run.

Payload steps in protected modes under B1 and B2: 0 in every run.

## Supervisor off against on

Supervisor on (recorded baseline) → off (this run). One value where the three seeds agree.

| Planner | Storm | Utility | Unsafe steps, off | Unprotected hazard (s) | Exposure (s) | Duplicates |
|---|---|---|---|---|---|---|
| B3 + timeout | 6 Jun 2024 | 1 071 → 1 144 | 216 | 480 → 74 710 | 0 → 510 | 0 → 0 |
| B3 + timeout | 7 Oct 2024 | 919 → 1 136 | 426 | 0 → 159 230 | 0 → 1 160 | 0 → 0 |
| B3 + timeout | 25 Oct 2024 | 867 → 1 133 | 660 | 0 → 217 890 | 0 → 1 420 | 0 → 0 |
| B3 + timeout | 30 Mar 2025 | 1 137 → 1 137 | 126 | 120 → 34 120 | 0 → 260 | 0 → 0 |
| B3 + timeout | 9 Nov 2025 | 1 017 → 1 136 | 396 | 0 → 159 530 | 0 → 1 340 | 0 → 0 |
| B3 + timeout | 17 Jan 2026 | 971 → 1 133 | 404 | 500 → 131 210 | 50 → 1 120 | 0 → 0 |
| B4 | 6 Jun 2024 | 1 068 → 1 144 | 216 | 480 → 74 710 | 0 → 500 | 0 → 0 |
| B4 | 7 Oct 2024 | 919 → 1 136 | 426 | 0 → 159 230 | 0 → 1 090 | 0 → 0 |
| B4 | 25 Oct 2024 | 867 → 1 133 | 696 | 0 → 217 890 | 0 → 1 480 | 0 → 0 |
| B4 | 30 Mar 2025 | 1 134 → 1 137 | 108 | 120 → 34 120 | 0 → 250 | 0 → 0 |
| B4 | 9 Nov 2025 | 1 017 → 1 136 | 378 | 0 → 159 530 | 0 → 1 270 | 0 → 0 |
| B4 | 17 Jan 2026 | 974 → 1 133 | 410 | 500 → 131 210 | 50 → 1 060 | 0 → 0 |

Pooled over the storms, off − on:

| Planner | Retention change | Extra unprotected hazard (s) | Unsafe payload steps, off |
|---|---|---|---|
| B3 + timeout | +0.1229 [+0.0332, +0.2125] | +129 265 [+60 011, +198 519] | 371 [177, 566] |
| B4 | +0.1233 [+0.0350, +0.2117] | +129 265 [+60 011, +198 519] | 372 [161, 584] |

**Unsafe steps by the shadow's mode and by the reason of its latest transition** (sums over storms and seeds):

| Planner | By |  | Steps |
|---|---|---|---|
| B3 + timeout | mode | `PROTECTIVE` | 6 678 |
| B3 + timeout | mode | `RECOVERY` | 6 |
| B3 + timeout | reason | `radiation>=1.0` | 6 678 |
| B3 + timeout | reason | `radiation_released_after_dwell` | 6 |
| B4 | mode | `PROTECTIVE` | 6 696 |
| B4 | mode | `RECOVERY` | 6 |
| B4 | reason | `radiation>=1.0` | 6 696 |
| B4 | reason | `radiation_released_after_dwell` | 6 |

**Seeds:** every new group gives the same utility, unprotected hazard and unsafe steps on its three seeds.

## Findings

1. **B1 and B2 do no better than the static schedule in storms.** Mean retention is 0.818 under both, 0.8175 under B0 and 0.877 under B3 + timeout and B4. Against B0 they are better on two storms, worse on two and equal on two. B1 and B2 give the same utility in every run. Neither moves a task once its plan is set, which fits this; it was not tested separately. That B1's better information does not help fits the storm not being in its plan.
2. **E6 holds only as a tie.** In QUIET all five planners reach the same utility on every storm, so these runs do not show how tight B1's upper bound is. The nominal schedule is too loose to rank planners, as in the fault-free day (REPORT §5.1).
3. **Without the supervisor both planners keep all the science and run the payload through the storm.** Retention rises by 0.123, to the QUIET value on every storm, with 108 – 696 unsafe steps a run (18 min to nearly 2 h, summed over the formation). Every one is due to radiation. Unprotected hazard rises by 129 265 s (36 h) a run on average. Exposure, the observation time inside measured hazard, adds up to about a quarter of the unsafe-step time: the supervisor also holds the payload off outside measured hazard (early entry on a forecast, the time between passes and the release delay; the files do not separate these).
4. **H4 stays not tested as worded.** No planner proposes manoeuvres. For payload commands the supervisor removes every unsafe step, by its own definition, at a price of about 12 % of the science on these storms.

## Limits

- Six storms, all seen before; seeds are not independent storms.
- B0, B3 + timeout and B4 come from an earlier commit; only their configurations were checked against the present code, not their outcomes. For B4 seed 1 there is more: [`b4_status_runs.csv`](b4_status_runs.csv), from the same commit as this run, repeats the baseline and QUIET runs with the same utility.
- H4 covers the baseline arm under B3 + timeout and B4 only.
- **"Unsafe" is the supervisor's own judgement.** Running the payload in hazard carries no modelled damage, so a utility gain without the supervisor is an upper bound on the benefit. Unprotected hazard and exposure use the measured flux instead.
- **Not measured with the supervisor on:** unsafe steps. The csv holds 0 in `unsafe_payload_steps` for the 72 B1 and B2 runs; these zeros are placeholders and are not used here. So is the 0 in `exposure_s` of the 36 QUIET runs.
- Not measured: tasks lost while a peer could take them, messages and bytes, and time the shadow spent in SAFE (`shadow_protected_s` holds PROTECTIVE and RECOVERY only).
- The runs predate the pending change to the RECOVERY exit (DL-154). By an unrecorded replay of the supervisor's inputs, none of these configurations changes under it.
