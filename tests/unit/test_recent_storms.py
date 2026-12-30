"""The per-pass rule on the storms of 2023 - 2026 (DL-228)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import real_field_map as rf  # type: ignore[import-not-found,unused-ignore]
import recent_storms as rs  # type: ignore[import-not-found,unused-ignore]


def row(storm: str, sat: str, rule: str, limit: float, danger: float, left: float,
        when: str = "all", cleared: float = 400.0) -> dict[str, Any]:  # fmt: skip
    return {"storm": storm, "satellite": sat, "when": when, "rule": rule, "limit_pfu": limit,
            "time_s": 1000.0, "cleared_s": cleared, "danger_s": danger, "open_s": left,
            "danger_all_s": danger, "open_all_s": left}  # fmt: skip


def test_fourteen_storms_outside_the_days_of_the_check() -> None:
    names = list(rs.storms())
    assert len(names) == 14
    assert (names[0], names[-1]) == ("20230716", "20260117")
    assert "20240508" in names
    want = rs.wanted()
    days = {g: {f.split("_")[2] for h, f in want if h == g} for g in ("check", *names)}
    assert all(len(days[n]) == 8 and not days[n] & days["check"] for n in names)
    assert len({f for _, f in want}) == len(want)


def test_a_detector_that_reads_low_is_left_out() -> None:
    same = {"p6": 10.0, "p7": 5.0, "p8": 2.0}
    rates = {"d1": {"n15": same, "n19": same, "m01": same, "m03": same},
             "d2": {"n15": same, "n19": same, "m01": same | {"p7": 3.0}, "m03": same}}  # fmt: skip
    res = rs.compare(rates)
    assert res["used"] == ["m03", "n15", "n19"]
    assert res["left_out"] == ["m01"]
    assert res["ratio_to_median"]["m01"]["d2"]["p7"] == 0.6


def test_the_choice_leaves_no_more_open_than_today() -> None:
    today = "dipole|5|120"
    rows = []
    for n in rs.grid():
        left, clear = 10.0, 400.0
        if n == "field|5|60":
            left, clear = 11.0, 600.0  # most time, but more danger open
        if n == "field|6|60":
            left, clear = 9.0, 500.0
        rows += [row("a", "n15", n, q, 1e5, left, cleared=clear) for q in rs.LIMITS]
    res = rs.choose(rows)
    assert next(iter(res)) == "field|6|60"
    assert today in res
    assert "field|5|60" not in res


def test_the_voltage_tells_the_two_metops_apart() -> None:
    t = np.arange(0.0, 1000.0, 16.0)
    read_t = np.arange(0.0, 1000.0, 32.0)
    volts = np.where((read_t > 300) & (read_t < 500), 649.23, 645.21)
    volts[read_t == 800] = -1.0  # no reading
    gone = t[rs.foreign(t, read_t, volts, "m01")]
    assert (gone.min(), gone.max()) == (256.0, 544.0)  # readings at 320 to 480 s, 64 s around
    assert not rs.foreign(t, read_t, volts, "n18").any()
    assert rs.foreign(t, read_t, np.full(len(read_t), 645.21), "m03").all()


def marks(left: float, strong_left: float, next_left: float, more: float = 500.0) -> dict[str, Any]:
    rows = []
    for q in rs.LIMITS:
        for sat in ("m01", "n15"):
            rows += [row("a", sat, "today", q, 5e4, left / 2),
                     row("a", sat, "today", q, 5e3, strong_left / 2, "strong"),
                     row("a", sat, "next", q, 5e4, next_left / 2, cleared=more),
                     row("a", sat, "next", q, 5e3, 0.0, "strong")]  # fmt: skip
        rows.append(row("a", "bad", "today", q, 5e4, 5e4))  # a satellite that is left out
    seen = (("m01", 0.0, -10.0), ("n15", 2.0, -200.0), ("bad", -30.0, -200.0))
    cross = [{"satellite": s, "edge_minus_model_deg": x, "sym_h_nt": y} for s, x, y in seen]
    res = rs.read_test(rows, cross, ["m01", "n15"])
    assert res["edge_minus_model_deg"]["strong"] == {"n": 1, "p5_50_95": [2.0, 2.0, 2.0]}
    out: dict[str, Any] = res["marks"]
    return out


def test_marks() -> None:
    assert marks(40.0, 90.0, 40.0) == {"A": True, "S": True, "D": True, "N": True}
    assert marks(60.0, 90.0, 40.0)["S"] is False  # 0.06 % of the danger
    assert marks(60.0, 90.0, 40.0)["A"] is True
    assert marks(40.0, 110.0, 40.0)["D"] is False  # 1.1 % while strongly disturbed
    assert marks(40.0, 90.0, 60.0)["N"] is False
    assert marks(40.0, 90.0, 40.0, more=400.0)["N"] is False  # no more time than today
    assert rf.TODAY == ("dipole", 5.0, 120)
