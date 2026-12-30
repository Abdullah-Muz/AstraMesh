# The per-pass rule on the storms of 2023 – 2026

> **Status:** recorded 2026-12-29 from clean commit `2cfb1f4` (`git_dirty: false`); the choice on the old storms from `1161781`. Design and marks DL-228, outcome DL-229. **As registered, the test failed: marks A and S were missed, D was met, and N had no candidate.** The cause is not radiation. For up to 1 h 43 min at a time the archive's file of one MetOp satellite holds the counts of the other, which was somewhere else. **Without those stretches, found by the detector's voltage and not by its counts, 16 s of 369 h of measured danger lie where the rule lets a payload work, and A, S and D are all met.** That second result was obtained after the first was known. Owner review pending.
>
> **The guard here is 128 s, not 120 s** *(added 2026-12-30, DL-250)*. The check counts whole samples of 16 s and takes one more than fit, which makes the rule look slightly safer. Repeated with 112 s: 16 to 32 s are open instead of 16 s, once the exchanged data are removed, and no mark changes.

## Question

Per-pass protection was checked against polar satellites on storms up to 2014 and one of 2017 ([`POLAR_CHECK.md`](POLAR_CHECK.md), [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md)). Does it hold on the storms since, among them May 2024 (SYM-H −497 nT) and January 2026 (39 231 pfu)? And is there a less cautious rule that is as safe?

## Method

- **Storms:** the 14 of 100 pfu or more that the project had prepared, July 2023 to January 2026. Planners and forecasts had used their flux and SYM-H. Their satellite files were first opened after the marks were pushed.
- **Satellites:** NOAA-18 and NOAA-19 until June 2025, MetOp-01 and MetOp-03 throughout; protons above 16 MeV at about 840 km, 2-s counts averaged to 16 s with the reader of DL-186.
- **Detectors compared first,** on 29 – 30 October 2021 and 2 – 3 April 2022, outside the 14 windows. The two MetOps lie within 4 % of the median satellite on each day and in each channel. **NOAA-15 is left out by the rule set beforehand:** on one of four days it reads 1.51 times the median above 16 MeV.
- **A new rule** was to be chosen on the 102 old storms, now building data: the one that clears the most time and leaves at no limit more danger open than today's.
- **Counting** as in [`REAL_FIELD_MAP.md`](REAL_FIELD_MAP.md).

## Result as registered

| Mark, set before the files were opened | Allowed | Found | |
|---|---|---|---|
| **A** Danger left open by today's rule, each limit | 1 % | 0.18 % at 10 pfu, rising to 1.26 % at 200 | **failed** |
| ... on any storm with 1 h of danger | 5 % | 21 % (30 May 2025, 10 pfu) | **failed** |
| **S** The stricter standard | 0.05 % and 1 % | as above | **failed** |
| **D** While SYM-H is −150 nT or less | 1 % | at most 0.42 % | met |
| **N** A new rule, as safe and with more time | – | no candidate | not tested |

**No rule beats today's on the old storms.** Of the 90 combinations of map, margin and guard, none clears more time than 5° and 120 s with the dipole without leaving more danger open at some limit. The present rule therefore stays, and nothing was tried on the new storms.

## Why it failed

*(Done with the result known.)*

1. **The open samples made no sense as storm protons.** 147 of the 148 come in seven passes of one MetOp each, as far down as L = 1.1 over the Pacific and East Asia, in most cases with less than 10 pfu at geostationary orbit.
2. **The same counts are in both files.** On 10 June 2024 from 00:14 to 01:58 UTC the files of MetOp-01 and MetOp-03 agree in every count. MetOp-01 was crossing the South Atlantic, where such counts are ordinary; MetOp-03 was over East Asia.
3. **The voltage tells whose they are.** The bias of the omnidirectional detectors reads 645.21 V on MetOp-01 and 649.23 V on MetOp-03. In all seven passes the file shows the other satellite's value. Where the other file does not hold the same counts, it has a gap at that time.
4. **The last sample** is one corrupted 2-s value of NOAA-18 on 31 May 2025 (1 904 counts/s between values near 0), days before its files end.

`--own` drops every sample within 64 s of a reading of the other satellite's voltage. It looks at no count, and it also removes danger that is wrongly placed. It takes out 12.5 h in 13 of the 224 MetOp files of the storms ([`recent_storms_swapped.csv`](recent_storms_swapped.csv)), and nothing on the days on which the detectors were compared.

## Result without the misfiled counts

| Limit | Danger measured | Left open, as registered | Left open, own counts only | |
|---|---|---|---|---|
| 10 pfu | 369 h | 2 368 s (0.18 %) | 16 s | 0.001 % |
| 20 pfu | 278 h | 2 080 s (0.21 %) | 16 s | 0.002 % |
| 50 pfu | 163 h | 1 568 s (0.27 %) | 16 s | 0.003 % |
| 100 pfu | 66 h | 1 424 s (0.59 %) | 16 s | 0.007 % |
| 200 pfu | 28 h | 1 280 s (1.26 %) | 16 s | 0.016 % |

- **The 16 s are the corrupted value of NOAA-18.** On every storm with 1 h of danger the rule leaves 0 s open.
- **In strong disturbance** (50 h of danger at SYM-H of −150 nT or less) it leaves 0 s open.
- **NOAA-15,** which was left out, was not part of the mix-up. It measured 81 h of danger at 10 pfu, and none of it lies where the rule works.
- **The rule clears 47 % of the satellites' time** (3 602 of 7 717 h).
- **The edge** lies 2.5° farther from the equator than the model in the median, and 3.2° in strong disturbance. In 5 % of the crossings it is more than 4.8° nearer (1.3° in strong disturbance), so the margin of 5° just covers it.

## Limits

- **The good result came second.** The filter was written after the failure, by someone who knew which passes caused it. It rests on a voltage and not on counts, but it was not registered, and only storms not yet recorded can confirm it. A live trial now waits for them ([`LIVE_TRIAL.md`](LIVE_TRIAL.md), DL-234).
- **Half of the counts are set aside as electrons,** 320 h at 10 pfu, because few of them exceed 35 MeV. Storms with a soft spectrum lose real protons this way: January 2026 keeps 4 of 33 h. Counting all of them as protons, nothing is left open in May 2024, November 2025 and January 2026. In the other storms 4 400 s are left open at 10 pfu, mostly near L = 3 at the South Atlantic, where [`WIDER_ZONE.md`](WIDER_ZONE.md) closes a zone, and on NOAA-18 in its last days. *(Added 2026-12-30, DL-239:)* **with all counts taken as protons, marks A and S would fail:** 0.18 % is open at 10 pfu and 0.57 % at 200 pfu, and 1.4 to 25.8 % in the storm of 30 May 2025. Without NOAA-18 the worst storm is 0.63 %, A is met and S is not.
- **The last two storms rest on the two MetOps alone.**
- **The South Atlantic up to L = 3 is left out here.** *(Added 2026-12-30, DL-254:)* it was measured on the same storms afterwards ([`RECENT_ZONE.md`](RECENT_ZONE.md)). With the wider zone 80 s of 772 h are open there.
- **Other users of these files** may meet the same mix-up. The project's 2-s files of 2013 – 2017 (MetOp-01 and MetOp-02) show none. The older text files carry no voltage and could not be checked this way.
- **Measured at 10 MeV** *(added 2026-12-30, DL-241)*, marks A and S are met on these storms from 20 pfu. At 10 pfu A is met, and S is not decidable by one of two estimates ([`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md)).
- As in [`POLAR_CHECK.md`](POLAR_CHECK.md): above 16 MeV, at 840 km and not at the simulated height, 16-s averages. The science was not computed again. *(Added 2026-12-30, DL-249:)* on 26 storms of 1997 to 2003 the rule was tested at 450 to 690 km too, and mark A is met ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)). These 14 storms have no such measurement.

## Reproduce

    uv run python scripts/experiments/recent_storms.py --fetch                      # 0.6 GB
    uv run python scripts/experiments/recent_storms.py --out <dir> --choose         # about 10 min, 8 workers
    uv run python scripts/experiments/recent_storms.py --out <dir> --check
    uv run python scripts/experiments/recent_storms.py --out <dir> --test           # 2 min
    uv run python scripts/experiments/recent_storms.py --out <dir> --own            # 2 min

Files: [`recent_storms.csv`](recent_storms.csv) and [`recent_storms_crossings.csv`](recent_storms_crossings.csv) (as registered), [`recent_storms_own.csv`](recent_storms_own.csv) and [`recent_storms_own_crossings.csv`](recent_storms_own_crossings.csv) (own counts only), [`recent_storms_choice.csv`](recent_storms_choice.csv), each with its `_meta.json`, and [`recent_storms_check_meta.json`](recent_storms_check_meta.json) (detectors). The satellite files are pinned in `configs/data/recent_storms/polar_files.csv`.
