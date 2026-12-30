# Does the storm danger zone match real satellites?

> **Status:** recorded 2026-12-25 from clean commit `c11c659` (`git_dirty: false`). Design and pass marks DL-180, outcome DL-181. **Verdicts by the rules fixed before the analysis: (A) the region that per-pass protection clears is safe: passed. (B) the model's edge is where the measured one is: failed, by 0.12° in one of its two parts.** Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).
>
> **The guard here is 128 s, not 120 s** *(added 2026-12-30, DL-250)*. The check counts whole samples of 16 s and takes one more than fit, which makes the rule look slightly safer. Repeated with 112 s: on the 102 storms up to 2015 at most 0.020 % of the danger is open instead of 0.012 %, and no mark changes.

## Question

Protection only around the dangerous passes (`supervisor.per_pass`) gains its science by working where the access model says that storm protons cannot reach ([`PAST_STORMS.md`](PAST_STORMS.md)). Until now that model was tested only against itself. Here it is compared with proton detectors that were in polar orbit during the same storms.

## Method

- **Data:** every 16-s average of the SEM-2 proton detectors on NOAA-15 to -19 and MetOp-02 (DS-15, about 840 km) during 44 of the 49 storms of DL-174 and DL-179. Five storms lie outside the archive's text files (before July 1998 or after 2014). Together 20 978 satellite-hours.
- **The rule as flown:** 5° margin, 120 s guard, SYM-H with its 10-minute delay, applied to the satellites' own tracks at equal invariant latitude.
- **Measured flux:** channel P6 (protons above 16 MeV) divided by its smallest response, an upper value. Well below the edge only protons of higher energy arrive, so there it is also the flux above 10 MeV.
- **Left out:** the South Atlantic Anomaly, which the simulator does not have, calibration pulses, and counts that only electrons can explain. The first and the last are choices that could hide danger; with the electron counts included the result is the same (192 s instead of 176 s).
- **Pass marks**, committed and pushed before any test storm was analysed. (A) For each limit at most 1 % of the measured time in danger is cleared, over all storms, and at most 5 % on any storm with at least 1 h of it. (B) The measured edge (half the polar rate) is within 3° of the model in the median, and at most 5° nearer the equator in 95 % of the crossings.
- The method was developed on seven weak or quiet periods outside the test windows. The first run stopped at an empty file of the archive after 30 storms; the script was made to accept it, and no rule changed.

## Result

| Limit | Measured time in danger | of it inside the model's edge | of it cleared by the rule | Worst storm | Mark A |
|---|---|---|---|---|---|
| 50 pfu | 1 150 h | 90.4 % | 176 s (0.004 %) | 0.03 % | passed |
| 100 pfu | 834 h | 90.5 % | 128 s (0.004 %) | 0.02 % | passed |
| 200 pfu | 595 h | 90.9 % | 128 s (0.006 %) | 0.03 % | passed |

| Measured edge minus model, 15 888 crossings | 5 % | Median | 95 % |
|---|---|---|---|
| All | **−5.12°** | +0.28° | +18.96° |
| SYM-H above −50 nT (12 526) | −5.26° | −0.04° | +18.97° |
| −150 to −50 nT (2 850) | −4.57° | +1.10° | +19.23° |
| below −150 nT (512) | −1.74° | +3.15° | +9.94° |

Negative means nearer the equator than the model, which is the dangerous direction.

![Invariant latitude of the measured edge against SYM-H, with the model's edge and the line 5 degrees below it](../figures/f13_polar_check.png)

1. **The rule cleared almost nothing dangerous.** It cleared 9 851 satellite-hours, and 176 s of them, 11 samples in five storms, were at or above 50 pfu.
2. **The model's edge itself is only roughly right.** The median agrees within 0.3°, but 5.7 % of the crossings are more than 5° nearer the equator, and about 10 % of the time in danger is outside the edge. **So the margin and the guard are needed.** The guard matters as much as the margin: 120 s are about 7° of track, and with no margin at all the rule would still have met mark A.
3. **In the strongest disturbances the model errs on the safe side.** Below −150 nT, where the source of the model (R08) had no data, the measured edge is 3.2° farther from the equator in the median.
4. **The largest miss came as a storm struck.** On 29 October 2003 at 06:56 UTC NOAA-16 measured 50 pfu and more down to 50.1°, 15° below the model's edge, for 80 s in the cleared region. The flux at geostationary orbit was about 22 000 pfu, and SYM-H had just jumped up to +33 nT, so the model still had its quiet edge. A rule based on SYM-H cannot see such a moment.

## Limits

- **It supports the access rule, not the whole gain.** The science kept is still simulated, and so is the cost of switching (none).
- **Mark A compares with all the time in danger,** most of which is near the poles, where the rule never clears. The absolute time, 176 s, is the stricter number.
- **The upper tail of the edge** (5 % of crossings more than 19° nearer the pole) is mostly an artefact, see below. It plays no part in mark B.
- **Another height and energy:** 840 km instead of 525 km, and above 16 MeV instead of 10 MeV. The edge for 16 MeV is expected about 1.7° nearer the equator than for 10 MeV, so part of the negative side is not an error of the model. *(Added 2026-12-30, DL-249:)* at 450 to 690 km, against SAMPEX in 26 storms, mark A is met as well; the strict mark is not, at limits of 10 and 200 pfu by one of two readings ([`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)).
- **Protons above 16 MeV only.** *(Added 2026-12-30:)* measured at 10 MeV, the energy of the limits, mark A is met on these storms too ([`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md), DL-241).
- **The South Atlantic Anomaly is outside this check.** A real spacecraft would have to handle it separately. *(Added 2026-12-26: [`RADIATION_BELT.md`](RADIATION_BELT.md) does, DL-191.)*
- **Limits of 50 pfu and more only.** *(Added 2026-12-27:)* [`LOW_LIMIT_BELT.md`](LOW_LIMIT_BELT.md) repeats mark A at 10, 20 and 40 pfu, where it is met too (DL-210).
- **The edge comes from a tilted dipole.** *(Added 2026-12-29:)* the real field cuts its scatter by 41 % on half of the storms, but a tighter rule built on it failed its safety mark ([`REAL_FIELD_MAP.md`](REAL_FIELD_MAP.md), DL-225).
- **Storms up to 2014 only.** *(Added 2026-12-29:)* [`RECENT_STORMS.md`](RECENT_STORMS.md) tests 14 storms of 2023 – 2026. It failed as registered, because the archive had filed counts under the wrong satellite; without them the rule leaves 16 s of 369 h open (DL-229).
- **16-s averages** along the track of a few satellites: short or narrow events between them are not seen.

## Added after the result

*(2026-12-25, DL-186. Both parts were done with the result known. No rule, mark or number above changes.)*

**The upper tail comes from the electron filter.** The check treats counts as electrons where P7 is below 10 % of P6. Where the proton spectrum is soft, P7 / P6 is close to 10 % over the whole polar cap, so single samples are dropped, and the search for the edge stops there. This explains 783 of the 790 crossings more than 19° nearer the pole. If such samples more than 3° inside the edge are skipped, the 5 %, 50 % and 95 % values become −5.13°, +0.05° and +4.20°, and mark B still fails. The filter also makes the measured time in danger too low: 1 150 h, against 1 355 h if every dropped sample were protons. Cleared time is given both ways above (176 s and 192 s).

**Two later storms.** The archive's text files end in 2014. Its 2-second files, averaged to the same 16-s samples, were first compared with the text files on 14 satellite-days: at least 99.6 % of the rates agree within 0.02 counts/s. The first version of the reader failed that comparison, because it ignored the calibration flag. The storms were read only after it passed (`scripts/experiments/polar_later_storms.py`).

| Window | Measured time in danger, 50 / 100 / 200 pfu | of it cleared by the rule | Edge minus model, 5 / 50 / 95 % |
|---|---|---|---|
| 3 Sep 2017 | 9.6 / 8.6 / 7.6 h | 0 s | −4.70° / +0.11° / +16.27° (92 crossings) |
| 20 Jun 2015 | 0 h | 0 s | no crossings |

June 2015 is no test: the filter dropped all of its 4.0 h at or above 50 pfu. In September 2017, 9.0 of the 9.6 h fell on 10 September, after the magnetic storm of 7 – 8 September. These storms agree with the result and add little evidence for strong magnetic storms. MetOp-01, which has no text files to compare with, is left out here and reported in the file; it changes no conclusion.

## Reproduce

    uv run python scripts/experiments/polar_cutoff_check.py --fetch      # 2.3 GB
    uv run python scripts/experiments/polar_cutoff_check.py --out <dir>

Files: [`polar_check_storms.csv`](polar_check_storms.csv) (time [s] by storm, limit and margin), [`polar_check_crossings.csv`](polar_check_crossings.csv) (every crossing), [`polar_check_meta.json`](polar_check_meta.json). Later storms: [`polar_later_storms.csv`](polar_later_storms.csv), [`polar_later_crossings.csv`](polar_later_crossings.csv), [`polar_later_meta.json`](polar_later_meta.json).
