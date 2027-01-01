# Protection Modes and Safety Supervisor

> **Owner:** Abdullah Muzher · **Status:** IMPLEMENTED — five-mode machine (Phase 3 increments 3–4) · **Spec:** §6, §14.1 · **Target phase:** 3 · **Last updated:** 2026-12-23

## Purpose

Specify the five-mode local supervisor (`NOMINAL`, `STORM_WATCH`, `PROTECTIVE`, `RECOVERY`, `SAFE`): guards, hysteresis, dwell times, stale/missing-input policy, side effects, and the tests in spec §6.4.

## Requirements to satisfy (from spec)

- SAFE overrides from any mode on a critical local fault; never auto-clears on improved forecasts (§6.2).
- Mission planning cannot override SAFE/PROTECTIVE (§6.1, §14.1 hard stop).
- Three separate environmental risk dimensions; no averaging into one score (§6.3).
- Thresholds derive from modeled subsystem tolerances; the illustrative values 0.35/0.70/0.25 are **not** defaults (§6.2).
- Invalid forecast values must never silently become zero risk (§6.2).

## Content

### Implemented: five-mode machine (`agents/supervisor.py`; DL-054–DL-057)

The supervisor runs inside each agent, at the start of every `payload_command`. Science may run only in **NOMINAL** and **STORM_WATCH**. No plan, catalogue or message can set the mode. It follows from the agent's own housekeeping, its risk forecast and its recovery checks. One of these checks depends on messages: RECOVERY is left only if a peer believed available was heard recently. Silence can therefore prolong RECOVERY, but a message alone never ends it. *(Corrected 2026-12-24: this said that messages cannot change the mode, without the exception.)* *(2026-12-22, DL-146: the experiment-only setting `supervisor.enabled: false` makes the supervisor a logged shadow for the H4 comparison; it is on by default and in every baseline.)* *(2026-12-24, DL-170: with the option `supervisor.per_pass`, off by default, a sixth mode STORM_CLEAR allows science during a storm alarm while the own track is clear of the region protons can reach.)*

**Inputs:**
- own battery and critical flags;
- three separate risk ratios, never averaged: radiation/electronics, navigation/communications, orbital disturbance. Each is the predicted risk divided by that subsystem's modelled tolerance, and `null` means invalid;
- recovery checks from the agent's own state.

| From → To | Guard (PROVISIONAL defaults) |
|---|---|
| any → SAFE | battery ≤ 10% or any critical flag (checked first) |
| SAFE → RECOVERY | no flag and battery ≥ 50%, held 10 min; never on forecast improvement |
| NOMINAL → STORM_WATCH | any valid risk ≥ 0.6, or invalid forecast for more than 10 min |
| STORM_WATCH → PROTECTIVE | valid **radiation** ≥ 1.0 (only radiation has a modelled vulnerable function) |
| STORM_WATCH → NOMINAL | all risks valid and < 0.5, held 30 min |
| PROTECTIVE → RECOVERY | valid radiation < 0.8, held 30 min |
| RECOVERY → PROTECTIVE | valid radiation ≥ 1.0 |
| RECOVERY → NOMINAL | valid radiation < 0.8, held 5 min in RECOVERY (without a forecast service, only the 5 min), and checks pass: battery ≥ 20% reserve, navigation fix at most 60 s old, a peer heard at most 90 s ago (if any is believed available) |

**Invalid inputs:** never release a protected mode (the dwell restarts), never trigger PROTECTIVE alone, and are logged once per episode. *(2026-12-23, DL-158: this now also holds for RECOVERY → NOMINAL. Before, that exit did not look at the radiation input, so a spacecraft could leave RECOVERY while it was invalid (DL-154) or between 0.8 and 1.0. The cost: after any SAFE episode, also one with no radiation cause, the payload stays off until valid radiation below 0.8 returns. The study pages were recorded with the earlier rule; the runs it changes were rerun, [`RERUN_CURRENT.md`](results/RERUN_CURRENT.md).)*

**Missing feed (`supervisor.missing_feed_s`; off under `schema_version: 1`, 2400 s by default in a storm replay under `schema_version: 2`; DL-264 to DL-268):** without a new valid radiation reading for that long, the spacecraft acts as PROTECTIVE unless its own track is clear of the widest region that protons can reach. The machine above runs on unchanged beneath. The option can only close, and it is the only way into PROTECTIVE straight from NOMINAL. Tested with 2400 s ([`FEED_WATCH.md`](results/FEED_WATCH.md)).

**Payload power (`supervisor.payload_power`; off by default; DL-272, `agents/payload_power.py`):** the machine above says when the payload *may* be on. With this option the spacecraft also chooses when it *is* on: at most `switch_ons_per_day` in an alarm, each followed by the restart time `payload_warmup_s`, only for an observation that is due and that no powered peer will make. Each spacecraft tells the others in every message since when its payload is on, how many switch-ons it has left today and whether its alarm is up. With `check` it also tests its payload after every restart and every 5 min while it is on. After two bad results in a row it switches the payload off for a day and reports it as off. While the payload is off or restarting, the mode acted on is PAYLOAD_OFF, a mode without science or tasks. The option can only close. It needs `per_pass`, the wider zone in an alarm and the planner `cbba_b3_timeout`, with which it was studied ([`ALL_TOGETHER.md`](results/ALL_TOGETHER.md), [`PAYLOAD_CHECK.md`](results/PAYLOAD_CHECK.md)). How often the check errs is an assumption, set in the configuration. Tested in DL-273 ([`PAYLOAD_POWER.md`](results/PAYLOAD_POWER.md)): five of six marks met.

**Side effects:**
- STORM_WATCH sends status every 10 s; science continues.
- PROTECTIVE, RECOVERY and SAFE keep the payload off and release CBBA claims. Peers, told by the `mode` field in status messages, treat the spacecraft as unavailable for new tasks.

**Tests:**
- every guard;
- property tests: SAFE always wins; SAFE and PROTECTIVE exit only via RECOVERY; PROTECTIVE is never entered straight from NOMINAL; the payload runs only in science modes;
- dwell restarts, exact thresholds, the SAFE exit without battery telemetry, and the RECOVERY checks one by one (added 2026-12-22, DL-154);
- RECOVERY is held while radiation is invalid, expired or ≥ 0.8, on both ways into it, and its 5 min restart (added 2026-12-23, DL-158);
- no chatter under 3 h of jitter;
- arbitrary messages and plan uplinks cannot reactivate a protected payload;
- scenario truth check `payload_steps_in_protected_modes` = 0.

### Not modelled yet (as written in Phase 3)

- Effects of the navigation/comms and orbital risks on links and drag (Phase 5).
- Real space-weather inputs (Phase 4).

*(Update 2026-11-16, DL-136: real space-weather inputs were added in Phase 4 (GOES and OMNI replay, DL-071) and storm-time drag in Phase 5 (D2, DL-084, DL-085). Effects of the risks on links are still not modelled.)*
