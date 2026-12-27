# Sharing work with 8 and 12 spacecraft

> **Status:** 2026-12-27. Design and marks DL-194, outcome DL-199. Replay recorded from clean commit `8122483`, full simulations from `449387b` (both `git_dirty: false`; 30 runs, about 1 h each). **Both marks are met with 8 and with 12 spacecraft: sharing work still beats a static schedule in storms. More spacecraft add no science here.** Owner review pending.

## Question

Every other result uses four spacecraft. In a longer train the ends are too far apart to hear each other. Do the spacecraft still coordinate, and does sharing work still beat a schedule fixed beforehand?

## Method

- **Fleets:** one plane, 20 km apart, limits 100 / 100 / 50 / 200 pfu repeated. The crosslink reaches 100 km; the train is 60 km long with 4 spacecraft, 140 km with 8 and 220 km with 12.
- **Replay** (49 past storms): the science of the static schedule, exactly, and of the best assignment that sharing could reach. It repeats the recorded runs with four spacecraft.
- **Full simulations** (B3 + timeout): every twelfth storm by date (5), in quiet, with the baseline and with per-pass protection. They show whether the spacecraft reach that best assignment.
- **Marks, set before the runs, for each size:**
  - **C, coordination:** in each of the 15 simulations the science, with duplicates charged, is at most 0.02 of the quiet value below the best assignment, and no payload runs in a protected mode.
  - **S, sharing still wins:** the 95 % interval of best assignment minus static schedule over the 49 storms (baseline protection), less the largest shortfall under C, lies above 0.

## Result

| Spacecraft | Largest shortfall (C: at most 0.02) | Runs equal to the best assignment | Payload steps in a protected mode | Advantage of sharing [95 % interval] | Lower end less the shortfall (S: above 0) |
|---|---|---|---|---|---|
| 8 | 0.0079 | 12 of 15 | 0 | +0.0749 [+0.0625, +0.0874] | +0.055 |
| 12 | 0.0079 | 12 of 15 | 0 | +0.0751 [+0.0627, +0.0876] | +0.055 |
| 4, for comparison | 0.0079 | 12 of 15 | 0 | +0.0748 [+0.0626, +0.0871] | – |

The row for four spacecraft uses the recorded runs of the same five storms.

Science of the five storms (summed priority, simulated, B3 + timeout):

| Storm window from | Quiet, 4 / 8 / 12 | Baseline, 4 / 8 / 12 | Per pass, 4 / 8 / 12 |
|---|---|---|---|
| 4 Nov 1997 | 1126 / 1129 / 1133 | 962 / 965 / 969 | 1030 / 1033 / 1037 |
| 14 Aug 2001 | 1133 / 1136 / 1136 | 1060 / 1063 / 1063 | 1085 / 1088 / 1088 |
| 24 Oct 2003 | 1140 / 1144 / 1144 | 692 / 696 / 696 | 879 / 883 / 883 |
| 21 Jan 2012 | 1133 / 1133 / 1137 | 650 / 650 / 654 | 845 / 845 / 849 |
| 3 Sep 2017 | 1133 / 1136 / 1136 | 988 / 994 / 994 | 1031 / 1037 / 1037 |

1. **The spacecraft coordinate as well in a long train as in a short one.** No observation was made twice, and the three shortfalls at each size fall on the same storms, with the same size, as with four spacecraft. A longer train adds none.
2. **More spacecraft bring almost no extra science:** at most 7 points of about 1 140. All pass the same targets within half a minute, and four with these limits already include one of 200 pfu.
3. **Messages grow with the fleet:** about 3.2, 6.4 and 9.7 GB in a quiet week for the whole fleet.
4. **Per-pass protection beats the baseline on all five storms at both sizes,** and no spacecraft has more unprotected hazard than under the baseline.

**What the advantage rests on** (replay, baseline protection, no mark):

| Limits | 4 spacecraft | 8 | 12 |
|---|---|---|---|
| Pattern used here | +0.075 | +0.075 | +0.075 |
| Equal (100 pfu for all) | +0.0001 | +0.0001 | +0.0001 |
| Drawn from 50, 100 and 200 pfu (mean of 200 fleets) | +0.060 | +0.073 | +0.075 |

Sharing helps in storms only if the limits differ. With drawn limits a larger fleet is likelier to include a tolerant spacecraft, so the advantage grows and then levels off.

**Expected beforehand:** S met at both sizes with the advantage unchanged within 0.01; C met at 8 and open at 12; almost nothing with equal limits; growth with drawn limits. All hold, and C is met at 12.

## Limits

- **One train and one spacing.** Wider formations or several planes share fewer targets and lose contact more often; neither was run.
- **Easy targets to share:** 16 regions, far apart, so one spacecraft can make every observation. With more targets than one can serve, a larger fleet would add science and coordination would be harder.
- **Five of 49 storms** in full simulation, one seed, no faults added. The fault results (report §5.2) are for four spacecraft only.
- The S mark combines simulated shortfalls from five storms with a replay of 49.
- Synthetic spacecraft, limits and tasks.

## Reproduce

    uv run python scripts/experiments/fleet_size.py --out <dir>                       # replay, 49 storms
    uv run python scripts/experiments/fleet_size.py --out <dir> --full --workers 2    # 30 runs, resumes if stopped

Files: [`fleet_size.csv`](fleet_size.csv), [`fleet_size_meta.json`](fleet_size_meta.json) (replay), [`fleet_size_full.csv`](fleet_size_full.csv), [`fleet_size_full_meta.json`](fleet_size_full_meta.json) (simulations). `tests/unit/test_fleet_size.py` decides both marks again from the two tables.
