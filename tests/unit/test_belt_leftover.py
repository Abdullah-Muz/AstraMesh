"""The split of what is left near the belt (DL-210): bins and sums."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import belt_leftover as bl  # type: ignore[import-not-found,unused-ignore]

POLAR = "low_limit_belt_polar.csv"


def test_every_hot_sample_falls_in_one_bin() -> None:
    x = np.array([0.9, 1.0, 1.7, 2.2, 3.2, 99.0])
    hot = np.array([True, True, True, False, True, True])
    got = bl.split(x, bl.SHELLS, hot)
    assert got == {"1-1.5": 32.0, "1.5-2": 16.0, "2-2.5": 0.0, "2.5-3.2": 0.0, "3.2+": 32.0}


def test_satellites_are_summed() -> None:
    a, b = {"x": 1.0, "d": {"m": 2.0}}, {"x": 3.0, "d": {"m": 4.0, "n": 5.0}}
    assert bl.added(bl.added({}, a), b) == {"x": 4.0, "d": {"m": 6.0, "n": 5.0}}
    assert json.dumps(a) == json.dumps({"x": 1.0, "d": {"m": 2.0}})


def test_the_recorded_leftover_is_trapped() -> None:
    got = json.loads((bl.ps.ROOT / "docs/results/belt_leftover.json").read_text())
    assert not got["git_dirty"]
    assert sorted(got["storms"]) == sorted(bl.STORMS)
    polar = {(r["storm"], float(r["limit_pfu"])): r for r in bl.st.rt._table(POLAR)}
    for storm, limits in got["storms"].items():
        for lim, x in limits.items():
            assert x["allowed_s"] == float(polar[storm, float(lim)]["belt_allowed_s"])
            for k in ("by_day", "by_shell", "by_ratio"):
                assert sum(x[k].values()) == x["allowed_s"]
            here, there = x["ring_belt_longitudes"], x["ring_other_longitudes"]
            assert there["seen_s"] > here["seen_s"]
            assert there["hot_s"] < 0.02 * here["hot_s"]
    first = got["storms"]["20050114"]["10"]
    assert first["by_day"]["2005-01-14"] == 2944.0
    assert first["ring_belt_longitudes"]["hot_not_electrons_s"] == 14048.0
