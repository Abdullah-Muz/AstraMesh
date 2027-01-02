# A model that learns from every new storm

> **Status:** rehearsal recorded 2027-01-02 from clean commit `16d3f89`, weekly job started the same day, **no new storm yet**. Design and marks DL-276, outcome DL-277. **Two of three marks are met. Learning from new storms is as safe as the first model, and it has not been shown to help:** on 13 later storms the error did not fall. Owner review pending.

## Question

The learned edge of the danger zone ([`LEARNED_EDGE.md`](LEARNED_EDGE.md)) was fitted once, on 102 storms of 1998 to 2014. Does it get better if it is fitted again after every new storm, and does it stay safe?

## Method

1. **Judge first.** When a storm is over, the model as it stands is scored on it. It has not seen this storm.
2. **Then learn.** The storm's samples are added to the training data and the model is fitted again on all of them. Inputs, settings and the rule stay as they were: a payload may work where the chance of danger is below 1 %, at least 3° from the modelled edge, within 60 s either side.
3. **Rehearsal, once:** the 14 storms since July 2023 in order of time. The model starts from the 102 old storms, and each storm meets the version that has learned from all earlier ones. Beside it stand the first model, which never learns, and today's fixed rule.

The first model and today's rule give the recorded numbers of DL-256 in every row. The repeated fit on the 102 old storms gives the first model exactly.

## Result

| Mark, set before the run | Needed | Found | |
|---|---|---|---|
| **A** Proton danger left open, at 10 to 200 pfu | at most 0.05 %, and 1 % on any storm | 0 s of 369 h | met |
| **B** Smaller error on later storms | interval below 0 | +0.0018 [−0.0012, +0.0047] | **missed** |
| **T** No storm time lost against the first model | at most 0.5 points | 49.05 % against 49.01 % | met |

*Error: log loss of the chance of 10 pfu or more, learning model minus first model, 13 storms; lower is better.*

| Storm | Danger measured | Error, first model | Error, learning model |
|---|---|---|---|
| 2023-07-16 | 2.0 h | 0.0708 | 0.0708 *(still the first model)* |
| 2023-07-27 | 2.2 h | 0.0365 | 0.0355 |
| 2024-01-27 | 6.5 h | 0.0893 | 0.0896 |
| 2024-02-08 | 88.3 h | 0.1195 | 0.1243 |
| 2024-03-21 | 24.4 h | 0.0663 | 0.0668 |
| 2024-05-08 | 82.0 h | 0.0918 | 0.0893 |
| 2024-06-06 | 39.7 h | 0.0721 | 0.0766 |
| 2024-10-07 | 23.4 h | 0.0941 | 0.0909 |
| 2024-10-25 | 34.5 h | 0.0427 | 0.0421 |
| 2024-11-19 | 27.1 h | 0.1188 | 0.1259 |
| 2025-03-30 | 0.2 h | 0.0537 | 0.0611 |
| 2025-05-30 | 0.8 h | 0.0465 | 0.0395 |
| 2025-11-09 | 33.2 h | 0.1457 | 0.1561 |
| 2026-01-17 | 4.1 h | 0.0559 | 0.0585 |

1. **Learning changes little.** The 14 storms add 265 thousand samples to 1.5 million. The learning model does better on 5 of 13 storms and worse on 8; the interval includes zero.
2. **It is as safe as before.** Neither the learning model, nor the first one, nor today's rule leaves any measured proton danger open.
3. **The catch stays.** With counts that look like electrons included, the learning model leaves 8 784 s open at 10 pfu, the first 8 608 s and today's rule 272 s.
4. **Expected beforehand:** A and T met, B open. So it was.

## The weekly job

As decided before the run, a missed mark B does not stop it. Since 2 January 2027 a job on GitHub looks every Monday for storms in the log of the [live trial](LIVE_TRIAL.md). It learns from one once it is over and its data are complete: the protons of MetOp-01 and MetOp-03 from NOAA, and SYM-H and AE from NASA OMNI, which takes some weeks. The branch [`learned-model`](https://github.com/Abdullah-Muz/AstraMesh/tree/learned-model) holds the model as it stands, all its training samples, and one line for each storm with how the model did on it **before** it learned from it.

- **It starts from 116 storms:** the 102 old ones and the 14 of the rehearsal.
- **Nothing uses it.** The simulator keeps the fixed rule. The live trial tests that rule too, and its marks and scoring are not touched.
- **The data path was checked** on one day of a known storm, 19 January 2026: files fetched as the job does give the same inputs as the recorded series.

## Limits

- **Not untouched storms.** The 14 storms had been read with the first model and today's rule before. Only the weekly job tests on new ones.
- **Few new storms are likely.** The Sun is past its maximum. Without a storm the model does not change.
- **Two ageing satellites.** If MetOp-01 and MetOp-03 stop, so does the learning.
- **No extra weight for new storms, and no other setting, was tried.** That might change mark B, and would need its own test.
- **Protons above 16 MeV at about 830 km.** Not the simulated height, not heavy ions, and no protection against electrons.

## Reproduce

    uv run python scripts/experiments/edge_samples.py --out <cache> --workers 6                  # 10 min
    uv run python scripts/live/learn.py --rehearse <out> --cache <cache> --workers 5             # 15 min
    uv run python scripts/live/learn.py --state <dir> --begin <out>                              # the first state
    uv run python scripts/live/learn.py --state <dir> --log <log of the live trial>              # the weekly job

Files: [`learning_storms.csv`](learning_storms.csv), [`learning_rehearsal.csv`](learning_rehearsal.csv) and [`learning_rehearsal_meta.json`](learning_rehearsal_meta.json). The job is `.github/workflows/learn.yml`. `tests/unit/test_learn.py` decides the marks again from the tables.
