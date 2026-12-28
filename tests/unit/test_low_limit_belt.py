"""The belt and the polar edge with lower limits (DL-209): configuration, check and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import low_limit_belt as st  # type: ignore[import-not-found,unused-ignore]


def test_a_crossing_holds_the_payload_for_the_warm_up() -> None:
    off = np.array([[0], [1], [0], [0], [0]], dtype=bool)
    assert st.held(off, 2)[:, 0].tolist() == [False, True, True, True, False]
    assert st.held(off, 0).tolist() == off.tolist()


def test_the_full_runs_add_only_the_belt() -> None:
    old = st.ll.config("20010814", st.ll.MAIN, "per_pass")
    new = st.full_config("20010814", "per_pass")
    assert new["environment"].pop("radiation_belt") == {}
    assert new.pop("scenario_id") == old.pop("scenario_id") + "_belt"
    assert new == old
    assert len(st.full_jobs()) == 10


def _rows(gain: int) -> list[dict[str, Any]]:
    return [{"storm": f"s{k}", "belt": b, "warmup_s": 60 * m, "arm": a, "quiet_best": 1000,
             "best": {"quiet": 950, "baseline": 600 + k, "per_pass": 600 + gain + 2 * k}[a],
             "belt_closed_s": json.dumps({"sc00": 3600.0})}
            for k in range(6) for b in st.STRENGTHS for m in st.WARMUPS_MIN
            for a in ("quiet", *st.ll.ARMS)]  # fmt: skip


def _sat(belt: float, edge: float, danger: float = 36_000.0) -> list[dict[str, Any]]:
    keys = ("belt", "belt", "edge", "edge")
    names = ("belt_{}_s", "belt_{}_no_electrons_s", "edge_{}_s", "edge_{}_with_electrons_s")
    return [{"storm": s, "limit_pfu": lim,
             **{n.format("danger"): danger for n in names},
             **{n.format("allowed"): belt if k == "belt" else edge
                for k, n in zip(keys, names, strict=True)},
             "met_danger_s": danger, "met_conventional_s": 0.0, "met_per_pass_s": belt}
            for s in ("s0", "s1") for lim in st.LIMITS_PFU]  # fmt: skip


def test_each_mark_can_fail() -> None:
    assert st.summarize(_rows(50), _sat(100.0, 100.0))["marks"] == {"W": True, "A": True, "E": True}
    assert not st.summarize(_rows(-50), _sat(0.0, 0.0))["marks"]["W"]
    assert st.summarize(_rows(50), _sat(500.0, 0.0))["marks"] == {"W": True, "A": False, "E": True}
    assert st.summarize(_rows(50), _sat(0.0, 500.0))["marks"] == {"W": True, "A": True, "E": False}


def test_one_bad_storm_fails_the_mark() -> None:
    sat = _sat(0.0, 0.0, danger=3_600_000.0)
    sat += [{**r, "storm": "s2", "belt_danger_s": 4000.0, "belt_allowed_s": 240.0}
            for r in _sat(0.0, 0.0)[:3]]  # fmt: skip
    near = st.summarize(_rows(50), sat)["near_the_belt"]["10"]
    assert near["share"] < 0.01
    assert near["storms_above_5_percent"] == ["s2"]
    assert not near["passed"]


def test_the_check_reports_a_difference() -> None:
    known = next(r for r in st.rt._table("restart_times.csv") if r["divisor"] == "5")
    row = {**known, "belt": "none"}
    assert st.problems([row], []) == []
    assert len(st.problems([{**row, "best": "-1"}], [])) == 1


def test_mark_c_needs_all_three_conditions() -> None:
    k = {"storm": "s", "arm": "baseline", "belt": "map", "warmup_s": "0", "best": "900",
         "quiet_best": "1000", "belt_closed_s": json.dumps({"sc00": 7200.0})}  # fmt: skip
    run = {"storm": "s", "arm": "baseline", "utility": 890, "observed_over_limit_s": 0.0,
           "belt_off_h": 2.0}  # fmt: skip
    assert st.compared([run], [k])[0]["as_expected"]
    for change in ({"utility": 870}, {"utility": 901}, {"observed_over_limit_s": 30.0},
                   {"belt_off_h": 2.1}):  # fmt: skip
        assert not st.compared([{**run, **change}], [k])[0]["as_expected"]


def test_the_recorded_runs_decide_the_marks() -> None:
    table, sat = (st.rt._table(f) for f in ("low_limit_belt.csv", "low_limit_belt_polar.csv"))
    res = st.summarize(table, sat)
    meta = json.loads((st.ps.ROOT / "docs/results/low_limit_belt_meta.json").read_text())
    assert not meta["git_dirty"]
    assert {k: meta[k] for k in res} == json.loads(json.dumps(res))
    assert res["marks"] == {"W": True, "A": False, "E": True}
    assert all(v["useful"] and v["storms_worse"] == 0 for v in res["science"].values())
    failed = ["20031031", "20040911", "20050114"]
    assert all(v["storms_above_5_percent"] == failed for v in res["near_the_belt"].values())
    none = res["near_the_belt_no_electrons"]
    assert all(v["storms_above_5_percent"] == ["20050114"] for v in none.values())
    for m in res["met_near_the_belt"].values():
        assert 1.26 < m["per_pass_s"] / m["conventional_s"] < 1.31


def test_no_spacecraft_has_more_hazard_in_the_model() -> None:
    at = {(r["storm"], r["belt"], r["warmup_s"], r["arm"]): json.loads(r["unprotected_hazard_s"])
          for r in st.rt._table("low_limit_belt.csv")}  # fmt: skip
    for (s, b, w, arm), hazard in at.items():
        if arm == "per_pass":
            assert all(v <= at[s, b, w, "baseline"][j] for j, v in hazard.items())


def test_the_recorded_simulations_meet_mark_c() -> None:
    table = st.rt._table("low_limit_belt.csv")
    runs = st.rt._table("low_limit_belt_full.csv")
    assert [(r["storm"], r["arm"]) for r in runs] == st.full_jobs()
    raw: list[dict[str, Any]] = [dict(r) for r in runs]
    assert all(r["as_expected"] for r in st.compared(raw, table))
    assert max(float(r["gap"]) for r in runs) == 0.0053
    assert not any(int(r["duplicates"]) for r in runs)
