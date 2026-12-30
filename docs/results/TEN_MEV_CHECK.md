# Is the open region still safe when danger is measured at 10 MeV?

> **Status:** recorded 2026-12-30 from clean commit `708af5e` (`git_dirty: false`), the validation from `c333579`, the look afterwards from `33a6f34` and `5eb9fff`. Design and marks DL-240, outcome DL-241. **The strict mark S failed on the small storms at 20 pfu, by both estimates. At 10 pfu it is not decidable: by one of the two estimates on the large and the recent storms, by both on the small ones. In the other 20 of 26 cases it is met. Mark A is met everywhere: at most 0.45 % of the measured danger lies where per-pass protection lets a payload work, and at most 2.7 % on any storm; 1 % and 5 % were allowed.** That leaves out 16 small storms without a usable comparison, by a rule fixed beforehand; with them one storm would break mark A (see Limits). Looked at afterwards, most of what lies open is not storm radiation: it is the inner radiation belt in a strip just west of the box with which this project leaves out the South Atlantic. Owner review pending.
>
> **The guard here is 128 s, not 120 s** *(added 2026-12-30, DL-250)*. The check counts whole samples of 16 s and takes one more than fit, which makes the rule look slightly safer. Repeated with 112 s: at most 0.454 % is open instead of 0.447 %, worst storm 2.85 % instead of 2.66 %. No mark changes its verdict; the strict one for large storms at 10 pfu is now undecided by both estimates, not by one.

## Question

Payload limits are for protons above 10 MeV. The earlier checks against polar satellites ([`POLAR_CHECK.md`](POLAR_CHECK.md), [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md), [`RECENT_STORMS.md`](RECENT_STORMS.md)) counted protons above 16 MeV, of which there are 2 to 4 times fewer over the poles. Does the same rule, with 5° of margin and 120 s of guard, still leave as little danger open when it is measured at 10 MeV?

## Method

The satellites also carry two narrow telescopes that count protons above 6.9 MeV. Two estimates of the flux above 10 MeV use them. Each has a weakness, so **a mark counts as met only if both meet it.**

- **T** draws a power law between the telescope that looks up and the counts above 16 MeV. It is measured on the spot, but the telescope is small and also counts electrons.
- **B** takes the counts above 16 MeV times the ratio measured over the nearest polar caps. It needs no telescope where electrons are.
- **Electrons** are set aside by rules fixed on 54 quiet satellite-days. Every result is also given with all counts taken as protons.
- **Storms:** the 44 large and 58 small ones up to 2014, and the 14 of 2023 – 2026.
- **Marks.** A: at most 1 % of the danger open, and 5 % on any storm with an hour of it. S: at most 0.05 % and 1 %. *Not decidable* means that S was missed, but that what still passes for danger on quiet days would be enough to miss it. It does not count as a pass.

## The first validation failed

Before any storm was scored, the estimates were compared with GOES-16 over the polar caps on four days outside all storms. **They read about twice too high, for all six satellites.** Too little had been taken off for cosmic rays, and nothing for fast protons that come through the walls of the telescope. The estimates were repaired on those four days and tested on four other weak events, chosen by GOES alone. There the median ratio to GOES-16 is 0.91 to 1.17 for the five satellites, and 91.9 % of 715 passes agree within a factor of 2, so the storms could be scored.

**Two other checks failed and stay failed.** On calculated spectra, T is up to 45 % too low where the field lets in protons from just 10 MeV, and too high where it stops those below 40 MeV. That is why T alone never counts.

## Result

| Storms | Limit | T: danger | open | worst storm | S | B: danger | open | worst storm | S |
|---|---|---|---|---|---|---|---|---|---|
| 44 large | 10 pfu | 3 066 h | 18 880 s, 0.171 % | 0.51 % | not decidable | 3 620 h | 5 648 s, 0.043 % | 0.47 % | met |
| 44 large | 20 pfu | 2 496 h | 3 200 s, 0.036 % | 0.19 % | met | 2 895 h | 1 056 s, 0.010 % | 0.11 % | met |
| 44 large | 50 pfu | 1 789 h | 208 s, 0.003 % | 0.04 % | met | 2 031 h | 368 s, 0.005 % | 0.04 % | met |
| 44 large | 100 pfu | 1 256 h | 112 s, 0.002 % | 0.37 % | met | 1 386 h | 208 s, 0.004 % | 0.02 % | met |
| 44 large | 200 pfu | 891 h | 32 s, 0.001 % | 0.01 % | met | 976 h | 144 s, 0.004 % | 0.02 % | met |
| 58 small | 10 pfu | 928 h | 14 928 s, 0.447 % | 1.75 % | not decidable | 1 089 h | 6 096 s, 0.155 % | 2.66 % | not decidable |
| 58 small | 20 pfu | 427 h | 1 776 s, 0.115 % | 0.85 % | **failed** | 472 h | 480 s, 0.028 % | 1.95 % | **failed** |
| 58 small | 40 pfu | 102 h | 144 s, 0.039 % | 0.45 % | met | 104 h | 0 s, 0.000 % | 0.00 % | met |
| 14 recent | 10 pfu | 826 h | 4 576 s, 0.154 % | 0.53 % | not decidable | 902 h | 1 232 s, 0.038 % | 0.29 % | met |
| 14 recent | 20 pfu | 643 h | 224 s, 0.010 % | 0.10 % | met | 700 h | 64 s, 0.003 % | 0.04 % | met |
| 14 recent | 50 pfu | 429 h | 0 s, 0.000 % | 0.00 % | met | 468 h | 0 s, 0.000 % | 0.00 % | met |
| 14 recent | 100 pfu | 251 h | 0 s, 0.000 % | 0.00 % | met | 271 h | 0 s, 0.000 % | 0.00 % | met |
| 14 recent | 200 pfu | 140 h | 0 s, 0.000 % | 0.00 % | met | 149 h | 0 s, 0.000 % | 0.00 % | met |

- **A is met** in all 26 cases, for all three sets.
- **S fails on the small storms.** At 20 pfu, T leaves 0.115 % open where 0.05 % was allowed. B leaves 0.028 %, but 1.95 % on the storm of 21 July 2012, where 1 % was allowed.
- **S is not decidable** at 10 pfu: for T on all three sets, for B on the small storms.
- **With every count taken as a proton,** A would fail on the small storms (15 % open on the storm of 19 March 2011 at 20 pfu, by B). On the large and recent storms A would be met, with at most 0.44 % open and 2.2 % on one storm.

**Expected beforehand:** A met by B, T uncertain at 10 and 20 pfu, S missed or not decidable at 10 pfu. A turned out better than expected and S at 20 pfu on small storms worse. **One assumption of DL-240 was wrong:** it took what remains on quiet days for electrons. It is mostly protons of the radiation belt.

## Where the open danger lies

*(Done with the result known. No verdict above changes.)*

| Storms | Limit | Estimate | Open | in the strip | elsewhere |
|---|---|---|---|---|---|
| 44 large | 10 pfu | T | 18 880 s | 17 200 s | 1 680 s, 0.015 % |
| 44 large | 10 pfu | B | 5 648 s | 3 968 s | 1 680 s, 0.013 % |
| 44 large | 20 pfu | T | 3 200 s | 2 352 s | 848 s, 0.009 % |
| 44 large | 20 pfu | B | 1 056 s | 224 s | 832 s, 0.008 % |
| 58 small | 10 pfu | T | 14 928 s | 14 608 s | 320 s, 0.010 % |
| 58 small | 10 pfu | B | 6 096 s | 5 616 s | 480 s, 0.012 % |
| 58 small | 20 pfu | T | 1 776 s | 1 600 s | 176 s, 0.011 % |
| 58 small | 20 pfu | B | 480 s | 448 s | 32 s, 0.002 % |
| 14 recent | 10 pfu | T | 4 576 s | 4 176 s | 400 s, 0.013 % |
| 14 recent | 10 pfu | B | 1 232 s | 1 040 s | 192 s, 0.006 % |
| 14 recent | 20 pfu | T | 224 s | 192 s | 32 s, 0.001 % |
| 14 recent | 20 pfu | B | 64 s | 16 s | 48 s, 0.002 % |

1. **Most of it is the inner radiation belt.** It lies between 25° S and 5° N and 115° and 145° W, 45° nearer the equator than the edge. Protons above 36 MeV are as many there as those above 16 MeV, which fits the belt and not a storm. **On the quiet days, 81 of the 84 samples that look like 10 pfu lie in the same strip.** The project leaves out the South Atlantic by a box that ends at 115° W, and the belt reaches past it at the satellites' 840 km. Above 16 MeV it stayed below the limits, so the earlier checks did not show it.
2. **Without the strip S would be met** by both estimates on all three sets, also at 10 pfu. This is a finding for the next test and not a pass: the strip was drawn after the result.
3. **The strip matters at the satellites' height, not at the simulated one.** The wider zone of [`WIDER_ZONE.md`](WIDER_ZONE.md) covers, by its definition, 2 913 of the 2 929 open samples near the equator. As coded it ends at 120° W with the box of the belt map and covers 2 170. At 525 km, the height of the simulated formation, none of these places lies in the zone.
4. **What is left is mostly storm protons just outside the closed zone.** On the large and recent storms half of it lies less than 13° below the edge, where margin and guard end at about 11°. The largest pieces are 17 to 21 January 2005, with the sudden, hard storm of the 20th, down to 17° below the edge; 29 October 2003, already known from [`POLAR_CHECK.md`](POLAR_CHECK.md); and 11 November 2025, which has nearly all of the rest of the recent storms. On the small storms half of what T leaves open is a fault of NOAA-17 in July and August 2012, whose telescope then reads 20 counts/s while the other channels read almost none.
5. **If the estimates read a fifth too low,** as B did in 20 % of the passes of the validation, A is still met everywhere. S is then also missed by B at 10 pfu on the large and recent storms (0.068 and 0.069 %), by T at 20 pfu on the large ones and by T at 40 pfu on the small ones. Without the strip it would still be met, except on the small storms at 10 pfu (1.13 % on one storm, by B). In the storms the estimates do read low: the median ratio to GOES over the caps is 0.84, 0.78 and 0.84.
6. **The electron rules decide a good part near the edge.** Within 15° of it they set aside 22 528 s (T) and 7 904 s (B) at 10 pfu on the large storms, where 1 680 s outside the strip stay open. If everything set aside outside the strip were protons, S would fail on the large storms at 10 and 20 pfu and on the recent ones at every limit. A would still be met.

## What it means for a user

- **For protons above 10 MeV the rule keeps the looser standard,** at every limit from 10 to 200 pfu.
- **The strict one, 0.05 %, is shown at 50 pfu and more.** At 20 pfu it is shown on large and recent storms, not on small ones. At 10 pfu it is not shown.
- **Near the magnetic equator the danger is the belt's, not the storm's.** It is there on quiet days too, when no storm shutdown is on. During an alarm a whole-storm shutdown keeps a payload off there and per-pass protection does not. A payload with a limit of 10 to 20 pfu at 800 km or higher needs a closed zone that reaches farther west than this project's.
- Heavy ions are another matter: for them the rule is not shown to be safe ([`HEAVY_IONS.md`](HEAVY_IONS.md)).

## Limits

- **62 of the 199 pairs of a small storm and a satellite are left out** by the quality rule fixed beforehand, 46 because fewer than five cap passes had 10 pfu, 16 because the estimate read less than half of GOES. **16 of the 58 small storms are left out entirely.** **With them mark A would fail on the small storms:** the share over all of them stays below 0.5 %, but the storm of 21 October 2011 alone would have 11 to 12 % open at 10 pfu, where 5 % is allowed. Nearly all of that is the strip as well (400 of 432 s and 720 of 720 s).
- **73 of the 1 580 satellite files of the small storms were not used,** because earlier studies had already read them. This touches 12 storms and cost three of them their comparison over the caps. With every file, counted afterwards by the second implementation and not recorded as a table, 13 storms are left out and no verdict changes: at 20 pfu T leaves 0.112 % open and B 1.86 % on the storm of 21 July 2012.
- **A factor of 2** is all that the validation shows for one pass, on four weak events.
- **What could decide the open cases:** a map of the belt at 840 km that reaches to 150° W would remove the strip beforehand. An instrument that tells protons from electrons, or a proton telescope with a larger opening, would settle the counts near the edge. The live trial cannot: its marks are for protons above 16 MeV.
- As before: about 840 km and not the simulated height, 16-s averages, the South Atlantic left out below L = 3. *(Added 2026-12-30, DL-249:)* at 450 to 690 km mark A is met as well, and the strict mark again fails by one of two readings, at 10 and 200 pfu ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)).

## Counted twice

The marks were counted again from the table by separate code, with the same verdicts. A second implementation of the reading, the magnetic latitude, both estimates, the electron rules, the quality rule, the edge and the guard, written from the text of DL-240, gives the same open time to the second in all 3 134 rows of all 116 storms, and the same measured danger in all but three small storms, where one or two samples lie at exactly 40 pfu and fall on either side by rounding. It shares one thing with the first: the field map that says which samples over the South Atlantic lie beyond L = 3.

## Reproduce

    uv run python scripts/experiments/ten_mev_check.py --fetch
    uv run python scripts/experiments/ten_mev_check.py --out <dir> --validate           # 6 min
    uv run python scripts/experiments/ten_mev_check.py --out <dir> --test --workers 4   # 21 min
    uv run python scripts/experiments/ten_mev_open.py --out <dir> --workers 4           # 5 min
    uv run python scripts/experiments/ten_mev_open.py --out <dir> --zone                # 9 min

Files: [`ten_mev_validation.csv`](ten_mev_validation.csv) (each cap pass), [`ten_mev_check.csv`](ten_mev_check.csv) (danger and open time by storm, satellite, estimate and limit), and from the look afterwards [`ten_mev_after.csv`](ten_mev_after.csv), [`ten_mev_open.csv`](ten_mev_open.csv) (every open sample) and [`ten_mev_quiet.csv`](ten_mev_quiet.csv), each with its `_meta.json`, and [`ten_mev_zone_meta.json`](ten_mev_zone_meta.json).
