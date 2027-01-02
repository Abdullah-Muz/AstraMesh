# AstraMesh: decentralised science operations and storm protection in a simulated four-spacecraft formation

**Technical report** · Abdullah Muzher · 2026-11-16, storm results updated 2026-12-24 (DL-163), later sections carry their own dates · Phase 6 increment 5 (DL-128) · licensed CC BY 4.0

> **What this is.** AstraMesh is an independent spacecraft-autonomy research project. Every result about the formation is a **simulation** result: the spacecraft, tasks, links and payload tolerances are synthetic, and the radiation hazard is a model. The storms that drive it are **measured** (proton flux from GOES-18, and from GOES-8 to GOES-15 for the storms of 1997 – 2017, with OMNI geomagnetic data). Some results are scored against or compared with real measurements instead: an anomaly-detection benchmark on **real** OPS-SAT telemetry (§5.3), the skill of proton-flux forecasts scored against **measured** flux (§5.4), the check of the danger zone against polar satellites (§5.10), the radiation belt map with its SAMPEX comparison (§5.13), both at lower limits (§5.23), a wider zone over the South Atlantic (§5.24), and the logged shutdowns of a real satellite (§5.16). Nothing here is flight software, a real constellation or a flight-validated system, and no novelty is claimed.
>
> **How to read the numbers.** This report computes nothing new. Every number is copied from a committed results page in [`docs/results/`](results/) and cites it, except where it is marked unrecorded. Storm results that later changes of the code affect are quoted at the current code, from [`RERUN_CURRENT.md`](results/RERUN_CURRENT.md) *(2026-12-24, DL-163)*; the study pages keep the values first recorded, with dated notes. Each results page names the clean commit, configuration hashes and data series it came from; [`GATE_P6.md`](results/GATE_P6.md) lists the pages up to v2.0.0. Intervals are 95 % t-intervals unless stated otherwise.

## Abstract

We built a reproducible simulation of a four-spacecraft formation in low Earth orbit (525 km, 97.5°, 20 km along-track spacing). Each spacecraft schedules ionospheric observations, coordinates over a modelled crosslink network, keeps its own health beliefs about its peers, and runs a local five-mode protection supervisor that no planner can override. We used it to test whether decentralised task allocation and space-weather-aware protection can preserve science during faults and solar proton events.

Fault-aware reallocation (CBBA with a health timeout, and a rule-based redistribution) keeps 0.998 to 1.000 of the observable science on average when one or two spacecraft are lost, where a static schedule keeps 0.81 or 0.68. In storms, task reconciliation between spacecraft is what protects science: removing it costs 5.9 – 6.0 % of quiet-period utility on six held-out storms, with intervals that exclude zero. This rests on the spacecraft having different radiation limits: with equal limits, sharing gains almost nothing in a storm (§5.9). The protection supervisor as a whole costs about 12 % of the science on those storms; none of its forecast, look-ahead and hysteresis has a cost that can be told apart from zero on those storms, and each prevents unprotected hazard on some of them.

The two candidate methods we proposed for coordinating protection across the formation, a forecast-based task handover and a shorter pass-following protection, were frozen after tuning and did not improve on the baseline, either on their Phase 5 test storms (May 2024 and four training-period storms) or on six later storms that no method had seen. We report this negative result and trace the remaining baseline losses, on the storms we diagnosed, to orbital geometry, data latency at sharp onsets, and an ownership-split defect in one baseline. A fix for that defect recovered the lost tasks on the storms used to develop it, was neutral on two test storms where there was nothing to recover, and fails where spacecraft that share tasks cannot hear each other. *(Added 2026-12-25.)* On 47 further storms of 1997 – 2017, chosen by rule and run once with pass marks fixed beforehand, sharing work keeps 0.072 more of the science than a static schedule (again with different limits, and with the baseline protection; about 0.04 with the third method), and a third method, protection only around the dangerous passes, adds 0.060 [0.043, 0.078] without extra unprotected hazard inside the model. That gain assumes instruments that restart at once: it is 0.029 with a 15 min warm-up and almost nothing at 30 min (§5.14, DL-192). §5.9 also gives the values for 49 storms. An independent cross-check against Basilisk agrees with AstraMesh's two-body, J2 and drag propagation to 0.22 mm and 8 cm over 8 days.

## 1. Question and hypotheses

**Primary question** (spec §2.1): can a decentralised spacecraft constellation preserve useful scientific operations during uncertain spacecraft-health events, communication disruption and hazardous space weather, while keeping local protection and manoeuvre constraints satisfied?

The specification stated five hypotheses (§2.2). They were hypotheses, not promised outcomes. Our verdicts, inside the simulation and its assumptions:

| | Hypothesis (spec §2.2, shortened) | Verdict | Evidence |
|---|---|---|---|
| H1 | Fault-aware task planning retains more utility than static scheduling when capacity is lost | **Supported** (simulation; synthetic faults, 10 seeds, four spacecraft) | §5.2: retention 1.000 (B3 + timeout) and 1.000 / 0.998 (B4) against 0.81 (S01) and 0.68 (S02) for the static schedule; §5.5: removing reconciliation changes retention by −0.0596 [−0.0915, −0.0276] on held-out storms, where the spacecraft have different radiation limits (with equal limits sharing gains almost nothing in a storm, §5.9) |
| H2 | Explicit health uncertainty reduces premature failure declarations and conflicting reallocations against timeout-only monitoring | **Not supported** | §5.3: the probabilistic model detects a real loss sooner but cannot tell a radio outage from a loss: duplicates under a false outage are unchanged, and false-outage time rises slightly (64 269 against 63 060 pair-seconds under B3 + timeout) |
| H3 | Space-weather-aware protection improves the hazard / downtime trade-off against naïve thresholds | **Partly supported** | §5.4 – §5.6: against the naïve threshold (A2: react to the measured flux), the forecast prevents extra unprotected hazard on 5 of 6 held-out storms at a science cost whose interval includes 0; hysteresis does the same on 3 and look-ahead on 2. On the five Phase 5 storms the cost of the forecast and of look-ahead lies just above 0 under B3 + timeout (§5.6). On May 2024 the forecasts traded science for hazard (retention 0.912 → 0.863 / 0.830), and the trade depends on synthetic tolerances |
| H4 | A local safety supervisor reduces invalid or unsafe manoeuvre proposals executed during recovery | **Not tested** | No planner proposes manoeuvres; formation keeping is rule-based. The supervisor's override property held in every run that records it and in property tests (§5.2), but the with / without comparison H4 asks for was not run on manoeuvres. *(Added 2026-12-22.)* A payload-command analogue was run on three fault scenarios (§5.2, [`S06_H4.md`](results/S06_H4.md)): with the supervisor off, every planner ran the payload in at least one run when the supervisor would have stopped it. *(Added 2026-12-23.)* The same holds on the six held-out storms under B3 + timeout and B4 ([`STORM_FOLLOWUPS.md`](results/STORM_FOLLOWUPS.md)). This does not test H4 as worded |
| H5 | Forecast-informed protection may improve mission continuity at a given safety-risk budget | **Not supported** | §5.4, §5.6: forecasts reduced unprotected hazard but not science loss: on May 2024 persistence (P-A) kept the most science, and removing the forecast (A2) changes held-out retention by +0.0063 / +0.0054 with intervals that include 0. No comparison at a matched risk budget was run |

The specification allowed narrowing the contribution to one hypothesis. Phase 5 chose G3, decentralised protection-mode coordination during space-weather episodes (spec §9.2; DL-077), and that candidate failed (§5.5).

## 2. The simulated system

**Dynamics** ([`NUMERICAL_MISSION_DESIGN.md`](NUMERICAL_MISSION_DESIGN.md)). Four spacecraft, initialised from mean elements as a 20 km along-track formation, are propagated with fixed-step RK4 under two-body gravity, J2 (EGM2008 C̄20) and atmospheric drag: USSA 1976 (D1) or NRLMSIS 2.0 driven by measured F10.7 and ap (D2). Frames and time scales use Astropy (GCRS / ITRS, UTC / TT / UT1). Ten physics acceptance tests (PA-01 – PA-10: analytic two-body accuracy, invariants, step convergence, frame round trips, units, formation set-up, a Clohessy–Wiltshire cross-check, J2 nodal precession, determinism and invalid input) run in CI, with numerical tolerances set from reference-error studies and approved before the code was accepted. Formation keeping is a rule-based controller with a 0.5 mN thruster.

**Independent cross-check** ([`BASILISK_COMPARISON.md`](results/BASILISK_COMPARISON.md); [F8](figures/README.md#f8-astramesh-against-basilisk)). Basilisk 2.12.2, configured with AstraMesh's constants and atmosphere, agrees with AstraMesh to 0.13 mm (two-body) and 0.22 mm (J2) in position over 8 days, and to 8.0 cm with drag, which is 1.3e-6 of drag's own 63.3 km effect. Tolerances (1 m; 0.5 % of drag's effect) were fixed before the run. This checks the implementation, not the physics: both codes ran the same models by construction.

**Mission geometry and resources.** Illumination with a cylindrical shadow, WGS 84 region access, geometry-only science opportunities (dual-frequency GNSS TEC observation as a scheduling abstraction, not a retrieval), and energy, storage and Δv ledgers. A task's utility is its priority, summed over completed tasks (DL-041). From Phase 5 a second utility charges each duplicate observation its task's priority (DL-094).

**Agents and network** ([`AUTONOMY_ARCHITECTURE.md`](AUTONOMY_ARCHITECTURE.md)). Each spacecraft is an isolated agent that acts only on its own state and the messages it receives, never on the simulator's truth (spec §5; Gate P2). Crosslinks are a time-varying graph: one-hop links within a synthetic range whose line of sight clears the Earth, with delay, Bernoulli loss and injectable partitions; agents send status every 30 s (DL-040).

**Faults and health** ([`FAULT_COMPARISON.md`](results/FAULT_COMPARISON.md), [`HEALTH_COMPARISON.md`](results/HEALTH_COMPARISON.md)). Deterministic, seeded injection of loss, radio outage, partition, payload degradation and critical faults. Each agent keeps a health belief about each peer: H-A, a 300 s timeout; H-B, a probabilistic silence model; H-C, H-B plus a calibrated payload-anomaly detector fed with real OPS-SAT detector scores.

**Protection supervisor** ([`PROTECTION_MODES.md`](PROTECTION_MODES.md)). Five modes per spacecraft: NOMINAL, STORM_WATCH, PROTECTIVE, RECOVERY and SAFE. Transitions use hysteresis and minimum dwell times; SAFE overrides everything and is left only through RECOVERY. No planner can command the payload in a protected mode. In storms the supervisor's input is the proton forecast available at that time (median of P-B unless stated), compared with the spacecraft's own tolerance, and gated by a one-hour look-ahead along the spacecraft's own track.

**Hazard model** ([`PER_SPACECRAFT_RISK.md`](results/PER_SPACECRAFT_RISK.md)). The GOES ≥ 10 MeV flux at geostationary orbit (GOES-18; earlier GOES satellites for the storms of 1997 – 2017) stands for the flux a spacecraft sees when it is inside the polar-cap access region. Access is where invariant latitude is at least a centred-dipole cutoff shifted by SYM-H (R08: observed only to about −150 nT). The tolerances are 100 / 100 / 50 / 200 pfu for sc00 – sc03: synthetic limits, not hardware ratings. *Hazard* is time with the modelled flux at or above a spacecraft's tolerance; *unprotected hazard* is hazard outside PROTECTIVE and RECOVERY. There is no shielding, no local-time dependence and no South Atlantic Anomaly.

## 3. Data

Every external file is pinned by SHA-256 in [`DATASET_REGISTRY.md`](DATASET_REGISTRY.md), with its licence or terms checked before download. The storm series the simulation reads are committed under `configs/data/`.

| Registry | Source | Use | Terms |
|---|---|---|---|
| DS-02 | ESA OPS-SAT-AD (19.5 MB) | anomaly benchmark; the H-C detector scores | CC BY 4.0 and MIT |
| DS-06, DS-09 | NASA OMNI 1-min (May 2024; Jan 2023 – Apr 2024) | SYM-H and AE for the cutoff and forecasts | citation requested |
| DS-07, DS-08 | GOES-18 SEISS / SGPS 5-min (May 2024; Jan 2023 – Apr 2024) | proton flux; forecast training | "may be redistributed and used without restriction" |
| DS-10 | OMNI2 hourly F10.7 and ap (2023 – 2024) | NRLMSIS drivers | citation requested (its own DOI) |
| DS-11, DS-12 | GOES-18 SGPS and OMNI 1-min (Jun 2024 – Oct 2026) | held-out storms | as DS-07 and DS-06 |
| DS-13 | GOES-8 to GOES-15 5-min protons (57 months, 1997 – 2017) | storms of §5.9 and the studies that reuse them | no licence statement; work of the US government |
| DS-14 | OMNI 1-min (the same 57 months) | SYM-H and AE for those storms | as DS-06 |
| DS-15 | NOAA POES and MetOp SEM-2 16-s protons (44 of those storms, 58 smaller ones; 54 satellite-days of 2000 – 2005) | danger-zone check (§5.10); radiation belt map and its safety mark (§5.13); both at lower limits (§5.23); test of a wider zone (§5.24) | as DS-13 |
| DS-16 | NASA SAMPEX PET protons and orbit, 6 s (16 days, 2000 – 2003) | check of the belt map (§5.13) | no licence statement; open NASA data |
| DS-17 | CALIPSO instrument status log (32 solar shutdowns, 2006 – 2023) | comparison with real shutdowns (§5.16) | no licence statement found; work of the US government |
| DS-25 | SAMPEX PET protons of 19 – 500 MeV, 6 s, from Caltech (260 days, 1997 – 2003) | the rule and the closed zone at 450 – 690 km (§5.40) | no licence statement |

**Data credits** (as each provider requests; [`DATASET_REGISTRY.md`](DATASET_REGISTRY.md)):

- **OPS-SAT-AD:** Ruszczak et al., The OPS-SAT benchmark for detecting anomalies in satellite telemetry, *Scientific Data* (2025), doi:10.1038/s41597-025-05035-3; dataset doi:10.5281/zenodo.15108715 (CC BY 4.0 and MIT).
- **OMNI 1-min** (DS-06, DS-09, DS-12, DS-14): Papitashvili, N. E. and King, J. H. (2020), OMNI 1-min Data [Data set], NASA SPDF, doi:10.48322/45bb-8792, accessed 2026-11-04, 2026-11-05, 2026-11-13 and 2026-12-25 (DS-14). **OMNI hourly (OMNI2)** (DS-10): Papitashvili, N. E. and King, J. H. (2020), OMNI Hourly Data [Data set], NASA SPDF, doi:10.48322/1shr-ht18, accessed 2026-11-10. The citation was confirmed on 2026-11-17 (DL-140); before that, this line said it was still to be confirmed. We acknowledge NASA/GSFC's Space Physics Data Facility's OMNIWeb service, and OMNI data.
- **GOES-18:** we acknowledge NOAA NCEI and the GOES-R SEISS instrument team for the SGPS proton data.
- **GOES-8 to GOES-15** (DS-13) **and NOAA POES and MetOp** (DS-15): we acknowledge NOAA NCEI.
- **SAMPEX** (DS-16, DS-25): we acknowledge NASA SPDF, the SAMPEX Data Center at Caltech and the SAMPEX PET team.
- **CALIPSO** (DS-17): instrument status pages of NASA Langley Research Center, read from the Internet Archive. NASA and the CALIPSO team are not involved in this project.

*(Data credits added 2026-11-16, DL-136: the providers' requested citations were in the registry only.)*

**Partitions.** Forecasts were trained on January 2023 – April 2024 and never refitted. May 2024 was the Phase 4 held-out storm. Phase 5 tuned on February 2024 and tested on May 2024 and four out-of-sample storms from the training period, each with forecasts fitted only on data before its fold (DL-099). Phase 6 selected six test storms and two reserved windows from 1 Jun 2024 – 31 Oct 2026 by a rule fixed before any run (DL-113). One test storm (17 Jan 2026) has a peak 37 times the training maximum and a newer GOES processing version (v3-0-3).

**Planned but not used:** ESA-ADB (sized only, too large to unpack in the available memory; DL-062), NOAA GloTEC (starts in 2025) and UCAR COSMIC-2 (licence unverified) (DL-071), and CelesTrak GP / OMM.

## 4. Methods, baselines and protocol

**Planners** (spec §9.1):

| | Method | Notes |
|---|---|---|
| B0 | Static scheduler | plans by uplink; never reallocates; used as the no-reconciliation ablation (A4) |
| B1 | Centralised MILP reference | uses privileged truth; a reference, not a candidate |
| B2 | One-shot auction | |
| B3 | CBBA (P06) | synchronous rounds over the modelled network; no stop rule |
| B3 + timeout | CBBA with H-A health beliefs | drops a silent peer's claims after the timeout |
| B4 | Rule-based redistribution | a spacecraft that becomes unavailable or protected hands its tasks on by a fixed rule; no handback |

**Forecasts** ([`STORM_FORECAST.md`](results/STORM_FORECAST.md)): P-A persistence, P-B an empirical-quantile model and P-C gradient boosting, each issuing next-hour quantiles of the ≥ 10 MeV flux from data 600 s old.

**Candidates** (fixed before tuning; DL-078, DL-101):
- **Forecast handover** (G3): each spacecraft forecasts its own protection window from its risk forecast, shares it in its status messages and releases its claims on tasks inside that window as soon as the window is forecast, instead of when protection starts. Protection itself is unchanged by construction. Tuned settings: θ 0.9, L 30 min (DL-096).
- **Shorter protection:** a shorter look-ahead and release dwell (600 s and 600 s after tuning), so protection follows each pass, eligible only if it adds at most 600 s of unprotected hazard on any spacecraft.

**Ablations** ([`ABLATIONS.md`](results/ABLATIONS.md)): A1 no look-ahead, A2 no forecast (react to measured flux), A3 no hysteresis, A4 no reconciliation (B0).

**Protocol** ([`EXPERIMENT_PROTOCOL.md`](EXPERIMENT_PROTOCOL.md)).
- Every recorded result was run from a clean commit; its meta file records the commit, `git_dirty: false`, the lockfile hash, every run's configuration hash and, for storm runs, each series' SHA-256.
- Design, hypotheses, measures and rejection rules were written into a decision-log entry before each run; results are reported as they came out.
- *Retention* is utility divided by the same planner's utility in a QUIET run (the same window without the storm). Comparisons are paired: same tasks, forecasts and seeds.
- Seeds vary message loss and navigation noise. In the storm runs they changed neither utility nor hazard (in a few groups one seed has a duplicate that the others do not), so the sample is the storms (n = 1 – 6 per comparison), and intervals are over storms.
- By spec §10.2, a science gain that adds unprotected hazard is never called better.

## 5. Results

### 5.1 Nominal operations: a fault-free day cannot rank the planners

([`S00_LOSS_COMPARISON.md`](results/S00_LOSS_COMPARISON.md)) On a fault-free day (43 tasks, utility 144) every planner completes every task in all 120 runs, even at 30 % message loss. The one-shot auction (B2) failed all at once in 2 of 30 lossy runs: one spacecraft missed a bid and duplicated all 43 observations. CBBA had no duplicates or conflicts in 30 lossy runs, at about 4 times the messages and 22 times the bytes of the others, because it broadcasts every round all day.

### 5.2 Faults: reacting to a loss recovers the science

([`FAULT_COMPARISON.md`](results/FAULT_COMPARISON.md); 600 runs, 10 seeds, synthetic faults; [F10](figures/README.md#f10-fault-scenarios-science-kept-by-planner))

- **Loss of a spacecraft:** B3 + timeout keeps retention 1.000 in S01 and S02, and B4 1.000 and 0.998 (one S02 run kept 141 of 144 because the task's only slot opened as the spacecraft was lost). B0 keeps 0.81 [0.79, 0.83] and 0.68 [0.65, 0.70]. B1 – B3 without a timeout depend on tie-breaking (with equal scores they give all tasks to sc00), so their means are not a ranking.
- **The cost of reacting is duplication under false outages:** when a spacecraft only goes quiet (radio outage, partition) every reacting run duplicates its tasks: on average B3 + timeout 6 – 11 per run, B4 33 – 38. Pure CBBA never duplicates.
- **Safety invariants held in all 600 runs:** no payload step in a protected mode, no confirmed-failed belief about an available spacecraft, and SAFE overrode PROTECTIVE and was left only through RECOVERY.
- **A brief alert costs much longer than itself:** a 10 min alert keeps a spacecraft out of science for about 45 min (40 min in PROTECTIVE, the alert plus the 30 min release dwell, then the 5 min minimum in RECOVERY), the deliberate price of no mode chatter.
- **Stale health reports hurt only B4** *(added 2026-12-22; [`S06_H4.md`](results/S06_H4.md), S06, 10 seeds)*. When a spacecraft with a 6 h critical fault keeps reporting its last healthy status, B4 falls from 144 to 134.4 on average (retention 0.933), because it hands tasks on only when a peer reports a mode change. The other five planners score the same as with truthful reports.
- **Without the supervisor every planner keeps the full 144, but runs the payload while it should be protected** *(added 2026-12-22; [`S06_H4.md`](results/S06_H4.md), S07, S08 and S10, 10 seeds)*. B0 and B4 do so in every S07 and S10 run (18 – 19 steps of 10 s). B1 – B3 + timeout do so only in the one seed where the affected spacecraft is the one that holds all their tasks (72 steps). The supervisor costs at most 10.3 of 144 (B0). "Should be protected" is the supervisor's own judgement, so this counts conflicts between planners and supervisor; it does not show that the judgement is right. The gain without it is an upper bound, since unsafe operation carries no modelled damage.

### 5.3 Health beliefs and a real-telemetry detector

([`OPSSAT_BENCHMARK.md`](results/OPSSAT_BENCHMARK.md), [`HEALTH_COMPARISON.md`](results/HEALTH_COMPARISON.md), [`GATE_P4.md`](results/GATE_P4.md))

- **The benchmark reproduces most of the published results** on real OPS-SAT telemetry: of the five detectors compared, four match Ruszczak et al. (2025, Table 3) within 0.025 on every reported metric. The fifth, MO-GAAL, does not: its F1 is 0.638 against 0.726 in the paper and its MCC 0.537 against 0.710, although its AUCs agree. A time-ordered split, which a shuffled split hides, costs supervised methods 0.013 – 0.025 AUC-ROC and unsupervised and classical ones 0.05 – 0.30.
- **H-B detects a real loss about 3 times sooner** than the timeout (about 105 s against about 300 s), but a 24 h schedule with slack absorbs the difference: retention 1.000 under every model.
- **No model separates a radio outage from a loss.** Under a 3 h radio outage, B3 + timeout makes 6.1 and B4 33.1 duplicates under H-A and the same under H-B, which declares the spacecraft lost sooner. This is why H2 is not supported.
- **The detector helps only where the classical signal is blind.** With a degraded payload that keeps talking, H-A never detects it (B4 retention 0.876 [0.864, 0.889]); H-C detects it after 733 s [544, 922] and keeps retention 1.000 with no invalid observations, at the price of false-degraded time (about 1 400 s of clearing lag).

### 5.4 Storm protection with forecasts

([`STORM_FORECAST.md`](results/STORM_FORECAST.md), [`STORM_REPLAY.md`](results/STORM_REPLAY.md); [F9](figures/README.md#f9-proton-forecast-skill-against-horizon); [F1](figures/README.md#f1-the-march-2024-storm-window-21---28-march) shows the same forecasts on the 23 Mar 2024 storm)

On the held-out May 2024 storm week (one storm, 4 onsets above 100 pfu), with one 100 pfu tolerance for all four spacecraft:

| | P-A persistence | P-B empirical quantile | P-C gradient boosting |
|---|---|---|---|
| Onsets warned (of 4) | 0 | 3 | 4 |
| POD gain over P-A (1 h, day bootstrap) | – | +0.17 [+0.06, +0.27] | +0.23 [+0.17, +0.33] |
| Unprotected hazard per spacecraft | 40 min | 5 min | 0 |
| False protection per spacecraft | 8.6 h | 14.3 h | 21.7 h |
| Retention | 0.912 | 0.863 | 0.830 |

*(Added 2026-12-23, DL-155.)* The retention row, and the 50 pfu range below, are B3 + timeout's. B4 gave the same values when this was recorded, but since its later correction (DL-095) it loses every remaining task when all four spacecraft enter protection in the same step, as they do here with one common tolerance: it keeps 0.32 – 0.34 in every variant, where B0 and B4 with the ownership re-sync keep the values of the table ([`RERUN_CURRENT.md`](results/RERUN_CURRENT.md)).

Forecasts close the reaction gap and pay in false protection. P-B and P-C cannot be told apart in pinball loss (+0.003 [−0.001, +0.007]); P-C's false-alarm ratio is clearly higher. On this storm the classical forecast is the better trade, but the tolerance decides more than the forecast: at 50 pfu all three keep 0.70 – 0.73 of the science.

### 5.5 The candidates do not improve on the baseline

**Development and Phase 5 tests** ([`HANDOVER_TUNING.md`](results/HANDOVER_TUNING.md), [`HANDOVER_COMPARISON.md`](results/HANDOVER_COMPARISON.md), [`MULTI_STORM.md`](results/MULTI_STORM.md), [`PROTECTION_TUNING.md`](results/PROTECTION_TUNING.md), [`PROTECTION_COMPARISON.md`](results/PROTECTION_COMPARISON.md), [`GATE_P5.md`](results/GATE_P5.md); [F4](figures/rerun_current/README.md#f4-protection-tuning-on-the-february-2024-storm)):
- **Forecast handover** changed one task on May 2024 under B3 + timeout (+0.0035 on every seed; not rejected by its rule there, but n = 1 storm) and nothing under B4 or on the four further storms, where its pre-registered rule rejected it under both planners (DL-100).
- **Shorter protection** recovered half its tuning storm's loss (+35 of 74 points), but on four evaluation storms gained +0.0077 [−0.0049, +0.0203] (B3 + timeout) and +0.0059 [−0.0062, +0.0180] (B4) and added up to 410 s of unprotected hazard. Rejected (DL-104).

**Six held-out storms after May 2024** ([`HELDOUT.md`](results/HELDOUT.md); 288 runs; [F2](figures/rerun_current/README.md#f2-held-out-storms-retention-change-by-arm)). Methods, settings and forecasts were frozen and the expectations written before any run. Pooled retention change against the baseline (n = 6):

| Arm | B3 + timeout | B4 | Worst extra unprotected hazard | Storms with extra unprotected hazard |
|---|---|---|---|---|
| Forecast handover | −0.0004 [−0.0016, +0.0007] | 0 [0, 0] | 0 | 0 of 6 |
| Shorter protection | +0.0210 [−0.0042, +0.0462] | +0.0103 [−0.0051, +0.0257] | 490 s | 2 of 6 |
| A1 no look-ahead | +0.0100 [−0.0100, +0.0300] | −0.0845 [−0.3022, +0.1331] | 490 s | 2 of 6 |
| A2 no forecast | +0.0063 [−0.0086, +0.0213] | +0.0054 [−0.0085, +0.0194] | 300 s | 5 of 6 |
| A3 no hysteresis | +0.0143 [−0.0044, +0.0329] | +0.0147 [−0.0042, +0.0336] | 1 680 s | 3 of 6 |
| A4 no reconciliation | −0.0596 [−0.0915, −0.0276] | −0.0591 [−0.0916, −0.0267] | 0 | 0 of 6 |

The Phase 5 main result holds on unseen storms. Shorter protection gains on five of six storms and ties on the sixth (up to 75 points) but its interval includes 0, and it adds unprotected hazard on 2 of 6 storms, so by spec §10.2 it is not better. Gains up to the upper bounds (+0.046 of QUIET utility for shorter protection under B3 + timeout) are not excluded. The B4 interval under A1 measures a B4 defect, not the value of look-ahead (§6).

### 5.6 What each component costs and buys

([`ABLATIONS.md`](results/ABLATIONS.md), [`HELDOUT.md`](results/HELDOUT.md); [F3](figures/rerun_current/README.md#f3-ablations-science-against-hazard))

- **Reconciliation protects science.** Without it, 5.5 – 5.6 % of QUIET utility is lost pooled over the five Phase 5 storms and 5.9 – 6.0 % over the six held-out storms (both intervals exclude 0 on the held-out storms; on the Phase 5 storms B4's ends at zero), with protection unchanged. The spacecraft differ in tolerance, so they protect at different times and peers take their tasks. With equal limits the gain disappears (replay of DL-194 on the 49 past storms, §5.9).
- **Each protection component costs little science and prevents unprotected hazard on some storms.** Removing look-ahead, forecast or hysteresis gains +0.0030 to +0.0058 pooled on the Phase 5 storms and +0.005 to +0.015 on the held-out storms (excluding A1 under B4). Every held-out interval includes 0. On the Phase 5 storms two do not, both under B3 + timeout: A1 +0.0030 [+0.0006, +0.0054] and A2 +0.0040 [+0.0002, +0.0079]. This is weak evidence: the study stated no rule for it, and one point less on one storm brings zero back into either interval. Both removals also add unprotected hazard, on 2 and 4 of the 5 storms, so by spec §10.2 neither is better. The forecast prevents extra unprotected hazard on 5 of 6 held-out storms, hysteresis on 3 and look-ahead on 2. Look-ahead also prevents heavy cycling: without it, up to 27 times the protection entries on the Phase 5 storms, and 293 against 4 on the held-out 25 Oct 2024 storm.

**B1, B2 and the supervisor on the held-out storms** *(added 2026-12-23; [`STORM_FOLLOWUPS.md`](results/STORM_FOLLOWUPS.md), six storms, seeds 1 – 3)*. The centralised reference B1 and the one-shot auction B2 retain 0.818 [0.722, 0.914], practically the same as the static B0 (0.8175); B3 + timeout and B4 retain 0.877. With the supervisor off, B3 + timeout and B4 keep all the science (+0.123 retention) but run the payload for 371 – 372 steps of 10 s a run on average while it should be protected, all because of radiation, and unprotected hazard rises by 36 h a run. The supervisor's price here is therefore about 12 % of the science, an upper bound because hazard carries no modelled damage.

### 5.7 Where the storm losses come from

([`MULTI_STORM.md`](results/MULTI_STORM.md), [`SPREAD_FORMATION.md`](results/SPREAD_FORMATION.md); [F5](figures/rerun_current/README.md#f5-spread-formation-on-23---24-march-2024))

- **A free peer is rare.** Retention falls to 0.853 on 23 – 24 Mar 2024 and 0.93 on 18 Jul 2023. On 23 Mar, 49 of the 50 lost tasks had no spacecraft with access in a tasking mode for any part of the window (recorded diagnostic, B4, seed 1). In a 20 km formation the four spacecraft cross each hazard region together.
- **Spreading the formation does not help under the baseline protection.** The baseline protects identically at 20 and 5 000 km spacing (one storm, B4). Shorter protection gains at the larger spacings, but only with extra unprotected hazard, and with 108 duplicates at 2 000 km.
- **Protecting only around the dangerous passes was not shown to be better on seven storms; on 47 others it is (§5.9)** *(added 2026-12-24, DL-171, [`PASS_PROTECTION.md`](results/PASS_PROTECTION.md))*. With B3 + timeout it adds +0.013 [−0.008, +0.034] on seven storms it had not been tried on, with no extra unprotected hazard on any of 13 storms. The static schedule gains more (+0.036 [+0.016, +0.056]), but still keeps less than B3 + timeout without the option.
- **Position alone does not separate the spacecraft; tolerances do** ([`PER_SPACECRAFT_RISK.md`](results/PER_SPACECRAFT_RISK.md)). Under storm-time density, ±20 % differential drag brings two spacecraft within 47 – 60 m in one storm week; formation keeping holds every spacing within about 0.7 km of 20 km for 0.03 – 0.05 m/s ([`DRAG_DRIFT.md`](results/DRAG_DRIFT.md), [`FORMATION_KEEPING.md`](results/FORMATION_KEEPING.md)).

### 5.8 Demonstration

A 52 s video, [`astramesh_demo_mar2024.mp4`](media/astramesh_demo_mar2024.mp4), shows the simulated formation (B4, baseline protection, seed 1) through the measured 23 Mar 2024 storm: ground track and access region, flux against each tolerance, and each spacecraft's mode, hazard and task take-overs. It is rendered from [`demo_trace_current.json`](results/demo_trace_current.json), a run of the current code whose configuration hash and utility (969 points) equal the recorded run ([`docs/media/README.md`](media/README.md)). *(Redrawn 2026-12-24, DL-165.)* A second animation, [`astramesh_two_protections.gif`](media/astramesh_two_protections.gif), shows one spacecraft in the same storm with the baseline and with per-pass protection side by side *(added 2026-12-28, DL-217)*.

### 5.9 Twenty years of storms *(added 2026-12-25)*

([`PAST_STORMS.md`](results/PAST_STORMS.md), DL-174 and DL-176; [F12](figures/README.md#f12-twenty-years-of-storms-protection-only-around-the-dangerous-passes))

All 47 qualifying storm windows of 1997 – 2017 were run once, with B3 + timeout and the static schedule. No method, setting or forecast was made with them, and both rules were published before the runs. *(Added 2026-12-25, DL-182: NOAA's list had missed April 2001. With its two storms the differences below are +0.075 [+0.062, +0.087] and +0.060 [+0.043, +0.076] on 49 storms, and both rules still hold.)*

- **Sharing work holds.** B3 + timeout retains 0.849 and B0 0.777: +0.072 [+0.060, +0.085], higher on every storm. This is with the baseline protection; with per-pass protection the lead is about 0.04.
- **It holds because the limits differ** *(added 2026-12-26, DL-194)*. In a replay of the 49 storms with the baseline protection and four spacecraft, the best possible sharing minus the fixed schedule is +0.075 of the science with the limits used here (100 / 100 / 50 / 200 pfu) and +0.0001 with equal limits (100 pfu for all). Spacecraft with equal limits switch off almost together, so no peer is left to take the work. §5.17 has the study.
- **Protection only around the dangerous passes is better than the baseline by its rule.** Under B3 + timeout it adds +0.060 [+0.043, +0.078] and no unprotected hazard on any spacecraft, also with a cutoff 3° off. The gain is +0.107 on the 22 storms that peak at 1 000 pfu or more and +0.019 on the others.
- **What limits this.** The supervisor and the hazard use the same access model, so an error of that model larger than the 5° margin and the 120 s guard time would not show. Each payload is switched off 55 times per storm on average, which costs nothing in the model (§5.14 adds a cost). The option stays off by default.

### 5.10 The danger zone against polar satellites *(added 2026-12-25)*

([`POLAR_CHECK.md`](results/POLAR_CHECK.md), DL-180 and DL-181; [F13](figures/README.md#f13-the-edge-of-the-storm-danger-zone-measured-by-polar-satellites))

The per-pass rule was applied to the tracks of six NOAA and MetOp satellites that measured protons above 16 MeV during 44 of the past storms. Both pass marks were published before the analysis.

- **The region that the rule clears was safe.** Of 1 150 satellite-hours measured at or above 50 pfu, 176 s lay in it (mark: at most 1 %).
- **The model's edge missed its mark.** It is right in the median (+0.28°), but 5 % of the crossings lie more than 5.12° nearer the equator (mark: 5°). The 5° margin and the 120 s guard are what makes the rule safe, and neither is enough alone: with the margin but no guard, more than 1 % of the danger measured at 10 pfu would be left open (checked after the fact, DL-239). Below −150 nT the model errs on the safe side by 3.2° in the median.
- **What limits this.** Satellites at about 840 km, 16-s averages, no South Atlantic Anomaly. On 29 October 2003 protons reached 15° below the edge for 80 s as the storm struck, which a rule based on SYM-H cannot see.

### 5.11 How much a better rule could keep *(added 2026-12-25)*

([`SHUTDOWN_CEILING.md`](results/SHUTDOWN_CEILING.md), DL-184 and DL-185)

The best possible assignment of observations was computed for the 49 past storms under four levels of knowledge. The replayed protection equals the recorded runs to the second.

- **The ceiling is 0.963.** No rule that never leaves a payload unprotected in modelled danger can keep more with the same observation times; with free timing inside each window the ceiling is 0.981. Per-pass protection keeps 0.910.
- **Sharing is nearly perfect:** given the shutdowns, B3 + timeout loses 0.003 against the best assignment with full knowledge.
- **Most of the room is the price of safety:** 0.036 for the 5° margin and the 120 s guard, 0.013 for late or long alarms. The spread of the measured edge (§5.10) is the reason for the margin.
- **What limits this.** The ceiling takes the access model as truth and cannot be reached in practice.

### 5.12 When the magnetic reading fails *(added 2026-12-25)*

([`MAGNETIC_READING.md`](results/MAGNETIC_READING.md), DL-187 – DL-189)

Per-pass protection was replayed on the 49 past storms with its magnetic reading late, stuck, missing or wrong. The three marks were published before the run.

- **It stays better than the baseline in every case whose science was computed** (late, missing or wrong readings), and within the polar satellites' mark of §5.10.
- **Without any reading it adds no unprotected danger** in the model. It protects for 36 % longer and loses 0.003 of the science.
- **An old reading taken for a current one is the failure to guard against.** Stuck for 6 h, it added danger in 67 of 17 356 outages, at most 490 s. A margin that grows with the reading's age removes this.
- **What limits this.** The small science cost depends on where the targets lie, and the proton flux is assumed to arrive.

### 5.13 The radiation belt over the South Atlantic *(added 2026-12-26)*

([`RADIATION_BELT.md`](results/RADIATION_BELT.md), DL-190, DL-191 and DL-193)

A map of the inner belt was made from two polar satellites on days outside the test storms and carried down to 525 km along the magnetic field. SAMPEX, which flew near that height, puts the belt in the same place at about 0.3 of the strength, so the map is an upper value. Every arm switches off in the belt.

- **Per-pass protection still beats the baseline:** +0.055 [+0.040, +0.070] on the 49 past storms. The belt itself costs up to 0.050, in quiet weeks too, because one of the 16 targets lies in it.
- **One of the two marks failed.** At 50 pfu, 5.3 – 8.4 % of the danger measured near the belt on three storms lies where work is allowed (mark: 5 %). A check added afterwards shows trapped particles, most likely electrons, on shells just outside the closed zone.
- **Ten full simulations on five of the storms agree** with the computed values: no observation inside the belt, and at most 0.008 less science than the best assignment.
- **What limits this.** The model has no trapped electrons, and its map does not change with storms.

### 5.14 A warm-up after every switch-on *(added 2026-12-26)*

([`SWITCHING_COST.md`](results/SWITCHING_COST.md), DL-183 and DL-192)

The 49 past storms were run again with a payload that cannot observe for 5, 15 or 30 min after each switch-on. The rule was published before the runs.

- **Per-pass protection meets the rule at all three:** +0.055 [+0.040, +0.071], +0.029 [+0.021, +0.037] and +0.0007 [+0.0001, +0.0014], with no added unprotected hazard. *(Added 2026-12-30:)* the hazard here is protons. The rule is not shown to be safe for heavy ions: solar iron fast enough to pass 10 mm of aluminium or more also arrives where it is open (§5.37).
- **At 30 min nothing useful is left.** Most gaps between dangerous passes are then too short to use, and per pass becomes the baseline.
- **What limits this.** Wear, energy and failures at switching are not modelled.

### 5.15 What storms cost in a year *(added 2026-12-26)*

([`YEARLY_STORM_COST.md`](results/YEARLY_STORM_COST.md), DL-196)

The recorded runs of the 49 past storms, summed by calendar year over 1997 – 2017. A lost day is the science that the four spacecraft together make in a quiet day.

- **A typical active year costs 6.4 days with the baseline and 3.8 per pass.** The worst year, 2001, costs 13.3 and 8.1. Per pass wins back 40 % of the loss of all 21 years.
- **Seven years have no storm of 100 pfu,** and so no cost at that threshold. Active years are those with the most storm hours, so the contrast itself is no finding.
- **What limits this.** Weaker storms and the ends of long ones are not counted, so the storm time is a lower bound.

### 5.16 The storm shutdowns of a real satellite *(added 2026-12-26)*

([`CALIPSO_SHUTDOWNS.md`](results/CALIPSO_SHUTDOWNS.md), DL-198)

NASA's CALIPSO flew in low polar orbit, and its public log gives the times at which the payload was switched off for solar protons. These are measured shutdowns beside measured flux; the orbit, the danger zone and the rules are modelled.

- **The payload was off for 164.8 days in 27 events of 2006 – 2017.** With a limit of 10 pfu the satellite was in danger for 22.2 of them (13 %). *(Updated 2026-12-27:)* the limit was assumed then; NASA's final report documents it ([`PUBLISHED_RESTART_TIMES.md`](results/PUBLISHED_RESTART_TIMES.md#calipsos-documented-limits)).
- **Most of the time that could be kept needs no new idea.** Switching back on when the flux falls keeps 83 days, protection only around the dangerous passes a further 44.
- **The further part needs a payload that restarts within minutes:** 20 days with a 15 min warm-up, almost none with 30 min. CALIPSO's own restarts took hours.
- **What limits this.** One satellite, and only its limit for protons above 10 MeV is modelled. Time off includes checks and recovery, so not all of it is avoidable. It was typically switched off near 21 pfu (median), below all the limits of 50 to 200 pfu used here.

### 5.17 Sharing work with 8 and 12 spacecraft *(added 2026-12-27)*

([`FLEET_SIZE.md`](results/FLEET_SIZE.md), DL-194 and DL-199)

The formation was lengthened to 8 and 12 spacecraft, so that its ends never hear each other. A replay of the 49 past storms gives the advantage that sharing could reach; 30 full simulations on five of them show whether the spacecraft reach it. Both marks were fixed before the runs, and both are met at both sizes.

- **Coordination holds.** The simulated science is at most 0.0079 below the best assignment (mark: 0.02), without duplicates. The shortfalls equal those with four spacecraft on the same storms.
- **Sharing still wins** with the baseline protection: +0.075 over the static schedule at both sizes, [+0.063, +0.087] with 8 and [+0.063, +0.088] with 12.
- **More spacecraft add almost no science here,** because all pass the same targets, while the messages grow with the fleet.
- **The advantage still rests on different limits.** With equal limits it is about 0 at every size.
- **What limits this.** One plane and spacing, 16 regions far apart, five storms in full simulation, one seed and no faults.

### 5.18 The storms with lower radiation limits *(added 2026-12-27)*

([`LOWER_LIMITS.md`](results/LOWER_LIMITS.md), DL-200 and DL-201)

CALIPSO's payload was typically switched off near 21 pfu (§5.16), below all the limits used above. The 49 storms were replayed with the four limits divided by 2, 5 and 10, with marks fixed beforehand. All are met.

- **Storms then cost more.** With 20 / 20 / 10 / 40 pfu, the main case, the baseline keeps 0.683 of the science instead of 0.851.
- **Per-pass protection gains more:** +0.133 [+0.112, +0.154] instead of +0.062 (both for the best possible sharing), with no more unprotected hazard on any spacecraft. It avoids about 42 % of the loss at every set of limits.
- **Sharing work still wins,** +0.088 [+0.074, +0.103] over the static schedule in the main case with the baseline protection, and +0.052 with per-pass protection.
- **Ten full simulations** of the main case on five storms come within 0.0053 of the best assignment.
- **What limits this.** Restarts are free (§5.19 adds a warm-up), the radiation belt is left out, and the danger zone was checked at 50 pfu and more only (§5.23 adds both). The storms were chosen for peaks of 100 pfu or more, so the yearly cost of §5.15 cannot be carried over (§5.22 adds the smaller storms and the year).

### 5.19 How fast a payload must restart *(added 2026-12-27)*

([`RESTART_TIMES.md`](results/RESTART_TIMES.md), DL-202 and DL-203)

The gains of §5.18 assume payloads that restart at once. The replay was repeated with a warm-up of 0 to 180 min after every switch-on, with marks fixed beforehand. Both are met.

- **With a fifth of the limits,** per pass gains +0.127 with a warm-up of 5 min, +0.069 with 15 min, +0.031 with 20 min and +0.007 with 25 min (+0.133 without one), with no more unprotected hazard at any of them.
- **The longest useful warm-up is 20 min,** where useful means a gain of at least 0.02. With the original limits it is 15 min. The time between dangerous passes sets it (§5.20 tests other orbits).
- **Ten full simulations** at 15 min come within 0.0053 of the best assignment.
- **What limits this.** Only time is modelled, not wear or failures. The other limits of §5.18 apply.

### 5.20 Restart times on other orbits *(added 2026-12-27)*

([`OTHER_ORBITS.md`](results/OTHER_ORBITS.md), DL-204 and DL-205)

§5.19 was repeated on eight orbits, with a fifth of the limits and marks fixed beforehand. All are met.

- **On the near-polar orbits** (400 to 700 km, another node, 82°) per pass gains +0.121 to +0.128 with a warm-up of 5 min and +0.063 to +0.069 with 15 min.
- **The longest useful warm-up is 15 or 20 min on seven of the eight orbits,** down to 60°. From 25 min at most about a tenth of the gain is left on any orbit. It was expected to grow towards lower inclination and does not.
- **At 51.6°** storms cost 3 % of the science, and the gain is +0.020 without a warm-up and less with one.
- **No spacecraft had more unprotected hazard** on any orbit, storm or warm-up. Eight full simulations come within 0.0029 of the best assignment.
- **What limits this.** The radiation belt is left out (§5.23 adds it for the usual orbit), and at 70° and below the result depends more on where the edge of the danger zone lies. The other limits of §5.18 and §5.19 apply.

### 5.21 How fast real instruments restart *(added 2026-12-27)*

([`PUBLISHED_RESTART_TIMES.md`](results/PUBLISHED_RESTART_TIMES.md), DL-206; assistant draft, owner verification pending)

A search of published documents, not a survey.

- **Restarts within 5 min have been done in orbit:** two high-voltage X-ray detectors on CubeSats, less than 3 and 3.8 min. A CubeSat radiometer needed several minutes.
- **The one small infrared camera with a figure needs about 20 min** to cool its detectors. Large missions took days to recover, which is not their shortest possible restart.
- **Switching off around the poles on every orbit is established practice** for such detectors and not new here. What was not found is its use only during solar proton storms, a comparison with shutting down for the whole storm, or a restart time required for it.

### 5.22 Smaller storms, and the year at lower limits *(added 2026-12-27)*

([`SMALL_STORMS.md`](results/SMALL_STORMS.md), DL-207 and DL-208)

The 62 solar proton events of 1997 – 2017 that peak from 10 to below 100 pfu, replayed with a fifth of the limits. Marks fixed beforehand are met.

- **They cost 2.5 % of the science each,** against 32 % for the 49 larger storms. 40 of them cost nothing.
- **Per pass is better there but not worth having:** +0.0065 at a warm-up of 15 min, with no more unprotected hazard.
- **All 111 storms cost 11.9 days of science in a typical active year** with the baseline, 7.0 per pass with an instant restart and 9.5 with 15 min. The smaller storms hold a tenth of the loss.
- **What limits this.** About a tenth of the hours at or above 20 pfu lie in no window, so the yearly numbers are somewhat low. They come from the best assignment, not from full simulations.

### 5.23 The radiation belt and the danger zone at lower limits *(added 2026-12-27)*

([`LOW_LIMIT_BELT.md`](results/LOW_LIMIT_BELT.md), DL-209 and DL-210)

§5.10 and §5.13 were repeated with a fifth of the limits, at 10, 20 and 40 pfu. Three of the four marks fixed beforehand are met.

- **Per pass still gains with the belt:** +0.118 [+0.099, +0.136] with an instant restart and +0.050 [+0.042, +0.058] with 15 min, instead of +0.133 and +0.069. The belt costs 5 – 11 % of the science in quiet weeks too.
- **Away from the South Atlantic the cleared region was safe down to 10 pfu:** 704 s of 2 150 satellite-hours.
- **The safety mark near the belt failed at all three limits,** on the three storms that failed at 50 pfu: up to 11.8 % of the danger measured there lies where work is allowed (mark: 5 %). The conventional shutdown meets most of it too; per pass adds 27 – 30 %.
- **It is trapped radiation that the belt map lacks,** not a leak of storm protons, and in two of the three storms it was there before the storm. In January 2005 electrons alone do not explain it.
- **Ten full simulations** come within 0.0053 of the best assignment.
- **What limits this.** The satellites flew at 807 – 870 km, not 525 km. No repair was tried, because it would have been tuned on the test storms (§5.24 tries one on others).

### 5.24 A wider closed zone over the South Atlantic *(added 2026-12-28)*

([`WIDER_ZONE.md`](results/WIDER_ZONE.md), DL-211, DL-212, DL-215 and DL-216)

A zone drawn from where the magnetic field can hold trapped particles was sized on 41 large storms and tested on 58 smaller ones whose satellite files had not been read. All four marks fixed beforehand are met.

- **It closes the gap of §5.23:** 48 s of 3 030 h of measured danger are left open at 10 pfu, against 46 896 s with the belt map alone.
- **Closed only during alarms, it lets per pass add nothing** to the exposure of the conventional shutdown near the belt, and the gain stays at +0.114 [+0.096, +0.133], or +0.050 [+0.042, +0.058] with a 15-minute restart.
- **That does not make either protection safe there.** The conventional shutdown works through 40 h of this danger. Closing the zone always removes most of it and costs 6 % of the science in quiet weeks, 7 % with a 15-minute restart.
- **Fifteen full simulations** on five storms come within 0.0027 of the best assignment, and per pass keeps 0.079 to 0.199 more than its baseline on each, with either use.
- **What limits this.** Satellites at 807 – 870 km, test storms below 100 pfu, and full simulations on five storms only, without a warm-up. The cost in quiet weeks comes from the replay.

### 5.25 When per-pass shutdown is worth it *(added 2026-12-28)*

([`WORTH_RULE.md`](results/WORTH_RULE.md), DL-213 and DL-214)

A rule with no fitted number gives the share of a whole-storm shutdown that a mission saves by shutting down around the dangerous passes only. It was tested on 16 random orbits in the simulator and on polar satellites. Three of the four marks fixed beforehand are met and one failed.

- **The calculator,** from orbit and restart time, is off by 0.018 on average and makes the same yes or no as the simulator in 141 of 144 cases.
- **The one-line formula for near-polar orbits failed its mark:** off by up to 0.041, where 0.03 was allowed, and always too hopeful. It ignores that a higher orbit reaches the edge sooner. A correction found afterwards is untested.
- **Near-polar orbits save nothing from a restart of 30 min,** and 0.025 to 0.089 at 25 min; the radiation limit hardly changes the share.
- **Satellites measured clear stretches of 36.8 min** (median, 10 pfu), where the formula gives 35.7. At 40 pfu only four storms carry this check.
- **What limits this.** The simulator test shares its model of the edge with the rule. The South Atlantic is left out. The idea of using only long enough windows is not new.

### 5.26 Starting the warm-up before the danger is over *(added 2026-12-29)*

([`EARLY_WARMUP.md`](results/EARLY_WARMUP.md), DL-220 and DL-221)

§5.19 starts every warm-up after the pass. Two rules without a tuned number start it earlier, so that the payload is ready when the track is clear. They were replayed on the 49 storms with a fifth of the limits and marks fixed beforehand. All are met.

- **A payload that may be powered, but not used, in the danger zone** gains +0.135 with a warm-up of 15 min instead of +0.069, and stays within 0.005 of an instant restart up to 25 min. The price: at 15 min it is warming up for 83 % of its time in danger.
- **A payload that must stay off there** can use only the safety margin around the zone. It gains 0.023 more than the present rule at 10 and 20 min and 0.003 more at 15 min. Its longest useful warm-up stays 20 min; 25 was expected.
- **No storm was worse** than with the present rule, and the unprotected hazard is the same on every spacecraft. Ten full simulations at 15 min come within 0.0053 of the best assignment.
- **What limits this.** Whether a payload may be powered in danger is an assumption about the instrument; only time is counted, not dose. The uneven gain depends on where the targets lie. The idea came from results on the same storms, and an early start-up has been flown before (§5.21).

### 5.27 How many switch-ons are needed *(added 2026-12-29)*

([`SWITCH_BUDGET.md`](results/SWITCH_BUDGET.md), DL-222 and DL-223)

With a fifth of the limits per-pass protection switches a payload on 99 times per storm, against 1.5 with the baseline. Marks were fixed beforehand and both are met.

- **Few are needed.** In five full simulations 9.3 % of the switch-ons were followed by an observation. Leaving out the others changes no science.
- **A daily limit costs little.** With the best choice of stretches 4 switch-ons a day keep all of the science on each of the 49 storms, 2 keep 91 % of the gain and 1 keeps 60 %.
- **What limits this.** The best choice knows the whole storm. The scenario has few targets, and a payload that observes all the time would need every stretch. How much wear a switch-on causes is not modelled.

### 5.28 A danger zone drawn with the real magnetic field *(added 2026-12-29)*

([`REAL_FIELD_MAP.md`](results/REAL_FIELD_MAP.md), DL-224 and DL-225)

The margin and the guard cover the errors of an edge that is placed with a tilted dipole. With the full magnetic field a tighter rule was chosen on the 26 large storms of even years and tested on satellite files of storms that had no part in it. Two of the five marks fixed beforehand failed, and the present rule stays.

- **It was not safe enough.** At 10 pfu it left 0.11 % of the measured danger open on the 18 large test storms, where 0.05 % was allowed and the present rule leaves 0.02 %. One storm, January 2005, has 69 % of it.
- **The dipole with a shorter guard failed in the same way,** so the present margin and guard are not waste.
- **The gain was real but small:** +0.011 at the limits used so far and +0.023 at a fifth of them, a little under half of it from the map and the rest from less caution.
- **What limits this.** Part of the open danger may be electrons that the detector cannot tell apart. A setting between the two rules was not tried, because it would need storms that nothing here has seen.

### 5.29 Protons met with the power on *(added 2026-12-29)*

([`POWERED_DOSE.md`](results/POWERED_DOSE.md), DL-226 and DL-227)

The other sections count time above a flux limit. This one counts protons above 16, 35 and 70 MeV, as polar satellites measured them, and asks how many arrive while a payload is powered. Switching off keeps none out. All three marks fixed beforehand are met on 18 large storms.

- **Per pass adds almost nothing away from the South Atlantic:** at most 0.13 % of the storms' protons, an upper value that is mostly noise. The conventional shutdown lets through 0.12 to 4.5 % itself, more at every energy and limit.
- **Over the South Atlantic it needs a closed zone.** Without one it adds 3.6 ordinary belt days per storm at 10 pfu, almost three times what a large storm brings above 70 MeV. With the wider zone of §5.24 closed during alarms it adds none.
- **On smaller storms the answer is weaker.** They had no mark. At 10 pfu the upper value is 1.5 % above 35 MeV and 6.4 % above 70 MeV, because the same noise is set against far fewer protons.
- **What limits this.** Counts are not dose; §5.32 gives the dose behind thick shields. No part or damage is modelled. The early warm-up of §5.26, which powers payloads inside the danger zone, is not covered.

### 5.30 The storms of 2023 – 2026 against polar satellites *(added 2026-12-29)*

([`RECENT_STORMS.md`](results/RECENT_STORMS.md), DL-228 and DL-229)

Per-pass protection was tested on 14 storms whose satellite files had not been opened, with marks fixed beforehand. **Two of the three marks that could be tested failed as registered.**

- **As registered,** 0.18 to 1.26 % of the measured danger lay where the rule works; 1 % was allowed, and 0.05 % by the stricter mark. In strong magnetic disturbance it was at most 0.42 %, within its mark.
- **The cause was in the archive.** For up to 1 h 43 min the file of one MetOp satellite holds the counts of the other. The bias voltage of the detectors shows which satellite they belong to.
- **Without the misfiled counts** 16 s of 369 h are left open, one corrupted value, and 0 s in strong disturbance. All three marks are then met. The filter uses no count, but it was written with the failure known.
- **No less cautious rule was found:** on the 102 old storms none of 90 clears more time without leaving more danger open.
- **What limits this.** Half of the counts are set aside as electrons. Counting them all as protons, nothing is left open in May 2024, November 2025 and January 2026, but 4 400 s of 690 h are in the other storms: 0.18 % at 10 pfu to 0.57 % at 200, and 1.4 to 25.8 % in the storm of 30 May 2025. The marks would then fail, mostly through NOAA-18 in its last days.

### 5.31 A payload that observes all the time *(added 2026-12-29)*

([`ALWAYS_ON.md`](results/ALWAYS_ON.md), DL-230 and DL-231)

The 49 past storms were counted again for a payload that observes whenever it is on, with a fifth of the limits. **Two of three marks are met; the one on few switch-ons failed.**

- **Per pass is worth more to it.** It keeps 0.822 of its observing time instead of 0.592. The time with at least one of the four payloads on rises from 0.681 to 0.861, and a daily map of the ground from 0.687 to 0.881. With a restart of 15 min about half of the gain is left; the longest useful restart is 20 min.
- **Few switch-ons are not enough.** Four a day keep 18 % of the gain in observing time, where they kept all of the science with few targets (§5.27).
- **Taking turns helps a close formation.** With at most 8 a day each, chosen together, the team keeps 99.8 % of its gain with 26 switch-ons per spacecraft and storm instead of 99.
- **The poles gain nothing.** Below 30° of latitude per pass removes the loss; above 60° it gains 0.001.
- **What limits this.** A count on the replay, not a simulation. The turns know the whole storm. The radiation belt is left out, and all observing time is worth the same.

### 5.32 From proton counts to dose behind aluminium *(added 2026-12-29)*

([`SHIELD_DOSE.md`](results/SHIELD_DOSE.md), DL-232 and DL-233)

The counts of §5.29 were turned into dose in silicon at the centre of an aluminium sphere. The method is that of NIST's SHIELDOSE-2 and agrees with it within 7 %. **One of two marks failed for thin shields.**

- **Tests of the method.** On 58 published storm spectra it is right within 9.5 to 30 %, as required. Against GOES-18 in 14 storms it gives 0.76 of the dose behind 10 and 20 mm, within the mark, but 0.23 and 0.52 behind 2 and 5 mm. So doses are given for 10 and 20 mm only.
- **The likely cause** is a filter for electrons that also drops slow protons. The two thick shields do not depend on it.
- **Per pass adds almost nothing:** at most 0.067 % of the dose of the large test storms behind 10 mm and 0.107 % behind 20 mm, provided that the wider zone is closed over the South Atlantic.
- **Most large storms are small in dose.** The median one brings 0.73 rad behind 10 mm, an ordinary day in the belt 1.7. This holds for about 840 km only: at 525 km the belt map of §5.13 gives about a tenth of the belt's protons and a published growth with height about a third (§5.34), so the median storm brings as much as about 1 to 4 belt days there. In the worst year the storms studied bring 140 rad and the belt about 640.
- **What limits this.** One point in a sphere, protons only, about 840 km, and total dose only. Single-event effects, a main reason to switch off, are not covered; §5.34 tries those of protons.

### 5.33 A live trial, running *(added 2026-12-29)*

([`LIVE_TRIAL.md`](results/LIVE_TRIAL.md), DL-234)

Every test above looked back. A scheduled job now saves NOAA's live readings and the prediction of the per-pass rule before a storm comes. Polar satellites will show afterwards whether it was right, by marks fixed beforehand. **There is no result yet,** and without a storm there will be none. It ends with the fifth storm that brings an hour of measured danger, or on 31 December 2027.

### 5.34 Upsets by single protons *(added 2026-12-30)*

([`PROTON_UPSETS.md`](results/PROTON_UPSETS.md), DL-236 and DL-237)

The counts of §5.29 were turned into bit flips and crashes of eight real parts behind 10 and 20 mm of aluminium, with published cross-sections. **The question was whether a storm matters beside the radiation belt. It has no answer, because the check in orbit failed.**

- **The failed check.** On 7 storm days the method gives 3.9 times (10 mm) and 2.5 times (20 mm) the extra flips that the recorders of OrbView-2 counted, in ordinary belt days. A factor of 2 was allowed. Thicker walls around the recorders would explain it, but their shield is not published.
- **The other checks.** The weights are right on published spectra in all 16 cases. Against GOES-18, 15 of 16 cases are met. The FPGA's configuration memory behind 20 mm failed and gets no number.
- **Upsets per storm.** In a typical large storm behind 10 mm, 64 and 31 bit flips in two commercial memories, about one or less in every other part, and 0.015 crashes of a Raspberry Pi. In July 2000 about 100 times as many.
- **What limits this.** For three memories over 90 % of the upsets come from slow protons, where published methods differ by up to 12 times. Heavy ions, the reason that NASA names for CALIPSO's shutdowns, are not covered.

### 5.35 Few switch-ons, chosen on board *(added 2026-12-30)*

([`ONLINE_SWITCHING.md`](results/ONLINE_SWITCHING.md), DL-235 and DL-238)

§5.27 and §5.31 found that few switch-ons are enough, but chose them with the whole storm known. Here rules choose step by step, from what a satellite knows at that moment. They were chosen on 28 storms and tested on 21 others. **Three of four marks are met and one failed.**

- **At the full number hindsight is not needed.** With 4 a day for few targets and 8 each for four satellites in turns, the rules keep 0.982 to 0.998 of the gain with hindsight, and no storm loses more than 0.006 of a quiet week against it.
- **The failed mark: half of that is not dependable with a restart of 15 min.** The rule for turns keeps 0.862 of the hindsight gain, where 0.9 was needed. The rule for few targets does worse than the baseline on one storm. In the storms examined an alarm ended, came back and ended again, and no switch-on was left for the second end.
- **A plain daily counter is mostly worse than the baseline.** It spends the switch-ons during the alarm and has none when the alarm ends.
- **The rules need contact.** With 30 % of the reports lost they hold. With none at all, 0.27 to 0.59 of the gain is left. Turns fixed in advance kept 0.96 to 0.99 on the building storms; this was tried after the result and has no test.
- **The planner must be told which payload is powered.** In simulations of two storms it otherwise gave 28 and 43 % of the science to a payload that the rule keeps off. Once told, it kept at least 98.6 %.
- **What limits this.** A replay with predicted tracks taken as exact, one orbit and one set of targets, and storms that earlier studies had used.

### 5.36 Danger measured at the energy of the limits *(added 2026-12-30)*

([`TEN_MEV_CHECK.md`](results/TEN_MEV_CHECK.md), DL-240 and DL-241)

The checks of §5.10, §5.23 and §5.30 counted protons above 16 MeV. The limits are for protons above 10 MeV, 2 to 4 times as many over the poles. The rule was scored again on 100 of 116 storms with two estimates at 10 MeV, and a mark counts only if both meet it.

- **The looser mark is met everywhere:** at most 0.45 % of the measured danger is open (1 % allowed), and 2.7 % on any storm (5 % allowed).
- **The strict mark, 0.05 %, failed on the small storms** at 20 pfu. At 10 pfu these instruments cannot show it on any set. At 50 pfu and more it is met.
- **Most of what is open is not storm radiation.** It lies in a strip just west of the box with which the project leaves out the South Atlantic, where quiet days show the same counts: the inner radiation belt. By its definition, the wider zone of DL-212 covers 2 913 of the 2 929 open samples near the equator, but as coded it ends at 120° W and covers 2 170. At the simulated 525 km none of these places lies in the zone.
- **The method failed its first validation** and was repaired on days outside all storms. On four other weak events it then agreed with GOES-16 within a factor of 2 in 92 % of the passes. Two checks on calculated spectra stay failed.
- **What limits this.** 16 of the 58 small storms are left out for want of a good comparison over the caps. With them, one storm would break the looser mark. With every count taken as a proton, the looser mark would fail on small storms.

### 5.37 Heavy ions and the per-pass rule *(added 2026-12-30)*

([`HEAVY_IONS.md`](results/HEAVY_IONS.md), DL-242 and DL-243)

NASA gave heavy ions as the reason for CALIPSO's shutdowns, and the per-pass rule was tested on protons only. **It is not shown to be safe for heavy ions.**

- **By arithmetic,** solar iron that just gets through 10 mm of aluminium reaches 48 to 52° of invariant latitude, and the rule opens up to 53.8° on a polar orbit. Of this iron 1.4 to 12 % arrives in open time (corrected in §5.38: 3.0 to 14 %). Helium and oxygen that just get through do not; the guard of 120 s keeps them out, the margin of 5° alone would not.
- **By measurement the question stays open.** In 26 storms seen by SAMPEX no storm failed. All storms together meet the mark of 1 %, but one of 22 storms for thin walls and four of 10 for thick ones have too few ions to decide.
- **The mark for thick walls that was met cannot be relied on.** Compared with the satellite ACE, the deep channel counts about 120 times too much in the hours with the most protons, probably protons that look like an ion.
- **The amount is small as far as it can be estimated:** at most some tens of iron ions per cm² behind 10 mm in a large storm, beside about 190 from cosmic rays in 8 ordinary days of 2001 – 2003.
- **What limits this.** Iron is not measured apart, the detector was on for a quarter of the open time, and the iron spectrum is carried on beyond what was measured.

### 5.38 What a larger margin costs *(added 2026-12-30)*

([`LARGER_MARGIN.md`](results/LARGER_MARGIN.md), DL-244 and DL-245)

A payload that is switched off because of heavy ions cannot use today's rule (§5.37). Larger margins that would keep solar iron out by arithmetic were replayed on the 49 past storms. **This tests their cost, not their safety.**

- **With a fifth of the limits every setting met its mark.** With 15.5° of margin, the setting that has a reserve for a moving edge, per pass gains 0.125 over the normal shutdown with an instant restart and 0.031 with 15 min (today 0.133 and 0.069).
- **With the limits used so far, 12.5° and 15.5° failed.** With a 15-minute restart they gain 0.016 and 0.015 of the science, where 0.02 was needed. 10.5° met the mark with 0.022, but it has no reserve.
- **A payload that always observes** keeps 77 % of today's gain with 15.5° and an instant restart, and about 48 % with 15 min.
- **Ten full simulations** with 10.5° come within 0.007 of the best possible sharing (mark: 0.02).
- **A correction to §5.37.** The guard in that arithmetic was 130 s, not the 120 s of the simulator. With 120 s, 3.0 to 14 % of the iron that just gets through 10 mm arrives in open time, and every margin that keeps it out is 0.5° larger.
- **What limits this.** Where iron arrives is arithmetic for a quiet field, and that its edge moves like that of the protons is assumed.

### 5.39 The storms since 2023, and a repair of the switching rules *(added 2026-12-30)*

([`RECENT_GAIN.md`](results/RECENT_GAIN.md), [`SWITCH_REPAIR.md`](results/SWITCH_REPAIR.md), DL-246 and DL-247)

Two questions on storms that had no part in the answers so far.

- **The gain holds on the 14 storms of July 2023 to January 2026, and it is smaller.** With a fifth of the limits per pass gains +0.093 [+0.060, +0.126], and +0.048 [+0.030, +0.066] with a restart of 15 min, 0.7 of the gain on the 49 older storms. With the original limits and 15 min it is +0.016 [+0.007, +0.024]. In the replay no storm is worse and no spacecraft is unprotected for longer. All four marks are met; 18 full simulations come within 0.012 of the best.
- **Duration decides.** The gain follows the hours above 20 pfu (correlation 0.97, seen afterwards), not the peak. Two long storms of 208 and 374 pfu bring a third of it.
- **With the South Atlantic belt and the wider zone of §5.24** *(added 2026-12-30, [`RECENT_BELT.md`](results/RECENT_BELT.md), DL-251 and DL-252)* the gain with a fifth of the limits is +0.081 [+0.053, +0.110], and +0.036 [+0.022, +0.050] with 15 min, again 0.7 of that on the older storms. Per pass keeps more on all 14. All three marks are met; eight full simulations with an instant restart come within 0.003 of the best.
- **The zone holds on these storms** *(added 2026-12-30, [`RECENT_ZONE.md`](results/RECENT_ZONE.md), DL-253 and DL-254)*. Near the South Atlantic polar satellites measured 772 h of danger at 10 pfu, of which 80 s are open with the zone and 2.1 % with the belt map alone (11.9 % on the storm of June 2024). What the map misses begins with May 2024, lies at L = 2.2 to 3.4 and looks like electrons; others measured new belts there after that storm. All three marks are met, the strict one too.
- **The original limits with an instant restart were known** on 13 of these storms (§5.9) and have no mark. Four storms gain nothing there, and in the simulations two of them end 0.005 lower.
- **The repair of §5.35 holds on 76 new storms.** A payload now always switches on when the alarm is over, if need be with a switch-on of the next day. With half the switch-ons the rules keep 0.961 to 0.986 of the gain with hindsight. The old rule for turns failed again there, with 0.886.
- **One mark failed: turns fixed in advance, without any contact.** For few targets with 15 min they keep 0.936, where 0.95 was needed. One storm makes most of the difference; its alarm ended three times on one day, the fault that the repair removes, but the fixed turns do not have the repair.
- **What limits this.** 14 recent storms, weaker than the older ones. 36 of the 76 storms carry the second result. A replay, protons only.

### 5.40 The rule and the closed zone near the simulated height *(added 2026-12-30)*

([`LOW_HEIGHT_CHECK.md`](results/LOW_HEIGHT_CHECK.md), DL-248 and DL-249)

Every check against real satellites was made at about 840 km; the formation flies at 525 km. The telescope PET on SAMPEX measured protons at 450 to 690 km, in 26 storms and on 68 quiet days of 1997 to 2003. **The strict mark failed; all others are met.**

- **Strict mark, outside the South Atlantic:** at most 0.05 % of the danger may lie where work is allowed. By one of two readings it is 0.058 % at 10 pfu and 0.055 % at 200 pfu. Most of that is single proton counts and isolated readings after a gap, which the mark counts all the same.
- **The per-pass rule holds** by the mark of 1 %: at most 0.06 % open in all, and 0.6 % on any storm.
- **The wider zone of §5.24 holds near the belt:** at most 0.01 % of the danger is open, against 7 to 17 % with the belt map alone.
- **The strongest hours are outside the marks.** For 287 h GOES read 1000 pfu or more, and no independent event tests the instrument's scale there. That time adds 27 to 33 s of open danger, of which 12 s, on 14 July 2000, are real storm protons 13° below the edge.
- **What limits this.** One telescope that looks one way; its first validation failed and its scale was set again, on the polar caps of the same storms; danger above 10 MeV is carried down from 19 MeV.
- **The guard in these checks** was up to 8 s longer than the simulator's 120 s, here and at 840 km. Repeated with a guard no longer than 120 s, no mark changes its verdict (DL-250).

### 5.41 A learned edge of the danger zone *(added 2026-12-31)*

([`LEARNED_EDGE.md`](results/LEARNED_EDGE.md), DL-255 and DL-256)

The fixed margin of 5° costs more science than anything else a rule could change (§5.11), and tighter rules made by hand were unsafe. A model of 250 boosted trees learned from polar satellites on 102 old storms where 10 pfu or more is met. **It is safe for protons and not worth having here.**

- **Safe on storms it had not seen.** On the 14 storms since July 2023 it leaves none of 369 h of proton danger open and clears 49.0 % of the storm time, today's rule 44.5 %. The wider zone over the South Atlantic is closed for both; without it the model had no advantage on the old storms.
- **One of four marks is missed.** At a fifth of the limits the science rises by +0.009 [+0.003, +0.016], and by +0.002 with a restart of 15 min. The mark for being worth having was 0.02. On 49 older storms the gain is the same.
- **It opens places to electrons.** With every count taken as radiation it leaves 0.35 % open at 10 pfu, today's rule 0.01 %, nearly all at L = 2.5 to 4. The wide margin had kept payloads out of there without meaning to.
- **What limits this.** The 14 storms had served earlier checks; protons above 16 MeV at about 830 km. The present rule stays.

### 5.42 An always-observing payload with everything at once *(added 2026-12-31)*

([`TOGETHER_ALWAYS.md`](results/TOGETHER_ALWAYS.md), DL-259 and DL-260)

Belt, wider zone, a restart after every switch-off and few switch-ons chosen on board had each been tested without the others. **Five of six marks are met with all of them together, and one failed:** with 4 switch-ons a day and an instant restart the rule keeps 0.898 of the hindsight gain, where 0.9 was needed.

- **With 8 a day the gain holds.** On the 14 storms since July 2023 at least one of four payloads is on for 0.100 more of the time than with the conventional shutdown, and for 0.035 more with a restart of 15 min. No storm is worse.
- **The rule of §5.39 does not survive the belt with 4 a day,** because it switches all four on again after every crossing. The new one lets a single payload work while there is no alarm.
- **The price:** the time on of all four together falls by more than 0.4 of the window. This is only for a team that sees the same ground and is in contact.
- **What it is not:** a simulation. It counts on the replay.

### 5.43 The combined protection when something fails *(added 2026-12-31)*

([`TOGETHER_FAULTS.md`](results/TOGETHER_FAULTS.md), DL-261 and DL-262)

Nine faults, one at a time, on 13 building storms and in 11 full simulations, for per-pass protection with belt, wider zone, few switch-ons and a restart of 15 min together. **Five of six marks failed.**

- **A payload that dies unnoticed** makes the combination worse than the conventional shutdown on 9 of 13 storms: the others leave its targets to it. A satellite that is lost altogether does no such harm, because its silence is noticed.
- **A missing radiation feed raises no alarm,** in any kind of protection. If it fails 2 h before the storm, a payload has its power on in danger for 5.0 h per storm with the conventional shutdown and 1.2 h with the combination.
- **Taking a missing feed as an alarm** removes this danger on every storm and keeps 0.940 of the science, where 0.95 was asked. It is not adopted.
- **The other faults cost little:** at least 0.85 of the gain is left with no contact, lost messages, a lost satellite or a wrong magnetic reading.

### 5.44 All improvements together *(added 2026-12-31)*

([`ALL_TOGETHER.md`](results/ALL_TOGETHER.md), DL-257 and DL-258)

Per-pass protection, belt, wider zone, a restart of 15 min and at most 4 switch-ons a day, all at once, in 36 full simulations of the 14 storms since July 2023. **Two of five marks failed, narrowly.**

- **The gain holds:** +0.031 [+0.017, +0.046] of a quiet week over the conventional shutdown, with 815 switch-ons instead of 2 585.
- **One storm is below the conventional shutdown,** January 2024, by 2 of 1 136 points. No storm was allowed to be.
- **It keeps 0.880 of the gain without a limit on switching;** 0.9 was needed. The limit costs 8.6 %, the agents 3.4 %.
- **The rule of §5.39 does not fit the belt.** The one used here was developed on older storms.

### 5.45 A missing radiation feed as an alarm *(added 2026-12-31)*

([`FEED_WATCH.md`](results/FEED_WATCH.md), DL-264 to DL-269)

A satellite that has had no new proton reading for 40 min acts as in an alarm. Chosen on 8 storms, tested once on 35 others in a replay. **All four marks are met,** for the conventional shutdown, per pass and the combination.

- **The gap of §5.43 is closed.** With the feed gone 2 h before a conventional alarm, each satellite is on in danger for about 5 h per storm today; the rule adds none.
- **What is left is the wait:** about 3 min per satellite and storm if the feed fails with the alarm itself.
- **False alarms:** none that cost science without an outage. A day without data in calm costs 10 % of a quiet week.
- **The combination keeps its lead** with outages, +0.031 [+0.022, +0.040].
- **In the supervisor as an option** (DL-266, DL-267). On 43 storms it acts in exactly the steps of the tested rule. In 16 full simulations of two storms nothing was observed in danger with it, against 690 s and 590 s without.
- **The default for new storm configurations** (`schema_version: 2`, DL-268, DL-269). In 32 more simulations, of two other storms and four other planners, its three marks are met. Recorded studies are version 1 and unchanged.

### 5.46 A payload check on board *(added 2027-01-01)*

([`PAYLOAD_CHECK.md`](results/PAYLOAD_CHECK.md), DL-270 and DL-271)

The satellite checks its payload after each restart and every 5 min. After two bad results in a row it switches it off for a day and reports it as off. Chosen on 8 storms, tested once on 35 others with six kinds of dead payloads, and in 12 full simulations. **One of five marks failed.**

- **Failed:** with a poor check (10 % missed, 1 % false) and two dead payloads, January 2026 is 0.039 of a quiet week below the conventional shutdown. The check had called a sound payload dead.
- **With a good check** (2 % and 0.1 %) all marks are met. The gain over the conventional shutdown with the same dead payload is 0.041 to 0.055, where the combination without a check loses 0.03 to 0.15 in five of the six cases.
- **Nothing is lost when nothing is dead,** and no danger is added on the mean.
- **The conventional shutdown suffers from dead payloads as well:** its plan gives them observations. With two dead it makes 334 and 323 points of 416 and 483 possible.

### 5.47 The combination and its repairs in the simulator *(added 2027-01-01)*

([`PAYLOAD_POWER.md`](results/PAYLOAD_POWER.md), DL-272 and DL-273)

Few switch-ons chosen on board and the payload check are now an option of the simulator, and were tested together with the alarm for a missing feed: 43 storms in a replay, six combinations of faults, and 16 full simulations. **One of six marks failed.**

- **Failed:** on three of 35 storms the power is on in danger 90 to 300 s longer than with the conventional shutdown, where 60 s was allowed. The count leaves out restarts that the conventional shutdown broke off; with them both are equal on these storms.
- **It is the rule that was studied:** the power is on in the same steps, 71 million of them, and the simulations make the same observations.
- **Both repairs work together.** With the feed gone for a day the gain over the conventional shutdown is +0.036 [+0.027, +0.046] with one dead payload and +0.032 [+0.022, +0.041] with two.
- **It stays off by default** and runs with one planner.

### 5.48 A model that learns from every new storm *(added 2027-01-02)*

([`LEARNING_MODEL.md`](results/LEARNING_MODEL.md), DL-276 and DL-277)

The learned edge of section 5.41 is fitted again after every storm, which the model is first judged on. Rehearsed once on the 14 storms since July 2023, in order of time. **One of three marks failed.**

- **Failed:** the error on later storms did not fall: +0.0018 [−0.0012, +0.0047] in log loss against the model that never learns, better on 5 of 13 storms.
- **It stays safe:** 0 s of 369 h of measured proton danger left open, and as much of the storm time cleared as before (49.05 % against 49.01 %).
- **It runs since 2 January 2027** as a weekly job beside the live trial, on a branch of its own. Nothing in the simulator uses it.

## 6. Negative results

([`NEGATIVE_RESULTS.md`](results/NEGATIVE_RESULTS.md); 96 runs, hypotheses fixed before the run; [`RESYNC_COMPARISON.md`](results/RESYNC_COMPARISON.md); [F6](figures/rerun_current/README.md#f6-data-latency-and-onset-hazard), [F7](figures/rerun_current/README.md#f7-b4-ownership-re-sync-tasks-lost-while-available))

1. **B4's hand-on can split ownership.** Under A1, B4 completed 104 tasks on 7 Oct 2024 against 276 in its baseline (retention change −0.50); B3 + timeout lost nothing. Cause (N1): B4 hands tasks on using peer-mode views refreshed only every 30 s. In a close formation the spacecraft protect almost together, so a task can go to a successor that is already protected and never takes it, and with no handback the views never agree again. Cycling protection makes this frequent.
2. **B4's four "recoverable" Phase 5 losses** (N2): 2 of 4 are splits; the other 2 were protected after their slots had begun.
3. **Remaining baseline hazard is at onsets** (N3, N6). Every unprotected interval in every baseline, spread and latency run starts with its hazard episode, and all of A2's extra hazard is at onsets. It falls with data latency on all four storms tested and is 0 at 0 s latency (a non-causal bound) on all of them; at 300 s, the earliest physical value, it is 0 on two of four. On 18 Jul 2023, up to 600 s the onset is entirely latency-bound.
4. **Without look-ahead, protection follows the orbit, not the hazard** (N4): 91 % of its protection spans start and end outside hazard.
5. **Spreading adds hazard to trailing spacecraft** (N5): at 5 000 km, 140 / 280 / 150 s on sc01 – sc03 and none on sc00. That analysis did not establish why. *(Updated 2026-12-22.)* A later recorded diagnostic does, for this one storm ([`RECORDED_DIAGNOSTICS.md`](results/RECORDED_DIAGNOSTICS.md); B4, seed 1): each spacecraft enters protection at the same moment at every spacing, and spacing decides only whether it is inside the access region while its radiation input lags the measured flux. Position matters, not trailing: the 20 km formation moved 5 000 km back gives its leader 140 s too.
6. **A fix for the split works only where peers hear each other** (DL-122 – DL-124). An ownership re-sync carried in status messages was designed, fixed and tested on the two reserved storms. There it was neutral (B4 had no split loss to recover). On the development runs (eleven storms and two spread formations), tasks lost while available fell from 260 (247 split) to 14 (none split), and the largest loss (347) returned to 919. In the 2 000 km formation, where two spacecraft share tasks without line of sight, it raised duplicates from 15 to 111 (every added one is a task of sc00 repeated by sc03, the pair that never has line of sight; [`RECORDED_DIAGNOSTICS.md`](results/RECORDED_DIAGNOSTICS.md)) and lowered the duplicate-charged utility by 0.113 of QUIET (as first recorded; not computed again). It costs 8 – 10 % more bytes in the close formation. It is not part of any baseline reported above.
7. **A cheaper fix for the split is only partial** *(added 2026-12-23; [`B4_STATUS_FIX.md`](results/B4_STATUS_FIX.md), 420 runs)*. Sending a status at once on a mode change cuts split tasks lost while available from 247 to 48 on the development jobs, for at most 0.17 % more bytes, but gains nothing under the default protection. The re-sync alone removes them all, and the two together are no better. The test storms had none to recover, so the benefit on unseen storms is untested.

## 7. Related work

From [`LITERATURE_REVIEW.md`](LITERATURE_REVIEW.md). Each row was drafted by the assistant from a full-text reading. The owner verified every claim below and the bibliographic metadata against the sources on 2026-11-16 ([`VERIFICATION.md`](literature/VERIFICATION.md), DL-133); the review's other analysis cells remain drafts. *(Corrected 2026-11-16, v2.0.1: this section previously marked every source unverified and said Starling coordinated observations on four CubeSats.)* P01 is blocked (no full text; P01S was read instead), P21 was paywalled, R07 was not started, and Priorities B – D (spec §15.1) were not reviewed. *(Note, 2026-12-23: R07 and Priorities B – D have since been entered as assistant drafts, DL-147. The owner has not verified them, and nothing here relies on them.)*

- **Flight precedent.** NASA's Starling 1.0 flew four CubeSats; its distributed onboard planning of dual-band GPS ionospheric observations over crosslinks ran on three of them (D01, D10, D11, P01S). AstraMesh cannot claim to be first at that. The Starling papers we read describe no space-weather response, protection modes or health beliefs.
- **Task allocation.** CBBA (P06) is B3; its guarantees assume synchronous rounds and a static connected network with no loss model, which AstraMesh violates by design. Satellite variants (P03) and decomposition-based scheduling (P19; with P02 as a related version) assume idealised networks. Rule-based redistribution after a loss (P09) is weak precedent for B4.
- **Faults.** Leader / follower fault separation in a swarm (P22) assumes instant communication.
- **Space weather.** Storm impact on a LEO network varies between planes and satellites (R01, preprint). Forecast value is framed as a cost-loss or false go / no-go decision (R02, R03). Operators trade service against hazard and ask for localised warnings (R05, preprint). The cutoff model rests on R08 and R09.
- **Gap.** Searches on 2026-11-10 found no paper that coordinates protection modes across a decentralised constellation under per-spacecraft space-weather risk. That is a statement about those searches, not proof that none exists, and G3 showed no improvement, so it is not claimed as a contribution. *(Added 2027-01-01.)* [`RESEARCH_MATRIX.md`](RESEARCH_MATRIX.md) sets each candidate contribution beside the prior work (assistant draft, owner review pending).

## 8. Limitations

- **Simulation only.** Synthetic spacecraft, tasks, links, faults and tolerances; a modelled hazard (GEO proxy flux, centred-dipole cutoff with a SYM-H shift measured only to about −150 nT, no shielding or local time; the South Atlantic Anomaly only in §5.13, §5.23, §5.24, §5.29 and §5.32). Nothing here is a radiation or flight-safety result.
- **One formation design:** four spacecraft in one plane, mostly 20 km apart; spreads tested on one storm. Fleets of 8 and 12 were tested in storms only, in one train (§5.17), and every fault result is for four. A count without a planner suggests that sharing work across different orbits would add little in storms *(added 2026-12-24; [`ORBIT_MIX_CHECK.md`](results/ORBIT_MIX_CHECK.md))*.
- **Small storm samples** (except §5.9 and §5.11 – §5.15, 47 or 49 storms, and §5.10, 44): n = 1 – 6 storms per comparison (one for May 2024, the spread runs and the S11 replay; two for the re-sync test), one under GOES v3-0-3; seeds change neither utility nor hazard. Intervals are wide, and modest gains are not excluded.
- **Untested or unrun:** H4's with / without supervisor comparison on manoeuvres; health uncertainty and manoeuvre feasibility in storm scenarios; the tight-schedule scenario (density could not create one, DL-096); RL (dropped, DL-105); low-thrust optimisation (deferred, DL-077). *(Updated 2026-12-22: S06, and the supervisor comparison on three fault scenarios, were listed here and have since been run, §5.2. Updated 2026-12-23: so have B1 and B2 on storms and the supervisor comparison on storms, §5.6. Reports that are wrong in the other direction, unhealthy when healthy, are untested.)*
- **Not measured:** a physical cost of protection cycling (only a warm-up time was tested, §5.14); false-degraded idle time in the utility; calibration of the agents' health beliefs (spec §10.2), listed here from 2026-11-16 (DL-136), was measured afterwards on the recorded health-comparison runs ([`BELIEF_CALIBRATION.md`](results/BELIEF_CALIBRATION.md), DL-144): H-B's peer probabilities are almost always near 0 or 1, right when a peer has failed, and near 1 for over 99 % of a radio outage on a working spacecraft; H-C's payload probability is well calibrated (98.7 % of its confident samples true). The detector's calibration and the forecasts' quantile coverage are in [`OPSSAT_BENCHMARK.md`](results/OPSSAT_BENCHMARK.md) and [`STORM_FORECAST.md`](results/STORM_FORECAST.md). *(Updated 2026-11-17.)* CPU time and peak memory per algorithm, listed here until v2.0.1, were measured afterwards on one shared laptop ([`COMPUTE_COST.md`](results/COMPUTE_COST.md), DL-138): CBBA uses about ten times the onboard CPU of the other planners, and memory is dominated by the simulator. *(Updated 2026-11-16.)*
- **Density model:** storm-time density comes from NRLMSIS 2.0 alone. Along a synthetic polar track at 525 km it is lower than NRLMSISE-00, the model in Basilisk: the median ratio is 0.873, over nine 2023 – 2024 windows chosen for proton events ([`MSIS_BASILISK.md`](results/MSIS_BASILISK.md)). Neither was compared with measured density. *(Added 2026-12-22.)*
- **Model limits of the data:** forecasts from data 600 s old and 5-min averages; P-C cannot forecast above its training range; the 17 Jan 2026 peak is 37 times that range.
- **B4 baseline defect:** the ownership split (§6) affects B4 under heavy cycling, and also after a single entry if all spacecraft still tasking enter protection in the same step: then every remaining task is lost (DL-155), which leaves about a third of the science on May 2024 with one common tolerance ([`RERUN_CURRENT.md`](results/RERUN_CURRENT.md)). The storm comparisons of §5.5 – §5.7 use different tolerances, which separate the entries, and do not show it in any baseline. It was reported, not repaired, in the frozen comparisons. *(Added 2026-12-23.)* An optional repair (`agents.provisional_hand_on`, off by default, DL-162) was then tested on storms seen before ([`B4_PROVISIONAL.md`](results/B4_PROVISIONAL.md), 432 runs): it keeps 795 – 1 122 of 1 136 points on that storm, as much as B0, and its utility is below B4's in no run. It failed one expectation fixed before the runs: in 2 of 76 storm pairs at 20 km it repeats work that B4 does not (43 tasks and 2). By the rule stated then it stays an experiment (DL-164), and no result in this report uses it. [F11](figures/README.md) shows both on that storm. *(Updated 2026-12-24.)*
- **Literature:** the claims relied on were verified by the owner on 2026-11-16; the other analysis cells are assistant drafts, and the review covered Priority A and the G3 search only.
- **Unrecorded diagnostics:** the re-sync's spread-formation duplicate diagnosis and charged utilities came from unrecorded reruns of recorded configurations with identical results; the held-out B4 split diagnosis was a scratch rerun later replaced by the recorded N1; the 5 000 km byte explanation and the N5 hypothesis were unrecorded. Their pages (and DL-129) say so. *(Updated 2026-12-22.)* Three were then recorded from committed code, on one storm, B4, seed 1 ([`RECORDED_DIAGNOSTICS.md`](results/RECORDED_DIAGNOSTICS.md)): the byte explanation is confirmed; the added duplicates are all sc00 – sc03, though the page does not trace the message routes; and of the N5 hypothesis, the fixed entry time and the role of position hold, but the measured flux did not cross before the forecast input on every spacecraft (§6). The duplicate-charged utilities and the routes remain unrecorded.

## 9. Reproduction

```bash
git clone https://github.com/Abdullah-Muz/AstraMesh.git && cd AstraMesh
uv sync --locked
uv run python scripts/data/fetch_data.py                 # pinned external data (hash-checked)
uv run python scripts/experiments/heldout_comparison.py --out <dir>   # e.g. the held-out storms
uv run python scripts/figures/make_figures.py            # F1 – F10, F12 and F13
uv run python scripts/figures/make_figures.py --current  # F2 – F7 at the current code
uv run --group viz python scripts/figures/make_demo.py   # the MP4 (optional ffmpeg group)
```

Each results page names its script, clean commit and run time; [`GATE_P6.md`](results/GATE_P6.md) lists those up to v2.0.0. The long experiments ran on one laptop (16 threads, 12 workers); an 8-day B3 + timeout run takes 20 – 96 min. CI runs the test suite (726 tests at v2.0.0), not the experiments. Nine data-dependent tests skip in CI, which downloads no external data: the MSIS checks MS-02 and MS-05 and the D2 drag comparison (DS-10), the storm-week data checks (DS-06 – DS-09), the OPS-SAT split counts and feature check (DS-02), and the hash check of downloaded files. They run only locally; the full local run of 2026-11-16 (DL-129) passed all 726 with none skipped. *(Added 2026-11-16, DL-136.)*

## 10. Conclusion

Inside this simulation, decentralised reconciliation is what preserves science when spacecraft drop out, whether through faults or storm protection (except for B4 when all of them enter protection in the same step, §8; in storms only because the spacecraft have different radiation limits, §5.9), and a local supervisor keeps unprotected hazard low, at about 12 % of the science on the six held-out storms (§5.6). The part of that cost due to its forecast, look-ahead and hysteresis could not be distinguished from zero on those storms; on the five Phase 5 storms look-ahead and the forecast cost 0.3 – 0.4 % under B3 + timeout, barely above zero. *(Cost of the supervisor as a whole added 2026-12-23.)* Our attempts to do better by coordinating protection across the formation did not succeed on storms seen or unseen. *(Added 2026-12-25.)* What did help is a change to each spacecraft's own protection: working between the dangerous passes keeps 0.910 instead of 0.849 of the science on 47 storms of 1997 – 2017, as far as the model of where protons reach is right (§5.9) and if the instruments restart at once: with a 15 min warm-up the gain falls from 0.060 to 0.029 (§5.14). In a close formation the spacecraft cross the hazard together, so there is rarely a free peer to take the work, and the remaining hazard sits at sharp onsets, where data latency limits what any protection design can do: fully on 18 Jul 2023 up to 600 s, partly on the other storms tested. The study's contribution is a reproducible platform and a set of bounded, mostly negative results, each traceable to a commit, configuration and data version. No novelty is claimed.
