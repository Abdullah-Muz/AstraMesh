# Do the rule and the closed zone hold near the simulated height?

> **Status:** recorded 2026-12-30 from clean commit `b498ced` (`git_dirty: false`), the validation from `648a740`, the first validation from `0bf94e0`, the look afterwards from `99beca2` and `15ba671`. Design and marks DL-248, outcome DL-249. **The strict mark failed: at limits of 10 and 200 pfu, by one of the two readings, 0.058 % and 0.055 % of the danger outside the South Atlantic lies where work is allowed; 0.05 % was the limit. All other marks are met.** Near the South Atlantic the wider zone leaves at most 0.01 % of the danger open, the belt map alone 7 to 17 %. Elsewhere the per-pass rule leaves at most 0.06 % open, where 1 % was allowed.
>
> **The strongest hours are outside these marks.** For 287 hours GOES read 1000 pfu or more. The scale of the instrument could not be tested at that level, because no other event reached it, so DL-248 lets this time count for nothing. What it shows is [below](#the-hours-above-1000-pfu), without a verdict: 27 to 33 more seconds open, 12 of them real storm protons.
>
> **The guard here is 126 s, not 120 s** *(added 2026-12-30, DL-250)*. The check counts whole samples of 6 s and takes one more than fit, which makes the rule look slightly safer. Repeated with 120 s: 0.0582 % is open at 10 pfu by reading G instead of 0.0575 %, everything else is the same within 0.0001 %, and no mark changes.

## Question

Every check of the per-pass rule against real satellites was made at about 840 km ([`POLAR_CHECK.md`](POLAR_CHECK.md), [`WIDER_ZONE.md`](WIDER_ZONE.md), [`RECENT_STORMS.md`](RECENT_STORMS.md), [`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md)). The simulated formation flies at 525 km. Do the rule and the wider zone also leave little danger open there?

## Method

The satellite SAMPEX flew at 450 to 690 km on a near-polar orbit. Its telescope PET counted protons of 19 to 500 MeV every 6 s. The test uses 26 storms of 1997 to 2003 and 68 quiet days (DS-25). They served in [`HEAVY_IONS.md`](HEAVY_IONS.md) before, but nobody had looked at them near the South Atlantic.

- **Scale.** PET reads lower than GOES, whose scale the limits have. All its counts are multiplied by 1.40.
- **Three readings.** N counts protons above 19 MeV. S carries N down to 10 MeV by the slope between PET's bands. G multiplies N by the ratio of protons above 10 to those above 19 MeV at GOES. **A mark is met only if both of its readings meet it.**
- **B, near the South Atlantic,** with N and S, on storm and quiet days: the map of the belt and the wider zone are closed. Only samples across the field count, where trapped protons are most.
- **A, elsewhere,** with S and G, in storms: the rule as it stands, 5° of margin and 120 s of guard.
- **Gaps.** A quarter of the time has no reading. In each cell of place the measured share stands for all the time there.

**The first validation failed.** With a factor of 1.85, taken from two weak events, S read 1.5 to 1.6 times GOES over the polar caps. The factor was changed to 1.40, before anything near the belt or in open time had been read, and tested on 44 other days: S 1.26 and 1.00 of GOES at 10 to 100 and at 100 to 1000 pfu, G 1.02 and 0.79. The caps of the 26 storms set the factor, so there the scale is not independent. The heights in the tables of the script were cut from 400 – 750 to 450 – 700 km before the scoring.

## Result

| Mark | Limit | N: danger | open with the zone | worst storm or year | S: danger | open with the zone | worst | the map alone leaves (N / S) |
|---|---|---|---|---|---|---|---|---|
| **B** | 10 pfu | 215 h | 52 s, 0.007 % | 0.11 % | 237 h | 52 s, 0.006 % | 0.09 % | 6.9 % / 12.4 % |
| **B** | 20 pfu | 186 h | 52 s, 0.008 % | 0.12 % | 202 h | 52 s, 0.007 % | 0.11 % | 9.5 % / 14.2 % |
| **B** | 40 pfu | 156 h | 52 s, 0.009 % | 0.15 % | 167 h | 52 s, 0.009 % | 0.13 % | 13.2 % / 16.8 % |

| Mark | Limit | S: danger | open | worst storm | G: danger | open | worst storm | strict |
|---|---|---|---|---|---|---|---|---|
| **A** | 10 pfu | 553 h | 131 s, 0.007 % | 0.03 % | 532 h | 1102 s, 0.058 % | 0.63 % | **failed** with G |
| **A** | 20 pfu | 391 h | 123 s, 0.009 % | 0.04 % | 362 h | 171 s, 0.013 % | 0.07 % | met |
| **A** | 50 pfu | 223 h | 123 s, 0.015 % | 0.08 % | 206 h | 123 s, 0.017 % | 0.09 % | met |
| **A** | 100 pfu | 139 h | 110 s, 0.022 % | 0.14 % | 122 h | 123 s, 0.028 % | 0.34 % | met |
| **A** | 200 pfu | 72 h | 52 s, 0.020 % | 0.20 % | 62 h | 123 s, 0.055 % | 0.54 % | **failed** with G |

- **B1, near the South Atlantic: met.** At most 1 % in all and 5 % in any storm or quiet year were allowed.
- **B2, gain over the map: met.** The zone leaves less than a hundredth of what the map alone leaves; a tenth was allowed.
- **A, elsewhere: met.** At most 1 % and 5 % were allowed.
- **A strict: failed.** At most 0.05 % and 1 % were allowed. By S it is met at all limits, by G not at 10 and 200 pfu.

**Expected wrongly:** that the strict mark would be met, or at worst undecided at 10 pfu.

## The hours above 1000 pfu

*Without a verdict, as DL-248 fixed.* At GOES the flux was at or above 1000 pfu for 287 h of the time with SAMPEX data; in 157 h of that the per-pass rule allows work. Elsewhere these hours hold 86 h of danger at a limit of 10 pfu and 60 h at 200 pfu; near the belt 16 to 17 h at 10 pfu.

- **Near the belt the zone leaves nothing more open.**
- **Elsewhere 27 s (S) or 33 s (G) more lie open,** three or four readings. With them the shares are 0.007 % and 0.051 % at 10 pfu.
- **Two of these readings are storm protons.** On 14 July 2000 at 20:19:51 UTC, with 6 800 pfu at GOES, SAMPEX read 14 and 23 pfu at 61° N, 13° nearer the equator than the edge of the model. They are protons above 70 MeV, which reach lower latitudes than those of 10 MeV for which the edge is drawn. The next readings rise to several hundred pfu inside the closed part.
- **Why this is no pass:** in this time the scale is set on the same caps, where S is 1.16 times GOES and 78 % of the passes lie within a factor of 2. No independent event tests it.

## Looked at afterwards, without a mark

1. **The open readings near the belt are probably not radiation.** There are four, in 2000 to 2002, with 207 to 874 pfu. In each a single wide band counted, right after a missing reading, and the readings that follow are zero. One count in a very short live time looks like that. This is inferred from the pattern; the instrument's documentation was not found to say so. The same is true of eight of the nine open readings of S elsewhere; the ninth is one count in a low band, carried down to 10 MeV by the steepest slope. They count in the marks all the same.
2. **The strict mark fails on single protons.** At 10 pfu, G has 134 open readings. In 71 of them N is below 1 pfu, which is one proton in 6 s, multiplied by a ratio of 10 or more. An instrument that small cannot show 0.05 % at this limit. At 200 pfu the failure comes from eight readings, the lone ones above.
3. **What the map alone would leave** at 10 pfu is 15 h of 216 (N) or 29 h of 236 (S). It lies between 44° and 20° S and 81° W and 28° E, at the edge of the belt on shells of L = 1.15 to 2.2, on quiet days as in storms. Half of these readings are below 18 pfu.
4. **By height.** Neither the zone nor the rule gets worse lower down; the map does.

| Height | near the belt, 10 pfu: map alone (N / S) | with the zone (N / S) | elsewhere, 10 pfu (S / G) |
|---|---|---|---|
| 450 to 525 km | 9.5 % / 15.6 % | 0 s / 0 s | 0.006 % / 0.060 % |
| 525 to 600 km | 5.9 % / 12.3 % | 39 s / 39 s | 0.006 % / 0.076 % |
| 600 to 690 km | 5.6 % / 9.8 % | 12 s / 12 s | 0.006 % / 0.028 % |

5. **The belt at 525 km beside 840 km** cannot be narrowed much. [`PROTON_UPSETS.md`](PROTON_UPSETS.md) uses a ratio of 0.10 (the map) to 0.31 (a published growth with height). If PET's reading over the map keeps its trend up to 840 km, which nobody measured, the ratio is

| Way | Ratio 525 km / 840 km | 95 % |
|---|---|---|
| all days and heights together | 0.09 | 0.06 to 0.13 |
| heights compared within single days | 0.16 | 0.09 to 0.29 |
| mean over a near-polar orbit, 525 against 625 km | 0.16 | not computed |

   So the measurements favour the lower half of 0.10 to 0.31, but the upper end is not excluded. Between 525 and 625 km PET alone grows by a factor of 2.1, the map by 2.5.

## What it means for a user

Near 525 km the per-pass rule and the wider zone leave as little measured danger open as at 840 km. The belt map alone is not enough near the South Atlantic. The strict mark is not shown at this height for limits of 10 and 200 pfu. No option and no default changes.

## Limits

- **One telescope that looks one way.** Near the belt only samples 60 to 120° from the field count.
- **Above 10 MeV is carried down from 19 MeV.** The two readings S and G do it in different ways, but nobody measured 10 to 19 MeV here. More protons below 19 MeV than both assume would not be seen.
- **The zone and the belt follow the same field.** That a trapped particle lies inside the zone is nearly a law of physics. B tests mostly whether something else is there.
- **A gap next to a danger zone cannot be seen.** Of the open time beside the edge 61 % is measured near the belt and 86 % elsewhere; 50 % was required.
- **The zone as coded ends at 120° W** ([`WIDER_ZONE.md`](WIDER_ZONE.md)); nothing further west is tested as belt.
- **1997 to 2003, 450 to 690 km,** and protons only. Heavy ions are the subject of [`HEAVY_IONS.md`](HEAVY_IONS.md).

## Counted twice

Separate code counted the marks again from the table and reached the same verdicts. A second implementation was written from the text of DL-248: the reading of the files, the field, the field lines, the zone, the edge, the guard and the weights. It shares the field coefficients, the belt map and the list of days with the first. On the quiet days of 2003 and the storms of September 2002 and April 2001 it gives the same open time with the zone and elsewhere in every row, to the second. The measured danger differs by at most 0.2 %, and what the map alone leaves by at most 6 s. The first two were chosen because they are short, before the result was known, and April 2001 afterwards, because its share near the belt is the largest.

## Reproduce

    P="uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy --with pydantic --with pyyaml python"
    D="--pet <dir> --orbit <dir>"
    export PYTHONPATH=src
    $P scripts/experiments/low_height_check.py --fetch $D
    $P scripts/experiments/low_height_check.py $D --out <dir> --validate
    $P scripts/experiments/low_height_check.py $D --out <dir> --test --workers 4     # 13 min
    $P scripts/experiments/low_height_after.py $D --out <dir>                        # 18 min
    $P scripts/experiments/low_height_after.py $D --out <dir> --again                # seconds

Files: [`low_height_check.csv`](low_height_check.csv) (danger and open time by storm, reading, limit and zone, without and with the hours above 1000 pfu), [`low_height_validation.csv`](low_height_validation.csv) and the failed [`low_height_validation_first.csv`](low_height_validation_first.csv) (each cap pass), and from the look afterwards [`low_height_open.csv`](low_height_open.csv) (each open sample at 10 pfu, and those that the map alone would leave), [`low_height_height.csv`](low_height_height.csv) and [`low_height_belt.csv`](low_height_belt.csv), with [`low_height_after_meta.json`](low_height_after_meta.json) and [`low_height_again_meta.json`](low_height_again_meta.json). The other tables have their own `_meta.json`.
