"""Recent storms with the belt and the wider zone (DL-251): what is refused, and the marks."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import recent_belt as rb  # type: ignore[import-not-found,unused-ignore]


def test_recent_storms_are_refused_without_the_flag() -> None:
    for storm in rb.rs.storms():
        with pytest.raises(PermissionError):
            rb.one((storm, False))


def test_the_older_storms_give_the_recorded_gains() -> None:
    old = rb.gains(rb.rt._table("wider_zone.csv"))
    got = {k: round(v["gain"]["mean"], 3) for k, v in old.items()}
    assert got == {"map|0": 0.118, "map|15": 0.050, "always|0": 0.114, "always|15": 0.050,
                   "alarm|0": 0.114, "alarm|15": 0.050}  # fmt: skip


def test_the_simulated_storms_are_those_of_the_study_without_the_belt() -> None:
    jobs = rb.full_jobs()
    assert len(jobs) == 8
    before = {s for s, d, _, _ in rb.rg.full_jobs() if d == rb.ll.MAIN}
    assert {s for s, _, _ in jobs} == before
    with rb.rg.with_recent():
        base, zone = (rb.wf.config(*j) for j in jobs[:2])
    assert base["environment"]["radiation_belt"] == {}
    assert zone["environment"]["radiation_belt"] == {"wider_zone": "alarm"}
    assert zone["environment"]["replay"]["radiation_tolerance_pfu"] == [20.0, 20.0, 10.0, 40.0]


def _case(mean: float, lo: float) -> dict[str, Any]:
    return {"gain": {"mean": mean, "ci_lo": lo}}


def test_each_mark_of_the_replay_can_fail() -> None:
    old = {"alarm|0": _case(0.114, 0.1), "alarm|15": _case(0.05, 0.04)}
    good = {"alarm|0": _case(0.08, 0.05), "alarm|15": _case(0.03, 0.01)}
    assert rb.marks(good, old) == {"G": True, "Z": True}
    for key, case, broken in (
        ("alarm|15", _case(0.03, -0.001), {"G"}),
        ("alarm|0", _case(0.05, 0.01), {"Z"}),
        ("alarm|15", _case(0.019, 0.01), {"G", "Z"}),
    ):
        new = {**good, key: case}
        assert {k for k, ok in rb.marks(new, old).items() if not ok} == broken


def test_each_part_of_mark_c_can_fail() -> None:
    row = {"storm": "x", "warmup_s": 0, "quiet_best": 100, "closed_h": 5.0}
    cases = (("map", "baseline", 70), ("map", "per_pass", 81), ("alarm", "per_pass", 80))
    rows = [{**row, "zone": z, "arm": a, "best": b} for z, a, b in cases]
    clean = {"storm": "x", "closed_h": 5.0, "observed_over_limit_s": 0.0,
             "observed_in_alarm_zone_s": 0.0}  # fmt: skip
    full = [{**clean, "zone": "map", "arm": "baseline", "utility": 70},
            {**clean, "zone": "alarm", "arm": "per_pass", "utility": 79}]  # fmt: skip
    out, good = rb.judged(full, rows)
    assert good
    assert (out[1]["gap"], out[1]["gain"]) == (0.01, 0.09)
    for i, change in (
        (0, {"observed_over_limit_s": 10.0}), (1, {"observed_in_alarm_zone_s": 10.0}),
        (1, {"closed_h": 5.1}), (1, {"utility": 77}), (1, {"utility": 81}),
    ):  # fmt: skip
        worse = copy.deepcopy(full)
        worse[i].update(change)
        assert not rb.judged(worse, rows)[1]


def test_the_recorded_replay_decides_the_marks() -> None:
    rows = rb.rt._table("recent_belt.csv")
    assert {r["storm"] for r in rows} == set(rb.rs.storms())
    assert rb.problems(rows) == []  # without the belt as in recent_gain.csv
    res = rb.summarize(rows)
    assert res["marks"] == {"G": True, "Z": True}
    gain = {k: round(v["gain"]["mean"], 3) for k, v in res["recent"].items()}
    assert gain == {"none|0": 0.093, "none|15": 0.048, "map|0": 0.083, "map|15": 0.036,
                    "always|0": 0.081, "always|15": 0.036, "alarm|0": 0.081,
                    "alarm|15": 0.036}  # fmt: skip
    assert not any(v["storms_worse"] for v in res["recent"].values())
    meta = json.loads((rb.rt.RESULTS / "recent_belt_meta.json").read_text())
    assert (meta["marks"], meta["recent"]) == (res["marks"], res["recent"])


def test_the_recorded_simulations_decide_mark_c() -> None:
    full = rb.rt._table("recent_belt_full.csv")
    assert sorted((r["storm"], r["zone"], r["arm"]) for r in full) == sorted(rb.full_jobs())
    out, good = rb.judged(full, rb.rt._table("recent_belt.csv"))
    assert good
    assert max(r["gap"] for r in out) == 0.00265
    assert [str(r["gain"]) for r in out] == [r["gain"] for r in full]
