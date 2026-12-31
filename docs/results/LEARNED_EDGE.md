# Can a learned edge of the danger zone beat the fixed margin?

> **Status:** recorded 2026-12-31 from clean commits `104a764` (choice), `9025e9c` (science on old storms), `d4cd31a` (test) and `090e8b5` (closer look). Design and marks DL-255, outcome DL-256. **Three of the four marks are met; the mark for being worth having is missed, so the present rule stays and the simulator does not get this one.** On the 14 storms since July 2023 the learned rule clears 49.0 % of the storm time where today's clears 44.5 %, and leaves none of 369 h of measured proton danger open. In science that is only +0.009. **It also opens places where counts that look like electrons are met: 8 608 s against 272 s.** Owner review pending.

## Question

Today a payload may work 5° below a modelled edge that knows only one magnetic index, with 120 s either side. That margin costs more science than anything else a rule could change ([`SHUTDOWN_CEILING.md`](SHUTDOWN_CEILING.md)). A tighter rule made by hand failed its safety mark ([`REAL_FIELD_MAP.md`](REAL_FIELD_MAP.md)), and none of 90 simple rules beat today's at equal safety ([`RECENT_STORMS.md`](RECENT_STORMS.md)). Can a model that learns the edge from satellite crossings do it?

![Map seen from above the North Pole on 11 May 2024 at 09:20 UTC. The model's chance of danger forms a red ring over northern Europe and North America. Beside it the storm readings, the top of one decision tree and the result of the test](../media/learned_edge_may_2024.png)

*The model in the storm of May 2024, one of the 14 test storms. Red: its chance of meeting 10 pfu or more. Blue: where the learned rule stops work. Amber: today's rule. Dots: measured by polar satellites in the 50 min before. An illustration, not evidence. [Animation and details](../media/README.md#the-machine-learning-model)*

How it reaches one decision, from the inputs to the output: [picture and video](../media/README.md#how-the-model-decides).

## Method

- **Model:** 250 gradient boosted trees give the chance that a polar satellite meets 10 pfu or more. Inputs: latitude below the modelled edge (real field and dipole), place, magnetic local time, and SYM-H, AE and the flux at geostationary orbit with their recent course, all 10 min late as on board. The chance can only rise with latitude and with the flux.
- **Training:** 1.5 million samples of 102 storms of 1998 to 2014. Counts that look like electrons were left out.
- **Judging on old storms:** ten folds by whole storms, storms within 30 days together. Every storm is judged by a model that has not seen it.
- **The rule:** work where the chance stays below 1 %, at least 3° below the modelled edge, within 60 s either side. The wider zone over the South Atlantic ([`WIDER_ZONE.md`](WIDER_ZONE.md)) and the belt map are closed for both rules.
- **On board:** the model is a table of plain numbers ([`learned_edge.json`](../../configs/data/learned_edge.json), 0.5 MB) and needs no machine learning library. It gives the library's values to within rounding.
- **Test, once:** the 14 storms since July 2023, with the satellites and files of [`RECENT_ZONE.md`](RECENT_ZONE.md). The marks were published before these files were read with the model.

## How the rule was found

1. **The first answer was no.** Counted as in earlier studies, the best learned rule that leaves no more danger open than today's cleared 45.8 % of the storm time, and today's 46.4 %.
2. **Then the South Atlantic was closed for both rules.** Most of what the model left open lay near it. This step was taken after the first answer was known. The learned rule then clears 50.6 %, today's 45.0 %, and the best fixed margin in the real field 47.1 %.
3. **A weak spot appeared.** A setting chosen without the storm of July 2012 left 7.7 % of its danger open: in a weak storm the model takes the pole for half safe. The limit of 3° was added for that.
4. **A reserve was kept.** The rule fixed for the test clears 49.6 % on the old storms and leaves 368 s open at 10 pfu, where today's leaves 672 s. A bolder one would have cleared 50.2 %.

## Result

| Mark, set before the test | Needed | Found | |
|---|---|---|---|
| **A** Proton danger left open, at 10 to 200 pfu | at most 0.05 %, and 1 % on any storm | 0 s of 369 h | met |
| **T** More storm time cleared than today | 3 points | 4.5 points (49.0 % against 44.5 %) | met |
| **G** More science, a fifth of the limits | interval above 0 | instant +0.009 [+0.003, +0.016]; 15 min +0.0024 [+0.0001, +0.0047] | met, with 15 min barely |
| **W** Worth having | +0.02, instant | +0.009 | **missed** |

Science kept, mean over the storms:

| Storms | Restart | Conventional | Today's rule | Learned | Learned minus today |
|---|---|---|---|---|---|
| 14 since 2023 | instant | 0.738 | 0.819 | 0.829 | +0.009 |
| | 15 min | 0.686 | 0.722 | 0.724 | +0.002 |
| 49 older | instant | 0.650 | 0.764 | 0.774 | +0.010 |
| | 15 min | 0.605 | 0.654 | 0.656 | +0.002 |

1. **A learned edge can be trusted for protons on storms it has not seen,** as far as 14 storms can show. The hand-made rule could not.
2. **It gains little science.** On the simulated orbit it adds 2.2 h (recent) and 2.8 h (older storms) to about 150 h in which a payload may work in a storm week. Two of the 14 storms gain 0.02 or more, two lose a little.
3. **Expected beforehand:** A, T and G met, G with 15 min doubtful, W missed. So it was.
4. **Left out beforehand:** NOAA-15 has nothing open with either rule. NOAA-18 in its last days has one sample of 16 s open with both, a corrupted value known from DL-229.

**Recount:** shares, cleared time and gains, summed again from the tables without the study's code, are the same.

## The catch: electrons

*Looked at after the result, without a mark.* The marks count protons, as the project's limits do. With every count taken as radiation, the learned rule leaves far more open:

| Limit | Everything measured | Open, today's rule | Open, learned rule |
|---|---|---|---|
| 10 pfu | 686 h | 272 s (0.01 %) | **8 608 s (0.35 %)** |
| 20 pfu | 489 h | 160 s | 2 992 s (0.17 %) |
| 50 pfu | 272 h | 144 s | 688 s (0.07 %) |
| 200 pfu | 61 h | 144 s | 224 s (0.10 %) |

Nearly all of it lies at L = 2.5 to 4, the inner part of the outer electron belt, and it is the same on the old storms (70 512 s against 1 136 s). Today's wide margin keeps payloads out of there without meaning to. **With electrons counted the learned rule would miss mark A at every limit,** and today's at 200 pfu alone (0.07 %). For an instrument that electrons disturb it is not a safe choice as it stands.

**A shorter guard:** with both guards one sample shorter, so that they are no longer than the simulator's, the learned rule still leaves no proton danger open and today's 16 s. While SYM-H is −150 nT or less, nothing is open with either rule, electrons included.

## Limits

- **The 14 storms were not untouched.** Earlier checks of today's rule and of the zone had used them. Only new storms can fully confirm the result.
- **No second setting was tried** on them, and none should be.
- **Not at the simulated height:** protons above 16 MeV at about 830 km, 16-s averages.
- **The simulated science cannot show a safety fault,** because it takes the modelled edge as true.
- **Protons only.** Heavy ions reach other places ([`HEAVY_IONS.md`](HEAVY_IONS.md)).

## Reproduce

    uv run python scripts/experiments/edge_samples.py --out <cache> --workers 6                        # 10 min
    uv run python scripts/experiments/edge_model.py --cache <cache> --out <dir> --choose --workers 4   # 10 to 25 min
    uv run python scripts/experiments/edge_model.py --out <dir> --science old --workers 5              # 40 min
    uv run python scripts/experiments/edge_model.py --out <dir> --test --workers 5                     # 15 min
    uv run python scripts/experiments/edge_model.py --out <dir> --science recent --workers 5           # 15 min
    uv run python scripts/experiments/edge_model_after.py --cache <cache> --out <dir> --workers 6      # 15 min

Files: [`learned_edge_choice.csv`](learned_edge_choice.csv), [`learned_edge_science_old.csv`](learned_edge_science_old.csv), [`learned_edge_test.csv`](learned_edge_test.csv), [`learned_edge_science_recent.csv`](learned_edge_science_recent.csv), [`learned_edge_after.csv`](learned_edge_after.csv), each with its `_meta.json`, and [`learned_edge_shells.csv`](learned_edge_shells.csv). `tests/unit/test_edge_model.py` decides the marks again from the tables.
