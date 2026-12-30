# Changelog

Release versions of the AstraMesh software and results. The specification has its own version history (`ASTRAMESH_MASTER_SPEC.md`, currently v1.0); a software release number is not a specification version.

## Unreleased

- **Corrections after an internal audit** (DL-239): repeated runs agree everywhere. Two faults in the program around the live trial are repaired before any storm. The comparison of a storm's dose with a belt day is limited to about 840 km, the leads of sharing name the shutdown they belong to, and the check with all counts of recent storms is told in full. No recorded result changed.
- **The per-pass rule on the storms of 2023 – 2026** (DL-228, DL-229, [`RECENT_STORMS.md`](docs/results/RECENT_STORMS.md)): **two of the marks failed as registered**, because the archive's files of MetOp-01 and MetOp-03 hold each other's counts for up to 1 h 43 min. The detector's voltage shows which satellite the counts belong to. Without the misfiled ones the rule leaves 16 s of 369 h of measured danger open, 0 s in strong magnetic disturbance, and the marks are met; that is a result after the fact. No less cautious rule was found on the old storms. No option or default changes.
- **A payload that observes all the time** (DL-230, DL-231, [`ALWAYS_ON.md`](docs/results/ALWAYS_ON.md)): per-pass protection gains 23 points of its observing time at a fifth of the limits, and 18 points of the time with at least one of the four payloads on. **One mark failed:** 4 switch-ons a day keep 18 % of the gain, not all of it as with few targets. Four satellites in turns keep 99.8 % with 8 a day each. Above 60° latitude there is no gain. A count on the replay; no option or default changes.
- **From proton counts to dose behind aluminium** (DL-232, DL-233, [`SHIELD_DOSE.md`](docs/results/SHIELD_DOSE.md)): the counts of DL-227 as rad in silicon, with a method that agrees with NIST's SHIELDOSE-2 within 7 %. **One mark failed:** behind 2 and 5 mm the doses are 0.23 and 0.52 of those from GOES-18, because a filter drops slow protons, so doses are given for 10 and 20 mm only. There per pass adds at most 0.11 % of a large storm's dose with the power on, and most large storms bring less than one ordinary belt day. No option or default changes.
- **Upsets by single protons** (DL-236, DL-237, [`PROTON_UPSETS.md`](docs/results/PROTON_UPSETS.md)): bit flips and crashes of eight real parts in the storms of DL-227, from published cross-sections. **The check against the recorders of OrbView-2 failed at both thicknesses** (3.9 and 2.5 times too much storm beside the belt; 2 allowed), so no storm is compared with the belt and the question stays open. A second check failed for one of 16 cases. The other 15 have a number of upsets per storm. No option or default changes.
- **A live trial, running since 30 December 2026** (DL-234, [`LIVE_TRIAL.md`](docs/results/LIVE_TRIAL.md)): a scheduled GitHub job saves NOAA's live readings and the prediction of the per-pass rule on the branch `live-trial`. After each storm of 10 pfu or more the predictions are scored against MetOp-01 and MetOp-03, with marks fixed beforehand. No result yet. No option or default changes.
- **Protons met with the power on** (DL-226, DL-227, [`POWERED_DOSE.md`](docs/results/POWERED_DOSE.md)): polar satellites count what arrives while a payload is powered, above 16, 35 and 70 MeV. On 18 large test storms per-pass protection adds at most 0.13 % of the storms' protons, less than the conventional shutdown lets through itself. With the wider zone closed during alarms it adds none over the South Atlantic; without a zone it adds 3.6 ordinary belt days per storm at 10 pfu. All three marks are met. On smaller storms, which had no mark, noise leaves up to 6.4 % open above 70 MeV. Counts are not dose. No option or default changes.
- **A danger zone drawn with the real magnetic field** (DL-224, DL-225, [`REAL_FIELD_MAP.md`](docs/results/REAL_FIELD_MAP.md)): the real field places the edge better than the dipole, and a rule chosen with it on half of the storms gains 0.023 at a fifth of the limits. **It failed its safety mark on the other storms:** 0.11 % of the measured danger left open at 10 pfu, where 0.05 % was allowed and the present rule leaves 0.02 %. The present margin and guard stay, and the simulator does not get the map. A second mark, on electron counts, failed too; the other three are met.
- **How many switch-ons per-pass protection needs** (DL-222, DL-223, [`SWITCH_BUDGET.md`](docs/results/SWITCH_BUDGET.md)): it switches each payload on 99 times per storm at a fifth of the limits, but only 9 % of the switch-ons in five simulations were followed by an observation. With the best choice, 4 a day keep all of the science and 1 a day keeps 60 % of the gain. This holds for the few targets of this scenario, not for a payload that observes all the time. Both marks are met.
- **A warm-up that starts before the danger is over** (DL-220, DL-221, [`EARLY_WARMUP.md`](docs/results/EARLY_WARMUP.md)): new option `supervisor.per_pass.early_warmup`, off by default; recorded configuration hashes are unchanged. A payload that may be powered but not used in the danger zone gains 0.135 with a 15-minute restart instead of 0.069, and is warming up for 83 % of its time in danger. One that must stay off there gains 0.003 more at 15 min and 0.023 more at 10 and 20. All three marks are met; the expectation that the second kind would become useful at 25 min failed.
- **A console video** (DL-218, DL-219, [`docs/media`](docs/media/README.md#console-video)): both protections in the storm of March 2024 on one screen, for all four spacecraft, with the orbit and storm readings, the systems that are on or off, the rule behind each shutdown and a timeline. It replaces the two animations in the README; they stay on the media page. No result changed.
- **The animations** (DL-217, [`docs/media`](docs/media/README.md)): a new one shows the same spacecraft in the same storm with both kinds of protection, side by side. The storm animation is redrawn with smoother shading. No result changed.
- **The wider closed zone in the simulator** (DL-215, DL-216, [`WIDER_ZONE.md`](docs/results/WIDER_ZONE.md)): new option `environment.radiation_belt.wider_zone`, off by default; recorded configuration hashes are unchanged. Fifteen full simulations on five storms come within 0.0027 of the best assignment, and per-pass protection beats its baseline on each. All four marks are met.
- **When per-pass shutdown is worth it** (DL-213, DL-214, [`WORTH_RULE.md`](docs/results/WORTH_RULE.md)): a calculator gives the share of a whole-storm shutdown saved from the orbit and the restart time, off by 0.018 on average on 16 random orbits. **The one-line formula for near-polar orbits failed its mark** (0.041 against 0.03). The other three marks are met. `scripts/experiments/worth_rule.py --mission KM DEG --limit PFU --restart MIN` gives the answer for one mission.
- **A wider closed zone over the South Atlantic** (DL-211, DL-212, [`WIDER_ZONE.md`](docs/results/WIDER_ZONE.md)): a zone drawn from the magnetic field leaves 48 s of the danger measured near the belt open at 10 pfu on 58 test storms, against 46 896 s with the belt map alone. Closed only during alarms, it lets per-pass protection add no exposure there and still gain 0.114. Closed always, it costs 6 % of the science in quiet weeks. All four marks are met.
- **The radiation belt and the danger zone at lower limits** (DL-209, DL-210, [`LOW_LIMIT_BELT.md`](docs/results/LOW_LIMIT_BELT.md)): with the belt, per-pass protection gains 0.118 with an instant restart and 0.050 with 15 min. Away from the South Atlantic the region it opens was safe down to 10 pfu. **The safety mark near the belt failed at 10, 20 and 40 pfu** on three storms, because of trapped radiation that the belt map lacks.
- **The storms below 100 pfu, and the year at lower limits** (DL-207, DL-208, [`SMALL_STORMS.md`](docs/results/SMALL_STORMS.md)): 62 smaller storms of 1997 – 2017 cost 2.5 % of the science each, against 32 % for the 49 larger ones. All 111 cost 11.9 days of science in a typical active year with the baseline, 7.0 with per-pass protection and an instant restart, 9.5 with a restart of 15 min. All marks fixed beforehand are met.
- **How fast real instruments restart** (DL-206, [`PUBLISHED_RESTART_TIMES.md`](docs/results/PUBLISHED_RESTART_TIMES.md)): published figures run from less than 3 min for a CubeSat X-ray detector to about 20 min for a small cooled infrared camera and days for large missions. NASA's final report confirms the 10 pfu limit that the CALIPSO study had assumed. Owner verification pending.
- **Restart times on other orbits** (DL-204, DL-205, [`OTHER_ORBITS.md`](docs/results/OTHER_ORBITS.md)): on seven of eight orbits per-pass protection is worth having for payloads that restart within 15 to 20 min, and from 25 min almost nothing is left. At 51.6° there is little to gain. All marks fixed beforehand are met.
- **How fast a payload must restart** (DL-202, DL-203, [`RESTART_TIMES.md`](docs/results/RESTART_TIMES.md)): with a fifth of the limits per-pass protection gains 0.127 with a warm-up of 5 min, 0.069 with 15 min and almost nothing from 25 min. Both marks fixed beforehand are met.
- **The past storms with lower radiation limits** (DL-200, DL-201, [`LOWER_LIMITS.md`](docs/results/LOWER_LIMITS.md)): with a fifth of the limits, near the flux at which CALIPSO was switched off, the baseline keeps 0.683 of the science and per-pass protection 0.817. All marks fixed beforehand are met, also for sharing work.
- **Sharing work with 8 and 12 spacecraft** (DL-194, DL-199, [`FLEET_SIZE.md`](docs/results/FLEET_SIZE.md)): both marks fixed beforehand are met. Sharing keeps its advantage of 0.075 over a static schedule in storms, and 30 full simulations come within 0.008 of the best possible sharing. More spacecraft add almost no science here.
- **The storm shutdowns of a real satellite** (DL-198, [`CALIPSO_SHUTDOWNS.md`](docs/results/CALIPSO_SHUTDOWNS.md)): NASA's CALIPSO was switched off for 165 days in 27 solar proton events of 2006 – 2017. With an assumed limit of 10 pfu it was in danger for 13 % of that time. Per-pass protection would have kept 44 days more than switching back on when the flux falls, but only with a payload that restarts within minutes.
- **Corrections to the README and the report** (DL-197) after a fact-check against the run files. They add missing conditions, sources and data credits. No recorded result or headline number changed.
- **The storm danger zone checked against real satellites** (DL-180, DL-181, [`POLAR_CHECK.md`](docs/results/POLAR_CHECK.md)): six polar satellites flew through 44 of the past storms. Of 1 150 h that they measured at or above 50 pfu outside the South Atlantic, 176 s lay in the region where per-pass protection lets a payload work, so the rule passes its mark. The position of the model's edge missed its own mark, by 0.12°.
- **The most that a shutdown rule could keep** (DL-184): 0.963 of the science on the 49 past storms, against 0.910 for per-pass protection ([`SHUTDOWN_CEILING.md`](docs/results/SHUTDOWN_CEILING.md), DL-185). The planner is within 0.003 of the best possible sharing; most of the rest is the price of the margin and the guard.
- **The inner radiation belt over the South Atlantic** (DL-190, DL-191, [`RADIATION_BELT.md`](docs/results/RADIATION_BELT.md)): a map from satellite measurements, checked against a second satellite at the simulated height. Per-pass protection still beats the baseline with the belt closed, by 0.055. The safety mark fails at the lowest limit on three storms, where satellites measured trapped particles, most likely electrons, outside the closed zone. New option `environment.radiation_belt`, checked with ten full simulations (DL-193), off by default; recorded configuration hashes are unchanged.
- **The magnetic reading late, stuck, missing or wrong** (DL-187 – DL-189, [`MAGNETIC_READING.md`](docs/results/MAGNETIC_READING.md)): per-pass protection stays better than the baseline in every case whose science was computed (late, missing or wrong readings). It adds unprotected danger in the model only when the reading is an hour or more late or stuck, at most 490 s, and none when there is no reading. A margin that grows with the age of the reading removes it.
- **What storms cost in a year** (DL-196, [`YEARLY_STORM_COST.md`](docs/results/YEARLY_STORM_COST.md)): 6.4 working days of science in a typical active year of 1997 – 2017 with the baseline protection, 3.8 with per-pass protection. Seven of the 21 years had no storm of 100 pfu.
- **Polar check, two additions** (DL-186): the storm of September 2017 agrees (0 s cleared of 9.6 h), June 2015 is no test, and the upper tail of the measured edge is an artefact of the electron filter.
- **A cost for switching** (DL-183, DL-192, [`SWITCHING_COST.md`](docs/results/SWITCHING_COST.md)): new option `supervisor.payload_warmup_s`, the time that a payload needs after every switch-on. It is 0 by default, and recorded configuration hashes are unchanged. On the 49 past storms per-pass protection stays better than the baseline by 0.055 at 5 min and 0.029 at 15 min. At 30 min the difference is 0.0007, of no practical use.
- **April 2001 added to the past storms** (DL-179): NOAA's list of proton events, as served, misses that month. With its two storms, 49 in all, both results of v2.2.0 hold: sharing work +0.075, protection only around the dangerous passes +0.060. The first rests on the spacecraft having different radiation limits: with equal limits sharing gains almost nothing in a storm ([`fleet_size.csv`](docs/results/fleet_size.csv), DL-194).
- **The public storm watch loads NOAA's data itself** (DL-178), each time it is opened and every five minutes after that, instead of waiting for GitHub's schedule, which ran far less often than asked. `scripts/live/storm_rules.js` applies the protection rules in the browser; a test runs it and the Python code on the same inputs and requires the same mode changes. If NOAA cannot be reached, the page says that the current state is unknown and shows the last stored one.

## v2.2.0 — 2026-12-25

The first change to the protection that is better than the baseline by a rule fixed beforehand, tested on 47 storms of 1997 – 2017, and a public storm watch. Everything about the spacecraft is simulated; the storms are measured.

**If you compare with v2.1.0:** recorded results, defaults and configuration hashes are unchanged. The new protection is an option (`supervisor.per_pass`) and is off by default.

**Changes**

- **Twenty years of storms** (DL-174, DL-176, [`PAST_STORMS.md`](docs/results/PAST_STORMS.md); 282 runs on 47 storms of 1997 – 2017 that nothing here was made with): sharing work keeps 0.072 more of the science than a static schedule. Protection only around the dangerous passes adds 0.060 without extra unprotected hazard, and so passes the rule that it had missed on seven storms. It remains an option, off by default.
- **Live storm watch** (DL-172, DL-173, `scripts/live/storm_watch.py`): a [public page](https://abdullah-muz.github.io/AstraMesh/), rebuilt when GitHub runs its schedule (asked for twice an hour, in practice less often; the page shows its age), or one on your own computer. It runs the recorded protection rules on NOAA's live proton and magnetic data and shows whether the simulated spacecraft would be protecting themselves now. It can also replay a recorded storm. An illustration, not a result.
- **Two-minute check for readers** (`scripts/experiments/quick_check.py`): repeats six recorded fault runs on your own computer and compares every value with the published file. The README also shows the smaller installation without the machine-learning packages.
- **Protection only around the dangerous passes** (DL-170, DL-171, [`PASS_PROTECTION.md`](docs/results/PASS_PROTECTION.md); 78 runs on 13 storms): not better than the baseline on these storms by the rule fixed before the runs; the entry above has the later test. With B3 + timeout it adds 0.013 of retention on seven new storms, with an interval that includes 0, and no unprotected hazard. New option `supervisor.per_pass`, off by default; existing configuration hashes are unchanged.
- **Quick check of mixed orbits** (DL-169, [`ORBIT_MIX_CHECK.md`](docs/results/ORBIT_MIX_CHECK.md)): spacecraft at low inclination stay out of a storm, but taking over from the polar ones would add only about 1 point of retention in 100, and at most 4. The study was stopped there.
- **Storm watch page clearer for first-time visitors:** the headline says that the satellites are simulated, a short explanation opens on request, the chart can be read with a screen reader and without colour, short periods get date labels on a phone, and the terms of the live data are stated. The [dataset registry](docs/DATASET_REGISTRY.md) now lists both live feeds.
- **3D storm animation redrawn** (DL-168): coastlines and day side, spacecraft symbols, a cap coloured by the measured flux, and the flux and modes on a time axis. It now runs past the highest flux and reads the current trace. `make_globe.py --mp4` also writes a video.
- **README rewritten** to about a third of its length: overview, key results, design, setup, scope, data credits and licences. Details it repeated are in the report, the specification and `docs/`.
- **Citation file** (`CITATION.cff`), checked against the version and the changelog by a test. The package metadata no longer says "Pre-Alpha" and links the report, the changelog and the storm watch.
- **CI time limit** raised from 15 to 25 minutes (DL-167): on a slow GitHub runner the tests alone took 13 – 15 minutes, so two runs were cancelled after every test had passed.

## v2.1.0 — 2026-12-24

Follow-up studies to the finished project (DL-146), two corrected rules of the protection supervisor, and a rerun of the recorded storm results that these and an earlier correction affect. Everything about the spacecraft is simulated; the storms are measured.

**Read this first if you compare with v2.0.x**

- **A spacecraft may stay in protection longer.** Before, it could return to work while its radiation forecast was missing or still too high. It now waits for a valid, low value (DL-158), and a forecast that has never arrived counts as missing (DL-160). No setting brings the old rules back.
- **Some storm runs give other numbers when repeated.** 401 recorded runs get a different mode history, and some lose up to 16 of about 1 136 points. No verdict of a study with a stated rule changes. [`RERUN_CURRENT.md`](docs/results/RERUN_CURRENT.md) shows old and new values side by side (DL-159, DL-163); the results pages keep the first recorded values, with dated notes.
- **One baseline was weaker than reported** (DL-155). If all spacecraft enter protection at the same moment, B4 loses all its remaining tasks. On the May 2024 storm with one tolerance for all four it keeps about a third of the science, not the 70 – 99 % recorded earlier.
- Old configuration files still work, every new option is off by default, and existing configuration hashes and recorded data files are unchanged.

**Changes**

- **Faster B3 consensus** (DL-148), with bit-identical outputs on four comparison runs; an 8-day storm run takes about half the time.
- **New options and fault type** (DL-146): `supervisor.enabled` (off for the H4 comparison, with the supervisor kept as a logged shadow), `agents.status_on_mode_change` (B4) and the `stale_status` fault (scenario S06).
- **Experiment scripts** for the B1/B2 and H4 storm runs, S06 and H4 on the fault scenarios, the B4 status fix, three unrecorded diagnostics and the NRLMSIS comparison with Basilisk. All are recorded.
- **B1, B2 and running without the supervisor on the held-out storms** ([`STORM_FOLLOWUPS.md`](docs/results/STORM_FOLLOWUPS.md); 108 runs). B1 and B2 retain 0.818, like the static B0; B3 + timeout and B4 retain 0.877. Without the supervisor both keep all the science but run the payload through the storm.
- **B4 status on mode change** ([`B4_STATUS_FIX.md`](docs/results/B4_STATUS_FIX.md); 420 runs). Split tasks lost while available fall from 248 to 48 on the development jobs (247 to 48 at the current code) for at most 0.17 % more bytes; the re-sync alone removes them all. Off by default; not tested on an unseen storm.
- **Stale health reports and running without the supervisor** ([`S06_H4.md`](docs/results/S06_H4.md); 540 runs on fault scenarios). Stale reports cost only B4 (144 to 134.4). With the supervisor off, every planner reaches the full 144 but runs the payload when it should be protected in at least one run.
- **Three explanations recorded** ([`RECORDED_DIAGNOSTICS.md`](docs/results/RECORDED_DIAGNOSTICS.md); 12 runs, one storm): the hazard that spreading adds (N5), and the ownership re-sync's extra bytes and duplicates. Dated notes on [`NEGATIVE_RESULTS.md`](docs/results/NEGATIVE_RESULTS.md) N5 and in REPORT §6 and §8.
- **Storm-time density compared** ([`MSIS_BASILISK.md`](docs/results/MSIS_BASILISK.md)): Basilisk and pymsis agree on NRLMSISE-00 (median relative difference 1.0e-6); NRLMSIS 2.0, which AstraMesh uses, gives a median 0.873 of it.
- **Note on the recorded fault comparison:** B4's duplicates in S07, S08 and S10 ([`FAULT_COMPARISON.md`](docs/results/FAULT_COMPARISON.md), finding 4) no longer occur since the DL-095 correction.
- **Correction: B4 on the May 2024 replay** (DL-155). The recorded B4 results of [`STORM_REPLAY.md`](docs/results/STORM_REPLAY.md) and [`PER_SPACECRAFT_RISK.md`](docs/results/PER_SPACECRAFT_RISK.md) come from the version before DL-095. Since then B4 loses every remaining task when all spacecraft enter protection in the same step, as they do there. Dated notes are added; the recorded files and the hypothesis verdicts are unchanged.
- **`s06_h4_faults.py` corrected after its recorded runs:** it compares duplicates with DL-060 and leaves a cell empty when the value was not measured. The recorded files are unchanged.
- **Unmeasured values left empty in the older experiment scripts** (DL-156): exposure and hazard in runs without a storm, the settle time of plans that never change, and the longest call of an entry point that is never called were written as 0. The recorded files are unchanged.
- **Stricter reproduction checks** (DL-156): `compute_cost.py` and `belief_calibration.py` also compare duplicates, `demo_trace.py` compares every recorded outcome, and `resync_comparison.py` and `recorded_diagnostics.py` now check their reruns against the recorded runs.
- **Storm results at the current code** ([`RERUN_CURRENT.md`](docs/results/RERUN_CURRENT.md); DL-159, DL-163; 451 configurations that serve 604 runs of 15 studies). No verdict of a study with a stated rule changes, and neither do H1 – H5 or a gate sign-off. What does change:
  - B4 keeps 366 – 382 of 1 136 points on May 2024 with one common tolerance (795 – 1 122 were recorded before DL-095).
  - Look-ahead prevents extra unprotected hazard on 2 of 6 held-out storms, not 3.
  - Under B3 + timeout the Phase 5 intervals for removing look-ahead and the forecast now lie just above zero; one task decides that, and both removals add unprotected hazard.
  - One held-out run has a duplicate.
- **README and REPORT quote the current values** (DL-163); the results and gate pages keep the recorded ones, with dated notes. The README also no longer says that B4 keeps *all* science when two spacecraft are lost: it keeps 0.998.
- **How the rerun works** (DL-159): `rerun_current.py` reruns every recorded storm run that DL-158 changes and the B4 rows of DL-155 (all seeds), keeps old and new values side by side and lists every verdict that changes. `current_results.py` gives the reproduction checks the current value of a rerun row. The recorded files are unchanged.
- **Figures from the rerun** (DL-159): `make_figures.py --current` draws F2 – F7 from `docs/results/rerun_current/` into [`docs/figures/rerun_current/`](docs/figures/rerun_current/README.md), which README and REPORT now use. The default still draws the recorded figures.
- **What the rerun measures, stated on its page** (DL-161): `build_rerun_page.py` builds the results page of DL-159 and says for each expectation how many runs were measured and which were not. No payload step in a protected mode, for example, is not measured for 143 of the 451 configurations, which the script's own message counted as held.
- **`rerun_current.py` corrected after its recorded runs** (DL-161): a missing count of payload steps is reported as not measured instead of read as 0, the expectations list the runs they leave out, C9 stays open while verdicts wait for a later stage, and `storm_replay.csv` gets its `retention` column. The recorded files are unchanged.
- **3D storm animation** ([`docs/media/`](docs/media/README.md#3d-storm-animation)): a GIF of the 23 March 2024 onset near the top of the README, drawn by `scripts/figures/make_globe.py` from the recorded trace. No new simulation.
- **Links checked in every document:** `tests/unit/test_report_links.py` now covers relative links and heading anchors in every tracked Markdown file except the specification. One broken anchor in REPORT §5.4 is fixed.
- **Documentation corrections:** the README's package list, reference-orbit status and literature status, the run-artifact table in [`EXPERIMENT_PROTOCOL.md`](docs/EXPERIMENT_PROTOCOL.md) §1, and the message types in [`AUTONOMY_ARCHITECTURE.md`](docs/AUTONOMY_ARCHITECTURE.md) §2.
- **What messages can do to the protection mode, stated correctly** ([`PROTECTION_MODES.md`](docs/PROTECTION_MODES.md) and the docstring of `supervisor.py`; no code change): none can set a mode, but RECOVERY waits for a recent message from a peer believed available. The two age limits (60 s and 90 s) are inclusive.
- **Four corrected sentences on results pages:** protected time falls by 19 – 83 %, not 20 – 82 % ([`PROTECTION_COMPARISON.md`](docs/results/PROTECTION_COMPARISON.md)); 0 – 6 early releases per run, not 1 – 6 ([`MULTI_STORM.md`](docs/results/MULTI_STORM.md)); removing look-ahead has the smallest retention gain only under B3 + timeout ([`ABLATIONS.md`](docs/results/ABLATIONS.md)); payload steps in protected modes are not measured for the 12 QUIET runs ([`SPREAD_FORMATION.md`](docs/results/SPREAD_FORMATION.md)). The recorded files and the verdicts are unchanged.
- **Safety tests strengthened** (DL-154): 33 small bugs were injected one at a time into the protection and message code. The existing tests run against them caught 20; new tests catch the other 13. They also showed that RECOVERY could end while the forecast was invalid, which the next entry closes.
- **RECOVERY waits for valid, low radiation** (DL-158): it no longer ends while the radiation input is invalid, expired or at or above the release ratio, which closes the finding of DL-154. This changes behaviour: 315 recorded storm runs of the studies it examined, and 86 more (B4 status fix and storm diagnostics), get a different mode history when repeated, and some lose up to 16 points of utility. The recorded files are unchanged ([`PROTECTION_MODES.md`](docs/PROTECTION_MODES.md)).
- **A forecast that never arrives counts as missing** (DL-160): a spacecraft with a configured forecast service that has received nothing yet goes to STORM_WATCH after 10 min and waits in RECOVERY, as it already did for a forecast lost later. No recorded run changes.
- **Experimental repair for B4** (DL-162, DL-164): with `agents.provisional_hand_on`, a task handed on for protection returns to the spacecraft it came from if no new owner confirms it. Off by default; B4's outputs and configuration hashes do not change. Recorded in 432 runs ([`B4_PROVISIONAL.md`](docs/results/B4_PROVISIONAL.md)): on May 2024 with one tolerance it keeps 795 – 1 122 points where B4 keeps 366 – 382, and in no run is its utility below B4's. All storms had been seen before. It failed one expectation, no added duplicates at 20 km, in 2 of 76 storm pairs, so it stays an experiment.
- **README visuals:** figure F10 (science kept under each fault scenario, from the recorded comparison) and two diagrams, of one agent and of the five protection modes. All report figures and the animation's text are redrawn in one journal style (`scripts/figures/paper_style.py`), with the same data; `--pdf` writes vector versions. `scripts/experiments/b4_repair_trace.py` and `scripts/figures/make_b4_repair.py` export and draw the DL-162 comparison for May 2024 (figure F11).
- **Demonstration video redrawn** for the current code and in the new style (DL-165); one spacecraft leaves protection 35 min later than in the first version, and nothing else differs. The first trace is kept.
- **Maintenance tools:** `scripts/data/screen_storms.py` applies the DL-113 storm rule to new GOES-R data, and `scripts/data/check_iers_release.py` says whether the IERS refresh can start, with a runbook in [`IERS_REFRESH.md`](docs/IERS_REFRESH.md).
- **Literature** (DL-147): R07 and the Priority B – D items entered as assistant drafts, pending owner verification.

## v2.0.3 — 2026-11-17

Maintenance release after v2.0.2. A new measurement, a data-citation fix and a CI pin; no code path or recorded result changes.

- **Belief calibration measured** ([`BELIEF_CALIBRATION.md`](docs/results/BELIEF_CALIBRATION.md); DL-142 – DL-144), the last spec §10.2 metric REPORT §8 listed as not measured. 360 reruns of the recorded health-comparison runs, each reproducing its recorded behaviour, compare the agents' probabilities with simulator truth. H-B's peer probabilities are almost always near 0 or 1: right when a peer has failed, and near 1 for over 99 % of a radio outage on a spacecraft that still works, since silence is its only evidence. H-C's payload probability is well calibrated (98.7 % of its confident samples true). All five expectations stated before the run held. New script `scripts/experiments/belief_calibration.py`; nothing in `src/` changes.
- **DS-10 data citation** (DL-140). The OMNI2 hourly data (the NRLMSIS drivers) borrowed the OMNI 1-min DOI; the registry, README and REPORT credits now give the hourly data's own DOI (doi:10.48322/1shr-ht18), checked against the provider, DataCite and the SPASE record.
- **CI pins uv 0.13.9** (DL-141), so a new uv release cannot change how CI reads the lockfile.
- **IERS data refresh** (DL-021) is still due between January and June 2027.

## v2.0.2 — 2026-11-17

Maintenance release after v2.0.1 (DL-134). One code fix, a new measurement and documentation corrections; no recorded result changes.

- **Compute cost measured** ([`COMPUTE_COST.md`](docs/results/COMPUTE_COST.md); DL-135, DL-138). Onboard CPU time per spacecraft and per entry point, ground-planning time and peak memory, from 50 reruns of recorded configurations, each reproducing its recorded behaviour. CBBA (B3) uses about ten times the onboard CPU of the other planners; memory is dominated by the simulator. Measured in Python on one shared laptop, with the timer's own overhead disclosed and corrected as an estimate: not flight-processor figures.
- **Fix: future-dated scenarios** (DL-137). With IERS downloads off, Astropy refused predicted Earth-orientation values once the wall clock was 30 days past the bundled table's predictions (from 2026-11-22 for this lock), so any scenario dated from late October 2026 onward would have failed. The leap-second table is now loaded first, under Astropy's default rule, and the prediction age limit is lifted afterwards. Recorded runs use final data and do not change; the pinned regression digests pass.
- **Documentation corrections** (DL-136), from a read-only audit: five decision-log rows that displayed broken on GitHub; literature headers and draft cells corrected against their reports; stale status lines; documented commands that would have overwritten committed results; the data providers' requested credits added to the README, REPORT §3 and the figure and video pages; a table of committed derived data files in the dataset registry; REPORT §8 now discloses that peer-health belief calibration was not measured, and §9 that nine data-dependent tests run only locally; a dated protocol addendum records how practice departed from the experiment protocol; two figure captions now match what is plotted.
- **IERS data refresh** (DL-021) is deferred to January – June 2027, when a release with a later leap-second expiry exists; the facts it needs are recorded.

## v2.0.1 — 2026-11-16

Documentation patch: the literature that AstraMesh relies on is now owner-verified. No code paths, results or runs changed; the version change alters only the project's own entry in `uv.lock`.

- **Literature verified** (DL-132, DL-133). The owner checked every claim AstraMesh relies on against the sources: the radiation-cutoff values built into the code (R08, R06, R09), the CBBA rules behind baseline B3 (P06) and every claim in the report's related-work section. The owner also checked the bibliographic metadata of all 20 items read. The checks are listed in [`VERIFICATION.md`](docs/literature/VERIFICATION.md). The review's other analysis cells remain assistant drafts, and Priorities B – D were not reviewed.
- **Report corrected** ([`REPORT.md`](docs/REPORT.md) §7, with a dated note): the "unverified" labels are removed. Starling 1.0 flew four CubeSats, but its distributed onboard planning of GPS ionospheric observations ran on three of them (D10, P01S); the report previously said four. This changes no result and not the conclusion: no novelty is claimed.
- **`references.bib`** added, holding the 20 verified entries (spec §15).

## v2.0.0 — 2026-11-16

Second release: Phase 6 complete, with Gate P6 signed off on 2026-11-16 (DL-130). Phases 1 – 6 are now complete. This release adds the technical report, a held-out test on storms no method had seen, a Basilisk cross-check, diagnostics for the open Phase 5 results, figures and a demonstration video.

AstraMesh is an independent spacecraft-autonomy research project. Every result about the formation is a **simulation** result with synthetic spacecraft and a modelled radiation hazard driven by **measured** storm data. It is not flight software or a real constellation, and no novelty is claimed.

**Read first:** the technical report, [`docs/REPORT.md`](docs/REPORT.md).

### What is new in this release

- **Technical report** ([`REPORT.md`](docs/REPORT.md)): question and hypotheses, the simulated system, data, methods, every result with its interval, negative results, related work, limitations and reproduction. Hypothesis verdicts: H1 supported, H2 not supported, H3 partly supported, H4 not tested, H5 not supported.
- **Held-out storms** ([`HELDOUT.md`](docs/results/HELDOUT.md)): six storms from June 2024 – January 2026, chosen by a rule fixed before any run; frozen methods, settings and forecasts; 288 runs. New pinned GOES-18 and OMNI data (DS-11, DS-12).
- **Basilisk comparison** ([`BASILISK_COMPARISON.md`](docs/results/BASILISK_COMPARISON.md)): two-body, J2 and drag propagation against Basilisk, in a separate `tools/basilisk/` project.
- **Negative-result diagnostics** ([`NEGATIVE_RESULTS.md`](docs/results/NEGATIVE_RESULTS.md)) and a **B4 ownership re-sync** ([`RESYNC_COMPARISON.md`](docs/results/RESYNC_COMPARISON.md)), tested on two reserved storms.
- **Figures F1 – F9** ([`docs/figures/`](docs/figures/README.md)) and a **52 s demonstration video** of a recorded storm run ([`docs/media/`](docs/media/README.md)).
- **Gate P6 write-up** ([`GATE_P6.md`](docs/results/GATE_P6.md)): every results page with its clean commit, results commit, runs and data, checked by `tests/unit/test_report_links.py`.

### Main results

- **The Phase 5 main result holds on six unseen storms.** Neither candidate improves on the baseline: forecast handover changes almost nothing, and shorter protection gains on five storms and ties on the sixth, but with an interval that includes 0 and with extra unprotected hazard on 2 of 6 storms.
- **Reconciliation is what protects science.** Removing it costs −0.0596 [−0.0915, −0.0276] (B3 + timeout) and −0.0591 [−0.0916, −0.0267] (B4) in retention on the held-out storms, and both intervals exclude zero.
- **Protection components prevent hazard, less consistently than Phase 5 suggested:** the forecast on 5 of 6 storms, look-ahead and hysteresis on 3 of 6 each.
- **B4's hand-on can split ownership** under heavy protection cycling. A re-sync recovered the loss on the development storms (seed 1, 20 km formation) and was neutral on the two test storms, which had no split loss; in the 2 000 km formation it adds duplicates.
- **The remaining baseline hazard is at onsets** and falls with data latency.
- **The dynamics agree with Basilisk**, given the same models and constants, to 0.22 mm without drag and 8 cm with drag over 8 days.

### Reproducibility

Every result page names its script, its clean commit and its run time; every run records the commit, the lockfile hash and its config hash. Data: `uv run python scripts/data/fetch_data.py`. Figures and the video are regenerated from committed results (`viz` group); they are not byte-reproducible. Commands are in the README and in [`GATE_P6.md`](docs/results/GATE_P6.md).

### Known limits

- One formation design (four spacecraft in one plane, mostly 20 km apart), synthetic payload tolerances, and a modelled radiation hazard (GEO proxy flux, dipole cutoff).
- Small storm samples: n = 1 – 6 per comparison, and seeds change no storm outcome.
- H4 not tested; B1 and B2 not run on storms; CPU time and memory not measured.
- The literature rows are unverified drafts. Open questions are listed in [`GATE_P6.md`](docs/results/GATE_P6.md) under "Carried forward".

### Licences

Code: MIT. Documentation: CC BY 4.0. Third-party data keep their own terms ([`DATASET_REGISTRY.md`](docs/DATASET_REGISTRY.md)).

## v1.0.0 — 2026-11-13

First release: Phases 1 – 5 complete, each with its gate signed off (Gate P5 on 2026-11-13, DL-110). The Phase 6 plan (DL-111) is proposed but not started. Improvements and Phase 6 results will be released as later versions.

AstraMesh is an independent spacecraft-autonomy research project. Everything here is **simulated** or **model-based**; it is not flight software or a real constellation, and no novelty is claimed.

### What is in this release

- **Truth dynamics** for a four-spacecraft formation (525 km, 20 km along-track spacing): two-body, J2, atmospheric drag (USSA76 and NRLMSIS 2.0), with physics acceptance tests; rule-based formation keeping against differential drag.
- **Decentralised operations:** isolated spacecraft agents over a modelled crosslink network; baselines B0 (static), B1 (centralised reference), B2 (one-shot auction), B3 (CBBA, with a health timeout) and B4 (rule-based redistribution).
- **Faults and protection:** deterministic fault injection, per-agent health beliefs, and a five-mode local protection supervisor that no planner can override.
- **Real data, pinned by hash:** OPS-SAT-AD telemetry (anomaly benchmark and calibrated health models); OMNI and GOES-18 proton data, January 2023 – May 2024 (proton-flux forecasts P-A / P-B / P-C); OMNI2 hourly drivers for NRLMSIS.
- **Storm scenarios:** per-spacecraft radiation risk from a geomagnetic cutoff model; the May 2024 storm alone and combined with a forecast outage, a network partition or a critical fault; four more storms from 2023 – 2024.

### Main results

- **Phase 5 ([`GATE_P5.md`](docs/results/GATE_P5.md)):** two candidate methods for coordinating protection across the formation were tested against the baseline: forecast-driven task handover and shorter protection. **Neither improves on the baseline** on five storms. Task redistribution between spacecraft is what protects science: without it, 5.3 – 5.5 % of the storm-free science is lost. Each protection component (forecast, look-ahead, hysteresis) costs little science and prevents unprotected hazard. In this close formation most storm losses happen while every spacecraft that could take a task is itself protected.
- **Phase 4 ([`GATE_P4.md`](docs/results/GATE_P4.md)):** the anomaly benchmark reproduces published OPS-SAT results; a detector-aided health model recovers science that a timeout misses; forecasts close most of the reaction gap to storm onsets, at the cost of false protection.
- **Phases 1 – 3:** validated dynamics and geometry, allocation baselines compared under message loss, and nine synthetic fault and hazard scenarios ([`FAULT_COMPARISON.md`](docs/results/FAULT_COMPARISON.md)).

### Reproducibility

Every result page names its script, its clean commit and its run time; every run records the commit, the lockfile hash and its config hash. Phase 5 alone has 729 recorded runs, and every rerun of an earlier configuration matched it exactly. Data: `uv run python scripts/data/fetch_data.py`.

### Known limits

- One formation (four spacecraft, 20 km apart), synthetic payload tolerances, and a modelled radiation hazard (GEO proxy flux, dipole cutoff).
- Seeds change no storm outcome, so the storm comparisons rest on five storms; small gains (up to about 2 % of the science) are not excluded.
- Open questions are listed in [`GATE_P5.md`](docs/results/GATE_P5.md) under "Carried forward".

### Licences

Code: MIT. Documentation: CC BY 4.0. Third-party data keep their own terms ([`DATASET_REGISTRY.md`](docs/DATASET_REGISTRY.md)).
