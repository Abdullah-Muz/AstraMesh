"""The gain on recent storms (DL-246, part A): which are new, what is refused, and the marks."""

from __future__ import annotations

import copy
import json
import statistics
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import recent_gain as rg  # type: ignore[import-not-found,unused-ignore]


def test_thirteen_of_the_fourteen_are_the_storms_of_the_first_test() -> None:
    facts = rg.facts()
    assert len(facts) == 14
    known = {s for s, _ in rg.first_test()}
    assert set(facts) - known == {rg.NEW}
    assert known <= set(facts)


def test_configurations_are_those_of_the_first_test() -> None:
    with rg.with_recent():
        for storm in rg.facts():
            if storm == rg.NEW:
                continue
            for arm in ("quiet", "baseline", "per_pass"):
                mine = rg.ps.config((storm, rg.ps.B3, arm))
                theirs = rg.pp.config((rg.NAMES.get(storm, storm), rg.ps.B3, arm))
                assert mine.pop("scenario_id") != theirs.pop("scenario_id")
                assert mine == theirs
    assert rg.NEW not in rg.ps.storms(rg.ps.SMALL)  # the lookup is put back


def test_recent_storms_are_refused_without_the_flag() -> None:
    for storm in rg.rs.storms():
        with pytest.raises(PermissionError):
            rg.one((storm, False))


def test_full_jobs_and_their_configurations() -> None:
    jobs = rg.full_jobs()
    assert len(jobs) == len(set(jobs)) == 3 + 4 * 4
    with rg.with_recent():
        low = rg.config((jobs[-1][0], 5, 15, "per_pass"))
        plain = rg.config((rg.NEW, 1, 0, "per_pass"))
    assert low["environment"]["replay"]["radiation_tolerance_pfu"] == [20.0, 20.0, 10.0, 40.0]
    assert low["supervisor"]["payload_warmup_s"] == 900.0
    assert low["supervisor"]["per_pass"] == plain["supervisor"]["per_pass"] == {}
    assert "payload_warmup_s" not in plain["supervisor"]


def _case(mean: float, lo: float, more: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"gain": {"mean": mean, "ci_lo": lo}, "more_unprotected": list(more)}


def test_each_mark_can_fail() -> None:
    old = {"5|0": _case(0.133, 0.1), "5|15": _case(0.069, 0.05), "1|15": _case(0.03, 0.02)}
    good = {"5|0": _case(0.08, 0.03), "5|15": _case(0.04, 0.01), "1|15": _case(0.01, 0.001)}
    assert rg.marks(good, old) == {"G": True, "Z": True, "W": True}
    for key, case, broken in (
        ("5|15", _case(0.04, -0.001), "G"),
        ("5|0", _case(0.08, 0.03, ("x sc00",)), "G"),
        ("5|0", _case(0.066, 0.03), "Z"),
        ("1|15", _case(0.01, -0.001), "W"),
    ):
        new = copy.deepcopy(good)
        new[key] = case
        assert [k for k, ok in rg.marks(new, old).items() if not ok] == [broken]


def test_the_older_storms_give_the_recorded_gains() -> None:
    past = [r for r in rg.rt._table("restart_times.csv") if r["warmup_s"] in ("0", "900")]
    got = {k: round(v["gain"]["mean"], 3) for k, v in rg.by_case(past).items()}
    assert got == {"1|0": 0.062, "1|15": 0.032, "5|0": 0.133, "5|15": 0.069}


def test_full_simulations_are_held_against_the_best() -> None:
    key = {"storm": rg.NEW, "divisor": 1, "warmup_s": 0}
    rows = [{**key, "arm": a, "best": 90, "quiet_best": 100} for a in rg.ll.ARMS]
    full = [{**key, "arm": a, "utility": u, "utility_dup_charged": u,
             "payload_steps_in_protected_modes": 0}
            for a, u in (("quiet", 100), ("baseline", 89), ("per_pass", 88))]  # fmt: skip
    res = rg.summarize_full(full, rows)
    assert res["C"] is True
    assert res["simulated_original_limits"]["n"] == 14
    full[2]["utility_dup_charged"] = 87
    assert rg.summarize_full(full, rows)["C"] is False


def _number(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [{k: int(v) if k in ("divisor", "warmup_s") else v for k, v in r.items()} for r in rows]


def test_the_recorded_replay_decides_the_marks() -> None:
    rows = _number(rg.rt._table("recent_gain.csv"))
    assert len(rows) == 14 * 2 * 2 * 2
    assert {r["storm"] for r in rows} == set(rg.facts())
    assert rg.problems(rows) == []  # the thirteen known storms as in the first test
    res = rg.summarize(rows)
    assert res["marks"] == {"G": True, "Z": True, "W": True}
    gain = {k: round(v["gain"]["mean"], 3) for k, v in res["recent"].items()}
    assert gain == {"1|0": 0.031, "1|15": 0.016, "5|0": 0.093, "5|15": 0.048}
    assert not any(v["storms_worse"] or v["more_unprotected"] for v in res["recent"].values())
    assert sum(x == 0 for x in res["recent"]["1|0"]["by_storm"].values()) == 4
    meta = json.loads((rg.rt.RESULTS / "recent_gain_meta.json").read_text())
    assert (meta["marks"], meta["recent"]) == (res["marks"], res["recent"])


def test_the_recorded_simulations_decide_mark_c() -> None:
    full = _number(rg.rt._table("recent_gain_full.csv"))
    done = {(r["storm"], r["divisor"], r["warmup_s"] // 60, r["arm"]) for r in full}
    assert done == set(rg.full_jobs())
    res = rg.summarize_full(full, _number(rg.rt._table("recent_gain.csv")))
    assert res["C"] is True
    meta = json.loads((rg.rt.RESULTS / "recent_gain_full_meta.json").read_text())
    assert meta["below_best"] == res["below_best"]


def test_the_gain_follows_the_duration_of_a_storm() -> None:
    res = rg.by_case(_number(rg.rt._table("recent_gain.csv")))["5|0"]["by_storm"]
    hours, peak = [], []
    for s in res:
        ser = json.loads((rg.ps.ROOT / rg.facts()[s]["series_file"]).read_text())
        flux = [x for x in ser["truth_flux_pfu"] if x is not None]
        hours.append(sum(x >= 20 for x in flux) * ser["step_s"] / 3600)
        peak.append(max(flux))
    assert round(statistics.correlation(list(res.values()), hours), 2) == 0.97
    assert statistics.correlation(list(res.values()), peak) < 0.2
    assert round(statistics.fmean(hours)) == 49
