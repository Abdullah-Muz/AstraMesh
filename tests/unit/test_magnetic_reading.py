"""The magnetic reading late, frozen, missing or wrong (DL-187)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from astramesh.forecast.access import CutoffModel

EXPERIMENTS = Path(__file__).resolve().parents[2] / "scripts" / "experiments"
SER = SimpleNamespace(
    start_ns=0, step_ns=300 * 10**9, latency_ns=600 * 10**9, sym_h_nt=-np.arange(96.0)
)


@pytest.fixture(scope="module")
def m() -> Any:
    sys.path.insert(0, str(EXPERIMENTS))
    try:
        spec = importlib.util.spec_from_file_location(
            "reading", EXPERIMENTS / "magnetic_reading.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["reading"] = module  # dataclasses look their module up
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(EXPERIMENTS))


def _at(m: Any, name: str, t: list[float], start: float | None = None) -> tuple[Any, Any]:
    case = next(c for c in (*m.cases(), *m.OUTAGES) if c.name == name)
    return m.reading(SER, np.array(t, dtype=float), case, start)  # type: ignore[no-any-return]


def test_late_hourly_and_wrong_readings(m: Any) -> None:
    t = [599.0, 600.0, 899.0, 900.0, 7200.0]
    np.testing.assert_array_equal(_at(m, "right", t)[0], [np.nan, 0, 0, -1, -22])
    np.testing.assert_array_equal(_at(m, "late_60", t)[0], [np.nan] * 4 + [-10])
    np.testing.assert_array_equal(_at(m, "weak_50", t)[0], [np.nan, 50, 50, 49, 28])
    np.testing.assert_array_equal(_at(m, "half", t)[0], [np.nan, 0, 0, -0.5, -11])
    assert np.isnan(_at(m, "missing", t)[0]).all()
    # the mean of records 0 to 11 once the first hour is over, for the whole second hour
    hours = _at(m, "hourly", [3599.0, 3600.0, 7199.0, 7200.0])[0]
    np.testing.assert_array_equal(hours, [np.nan, -5.5, -5.5, -17.5])


def test_outages_last_six_hours(m: Any) -> None:
    t = [3600.0, 7200.0, 7200.0 + 6 * 3600 - 1, 7200.0 + 6 * 3600]
    np.testing.assert_array_equal(_at(m, "frozen", t, 7200.0)[0], [-10, -22, -22, -94])
    np.testing.assert_array_equal(_at(m, "gap", t, 7200.0)[0], [-10, np.nan, np.nan, -94])
    # with the repair the frozen value is used for 3 h, then it counts as missing
    late = [7200.0 + 600, 7200.0 + 2.9 * 3600 - 600, 7200.0 + 3 * 3600]
    sym, extra = _at(m, "frozen+widen", late, 7200.0)
    np.testing.assert_array_equal(sym, [-22, -22, np.nan])
    np.testing.assert_allclose(extra, [1.2, 7.3, 0.0])


def test_repair_changes_nothing_for_a_normal_reading(m: Any) -> None:
    t = np.arange(600.0, 28000.0, 10.0)
    sym, extra = m.reading(SER, t, m.Case("x", widen=True))
    np.testing.assert_array_equal(sym, _at(m, "right", list(t))[0])
    assert not extra.any()
    assert list(m.MOTION_DEG.values()) == sorted(m.MOTION_DEG.values())


def test_edge_is_never_beyond_that_of_a_missing_reading(m: Any) -> None:
    cut = CutoffModel()
    sym = np.array([0.0, np.nan, -1000.0, -191.1])
    out = m.edge(cut, sym, np.array([0.0, 0.0, 7.0, 3.0]))
    np.testing.assert_allclose(out, [65.2, 50.2, 50.2, 52.2])


def test_marks(m: Any) -> None:
    quiet = {"a": 100, "b": 100}
    rows = []
    for s in quiet:
        for c in m.cases():
            for arm in ("per_pass", "baseline"):
                worse = c.name == "late_60" and arm == "per_pass" and s == "b"
                rows.append({
                    "storm": s, "case": c.name, "arm": arm,
                    "utility": (90 if s == "a" else 91) if arm == "per_pass" else 80,
                    "protected_s": [0, 0], "unprotected_s": [60, 70 if worse else 0],
                })  # fmt: skip
    sat = [{"storm": "a", "case": c.name, "limit_pfu": lim, "danger_s": 7200.0,
            "cleared_s": 500.0 if c.name == "half" else 0.0}
           for c in m.cases() for lim in (50.0, 100.0, 200.0)]  # fmt: skip
    per, res = m.summarize(rows, sat, quiet)
    assert len(per) == 2 * 2 * len(m.cases())
    assert res["late_60/per_pass"]["storms_with_more_danger"] == ["b"]
    assert res["late_60/per_pass"]["worst_extra_unprotected_s"] == 70
    assert not res["late_60/per_pass"]["S"]
    assert res["missing/per_pass"]["S"]
    assert res["missing/per_pass"]["W"]
    assert res["missing/per_pass"]["M"]
    assert not res["half/per_pass"]["M"]
    assert not res["missing/baseline"]["W"]


def test_outage_marks(m: Any) -> None:
    rows = [{"storm": s, "case": c.name, "outages_with_danger": 40,
             "with_more_danger": n, "worst_extra_unprotected_s": 10 * n}
            for s in ("a", "b") for c in m.OUTAGES
            for n in [3 if (s, c.name) == ("b", "frozen") else 0]]  # fmt: skip
    out = m.summarize_outages(rows)
    assert out["frozen"]["with_more_danger"] == 3
    assert out["frozen"]["storms_with_more_danger"] == ["b"]
    assert not out["frozen"]["S"]
    assert out["gap"]["S"]
    assert out["gap"]["outages_with_danger"] == 80
