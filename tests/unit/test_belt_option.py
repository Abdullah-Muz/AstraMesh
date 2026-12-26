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
