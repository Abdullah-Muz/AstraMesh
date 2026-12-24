# Quick check: could spacecraft on other orbits cover the science lost in a storm?

> **Status:** recorded 2026-12-24 from clean commit `f0f423f` (`git_dirty: false`; 96 single-spacecraft runs, about 10 min on 8 workers, interrupted once and resumed). Design and outcome DL-169. **Verdict: no-go** by the rule fixed before the first run, so no mixed-orbit simulator was built. Owner review pending.

## Question

The four spacecraft studied so far share one orbit, so a storm takes most of them out of work at the same time. Spacecraft at low inclination never reach the region where storm protons arrive. Could they take over what the polar ones lose?

## Method

- **No planner is run.** Each spacecraft is simulated alone on the six held-out storms (baseline protection, limit 100 pfu unless named) for its positions, observation slots and protection modes. The rest is counting (`scripts/experiments/orbit_mix_check.py`).
- **The goal differs from the earlier studies.** There, a task is one pass of the formation, which a spacecraft on another orbit cannot repeat. Here a goal is one observation of a region in each fixed 6 h slot (3 h and 12 h as sensitivity), worth the region's priority.
- **Static:** each goal has a holder, in equal shares among the spacecraft that can observe it, and only the holder may do it. **Reactive:** if the holder is protected, another may do it, on a pass that starts after a radio contact with the holder since it stopped work (line of sight, 6 000 km). **Bound:** any spacecraft that is free does it, with no radio needed.
- **Rule, fixed before the first run:** go if in the primary layout, on the mean of the six storms, reaction recovers at least half of the static loss and adds at least 0.05 retention.

## Result

Retention is the value observed in the storm run over the value observable without protection; means over six storms, 6 h goals.

| Layout | Value without protection | Static | Reactive | Bound | Reactive − static |
|---|---|---|---|---|---|
| One polar orbit, equal limits | 916 | 0.820 | 0.820 | 0.820 | +0.000 |
| One polar orbit, limits 100 / 100 / 50 / 200 pfu (as studied so far) | 916 | 0.822 | 0.879 | 0.879 | +0.057 |
| Four polar planes | 1 758 | 0.817 | 0.819 | 0.835 | +0.002 |
| Two polar, two at 30° | 1 765 | 0.883 | 0.897 | 0.929 | +0.014 |
| **Two polar, two at 40° (primary)** | 1 750 | 0.880 | 0.894 | 0.923 | +0.014 |
| Two polar, two at 50° | 1 730 | 0.870 | 0.884 | 0.907 | +0.014 |
| As primary, other starting positions (b) | 1 745 | 0.880 | 0.900 | 0.923 | +0.020 |
| As primary, other starting positions (c) | 1 750 | 0.880 | 0.893 | 0.924 | +0.012 |

1. **The rule is not met.** In the primary layout reaction adds 0.014 (rule: 0.05) and recovers 12 % of the loss (rule: 50 %).
2. **Radio is not the only reason.** Even the bound adds only 0.043, 36 % of the loss.
3. **Where the static loss of 0.120 goes:** 0.054 are goals that only the holder can observe in that slot; 0.023 have another spacecraft in reach, but none free; 0.028 could be done, but the news arrives too late or not at all; 0.014 are recovered.
4. **Other orbits help without any coordination.** The static schedule keeps 0.880 in the primary layout and 0.820 in one polar orbit, because two of the four are never protected. Spreading over planes of either kind also nearly doubles the goals that can be observed, from 916 to about 1 750.
5. **Different limits do more for coordination than different orbits:** +0.057 in the formation as studied.

**Sensitivity.** The primary gain is +0.008 with 3 h goals and +0.023 with 12 h goals. With 12 h goals the bound adds 0.062 and recovers 49.9 % of the loss, so even goals that loose with perfect knowledge just miss the rule. A 2 000 km link removes the gain in the primary layout.

**Check against the full simulation.** The formation as studied gives 0.822 static and 0.879 reactive here; the recorded planners gave 0.8175 (B0) and 0.877 (B3 + timeout, B4) on the same storms ([`STORM_FOLLOWUPS.md`](STORM_FOLLOWUPS.md)). The goals differ, so this is a plausibility check, not a match.

## Limits

- An estimate by counting, not a simulated comparison of planners. It ignores bids, message loss, relays through a third spacecraft and notice given before protection starts; the bound covers the last three.
- The six storms have been studied before, so this is not a fresh test. Four spacecraft, two inclinations at most, one altitude. More spacecraft would raise the overlap; this was not tested.
- **Added after the first run, to explain its result:** the split in point 3 and the layouts (b) and (c). The starting positions chosen first turned out to leave a typical wait of days for a radio contact. The other positions give the same verdict (+0.020 and +0.012).

**Files:** [`orbit_mix_check.csv`](orbit_mix_check.csv), [`orbit_mix_check_meta.json`](orbit_mix_check_meta.json).
