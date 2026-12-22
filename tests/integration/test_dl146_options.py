"""DL-146 options in short operations runs: the supervisor in shadow (H4), the
stale_status fault (S06) and B4's status on mode change. All are off by default, and
their defaults leave configuration hashes unchanged."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml

from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.core.events import EventLog
from astramesh.core.rng import RandomStreams
from astramesh.faults.schedule import Fault, FaultSchedule
from astramesh.scenarios.nominal_operations import run_nominal_operations

ROOT = Path(__file__).resolve().parents[2]
H = 3600
IDS = ["sc00", "sc01", "sc02", "sc03"]


def _raw(algorithm: str, hours: float, **extra: Any) -> dict[str, Any]:
    raw = yaml.safe_load((ROOT / "configs/experiments/nominal_ops_b0_24h.yaml").read_text())
    cfg: dict[str, Any] = copy.deepcopy(raw)
    cfg["time"]["duration_s"] = int(hours * H)
    cfg["operations"]["algorithm"] = algorithm
    cfg.update(copy.deepcopy(extra))
    return cfg


def _run(raw: dict[str, Any]) -> Any:
    parsed = parse_scenario(raw)
    assert isinstance(parsed, NominalOperationsScenario)
    return run_nominal_operations(parsed, RandomStreams(parsed.random.seed), EventLog())


def _fault(fid: str, kind: str, start: int, end: int, sc: str) -> dict[str, Any]:
    return {
        "fault_id": fid,
        "type": kind,
        "spacecraft": [sc],
        "start_s": start,
        "end_s": end,
        "cause": "test",
        "observability": "effects_only",
        "consequences": "test",
    }


def test_defaults_leave_configuration_hashes_unchanged() -> None:
    raw = _raw("rule_b4", 1)
    explicit = copy.deepcopy(raw)
    explicit["agents"]["status_on_mode_change"] = False
    explicit.setdefault("supervisor", {})["enabled"] = True
    assert parse_scenario(raw).config_hash() == parse_scenario(explicit).config_hash()
    on = copy.deepcopy(raw)
    on["agents"]["status_on_mode_change"] = True
    assert parse_scenario(on).config_hash() != parse_scenario(raw).config_hash()


def test_status_on_mode_change_is_b4_only() -> None:
    raw = _raw("cbba_b3", 1)
    raw["agents"]["status_on_mode_change"] = True
    with pytest.raises(ValueError, match="rule_b4 only"):
        parse_scenario(raw)


def test_fault_schedule_reports_stale_status_only_while_active() -> None:
    f = Fault("F", "stale_status", ("sc01",), (), 100, 200, 1.0, "c", "effects_only", True, "x")
    fs = FaultSchedule([f], IDS)
    assert fs.has_stale_status
    assert not fs.status_stale("sc01", 99)
    assert fs.status_stale("sc01", 100)
    assert not fs.status_stale("sc01", 200)
    assert not fs.status_stale("sc00", 150)
    assert not FaultSchedule([], IDS).has_stale_status


def _hazard(start: int, end: int) -> dict[str, Any]:
    return {"environment": {"background_exposure_ratio": 0.1, "forecasts": [
        {"forecast_id": "HZ", "spacecraft": ["sc00"], "start_s": start, "end_s": end,
         "exposure_ratio": 1.2}]}}  # fmt: skip


def test_supervisor_off_runs_in_shadow_and_counts_unsafe_payload_steps() -> None:
    on = _run(_raw("static_b0", 6, **_hazard(0, 6 * H)))
    raw = _raw("static_b0", 6, **_hazard(0, 6 * H))
    raw.setdefault("supervisor", {})["enabled"] = False
    off = _run(raw)
    assert "supervisor_shadow" not in on.summary
    p, sh = off.summary["protection"], off.summary["supervisor_shadow"]
    assert all(not tr for tr in p["transitions"].values())  # acted-on mode stays NOMINAL
    assert sh["shadow_transitions"]["sc00"] >= 2  # the shadow still protects
    assert sh["shadow_time_in_mode_s"]["sc00"]["PROTECTIVE"] > 0
    assert sh["unsafe_payload_steps"]["sc00"] > 0
    assert set(sh["unsafe_payload_steps_by_mode"]["sc00"]) <= {"PROTECTIVE", "RECOVERY"}
    assert sum(sh["unsafe_payload_steps"][a] for a in IDS if a != "sc00") == 0
    assert off.summary["operations"]["utility"] >= on.summary["operations"]["utility"]


def test_stale_status_repeats_the_pre_fault_mode_to_peers() -> None:
    faults = [_fault("F1", "critical_fault", H, 3 * H, "sc01"),
              _fault("F2", "stale_status", H, 3 * H, "sc01")]  # fmt: skip
    stale = _run(_raw("rule_b4", 4, faults=faults))
    fresh = _run(_raw("rule_b4", 4, faults=faults[:1]))
    events = [e for e in stale.trace if e["event"] == "status_stale"]
    assert events
    assert all(e["sender"] == "sc01" and H * 10**9 <= e["t_ns"] < 3 * H * 10**9 for e in events)
    assert {e["sent"]["mode"] for e in events} == {"NOMINAL"}
    assert "SAFE" in {e["true"]["mode"] for e in events}
    mm = stale.summary["stale_status"]["mode_mismatch_s"]
    assert min(mm[f"{a}->sc01"] for a in IDS if a != "sc01") > H  # most of the 2 h
    assert "stale_status" not in fresh.summary
    assert not [e for e in fresh.trace if e["event"] == "status_stale"]


def test_status_on_mode_change_sends_status_at_each_tasking_boundary() -> None:
    onset = H + 10  # off the 30 s status grid: NOMINAL -> PROTECTIVE in one update
    base = _run(_raw("rule_b4", 4, **_hazard(onset, 2 * H)))
    raw = _raw("rule_b4", 4, **_hazard(onset, 2 * H))
    raw["agents"]["status_on_mode_change"] = True
    fix = _run(raw)
    crossing = {round(x["t_s"]) for x in fix.summary["protection"]["transitions"]["sc00"]
                if (x["from"] in ("NOMINAL", "STORM_WATCH"))
                != (x["to"] in ("NOMINAL", "STORM_WATCH"))}  # fmt: skip
    assert crossing
    sends = {
        round(e["t_ns"] / 1e9)
        for e in fix.trace
        if e["event"] == "send" and e["sender"] == "sc00" and e["type"] == "status"
    }
    base_sends = {
        round(e["t_ns"] / 1e9)
        for e in base.trace
        if e["event"] == "send" and e["sender"] == "sc00" and e["type"] == "status"
    }
    assert onset in crossing
    assert crossing <= sends
    assert onset not in base_sends  # without the fix, peers hear of it only later
    assert fix.summary["protection"]["transitions"] == base.summary["protection"]["transitions"]
