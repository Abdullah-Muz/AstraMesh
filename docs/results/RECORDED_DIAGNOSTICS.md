# Three explanations, now recorded

> **Status:** recorded 2026-12-22 from clean commit `4e39642` (`git_dirty: false`; 12 runs, 15 min on 2 workers). Design DL-146 (4). These explanations were first reported from unrecorded reruns (DL-124, DL-129). Here each is stated as hypotheses and measured from committed code. One storm (23 – 24 Mar 2024), planner B4, seed 1.

> **Current values (note, 2026-12-24, DL-159).** `recorded_diagnostics.json` was computed again from runs at the current code: no input of its verdicts changes ([`RERUN_CURRENT.md`](RERUN_CURRENT.md)). The text and tables below are as recorded; what changes on this page is listed under [Current values](#current-values-24-december-2026).

- **Reproduce:** `uv run --locked python scripts/experiments/recorded_diagnostics.py --out <dir> --workers 2`
- **Files:** [`recorded_diagnostics.json`](recorded_diagnostics.json), [`recorded_diagnostics_meta.json`](recorded_diagnostics_meta.json)
- **Added after an unrecorded preview:** the splits marked † below. They re-divide the same measurements and are not new hypotheses.

## Verdicts

| | Hypothesis | Verdict |
|---|---|---|
| D1a | All four spacecraft enter protection at the same tick, at every spacing | **Refuted as stated.** Their tolerances differ (50, 100, 100 and 200 pfu). † True for the two that share a tolerance. Each spacecraft's own entry tick is the same at every spacing, which may be what DL-129 meant |
| D1b | Each entry is the tick at which its own radiation input reaches the protect ratio | Confirmed |
| D1c | The measured flux reaches the tolerance 300 – 600 s before the input does | **Refuted for two of four:** 600 s (sc02) and 300 s (sc03) before, but 1 800 s after for sc00 and sc01, where the forecast warned early |
| D1d | Unprotected hazard occurs only with access between those two times | **Refuted as stated.** † True for hazard before the protective entry; three cases of 140 – 150 s start with a later crossing |
| D1e | Shifted 5 000 km back, the 20 km formation's leader has 140 s unprotected | Confirmed (140 s) |
| D2a | The STATUS count is the same with and without the re-sync | Confirmed |
| D2b | At 5 000 km QUIET the whole byte rise is the claims field | Confirmed (6 406 539 bytes, exactly) |
| D2c | The field costs 12 bytes plus 11 per task ID | **One byte too high** for a non-empty list: the format costs 12 bytes when empty, else 11 + 11 per ID. Fit: 11.02 + 11.00 |
| D2d | Mean claims per STATUS: 5.3 at 5 000 km, 1.33 at 20 km | Confirmed (5.32 and 1.34) |
| D3a | Every duplicate the re-sync adds at 2 000 km is sc00's task repeated by sc03 | Confirmed (112 of 112) |
| D3b | sc00 and sc03 never have line of sight at 2 000 km | Confirmed (sampled every minute) |
| D3c | At 5 000 km the re-sync adds no duplicates | Confirmed |

## D1: why trailing spacecraft are protected late (N5)

Entry times, in seconds from the start of the run, are the same at every spacing:

| Spacecraft | Tolerance (pfu) | Measured flux crosses | Input crosses = enters protection |
|---|---|---|---|
| sc00, sc01 | 100 | 215 100 | 213 300 |
| sc02 | 50 | 210 600 | 211 200 |
| sc03 | 200 | 225 600 | 225 900 |

Unprotected hazard:

| Formation | sc00 | sc01 | sc02 | sc03 |
|---|---|---|---|---|
| 20 km | 0 | 0 | 0 | 0 |
| 2 000 km | 0 | 0 | 420 s, before entry | 0 |
| 5 000 km | 0 | 140 s, later crossing | 280 s, before entry | 150 s, before entry |
| 20 km, shifted 5 000 km back | 140 s, later crossing | 150 s, later crossing | 560 s, before entry | 0 |

- **Spacing does not delay protection.** A spacecraft enters at the same moment wherever it is. What changes is whether it is inside the polar access region while its input lags the measured flux.
- **Position is what matters, not trailing.** Moving the tight 20 km formation back gives even its leader unprotected hazard.
- **The later crossing works the same way.** The flux dips and crosses 100 pfu again at 222 300 s; the input follows at 222 600 s. sc01 at 5 000 km is in access until 222 440 s, so all 140 s falls in that lag. (The crossing times come from the pinned storm series, not from this run's data file.)
- **Clarification of N5.** [`NEGATIVE_RESULTS.md`](NEGATIVE_RESULTS.md) calls all of this hazard "at onsets", meaning that each interval starts with its own hazard episode. That holds. But sc01's 140 s is not at the *storm's* onset: it starts 9 000 s after sc01 first entered protection, when sc01 was back in STORM_WATCH.

## D2: the re-sync's extra bytes at 5 000 km

| Run | STATUS messages | Bytes without claims | Bytes sent | Mean claims |
|---|---|---|---|---|
| 5 000 km QUIET, B4 | 92 084 | 25 331 559 | 25 331 559 | – |
| 5 000 km QUIET, B4 + re-sync | 92 084 | 25 331 559 | 31 738 098 | 5.32 |
| 20 km QUIET, B4 | 92 084 | 25 332 344 | 25 332 344 | – |
| 20 km QUIET, B4 + re-sync | 92 084 | 25 332 344 | 27 714 976 | 1.34 |

The re-sync costs more in a spread formation because each spacecraft has more upcoming tasks of its own to list. The cost per listed task is set by the message format and does not change. D2a and D2b also hold in the 5 000 km baseline arm (100 116 messages; a rise of 6 056 194 bytes).

## D3: the re-sync's added duplicates at 2 000 km

| Arm | B4 | B4 + re-sync | Added |
|---|---|---|---|
| QUIET | 49 | 65 | 16 |
| Baseline | 15 | 111 | 96 |

All duplicates, including those plain B4 already makes, are tasks sc00 completed and sc03 repeated. That is the only pair without line of sight at 2 000 km.

At 5 000 km three pairs lack line of sight (sc00–sc02, sc00–sc03 and sc01–sc03) and there are no duplicates at all. There, no task has windows on more than one spacecraft ([`spread_runs.csv`](spread_runs.csv)), so there is nothing to repeat.

## Limits

- D1 covers 6 h before to 12 h after the storm onset. For the three recorded spacings the totals equal the whole-run totals; the shifted formation has no whole-run value.
- One storm, one seed and one planner. The timings are this storm's; the mechanism is shown only here.
- D3 shows who repeats what, and that the two cannot see each other. It does not trace which message would have prevented each repeat.

## Current values (24 December 2026)

From the rerun at the current code (DL-159, DL-163). Rows not listed here did not change.

| Where | Recorded | Current |
|---|---|---|
| D2, 5 000 km baseline arm | 100 116 messages; 6 056 194 more bytes | 99 976; 6 037 366 |

No other quoted count or time changes, and no verdict.
