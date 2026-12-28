"""The rule for shutting down around passes only (DL-213): formula, test cases and marks."""

from __future__ import annotations

import json
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import worth_rule as wr  # type: ignore[import-not-found,unused-ignore]


def test_the_line_ends_at_the_clear_stretch() -> None:
    g = wr.clear_stretch(525)
    assert g == pytest.approx(26.7, abs=0.05)
    assert wr.line(525, g) == pytest.approx(0.0, abs=1e-12)
    assert wr.line(525, 60) == 0.0
    assert wr.line(525, 0) == pytest.approx(2 * g / wr.period_min(525))


def test_the_calculator_agrees_with_the_line_near_the_poles() -> None:
    got = wr.calculator(525, 97.5)
    assert all(a >= b for a, b in pairwise(got))
    for w, x in zip(wr.RESTARTS, got, strict=True):
        assert x == pytest.approx(wr.line(525, w), abs=0.01)


def test_an_orbit_that_misses_the_edge_saves_everything() -> None:
    assert wr.calculator(500, 20, (0, 60)) == [1.0, 1.0]


def test_the_edges_are_those_of_the_large_storms() -> None:
    e = wr.storm_edges()
    assert np.quantile(e, np.arange(0.05, 1, 0.1)) == pytest.approx(wr.EDGES, abs=0.006)
    assert e.mean() == pytest.approx(wr.MEAN_EDGE, abs=0.05)


def test_the_test_cases_are_new_and_fixed() -> None:
    o = wr.orbits()
    tilt = [v["mean_inclination_deg"] for v in o.values()]
    assert sum(80 <= i <= 100 for i in tilt) == 8
    assert sum(45 <= i < 80 for i in tilt) == 8
    assert o["o00"] == {"mean_altitude_km": 1080.3, "mean_inclination_deg": 95.02,
                        "raan_deg": 323.9}  # fmt: skip
    assert len(set(wr.jobs())) == 224


def _case(shift: float, gap_min: float) -> dict[str, Any]:
    cells = [{"inclination_deg": i, "restart_min": w, "simulator": 0.5 - w / 100,
              "calculator": 0.5 - w / 100 + shift, "line": 0.5 - w / 100 if i >= 80 else ""}
             for i in (60, 90) for w in wr.RESTARTS]  # fmt: skip
    rows = [{"restart_min": 0, "off_whole_storm_s": 11, "above_limit_s": 10}]
    sat = [{"limit_pfu": lim, "alarm_s": 100.0, "danger_s": 20.0,
            "clear_s": json.dumps([60 * gap_min] * 3), **{f"saved_{w}": 50.0 for w in wr.RESTARTS}}
           for lim in wr.SAT_LIMITS]  # fmt: skip
    return dict(wr.summarize(cells, rows, sat)["marks"])


def test_the_marks_can_fail() -> None:
    assert _case(0.0, 35.0) == {"C": True, "L": True, "K": True, "R": True}
    assert _case(0.06, 35.0)["C"] is False
    assert _case(-0.2, 35.0)["K"] is False
    assert _case(0.0, 30.0)["R"] is False


def _table(name: str) -> list[dict[str, Any]]:
    return list(wr.wz.rt._table(name))


def test_the_recorded_runs_decide_the_marks() -> None:
    meta = json.loads((wr.ps.ROOT / "docs/results/worth_rule_meta.json").read_text())
    rows, sat = _table("worth_rule_runs.csv"), _table("worth_rule_satellites.csv")
    cells = wr.compared(rows)
    got = json.loads(json.dumps(wr.summarize(cells, rows, sat)))
    assert got["marks"] == {"C": True, "L": False, "K": True, "R": True}
    assert not meta["git_dirty"]
    assert meta["orbits"] == wr.orbits()
    assert got == {k: meta[k] for k in got}
    assert [float(c["simulator"]) for c in _table("worth_rule.csv")] == [
        c["simulator"] for c in cells]  # fmt: skip


def test_the_height_of_the_orbit_explains_most_of_the_miss() -> None:
    errors = []
    for c in _table("worth_rule.csv"):
        h, w = float(c["height_km"]), float(c["restart_min"])
        if c["line"] == "" or w > 25:
            continue
        period = wr.period_min(h)
        stretch = period * wr.edge_at_height(h) / 180 - 2 * wr.GUARD_MIN
        errors.append(max(0.0, stretch - w) / (period / 2) - float(c["simulator"]))
    assert max(map(abs, errors)) == pytest.approx(0.0246, abs=0.0005)
    assert np.mean(np.abs(errors)) == pytest.approx(0.0096, abs=0.0005)
