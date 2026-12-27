"""The cost of storms by year (DL-196): shared hours, sums and the recorded table."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import yearly_storm_cost as yc  # type: ignore[import-not-found,unused-ignore]

from astramesh.core.config import NominalOperationsScenario, parse_scenario

RESULTS = yc.ps.ROOT / "docs" / "results"


@pytest.fixture(scope="module")
def study() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    out: tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]] = yc.study(
        yc.read_coverage()
    )
    return out


def test_limits_and_length_are_those_of_the_recorded_runs() -> None:
    cfg = parse_scenario(yc.ps.config(("20010401", yc.ps.B3, "baseline")))
    assert isinstance(cfg, NominalOperationsScenario)
    assert cfg.environment is not None
    assert cfg.environment.replay is not None
    assert tuple(cfg.environment.replay.tolerance_pfu(k) for k in range(4)) == yc.LIMITS_PFU
    assert cfg.time.duration_s == yc.RUN_S


def test_shared_hours_are_weighed_by_danger() -> None:
    t = np.arange(4)
    flux = np.array([60.0, 250.0, 100.0, np.nan])  # over the limit of 1, 4 and 3 satellites
    each, total = yc.shared_part(t, flux, end_before=1)
    assert each == [0.0, 0.0, pytest.approx(1 / 3), 0.0]
    assert total == pytest.approx(1 / 8)
    assert yc.shared_part(t, flux, end_before=0) == ([0.0] * 4, 0.0)
    assert yc.shared_part(t, np.zeros(4), end_before=4) == ([0.0] * 4, 0.0)


def test_cost_of_one_window_by_hand() -> None:
    def run(utility: int, off_s: float) -> dict[str, Any]:
        return {"utility": utility,
                "protected_s": json.dumps({f"sc{j:02d}": off_s for j in range(4)})}  # fmt: skip

    w = {"storm": "x", "year": 2001, "shared_days": 1.0, "share": 0.25,
         "share_each": [0.5, 0.0, 0.0, 0.0], "hours_ge100": 1.0}  # fmt: skip
    runs = {("x", "quiet"): run(1000, 0.0), ("x", "baseline"): run(800, 86400.0),
            ("x", "per_pass"): run(1010, 43200.0)}  # fmt: skip
    r = yc.cost(w, runs)
    days = 690600 / 86400
    assert r["lost_baseline_raw"] == pytest.approx(0.2 * days)
    assert r["lost_baseline"] == pytest.approx(0.15 * days)
    assert r["lost_baseline_low"] == pytest.approx(0.2 * days - 1)
    assert r["lost_per_pass"] < 0  # a gain is not cut to zero
    assert [r[f"off_baseline_sc{j:02d}"] for j in range(4)] == [0.5, 1.0, 1.0, 1.0]


def test_years_add_up_to_the_windows_and_empty_years_are_zero(study: Any) -> None:
    per, rows, res = study
    assert len(per) == 49
    assert [r["year"] for r in rows] == list(range(1997, 2018))
    assert sum(r["windows"] for r in rows) == 49
    for arm in yc.ARMS:
        for key in (f"lost_{arm}", f"lost_{arm}_raw", f"lost_{arm}_low"):
            assert sum(r[key] for r in rows) == pytest.approx(sum(r[key] for r in per))
        off = sum(r[f"off_{arm}_sc{j:02d}"] for r in per for j in range(4)) / 4
        assert sum(r[f"off_{arm}_mean"] for r in rows) == pytest.approx(off)
    for r in rows:
        assert r["complete"]
        if not r["windows"]:
            assert r["lost_baseline"] == r["won_back"] == r["off_baseline_max"] == 0
            assert r["goes_h_ge100"] == 0
        for arm in yc.ARMS:
            assert r[f"lost_{arm}_low"] <= r[f"lost_{arm}"] <= r[f"lost_{arm}_raw"]
    assert res["windows_into_next_year"] == []


def test_hours_in_the_windows_count_once(study: Any) -> None:
    """The hours at 100 pfu in the windows and outside them make up the whole GOES record."""
    for r in study[1]:
        assert r["hours_ge100"] + r["goes_h_ge100_outside"] == pytest.approx(
            r["goes_h_ge100"], abs=0.02
        )


def test_recorded_files_are_reproduced(study: Any) -> None:
    per, rows, res = study
    for name, mine in (("yearly_storm_cost_windows", per), ("yearly_storm_cost", rows)):
        with (RESULTS / f"{name}.csv").open(newline="") as f:
            assert list(csv.DictReader(f)) == [
                {k: str(v) for k, v in r.items()} for r in yc.rounded(mine)
            ]
    meta = json.loads((RESULTS / "yearly_storm_cost_meta.json").read_text())
    assert {k: meta[k] for k in res} == res
