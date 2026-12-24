"""The DL-162 batch (``b4_provisional.py``): its scope, that each run differs from B4 only in
the option, the check against recorded runs, and the rules G1 - G9 on synthetic rows,
including that a value that was not measured is never read as 0 or as held."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from astramesh.core.config import ConfigError, parse_scenario

ROOT = Path(__file__).resolve().parents[2]
Row = dict[str, Any]


def _load() -> ModuleType:
    path = ROOT / "scripts/experiments/b4_provisional.py"
    spec = importlib.util.spec_from_file_location("b4_provisional", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


M = _load()


# -- scope -------------------------------------------------------------------------------------
def test_scope_and_pairing() -> None:
    jobs = M.jobs()
    assert len(jobs) == len(set(jobs)) == 432
    n = Counter((g if g in ("may2024", "fault") else "dev", v) for g, _, _, v, _ in jobs)
    assert n == {("dev", "b4"): 58, ("dev", "b4_provisional"): 58,
                 ("may2024", "b4"): 36, ("may2024", "b4_provisional"): 36,
                 ("may2024", "b0"): 33, ("may2024", "b4_resync"): 11,
                 ("fault", "b4"): 100, ("fault", "b4_provisional"): 100}  # fmt: skip
    new = {(g, s, a, seed) for g, s, a, v, seed in jobs if v == "b4_provisional"}
    assert new == {(g, s, a, seed) for g, s, a, v, seed in jobs if v == "b4"}
    assert not [j for j in jobs if j[1] == "S06"]


def test_every_configuration_of_the_batch_is_valid() -> None:
    for j in M.jobs():
        parse_scenario(M.config(j))
    # why the runs without hysteresis are left out
    with pytest.raises(ConfigError, match="recovery_min_dwell_s"):
        parse_scenario(M.config(("heldout", "20241007", "no_hysteresis", "b4_provisional", 1)))


@pytest.mark.parametrize("key", [
    ("heldout", "20241007", "no_lookahead", 1), ("spread", "2000km", "baseline", 1),
    ("may2024", "may2024", "P-B", 3), ("fault", "S10", "24h", 7),
])  # fmt: skip
def test_the_variants_differ_only_in_their_option(key: tuple[str, str, str, int]) -> None:
    b4, new, resync = (M.config((*key[:3], v, key[3]))
                       for v in ("b4", "b4_provisional", "b4_resync"))  # fmt: skip
    assert b4["operations"]["algorithm"] == "rule_b4"
    assert new["agents"].pop("provisional_hand_on") is True
    assert resync["agents"].pop("ownership_sync") == M.SYNC
    assert new == b4 == resync


def test_the_b4_and_b0_runs_repeat_recorded_configurations() -> None:
    known = M.recorded()
    missing = Counter(j[3] for j in M.jobs() if j[3] != "b4_provisional" and j[4] == 1
                      and parse_scenario(M.config(j)).config_hash() not in known)  # fmt: skip
    # The DL-159 rerun recorded B0 and the re-sync for P-A, P-B and P-C only
    # (storm_replay_reference.csv): the other 8 storm variants have no recorded reference.
    assert missing == {"b0": 8, "b4_resync": 8}


# -- the check against recorded runs -------------------------------------------------------------
def test_a_difference_from_a_recorded_run_is_found() -> None:
    with (ROOT / "docs/results/resync_runs.csv").open(newline="") as f:
        rec = next(r for r in csv.DictReader(f) if r["variant"] == "b4_resync")
    row: Row = {k: rec[k] for k in ("group", "storm", "arm", "variant", "config_hash")}
    row["seed"] = int(rec["seed"])
    row |= {k: int(rec[k]) for k in ("utility", "n_completed", "n_duplicates", "bytes_sent")}
    assert M.compare_recorded([row]) == ([], [])
    bad, none = M.compare_recorded([row | {"n_duplicates": row["n_duplicates"] + 1},
                                    row | {"config_hash": "0"},
                                    row | {"variant": "b4_provisional", "utility": 0}])  # fmt: skip
    assert len(bad) == 1
    assert "n_duplicates" in bad[0]
    assert len(none) == 1


def test_a_b4_run_without_a_recorded_one_stops_the_batch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    row: Row = {"group": "g", "storm": "s", "arm": "a", "variant": "b4", "seed": 1,
                "config_hash": "0"}  # fmt: skip
    bad, none = M.compare_recorded([row])
    assert bad == ["g/s/a/b4/1: no recorded run with this configuration"]
    assert none == ["g/s/a/b4/1"]
    assert M.compare_recorded([row | {"variant": "b0"}])[0] == []
    # before any run, and for every seed: all 194 B4 jobs have a recorded run
    assert M.b4_without_record(M.jobs()) == []
    results = tmp_path / "results"
    (results / "rerun_current").mkdir(parents=True)
    (results / "rerun_current/rerun_current_meta.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path / "out")])
    monkeypatch.setattr(M, "run_jobs", lambda *_: pytest.fail("a run was started"))
    monkeypatch.setattr(M, "provenance", lambda *_: {"commit": "x"})
    monkeypatch.setattr(M, "RESULTS", results)
    monkeypatch.setattr(M, "recorded", lambda *_: {})
    with pytest.raises(SystemExit, match="without a recorded one"):
        M.main()


def test_the_reference_runs_of_the_rerun_are_used_once_they_exist(tmp_path: Path) -> None:
    for f in (ROOT / "docs/results").glob("*.csv"):
        (tmp_path / f.name).symlink_to(f)
    (tmp_path / "rerun_current").mkdir()
    (tmp_path / "rerun_current/storm_replay_reference.csv").write_text(
        "variant,planner,seed,utility,n_completed,config_hash\nP-B,static_b0,1,980,295,abc\n"
    )
    assert M.recorded(tmp_path)["abc"] == [
        ("storm_replay_reference.csv", {"utility": "980", "n_completed": "295"})]  # fmt: skip


def test_a_recorded_run_needs_a_clean_tree_and_the_rerun(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path / "out")])
    monkeypatch.setattr(M, "run_jobs", lambda *_: pytest.fail("a run was started"))
    monkeypatch.setattr(M, "provenance", lambda *_: None)
    with pytest.raises(SystemExit, match="not clean"):
        M.main()
    monkeypatch.setattr(M, "provenance", lambda *_: {"commit": "x"})
    monkeypatch.setattr(M, "RESULTS", tmp_path / "results")
    with pytest.raises(SystemExit, match="DL-159 rerun"):
        M.main()
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path / "results/sub")])
    with pytest.raises(SystemExit, match="must not be under"):
        M.main()


# -- pairs and expectations ------------------------------------------------------------------------
def _rows(change: dict[tuple[str, str, str, str, int], Row] | None = None) -> list[Row]:
    """All runs of the design with outcomes under which every expectation holds."""
    out = []
    for g, s, a, v, seed in M.jobs():
        new, inert = v == "b4_provisional", a.lower() == "quiet" or s in M.INERT_FAULTS
        inert = inert or s == "5000km"
        one_split = v == "b4" and a == "P-B"
        row = {"group": g, "storm": s, "arm": a, "variant": v, "seed": seed, "config_hash": "h",
               "utility": 372 if one_split else 980, "n_completed": 3, "n_duplicates": 1,
               "bytes_sent": 100_500 if v == "b4_resync" else 100_050 if new else 100_000,
               "messages_sent": 50, "exits": 0 if inert else 4, "tasks_shared": 9,
               "tasks_returned": 2 if new else None, "protected_payload_steps": 0,
               "protection_digest": "p", "outputs_sha256": "o" if inert or not new else "n",
               "completed": ["T1", "T2", "T3"],
               "not_done_available": ["T1", "T9"] if one_split else [],
               "split": None if v == "b0" else ["T1"] if one_split else [],
               "wall_s": 1.0}  # fmt: skip
        out.append(row | (change or {}).get((g, s, a, v, seed), {}))
    return out


def _judged(rows: list[Row]) -> dict[str, Row]:
    exp: dict[str, Row] = M.expectations(M.pairs(rows))
    return {k.split("_")[0]: v for k, v in exp.items() if k.startswith("G")}


def test_everything_holds_on_the_good_rows() -> None:
    got = _judged(_rows())
    assert {k: v["verdict"] for k, v in got.items()} == {f"G{i}": "held" for i in range(1, 10)}
    assert all(v["n_not_measured"] == 0 for v in got.values())
    assert {k: v["n_measured"] for k, v in got.items()} == {
        "G1": 33, "G2": 78, "G3": 76, "G4": 194, "G5": 77, "G6": 90, "G7": 194, "G8": 40,
        "G9": 11}  # fmt: skip
    # T9 is not lost: the QUIET run did not complete it either
    assert (got["G6"]["b4_lost_available"], got["G6"]["new_lost_available"]) == (3, 0)


@pytest.mark.parametrize(("job", "change", "fails"), [
    (("may2024", "may2024", "P-B", "b4_provisional", 2), {"utility": 979}, {"G1"}),
    (("heldout", "20241007", "no_lookahead", "b4_provisional", 1), {"utility": 979}, {"G2"}),
    (("heldout", "20241007", "no_lookahead", "b4_provisional", 1), {"n_duplicates": 2}, {"G3"}),
    (("spread", "2000km", "baseline", "b4_provisional", 1), {"n_duplicates": 2}, set()),
    (("fault", "S09", "24h", "b4_provisional", 4), {"protection_digest": "q"}, {"G4"}),
    (("fault", "S10", "24h", "b4", 4), {"protected_payload_steps": 1}, {"G4"}),
    (("may2024", "may2024", "P-A", "b0", 2), {"protected_payload_steps": 1}, {"G4"}),
    (("may2024", "may2024", "P-A", "b4_resync", 1), {"protected_payload_steps": 1}, {"G4"}),
    (("fault", "S04", "24h", "b4_provisional", 4), {"outputs_sha256": "x"}, {"G5"}),
    (("may2024", "may2024", "P-B", "b4_provisional", 3),
     {"not_done_available": ["T1"], "split": ["T1"]}, {"G6"}),
    (("fault", "S07", "24h", "b4_provisional", 4), {"messages_sent": 51}, {"G7"}),
    (("fault", "S07", "24h", "b4_provisional", 4), {"bytes_sent": 100_501}, {"G7"}),
    (("fault", "S08", "24h", "b4_provisional", 9), {"n_duplicates": 2}, {"G8"}),
    (("may2024", "may2024", "P-A", "b4_resync", 1), {"bytes_sent": 100_050}, {"G9"}),
])  # fmt: skip
def test_each_expectation_can_fail(job: Any, change: Row, fails: set[str]) -> None:
    got = _judged(_rows({job: change}))
    assert {k for k, v in got.items() if v["verdict"] == "not held"} == fails
    for k in fails:
        assert len(got[k]["failures"]) == 1


def test_g6_also_needs_fewer_lost_tasks() -> None:
    jobs = [("may2024", "may2024", "P-B", "b4_provisional", s) for s in (1, 2, 3)]
    got = _judged(_rows({j: {"not_done_available": ["T1"]} for j in jobs}))["G6"]
    assert got["verdict"] == "not held"
    assert got["failures"] == ["total lost while available"]


def test_what_was_not_run_is_not_measured_and_never_held() -> None:
    rows = _rows()
    no_b0 = _judged([r for r in rows if r["variant"] != "b0"])["G1"]
    assert (no_b0["verdict"], no_b0["n_measured"], no_b0["n_not_measured"]) == (
        "not measured", 0, 33)  # fmt: skip
    no_quiet = [r for r in rows if not (r["group"] == "may2024" and r["arm"] == "QUIET")]
    got = _judged(no_quiet)["G6"]
    assert (got["verdict"], got["n_not_measured"]) == ("not measured", 36)
    pair = next(p for p in M.pairs(no_quiet) if p["group"] == "may2024")
    assert pair["b4_lost_available"] is None
    assert pair["b4_lost_available_split"] is None
    only = _judged([r for r in rows if r["group"] == "fault"])
    assert only["G8"]["verdict"] == "held"
    assert only["G2"]["verdict"] == only["G4"]["verdict"] == "not measured"
    assert only["G6"]["b4_lost_available"] is None
    # a failure counts even when other pairs are missing
    bad = _rows({("fault", "S09", "24h", "b4_provisional", 4): {"protection_digest": "q"}})
    assert _judged([r for r in bad if r["group"] == "fault"])["G4"]["verdict"] == "not held"


def test_a_missing_value_is_an_empty_cell(tmp_path: Path) -> None:
    prs = M.pairs([r for r in _rows() if r["variant"] in ("b4", "b4_provisional")])
    M._write(tmp_path / "pairs.csv", prs)
    with (tmp_path / "pairs.csv").open(newline="") as f:
        got = list(csv.DictReader(f))
    assert {r["b0_utility"] for r in got} == {""}
    assert {r["b4_lost_available"] for r in got if r["group"] == "fault"} == {""}


# -- a real run --------------------------------------------------------------------------------
def test_run_one_on_a_short_run(monkeypatch: pytest.MonkeyPatch) -> None:
    full = M.config

    def short(job: Any) -> Row:
        raw: Row = full(job)
        raw["time"]["duration_s"] = 7 * 3600
        raw["environment"] = {"background_exposure_ratio": 0.1, "forecasts": [
            {"forecast_id": "HZ", "spacecraft": ["sc00", "sc01", "sc02", "sc03"],
             "start_s": 3610, "end_s": 7200, "exposure_ratio": 1.2}]}  # fmt: skip
        return raw

    monkeypatch.setattr(M, "config", short)
    b4, new, b0 = (M.run_one(("fault", "S00", "24h", v, 1))
                   for v in ("b4", "b4_provisional", "b0"))  # fmt: skip
    json.dumps([b4, new, b0])
    assert b4["exits"] == new["exits"] == b0["exits"] == 4
    assert b4["tasks_returned"] is None
    assert new["tasks_returned"] > 0
    assert b0["split"] is None
    assert new["utility"] == b0["utility"] > b4["utility"]
    assert b4["outputs_sha256"] != new["outputs_sha256"]
    assert b4["protection_digest"] == new["protection_digest"]
