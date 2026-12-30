# A real satellite's storm shutdowns beside per-pass protection

> **Status:** 2026-12-26, DL-198, recorded from clean commit `645c6a3` (`git_dirty: false`). **CALIPSO's payload was off for 164.8 days in 27 solar proton events of 2006 – 2017. With an assumed limit of 10 pfu it was in danger for 22.2 of them (13 %). Switching back on once the flux had fallen would have kept 83 days, and per-pass protection a further 44. That further gain falls to 20 days with a warm-up of 15 min and to nothing with 30 min.** Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

> **Added 2026-12-27 (DL-206):** NASA's final report on the mission gives the limit. The laser was to be switched off above 10 pfu, and the payload computer above 1 pfu of protons over 100 MeV ([`PUBLISHED_RESTART_TIMES.md`](PUBLISHED_RESTART_TIMES.md#calipsos-documented-limits)). The 10 pfu called "assumed" below is therefore the documented value. No number changes.

> **Added 2026-12-30 (DL-237):** the same report gives heavy ions as the danger behind these shutdowns (section 4.4.3, page 72): "A flux of heavy ions could have damaged the high voltage laser Q-switch driver MOSFETs or, for more extreme conditions, the PLC memory." The proton flux was the threshold it watched. No number changes.

## Question

CALIPSO was a NASA science satellite in low polar orbit. Its public log says when its payload was switched off because of rising solar proton flux. For how much of that time was the satellite actually where the protons reach, and how much observing time could protection only around the dangerous passes ([`PAST_STORMS.md`](PAST_STORMS.md)) have kept?

## Result

| Limit | Flux at or above it | In danger | Kept by (a), on again when the flux falls | Kept further by (b), per pass | Still off per pass |
|---|---|---|---|---|---|
| **10 pfu (assumed)** | 71.7 days | **22.2 days (13 %)** | **83.3 days (51 %)** | **44.0 days (27 %)** | 37.4 days (23 %) |
| 50 pfu | 34.6 | 10.0 (6 %) | 124.8 (76 %) | 22.3 (14 %) | 17.7 (11 %) |
| 100 pfu | 22.3 | 6.3 (4 %) | 136.9 (83 %) | 15.9 (10 %) | 11.9 (7 %) |

Shares are of the 164.8 days off. The last three columns add up to them.

1. **Most of the gain needs no new idea.** At 10 pfu two thirds of the time kept comes from (a), switching back on when the flux has fallen. The higher the limit, the smaller the part of per pass.
2. **The satellite was in the region that the protons reach for a third of the time off,** whatever the flux (55.1 days). For 56 % of the time off the flux was below 10 pfu.
3. **The further gain needs a payload that restarts within minutes.**

   | Warm-up after every switch-on | Kept by (a) | Kept further by (b) |
   |---|---|---|
   | None | 83.3 days | 44.0 days |
   | 15 min | 83.0 | 19.5 |
   | 30 min | 82.6 | 0.4 |
   | 28 h, the median restart in the log | 49.1 | not possible |

4. **CALIPSO's payload did not restart within minutes from these shutdowns.** Where the log gives both times, 5 to 74 h passed from the first step of the final restart to data collection (10 events, median 28 h; the two shortest, 5 and 7 h, started from background measurements with the laser off). Per pass would also mean about 2 400 switch-offs instead of 27. For this payload, as it was operated, (b) is therefore a figure for comparison and no missed opportunity.
5. **The rules would also have been off when CALIPSO was not.** Outside the 27 events the flux was at or above 10 pfu for 274 h, partly just before a command. There (a) would have been off for 16.2 days and per pass for 8.2. Net of that, (a) keeps 67.1 days and per pass a further 52.1.
6. **Hardly any danger is left uncovered:** 16 min in all 27 events together at 10 pfu, the same for (a) and (b), before the alarm is up. With an edge 3° nearer the equator than believed, per pass adds none.

**Expected beforehand** (list below): (1) holds, 13.5 %. (2) holds in its order, but not in its numbers: 51 % instead of about 55 %, and 27 % instead of 20 to 25 %. (3) and (4) hold: the starting positions differ by 0.1 % of the time off. (5) was too high: 16 min in all, not a few minutes per event.

### Every event

Hours at 10 pfu. "Flux at the command" is the mean of the 30 min before it, in pfu.

| Command (UTC) | Mode | Flux at the command | Peak while off | Off | Flux ≥ 10 pfu | In danger | Kept by (a) | Further by (b) | Still off per pass |
|---|---|---|---|---|---|---|---|---|---|
| 2006-12-06 14:24 | SAFE | 6.8 | 1 980 | 312 | 199 | 56 | 101 | 120 | 91 |
| 2010-08-03 21:01 \* | SAFE | 2.0 | 2.5 | 41 | 0.0 | 0.0 | 41 | 0.0 | 0.0 |
| 2010-08-14 13:17 \* | SAFE | 11 | 10 | 50 | 0.2 | 0.1 | 48 | 0.7 | 1.2 |
| 2011-03-08 04:13 \* | SAFE | 44 | 50 | 155 | 50 | 23 | 93 | 25 | 38 |
| 2011-06-07 09:56 \* | OFF | 35 | 73 | 195 | 31 | 14 | 157 | 15 | 23 |
| 2011-08-04 08:58 \* | OFF | 61 | 96 | 150 | 52 | 24 | 91 | 24 | 36 |
| 2011-09-23 22:34 \* | SAFE | 9.3 | 39 | 136 | 73 | 33 | 54 | 33 | 50 |
| 2011-11-27 09:28 \* | SAFE | 58 | 58 | 54 | 16 | 7.3 | 34 | 8.1 | 12 |
| 2012-01-23 10:57 | OFF | 1 730 | 6 314 | 267 | 177 | 50 | 74 | 110 | 83 |
| 2012-03-07 08:11 | OFF | 47 | 6 530 | 320 | 168 | 50 | 129 | 107 | 84 |
| 2012-05-17 06:43 | OFF | 210 | 201 | 129 | 32 | 8.8 | 92 | 21 | 16 |
| 2012-07-13 16:07 | SAFE | 23 | 53 | 93 | 33 | 8.6 | 57 | 21 | 15 |
| 2012-07-18 10:05 | SAFE | 34 | 81 | 125 | 63 | 17 | 54 | 41 | 30 |
| 2012-09-03 12:39 \* | SAFE | 11 | 14 | 50 | 5.0 | 2.3 | 30 | 8.2 | 12 |
| 2013-04-11 12:58 | OFF | 33 | 114 | 118 | 32 | 8.6 | 78 | 23 | 16 |
| 2013-05-15 14:26 | SAFE | 10 | 33 | 146 | 67 | 18 | 73 | 42 | 31 |
| 2013-05-22 12:58 | OFF | 0.3 | 1 655 | 146 | 64 | 17 | 74 | 42 | 30 |
| 2013-09-30 10:12 | SAFE | 42 | 182 | 78 | 43 | 11 | 33 | 27 | 19 |
| 2014-01-06 09:59 | OFF | 16 | 1 026 | 198 | 130 | 36 | 50 | 86 | 62 |
| 2014-02-20 14:18 | SAFE | 8.8 | 6.5 | 98 | 0.0 | 0.0 | 97 | 0.4 | 0.4 |
| 2014-02-25 16:10 | OFF | 14 | 103 | 148 | 128 | 36 | 10 | 79 | 59 |
| 2014-04-19 08:29 \* | SAFE | 46 | 52 | 80 | 27 | 13 | 52 | 11 | 17 |
| 2014-09-11 10:47 | SAFE | 21 | 184 | 100 | 36 | 9.8 | 62 | 22 | 16 |
| 2015-06-18 13:10 | SAFE | 14 | 1 233 | 270 | 90 | 27 | 148 | 67 | 54 |
| 2015-10-29 08:45 \* | OFF | 21 | 24 | 128 | 6.7 | 3.2 | 117 | 4.2 | 6.7 |
| 2017-07-14 13:08 \* | SAFE | 10 | 22 | 117 | 17 | 7.7 | 92 | 9.7 | 15 |
| 2017-09-05 09:09 | SAFE | 84 | 1 494 | 249 | 180 | 50 | 59 | 109 | 81 |
| **All** | | | | **3 955** | **1 720** | **534** | **2 000** | **1 057** | **898** |

\* No SYM-H in the repository; the edge is placed as far toward the equator as the model allows.

- **Two shutdowns never saw 10 pfu while they lasted** (August 2010 and 20 February 2014). At five commands the flux was still below 10 pfu. So the operators' rule was probably not simply "10 pfu".
- **22 May 2013:** at the logged time of the command the GOES-15 flux was still quiet (0.3 pfu). It rose about an hour later and passed 10 pfu between 14:30 and 15:05, in a gap of the record. Whether the command came first or the logged time is off is not known.
- **Data lost besides the time off:** for 12 of the 27 events the log says that data taken before the command were lost because of the shutdown, 150 h in all, and for two of them data after it (14 h). These hours are not in the tables. A rule that switches often would have to avoid this loss.
- **2018 – 2023:** five more events with 23.4 days off. No GOES data for them here, so nothing else is computed.

## Method (written before any orbit result was computed)

- **Events:** every entry of the log that names proton flux, a solar flare or solar flux as the reason. An event runs from the command until data collection resumed. Maneuvers, laser faults and ground station gaps are left out. The log often adds that data taken before the command were lost because of the shutdown; these hours are counted apart.
- **Orbit:** no measured track of the satellite is used. Modelled instead: a circular orbit at 705 km and 98.2°, ascending node at 13:30 solar time, J2 drift, 10 s steps. Eight starting positions, 45° apart, are averaged.
- **Flux:** measured ≥ 10 MeV protons of GOES-11, -13 or -15, 5-min averages, first satellite of the month with at least 95 % valid records (the rule of DL-174).
- **Region the protons reach:** the project's access model (DL-091): poleward of an invariant latitude of 65.2°, moved toward the equator by up to 15° with measured SYM-H.
- **Missing SYM-H:** the repository holds no SYM-H for the months of 11 of the 27 events. They get the model's own rule for missing data, the full 15° shift. That overstates the danger and understates the gain. As a check, the same with no shift.
- **Danger:** the satellite is in that region **and** the flux is at or above the limit. **The limit of 10 pfu is an assumption:** the log gives no number, but its commands cluster near NOAA's lowest alert level. Checks: 50 and 100 pfu.
- **Rule (a), switch back on when the flux falls:** the project's supervisor as recorded, for one satellite. Off when the forecast for the next hour (P-B/q50, from data 10 min old) reaches the limit; on again after 30 min below 0.8 of it and 5 min of recovery. No use of the position.
- **Rule (b), per pass:** as (a), but off only where the own track comes within 5° of the estimated edge, 120 s before and after included (DL-170, unchanged).
- **Simplified:** battery and message checks always pass; no planner, tasks or other satellites. Time is counted, not science.
- **Warm-up:** the same with 15 and 30 min without data after every switch-on. For (a) also with the median time that the log shows between the start of a restart and data collection.
- **Time kept:** logged time off minus the time that a rule is off within the same hours. **Uncovered danger:** danger in those hours while the rule has the payload on.
- **Outside the events:** hours with the flux at or above the limit while the log shows no solar shutdown, June 2006 – December 2017. A rule would also be off then.

**Known beforehand** from a quick first look without any orbit: 27 shutdowns, about 165 days off, flux at the command roughly 2 to 1 730 pfu with a median near 22, and flux at or above 10 pfu for about 42 % of the time off.

**Expected beforehand:** (1) the satellite was in danger for 12 to 16 % of the time off; (2) rule (a) gives back about 55 % of it and per pass a further 20 to 25 %, so that most of the gain needs no new idea; (3) with a warm-up of 30 min almost nothing of the further gain is left; (4) the eight starting positions differ by less than 1 % of the time off; (5) uncovered danger is a few minutes per event, at the start of storms.

## Checks

- **Events:** every time in the table was looked up again by a second script in the text of its log page. All 37 entries with a solar reason lie inside the 32 listed events.
- **Three events recomputed** by separate code (own orbit, Earth rotation, dipole, SYM-H reader and alarm logic; 16 starting positions, 15 s steps): 6 December 2006, 17 May 2012 and 11 September 2014. Flux, region, danger and both off times agree within 0.04 h. The flux and forecast values themselves are shared.
- **Inputs:** flux, SYM-H and forecast equal those of four recorded storm series, to rounding.
- **Orbit:** time in the region over one day, 26.5 %, against 26.4 % with the project's numerical propagator.
- **Sums:** the events add up to the totals (unit test).

| Sensitivity, 10 pfu | In danger | Kept by (a) | Kept further by (b) |
|---|---|---|---|
| As above | 22.2 days (13 %) | 83.3 (51 %) | 44.0 (27 %) |
| Lowest – highest starting position, days | 22.1 – 22.3 | the same | 44.0 – 44.1 |
| No shift of the edge where SYM-H is missing | 20.0 (12 %) | the same | 46.8 (28 %) |
| Only the 16 events with SYM-H (116.6 days off) | 16.9 (15 %) | 49.7 (43 %) | 38.3 (33 %) |

## Limits

- **One satellite, with a high-voltage laser and its own reasons for caution.** Its real rule and limits are not known here. Nothing on this page says that the operators should have acted otherwise.
- **Not all time off is avoidable.** It includes staff hours, ground contacts, checks and recovery. In some events the log also names other work while the payload was off: maneuvers, a failed restart, and background measurements with the laser off (February 2014 and June 2015).
- **The limit of 10 pfu is assumed,** and it decides the split: see the first table.
- **A flux is not a dose.** Protons of 10 MeV may not matter to a shielded payload, and faster ones, which most entries also name (100 MeV), are not counted here. Faster protons also reach further toward the equator.
- **The orbit is modelled,** not measured, and the edge of the region is a sharp line from a simple model.
- **The South Atlantic is not included** ([`RADIATION_BELT.md`](RADIATION_BELT.md)).
- **Hindsight:** both rules use only the flux and SYM-H that had arrived 10 min after each 5-min record began, but these are today's corrected values. The forecast was fitted on 2023 – 2024.
- **GOES gaps:** 8 h of the time off have no flux record. They count as no danger, and a rule keeps the state it had. One gap hides the start of the storm of 22 May 2013, so that a little uncovered danger may be missing there.
- **Observing time is not science.** What the hours were worth is not known.
- NASA and the CALIPSO team are not involved in this project.

## Reproduce

    uv run python scripts/experiments/calipso_shutdowns.py --out <dir> --goes data/raw/DS-13 <scan>/DS-13 --omni data/raw/DS-14    # 5 min

`<scan>` is the folder filled by `scripts/data/make_past_storms.py --scan <scan>` (1 GB, not pinned; the meta file holds the sha256 of every file used).

Files: [`calipso_shutdowns.csv`](calipso_shutdowns.csv) (by event and limit), [`calipso_shutdowns_meta.json`](calipso_shutdowns_meta.json), [`configs/data/calipso_shutdowns.csv`](../../configs/data/calipso_shutdowns.csv) (the events). Source: CALIPSO instrument status pages, NASA Langley Research Center, `https://www-calipso.larc.nasa.gov/tools/instrument_status/`, read from the Internet Archive on 2026-12-26. GOES data: NOAA NCEI. SYM-H: NASA/GSFC's Space Physics Data Facility, OMNI.
