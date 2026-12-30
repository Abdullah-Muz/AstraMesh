# Protection only around the dangerous passes

> **Status:** recorded 2026-12-24 from clean commit `11435be` (`git_dirty: false`; 78 runs, 1 h 44 min on 4 workers; a first attempt on 8 workers was stopped by low memory before any run had finished). Design DL-170, outcome DL-171. **Verdict: not better than the baseline** by the rule fixed before the runs. The option stays off by default. Owner review pending. *(Added 2026-12-25: on 47 other storms, with the same rule and settings, the option is better than the baseline; see [`PAST_STORMS.md`](PAST_STORMS.md), DL-176.)*
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

## Question

The baseline keeps a spacecraft protected between its passes over the poles, although protons reach it only near them. Could it work between the passes without taking more radiation?

## Method

- **Candidate:** `supervisor.per_pass`. The storm alarm is the recorded supervisor, unchanged. While it is up, the payload is off only when the own predicted track comes within 5° of the estimated cutoff, from 120 s before to 120 s after. Without a current input the spacecraft stays protected.
- **Quick check** (`scripts/experiments/pass_protection_check.py`): a count on the six held-out storms, without a planner. Margin, guard and pass mark were fixed before its first run.
- **Full test** (`scripts/experiments/pass_protection_comparison.py`): complete simulations of 13 storms with B3 + timeout and B0, one seed, nothing tuned. Six storms are those of the quick check (*seen*). The candidate had not been tried on the other seven (*new*), but they were used in earlier studies.
- **Rule, fixed before the runs.** Better only if, under B3 + timeout, (R1) the 95 % interval of the retention change on the seven new storms lies above 0, and (R2) no spacecraft on any of the 13 storms has more unprotected hazard, also with a true cutoff 3° nearer the equator than believed.

## Result

| Change in retention, mean [95 % interval] | Seven new storms | Six seen storms |
|---|---|---|
| **B3 + timeout** (decides) | **+0.013 [−0.008, +0.034]** | +0.048 [+0.012, +0.085] |
| B0 | +0.036 [+0.016, +0.056] | +0.075 [+0.032, +0.119] |

1. **R1 is not met.** On the new storms the interval includes 0: four gain, one ties and two lose 6 points each.
2. **R2 is met.** Extra unprotected hazard is 0 s on every spacecraft and storm, also with the 3° shift.
3. **The quick check was reproduced on its own storms** (+0.048 against +0.051 by counting), but these are the storms that suggested the idea.
4. **The static schedule gains on all 13 storms.** This was a stated expectation, not the rule. B0 with per-pass protection (0.948 on the new storms) still keeps less than B3 + timeout without it (0.963).
5. **Protected time falls by more than half,** from 66 to 30 spacecraft-hours per new storm, at the price of up to 118 entries into protection per spacecraft and storm.

| Set | Storm | B3 + timeout, baseline | B3 + timeout, per pass | Change | Change, B0 | Protected, spacecraft-hours |
|---|---|---|---|---|---|---|
| new | 18 July 2023 | 0.939 | 0.960 | +0.021 | +0.035 | 75 → 32 |
| new | 29 July 2023 | 0.992 | 0.987 | −0.005 | +0.031 | 57 → 24 |
| new | 29 January 2024 | 1.000 | 1.000 | +0.000 | +0.011 | 16 → 7 |
| new | 23 March 2024 | 0.853 | 0.913 | +0.060 | +0.070 | 137 → 62 |
| new | May 2024 | 0.984 | 0.992 | +0.008 | +0.060 | 93 → 47 |
| new | 19 November 2024 | 1.000 | 0.995 | −0.005 | +0.027 | 43 → 17 |
| new | 30 May 2025 | 0.970 | 0.984 | +0.014 | +0.018 | 40 → 18 |
| seen | 6 June 2024 | 0.936 | 0.955 | +0.019 | +0.038 | 86 → 37 |
| seen | 7 October 2024 | 0.809 | 0.886 | +0.077 | +0.088 | 156 → 69 |
| seen | 25 October 2024 | 0.765 | 0.854 | +0.089 | +0.141 | 268 → 112 |
| seen | 30 March 2025 | 1.000 | 1.000 | +0.000 | +0.024 | 46 → 19 |
| seen | 9 November 2025 | 0.895 | 0.934 | +0.039 | +0.077 | 142 → 69 |
| seen | 17 January 2026 | 0.857 | 0.923 | +0.066 | +0.084 | 140 → 65 |

**Expectations stated before the runs:** the alarm time equals the baseline's protected time on every spacecraft (E1), no payload step falls in a protected mode (E2), and B0 also gains (E3). All three hold.

**A possible reason, seen only afterwards:** on five of the seven new storms B3 + timeout already keeps at least 97 % without the option, so little is left to regain. The gains are largest where the baseline loses most. A rule limited to severe storms would be a new hypothesis and needs storms that did not suggest it. Why two storms lose 6 points was not investigated.

## Limits

- One seed. Seeds changed no utility in the earlier storm studies, but this was not repeated here.
- Seven storms give a wide interval: the result does not show that the option has no effect.
- The cutoff is a simplified model with a sharp edge. The 3° shift tests an error in its position, not a gradual edge. Protons above the limit are the only hazard counted.
- Switching a payload on and off up to about a hundred times per storm has no cost in the model.
- Not available with B4, which hands on every task at each exit.

**Files:** [`pass_protection_runs.csv`](pass_protection_runs.csv), [`pass_protection_summary.csv`](pass_protection_summary.csv), [`pass_protection_meta.json`](pass_protection_meta.json), [`pass_protection_check.csv`](pass_protection_check.csv), [`pass_protection_check_meta.json`](pass_protection_check_meta.json).
