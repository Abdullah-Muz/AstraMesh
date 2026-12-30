# The radiation belt over the South Atlantic

> **Status:** recorded 2026-12-26 from clean commits `02b7c5c` (study), `faa9457` (electrons) and `a5e9878` (SAMPEX), all `git_dirty: false`. Design and marks DL-190, outcome DL-191. **Mark W holds: with the belt, per-pass protection still keeps more science than the baseline, +0.055 [+0.040, +0.070]. Mark A fails at 50 pfu: on three storms more than 5 % of the danger measured near the belt lies where work is allowed.** A check added afterwards puts most of that down to trapped electrons, which the model does not have. Owner review pending.

## Question

The simulator had storm protons near the poles only. A real spacecraft at this height also crosses the inner radiation belt over the South Atlantic on several orbits a day. Does per-pass protection ([`PAST_STORMS.md`](PAST_STORMS.md)) still pay with the belt, and is the region that it leaves open safe near the belt?

## Method

**Map.** NOAA-15 and NOAA-16 measured protons above 16 MeV at 807 and 849 km. Their mean flux on 54 satellite-days outside every test window is stored by field strength and magnetic shell (IGRF-14), which order trapped protons. The same two coordinates then give the flux at 525 km.

**Rule.** The belt is known beforehand and needs no alarm. A payload is off whenever the map reaches its limit within 120 s, with and without a storm, in every arm.

**Study.** As in [`SHUTDOWN_CEILING.md`](SHUTDOWN_CEILING.md), the supervisor is replayed on the 49 past storms and agrees with the recorded runs on all of them. Science kept is the best assignment of observations, as a share of a quiet week without the belt.

**Marks, set before any storm was analysed**

- **W:** the 95 % interval of the science kept, per pass minus baseline, lies above 0 with the belt as mapped and at 0.3 of it.
- **A:** of the time that polar satellites measured at or above each limit near the belt during 44 of the storms, at most 1 % lies where work is allowed, and at most 5 % on any storm with 1 h of it.

## Is the map right?

| Check | Result |
|---|---|
| NOAA-16 predicted from NOAA-15 | sums agree within 2.4 % |
| Level by year, 2000 – 2005 | 7 % below to 11 % above the mean |
| SAMPEX, which flew at 470 – 635 km: place | none of its area at or above 20 pfu lies outside the map's |
| SAMPEX: strength | about 0.3 of the map (median 0.28 – 0.35) |

The map is therefore an **upper value**. SAMPEX also shows that 77 % of the belt's protons above 19 MeV exceed 70 MeV. Such protons can pass the shield of the NOAA detector, which would explain the difference; that is not proven here.

## Result: science

| | Quiet week | Baseline | Per pass | Per pass minus baseline |
|---|---|---|---|---|
| No belt | 1.000 | 0.851 | 0.913 | +0.062 [+0.045, +0.079] |
| Belt as mapped (upper value) | 0.951 | 0.809 | 0.864 | +0.055 [+0.040, +0.070] |
| 0.3 of the map | 1.000 | 0.851 | 0.913 | +0.062 [+0.045, +0.079] |

- **Mark W holds at both strengths,** and per pass is worse than the baseline on no storm.
- **The belt as mapped costs 0.050 even without a storm.** It closes 36 min per spacecraft and day. One of the 16 targets, at 20° S, 45° W, lies inside and is lost. At 0.3 of the map it closes 11 min and costs almost nothing.

## Result: safety

| Limit | Measured near the belt | Where work is allowed | Share | Worst storm | Mark A | *Without electrons (added): share, worst storm* |
|---|---|---|---|---|---|---|
| 50 pfu | 1 626 h | 44 368 s | 0.76 % | 8.4 % | **fails** | 0.36 %, 4.8 % |
| 100 pfu | 1 339 h | 26 016 s | 0.54 % | 3.7 % | holds | 0.40 %, 3.8 % |
| 200 pfu | 1 058 h | 25 120 s | 0.66 % | 4.1 % | holds | 0.64 %, 4.1 % |

**The mark fails on October – November 2003 (8.4 %), September 2004 (5.3 %) and January 2005 (6.5 %).**

**Why** *(added after the result)*. By an unrecorded look at these three storms, 96 – 100 % of the counts in question have almost no signal in the detector's higher channel, as electrons of a few MeV give. The check of the polar edge had left such counts out (DL-180); this study did not, and its mark did not say so. Two tests:

- With that filter, all three limits pass, the closest at 4.8 % against 5 %.
- Without any filter, on the shells 2 ≤ L < 3.2, the satellites measured 25 648 s at or above 50 pfu at the belt's longitudes and 32 s at all others, in about the same time there (603 and 614 h). Storm protons would reach a shell at every longitude. Trapped particles come this low only over the South Atlantic.

So the counts are not a leak of storm protons into the open region. **They are still radiation.** After large storms, trapped electrons fill shells just outside the closed zone, and neither the map nor the per-pass rule knows of them. The recorded mark stays failed.

## Limits

- **The map does not change with storms.** That is what mark A shows. A real system would need a second zone, or a live electron reading, for the days after a large storm. *(Added 2026-12-27:)* at limits of 10 to 40 pfu the mark fails on the same three storms, and in two of them the trapped radiation was there before the storm ([`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md), DL-210). A second zone, drawn from the magnetic field, closes that gap on 58 other storms ([`WIDER_ZONE.md`](WIDER_ZONE.md), DL-212).
- **Heights.** The safety check is at 807 – 870 km. SAMPEX supports the map at 525 km on 16 quieter days, not in storms. *(Added 2026-12-30, DL-249:)* it is now compared with SAMPEX in 26 storms as well ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)). The map alone leaves up to 17 % of the danger open there at low limits; the zone of [`WIDER_ZONE.md`](WIDER_ZONE.md) closes that.
- **Flux, not dose.** Belt protons are more energetic than storm protons and harder to shield, so the same limit in pfu may be too lenient for them. *(Added 2026-12-29:)* [`POWERED_DOSE.md`](POWERED_DOSE.md) counts them above 16, 35 and 70 MeV: with this map's zone closed, per pass adds at most 0.05 ordinary belt days per storm to those met with the power on (DL-227).
- **No planner runs in the study of 49 storms.** It runs in the ten full simulations below, on five of them.
- **One target of 16 lies in the belt.** Another set of targets would give another cost.

## In the simulator

`environment.radiation_belt: {}` adds the belt to a storm replay: observations that touch the closed zone are not scheduled, for any planner. It is off by default, and recorded configuration hashes do not change.

**Ten full simulations** *(added 2026-12-26, commit `82a8040`, DL-193)* check the option and the replay above: every twelfth storm by date, B3 + timeout, both kinds of protection. Points of science, against the best assignment that the study computed:

| Window from | Baseline | Per pass | Belt closed (spacecraft-hours) |
|---|---|---|---|
| 4 Nov 1997 | 914 of 914 | 978 of 978 | 15.7 h |
| 14 Aug 2001 | 1008 of 1008 | 1029 of 1032 | 18.0 h |
| 24 Oct 2003 | 660 of 664 | 819 of 819 | 18.3 h |
| 21 Jan 2012 | 618 of 618 | 789 of 789 | 21.9 h |
| 3 Sep 2017 | 936 of 936 | 975 of 984 | 23.7 h |

- No payload observed while the belt was over the limit, and the closed time is that of the replay in every run.
- Seven runs reach the best assignment. The largest gap is 0.008 of a quiet week, and each gap is the same as without the belt.

## Reproduce

    uv run python scripts/data/make_belt_map.py --fetch && uv run python scripts/data/make_belt_map.py
    uv run python scripts/experiments/belt_study.py --out <dir>          # about 1 h, 1 worker
    uv run python scripts/experiments/belt_electrons.py --out <dir>      # about 20 min
    uv run python scripts/experiments/belt_full_runs.py --out <dir>      # about 80 min, 1 worker

The SAMPEX check needs one more package; its command is in `scripts/experiments/belt_sampex_check.py`. Files: [`belt_study.csv`](belt_study.csv), [`belt_study_polar.csv`](belt_study_polar.csv), [`belt_study_meta.json`](belt_study_meta.json), [`belt_electrons.csv`](belt_electrons.csv), [`belt_electrons_meta.json`](belt_electrons_meta.json), [`belt_sampex_check.json`](belt_sampex_check.json), [`belt_full_runs.csv`](belt_full_runs.csv), [`belt_full_runs_meta.json`](belt_full_runs_meta.json).
