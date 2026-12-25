"""The experiment on the cost of switching (DL-183)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from astramesh.core.config import parse_scenario

EXPERIMENTS = Path(__file__).resolve().parents[2] / "scripts" / "experiments"


@pytest.fixture(scope="module")
def m() -> Any:
    sys.path.insert(0, str(EXPERIMENTS))
    try:
        spec = importlib.util.spec_from_file_location(
            "switching", EXPERIMENTS / "switching_cost.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(EXPERIMENTS))


def test_without_a_warm_up_the_runs_are_the_recorded_ones(m: Any) -> None:
    old = {(r["storm"], r["arm"]): r for r in m.recorded()}
    assert len({s for s, _ in old}) == 49
    for storm in ("20031024", "20010401"):
        for arm in m.ARMS:
            assert parse_scenario(m.config((storm, arm, 0))).config_hash() != ""
            raw = m.config((storm, arm, 0))
            raw["scenario_id"] = f"PAST_{storm}_{arm}"
            assert parse_scenario(raw).config_hash() == old[(storm, arm)]["config_hash"]
            slow = m.config((storm, arm, 900))
            assert slow["supervisor"]["payload_warmup_s"] == 900.0
            assert parse_scenario(slow).config_hash() != old[(storm, arm)]["config_hash"]


@pytest.mark.parametrize(
    ("gain", "hazard", "better"), [(50, 0, True), (0, 0, False), (50, 9, False)]
)
def test_rule(m: Any, gain: int, hazard: int, better: bool) -> None:
    old = m.recorded()
    rows = []
    for w in m.WARMUPS_S:
        for i, s in enumerate(sorted({r["storm"] for r in old})):
            for arm in m.ARMS:
                pp = arm == "per_pass"
                rows.append({
                    "storm": s, "arm": arm, "warmup_s": w,
                    "utility": 800 + pp * (gain + (i % 3) * (gain > 0)),
                    "protected_s": json.dumps({"sc00": 3600.0}),
                    "unprotected_hazard_s": json.dumps({"sc00": float(pp * hazard)}),
                    "clear_hazard_s": json.dumps({"sc00": 0.0}),
                })  # fmt: skip
    per, res = m.summarize([*old, *rows])
    assert len(per) == 4 * 49
    assert res["0"]["still_better"]  # the recorded result
    assert res["0"]["change"]["mean"] == pytest.approx(0.0596, abs=1e-4)
    assert [res[str(w)]["still_better"] for w in m.WARMUPS_S] == [better] * 3
