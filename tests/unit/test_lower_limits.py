"""The study with lower radiation limits (DL-200): configuration, check and marks."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import lower_limits as ll  # type: ignore[import-not-found,unused-ignore]


def test_only_the_limits_change() -> None:
    old = ll.ps.config(("20010814", ll.ps.B3, "per_pass"))
    new = ll.config("20010814", 5, "per_pass")
    replay = new["environment"]["replay"]
    assert replay["radiation_tolerance_pfu"] == [20.0, 20.0, 10.0, 40.0]
    replay["radiation_tolerance_pfu"] = old["environment"]["replay"]["radiation_tolerance_pfu"]
    assert {**new, "scenario_id": ""} == {**old, "scenario_id": ""}


def _row(storm: str, d: int, arm: str, best: int, static: int, left: float) -> dict[str, Any]:
    return {"storm": storm, "divisor": d, "arm": arm, "quiet_best": 100, "quiet_static": 100,
            "best": best, "static": static, "ceiling": 99,
            **{k: json.dumps({"sc00": 3600.0}) for k in ("protected_s", "hazard_s")},
            "unprotected_hazard_s": json.dumps({"sc00": left})}  # fmt: skip


@pytest.mark.parametrize(("left", "met"), [(0.0, True), (10.0, False)])
def test_one_spacecraft_with_more_hazard_fails_the_mark(left: float, met: bool) -> None:
    rows = []
    for d in ll.DIVISORS:
        for k, s in enumerate(("a", "b", "c")):
            rows.append(_row(s, d, "baseline", 80 + k, 70, 0.0))
            rows.append(_row(s, d, "per_pass", 90 + k, 85, left if s == "b" else 0.0))
    res = ll.summarize(rows)["5"]
    assert res["per_pass_gain"]["mean"] == pytest.approx(0.1)
    assert (res["P"], res["S"]) == (met, True)
    assert res["more_unprotected"] == ([] if met else ["b sc00"])


def _table(name: str) -> list[dict[str, Any]]:
    with (Path(__file__).resolve().parents[2] / "docs" / "results" / name).open(newline="") as f:
        return list(csv.DictReader(f))


def test_the_recorded_runs_meet_every_mark() -> None:
    replay = _table("lower_limits.csv")
    assert ll.problems([{**r, "divisor": int(r["divisor"]), **{
        k: int(r[k]) for k in ("quiet_best", "quiet_static", "best", "static")}}
        for r in replay]) == []  # fmt: skip
    res = ll.summarize(replay)
    assert all(res[str(d)][mark] for d in ll.DIVISORS for mark in ("P", "S"))
    main = res[str(ll.MAIN)]
    assert (main["kept"]["baseline"], main["kept"]["per_pass"]) == (0.6833, 0.8167)
    at = {(r["storm"], r["arm"]): r for r in replay if int(r["divisor"]) == ll.MAIN}
    runs, gaps = _table("lower_limits_full.csv"), []
    assert len(runs) == 10
    for r in runs:
        known = at[r["storm"], r["arm"]]
        gap = int(known["best"]) - int(r["utility_dup_charged"])
        gaps.append(gap / int(known["quiet_best"]))
        assert int(r["payload_steps_in_protected_modes"]) == int(r["n_duplicates"]) == 0
        for k in ("protected_s", "hazard_s", "unprotected_hazard_s"):
            assert json.loads(r[k]) == json.loads(known[k])
    assert min(gaps) == 0
    assert max(gaps) == pytest.approx(0.0053, abs=5e-5)  # mark C: at most 0.02
