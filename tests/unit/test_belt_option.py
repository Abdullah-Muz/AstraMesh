"""The inner radiation belt as an option of the simulator (DL-191)."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest

from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.core.events import EventLog
from astramesh.core.rng import RandomStreams
from astramesh.scenarios.nominal_operations import run_nominal_operations

EXPERIMENTS = Path(__file__).resolve().parents[2] / "scripts" / "experiments"


@pytest.fixture(scope="module")
def raw() -> dict[str, Any]:
    """The first 14 h of a past storm's configuration."""
    sys.path.insert(0, str(EXPERIMENTS))
    try:
        ps = importlib.import_module("past_storms_comparison")
    finally:
        sys.path.remove(str(EXPERIMENTS))
    c: dict[str, Any] = ps.config(("20010408", "static_b0", "baseline"))
    c["time"]["duration_s"] = 14 * 3600
    return c


def _run(raw: dict[str, Any], belt: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    env = {**raw["environment"], **({} if belt is None else {"radiation_belt": belt})}
    cfg = parse_scenario({**raw, "environment": env})
    assert isinstance(cfg, NominalOperationsScenario)
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
    return run.summary, cfg.config_hash()


def test_belt_closes_observations_and_is_off_by_default(raw: dict[str, Any]) -> None:
    off, h_off = _run(raw, None)
    on, h_on = _run(raw, {})
    assert "radiation_belt" not in off
    assert h_on != h_off
    b = on["radiation_belt"]
    assert sum(b["over_limit_s"].values()) > 0
    assert all(b["closed_s"][a] >= b["over_limit_s"][a] for a in b["closed_s"])
    assert sum(b["observed_over_limit_s"].values()) == 0
    assert b["tasks_dropped"] == off["operations"]["n_tasks"] - on["operations"]["n_tasks"] > 0
    assert on["operations"]["utility"] <= off["operations"]["utility"]


def test_belt_needs_limits_and_the_named_files(raw: dict[str, Any]) -> None:
    env = {"background_exposure_ratio": 0.0, "radiation_belt": {}}
    with pytest.raises(ValueError, match=r"needs environment\.replay"):
        parse_scenario({**raw, "environment": env})
    with pytest.raises(ValueError, match="pinned"):
        _run(raw, {"map_sha256": "0" * 64})


def test_the_wider_zone_is_off_by_default_and_closes_more(raw: dict[str, Any]) -> None:
    plain, h_plain = _run(raw, {})
    assert _run(raw, {"wider_zone": None})[1] == h_plain
    wide, h_wide = _run(raw, {"wider_zone": "always"})
    assert h_wide != h_plain
    a, b = plain["radiation_belt"], wide["radiation_belt"]
    assert "observed_closed_s" not in a
    assert "alarm_zone_s" not in b
    assert all(b["closed_s"][k] > a["closed_s"][k] for k in a["closed_s"])
    assert b["tasks_dropped"] > a["tasks_dropped"]
    assert sum(b["observed_closed_s"].values()) == 0


def test_the_alarm_zone_only_limits_what_per_pass_opens(raw: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="needs it"):
        _run(raw, {"wider_zone": "alarm"})
    sys.path.insert(0, str(EXPERIMENTS))
    try:
        st = importlib.import_module("low_limit_belt")
    finally:
        sys.path.remove(str(EXPERIMENTS))
    c = st.full_config("20031031", "per_pass")  # an alarm from the first hour on
    c["time"]["duration_s"], c["operations"]["algorithm"] = 6 * 3600, "static_b0"
    plain, wide = _run(c, {})[0], _run(c, {"wider_zone": "alarm"})[0]
    a, b = plain["radiation_belt"], wide["radiation_belt"]
    assert b["closed_s"] == a["closed_s"]
    assert b["tasks_dropped"] == a["tasks_dropped"]  # the planners are not told
    assert sum(b["observed_in_alarm_zone_s"].values()) == 0
    for k, zone_s in b["alarm_zone_s"].items():
        clear = [s["protection"]["time_in_mode_s"][k]["STORM_CLEAR"] for s in (plain, wide)]
        assert 0 < clear[0] - clear[1] <= zone_s
