# Does the gain hold on the storms since 2023?

> **Status:** recorded 2026-12-30 from clean commit `5997bf2` (`git_dirty: false`; replay of 14 storms, 19 full simulations). Design and marks DL-246, outcome DL-247. **All four marks are met. On the 14 storms of July 2023 to January 2026 per-pass protection keeps more science than the conventional shutdown: +0.093 with a fifth of the limits, +0.048 if the payload needs 15 min to restart. That is about 0.7 of the gain on the 49 older storms, because these storms were shorter. With the original limits four of the 14 storms gain nothing.** Protons only. Owner review pending.

## Question

The gain of per-pass protection in science was measured on storms up to 2017 ([`PAST_STORMS.md`](PAST_STORMS.md), [`LOWER_LIMITS.md`](LOWER_LIMITS.md), [`RESTART_TIMES.md`](RESTART_TIMES.md)). Does it hold on the storms since?

## Method

- **Storms:** the 14 of 100 pfu or more that [`RECENT_STORMS.md`](RECENT_STORMS.md) used.
- **What was new.** Thirteen of them are the storms of the first test ([`PASS_PROTECTION.md`](PASS_PROTECTION.md)), which ran both kinds of protection with the original limits (100 / 100 / 50 / 200 pfu) and an instant restart. That case was known, so it has no mark. The test's own mark failed then: on its seven new storms the gain was +0.013 [−0.008, +0.034]. A fifth of the limits (20 / 20 / 10 / 40 pfu) and a restart of 15 min had been run on none of the 14.
- **Replay:** as in [`RESTART_TIMES.md`](RESTART_TIMES.md). The science is the best that sharing can reach.
- **Full simulations:** the missing ones of February 2024, and four storms with a fifth of the limits, chosen by date.
- **Checked first:** on the 13 known storms every spacecraft has the recorded time off, time in danger and unprotected time.
- **Marks, set before any of these cases was run:**
  - **G:** with a fifth of the limits, for both restart times, the 95 % interval of the gain lies above 0, its mean is at least 0.02, and no spacecraft has more unprotected time in danger.
  - **Z:** each of these two means is at least half of that on the older storms.
  - **W:** with the original limits and 15 min the interval lies above 0 and no spacecraft has more unprotected time.
  - **C:** every simulation comes within 0.02 of the best, and no payload runs in a protected mode.

## Result

| Limits | Restart | Conventional | Per pass | Gain [95 % interval] | 49 older storms | Mark | |
|---|---|---|---|---|---|---|---|
| a fifth | instant | 0.777 | 0.871 | **+0.093** [+0.060, +0.126] | +0.133 | G, Z | met |
| a fifth | 15 min | 0.774 | 0.822 | **+0.048** [+0.030, +0.066] | +0.069 | G, Z | met |
| original | 15 min | 0.923 | 0.938 | **+0.016** [+0.007, +0.024] | +0.032 | W | met |
| original | instant | 0.925 | 0.956 | +0.031 [+0.013, +0.050] | +0.062 | none, known before | |

**C is met.** In the 18 simulations with a storm the science is at most 0.0123 below the best, 12 of them reach it, and no payload runs in a protected mode. With February 2024 added, the simulations with the original limits and an instant restart keep 0.924 and 0.953 on the 14 storms, a gain of +0.029 [+0.011, +0.047] (13 storms before: +0.029 [+0.009, +0.050]). On the older storms these two numbers are 0.851 and 0.910. **On two storms the simulations with per pass end 0.005 lower,** 29 July 2023 and 19 November 2024: there is nothing to gain there, and the planner misses a little. In the simulations with a fifth of the limits all four storms gain, by 0.070 to 0.226 with an instant restart and 0.035 to 0.117 with 15 min.

1. **The gain holds, and it is smaller.** It is 0.70 and 0.69 of that on the older storms with a fifth of the limits, and half of it with the original ones. In the replay per pass is worse on no storm and leaves no spacecraft unprotected for longer.
2. **All 63 storms together** gain +0.124 [+0.106, +0.142] and +0.064 [+0.055, +0.073] with a fifth of the limits.

**Expected beforehand:** G and Z met with gains near 0.09 and 0.05, and W open with a gain near +0.015. All of this holds; W was met.

**Recount:** a separate script gives the same means, intervals and marks from the tables.

## Where the gain comes from

*Looked at after the result.* Science kept, conventional → per pass:

| Storm | Peak, pfu | Hours above 20 pfu | Original limits, instant | A fifth, instant | A fifth, 15 min |
|---|---|---|---|---|---|
| 16 Jul 2023 | 668 | 37 | 0.942 → 0.963 | 0.821 → 0.891 | 0.821 → 0.856 |
| 27 Jul 2023 | 166 | 34 | 0.992 → 0.992 | 0.860 → 0.918 | 0.857 → 0.888 |
| 27 Jan 2024 | 153 | 16 | 1.000 → 1.000 | 0.957 → 0.971 | 0.957 → 0.964 |
| 8 Feb 2024 | 208 | 95 | 0.935 → 0.966 | **0.570 → 0.754** | 0.562 → 0.665 |
| 21 Mar 2024 | 1 048 | 48 | 0.853 → 0.913 | 0.768 → 0.860 | 0.768 → 0.814 |
| 8 May 2024 | 221 | 88 | 0.988 → 0.995 | 0.691 → 0.818 | 0.676 → 0.743 |
| 6 Jun 2024 | 1 111 | 34 | 0.936 → 0.961 | 0.839 → 0.906 | 0.833 → 0.872 |
| 7 Oct 2024 | 3 298 | 41 | 0.809 → 0.889 | 0.785 → 0.876 | 0.785 → 0.823 |
| 25 Oct 2024 | 374 | 112 | 0.765 → 0.862 | **0.458 → 0.690** | 0.455 → 0.578 |
| 19 Nov 2024 | 150 | 24 | 1.000 → 1.000 | 0.876 → 0.931 | 0.876 → 0.903 |
| 30 Mar 2025 | 160 | 33 | 1.000 → 1.000 | 0.856 → 0.918 | 0.850 → 0.884 |
| 30 May 2025 | 706 | 22 | 0.970 → 0.984 | 0.906 → 0.947 | 0.906 → 0.926 |
| 9 Nov 2025 | 1 458 | 50 | 0.895 → 0.934 | 0.761 → 0.863 | 0.758 → 0.806 |
| 17 Jan 2026 | 39 231 | 55 | 0.860 → 0.926 | 0.735 → 0.844 | 0.732 → 0.780 |

(First day of each window.)

- **How long a storm lasts decides, not how strong it is.** With a fifth of the limits and an instant restart the gain follows the hours above 20 pfu closely (correlation 0.97). The two longest storms, February and 25 October 2024, had peaks of only 208 and 374 pfu. They bring a third of the whole gain. These storms had 49 h above 20 pfu on average, the older ones 69 h; the ratio, 0.7, is that of the gains.
- **Nothing to gain with the original limits** in July (27th) 2023, January 2024, November 2024 and March 2025: the conventional shutdown already loses at most 0.8 % there. With a fifth of the limits every storm gains.
- **May 2024** had the strongest magnetic disturbance (SYM-H −497 nT) but few protons. With the original limits it gains 0.007, with a fifth 0.127, and 0.067 with 15 min.
- **January 2026** had by far the highest peak, 39 231 pfu, and gains 0.066 with the original limits and 0.109 with a fifth, only a little more than the mean.

## What this means for a user

The better shutdown remains worth having in the present solar cycle, most of all for payloads with low limits, and at a restart of 15 min about half of it is left. To estimate the gain of a storm, look at how long it stays above the limit.

## Limits

- **14 storms.** The intervals are wide, and these storms were weaker than the older ones. Whether the coming ones will be is not known.
- **Not untouched storms.** Their flux and magnetic index served to test planners and forecasts, and 13 had shown a gain with the original limits.
- **Protons only.** The rule is not shown to be safe for heavy ions ([`HEAVY_IONS.md`](HEAVY_IONS.md)). Without the radiation belt. *(Added 2026-12-30, DL-252:)* with the belt and the wider closed zone the gain with a fifth of the limits is +0.081, and +0.036 with 15 min ([`RECENT_BELT.md`](RECENT_BELT.md)).
- **The science is that of 16 targets** with the best sharing. The simulations show how near the spacecraft come to it.

## Reproduce

    uv run python scripts/experiments/recent_gain.py --out <dir> --check --full --workers 4   # old storms
    uv run python scripts/experiments/recent_gain.py --out <dir> --test --workers 3
    uv run python scripts/experiments/recent_gain.py --out <dir> --test --full --workers 4
    uv run python scripts/experiments/dl246_recount.py

Files: [`recent_gain.csv`](recent_gain.csv), [`recent_gain_meta.json`](recent_gain_meta.json) (replay), [`recent_gain_full.csv`](recent_gain_full.csv), [`recent_gain_full_meta.json`](recent_gain_full_meta.json) (simulations). `tests/unit/test_recent_gain.py` decides the marks again from the tables.
