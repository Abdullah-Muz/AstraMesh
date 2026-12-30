# Live trial: predictions saved before the storm

> **Status:** started 2026-12-29, **no result yet**. Design and marks DL-234. The log is on the branch [`live-trial`](https://github.com/Abdullah-Muz/AstraMesh/tree/live-trial). It ends with the fifth storm that brings an hour of measured danger, or on 31 December 2027. Owner review pending.

## Question

Every test so far looked back at storms that were already over. Does the per-pass rule also hold when its predictions are saved first and the storm comes afterwards?

It is also the first fair test of a repair. In [`RECENT_STORMS.md`](RECENT_STORMS.md) the rule failed its marks as registered, because the archive had filed counts under the wrong satellite. The filter that removes them was written with the failure known. Here it is fixed beforehand.

## What is saved

A scheduled job on GitHub reads two public feeds of NOAA and adds to the log:

- **What NOAA said:** the protons above 10 MeV measured by GOES, and the storm index Dst of NOAA's Geospace model, each every 5 minutes, with the time at which the log first saw them.
- **What the rule predicts:** the magnetic latitude below which a payload may work, and until when that holds. This is today's rule, with its margin of 5° and its guard time of 120 s.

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

It met every mark when it was first run, on an earlier version that used hourly means. The recorded run follows from a clean commit.

## Limits

- **The storm index is a model's, not a measurement.** NOAA computes it from the solar wind, about 20 minutes ahead. In the week before the start it read 11 nT lower than the measured index in the median, which makes the rule more cautious, and up to 25 nT higher in single hours. How it does in a severe storm is part of what is tested. The measured Dst of Kyoto is not used, because its terms ask for permission before publication.
- **Storms may not come.** The Sun is past its maximum. No storm means no result.
- **Two satellites at about 830 km,** both long past their design life, protons above 16 MeV, 16-second averages, and the South Atlantic left out as in [`POLAR_CHECK.md`](POLAR_CHECK.md). It does not test the simulated height.
- **No science is computed,** only safety.
- **GitHub may stop the job:** it does so after 60 days without activity in the repository. NOAA's feeds reach back 7 days, so a longer gap loses data for good.

## Reproduce

    git worktree add ../trial live-trial
    uv run python scripts/live/live_trial.py --log ../trial/log --storms
    uv run python scripts/live/live_trial.py --log ../trial/log --score <dir>
    uv run python scripts/live/live_trial.py --rehearse <dir> --workers 4

The job is `.github/workflows/live-trial.yml`. `tests/unit/test_live_trial.py` holds the rule, the marks and the log to this page.
