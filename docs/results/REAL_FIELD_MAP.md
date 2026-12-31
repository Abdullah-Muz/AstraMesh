# A danger zone drawn with the real magnetic field

> **Status:** recorded 2026-12-29 from clean commit `574518c` (`git_dirty: false`). Design and marks DL-224, outcome DL-225. **Two of the five marks failed, the safety mark among them, so the present rule stays and the simulator does not get this map.** With the real field the zone's edge is better placed, and a rule chosen on half of the storms works 4.5 points more of the time and keeps 0.023 more science at a fifth of the limits. On the storms it had not seen it left 0.11 % of the measured danger open at 10 pfu, where 0.05 % was allowed and the present rule leaves 0.02 %. Owner review pending.

## Question

The 5° margin and the 120 s guard around the danger zone cost more science than anything else a rule could change ([`SHUTDOWN_CEILING.md`](SHUTDOWN_CEILING.md)). They cover the errors of the modelled edge, which is placed with a tilted dipole. The source of the edge's constants used the full magnetic field. Does the full field allow a tighter rule that is still safe?

## Method

- **The map.** Invariant latitude from IGRF-14 instead of the dipole (`astramesh.dynamics.field_latitude`). The constants of the edge stay as they are.
- **Building storms:** the 26 large storms of even years. Margin and guard are the pair that clears the most satellite time with at most 0.01 % of the measured danger open at 10, 20, 50, 100 and 200 pfu.
- **A fair comparison.** The dipole's margin and guard are chosen in the same way, so that the map's part can be told from that of a less cautious rule.
- **Test storms:** the 18 large storms of odd years and the smaller storms of DL-207, on satellite files that had no part in the choice.
- **What is counted:** as in [`POLAR_CHECK.md`](POLAR_CHECK.md), and in the South Atlantic also every sample beyond L = 3 while the flux at geostationary orbit is 10 pfu or more. A first version counted those always; it was changed on the building storms, before any test file was read (DL-224).
- **Science:** the best assignment that sharing could reach on the 49 large storms, as in [`LOWER_LIMITS.md`](LOWER_LIMITS.md). The present rule and the baseline repeat their recorded values.

| Rule | Map | Margin | Guard | Time cleared, building storms |
|---|---|---|---|---|
| Present | dipole | 5° | 120 s | |
| Dipole, chosen again | dipole | 5° | 90 s | 49.0 % |
| **New** | real field | 5° | 60 s | 51.2 % |

## Result

| Mark, set before the test | Needed | Found | |
|---|---|---|---|
| **A** Danger left open, by set and limit | at most 0.05 % | large storms 0.109 % at 10 pfu, 0.081 % at 20, 0.034 to 0.048 % above; smaller storms 0.065 % at 10 pfu, 0.006 % or less above | **failed** |
| ... on any storm with 1 h of danger | at most 1 % | 0.50 % (large), 1.04 % (smaller) | **failed** |
| **E** Electron counts are the everyday belt: no more frequent in storms | storm share ≤ quiet share | 1.28 % against 0.46 % (large), 0.70 % against 0.34 % (smaller) | **failed** |
| **T** More time cleared than the present rule | 3 points | 4.5 points in both sets | met |
| **G** More science than the present rule | interval above 0 | +0.011 [+0.008, +0.014]; at a fifth of the limits +0.023 [+0.019, +0.027] | met |
| **M** More science than the dipole chosen again, at a fifth | interval above 0 | +0.010 [+0.007, +0.012] | met |

Danger left open on the 18 large test storms, in seconds, and its share:

| Limit | Danger measured | Present rule | Dipole, chosen again | New |
|---|---|---|---|---|
| 10 pfu | 961 h | 704 (0.020 %) | 2 560 (0.074 %) | 3 760 (0.109 %) |
| 20 pfu | 807 h | 368 (0.013 %) | 1 680 (0.058 %) | 2 352 (0.081 %) |
| 50 pfu | 571 h | 192 (0.009 %) | 800 (0.039 %) | 976 (0.048 %) |
| 100 pfu | 420 h | 144 (0.010 %) | 624 (0.041 %) | 656 (0.043 %) |
| 200 pfu | 318 h | 128 (0.011 %) | 464 (0.041 %) | 384 (0.034 %) |

Science kept, mean of 49 storms:

| Limits | Restart | Baseline | Present rule | Dipole, chosen again | New |
|---|---|---|---|---|---|
| used so far | none | 0.851 | 0.913 | 0.919 | 0.924 |
| | 15 min | 0.850 | 0.881 | 0.884 | 0.886 |
| a fifth | none | 0.683 | 0.817 | 0.830 | 0.840 |
| | 15 min | 0.680 | 0.749 | 0.755 | 0.757 |

1. **The present margin and guard earn their cost.** Loosened on half of the storms, the rule left about four times (dipole) and five times (real field) as much danger open on the others at 10 pfu. The dipole's new setting fails mark A as well.
2. **The choice did not carry over.** It allowed 0.01 % on the building storms and gave about ten times that on the large test storms at 10 pfu. A few storms decide such small shares, and the building storms did not contain them.
3. **The real field places the edge better all the same.** On the building storms the 5 % of edges nearest the equator lie 2.5° below the median, against 4.6° with the dipole. It buys 2.2 points of time over the dipole chosen in the same way, but part of that is paid for with more open danger at 10 to 50 pfu.
4. **The simulation alone would have missed this.** There the exposure is the same with every rule, because the modelled edge is taken as the truth. Only the satellites show the difference.
5. **Expected beforehand:** A, E, G and M met, T narrowly. A and E failed, and T was met easily.

## After the result: where the open danger lies

*(Descriptive, done with the result known; it changes no mark. `scripts/experiments/real_field_leftover.py`.)*

- **One storm carries most of it.** January 2005 has 2 592 of the 3 760 s. Without it the new rule leaves 0.040 % open at 10 pfu, and the present one 0.008 %. That is no reason to leave it out: the rule has to work in such a storm.
- **It lies far below the edge,** 7° to 13° in 90 % of the samples, mostly near L = 3, where the electron counts of the same storms lie too. In 2 176 of the 3 760 s the counts above 35 MeV are less than 0.3 of those above 16 MeV. Some of it may therefore be electrons that the 10 % filter lets through. This check cannot tell.
- **On the smaller storms 544 of the 608 s fall while the flux at geostationary orbit is below the 10 pfu that the satellite reports,** so solar protons are an unlikely source.
- **The electron counts** are 97 to 98 % in the south, mostly between 90° W and 45° E. On the building storms they were less frequent in storms than in quiet times, which is why mark E was expected to be met.

## Limits

- **The marks are stricter than those of DL-180,** which allowed 1 % and 5 %. The new rule would meet both. They were set where a new rule would stay near the present one, and that is what it did not do.
- **The large test storms were part of DL-181** with the dipole, so only their relation to the real field was new.
- **No third setting was tried.** Margins between the two rules may pass, but choosing one now would be tuning on the test storms. It needs storms that nothing here has seen. *(Added 2026-12-31:)* [`LEARNED_EDGE.md`](LEARNED_EDGE.md) tried a learned edge instead of another margin.
- As in [`POLAR_CHECK.md`](POLAR_CHECK.md): protons above 16 MeV at 840 km, 16-s averages, and upper values of the flux.

## Reproduce

    uv run python scripts/experiments/real_field_map.py --out <dir> --choose     # 5 min, 4 workers
    uv run python scripts/experiments/real_field_map.py --out <dir> --test       # 12 min
    uv run python scripts/experiments/real_field_map.py --out <dir> --science    # 20 min
    uv run python scripts/experiments/real_field_leftover.py --out <dir>         # 12 min

Files: [`real_field_map.csv`](real_field_map.csv) (test), [`real_field_map_choice.csv`](real_field_map_choice.csv), [`real_field_map_science.csv`](real_field_map_science.csv), each with its `_meta.json`, and [`real_field_map_open.csv`](real_field_map_open.csv) (every sample left open). The satellite files are those of DL-180 and DL-211.
