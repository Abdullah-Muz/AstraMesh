# Twenty years of storms, 1997 – 2017

> **Status:** recorded 2026-12-25 from clean commit `7145b0a` (`git_dirty: false`; 282 runs, 9 h 24 min on 2 workers; 3 of the runs were kept from a first attempt on 4 workers that low memory stopped). Design and rules DL-174, outcome DL-176. **Verdicts by the rules fixed before the runs: sharing work holds, and protection only around the dangerous passes is better than the baseline.** The option stays off by default. Owner review pending.

## Questions

1. Does sharing the work still keep more science than a fixed schedule, on storms that no part of this project was made with?
2. Is protection only around the dangerous passes (`supervisor.per_pass`) better than the baseline? The first test, on seven storms, was inconclusive ([`PASS_PROTECTION.md`](PASS_PROTECTION.md)).

## Method

- **Storms:** all 47 eight-day windows of 1997 – 2017 that pass the DL-113 rule (flux of at least 100 pfu), found around the events that NOAA lists at 100 pfu or more. None was held back or left out. The 13 storms studied before are not included.
- **Flux:** the provider's corrected ≥ 10 MeV integral of GOES-8, -11, -13 and -15 (DS-13). SYM-H and AE come from OMNI (DS-14). The forecast is the frozen P-B median, fitted on 2023 – April 2024.
- **Runs** (`scripts/experiments/past_storms_comparison.py`): B3 + timeout and the static B0, each without the storm, with the baseline protection and with `per_pass` at its first settings (5°, 120 s). One seed. Nothing was tuned.
- **Rules, committed and pushed before the runs.** (Q1) The 95 % interval of retention(B3 + timeout) − retention(B0) lies above 0. (Q2) Under B3 + timeout, (R1) the interval of the retention change lies above 0, and (R2) no spacecraft on any storm has more unprotected hazard, also with a true cutoff 3° nearer the equator than believed.

## Result

| Question | Mean over 47 storms [95 % interval] | Rule met? |
|---|---|---|
| **Q1** B3 + timeout minus B0, both with baseline protection | **+0.072 [+0.060, +0.085]** | yes; higher on 47 of 47 storms |
| **Q2, R1** per pass minus baseline, B3 + timeout | **+0.060 [+0.043, +0.078]** | yes; 38 storms gain, 7 tie, 2 lose 6 points each |
| **Q2, R2** largest extra unprotected hazard | **0 s**, also with the 3° shift | yes |

| Mean retention | Baseline protection | Per pass |
|---|---|---|
| B0 (static schedule) | 0.777 | 0.870 |
| B3 + timeout | 0.849 | **0.910** |

1. **Storm protection cost 15 % of the science with B3 + timeout; per pass it costs 9 %.** The two gains add up: per pass, sharing work still keeps 0.039 more than the static schedule.
2. **The gain is in the severe storms,** as stated beforehand: +0.107 [+0.083, +0.131] on the 22 with a peak of at least 1 000 pfu, +0.019 [+0.010, +0.028] on the other 25. This agrees with the small gain of the first test, whose seven storms were mostly mild for B3 + timeout.
3. **Protected time falls from 171 to 75 spacecraft-hours per storm.** The price is many more entries into protection: 55 per spacecraft and storm on average instead of 2, and 173 at most.
4. **The baseline is not free of hazard.** It has 20 220 s of unprotected hazard over all storms and spacecraft, and per pass has no more on any of them. Where it comes from was not analysed here; on the storms studied earlier it was the delay of the data at sharp onsets.

![Retention of the 47 storms with the baseline protection and with protection only around the dangerous passes, against the peak flux of the storm](../figures/f12_past_storms.png)

### With April 2001 *(added 2026-12-25, DL-179 and DL-182)*

NOAA's list of proton events, as served, has no entry between 1 and 17 April 2001, so the search above missed that month. A scan of the GOES files of all other months found no further one. Its two windows were run with the same setup, and the same rules were applied to all 49 storms:

| 49 storms | Mean [95 % interval] | Rule met? |
|---|---|---|
| **Q1** B3 + timeout minus B0 | **+0.075 [+0.062, +0.087]** | yes; higher on 49 of 49 |
| **Q2, R1** per pass minus baseline, B3 + timeout | **+0.060 [+0.043, +0.076]** | yes |
| **Q2, R2** largest extra unprotected hazard | **0 s**, also with the 3° shift | yes |

Mean retention: B0 0.776 and per pass 0.870; B3 + timeout 0.851 and per pass 0.910. The two added storms, with B3 + timeout:

| Window from | Peak | SYM-H | Baseline | Per pass | Change |
|---|---|---|---|---|---|
| 1 Apr 2001 | 1 110 | −242.6 | 0.838 | 0.899 | +0.062 |
| 8 Apr 2001 | 951 | −275.4 | 0.932 | 0.958 | +0.026 |

Files: [`past_storms_added_runs.csv`](past_storms_added_runs.csv), [`past_storms_all_summary.csv`](past_storms_all_summary.csv), [`past_storms_all_meta.json`](past_storms_all_meta.json). Everything else on this page is the 47-storm result as first recorded.

**Other expectations stated beforehand:** alarm time equals the baseline's protected time on every spacecraft, and no payload step falls in a protected mode. Both hold.

**Checks chosen after seeing the result** (no verdict rests on them):

| Check | Q1 | Q2 |
|---|---|---|
| Storms within 27 days of the one before counted as one (38 groups) | +0.072 [+0.059, +0.085] | +0.053 [+0.036, +0.070] |
| Only the 29 storms with SYM-H never below −150 nT | +0.078 [+0.063, +0.093] | +0.054 [+0.030, +0.078] |
| GOES-8 storms (22) | – | +0.061 [+0.036, +0.087] |
| GOES-11 storms (12) | – | +0.076 [+0.034, +0.117] |
| GOES-13 storms (12) | – | +0.042 [+0.003, +0.082] |

## Limits

- **Simulation.** The spacecraft, tasks and limits are synthetic. Only the storms are measured.
- **R2 depends on the access model.** The true region and the believed one come from the same dipole cutoff with a sharp edge. The option keeps 5° clear of that edge, so passing a 3° shift is partly by design. A larger error, a gradual edge, or protons that reach lower latitudes would add hazard that this test cannot see. *(Added 2026-12-25: polar satellites that flew through 42 of these storms and the two of April 2001 measured almost no danger in the region that the rule clears, 176 s in 1 150 h, although the edge itself varies by more than 3°: [`POLAR_CHECK.md`](POLAR_CHECK.md), DL-181.)* The cutoff's shift with SYM-H is measured only to about −150 nT; 18 storms go beyond it.
- **The magnetic reading was always right and 10 – 15 min old.** *(Added 2026-12-25: [`MAGNETIC_READING.md`](MAGNETIC_READING.md) tests it late, stuck, missing and wrong, DL-189.)*
- **Switching is free in the model.** A real payload may not tolerate a hundred power cycles in a week, or may need time to settle after each. *(Added 2026-12-26: with a warm-up of 5, 15 or 30 min after each, the gain is +0.055, +0.029 or +0.001: [`SWITCHING_COST.md`](SWITCHING_COST.md), DL-192.)*
- **Older instruments.** The flux is not the integral used for GOES-18 (DL-068), and the two were not compared.
- **Which storms:** a storm that NOAA's list puts below 100 pfu was not looked for.
- One seed, one formation, two planners. B4 does not support the option.

## Every storm

Retention, by the first day of the window. Peak in pfu, SYM-H minimum in nT, protected time in spacecraft-hours.

| Window from | GOES | Peak | SYM-H | B0, baseline | B3 + timeout, baseline | B3 + timeout, per pass | Change | Change, B0 | Protected |
|---|---|---|---|---|---|---|---|---|---|
| 4 Nov 1997 | 8 | 532 | −123.0 | 0.806 | 0.854 | 0.915 | +0.060 | +0.077 | 150 → 67 |
| 18 Apr 1998 | 8 | 1 610 | −70.0 | 0.669 | 0.713 | 0.845 | +0.132 | +0.154 | 252 → 104 |
| 30 Apr 1998 | 8 | 239 | −268.4 | 0.962 | 0.997 | 0.997 | +0.000 | +0.014 | 33 → 14 |
| 23 Aug 1998 | 8 | 665 | −171.0 | 0.780 | 0.882 | 0.931 | +0.049 | +0.096 | 165 → 70 |
| 28 Sep 1998 | 8 | 1 160 | −51.4 | 0.874 | 0.907 | 0.939 | +0.033 | +0.052 | 98 → 42 |
| 12 Nov 1998 | 8 | 314 | −123.4 | 0.935 | 0.977 | 0.982 | +0.004 | +0.028 | 51 → 23 |
| 12 Jul 2000 | 8 | 24 000 | −334.8 | 0.604 | 0.662 | 0.805 | +0.142 | +0.164 | 305 → 143 |
| 10 Sep 2000 | 8 | 321 | −193.4 | 0.847 | 0.912 | 0.950 | +0.038 | +0.066 | 115 → 50 |
| 7 Nov 2000 | 8 | 14 800 | −156.0 | 0.711 | 0.722 | 0.838 | +0.116 | +0.122 | 223 → 96 |
| 24 Nov 2000 | 8 | 942 | −126.2 | 0.788 | 0.903 | 0.937 | +0.033 | +0.091 | 162 → 71 |
| 14 Aug 2001 | 8 | 493 | −130.0 | 0.842 | 0.936 | 0.958 | +0.022 | +0.065 | 122 → 50 |
| 22 Sep 2001 | 8 | 12 900 | −116.0 | 0.430 | 0.526 | 0.708 | +0.182 | +0.235 | 433 → 191 |
| 29 Sep 2001 | 8 | 2 360 | −187.4 | 0.761 | 0.839 | 0.903 | +0.063 | +0.095 | 186 → 86 |
| 2 Nov 2001 | 8 | 31 700 | −313.2 | 0.529 | 0.612 | 0.764 | +0.152 | +0.193 | 358 → 168 |
| 21 Nov 2001 | 8 | 18 900 | −233.0 | 0.679 | 0.717 | 0.833 | +0.117 | +0.133 | 244 → 112 |
| 24 Dec 2001 | 8 | 780 | −56.8 | 0.827 | 0.923 | 0.958 | +0.035 | +0.073 | 131 → 56 |
| 19 Apr 2002 | 8 | 2 520 | −183.2 | 0.619 | 0.720 | 0.827 | +0.107 | +0.155 | 299 → 132 |
| 21 May 2002 | 8 | 820 | −113.2 | 0.926 | 0.982 | 0.992 | +0.011 | +0.032 | 48 → 21 |
| 15 Jul 2002 | 8 | 234 | −56.8 | 0.941 | 1.000 | 0.995 | −0.005 | +0.027 | 45 → 19 |
| 22 Aug 2002 | 8 | 317 | −52.6 | 0.822 | 0.884 | 0.936 | +0.052 | +0.076 | 134 → 56 |
| 5 Sep 2002 | 8 | 208 | −167.4 | 0.991 | 0.997 | 0.997 | +0.000 | +0.004 | 8 → 4 |
| 7 Nov 2002 | 8 | 404 | −36.0 | 0.926 | 0.965 | 0.974 | +0.009 | +0.032 | 58 → 24 |
| 24 Oct 2003 | 11 | 29 500 | −427.2 | 0.566 | 0.607 | 0.771 | +0.164 | +0.182 | 332 → 163 |
| 31 Oct 2003 | 11 | 1 570 | −333.6 | 0.623 | 0.734 | 0.847 | +0.113 | +0.158 | 288 → 124 |
| 24 Jul 2004 | 11 | 2 090 | −207.6 | 0.934 | 0.971 | 0.976 | +0.005 | +0.031 | 45 → 21 |
| 11 Sep 2004 | 11 | 273 | −58.4 | 0.927 | 0.957 | 0.971 | +0.014 | +0.031 | 60 → 25 |
| 5 Nov 2004 | 11 | 495 | −393.0 | 0.701 | 0.891 | 0.934 | +0.043 | +0.123 | 236 → 119 |
| 14 Jan 2005 | 11 | 5 040 | −107.0 | 0.404 | 0.539 | 0.718 | +0.180 | +0.244 | 458 → 201 |
| 12 May 2005 | 11 | 3 140 | −302.2 | 0.908 | 0.942 | 0.963 | +0.021 | +0.041 | 69 → 29 |
| 12 Jul 2005 | 11 | 134 | −95.8 | 0.921 | 1.000 | 1.000 | +0.000 | +0.037 | 63 → 27 |
| 21 Aug 2005 | 11 | 337 | −174.0 | 0.845 | 0.909 | 0.947 | +0.038 | +0.062 | 126 → 52 |
| 6 Sep 2005 | 11 | 1 880 | −134.8 | 0.568 | 0.700 | 0.827 | +0.127 | +0.185 | 322 → 140 |
| 5 Dec 2006 | 11 | 1 980 | −66.0 | 0.546 | 0.681 | 0.818 | +0.138 | +0.201 | 345 → 145 |
| 11 Dec 2006 | 11 | 698 | −206.2 | 0.793 | 0.850 | 0.913 | +0.063 | +0.089 | 167 → 71 |
| 21 Jan 2012 | 13 | 6 314 | −87.2 | 0.506 | 0.574 | 0.746 | +0.172 | +0.200 | 386 → 167 |
| 5 Mar 2012 | 13 | 6 530 | −149.0 | 0.490 | 0.622 | 0.768 | +0.146 | +0.204 | 394 → 177 |
| 11 Mar 2012 | 13 | 469 | −77.8 | 0.836 | 0.962 | 0.968 | +0.006 | +0.067 | 128 → 55 |
| 15 May 2012 | 13 | 255 | −49.6 | 0.944 | 0.967 | 0.981 | +0.014 | +0.021 | 36 → 16 |
| 15 Jul 2012 | 13 | 136 | −122.0 | 0.938 | 1.000 | 1.000 | +0.000 | +0.025 | 51 → 22 |
| 9 Apr 2013 | 13 | 114 | −18.0 | 0.969 | 1.000 | 1.000 | +0.000 | +0.010 | 25 → 10 |
| 20 May 2013 | 15 | 1 655 | −64.4 | 0.788 | 0.847 | 0.913 | +0.065 | +0.090 | 160 → 66 |
| 28 Sep 2013 | 13 | 182 | −87.4 | 0.860 | 0.997 | 0.992 | −0.005 | +0.064 | 110 → 46 |
| 5 Jan 2014 | 13 | 1 026 | −27.6 | 0.691 | 0.756 | 0.857 | +0.101 | +0.134 | 240 → 100 |
| 26 Feb 2014 | 13 | 103 | −100.4 | 0.902 | 1.000 | 1.000 | +0.000 | +0.042 | 76 → 34 |
| 10 Sep 2014 | 13 | 184 | −94.8 | 0.982 | 1.000 | 1.000 | +0.000 | +0.007 | 7 → 3 |
| 20 Jun 2015 | 13 | 1 233 | −207.2 | 0.887 | 0.915 | 0.950 | +0.035 | +0.042 | 94 → 41 |
| 3 Sep 2017 | 13 | 1 039 | −144.4 | 0.722 | 0.872 | 0.910 | +0.038 | +0.114 | 215 → 92 |

**Files:** [`past_storms_runs.csv`](past_storms_runs.csv), [`past_storms_summary.csv`](past_storms_summary.csv), [`past_storms_meta.json`](past_storms_meta.json); storms in [`configs/data/past_storms/`](../../configs/data/past_storms/).
