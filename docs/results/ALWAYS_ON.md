# Per-pass protection for a payload that observes all the time

> **Status:** recorded 2026-12-29 from clean commit `7a023f9` (`git_dirty: false`; replay of 49 storms). Design and marks DL-230, outcome DL-231. **Two of three marks are met and one failed. Per-pass protection is worth more to a payload that observes all the time than to one with a few targets: +23 points of its observing time, with limits near those at which a real payload was switched off. The earlier finding that 4 switch-ons a day are enough does not carry over: they keep 18 % of that gain. Four satellites that take turns keep 99.8 % with at most 8 a day each. Nearly all of the gain lies below 60° latitude.** Owner review pending.

## Question

All science so far was counted as observations of 60 s over 16 regions. A monitor or a mapper observes whenever it is on. Do the main results hold for it, and in particular the one that few switch-ons are needed ([`SWITCH_BUDGET.md`](SWITCH_BUDGET.md))?

## Method

- **What a payload may do is unchanged.** The supervisor of each of the four spacecraft is replayed on the 49 past storms as in [`RESTART_TIMES.md`](RESTART_TIMES.md), with the limits used so far (100 / 100 / 50 / 200 pfu), a fifth of them (20 / 20 / 10 / 40 pfu, the main case) and warm-ups of 0 to 30 min. Only what counts as science is new.
- **Three measures,** each as a share of the same 8 days without a storm:
  - **Observing time:** time on, summed over the four payloads. Every payload measures something of its own.
  - **Team coverage:** time with at least one payload on. The four fly 20 km apart and see the same ground.
  - **Daily map:** cells of about 220 km directly below a payload that is on, each counted once a day.
- **Switch-on budget:** the most that per pass can keep if every payload may switch on at most 1, 2, 4, 8 or 16 times a day. *Alone*, each payload takes its longest stretches of the day. *In turns*, the stretches are chosen for the four together, for the most team coverage. Both know the whole storm, so they are **upper bounds for any rule**.
- **Checks before any result was read:** the time off of every spacecraft equals the recorded one in all cases. A payload that is never off keeps the battery at 76 % or more and fills 86 % of the storage in 8 days, so this spacecraft could carry it.
- **Marks, set before the run, for a fifth of the limits:**
  - **P:** per pass is worth having for team coverage and for the map, with an instant restart and with 15 min. The 95 % interval of its gain lies above 0 and the mean is at least 0.02.
  - **F:** with 4 switch-ons a day, alone, at least 0.9 of the gain in observing time is kept, as with few targets.
  - **C:** with 8 a day each, in turns, at least 0.9 of the gain in team coverage is kept.

## Result

| Mark | Needed | Found | |
|---|---|---|---|
| P, team coverage | ≥ 0.02 | +0.180 instant, +0.081 at 15 min | met |
| P, daily map | ≥ 0.02 | +0.194 instant, +0.092 at 15 min | met |
| **F** | 0.9 of the gain | **0.18** | **failed** |
| C | 0.9 of the gain | 0.998 | met |

**What is kept,** mean of 49 storms, a fifth of the limits:

| Measure | Restart | Baseline | Per pass | Gain [95 % interval] | Off only in danger |
|---|---|---|---|---|---|
| Observing time | instant | 0.592 | 0.822 | +0.229 [+0.200, +0.258] | 0.894 |
| | 15 min | 0.589 | 0.691 | +0.102 [+0.089, +0.114] | |
| Team coverage | instant | 0.681 | 0.861 | +0.180 [+0.151, +0.208] | 0.918 |
| | 15 min | 0.678 | 0.759 | +0.081 [+0.068, +0.093] | |
| Daily map | instant | 0.687 | 0.881 | +0.194 [+0.163, +0.224] | 0.937 |
| | 15 min | 0.684 | 0.776 | +0.092 [+0.078, +0.107] | |

With the limits used so far the gains with an instant restart are +0.125, +0.083 and +0.090. Per pass is not worse on any storm, in any measure, at any restart time. The gain in observing time follows from the recorded time off and was known before the run; it has no mark.

**With a budget,** a fifth of the limits, share of the gain that is kept:

| Switch-ons a day, at most | Alone, observing time: instant | 15 min | In turns, team coverage: instant | 15 min |
|---|---|---|---|---|
| 1 | 3 % | 3 % | 17 % | 18 % |
| 2 | 9 % | 10 % | 36 % | 38 % |
| **4** | **18 %** (mark: 90 %) | 20 % | 66 % | 68 % |
| **8** | 35 % | 37 % | **99.8 %** (mark: 90 %) | 99.7 % |
| 16 | 63 % | 66 % | 100 % | 100 % |

**Where on Earth,** team coverage by latitude, a fifth of the limits, instant restart:

| Latitude, north or south | Baseline | Per pass | Off only in danger |
|---|---|---|---|
| 0 – 30° | 0.681 | 0.9999 | 1.000 |
| 30 – 60° | 0.681 | 0.894 | 0.979 |
| 60 – 90° | 0.682 | 0.683 | 0.769 |

1. **The gain is larger than with few targets:** +0.229 of the observing time and +0.180 of the team coverage, against +0.133 of the science in [`LOWER_LIMITS.md`](LOWER_LIMITS.md).
2. **Every switch-on now buys about the same,** some 27 min of observing. A budget alone therefore costs almost in proportion.
3. **Taking turns solves this for a team that sees the same ground.** With at most 8 a day each, a payload switches on 26 times per storm instead of 99, and the team loses at most 0.001 of its coverage on any storm. Each payload is then on for less time, so this does not help payloads that each measure something of their own.
4. **A payload that watches the poles gains nothing** (+0.001 above 60°). Near the equator per pass removes the loss altogether.
5. **The longest useful restart is 20 min** in all three measures, with both sets of limits. At 25 min the gain is below 0.02.
6. **Sharing keeps its lead** with the baseline: team coverage is 0.089 above what fixed equal turns would give, as with few targets (+0.088).

**Expected beforehand:** P met, F failed, C met, and nearly everything lost at the poles during an alarm. All hold.

## What this means for a user

- **Low and middle latitudes** (land, ocean, weather): per pass is worth having for restarts up to 20 min.
- **Polar science** (ice, aurora): it is not. There only a tighter edge would help, and the one that was tried failed its safety mark ([`REAL_FIELD_MAP.md`](REAL_FIELD_MAP.md)).
- **Wear:** a single satellite must accept about 100 switch-ons per storm or give up the gain in proportion. A close formation can share them.

## Limits

- **A count on the replay, not a simulation.** The simulator has no payload that observes all the time. Its time off is the replay's.
- **The turns know the whole storm.** A rule on board would have to agree on them ahead of time over the crosslinks. That was not simulated. *(Added 2026-12-30:)* a rule that takes turns on board was tested in [`ONLINE_SWITCHING.md`](ONLINE_SWITCHING.md) (DL-238). With 8 a day each it keeps 99.3 % of the gain with an instant restart and 97.8 % with 15 min, if the satellites are in contact; without contact about 30 %. **With 4 a day each and 15 min the number here is not reached on board:** 58 % of the gain instead of 68 %.
- **All observing time is worth the same,** day or night, and all cells are too. A payload that needs daylight or clear sky was not looked at.
- **The map sees only the point below the satellite.** A wide swath would fill gaps from neighbouring passes and lose less.
- **Without the radiation belt** over the South Atlantic. Near these limits a payload would also have to be off there ([`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md)), with either protection. *(Added 2026-12-31:)* with the belt, the wider zone, a restart after every switch-off and switch-ons chosen on board together, the team still gains +0.100 of the time on the 14 storms since July 2023, and +0.035 with 15 min, with 8 switch-ons a day. 4 a day failed its mark. On calm days one payload works and three are off ([`TOGETHER_ALWAYS.md`](TOGETHER_ALWAYS.md), DL-260).
- The 49 storms were used before. One orbit (525 km, 97.5°), one formation of four with the same ratios between the limits. The team results rest on those differences ([`FLEET_SIZE.md`](FLEET_SIZE.md)).

## Reproduce

    uv run python scripts/experiments/always_on.py --out <dir> --workers 4

Files: [`always_on.csv`](always_on.csv), [`always_on_meta.json`](always_on_meta.json). `tests/unit/test_always_on.py` decides the marks again from the table. The run was stopped once for lack of memory after 46 storms; the last three were added from the same commit.
