"""The study with the inner radiation belt (DL-190)."""

from __future__ import annotations

import importlib.util
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from astramesh.dynamics.radiation_belt import widened

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture(scope="module")
def m() -> Any:
    sys.path[:0] = [str(SCRIPTS / "experiments"), str(SCRIPTS / "data")]
    try:
        path = SCRIPTS / "experiments" / "belt_study.py"
        spec = importlib.util.spec_from_file_location("belt_study", path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        del sys.path[:2]


def test_widened_both_ways() -> None:
    hot = np.zeros((9, 2), dtype=bool)
    hot[4, 0] = hot[0, 1] = True
    got = widened(hot, 2)
    assert np.flatnonzero(got[:, 0]).tolist() == [2, 3, 4, 5, 6]
    assert np.flatnonzero(got[:, 1]).tolist() == [0, 1, 2]


def test_calibration_pulses_are_dropped_and_the_belt_is_kept(m: Any) -> None:
    d = {k: np.array(v) for k, v in {
        "p6": [264.2, 900.0, 0.4, 900.0], "p7": [264.1, 930.0, 0.3, 930.0],
        "p8": [264.0, 730.0, 0.3, 730.0], "p9": [264.1, 380.0, 0.2, 380.0],
        "lat": [-25.0, -25.0, -25.0, 40.0], "lon": [-50.0] * 4}.items()}  # fmt: skip
    assert m.mk.belt_samples(d).tolist() == [False, True, True, False]


def test_fill_leaves_no_gap_and_ends_at_zero(m: Any) -> None:
    n = np.nan
    t = np.array([[n, n, n, n, n], [n, 8.0, n, 4.0, n]])
    np.testing.assert_array_equal(m.mk.fill(t), [[0] * 5, [8, 8, 6, 4, 0]])


def test_marks(m: Any) -> None:
    rows = [{"storm": s, "belt": b, "arm": a, "utility": u - (5 if b == "map" else 0),
             "off_h": 1.0, "belt_hot_h": 0.5}
            for s in ("a", "b", "c") for b in m.STRENGTHS
            for a, u in (("quiet", 100), ("baseline", 80), ("per_pass", 90))]  # fmt: skip
    sat = [{"storm": s, "limit_pfu": lim, "danger_s": 7200.0, "allowed_s": x,
            "allowed_by_map_alone_s": x, "map_hot_s": 1.0, "map_hot_cold_s": 0.0}
           for lim in (50.0, 100.0, 200.0) for s, x in (("a", 0.0), ("b", 100.0))]  # fmt: skip
    r = m.summarize(rows, sat, dict.fromkeys("abc", 100))
    assert r["W"]
    assert r["A"]
    assert r["science"]["map"]["kept"] == {"quiet": 0.95, "baseline": 0.75, "per_pass": 0.85}
    sat[-1]["allowed_s"] = 400.0  # more than 5 % of that storm
    assert not m.summarize(rows, sat, dict.fromkeys("abc", 100))["A"]


def test_finished_work_is_reused_only_for_the_same_commit(m: Any, tmp_path: Path) -> None:
    calls = []

    def work(x: int) -> dict[str, int]:
        calls.append(x)
        return {"value": 2 * x}

    with ThreadPoolExecutor(1) as ex:
        for commit, n in (("a", 2), ("a", 2), ("b", 4)):
            got = list(m.resumed(ex, work, {"p": 1, "q": 2}, tmp_path, commit))
            assert sorted(r["value"] for r in got) == [2, 4]
            assert len(calls) == n
