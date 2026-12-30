# Live trial: predictions saved before the storm

> **Status:** started 2026-12-30 at 03:49 UTC, **no result yet**. Design and marks DL-234, committed before the first prediction (`d6fc2ea`). The log is on the branch [`live-trial`](https://github.com/Abdullah-Muz/AstraMesh/tree/live-trial). It ends with the fifth storm that brings an hour of measured danger, or on 31 December 2027. Owner review pending.

## Question

Every test so far looked back at storms that were already over. Does the per-pass rule also hold when its predictions are saved first and the storm comes afterwards?

It is also the first fair test of a repair. In [`RECENT_STORMS.md`](RECENT_STORMS.md) the rule failed its marks as registered, because the archive had filed counts under the wrong satellite. The filter that removes them was written with the failure known. Here it is fixed beforehand.

## What is saved

A scheduled job on GitHub reads two public feeds of NOAA and adds to the log:

- **What NOAA said:** the protons above 10 MeV measured by GOES, and the storm index Dst of NOAA's Geospace model, each every 5 minutes, with the time at which the log first saw them.
- **What the rule predicts:** the magnetic latitude below which a payload may work, and until when that holds. This is today's rule, with its margin of 5° and its guard time of 120 s. *(Added 2026-12-30, DL-250:)* the score against the satellites counts 8 samples of 16 s, 128 s. The marks stay as they are; the result with 112 s will be given beside them, without a mark.

Nothing in the log is changed later. If NOAA corrects a value, a new line is added.

**GitHub starts jobs late.** In December 2026 it ran a six-hourly job of this project two or three times a day. So every prediction ends 3 hours after its last reading. After that the most cautious limit holds, the one the rule uses without any reading.

## What is tested

A storm counts if the live flux reaches 10 pfu after the log began. A few days after it ends, the counts of MetOp-01 and MetOp-03 show where protons really were, and the rule is scored in two versions:

- **Live:** as a satellite with the live feed would use it, with the newest reading at every moment.
- **Committed:** with nothing but the saved predictions, each from 5 minutes after its run.

| Mark | Version | Needed |
|---|---|---|
| **A** | live | At each of 10, 20, 50, 100 and 200 pfu at most 1 % of the measured danger lies where the rule allows work, and at most 5 % in any storm with an hour of danger |
| **S** | live | The same with 0.05 % and 1 % |
| **C** | committed | As A |

Marks A and C are read at limits with at least 1 hour of danger over all storms, and S at limits with at least 10. With less, one 16-second sample would decide. A mark without such a limit is undecided, not met. Each storm is published when it is scored, whatever it shows. The marks are read once, at the end. If one storm breaks the limit for a single storm, that mark has failed at once.

Reported without a mark: the danger before the storm alarm, which every kind of shutdown lets through, and the result with the counts that look like electrons.

## Rehearsal on known storms

The whole path, from the feeds to the marks, was run on the 14 storms of 2023 – 2026 with their recorded flux and magnetic index in place of the live feeds. **This tests the machinery and not the rule,** which had met these storms before.

Recorded from clean commit `d6fc2ea` ([`live_trial_rehearsal.csv`](live_trial_rehearsal.csv)), MetOp-01 and MetOp-03 together. Danger left open, of 209.5 h measured at 10 pfu and 160.6 h at 20 pfu:

| Version | 10 pfu | 20 pfu | 50 pfu and more | Time cleared for work |
|---|---|---|---|---|
| Live | 0 s | 0 s | 0 s | 47 % |
| Committed, a run every hour | 32 s | 16 s | 0 s | 46 % |
| Committed, three runs a day | 0 s | 0 s | 0 s | 36 % |

All marks would be met. The danger measured is that of DL-229 for the same satellites, to the second. Fewer runs make the committed version more cautious, because the predictions expire: it loses working time and not safety. Before the storm alarm, 448 s of danger at 10 pfu and 960 s at 20 pfu were met, by any kind of shutdown. With the counts that look like electrons, the live version leaves 1 568 s open at 10 pfu, as [`RECENT_STORMS.md`](RECENT_STORMS.md) discusses.

## Limits

- **The storm index is a model's, not a measurement.** NOAA computes it from the solar wind, about 20 minutes ahead. In the week before the start it read 11 nT lower than the measured index in the median, which makes the rule more cautious, and up to 25 nT higher in single hours. How it does in a severe storm is part of what is tested. The measured Dst of Kyoto is not used, because its terms ask for permission before publication.
- **Storms may not come.** The Sun is past its maximum. No storm means no result.
- **Two satellites at about 830 km,** both long past their design life, protons above 16 MeV, 16-second averages, and the South Atlantic left out as in [`POLAR_CHECK.md`](POLAR_CHECK.md). It does not test the simulated height. *(Added 2026-12-30:)* the limits are for protons above 10 MeV; on past storms [`TEN_MEV_CHECK.md`](TEN_MEV_CHECK.md) measures the danger there. The marks of this trial stay as published, above 16 MeV.
- **No science is computed,** only safety.
- **GitHub may stop the job:** it does so after 60 days without activity in the repository. NOAA's feeds reach back 7 days, so a longer gap loses data for good.

## Repairs

- **2026-12-30 (DL-239), before any storm:** an audit found two faults in the program around the rule. A file that the archive was still filling could be scored as if it were whole; now nothing is scored until both satellites' files reach the end of each day, unless told that the archive will not add to them. And a change in the format of NOAA's feeds would have ended the log without an error; now the job fails visibly. The rule, the marks, the scoring and what is logged are unchanged.

## Reproduce

    git worktree add ../trial live-trial
    uv run python scripts/live/live_trial.py --log ../trial/log --storms
    uv run python scripts/live/live_trial.py --log ../trial/log --score <dir>
    uv run python scripts/live/live_trial.py --rehearse <dir> --workers 4

The job is `.github/workflows/live-trial.yml`. `tests/unit/test_live_trial.py` holds the rule, the marks and the log to this page.
