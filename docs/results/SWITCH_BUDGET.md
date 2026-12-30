# How many switch-ons does per-pass protection need?

> **Status:** recorded 2026-12-29 from clean commit `46b5719` (`git_dirty: false`; 49 storms, 5 full simulations). Design and marks DL-222, outcome DL-223. **Both marks are met. Per-pass protection switches a payload on 99 times per storm, but in this scenario only about a tenth of that is needed. In the simulations 9 % of the switch-ons were followed by an observation. With the best choice of stretches, 4 switch-ons a day keep all of the science, 2 keep 91 % of the gain and 1 keeps 60 %.** This rests on few targets: a payload that observes all the time would need them all. Owner review pending.

## Question

With limits near those at which a real payload was switched off, per-pass protection switches each payload on about 99 times per storm, against 1.5 times with the baseline. The model charges nothing for that, but it wears a real payload. How many of these switch-ons are needed, and what is left with fewer?

## Method

All with a fifth of the radiation limits (20 / 20 / 10 / 40 pfu), as in [`LOWER_LIMITS.md`](LOWER_LIMITS.md).

- **Needed switch-ons:** the five recorded per-pass simulations (B3 + timeout, instant restart) were repeated. Every switch-on was checked for an observation before the next switch-off. Without one, the payload could have stayed off and the science would be the same.
- **Budget:** on the 49 past storms, the most science that sharing could reach if every spacecraft may switch on at most 1, 2, 4 or 8 times a day, with an instant restart and with a warm-up of 15 min. An integer program chooses the stretches and knows the whole storm, so this is **an upper bound for any rule**.
- **Counting:** a day is 24 h from the start of the storm window. A payload that is on at that start has not been switched on. The baseline has no budget.
- **Check before any result was read:** without a budget the science equals the recorded best assignment of [`RESTART_TIMES.md`](RESTART_TIMES.md) on every storm. The simulations have their recorded utility and configuration hash.
- **Marks, set before the runs:**
  - **N:** in the five simulations together, at most 25 % of the switch-ons are followed by an observation.
  - **B:** with 8 switch-ons a day and an instant restart, the mean gain over the baseline is at least 0.9 of the gain without a budget.

## Result

**In the simulations,** 215 of 2 319 switch-ons (9.3 %) were followed by an observation: 11 per spacecraft and storm instead of 116. The planner did not try to save any.

| Storm | Switch-ons, four spacecraft | Followed by an observation |
|---|---|---|
| Nov 1997 | 430 | 41 |
| Aug 2001 | 275 | 27 |
| Oct 2003 | 526 | 47 |
| Jan 2012 | 623 | 55 |
| Sep 2017 | 465 | 45 |

**With a budget,** mean of 49 storms, best choice:

| Switch-ons a day, at most | Gain over the baseline [95 % interval] | Share of the gain | Gain with a 15 min warm-up | Share |
|---|---|---|---|---|
| 1 | +0.081 [+0.068, +0.093] | 60 % | +0.044 [+0.038, +0.051] | 65 % |
| 2 | +0.121 [+0.103, +0.140] | 91 % | +0.068 [+0.058, +0.079] | 99.5 % |
| **4** | +0.133 [+0.112, +0.154] | **100 %** | +0.069 [+0.058, +0.079] | 100 % |
| **8** | +0.133 [+0.112, +0.154] | **100 %** (mark: 90 %) | +0.069 [+0.058, +0.079] | 100 % |
| No budget | +0.133 [+0.112, +0.154] | 100 % | +0.069 [+0.058, +0.079] | 100 % |

**Marks:** both are met.

1. **Four a day lose nothing on any of the 49 storms.** Two a day lose at most 0.039 on one storm. Even with one a day no storm falls below the baseline, and the gain is useful (at least 0.02).
2. **The fewest switch-ons that keep all of the science are 6.7 per spacecraft and storm** (at most 14.5 on one storm), 7 % of what the present rule makes. With a warm-up of 15 min it is 4.9.
3. **In a year:** in 2001, the worst, the present rule switches each payload on 952 times over the storms studied. 67 would do.
4. **The simulated team needs 11 where the best choice needs about 7,** without hindsight and without trying.

**Expected beforehand:** both marks met, 10 to 20 % of the switch-ons needed, 0.6 to 0.8 of the gain left with 4 a day, and 2 a day still useful. The need is slightly lower than expected (9.3 %), and 4 a day keep far more than expected. N was likely from the start: DL-221 had counted 9 554 possible observations in 19 482 clear stretches, over four spacecraft that mostly see the same targets.

## What this means for a user

- **Switch on for an observation, not for a clear track.** With an instant restart the payload can wait until its next observation is due. That needs no forecast beyond the present rule and costs no science. A slow payload must know its next observation one warm-up ahead; that was not simulated.
- **Wear is then a weaker argument against per-pass protection** for payloads with few targets: some ten switch-ons a storm instead of a hundred.
- **It does not help a payload that observes all the time,** such as a monitor or a mapper. There every clear stretch has something to observe, and each one left out is lost. *(Added 2026-12-29:)* [`ALWAYS_ON.md`](ALWAYS_ON.md) counts such a payload: 4 a day keep 18 % of its gain, but four satellites that see the same ground can take turns and keep 99.8 % with 8 a day each (DL-231).

## Limits

- **The number depends on the targets.** This scenario has 16 regions and about 345 observations of 60 s in 8 days for the whole team. More targets need more switch-ons; how many was not tested.
- **The budget results know the whole storm.** A rule on board would have to choose without knowing its end or the later path of the edge, and would keep less. *(Added 2026-12-30:)* rules that choose on board were tested in [`ONLINE_SWITCHING.md`](ONLINE_SWITCHING.md) (DL-238). With 4 a day they keep 99.8 % of this gain with an instant restart and 99.5 % with 15 min, if the satellites are in contact. **With 2 a day and 15 min the number here is not reached dependably:** the mean is 94 % of the gain instead of 99.5 %, and one of 21 storms falls below the baseline.
- **Only switch-ons are counted.** How much wear one causes, and whether staying on longer would be worse, is not modelled.
- **Switching on only when needed is not an option in the simulator.** It was counted afterwards on runs in which the payload was on for every clear stretch.
- **The limits of [`LOWER_LIMITS.md`](LOWER_LIMITS.md) apply,** without the radiation belt. The 49 storms were used before. One seed, five storms in full simulation.

## Reproduce

    uv run python scripts/experiments/switch_budget.py --out <dir> --workers 5             # 49 storms
    uv run python scripts/experiments/switch_budget.py --out <dir> --full --workers 2      # 5 simulations

Files: [`switch_budget.csv`](switch_budget.csv), [`switch_budget_meta.json`](switch_budget_meta.json) (budget), [`switch_budget_full.csv`](switch_budget_full.csv), [`switch_budget_full_meta.json`](switch_budget_full_meta.json) (simulations). `tests/unit/test_switch_budget.py` decides the marks again from the two tables.
