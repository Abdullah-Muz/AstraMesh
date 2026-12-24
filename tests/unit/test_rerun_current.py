"""The rerun at the current code (DL-159): its scope, the studies' summaries from recorded and
new rows, its gates, and the reproduction checks that read the current values. No simulation
is run here."""

from __future__ import annotations

import csv
import functools
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs" / "results"


def _mod(name: str) -> ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/experiments/{name}.py")
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


m = _mod("rerun_current")
cr = _mod("current_results")
B3, B4 = "cbba_b3_timeout", "rule_b4"


@pytest.fixture(autouse=True)
def _recorded_files_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests start from the recorded files, also once a rerun is recorded."""
    monkeypatch.setattr(cr, "FOLDER", "no_rerun")


@pytest.fixture(scope="module")
def units(tmp_path_factory: pytest.TempPathFactory) -> list[Any]:
    out: list[Any] = m.units(tmp_path_factory.mktemp("latency"))
    return out


def _json(name: str) -> dict[str, Any]:
    out: dict[str, Any] = json.loads((RESULTS / name).read_text())
    return out


# ---- scope ----------------------------------------------------------------------------------
def test_dlx6_changes_the_runs_it_counts() -> None:
    """DL-158 counts 315 recorded runs. The 84 of b4_status_runs.csv were recorded later, and
    two runs of storm_diagnostics.json are not in its count."""
    n = Counter(e.study for e in m.entries() if e.role == "DL-158")
    assert (n.pop("b4_status"), n.pop("storm_diagnostics")) == (84, 2)
    assert sum(n.values()) == 315
    assert n == {
        "multi_storm": 36, "protection": 18, "ablation": 57, "heldout": 48, "handover": 30,
        "resync": 42, "negative": 25, "spread": 12, "storm_replay": 20, "protection_tuning": 21,
        "recorded_diagnostics": 6,
    }  # fmt: skip


def test_every_rerun_row_has_the_recorded_configuration(units: list[Any]) -> None:
    """Also: no recorded run that shares a changed configuration is left out of the rerun."""
    recorded = {f: {cr.key(f, r): r["config_hash"] for r in cr.read(RESULTS / f)}
                for f in cr.KEYS if f != "per_spacecraft_risk.csv"}  # fmt: skip
    here = set()
    for u in units:
        for e in u.entries:
            file = m.STUDIES[e.study].file
            if file is not None:
                key = tuple(map(str, e.job))
                assert recorded[file][key] == u.config_hash
                here.add((file, key))
    changing = {u.config_hash for u in units if not u.unchanged}
    left = {(f, k) for f, rows in recorded.items() for k, h in rows.items() if h in changing}
    assert left <= here


def test_all_b4_storm_replays_are_rerun() -> None:
    """DL-155: 11 variants of 10 seeds; P-C counts under DL-158."""
    jobs = [(e.role, e.job) for e in m.entries() if e.study == "storm_replay"]
    n = Counter((role, j[0] == "P-C") for role, j in jobs if j[1] == B4 and j[0] != "QUIET")
    assert n == {("DL-155", False): 100, ("DL-158", True): 10}


def test_no_quiet_run_is_predicted_to_change() -> None:
    for e in m.entries():
        if "quiet" in e.job or "QUIET" in e.job:
            assert e.role in m.UNCHANGED, e


def test_unchanged_runs_come_first_in_each_stage(units: list[Any]) -> None:
    order = [(u.stage, not u.unchanged) for u in units]
    assert order == sorted(order)
    assert {u.stage for u in units if u.unchanged} == {1, 2}
    assert all((u.stage == 2) == (u.planner == B3) for u in units)


# ---- the studies' own summaries, from the recorded rows -------------------------------------
@pytest.mark.parametrize("study", list(m.SUMMARIES))
def test_recorded_rows_give_the_recorded_summary_byte_for_byte(study: str, tmp_path: Path) -> None:
    rows = m.typed(cr.read(RESULTS / m.STUDIES[study].file))
    tables, _ = m.SUMMARIES[study](rows)
    for name, table in tables.items():
        m._write(tmp_path / name, table)
        assert (tmp_path / name).read_bytes() == (RESULTS / name).read_bytes(), name


def test_recorded_rows_give_the_recorded_verdicts() -> None:
    def verdicts(study: str) -> dict[str, Any]:
        out: dict[str, Any] = m.SUMMARIES[study](
            m.typed(cr.read(RESULTS / m.STUDIES[study].file)))[1]  # fmt: skip
        return out

    want = _json("heldout_meta.json")["expectations"]
    got = verdicts("heldout")
    assert {k: v for k, v in got.items() if k.startswith("all/")} == {
        f"all/{e}/{x}": y for e, d in want.items() for x, y in d.items() if x != "rule"
    }  # fmt: skip
    chosen = verdicts("protection_tuning")[f"{B4}/chosen"]
    assert _mod("protection_tuning").setting_of(chosen) == _json("protection_tuning_meta.json")[
        "chosen"]  # fmt: skip
    # HANDOVER_COMPARISON.md findings 1 and 2; MULTI_STORM.md finding 1
    assert verdicts("handover") == {f"{B3}/hypothesis": "not rejected",
                                    f"{B4}/hypothesis": "rejected"}  # fmt: skip
    multi = verdicts("multi_storm")
    assert {v for k, v in multi.items() if "/hypothesis/" in k} == {"rejected"}
    assert all(v for k, v in multi.items() if "/hazard_identical/" in k)
    assert set(verdicts("protection").values()) == {"rejected"}


@pytest.mark.parametrize("study", list(m.PAIRS))
def test_recorded_pairs_give_the_recorded_expectations(study: str, tmp_path: Path) -> None:
    _, file, _ = m.PAIRS[study]
    prs = m.merge_pairs(study, [])
    m._write(tmp_path / file, prs)
    assert (tmp_path / file).read_bytes() == (RESULTS / file).read_bytes()
    want = _json(f"{study}_meta.json")["expectations"]
    assert m.PAIRS[study][0].expectations(prs) == want


@pytest.mark.parametrize("study", list(m.PAIRS))
def test_pairs_from_recorded_rows(study: str) -> None:
    """Every column of the pairs except the lost tasks, whose lists were not recorded."""
    _, file, keys = m.PAIRS[study]
    recorded = m.typed(cr.read(RESULTS / m.STUDIES[study].file))
    rows = [{**r, "split": json.loads(r["split"]), "completed": [], "not_done_available": []}
            for r in recorded if r["variant"] != "b3"]  # fmt: skip
    got = {tuple(p[k] for k in keys): p for p in m.new_pairs(study, rows)}
    want = [p for p in m.typed(cr.read(RESULTS / file)) if p["arm"] != "quiet"]
    assert len(got) == len(want) > 0
    for p in want:
        g = got[tuple(p[k] for k in keys)]
        assert list(g) == list(p)
        assert all(g[k] == p[k] for k in p if "lost_available" not in k), p


def test_json_results_keep_every_recorded_entry() -> None:
    recorded = _json("recorded_diagnostics.json")
    assert m.diagnostics({}) == recorded
    neg = _json("negative_results.json")
    n = ("N1", "N2", "N3", "N4", "N5", "N6")
    assert m.merge_negative(neg, {"prevalence": [], **{x: {} for x in n}}) == neg
    row = {**neg["prevalence"][3], "utility": -1}
    part = {"prevalence": [row], **{x: {} for x in n}, "N5": {"20km": {"new": 1}}}
    out = m.merge_negative(neg, part)
    assert [i for i, p in enumerate(out["prevalence"]) if p != neg["prevalence"][i]] == [3]
    assert out["N5"] == {**neg["N5"], "20km": {"new": 1}}
    with pytest.raises(ValueError, match="no recorded entry"):
        m.merge_negative(neg, {**part, "N6": {"other_storm": {}}})


def test_negative_analysis_covers_every_entry_with_a_changed_run() -> None:
    needed = {j for j in m.nr.jobs() if m._negative_needed(j)}
    changed = {j for j in m.nr.jobs() if m._negative_changes(j)}
    # handover and shorter arms appear in the prevalence table only, by themselves
    assert {j for j in changed - needed if j[2] not in ("handover", "shorter")} == set()
    assert {j[1] for j in changed if j[0] == "heldout"} == set(m.NEGATIVE_HELDOUT)
    assert {j[1] for j in changed if j[0] == "latency"} == set(m.NEGATIVE_LATENCY)


# ---- evaluation of new rows -----------------------------------------------------------------
TABLES = {s: m.STUDIES[s].file for s in m.SUMMARIES}


@functools.cache
def _recorded_rows() -> dict[str, dict[tuple[str, ...], dict[str, Any]]]:
    return {s: {cr.key(f, r): r for r in m.typed(cr.read(RESULTS / f))}
            for s, f in TABLES.items()}  # fmt: skip


def _results(units: list[Any], stage: int | None = None, **changes: Any) -> list[dict[str, Any]]:
    """Results of ``run_unit`` made from the recorded rows; ``changes`` maps a study to a
    function that edits a row in place."""
    recorded = _recorded_rows()
    out = []
    for u in units:
        rows = []
        for e in u.entries:
            if e.study in TABLES and stage in (None, u.stage):
                row = dict(recorded[e.study][tuple(map(str, e.job))])
                if e.study in changes and e.role in m.CHANGING:
                    changes[e.study](row)
                rows.append((e, row))
        if rows:
            out.append({"config_hash": u.config_hash, "rows": rows})
    return out


def test_recorded_rows_change_no_verdict_and_no_column(units: list[Any]) -> None:
    results = _results(units)
    out = m.evaluate(results)
    assert not any(out["changes"].values())
    assert set(out["changes"]) == set(TABLES)
    assert {r["changed_columns"] for r in out["side_by_side"]} == {"[]"}
    assert m.check_unchanged(results) == []
    # only the studies whose rows these results leave out still wait
    assert set(out["incomplete"]) == {"per_spacecraft_risk", "resync", "b4_status"}
    for name, rows in out["summaries"].items():
        assert len(rows) == len(cr.read(RESULTS / name))
    assert {r["n_runs"] for r in out["summaries"]["storm_replay_summary.csv"]} == {10}
    held = {k: v["held"] for k, v in out["expectations"].items()}
    assert held["C3_hazard_as_recorded"]
    assert held["C4_unprotected_hazard_does_not_rise"]
    c9 = out["expectations"]["C9_no_ruled_verdict_changes"]
    assert (c9["held"], c9["failures"]) == (None, [])  # open: the pairs are not judged here
    assert {v.split(": ")[0] for v in c9["waiting"]} == set(m.PAIRS)
    assert held["C5_protected_time_rises"] is False  # the recorded rows did not change
    assert held["C8_b4_keeps_366_to_382"] is False


def test_a_changed_verdict_is_reported(units: list[Any]) -> None:
    def better(row: dict[str, Any]) -> None:
        if row["arm"] == "baseline":
            row["utility"] -= 60 + 5 * int(row["storm"] == "jul29_2023")
            row["utility_dup_charged"] = row["utility"]

    out = m.evaluate(_results(units, protection=better))
    # 18 Jul, 29 Jul and 23 Mar gain, 29 Jan does not: the interval still includes 0
    assert out["changes"]["protection"] == []
    summary = {(r["scope"], r["planner"]): r for r in out["summaries"]["protection_summary.csv"]}
    old = {(r["scope"], r["planner"]): r for r in cr.read(RESULTS / "protection_summary.csv")}
    assert summary[("jul29_2023", B4)]["gain_utility"] > float(
        old[("jul29_2023", B4)]["gain_utility"])  # fmt: skip


def _no_extra_hazard(*storms: str) -> Any:
    """The no-forecast arm without unprotected hazard on ``storms`` (it has some on 5 of 6)."""

    def change(row: dict[str, Any]) -> None:
        if row["arm"] == "no_forecast" and row["storm"] in storms:
            row["unprotected_hazard_s"] = json.dumps(dict.fromkeys(
                ("sc00", "sc01", "sc02", "sc03"), 0.0))  # fmt: skip

    return change


def test_c9_is_judged_on_verdicts_and_lists_details_apart(units: list[Any]) -> None:
    e4 = "all/E4_ablations_add_hazard_on_most_storms"
    count = f"{e4}/storms_with_extra_unprotected/no_forecast/"

    def run(*storms: str) -> Any:
        out = m.evaluate(_results(units, heldout=_no_extra_hazard(*storms)))
        found = []
        for kind in ("changes", "changed_details"):
            listed = [c for c in out[kind]["heldout"] if c["verdict"].startswith("all/")]
            found.append({c["verdict"]: (c["recorded"], c["current"]) for c in listed})
        return *found, out["expectations"]["C9_no_ruled_verdict_changes"]

    # 5 storms become 4 of 6: still most storms, so the count changes and the verdict does not
    verdicts, details, c9 = run("20241025")
    assert verdicts == {}
    assert details == {count + B3: (5, 4), count + B4: (5, 4)}
    assert (c9["held"], c9["failures"]) == (None, [])  # open: the pairs are not judged here
    # 3 of 6 is not most storms
    verdicts, details, c9 = run("20241025", "20260117")
    assert verdicts == {f"{e4}/held/no_forecast": (True, False)}
    assert details == {count + B3: (5, 3), count + B4: (5, 3)}
    assert (c9["held"], c9["failures"]) == (False, [f"heldout: {e4}/held/no_forecast"])


def test_every_verdict_entry_is_a_verdict_or_a_known_detail() -> None:
    details = ("/failures", "/n_pairs", "/n_storms", "/groups_that_differ", "_split")
    names = []
    for study in m.SUMMARIES:
        rows = m.typed(cr.read(RESULTS / m.STUDIES[study].file))
        names += list(m._flat(m.SUMMARIES[study](rows)[1]))
    for study in m.PAIRS:
        names += list(m._flat(m.pair_verdicts(study, m.merge_pairs(study, []))))
    names = [n for n in names if n]  # studies without verdicts
    assert len([n for n in names if n.endswith("/held")]) == 4 + 12 + 20
    for n in names:
        known = n.endswith(details) or "/storms_with_extra_unprotected/" in n
        if "F1_fewer" in n:
            known = False
        assert m.is_verdict(n) != known, n


def test_a_planner_that_is_not_rerun_yet_is_left_out(units: list[Any]) -> None:
    out = m.evaluate(_results(units, stage=1))
    assert out["incomplete"]["heldout"] == {"rows_to_rerun": 24, "planners_left_out": [B3]}
    for name in ("heldout_summary.csv", "protection_summary.csv", "storm_replay_summary.csv"):
        assert {r["planner"] for r in out["summaries"][name]} == {B4}
    assert not any(k.startswith("all/") for k in out["verdicts"]["heldout"])
    # the B3 rows known to be out of date are withdrawn, not served as current
    assert len(out["withdrawn"]["heldout_runs.csv"]) == 24
    assert all(k[1] == B3 for k in out["withdrawn"]["heldout_runs.csv"])
    assert out["withdrawn"]["protection_tuning.csv"] == []


def test_expectations_name_the_runs_that_fail(units: list[Any]) -> None:
    def worse(row: dict[str, Any]) -> None:
        if (row["storm"], row["planner"], row["arm"], row["seed"]) == (
            "20260117", B4, "no_forecast", 2):  # fmt: skip
            hazard = json.loads(row["unprotected_hazard_s"])
            row["unprotected_hazard_s"] = json.dumps({**hazard, "sc01": hazard["sc01"] + 10})
            row["utility"] += 1

    out = m.evaluate(_results(units, heldout=worse))["expectations"]
    name = f"heldout/20260117|{B4}|no_forecast|2"
    assert out["C4_unprotected_hazard_does_not_rise"]["failures"] == [name]
    assert out["C7_utility_falls_by_at_most_20"]["failures"] == [name]


def test_a_control_that_differs_stops_the_campaign(units: list[Any]) -> None:
    results = _results(units)
    row = next(r for res in results for e, r in res["rows"]
               if e.role == "control" and e.study == "heldout")  # fmt: skip
    for column, value in (("utility", row["utility"] + 1), ("protected_s", "{}")):
        was, row[column] = row[column], value
        assert len(m.check_unchanged(results)) == 1
        row[column] = was
    assert m.check_unchanged(results) == []


def test_runs_without_a_recorded_row_are_compared_by_configuration(units: list[Any]) -> None:
    u = next(u for u in units for e in u.entries
             if e.study == "negative" and e.job == ("heldout", "20240606", "baseline"))  # fmt: skip
    e = next(e for e in u.entries if e.study == "negative")
    want = next(r for r in cr.read(RESULTS / "heldout_runs.csv")
                if r["config_hash"] == u.config_hash)  # fmt: skip
    good = {"utility": int(want["utility"]), "completed": ["t"] * int(want["n_completed"])}
    assert m.check_unchanged([{"config_hash": u.config_hash, "rows": [(e, good)]}]) == []
    bad = {**good, "utility": int(want["utility"]) + 1}
    assert m.check_unchanged([{"config_hash": u.config_hash, "rows": [(e, bad)]}])


def test_differences_ignore_only_the_placeholder_of_an_unmeasured_value() -> None:
    old = {"exposure_s": "0", "utility": "5", "hazard_s": '{"sc00": 1.0}', "wall_s": "9"}
    assert m.differences(old, {"exposure_s": "", "utility": 5.0, "hazard_s": '{"sc00": 1}',
                               "wall_s": 1}) == []  # fmt: skip
    assert m.differences({**old, "exposure_s": "10"}, {"exposure_s": ""}) == ["exposure_s"]
    assert m.differences(old, {"exposure_s": 1, "utility": ""}) == ["exposure_s", "utility"]


def test_unsafe_runs_are_found() -> None:
    assert m.unsafe({"payload_steps_in_protected_modes": 0, "utility": 3}) == []
    assert m.unsafe({"payload_steps_in_protected_modes": 2})
    assert m.unsafe({"protected_payload_steps": 1})
    assert m.unsafe({"confirmed_while_available": 1})


def test_a_run_without_a_count_of_payload_steps_is_not_measured() -> None:
    """DL-161: a missing or empty count is not 0."""
    assert m.unsafe({"utility": 3}) is None
    assert m.unsafe({"protected_payload_steps": ""}) is None
    assert m.unsafe({"confirmed_while_available": 0}) is None
    assert m.unsafe({"protected_payload_steps": "0"}) == []


def test_the_message_counts_what_c1_and_c2_measured(units: list[Any]) -> None:
    text = {s: m.gates_text([_fake_unit(u) for u in units if u.stage == s]) for s in (1, 2)}
    assert text[1].startswith(
        "C1 holds for 40 unchanged configurations, 16 of them compared only by utility or "
        "completed tasks; C2 holds for 236 configurations and is not measured for 132 (runs"
    )
    assert text[2] == (
        "C1 holds for 6 unchanged configurations; C2 holds for 72 configurations and is not "
        "measured for 11 (runs without a count: handover 11)")  # fmt: skip


def test_a_payload_step_in_a_protected_mode_fails_c2(units: list[Any]) -> None:
    results = [_fake_unit(u) for u in units if u.stage == 2]
    assert m.payload_gate(results)["held"] is True
    e, row = next(x for r in results for x in r["rows"] if x[0].study == "heldout")
    row["payload_steps_in_protected_modes"] = 2
    got = m.payload_gate(results)
    name = "/".join(map(str, (e.study, *e.job)))
    assert (got["held"], got["failures"]) == (
        False, [f"{name}/payload_steps_in_protected_modes = 2"])  # fmt: skip
    handover = [r for r in results if {e.study for e, _ in r["rows"]} == {"handover"}]
    assert m.payload_gate(handover)["held"] is None


def test_expectations_list_what_they_leave_out(units: list[Any]) -> None:
    out = m.evaluate([_fake_unit(u) for u in units])["expectations"]
    left = {k[:2]: v["not_measured"] for k, v in out.items() if "not_measured" in v}
    raw = {"negative": 40, "recorded_diagnostics": 6, "storm_diagnostics": 3}
    assert left["C3"] == left["C4"] == {
        **raw, "resync": 42, "b4_status": 84, "per_spacecraft_risk": 10,
        "storm_replay_reference": 18}  # fmt: skip
    assert left["C5"] == {**raw, "negative": 25, "storm_diagnostics": 2, "resync": 42,
                          "b4_status": 84}  # fmt: skip
    c9 = out["C9_no_ruled_verdict_changes"]
    assert (c9["held"], c9["n_verdicts"], len(c9["use_no_rerun_row"])) == (True, 53, 13)
    assert f"handover: {B4}/hypothesis" in c9["use_no_rerun_row"]


def test_c9_stays_open_while_verdicts_wait_for_stage_2(units: list[Any]) -> None:
    out = m.evaluate([_fake_unit(u) for u in units if u.stage == 1])["expectations"]
    c9 = out["C9_no_ruled_verdict_changes"]
    assert (c9["held"], c9["failures"], len(c9["waiting"])) == (None, [], 11)
    assert "heldout: all/E5_seeds_change_no_outcome/held" in c9["waiting"]


def test_storm_replay_rows_hold_the_recorded_columns(units: list[Any]) -> None:
    """A run does not give ``retention``; the recorded values must give the recorded one."""
    results = [_fake_unit(u) for u in units]
    for r in results:
        for e, row in r["rows"]:
            if e.study == "storm_replay":
                del row["retention"]
    rows = m.evaluate(results)["tables"]["storm_replay.csv"]
    recorded = {cr.key("storm_replay.csv", r): r for r in cr.read(RESULTS / "storm_replay.csv")}
    assert len(rows) == 120
    for r in rows:
        old = recorded[cr.key("storm_replay.csv", r)]
        assert list(r) == list(old)
        assert str(r["retention"]) == old["retention"]


# ---- one simulation for all studies ---------------------------------------------------------
def test_one_simulation_serves_all_plain_studies(monkeypatch: pytest.MonkeyPatch) -> None:
    from astramesh.scenarios import nominal_operations as nops

    calls: list[str] = []
    cfg = SimpleNamespace(config_hash=lambda: "h")

    def simulate(c: Any, streams: Any, log: Any) -> Any:
        calls.append(c.config_hash())
        log._events.append(f"event{len(calls)}")
        return SimpleNamespace(number=len(calls))

    def study(job: Any, folder: Path) -> dict[str, Any]:
        log = Log()
        run: Any = getattr(nops, "run_nominal_operations")(cfg, None, log)  # noqa: B009
        return {"number": run.number, "events": list(log), "wall_s": -1.0}

    class Log:
        def __init__(self) -> None:
            self._events: list[str] = []

        def __iter__(self) -> Iterator[str]:
            return iter(self._events)

    monkeypatch.setattr(nops, "run_nominal_operations", simulate)
    plain = m.Study(None, list, lambda j, f: {}, study, lambda j: False)
    wraps = m.Study(None, list, lambda j, f: {}, study, lambda j: False, instrumented=True)
    monkeypatch.setattr(m, "STUDIES", {"a": plain, "b": plain, "w": wraps, "x": wraps})
    entries = tuple(m.Entry(s, (1,), "DL-158") for s in ("a", "w", "b", "x"))
    unit = m.Unit("h", B4, entries, ".")
    res = m.run_unit(unit)
    got = {e.study: r for e, r in res["rows"]}
    assert len(calls) == res["n_simulations"] == unit.simulations == 2  # w and x, not a and b
    assert got["w"]["number"] == 1
    assert got["x"]["number"] == got["a"]["number"] == got["b"]["number"] == 2
    assert got["a"]["events"] == got["b"]["events"] == ["event2"]
    assert all(r["wall_s"] >= 0 for r in got.values())
    assert nops.run_nominal_operations is simulate
    with pytest.raises(RuntimeError, match="another configuration"):
        m.run_unit(m.Unit("other", B4, entries[:1], "."))


# ---- refusals -------------------------------------------------------------------------------
def test_refuses_a_dirty_tree_and_the_results_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(m, "provenance", lambda root, script: None)
    monkeypatch.setattr(m, "run_jobs", lambda *a: pytest.fail("a run was started"))
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(SystemExit, match="not clean"):
        m.main()
    for out in (RESULTS, RESULTS / "rerun_current"):
        monkeypatch.setattr(sys, "argv", ["x", "--out", str(out)])
        with pytest.raises(SystemExit, match=r"docs/results"):
            m.main()


# ---- resuming, and one stage after the other --------------------------------------------------
IDS = ("sc00", "sc01", "sc02", "sc03")
EXTRA = [f"x{i}" for i in range(500)]  # task names for the lost tasks that were not recorded


@functools.cache
def _pair_rows() -> dict[tuple[str, tuple[str, ...]], dict[str, Any]]:
    """The recorded re-sync and B4 status rows with task lists that give the recorded pairs."""
    lost: dict[tuple[str, ...], tuple[int, int]] = {}
    for study, first, second in (("resync", "b4", "resync"), ("b4_status", "b4", "var")):
        for p in m.typed(cr.read(RESULTS / m.PAIRS[study][1])):
            variants = {first: "b4", second: p.get("variant", "b4_resync")}
            for tag, variant in variants.items():
                k = (study, p["group"], p["storm"], p["arm"], variant, str(p["seed"]))
                lost[k] = (p[f"{tag}_lost_available"], p[f"{tag}_lost_available_split"])
    out = {}
    for study in m.PAIRS:
        rows = m.typed(cr.read(RESULTS / m.STUDIES[study].file))
        tasks = sorted({x for r in rows for x in json.loads(r["split"])})
        for r in rows:
            k = cr.key(m.STUDIES[study].file, r)
            n, n_split = lost.get((study, *k), (0, 0))
            split = json.loads(r["split"])
            not_done = split[:n_split] + EXTRA[: n - n_split]
            out[(study, k)] = {**r, "split": split, "completed": tasks + EXTRA,
                               "not_done_available": not_done}  # fmt: skip
    return out


def _negative_run(job: tuple[str, str, str], utility: int, n_completed: int) -> dict[str, Any]:
    """A run of ``negative_results.run_one`` with one split task lost, and one unprotected
    interval at the onset and one after a release."""
    done = [f"t{i}" for i in range(n_completed)]
    quiet = job[2] == "quiet"
    task = "t0"  # completed in QUIET only
    entry = {"t_s": 200.0, "from": "NOMINAL", "to": "PROTECTIVE", "reason": "hazard"}
    out: dict[str, Any] = {
        "job": list(job), "utility": utility, "n_tasks": 346, "agents": list(IDS),
        "completed": done if quiet else [f"y{i}" for i in range(n_completed)],
        "split_views": {} if quiet else {task: ["sc00", "sc01", "sc01", "sc01"]},
        "not_completed_class": {} if quiet else {task: m.nr.AVAILABLE[0]},
        "watch_trace": [] if quiet else [
            {"t_s": 200.0, "agent": "sc00", "peer": "sc01", "window": False,
             "own_mode": "NOMINAL", "peers": {}, "changed": {task: ["sc01", "sc00"]},
             "skipped": [task], "considered": {task: ["sc00"]}}],
        "watch_final_views": {task: ["sc00", "sc01", "sc01", "sc01"]},
        "windows": {task: [("sc00", 1, 2)]}, "window_sc_fully_tasking": {task: {"sc00": True}},
        "transitions": {a: [entry] for a in IDS}, "tasking_modes": ["NOMINAL"],
        "status_interval_s": 10.0,
    }  # fmt: skip
    if not quiet:
        spans = {"n_spans": 1, "classes": {}, "median_span": 5.0, "median_gap": None}
        unprotected = [
            {"start": 1, "stop": 3, "episode": [1, 9], "place": "onset"},
            {"start": 5, "stop": 6, "episode": [1, 9], "place": "after_release"},
        ]
        out["step_s"] = 10.0
        out["per_sc"] = {a: {"unprotected": unprotected, "spans": spans, "entries_first_hour": 0}
                         for a in IDS}  # fmt: skip
    return out


def _diagnostic_run(job: tuple[str, str], config_hash: str, n_completed: int) -> dict[str, Any]:
    """A run of ``storm_diagnostics.run_one``."""
    quiet = job[1] == "quiet"
    windows = {f"t{i}": [("sc00", 0, 1)] for i in range(400)}
    entry = {"t_s": 20.0, "from": "NOMINAL", "to": "PROTECTIVE", "reason": "hazard"}
    leave = {"t_s": 80.0, "from": "RECOVERY", "to": "NOMINAL", "reason": "clear"}
    hazard = [] if quiet else [{"start_s": 10.0, "end_s": 20.0}]
    return {
        "storm": job[0], "arm": job[1], "config_hash": config_hash, "step_s": 10.0,
        "epoch_utc": "2024-03-23T00:00:00+00:00", "windows": windows,
        "completed": [f"t{i}" for i in range(int(not quiet), n_completed + int(not quiet))],
        "non_tasking": {a: [False, True, True] for a in IDS},
        "transitions": {a: [] if quiet else [entry, leave] for a in IDS},
        "storm_summary": {"unprotected_hazard_intervals": dict.fromkeys(IDS, hazard)},
    }  # fmt: skip


@functools.cache
def _by_hash() -> dict[str, dict[str, Any]]:
    return {r["config_hash"]: r for f in cr.KEYS if f != "per_spacecraft_risk.csv"
            for r in m.typed(cr.read(RESULTS / f)) if "n_completed" in r}  # fmt: skip


def _raw(e: Any, config_hash: str) -> dict[str, Any]:
    """What ``run`` of the study of ``e`` returns, with the recorded values where they exist."""
    key = tuple(map(str, e.job))
    same = _by_hash().get(config_hash, {"utility": 1000, "n_completed": 300})
    if e.study in m.PAIRS:
        return dict(_pair_rows()[(e.study, key)])
    if e.study == "per_spacecraft_risk":
        case = e.job[0]
        row = next(r for r in m.typed(cr.read(RESULTS / "per_spacecraft_risk_cases.csv"))
                   if r["case"] == case)  # fmt: skip
        per = m.typed(cr.read(RESULTS / "per_spacecraft_risk.csv"))
        return {"row": row, "per": [r for r in per if r["case"] == case]}
    if e.study == "storm_replay_reference":
        variant, method, seed = e.job
        row = dict(_recorded_rows()["storm_replay"][(variant, B3, str(seed))])
        return {**row, "planner": method, "config_hash": config_hash}
    if e.study == "recorded_diagnostics":
        run: dict[str, Any] = _json("recorded_diagnostics.json")["runs"][e.job[0]]
        return run
    if e.study == "negative":
        return _negative_run(e.job, same["utility"], same["n_completed"])
    if e.study == "storm_diagnostics":
        return _diagnostic_run(e.job, config_hash, same["n_completed"])
    return dict(_recorded_rows()[e.study][key])


def _fake_unit(unit: Any) -> dict[str, Any]:
    """``run_unit`` without a simulation."""
    rows = [(e, _raw(e, unit.config_hash)) for e in unit.entries]
    return {"config_hash": unit.config_hash, "rows": rows,
            "n_simulations": 0, "sim_wall_s": 0.0, "worker_peak_mb": 0}  # fmt: skip


def test_finished_configurations_are_kept(units: list[Any], tmp_path: Path) -> None:
    prov = {"commit": "c", "script_sha256": "s", "lockfile_sha256": "l"}
    some = units[:3]
    first = {u: r for u, r, _ in m.run_jobs(_fake_unit, some[:2], tmp_path, 1, prov)}
    kept = [(u, r) for u, r, reused in m.run_jobs(_fake_unit, some, tmp_path, 1, prov) if reused]
    assert dict(kept) == first
    assert len(kept) == 2


def _campaign(monkeypatch: pytest.MonkeyPatch, out: Path, *args: str) -> dict[str, Any]:
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), *args])
    m.main()
    meta: dict[str, Any] = json.loads((out / cr.META).read_text())
    return meta


def docs_of(folder: Path) -> Any:
    return json.loads((folder / "recorded_diagnostics.json").read_text())["verdict_inputs"]


def test_stage_2_alone_serves_no_row_that_stage_1_replaces(units: list[Any]) -> None:
    out = m.evaluate([_fake_unit(u) for u in units if u.stage == 2])
    assert len(out["withdrawn"]["resync_runs.csv"]) == 42
    assert len(out["withdrawn"]["b4_status_runs.csv"]) == 84
    assert len(out["withdrawn"]["per_spacecraft_risk_cases.csv"]) == 10
    assert len(out["withdrawn"]["storm_replay.csv"]) == 110


def test_two_stages_give_what_one_run_gives(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from astramesh.evaluation import manifest

    monkeypatch.setattr(manifest, "git_state", lambda root: {"commit": "c", "dirty": False})
    monkeypatch.setattr(m, "provenance", lambda root, script: {})
    monkeypatch.setattr(m, "run_jobs", lambda run, todo, *a: ((u, _fake_unit(u), False)
                                                              for u in todo))  # fmt: skip
    whole = _campaign(monkeypatch, tmp_path / "all")
    one = _campaign(monkeypatch, tmp_path / "one", "--stage", "1")
    assert one["preview"] is False
    n = len(cr.read(RESULTS / "heldout_runs.csv"))
    with monkeypatch.context() as mp:
        mp.setattr(cr, "FOLDER", str(tmp_path / "one"))  # stage 1 is recorded
        assert len(cr.rows("heldout_runs.csv")) == n - 24  # B3 rows wait for stage 2
        two = _campaign(monkeypatch, tmp_path / "two", "--stage", "2")
    assert two["withdrawn"] == whole["withdrawn"]
    assert two["recorded_sha256"] == whole["recorded_sha256"]
    b3_too = ("heldout_summary.csv", "handover_summary.csv", "ablation_summary.csv",
              "multi_storm_summary.csv", "protection_summary.csv", "handover_value.csv",
              "storm_replay_summary.csv")  # fmt: skip
    b4_only = ("protection_tuning_summary.csv", "spread_summary.csv", "resync_pairs.csv",
               "b4_status_pairs.csv", "per_spacecraft_risk.csv",
               "per_spacecraft_risk_cases.csv")  # fmt: skip
    for name in (*b3_too, *b4_only):
        got = [(tmp_path / x / name).read_bytes()
               for x in ("one" if name in b4_only else "two", "all")]  # fmt: skip
        assert got[0] == got[1] == (RESULTS / name).read_bytes(), name
    # the results that analyse raw runs together are complete after stage 1
    for name in ("negative_results.json", "recorded_diagnostics.json", "storm_diagnostics.json"):
        docs = [json.loads((tmp_path / x / name).read_text()) for x in ("one", "all")]
        assert docs[0] == docs[1], name
        assert set(_json(name)) - set(docs[0]) <= {
            "experiment", "lockfile_sha256", "planner", "seed", "shorter", "series_sha256",
            "total_wall_s"}, name  # fmt: skip
    assert _json("recorded_diagnostics.json")["verdict_inputs"] == docs_of(tmp_path / "one")
    for x, tag in (("all", ""), ("one", "_stage1"), ("two", "_stage2")):
        judged = json.loads((tmp_path / x / f"rerun_current_verdicts{tag}.json").read_text())
        assert not any(judged["changes"].values()), x
        assert not any(judged["changed_details"].values()), x
        assert not [k for k in judged["incomplete"] if x != "one"], x
    assert len(cr.read(tmp_path / "one" / "storm_replay_reference.csv")) == 18
    monkeypatch.setattr(cr, "FOLDER", str(tmp_path / "two"))
    assert len(cr.rows("heldout_runs.csv")) == n
    assert not any(two["withdrawn"].values())
    assert not list(tmp_path.glob("one/*_stage2*"))


def test_nothing_summarised_is_no_change_of_verdict() -> None:
    assert m.verdict_changes({"a": 1}, {}) == []
    assert m.verdict_changes({"a": 1, "b": 2}, {"b": 3}) == [
        {"verdict": "b", "recorded": 2, "current": 3}]  # fmt: skip


# ---- current values in the reproduction checks ----------------------------------------------
def _overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **meta: Any) -> Path:
    """A copy of recorded tables, with one rerun row: 23 Mar 2024, baseline, in the re-sync
    study."""
    name = "resync_runs.csv"
    folder = tmp_path / "rerun"
    folder.mkdir()
    for f in ("resync_runs.csv", "heldout_runs.csv", "ablation_runs.csv", "protection_runs.csv",
              "spread_runs.csv"):  # fmt: skip
        (tmp_path / f).write_bytes((RESULTS / f).read_bytes())
    row = next(r for r in cr.read(RESULTS / name)
               if cr.key(name, r) == ("phase5", "mar23_2024", "baseline", "b4", "1"))  # fmt: skip
    with (folder / name).open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row), lineterminator="\n")
        w.writeheader()
        w.writerow({**row, "utility": "960", "protection_digest": "new"})
    full = {"git_dirty": False, "preview": False, "withdrawn": {},
            "recorded_sha256": {name: hashlib.sha256((RESULTS / name).read_bytes()).hexdigest()},
            **meta}  # fmt: skip
    (folder / cr.META).write_text(json.dumps(full))
    monkeypatch.setattr(cr, "FOLDER", "rerun")
    return tmp_path


def test_current_rows_replace_and_withdraw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = "resync_runs.csv"
    gone = ["phase5", "jul18_2023", "baseline", "b4", "1"]
    root = _overlay(tmp_path, monkeypatch, withdrawn={name: [gone]})
    recorded, now = cr.read(RESULTS / name), cr.rows(name, root)
    assert len(now) == len(recorded) - 1
    assert list(gone) not in [list(cr.key(name, r)) for r in now]
    by = {cr.key(name, r): r for r in recorded}
    differ = [r for r in now if r != by[cr.key(name, r)]]
    assert [r["utility"] for r in differ] == ["960"]
    assert cr.rows("heldout_runs.csv", root) == cr.read(RESULTS / "heldout_runs.csv")


@pytest.mark.parametrize(
    "meta", [{"git_dirty": True}, {"preview": True}, {"recorded_sha256": {"resync_runs.csv": "x"}}]
)
def test_current_rows_refuse_an_unrecorded_or_foreign_rerun(
    meta: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _overlay(tmp_path, monkeypatch, **meta)
    with pytest.raises(ValueError, match="recorded"):
        cr.rows("resync_runs.csv", root)


def test_merge_refuses_a_row_that_replaces_nothing() -> None:
    name = "protection_tuning.csv"
    old = [{"arm": "a", "seed": "1", "config_hash": "h"}]
    assert cr.merge(name, old, [{**old[0], "seed": 1}])[0]["seed"] == 1
    for bad in ([{**old[0], "seed": "2"}], [{**old[0], "config_hash": "x"}], [old[0], old[0]]):
        with pytest.raises(ValueError, match=name):
            cr.merge(name, old, bad)
    with pytest.raises(ValueError, match="withdrawn"):
        cr.merge(name, old, old, [("a", "1")])


def test_demo_trace_check_follows_the_rerun_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the rerun the old value fails, the new one passes and any other still fails."""
    d = _mod("demo_trace")

    def bad(utility: int, digest: str) -> list[str]:
        monkeypatch.setattr(d, "_protection_digest", lambda run: digest)
        row = d.recorded()
        ops = {k: int(row[k]) for k in ("n_completed", "n_duplicates")} | {"utility": utility}
        network = {"bytes_sent": int(row["bytes_sent"])}
        run = SimpleNamespace(summary={"operations": ops, "network": network})
        return [x.split(":")[0] for x in d.check_recorded(run)]

    old = d.recorded()
    assert bad(int(old["utility"]), old["protection_digest"]) == []
    root = _overlay(tmp_path, monkeypatch)
    monkeypatch.setattr(d, "RECORDED_RUNS", root / "resync_runs.csv")
    assert bad(960, "new") == []
    assert bad(int(old["utility"]), old["protection_digest"]) == ["utility", "protection_digest"]
    assert bad(961, "new") == ["utility"]


def test_b4_status_check_follows_the_rerun_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    b = _mod("b4_status_fix")
    rows = m.typed(cr.read(RESULTS / "resync_runs.csv"))
    rows = [r for r in rows if r["variant"] != "b3"]
    assert b.check_recorded(rows) == []
    root = _overlay(tmp_path, monkeypatch)
    monkeypatch.setattr(b, "RECORDED", root / "resync_runs.csv")
    key = "phase5/mar23_2024/baseline/b4/1"
    assert b.check_recorded(rows) == [key]  # the old value is no longer the reference
    row = next(r for r in rows if "/".join(cr.key("resync_runs.csv", r)) == key)
    row["utility"] = 960
    assert b.check_recorded(rows) == []
    row["bytes_sent"] += 1
    assert b.check_recorded(rows) == [key]


def test_resync_check_stops_on_a_withdrawn_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _mod("resync_comparison")
    name = "protection_runs.csv"
    gone = ["jan29_2024", B4, "candidate", "1"]
    sha = hashlib.sha256((RESULTS / name).read_bytes()).hexdigest()
    root = _overlay(tmp_path, monkeypatch, withdrawn={name: [gone]}, recorded_sha256={name: sha})
    rows = [r for r in cr.read(RESULTS / "resync_runs.csv")
            if (r["storm"], r["arm"], r["variant"]) == ("jan29_2024", "shorter", "b4")]  # fmt: skip
    assert len(rows) == 1
    assert rs.check_recorded(rows) == []
    monkeypatch.setattr(rs, "RESULTS", root)
    assert "no recorded run" in rs.check_recorded(rows)[0]
