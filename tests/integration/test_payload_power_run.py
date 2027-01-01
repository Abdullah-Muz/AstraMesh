"""A short storm with few switch-ons a day and a payload check in the simulator (DL-272)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.core.events import EventLog
from astramesh.core.rng import RandomStreams
from astramesh.scenarios.nominal_operations import run_nominal_operations

ROOT = Path(__file__).resolve().parents[2]
DEAD_S = 3600


@pytest.fixture(scope="module")
def run() -> Any:
    raw = yaml.safe_load((ROOT / "configs/experiments/storm_mar_2024.yaml").read_text())
    raw["time"]["epoch_utc"] = "2024-03-23T12:00:00Z"  # the storm is under way
    raw["time"]["duration_s"] = 4 * 3600
    raw["operations"]["algorithm"] = "cbba_b3_timeout"
    raw["supervisor"]["payload_warmup_s"] = 900
    raw["supervisor"]["payload_power"] = {"switch_ons_per_day": 4, "check": {}}
    raw["faults"] = [{
        "fault_id": "F1", "type": "payload_degraded", "spacecraft": ["sc03"], "start_s": DEAD_S,
        "cause": "test", "observability": "effects_only", "consequences": "none valid",
    }]  # fmt: skip
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    return run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())


def test_few_switch_ons_and_nothing_observed_in_danger(run: Any) -> None:
    got, storm = run.summary["payload_power"], run.summary["storm"]
    assert max(got["most_a_day"].values()) <= 4
    assert sum(storm["hazard_s"].values()) > 3600
    assert sum(storm["exposed_s"].values()) == 0
    assert sum(run.summary["protection"]["payload_steps_in_protected_modes"].values()) == 0
    assert sum(x["PAYLOAD_OFF"] for x in run.summary["protection"]["time_in_mode_s"].values()) > 0
    assert sum(got["powered_s"].values()) > 0


def test_a_dead_payload_is_found_and_makes_nothing_more(run: Any) -> None:
    found = run.summary["payload_power"]["found_dead_s"]["sc03"]
    assert len(found) == 1
    assert found[0] >= DEAD_S
    assert [g for g in run.segments
            if g.spacecraft == "sc03" and g.start_tick * 10 > found[0]] == []  # fmt: skip
