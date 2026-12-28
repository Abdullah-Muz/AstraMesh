"""The wider zone over the South Atlantic (DL-211): shape, test files and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import wider_zone as wz  # type: ignore[import-not-found,unused-ignore]


def test_the_zone_needs_a_weak_field_and_an_inner_shell() -> None:
    foot = (np.array([1.0, 3.3]), np.array([22_000.0, 30_000.0]))
    b, ell = np.array([20_000.0, 30_000.0, 20_000.0, 9e9]), np.array([2.0, 2.0, 3.1, 99.0])
    assert wz.trapped(b, ell, foot).tolist() == [True, False, False, False]
    assert wz.trapped(b, ell, foot, 3.2, 0.2).tolist() == [True, True, True, False]


def test_the_weakest_foot_lies_below_the_belt() -> None:
    field = wz.Field.load(wz.mk.IGRF, 2004.0)
    ell, b = wz.weakest_at_foot(field)
    assert len(ell) == 23
    assert 21_000 < b.min() < b.max() < 31_000


def test_no_test_file_was_read_before() -> None:
    files = wz.test_files()
    old = {p["file"].rsplit("/", 1)[1] for q in wz.USED for p in wz.pins(q)}
    assert not old & {f for fs in files.values() for f in fs}
    assert set(files) <= set(wz.ps.storms(wz.ps.SMALL))
    assert not set(files) & set(wz.st.pinned_files())


def _rows(left: float, base: float = 6000.0, added: float = 6000.0, more: float = 0.0
          ) -> list[dict[str, Any]]:  # fmt: skip
    out = []
    for s in ("a", "b"):
        for lim in wz.LIMITS:
            r = {"storm": s, "limit_pfu": lim, "danger_s": 360_000.0,
                 "danger_no_electrons_s": 360_000.0, "allowed_no_electrons_s": 0.0}  # fmt: skip
            out.append({**r, "zone": "map", "allowed_s": base})
            out.append({**r, "zone": "wider", "allowed_s": left, "conventional_s": 100.0,
                        "per_pass_map_s": 100.0 + added, "per_pass_always_s": 100.0,
                        "per_pass_alarm_s": 100.0 + more})  # fmt: skip
    return out


def test_the_safety_marks_can_fail_or_stay_open() -> None:
    assert wz.safety(_rows(0.0))["marks"] == {"S": "met", "D": "met"}
    assert wz.safety(_rows(700.0))["marks"]["S"] == "failed"  # more than a tenth
    assert wz.safety(_rows(4000.0, base=90_000.0))["marks"]["S"] == "failed"  # more than 1 %
    assert wz.safety(_rows(0.0, base=100.0))["marks"]["S"] == "undecided"
    assert wz.safety(_rows(0.0, added=100.0))["marks"]["D"] == "undecided"
    assert wz.safety(_rows(0.0, more=700.0))["marks"]["D"] == "failed"


def test_the_alarm_zone_is_compared_with_the_map_baseline() -> None:
    kept = {("map", "quiet"): 950, ("map", "baseline"): 600, ("map", "per_pass"): 700,
            ("always", "quiet"): 900, ("always", "baseline"): 560, ("always", "per_pass"): 555,
            ("alarm", "per_pass"): 660}  # fmt: skip
    rows = [{"storm": f"s{k}", "zone": z, "warmup_s": 60 * m, "arm": a, "quiet_best": 1000,
             "best": v + (k if a == "per_pass" else 0)}
            for k in range(3) for m in wz.WARMUPS for (z, a), v in kept.items()]  # fmt: skip
    res = wz.gains(rows)
    assert res["marks"] == {"G": "failed", "H": "met"}
    assert res["science"]["alarm|0"]["gain"]["mean"] == 0.061


def test_the_recorded_runs_decide_the_marks() -> None:
    meta = json.loads((wz.ps.ROOT / "docs/results/wider_zone_meta.json").read_text())
    sat = wz.rt._table("wider_zone_polar.csv")
    tested, science = (wz.safety([r for r in sat if r["set"] == "test"]),
                       wz.gains(wz.rt._table("wider_zone.csv")))  # fmt: skip
    marks = tested.pop("marks") | science.pop("marks")
    assert marks == meta["marks"] == dict.fromkeys("SDGH", "met")
    assert not meta["git_dirty"]
    assert json.loads(json.dumps(tested)) == meta["test_storms"]
    assert json.loads(json.dumps(science["science"])) == meta["science"]
    assert [v["added_s"]["alarm"] for v in tested["D"].values()] == [0.0, 0.0, 0.0]


def test_the_recorded_choice_is_the_smallest_that_leaves_nothing() -> None:
    rows: list[dict[str, Any]] = [
        {**r, "allowed_s": float(r["allowed_s"]), "open_s": float(r["open_s"]),
         "limit_pfu": float(r["limit_pfu"])}
        for r in wz.rt._table("wider_zone_candidates.csv")]  # fmt: skip
    zones = {k: v["development_storms"] for k, v in wz.chosen(rows).items() if k != "map"}
    clean = {k: sum(v["open_s"].values()) for k, v in zones.items()
             if not any(v["allowed_s"].values())}  # fmt: skip
    assert max(clean, key=lambda k: clean[k]) == f"{wz.OUTER}|{wz.MARGIN}"
