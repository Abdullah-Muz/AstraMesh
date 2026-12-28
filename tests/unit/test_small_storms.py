"""The storms below 100 pfu (DL-207): selection rule, configuration, check and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import make_small_storms as mk  # type: ignore[import-not-found,unused-ignore]
import small_storms as st  # type: ignore[import-not-found,unused-ignore]

DAY = 288  # records


def test_the_rule_keeps_only_new_storms_below_100_pfu() -> None:
    t0 = mk.rule.ns("2001-01-01")
    t = t0 + mk.STEP_NS * np.arange(80 * DAY, dtype=np.int64)
    flux = np.ones(len(t))
    flux[5 * DAY : 6 * DAY] = 30.0  # small, new
    flux[9 * DAY] = 12.0  # within the window that it opened
    flux[21 * DAY : 22 * DAY] = 50.0  # within a recorded window (days 20 to 28)
    flux[40 * DAY] = 15.0  # its window also holds a large one
    flux[44 * DAY] = 200.0
    flux[60 * DAY + 5] = 10.0
    keep, left, ours = mk.pick(t, flux, [t0 + 20 * mk.DAY_NS])
    assert [w["window_start_utc"][:10] for w in keep] == ["2001-01-04", "2001-02-28"]
    assert [w["peak_pfu"] for w in keep] == [30.0, 10.0]
    assert ours == 1
    assert left[0]["reason"].startswith("a record of at least 100 pfu")


def test_the_selection_is_new_and_small() -> None:
    small = st.ps.storms(st.ps.SMALL)
    listed = json.loads((mk.OUT / "events.json").read_text())["events"]
    assert len(small) == len(listed) == 62
    assert not set(small) & set(st.yc.facts())
    assert all(10 <= s["peak_pfu"] < 100 for s in small.values())
    assert len(st.full_jobs()) == 12


def test_only_the_storm_changes() -> None:
    name = next(iter(st.ps.storms(st.ps.SMALL)))
    old, new = (st.rt.config(s, "per_pass") for s in ("20010814", name))
    a, b = (r["environment"]["replay"] for r in (old, new))
    assert {k: v for k, v in a.items() if not k.startswith("series")} == {
        k: v for k, v in b.items() if not k.startswith("series")}  # fmt: skip
    assert a["series_file"] != b["series_file"]
    assert old["supervisor"] == new["supervisor"]


def _rows(gain: int, left: float = 0.0) -> list[dict[str, Any]]:
    return [{"storm": s, "warmup_s": 60 * m, "arm": a, "quiet_best": 1000,
             "best": 900 + k + (gain + k) * (a == "per_pass"),
             "protected_s": json.dumps({"sc00": 3600.0}), "hazard_s": json.dumps({"sc00": 0.0}),
             "unprotected_hazard_s": json.dumps({"sc00": left * (a == "per_pass")})}
            for k, s in enumerate(sorted(st.ps.storms(st.ps.SMALL))) for m in st.WARMUPS_MIN
            for a in st.ll.ARMS]  # fmt: skip


def test_the_marks_and_the_yearly_sum() -> None:
    res = st.summarize(_rows(10))
    assert res["marks"] == {"H": True, "G": True}
    assert not st.summarize(_rows(-200))["marks"]["G"]
    assert not st.summarize(_rows(10, left=5.0))["marks"]["H"]
    year = res["yearly"]["0|baseline"]
    assert abs(sum(year["by_year"].values()) - year["total"]) < 0.2
    assert 0 < year["small_share"] < 1


def test_the_check_reports_a_difference() -> None:
    known = next(r for r in st.rt._table("restart_times.csv") if r["divisor"] == "5")
    assert st.problems([known]) == []
    assert len(st.problems([{**known, "best": "-1"}])) == 1


def test_the_recorded_runs_meet_the_marks() -> None:
    replay = st.rt._table("small_storms.csv")
    res = st.summarize(replay)
    assert res["marks"] == {"H": True, "G": True}
    assert not any(w["useful"] for w in res["small"].values())
    year = [
        res["yearly"][k]["median_active_year"] for k in ("0|baseline", "0|per_pass", "15|per_pass")
    ]
    assert year == [11.86, 6.99, 9.48]
    assert 0.09 < res["yearly"]["0|baseline"]["small_share"] < 0.11
    at = {(r["storm"], r["arm"]): r for r in replay if int(r["warmup_s"]) == 60 * st.rt.FULL_MIN}
    runs, gaps = st.rt._table("small_storms_full.csv"), []
    assert [(r["storm"], r["arm"]) for r in runs] == sorted(st.full_jobs())
    for r in runs:
        known = at[r["storm"], r["arm"]]
        gaps.append((int(known["best"]) - int(r["utility_dup_charged"])) / int(known["quiet_best"]))
        assert int(r["n_duplicates"]) == 0
        for k in st.rt.SECONDS:
            assert json.loads(r[k]) == json.loads(known[k])
    assert gaps.count(0) == 11
    assert 0 < max(gaps) < 0.003  # mark C: at most 0.02
