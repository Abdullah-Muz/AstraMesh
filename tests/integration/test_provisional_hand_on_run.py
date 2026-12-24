"""B4 provisional hand-on (DL-162) in the simulator: configuration rules, and short runs in
which every spacecraft enters protection in the same step (the DL-155 failure)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from astramesh.core.config import ConfigError, NominalOperationsScenario, parse_scenario
from astramesh.core.events import EventLog
from astramesh.core.rng import RandomStreams
from astramesh.scenarios.nominal_operations import run_nominal_operations

ROOT = Path(__file__).resolve().parents[2]
H = 3600
IDS = ["sc00", "sc01", "sc02", "sc03"]
ONSET = H + 10  # off the 30 s status grid


def _raw(algorithm: str = "rule_b4", on: bool | None = None, hazard: bool = True) -> dict[str, Any]:
    """The 24 h base run cut to 8 h, with high radiation for all four from ``ONSET`` to 2 h."""
    raw = yaml.safe_load((ROOT / "configs/experiments/nominal_ops_b0_24h.yaml").read_text())
    cfg: dict[str, Any] = copy.deepcopy(raw)
    cfg["time"]["duration_s"] = 8 * H
    cfg["operations"]["algorithm"] = algorithm
    if hazard:
        cfg["environment"] = {"background_exposure_ratio": 0.1, "forecasts": [
            {"forecast_id": "HZ", "spacecraft": IDS, "start_s": ONSET, "end_s": 2 * H,
             "exposure_ratio": 1.2}]}  # fmt: skip
    if on is not None:
        cfg["agents"]["provisional_hand_on"] = on
    return cfg


def _run(raw: dict[str, Any]) -> tuple[Any, EventLog]:
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    log = EventLog()
    return run_nominal_operations(cfg, RandomStreams(cfg.random.seed), log), log


def _messages(run: Any, *fields: str) -> list[tuple[Any, ...]]:
    return [tuple(e.get(k) for k in ("t_ns", "event", "sender", "seq", *fields)) for e in run.trace]


# -- configuration ---------------------------------------------------------------------------
def test_off_keeps_the_recorded_configuration_hash() -> None:
    absent, off, on = (parse_scenario(_raw(on=x)).config_hash() for x in (None, False, True))
    assert absent == off
    assert on != off


@pytest.mark.parametrize(("change", "message"), [
    ({"operations": {"algorithm": "cbba_b3_timeout"}}, "rule_b4 only"),
    ({"agents": {"ownership_sync": {"horizon_s": 10800, "grace_status_intervals": 2}}},
     "agents.ownership_sync"),
    ({"agents": {"handover": {"window_threshold_ratio": 0.7,
                              "lead_s": 3600}}}, "agents.handover"),
    ({"agents": {"status_on_mode_change": True}}, "agents.status_on_mode_change"),
    ({"network": {"delay_s": 10}}, "network.delay_s"),
    ({"supervisor": {"recovery_min_dwell_s": 30}}, "recovery_min_dwell_s"),
])  # fmt: skip
def test_unsupported_combinations_are_refused(change: dict[str, Any], message: str) -> None:
    raw = _raw(on=True)
    for block, values in change.items():
        raw.setdefault(block, {}).update(values)
    with pytest.raises(ConfigError, match=rf"provisional_hand_on.*{message}"):
        parse_scenario(raw)
    raw["agents"]["provisional_hand_on"] = False
    parse_scenario(raw)  # the same settings without the option are fine


# -- every spacecraft enters protection in the same step ------------------------------------------
def test_same_step_entry_keeps_the_science_only_with_the_option() -> None:
    b0, off, on = (_run(_raw(*x))[0] for x in (("static_b0",), ("rule_b4", False),
                                               ("rule_b4", True)))  # fmt: skip
    entries = {x["t_s"] for tr in off.summary["protection"]["transitions"].values()
               for x in tr if x["to"] == "PROTECTIVE"}  # fmt: skip
    assert entries == {float(ONSET)}  # all four, in one step
    u0, u_off, u_on = (r.summary["operations"]["utility"] for r in (b0, off, on))
    after = [s.start_tick * 10 for s in off.segments if s.start_tick * 10 > ONSET]
    assert after == []  # DL-155: B4 observes nothing after the entry
    assert u_on == u0 > u_off
    assert on.summary["operations"]["n_duplicates"] == 0
    assert len({tuple(t.owner for _, t in sorted(a._public.items()))
                for a in on.agents.values()}) == 1  # fmt: skip
    # protection and the message flow are the same
    assert on.summary["protection"] == off.summary["protection"]
    assert not any(on.summary["protection"]["payload_steps_in_protected_modes"].values())
    assert _messages(on, "type", "receiver", "result") == _messages(
        off, "type", "receiver", "result")  # fmt: skip


def test_without_an_exit_the_option_changes_nothing() -> None:
    (off, log_off), (on, log_on) = (_run(_raw(on=x, hazard=False)) for x in (False, True))
    assert log_off.sha256() == log_on.sha256()
    assert off.trace == on.trace
    assert json.dumps(off.summary, sort_keys=True) == json.dumps(on.summary, sort_keys=True)
