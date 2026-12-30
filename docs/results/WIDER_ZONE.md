# A wider closed zone over the South Atlantic

> **Status:** recorded 2026-12-28 from clean commit `ed3d08e` (`git_dirty: false`). Design and marks DL-211, outcome DL-212. **All four marks are met. On 58 storms that had no part in its design, a zone drawn from the magnetic field leaves 48 s of the danger measured near the belt open at 10 pfu, where the belt map alone leaves 46 896 s. Closed only during an alarm, it takes 0.003 of the gain of per-pass protection and costs nothing in quiet weeks.** Fifteen full simulations on five storms agree (DL-215, DL-216, commit `37c13a2`). Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).
>
> **The guard here is 128 s, not 120 s** *(added 2026-12-30, DL-250)*. The check counts whole samples of 16 s and takes one more than fit, which makes the rule look slightly safer. Repeated with 112 s: the zone leaves at most 96 s of 3 030 h open instead of 48 s, and what the satellites say about the zone stays the same.

## Question

[`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) found trapped radiation just outside the belt map's closed zone, on three storms more than the marks allow (DL-210), and per-pass protection added exposure there. It proposed no repair, because one tuned on those storms would prove nothing. Is there a zone with a reason of its own that holds on other storms, and what does it cost?

## Method

- **The zone.** A particle stays trapped while it drifts around the Earth only if it turns back above the atmosphere at every longitude. So it is not seen where the field is stronger than the weakest field of its shell at 100 km. The zone is every place with L ≤ 3.0 and a field no stronger than that, next to the belt map and widened by the same 120 s. It uses the field model alone, no particle counts.
- **How its size was chosen.** The idea came from the three failed storms. The size was fixed on the other 41 large storms with satellite files, as the smallest of 16 candidates that leaves nothing open there.
- **Test storms.** The storms of 1998 – 2014 that peak from 10 to below 100 pfu (DL-207): 58 of 62 have satellite files. Files that earlier work had read are left out. None was read before the marks were published.
- **Two uses.** `always`: closed for every kind of protection, like the map. `alarm`: closed only while the conventional shutdown is off, so it holds back only what per pass adds.
- **Check before any result was read:** with the map alone, the science and the three failed storms repeat the rows of `LOW_LIMIT_BELT.md`.
- **Marks, set before the runs:**
  - **S:** near the belt, at 10, 20 and 40 pfu, at most 1 % of the measured danger lies where work is allowed, at most 5 % on any storm with 1 h of it, and at most a tenth of what the map alone leaves. Every count is taken as radiation.
  - **D:** with `alarm`, per pass adds at most a tenth of the exposure that it adds with the map alone.
  - **G:** with `always`, the 95 % interval of the gain of per pass on the 49 large storms lies above 0, without a warm-up and with 15 min.
  - **H:** the same with `alarm`, over the baseline with the map alone.

## Result: safety on the test storms

| Limit | Danger measured near the belt | Open with the map | Open with the zone | Worst storm, map | Worst storm, zone |
|---|---|---|---|---|---|
| 10 pfu | 3 030 h | 46 896 s | **48 s** | 6.6 % | 0.04 % |
| 20 pfu | 2 694 h | 35 728 s | **32 s** | 6.0 % | 0.05 % |
| 40 pfu | 2 355 h | 33 952 s | **32 s** | 4.6 % | 0.05 % |

1. **Mark S is met** at every limit. Without the counts that only electrons can explain, nothing is left open.
2. **The map alone fails here too,** at 10 and 20 pfu, on the storm of 17 September 2004. DL-211 had expected it to pass on these smaller storms.
3. **No few storms carry this** *(added after the result)*. That storm came six days after one of the three that failed. Without the seven test storms within 180 days of those three, the map leaves 24 384 s open at 10 pfu and the zone 32 s.

Exposure of each kind of protection while the simulator ran, in seconds of measured danger near the belt:

| Limit | Conventional, map | Per pass, map | Per pass adds | Per pass, `alarm` | Adds | Per pass, `always` |
|---|---|---|---|---|---|---|
| 10 pfu | 144 864 | 151 984 | 7 120 | 144 864 | **0** | 32 176 |
| 20 pfu | 87 584 | 91 072 | 3 488 | 87 584 | **0** | 16 896 |
| 40 pfu | 62 960 | 64 688 | 1 728 | 62 960 | **0** | 8 864 |

4. **Mark D is met.** With `alarm`, per pass meets no more of this radiation than the conventional shutdown does.
5. **`alarm` does not make either of them safe there.** The conventional shutdown works through 40 h of danger near the belt at 10 pfu, and `alarm` leaves that as it is. Only `always` removes most of it.

**The three storms that failed,** which gave the idea and so test nothing: 54 288 s open with the map at 10 pfu, 208 s with the zone. With `alarm`, per pass adds 176 s instead of 35 792 s.

## Result: science

Science kept, mean of the 49 large storms, as a share of a quiet week without the belt:

| Zone | Warm-up | Quiet week | Baseline | Per pass | Gain [95 % interval] |
|---|---|---|---|---|---|
| Map alone (DL-210) | none | 0.951 | 0.650 | 0.767 | +0.118 [+0.099, +0.136] |
| | 15 min | 0.888 | 0.605 | 0.654 | +0.050 [+0.042, +0.058] |
| **`alarm`** | none | 0.951 | 0.650 | 0.764 | **+0.114 [+0.096, +0.133]** |
| | 15 min | 0.888 | 0.605 | 0.654 | **+0.050 [+0.042, +0.058]** |
| **`always`** | none | 0.890 | 0.608 | 0.722 | **+0.114 [+0.096, +0.133]** |
| | 15 min | 0.816 | 0.554 | 0.604 | **+0.050 [+0.042, +0.058]** |

6. **Marks G and H are met,** and per pass keeps more on all 49 storms. They are one finding, not two: outside an alarm both kinds of protection work alike, so the zone takes the same from both, and the two gains are equal on every storm.
7. **`always` is dear.** It costs 0.060 of the science of a quiet week, 0.072 with a 15-minute restart. Carried through a year that is about 22 quiet days. Per pass saves about 5 in an active year ([`SMALL_STORMS.md`](SMALL_STORMS.md), without the belt).

**Expected beforehand:** S, G and H met, D perhaps undecided, gains near 0.10 and 0.04 with `always`. D was decided, because the map adds more than 600 s at every limit, and the gains are a little larger.

## Result: full simulations *(DL-215, DL-216)*

The simulator now has the zone as an option, `environment.radiation_belt.wider_zone`, off by default. Four spacecraft planned with it on the five storms of the earlier full runs, with limits of 20 / 20 / 10 / 40 pfu and no warm-up. A run with the map alone first repeated its recorded hash and science. The marks were set before the runs:

| Mark | Needed | Found | |
|---|---|---|---|
| Z | nothing observed in what is closed | 0 s in 15 runs | met |
| T | closed time as in the replay | the same in 15 runs | met |
| B | at most 0.02 below the best assignment | at most 0.0027 | met |
| P | per pass above its baseline on each storm, both uses | by 0.079 to 0.199 | met |

Science kept, as a share of a quiet week without the belt:

| Week from | Baseline, map | Per pass, map | Per pass, `alarm` | Baseline, `always` | Per pass, `always` | Gain, either use |
|---|---|---|---|---|---|---|
| 4 Nov 1997 | 0.671 | 0.781 | 0.775 | 0.628 | 0.733 | +0.105 |
| 14 Aug 2001 | 0.752 | 0.837 | 0.831 | 0.702 | 0.781 | +0.079 |
| 24 Oct 2003 | 0.480 | 0.658 | 0.655 | 0.454 | 0.629 | +0.175 |
| 21 Jan 2012 | 0.415 | 0.614 | 0.614 | 0.388 | 0.588 | +0.199 |
| 3 Sep 2017 | 0.539 | 0.699 | 0.696 | 0.502 | 0.659 | +0.157 |

8. **The spacecraft reach what the replay promised.** They are not told of the `alarm` zone and may plan tasks over it. The gap was expected to grow for that reason and did not.
9. **`alarm` costs 0.003 on average** on these storms against per pass with the map alone, as in the replay, and at most 0.005.
10. **The two gains are equal on every storm,** as finding 6 says.
11. **Mark Z shows that the option works, not that the zone is safe.** The rule itself forbids work there. Only the satellites test the safety.

## What follows

- **Per pass need not add exposure near the South Atlantic.** With `alarm` it added none on the test storms and kept its gain. This answers the failed marks of DL-191 and DL-210 for the exposure that per pass adds.
- **Whether to close the zone always is another question,** about the belt and not about storms. An instrument that must not meet trapped radiation at these limits needs it under any storm protection, at the price above.
- **The defaults stay as they are.** The zone is an option of the simulator, off by default.

## How the zone was chosen

Seconds left open on the 41 development storms at 10 / 20 / 40 pfu, by outer shell, without a margin on the field:

| Zone next to the map | Left open | Time near the belt left for work, 10 pfu |
|---|---|---|
| none (map alone) | 29 680 / 18 720 / 16 640 | 2 338 h |
| L ≤ 2.0 | 15 184 / 6 352 / 3 472 | 1 327 h |
| L ≤ 2.5 | 3 520 / 1 232 / 400 | 1 072 h |
| **L ≤ 3.0** | **0 / 0 / 0** | 1 036 h |
| L ≤ 3.2 | 0 / 0 / 0 | 1 027 h |

The table is made by the published script with `--candidates`. It shows how the zone was chosen and is no test of it.

## Limits

- **Heights.** The satellites flew at 807 – 870 km, the formation at 525 km. The zone is drawn for each height from the field, but it is tested only at the first. *(Added 2026-12-30, DL-249:)* it is now tested near the second. Against SAMPEX at 450 to 690 km the zone holds for protons above 19 MeV and carried down to 10 MeV: it leaves 52 s of 215 to 237 h of measured danger open at 10 pfu, the map alone 15 to 29 h ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)). Time with 1000 pfu or more at GOES is outside that mark.
- **Smaller storms.** The test storms peak below 100 pfu. On larger ones the zone was seen only on storms that helped to choose it.
- **The zone is nearly bound to hold for trapped particles,** because they cannot be elsewhere for long. The test shows that little else is there.
- **Older storms.** *(Added 2026-12-30, DL-252:)* on the 14 storms since July 2023 the gain with `alarm` is +0.081, and +0.036 with 15 min ([`RECENT_BELT.md`](RECENT_BELT.md)). Its safety was measured on them too (DL-254): the zone leaves 80 s of 772 h open at 10 pfu, the map alone 58 704 s ([`RECENT_ZONE.md`](RECENT_ZONE.md)).
- **Mostly replay.** The science of the 49 storms is that of the best assignment. Full simulations cover five of them, without a warm-up; the cost in quiet weeks comes from the replay alone. One of 16 targets lies in the map's zone; another set would give another cost.
- **The zone as coded ends at 120° W** *(added 2026-12-30, DL-241)*, where the box of the belt map ends. By its own definition it goes on. At 840 km satellites measured belt protons there, above the lowest limits when counted at 10 MeV (759 of 2 929 open samples near the equator lie outside the coded zone, 16 outside the defined one, [`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md)). Nothing here is changed.
- Flux is not dose. *(Added 2026-12-29:)* counted in protons above 16, 35 and 70 MeV, per pass adds none near the belt with this zone closed during alarms ([`POWERED_DOSE.md`](POWERED_DOSE.md), DL-227). One orbit, one seed, synthetic spacecraft and tasks.

## Reproduce

    uv run python scripts/experiments/wider_zone.py --fetch                    # 3.5 GB from NOAA
    uv run python scripts/experiments/wider_zone.py --out <dir>                # about 2 h, 1 worker
    uv run python scripts/experiments/wider_zone.py --out <dir> --candidates   # about 30 min
    uv run python scripts/experiments/wider_zone_full.py --out <dir>           # about 2.5 h or more, 1 worker

Files: [`wider_zone.csv`](wider_zone.csv) (science), [`wider_zone_polar.csv`](wider_zone_polar.csv) (satellites), [`wider_zone_meta.json`](wider_zone_meta.json) (marks), [`wider_zone_candidates.csv`](wider_zone_candidates.csv), [`wider_zone_candidates_meta.json`](wider_zone_candidates_meta.json) (choice), [`wider_zone_full.csv`](wider_zone_full.csv), [`wider_zone_full_meta.json`](wider_zone_full_meta.json) (simulations). `tests/unit/test_wider_zone.py` and `tests/unit/test_wider_zone_full.py` decide the marks again from the tables.
