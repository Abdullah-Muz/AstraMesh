# Does the gain hold since 2023 with the South Atlantic belt and the wider zone?

> **Status:** recorded 2026-12-30 from clean commit `0aa46a2` (`git_dirty: false`; replay of 14 storms, eight full simulations). Design and marks DL-251, outcome DL-252. **All three marks are met. With the radiation belt over the South Atlantic and the wider closed zone that per-pass protection needs there, it still keeps more science than the conventional shutdown on the 14 storms since July 2023: +0.081 with an instant restart, +0.036 if the payload needs 15 min.** Without the belt it was +0.093 and +0.048. Limits are a fifth of the original ones. Science only, protons only. Owner review pending.

## Question

[`RECENT_GAIN.md`](RECENT_GAIN.md) measured the gain of per-pass protection on the storms of the present solar cycle, without the radiation belt. But the rule is only safe near the South Atlantic with a wider closed zone there ([`WIDER_ZONE.md`](WIDER_ZONE.md), [`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)). On the older storms belt and zone cost a part of the gain. What is left on the recent ones?

## Method

- **Storms and limits:** the 14 storms of [`RECENT_GAIN.md`](RECENT_GAIN.md), 20 / 20 / 10 / 40 pfu, instant restart and 15 min.
- **Replay:** that of [`WIDER_ZONE.md`](WIDER_ZONE.md), unchanged. The belt map is closed for both kinds of protection. With **`alarm`** the wider zone is closed only to what per pass opens during a storm alarm; this case has the marks. With **`always`** it is closed for both at any time. The science is the best that sharing can reach, as a share of a quiet week without the belt.
- **Full simulations:** the conventional shutdown and per pass with `alarm` on four storms, chosen by date. Instant restart only: the simulator does not switch a payload off for a warm-up after it has crossed the belt.
- **Checked first:** without the belt the replay gives the recorded science of all 14 storms. On two older storms it gives the recorded rows with the belt and with the zone, and one simulation repeats its recorded hash and science. The results were opened after that.
- **Marks, set before any of these cases was run:**
  - **G:** with `alarm`, for both restart times, the 95 % interval of the gain lies above 0 and its mean is at least 0.02.
  - **Z:** each of the two means is at least half of that on the 49 older storms.
  - **C:** in every simulation nothing is observed in what is closed, the closed time is the replay's, the science is at most 0.02 below the best, and per pass keeps more than the conventional shutdown.

## Result

Science kept, mean of the 14 storms:

| Closed over the South Atlantic | Restart | Quiet week | Conventional | Per pass | Gain [95 % interval] | 49 older storms |
|---|---|---|---|---|---|---|
| nothing (DL-247) | instant | 1.000 | 0.777 | 0.871 | +0.093 [+0.060, +0.126] | +0.133 |
| | 15 min | 1.000 | 0.774 | 0.822 | +0.048 [+0.030, +0.066] | +0.069 |
| belt map | instant | 0.950 | 0.738 | 0.821 | +0.083 [+0.053, +0.112] | +0.118 |
| | 15 min | 0.888 | 0.686 | 0.722 | +0.036 [+0.022, +0.050] | +0.050 |
| **map, wider zone in alarms** | instant | 0.950 | 0.738 | 0.819 | **+0.081 [+0.053, +0.110]** | +0.114 |
| | 15 min | 0.888 | 0.686 | 0.722 | **+0.036 [+0.022, +0.050]** | +0.050 |
| map, wider zone always | instant | 0.893 | 0.693 | 0.775 | +0.081 [+0.053, +0.110] | +0.114 |
| | 15 min | 0.829 | 0.642 | 0.678 | +0.036 [+0.022, +0.050] | +0.050 |

1. **Marks G and Z are met.** The two gains are 0.71 and 0.72 of those on the older storms, where 0.5 was needed. Without the belt it was 0.70 and 0.69. So the belt takes about the same part of the gain as before.
2. **Most of the cost is the belt itself, not the wider zone.** During alarms the zone takes a further 0.001 with an instant restart and nothing with 15 min.
3. **Per pass keeps more on every one of the 14 storms,** in all cases. With 15 min two storms gain less than 0.02: January 2024 (0.004) and May 2025 (0.017).

**Mark C is met.** In the eight simulations nothing was observed in what was closed, the closed time is the replay's, and the science is at most 0.0027 below the best (0.02 allowed); six of the eight reach it. Science kept, as a share of a quiet week without the belt:

| First day | Conventional, map | Per pass, wider zone in alarms | Gain |
|---|---|---|---|
| 16 Jul 2023 | 0.782 | 0.842 | +0.060 |
| 21 Mar 2024 | 0.726 | 0.807 | +0.081 |
| 25 Oct 2024 | 0.437 | 0.633 | +0.196 |
| 9 Nov 2025 | 0.730 | 0.812 | +0.082 |

**Expected beforehand:** all marks met, with gains near 0.080 and 0.035. They are 0.081 and 0.036. The result could be guessed from the earlier ones; this confirms it and gives the number.

**Recount:** a separate program without shared code (`dl251_recount.py`) gives the same means, intervals and marks.

## By storm

Gain of per pass over the conventional shutdown, belt map and wider zone in alarms:

| First day | Instant | 15 min |
|---|---|---|
| 16 Jul 2023 | +0.060 | +0.025 |
| 27 Jul 2023 | +0.055 | +0.020 |
| 27 Jan 2024 | +0.011 | +0.004 |
| 8 Feb 2024 | +0.161 | +0.079 |
| 21 Mar 2024 | +0.081 | +0.039 |
| 8 May 2024 | +0.113 | +0.053 |
| 6 Jun 2024 | +0.059 | +0.028 |
| 7 Oct 2024 | +0.080 | +0.027 |
| 25 Oct 2024 | +0.199 | +0.093 |
| 19 Nov 2024 | +0.048 | +0.024 |
| 30 Mar 2025 | +0.053 | +0.025 |
| 30 May 2025 | +0.038 | +0.017 |
| 9 Nov 2025 | +0.085 | +0.035 |
| 17 Jan 2026 | +0.095 | +0.032 |

As in [`RECENT_GAIN.md`](RECENT_GAIN.md), the two storms that stayed longest above 20 pfu gain most.

## What this means for a user

- **To quote one number for the present solar cycle, use these:** at low limits, per-pass protection keeps 0.081 more of the science with instruments that restart at once, and 0.036 more with a restart of 15 min.
- **With 15 min the gain is modest.** It is above the 0.02 that this project calls worth having, and the lower end of its interval is just above it (0.022).

## Limits

- **14 storms,** shorter than the older ones. The intervals are wide.
- **Science only.** Whether the zone keeps the danger out on these storms is not tested here. It was tested on older ones ([`WIDER_ZONE.md`](WIDER_ZONE.md), [`LOW_HEIGHT_CHECK.md`](LOW_HEIGHT_CHECK.md)). *(Added 2026-12-30, DL-254:)* it was then measured on these storms at about 830 km, and it does: 80 s of 772 h are open ([`RECENT_ZONE.md`](RECENT_ZONE.md)).
- **The belt map comes from satellite data of 2000 to 2005.** The belt changes with the solar cycle.
- **A restart of 15 min rests on the replay alone.**
- **Protons only.** The rule is not shown to be safe for heavy ions ([`HEAVY_IONS.md`](HEAVY_IONS.md)).
- One orbit, one seed, 16 targets, of which one lies in the closed zone. Another set would give another cost.

## Reproduce

    uv run python scripts/experiments/recent_belt.py --out <dir> --check             # old storms
    uv run python scripts/experiments/recent_belt.py --out <dir> --check --full
    uv run python scripts/experiments/recent_belt.py --out <dir> --test --workers 6
    uv run python scripts/experiments/recent_belt.py --out <dir> --test --full --workers 6
    python3 scripts/experiments/dl251_recount.py

Files: [`recent_belt.csv`](recent_belt.csv), [`recent_belt_meta.json`](recent_belt_meta.json) (replay), [`recent_belt_full.csv`](recent_belt_full.csv), [`recent_belt_full_meta.json`](recent_belt_full_meta.json) (simulations). `tests/unit/test_recent_belt.py` decides the marks again from the tables.
