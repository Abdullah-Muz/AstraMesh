# What a larger margin around the danger zone costs

> **Status:** recorded 2026-12-30. Replay from clean commit `430f972`, full simulations and closer look from `25f68c7` (`git_dirty: false`). Design and marks DL-244, outcome DL-245. **This page tests the cost of a larger margin, not its safety.** No data in low orbit tell iron apart, so what a margin keeps out is arithmetic. **With a fifth of the radiation limits every setting is still clearly better than the normal shutdown. With the limits used so far, two of three settings fail their mark, among them the one with a reserve:** with a 15-minute restart it gains 0.015 of the science, and 0.02 was needed. Owner review pending.

## Question

By arithmetic, solar iron that gets through 10 mm of aluminium arrives where today's per-pass rule lets a payload work ([`HEAVY_IONS.md`](HEAVY_IONS.md)). A payload that is switched off because of heavy ions therefore cannot use that rule. A larger margin would keep this iron out. Is per-pass protection then still better than the normal shutdown?

## Settings

Today's rule keeps 5° of latitude and 120 s clear of the danger zone. The larger margins come from the keep-out table of DL-243, for iron with the lowest charge measured (13.7).

| Setting | Margin | Wanted | Open time in a quiet field | Open during a fast change |
|---|---|---|---|---|
| Today | 5° | | 0.589 | 19 – 24 % |
| `m10` (main) | 10.5° | none of the iron that just gets through | 0.520 | 9 – 11 % |
| `m12` | 12.5° | at most 1 % of all of it, spectrum E⁻⁵ | 0.495 | about 6 % |
| **`m15`** | 15.5° | `m10` with a reserve of 5.0° | 0.458 | at most 0.4 % |
| `m24` (no mark) | 24° | at most 1 % of all of it, spectrum E⁻³ | 0.351 | none |

The last column is the share of the time in reach of that iron in which the payload would work, if the edge moved 5.0° further before the next magnetic reading. That is the largest move within 15 min on 14 earlier storms. Without such a move it is 10 – 14 % today and at most 0.2 % for all the others. It assumes that the edges of iron and protons move by the same number of degrees ([`larger_margin_arithmetic.csv`](larger_margin_arithmetic.csv)).

**What a user is told rests on `m15`,** because `m10` and `m12` have no reserve against such a move.

## Method

- **Storms:** the 49 past storms, replayed as in [`RESTART_TIMES.md`](RESTART_TIMES.md), with the limits used so far and a fifth of them, and restarts of 0 to 25 min.
- **Two kinds of payload:** *targets*, the science of 16 regions with the best sharing among four spacecraft; and *always observing*, the time on, as in [`ALWAYS_ON.md`](ALWAYS_ON.md).
- **Check before any result was read:** the normal shutdown and today's rule give the recorded values exactly, on all 49 storms (1 176 rows).
- **Full simulations:** `m10`, a fifth of the limits, every twelfth storm by date, instant and with 15 min.

**Marks, fixed before the runs, for each setting:** with an instant restart and with 15 min, for both kinds of payload, the 95 % interval of the gain over the normal shutdown lies above 0, the mean is at least 0.02, and no spacecraft has more unprotected proton danger on any storm. **F** is this with a fifth of the limits, **N** with the limits used so far. **C:** each full simulation of `m10` comes within 0.02 of the best sharing, with the same time off and danger as the replay and no payload on in a protected mode.

## Result

| Mark | `m10` | `m12` | `m15` |
|---|---|---|---|
| **F**, a fifth of the limits | met | met | **met** |
| **N**, limits used so far | met | **failed** | **failed** |
| **C**, full simulations | met | not simulated | not simulated |

Gain over the normal shutdown, mean of 49 storms, with 95 % interval:

| Limits | Restart | Payload | Today | `m10` | `m12` | `m15` |
|---|---|---|---|---|---|---|
| A fifth | instant | targets | +0.133 | +0.126 [0.106, 0.147] | +0.126 [0.106, 0.146] | +0.125 [0.105, 0.145] |
| | | always observing | +0.229 | +0.201 [0.176, 0.226] | +0.191 [0.167, 0.215] | +0.176 [0.154, 0.198] |
| | 15 min | targets | +0.069 | +0.046 [0.039, 0.053] | +0.034 [0.029, 0.039] | +0.031 [0.026, 0.036] |
| | | always observing | +0.102 | +0.074 [0.065, 0.083] | +0.064 [0.056, 0.071] | +0.049 [0.043, 0.055] |
| Used so far | instant | targets | +0.062 | +0.059 [0.043, 0.076] | +0.059 [0.043, 0.075] | +0.059 [0.043, 0.075] |
| | | always observing | +0.125 | +0.110 [0.088, 0.132] | +0.105 [0.084, 0.126] | +0.096 [0.077, 0.115] |
| | 15 min | targets | +0.032 | +0.022 [0.016, 0.027] | **+0.016** [0.012, 0.020] | **+0.015** [0.011, 0.019] |
| | | always observing | +0.056 | +0.040 [0.033, 0.048] | +0.035 [0.028, 0.041] | +0.026 [0.021, 0.031] |

1. **With strict limits the reserve is affordable.** `m15` keeps 94 % of today's gain for targets and 77 % for a payload that always observes, if the restart is instant. With 15 min it keeps 45 and 48 %.
2. **With the limits used so far it is not worth having for targets with a 15-minute restart.** The gain of `m15` is above zero but below the 0.02 that this project calls worth having. With an instant restart it is +0.059.
3. **`m10` passes N, but only just** (+0.022), and it has no reserve. It should not be read as an answer for a user who worries about iron.
4. **The time with at least one of the four payloads on** has no mark. With the limits used so far and 15 min, `m15` misses 0.02 there too (+0.018).
5. **No setting is worse than the normal shutdown on any storm,** and none adds unprotected proton danger. The second part had to be so: a larger margin only takes open time away.

**Expected wrongly:** N was expected to be close with 15 min and perhaps to fail for `m15`. That `m12` would fail too was not foreseen. The rest came as expected, with F met by all.

**Counted twice:** a second program, with the standard library only, reads the table and gives the same gains, intervals and verdicts in all 24 cases.

**Full simulations.** With an instant restart all five equal the best sharing. With 15 min they stay 0.004 to 0.007 below it (0.02 allowed). Time off and danger equal the replay's in all ten, and no payload was on in a protected mode. In every one the science is above that of the recorded simulation with the normal shutdown ([`larger_margin_full.csv`](larger_margin_full.csv)).

## A closer look, after the marks were known

**1. How much of today's gain is left:**

| Limits | Restart | Payload | `m10` | `m12` | `m15` | `m24` |
|---|---|---|---|---|---|---|
| A fifth | instant | targets | 95 % | 94 % | 94 % | 76 % |
| | | always observing | 88 % | 83 % | 77 % | 58 % |
| | 15 min | targets | 67 % | 49 % | 45 % | 12 % |
| | | always observing | 72 % | 62 % | 48 % | 8 % |
| Used so far | instant | targets | 95 % | 95 % | 94 % | 75 % |
| | | always observing | 88 % | 83 % | 77 % | 58 % |
| | 15 min | targets | 69 % | 50 % | 47 % | 13 % |
| | | always observing | 72 % | 62 % | 47 % | 8 % |

**2. The longest restart that is still worth having, in minutes** (tested in steps of 5), targets / always observing:

| Limits | Today | `m10` | `m12` | `m15` | `m24` |
|---|---|---|---|---|---|
| A fifth | 20 / 20 | 15 / 20 | 15 / 20 | 15 / 15 | 10 / 10 |
| Used so far | 15 / 20 | 15 / 15 | 10 / 15 | 10 / 15 | 10 / 10 |

**3. The storms that lose most are the longest.** For a payload that always observes, what a larger margin takes follows the hours that the normal shutdown is off almost exactly (correlation above 0.99), and the strength of the magnetic storm hardly at all (0.26 – 0.29). With `m15`, a fifth of the limits and an instant restart, January 2005 loses most: 9.6 points of 41.5 gained. Then come 31 October 2003, March 2012, December 2006 and September 2001, with about 9 points each ([`larger_margin_storms.csv`](larger_margin_storms.csv)).

**4. Margin or guard makes little difference.** A longer guard to the same end (230 s for `m10`, 260 s for `m12`) costs 0.001 to 0.003 more for a payload that always observes. For targets it costs the same with an instant restart, and with 15 min up to 0.005 more. With 230 s and the limits used so far, targets miss 0.02 at 15 min (+0.019). At the far end the two forms are equal within 0.003.

**5. A correction to the keep-out table of DL-243.** On the simulator's track `m10` opens up to 48.6°, but that table says 48.0°. The cause is not the orbit. In `ion_access.py` the guard reaches 13 samples of 10 s to each side, 130 s, and in the simulator 12, 120 s. With the simulator's guard, the same circular orbit opens up to 48.5° ([`larger_margin_step.csv`](larger_margin_step.csv)). For iron behind 10 mm:

| | As published in DL-243 | With the simulator's guard |
|---|---|---|
| Today's rule opens up to | 53.8° | 54.3° |
| Share in open time, just through | 1.4 – 12 % | **3.0 – 14 %** |
| Share in open time, all faster ones too | 5 – 20 % | 7 – 22 % |
| Margin for none that just gets through | 10.5° | 11.0° |
| Margin for at most 1 % of all, E⁻⁵ | 12.5° | 13.0° |
| Margin for at most 1 % of all, E⁻³ | 24° | 24.5° |

So DL-243 understated what today's rule lets in. Each larger setting on this page falls half a degree short of what it was named for, and the reserve of `m15` is 4.8°, not 5.0°. The marks and gains here do not depend on this, because the replay uses the simulator's guard. The verdicts of the test with SAMPEX were computed again with its guard shortened by one sample (6 s) and stay the same. The amounts of iron in DL-243 were not computed again.

## What this means for a user

- **A payload that is switched off because of heavy ions, at limits about as strict as a fifth of those used here:** per-pass protection with a margin of 15.5° still saves a good part of what the normal shutdown loses, if the payload restarts within 15 minutes. It gives up a quarter of today's gain or less with an instant restart, and a little more than half with 15 min.
- **With the limits used so far:** worth having only if the payload restarts quickly (10 min or less), or if it always observes and restarts within 15 min.
- **With a restart of 20 min or more:** keep the normal shutdown. `m15` then gains less than 0.01.
- **In no case does this show that the payload is safe from iron.** It shows that asking for more distance does not by itself make the idea useless.

## Limits

- What iron does is arithmetic. That its edge moves like that of the protons is assumed; the edge itself is a mean fit for a quiet field.
- *Targets* is a coarse measure. In a quiet field `m10`, `m12` and `m15` leave the same targets open, since no observation lies between about 45° and 57° of invariant latitude. That is why they are nearly equal with an instant restart and part only with a longer one.
- The limit of 0.02 was chosen for earlier studies. It is a convention, not a physical limit.
- One orbit (525 km, sun-synchronous), and storms that this project has used many times.
- The radiation belt over the South Atlantic is not included.
- F and N rest on the replay. Only `m10` was simulated in full.

## Reproduce

```bash
export PYTHONPATH=$PWD/src
uv run python scripts/experiments/larger_margin.py --arithmetic --out docs/results
uv run python scripts/experiments/larger_margin.py --out docs/results --workers 4         # 40 min
uv run python scripts/experiments/larger_margin.py --out docs/results --full --workers 4  # 43 min
uv run python scripts/experiments/larger_margin_recount.py --results docs/results
uv run python scripts/experiments/larger_margin_after.py --results docs/results --out docs/results
```

`tests/unit/test_larger_margin_results.py` decides the marks again from the recorded tables.

**Data credits:** NOAA (GOES); NASA OMNI and the World Data Center for Geomagnetism, Kyoto (SYM-H); NIST and the sources of the iron charges named in [`HEAVY_IONS.md`](HEAVY_IONS.md).
