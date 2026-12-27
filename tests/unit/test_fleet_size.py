"""The fleet-size study (DL-194): fleets, scoring and the check against recorded runs."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import fleet_size as fs  # type: ignore[import-not-found,unused-ignore]

from astramesh.core.config import NominalOperationsScenario, parse_scenario


def test_four_spacecraft_are_the_recorded_configuration() -> None:
    for arm in ("quiet", "baseline", "per_pass"):
        mine, old = fs.config("20010814", 4, arm), fs.ps.config(("20010814", fs.ps.B3, arm))
        assert {**mine, "scenario_id": ""} == {**old, "scenario_id": ""}


def test_twelve_spacecraft_repeat_the_limits() -> None:
    cfg = parse_scenario(fs.config("20010814", 12, "baseline"))
    assert isinstance(cfg, NominalOperationsScenario)
    assert cfg.environment is not None
    assert cfg.environment.replay is not None
    assert [cfg.environment.replay.tolerance_pfu(k) for k in range(12)] == [
        100.0, 100.0, 50.0, 200.0] * 3  # fmt: skip


def test_a_larger_drawn_fleet_contains_the_smaller() -> None:
    small, large = fs.fleets(4)["drawn"], fs.fleets(12)["drawn"]
    assert small.shape == (fs.N_DRAWN, 4)
    assert (large[:, :4] == small).all()
    assert set(np.unique(large)) == {0, 1, 2}


def test_science_counts_a_task_once_and_the_plan_only_for_its_spacecraft() -> None:
    done = np.zeros((3, 2, 3), dtype=bool)  # task, spacecraft, limit
    done[0, :, 2] = True  # both can, if they tolerate 200 pfu
    done[1, 1, :] = True  # only spacecraft 1, at any limit
    plan, priority = np.array([0, 0, -1]), np.array([4, 3, 5])
    fleet = np.array([[2, 2], [0, 2]])
    # fleet 1: both tasks shared, the plan makes task 0; fleet 2: spacecraft 0 is off
    assert fs.science(done, plan, priority, fleet) == (7.0, 2.0)


def _table(name: str) -> list[dict[str, Any]]:
    with (Path(__file__).resolve().parents[2] / "docs" / "results" / name).open(newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("n", [8, 12])
def test_the_recorded_runs_meet_both_marks(n: int) -> None:
    replay = {(r["storm"], r["arm"]): {k: float(r[k]) for k in
                                       ("quiet_best", "quiet_static", "best", "static")}
              for r in _table("fleet_size.csv")
              if r["fleet"] == "pattern" and int(r["n"]) == n}  # fmt: skip
    runs = [r for r in _table("fleet_size_full.csv") if int(r["n"]) == n]
    assert len(runs) == 15
    gaps = []
    for r in runs:
        quiet = replay[r["storm"], "baseline"]["quiet_best"]
        best = quiet if r["arm"] == "quiet" else replay[r["storm"], r["arm"]]["best"]
        gaps.append((best - float(r["utility_dup_charged"])) / quiet)
        assert int(r["payload_steps_in_protected_modes"]) == 0
        assert int(r["n_duplicates"]) == 0
    assert min(gaps) >= 0
    assert max(gaps) == pytest.approx(0.0079, abs=5e-5)  # mark C: at most 0.02
    assert gaps.count(0.0) == 12
    gain = fs.ps.interval(fs.advantage([v for (_, a), v in replay.items() if a == "baseline"]))
    assert gain["n"] == 49
    assert gain["ci_lo"] - max(gaps) == pytest.approx(0.055, abs=5e-4)  # mark S: above 0
