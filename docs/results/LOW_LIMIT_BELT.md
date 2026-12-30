# The South Atlantic belt and the polar edge at lower radiation limits

> **Status:** recorded 2026-12-27 from clean commits `4133712` (replay of 49 storms, satellites on 44, ten full simulations) and `79a6d84` (what is left near the belt), all `git_dirty: false`. Design and marks DL-209, outcome DL-210. **Three of the four marks are met: with the belt, per-pass protection still keeps more science (+0.118 with an instant restart, +0.050 with 15 min), and away from the belt the region that it opens was safe down to 10 pfu. The safety mark near the belt fails at all three limits, on the same three storms as before.** Owner review pending.

## Question

With limits near the flux at which NASA's CALIPSO was switched off (20 / 20 / 10 / 40 pfu, [`LOWER_LIMITS.md`](LOWER_LIMITS.md)), per-pass protection gains the most. Two things were not known there. What does the radiation belt over the South Atlantic do to that gain? And is the region where work is allowed free of radiation at 10, 20 and 40 pfu? The checks against polar satellites had stopped at 50 pfu ([`POLAR_CHECK.md`](POLAR_CHECK.md)), and near the belt one had failed there ([`RADIATION_BELT.md`](RADIATION_BELT.md)).

## Method

- **Science** (`scripts/experiments/low_limit_belt.py`): the replay of [`RESTART_TIMES.md`](RESTART_TIMES.md) on the 49 storms, with a payload also off whenever the belt map reaches its limit within 120 s, in every arm and in the quiet week. With a warm-up it stays off for that long after each belt crossing. The map is an upper value, so 0.3 of it is run too.
- **Safety:** the six polar satellites, the margin, the guard and the map of the two earlier checks, unchanged.
- **Check before any result was read:** without the belt the replay repeats the rows of `RESTART_TIMES.md`, and at 50 pfu the satellites repeat the rows of the three recorded files, on every storm.
- **Marks, set before the runs:**
  - **W:** with the belt closed for both, the 95 % interval of the gain lies above 0 at both strengths, at 0 and at 15 min.
  - **A:** near the belt, of the time measured at or above each limit, at most 1 % lies where work is allowed, and at most 5 % on any storm with 1 h of it. Every count is taken as radiation, electrons too.
  - **E:** the same two shares everywhere else, without the counts that only electrons can explain (as in DL-180).
  - **C:** in ten full simulations no observation lies over the belt's limit, the closed time is the replay's, and the science is at most 0.02 below the best assignment.

## Result: science

Science kept, mean of the 49 storms, as a share of a quiet week without the belt:

| Belt | Warm-up | Quiet week | Baseline | Per pass | Gain [95 % interval] |
|---|---|---|---|---|---|
| None | none | 1.000 | 0.683 | 0.817 | +0.133 [+0.112, +0.154] |
| | 5 min | 1.000 | 0.683 | 0.809 | +0.127 [+0.107, +0.146] |
| | 15 min | 1.000 | 0.680 | 0.749 | +0.069 [+0.058, +0.079] |
| **As mapped** (upper value) | none | 0.951 | 0.650 | 0.767 | **+0.118 [+0.099, +0.136]** |
| | 5 min | 0.917 | 0.626 | 0.733 | +0.107 [+0.090, +0.124] |
| | 15 min | 0.888 | 0.605 | 0.654 | **+0.050 [+0.042, +0.058]** |
| 0.3 of the map | none | 0.951 | 0.650 | 0.767 | +0.118 [+0.099, +0.136] |
| | 5 min | 0.928 | 0.634 | 0.741 | +0.108 [+0.091, +0.125] |
| | 15 min | 0.900 | 0.612 | 0.662 | +0.050 [+0.042, +0.058] |

1. **Mark W is met.** Per pass keeps more on every one of the 49 storms, at both strengths and every warm-up, and each mean gain is above the 0.02 that DL-202 calls worth having.
2. **The belt costs science in quiet weeks too:** 5 % with an instant restart, 8 % with 5 min and 11 % with 15 min, whatever the protection. Payloads pass it several times a day and must restart each time.
3. **Without a warm-up both strengths cost the same,** because one of the 16 targets lies inside the closed zone at either, and it is all that is lost.
4. **Mark C is met.** The largest shortfall in ten simulations is 0.0053. No observation lies over the belt's limit, and nothing was observed twice.
5. **In the model, no spacecraft has more unprotected hazard per pass than with the baseline.** The model has storm protons and the mapped belt only. The next section shows what it lacks.

## Result: safety near the belt

| Limit | Measured | Where work is allowed | Share (mark: 1 %) | Worst storm (mark: 5 %) | Mark A | *Without electron counts: share, worst storm* |
|---|---|---|---|---|---|---|
| 10 pfu | 2 254 h | 83 968 s | 1.04 % | 10.5 % | **fails** | 0.42 %, 7.8 % |
| 20 pfu | 1 989 h | 66 128 s | 0.92 % | 11.8 % | **fails** | 0.36 %, 6.9 % |
| 40 pfu | 1 716 h | 50 512 s | 0.82 % | 10.2 % | **fails** | 0.36 %, 5.3 % |

**The three storms above 5 % are those that failed at 50 pfu:** October – November 2003, September 2004 and January 2005. They hold 65 – 72 % of the time in question. No other storm is above 3.2 %.

**The conventional shutdown meets this radiation too.** It is off only while the alarm holds and on again after it. While the simulator ran, it would have worked through this much of the danger measured near the belt:

| Limit | Conventional | Per pass | Per pass adds |
|---|---|---|---|
| 10 pfu | 1.96 % | 2.56 % | 30 % |
| 20 pfu | 1.75 % | 2.24 % | 28 % |
| 40 pfu | 1.45 % | 1.83 % | 27 % |

So the gap is mostly one of the belt map, not of the per-pass rule, but **per pass does add exposure.** About three quarters of what it adds falls on the three storms.

### What it is *(added after the result)*

`scripts/experiments/belt_leftover.py` splits the time in question on those three storms. They were chosen because they failed, so this describes them and tests nothing. On the shells 2 ≤ L < 3.2, at or above 10 pfu, where work is allowed:

| Storm window | At the belt's longitudes | At all others | Of the first, not electrons by DL-180's filter |
|---|---|---|---|
| 31 Oct 2003 | 17 824 s | 144 s | 0 s |
| 11 Sep 2004 | 12 352 s | 112 s | 448 s |
| 14 Jan 2005 | 18 288 s | 224 s | 14 048 s |

- **It is trapped, not a leak of storm protons.** Those would reach a shell at every longitude. The satellites spent more time at the other longitudes than at the belt's.
- **It is not all from the storm at hand.** In September 2004 and January 2005 it was measured on the first day of the window, more than a day before the storm's protons reached 10 pfu. The map, made from quiet days of 2000 – 2005, does not have it.
- **Electrons do not explain January 2005.** In the other two storms the detector's higher channel saw less than 10 % of the lower one's signal in nearly all of these counts, as electrons of a few MeV give. In January 2005 most lie at 10 – 20 %. That may be a harder electron spectrum or trapped protons; these data do not decide it. DL-209 named trapped electrons as the reason beforehand, and for this storm that is not shown.

## Result: safety everywhere else

| Limit | Measured | Where work is allowed | Share | Worst storm | Mark E | *With electron counts: share, worst storm* |
|---|---|---|---|---|---|---|
| 10 pfu | 2 150 h | 704 s | 0.009 % | 0.09 % | met | 0.019 %, 0.32 % |
| 20 pfu | 1 673 h | 352 s | 0.006 % | 0.04 % | met | 0.009 %, 0.06 % |
| 40 pfu | 1 273 h | 224 s | 0.005 % | 0.03 % | met | 0.005 %, 0.03 % |

**Away from the South Atlantic the model of the danger zone holds down to 10 pfu,** with the margin and the guard as they were, and with every count taken as radiation as well. *(Added 2026-12-30:)* this counts protons above 16 MeV. Measured at 10 MeV, the looser standard holds down to 10 pfu, but the strict one of 0.05 % does not ([`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md), DL-241).

**Expected beforehand:** W, E and C met, with gains near 0.12 and 0.05, and A failing at least at 10 and 20 pfu. All hold. **Not expected:** that January 2005 fails without the electron counts too.

## What follows

- **The gain stands, with less of it:** +0.118 instead of +0.133, and with a restart of 15 min +0.050 instead of +0.069.
- **The rule is not shown to be safe near the South Atlantic at these limits.** A real system would need a wider closed zone there, or a live reading of the belt, whatever its storm protection.
- **No repair is proposed here.** One tuned on these storms would prove nothing. It would have to be designed without them and tested on others. *(Added 2026-12-28:)* [`WIDER_ZONE.md`](WIDER_ZONE.md) sizes one on the other large storms and tests it on 58 smaller ones, where it holds (DL-212).

## Limits

- **Heights.** The satellites flew at 807 – 870 km, the formation at 525 km. How much of the trapped radiation in question reaches 525 km is not measured here. *(Added 2026-12-30, DL-249:)* SAMPEX measured it at 450 to 690 km: there too the belt map alone leaves 7 to 17 % of the danger near the South Atlantic open at limits of 10 to 40 pfu, and the wider zone closes it ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)).
- **The upper value of the flux is used** near the belt, and flux is not dose.
- **44 of the 49 storms** have satellite files.
- **One target of 16 lies in the belt.** Another set of targets would give another cost.
- The science is that of the best assignment, checked by ten full simulations on five storms without a warm-up. One orbit, one seed, synthetic spacecraft and tasks.

## Reproduce

    uv run python scripts/experiments/low_limit_belt.py --out <dir>          # about 80 min, 1 worker
    uv run python scripts/experiments/low_limit_belt.py --out <dir> --full   # about 90 min, 1 worker
    uv run python scripts/experiments/belt_leftover.py --out <dir>           # about 2 min

Files: [`low_limit_belt.csv`](low_limit_belt.csv), [`low_limit_belt_polar.csv`](low_limit_belt_polar.csv), [`low_limit_belt_meta.json`](low_limit_belt_meta.json) (replay and satellites), [`low_limit_belt_full.csv`](low_limit_belt_full.csv), [`low_limit_belt_full_meta.json`](low_limit_belt_full_meta.json) (simulations), [`belt_leftover.json`](belt_leftover.json) (the three storms). `tests/unit/test_low_limit_belt.py` decides the marks again from the tables.
