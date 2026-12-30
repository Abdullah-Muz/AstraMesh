# Is the wider closed zone safe on the storms since 2023?

> **Status:** recorded 2026-12-30 from clean commits `142250e` (test) and `32ebe29` (closer look; `git_dirty: false`). Design and marks DL-253, outcome DL-254. **All three marks are met, the strict one too. Near the South Atlantic the wider zone leaves 80 s of 772 h of measured danger open at 10 pfu on the 14 storms since July 2023, 16 s at 20 pfu and none at 40. The belt map alone leaves 58 704 s, and 11.9 % on the storm of June 2024.** By this project's rule, every count that the map leaves open looks like electrons and not protons. They lie where other instruments saw new electron belts after the storm of May 2024. Owner review pending.

## Question

[`RECENT_BELT.md`](RECENT_BELT.md) gives the gain of per-pass protection on these storms with a wider closed zone over the South Atlantic. Does that zone keep the danger out on them? [`WIDER_ZONE.md`](WIDER_ZONE.md) had tested it on smaller storms up to 2014, and [`RECENT_STORMS.md`](RECENT_STORMS.md) had left this region out.

## Method

- **The test of [`WIDER_ZONE.md`](WIDER_ZONE.md), unchanged:** zone, belt map, margin and guard as they were. Every count above 16 MeV is taken as radiation, electrons too.
- **Satellites:** MetOp-01, MetOp-03, NOAA-18 and NOAA-19, from the pinned 2-s files of [`RECENT_STORMS.md`](RECENT_STORMS.md), without the stretches in which one MetOp's file holds the other's counts.
- **Left out, set beforehand:** NOAA-15, by an earlier comparison of detectors, and NOAA-18 on the storm of 30 May 2025, in its last days. Both are given below.
- **Checked first:** the storms of May 2013 and January 2014 exist in the older text files too. The danger near the belt agrees within 0.4 %, and with the zone nothing is open in either form.
- **Marks, set before any recent file was read in this region:**
  - **S:** at 10, 20 and 40 pfu at most 1 % of the measured danger is open, at most 5 % on any storm with an hour of it, and at most a tenth of what the map alone leaves.
  - **T:** the stricter shares, 0.05 % and 1 %.
  - **D:** with the zone closed during alarms, per pass adds at most a tenth of the exposure over the conventional shutdown that it adds with the map alone.

## Result

| Limit | Danger measured near the belt | Open with the map | Open with the zone | Worst storm, map | Worst storm, zone |
|---|---|---|---|---|---|
| 10 pfu | 772 h | 58 704 s (2.1 %) | **80 s** (0.003 %) | 11.9 % | 0.03 % |
| 20 pfu | 684 h | 42 672 s (1.7 %) | **16 s** (0.001 %) | 11.0 % | 0.007 % |
| 40 pfu | 591 h | 28 848 s (1.4 %) | **0 s** | 9.5 % | 0 % |

Exposure while the simulator ran, in seconds of measured danger near the belt:

| Limit | Conventional, map | Per pass, map | Adds | Per pass, zone in alarms | Adds | Per pass, zone always |
|---|---|---|---|---|---|---|
| 10 pfu | 63 696 | 92 480 | 28 784 | 63 760 | **64** | 3 440 |
| 20 pfu | 54 016 | 70 096 | 16 080 | 54 016 | **0** | 1 632 |
| 40 pfu | 39 392 | 47 008 | 7 616 | 39 392 | **0** | 592 |

1. **Marks S, T and D are met.**
2. **The map alone would have failed,** at every limit. Per-pass protection needs the wider zone in the present solar cycle, more than it did on the older test storms.
3. **The zone does not make the conventional shutdown safe there.** Outside alarms it works through 17.7 h of this danger at 10 pfu, and so does per pass. Closing the zone always removes most of it, at the price given in [`RECENT_BELT.md`](RECENT_BELT.md).

**Left out beforehand:** NOAA-15 has 48 s of 169 h open with the zone at 10 pfu, 14 608 s with the map. NOAA-18 in its last days has 160 s of 8.9 h (0.5 %) open with the zone. With everything counted, 288 s of 950 h are open (0.008 %), and the worst storm has 0.07 %.

**Expected beforehand:** all three met, with the part on a tenth perhaps undecided at 40 pfu. It was decided everywhere, because the map leaves far more than expected.

**Recount:** the shares, the worst storms and the exposure, summed again from the table without the study's code, are the same.

## What the map misses

*Looked at after the result.* Danger open with the map alone, 10 pfu:

| First day | Danger near the belt | Open with the map | | Shells L | Highest count, as pfu |
|---|---|---|---|---|---|
| five storms, July 2023 to March 2024 | 297 h | 0 s | 0 % | – | – |
| 8 May 2024 | 63 h | 5 568 s | 2.5 % | 2.2 – 3.0 | 246 |
| 6 Jun 2024 | 74 h | 31 648 s | **11.9 %** | 2.2 – 3.4 | 217 |
| 7 Oct 2024 | 56 h | 1 072 s | 0.5 % | 2.6 – 3.2 | 35 |
| 25 Oct 2024 | 67 h | 15 328 s | **6.4 %** | 2.6 – 3.4 | 113 |
| 19 Nov 2024 | 56 h | 3 488 s | 1.7 % | 2.6 – 3.2 | 19 |
| 30 Mar 2025 | 55 h | 0 s | 0 % | – | – |
| 30 May 2025 | 44 h | 288 s | 0.2 % | 2.8 – 3.2 | 31 |
| 9 Nov 2025 | 29 h | 0 s | 0 % | – | – |
| 17 Jan 2026 | 31 h | 1 312 s | 1.2 % | 2.4 – 3.0 | 246 |

(One further sample of 16 s on 6 June 2024 lies at L = 1.2 to 1.4.)

- **It begins with May 2024.** Before the great magnetic storm of 10 May the map leaves nothing open. The two worst cases are the next storms after that one and after the one of 10 October 2024.
- **They look like electrons.** In every open sample the channel above 35 MeV has less than a tenth of the counts above background of the one above 16 MeV. This project takes such counts for electrons that disturb the detector. **Without them neither the map nor the zone leaves anything open.** The detector cannot prove it: slow protons just above 16 MeV would look alike.
- **Others saw new belts there.** After May 2024 the CubeSat CIRBE measured a new belt of electrons and one of protons (Li et al.). The detector CALET on the space station saw electrons of several MeV down to L = 2.2 for several months. That these are the counts seen here is likely, from place and time, but not shown.
- **The zone closes nearly all of it** because it is drawn from where the field can hold particles, not from what was measured in 2000 to 2005.

## What this means for a user

- **Per-pass protection should use the wider zone, not the belt map alone.** A map of measured flux grows old: one great storm can fill a region that it shows as empty.
- **For protons alone the map would have been enough** on these storms, if the electron rule is right. An instrument that suffers from electrons of a few MeV needs the zone.
- **The gain in [`RECENT_BELT.md`](RECENT_BELT.md) was computed with this zone,** so gain and safety now rest on the same storms.

## Limits

- **About 830 km, not the simulated 525.** Near 525 km the zone was tested on storms of 1997 to 2003 ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)).
- **Above 16 MeV,** while the limits are for 10 MeV.
- **The last two storms rest on the two MetOps,** which have no text files to check the reader against.
- **The guard** in this test is 128 s, as in the other checks at this height, not the simulator's 120 s (DL-250). Repeated with 112 s, the zone leaves 112, 16 and 0 s open, the worst storm has 0.04 %, and per pass adds at most 80 s: all three marks are still met. The map alone then leaves 68 912 s open at 10 pfu.
- **One region.** Away from the South Atlantic see [`RECENT_STORMS.md`](RECENT_STORMS.md), where the marks failed as registered.
- **Not heavy ions** ([`HEAVY_IONS.md`](HEAVY_IONS.md)).

## Reproduce

    uv run python scripts/experiments/recent_storms.py --fetch                                  # 0.6 GB
    uv run python scripts/experiments/recent_zone.py --out <dir> --check <2-s files of DL-186>  # 1 min
    uv run python scripts/experiments/recent_zone.py --out <dir> --test --workers 7             # 6 min
    uv run python scripts/experiments/recent_zone_after.py --out <dir> --workers 7              # 5 min

Files: [`recent_zone.csv`](recent_zone.csv), [`recent_zone_meta.json`](recent_zone_meta.json), [`recent_zone_shells.csv`](recent_zone_shells.csv), [`recent_zone_shells_meta.json`](recent_zone_shells_meta.json). `tests/unit/test_recent_zone.py` decides the marks again from the tables.

**Data credits:** NOAA (POES, MetOp SEM-2; GOES), EUMETSAT (MetOp), OMNI, IAGA (IGRF-14).

**Sources** (abstracts read, not the full papers): Li et al., *A new electron and proton radiation belt identified by CIRBE/REPTile-2 measurements after the magnetic super storm of 10 May 2024*, *J. Geophys. Res. Space Physics*, doi:10.1029/2024JA033504; the CALET collaboration, *Effects of the May 2024 solar storm on the Earth's radiation belts observed by CALET on the International Space Station*, arXiv:2602.03990.
