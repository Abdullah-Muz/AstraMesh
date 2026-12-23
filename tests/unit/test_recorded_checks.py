"""Experiment scripts: quantities a run does not measure are left empty, never 0, and the
checks against recorded runs compare every recorded outcome. No simulation is run here."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs" / "results"


def _mod(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/experiments/{name}.py")
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m  # dataclasses look their module up here
    spec.loader.exec_module(m)
    return m


def _csv(name: str) -> list[dict[str, Any]]:
    with (RESULTS / name).open() as f:
        return list(csv.DictReader(f))


STORM = {
    "hazard_s": {"sc00": 60.0, "sc01": 30.0},
    "protected_in_hazard_s": {"sc00": 50.0, "sc01": 30.0},
    "protected_outside_hazard_s": {"sc00": 0.0, "sc01": 0.0},
    "exposed_s": {"sc00": 0.0, "sc01": 0.0},
    "no_truth_s": {"sc00": 0.0, "sc01": 0.0},
}


# ---- unmeasured quantities ------------------------------------------------------------------
def test_storm_totals_are_empty_without_storm_input_and_a_measured_zero_stays() -> None:
    total = _mod("storm_replay_comparison").storm_total
    assert total({}, "exposed_s") == ""
    assert total({"storm": STORM}, "exposed_s") == 0.0
    assert total({"storm": STORM}, "hazard_s") == 90.0


def test_storm_columns_of_the_handover_and_multi_storm_runs() -> None:
    columns = _mod("handover_comparison").storm_columns
    assert columns({}) == {
        "hazard_s": "", "unprotected_hazard_s": "", "unprotected_by_sc": "{}", "exposure_s": "",
    }  # fmt: skip
    got = columns({"storm": STORM})
    assert (got["hazard_s"], got["unprotected_hazard_s"], got["exposure_s"]) == (90.0, 10.0, 0.0)
    assert json.loads(got["unprotected_by_sc"]) == {"sc00": 10.0, "sc01": 0.0}
    assert list(got) == [k for k in _csv("multi_storm_runs.csv")[0] if k in got]  # column order


def _run(storm: dict[str, Any] | None) -> Any:
    summary: dict[str, Any] = {
        "operations": {"utility": 5, "n_tasks": 2, "n_completed": 1, "n_duplicates": 0},
        "protection": {"time_in_mode_s": {"sc00": {"NOMINAL": 10.0}}, "transitions": {"sc00": []},
                       "payload_steps_in_protected_modes": {"sc00": 0}},
    }  # fmt: skip
    if storm is not None:
        summary["storm"] = storm
    return SimpleNamespace(summary=summary, catalog=[], segments=[])


def test_storm_metrics_leave_the_exposure_of_a_quiet_run_empty() -> None:
    metrics = _mod("protection_tuning").storm_metrics
    quiet, storm = metrics(_run(None)), metrics(_run(STORM))
    assert (quiet["exposure_s"], quiet["hazard_s"]) == ("", "{}")
    assert json.loads(quiet["protected_s"]) == {"sc00": 0.0}  # measured in every run
    assert storm["exposure_s"] == 0.0


@pytest.mark.parametrize(
    ("script", "files"),
    [
        ("heldout_comparison", "heldout"),
        ("ablation_study", "ablation"),
        ("multi_storm_comparison", "multi_storm"),
        ("protection_comparison", "protection"),
        ("handover_comparison", "handover"),
    ],
)
def test_recorded_summaries_do_not_depend_on_the_empty_cells(script: str, files: str) -> None:
    """With the QUIET cells blanked, each script still computes its recorded summary."""
    m = _mod(script)
    rows = _csv(f"{files}_runs.csv")
    text = {"storm", "scenario", "forecast", "planner", "arm", "config_hash"}
    blank = {"exposure_s", "false_protection_s", "no_truth_s"}
    if files in ("multi_storm", "handover"):
        blank |= {"hazard_s", "unprotected_hazard_s"}
    for r in rows:
        for k, v in r.items():
            if k not in text and not v.startswith("{"):
                r[k] = float(v)
        r["seed"] = int(r["seed"])
        if r["arm"] == "quiet" or r.get("scenario") == "S00":
            r.update(dict.fromkeys(blank & set(r), ""))
    if files == "heldout":
        meta = json.loads((RESULTS / "heldout_meta.json").read_text())
        got = m.summarize(rows, meta["processing"])
    else:
        got = m.summarize(rows)
    want = _csv(f"{files}_summary.csv")
    assert len(got) == len(want)
    for g, w in zip(got, want, strict=True):
        for k, v in g.items():
            if isinstance(v, float):
                assert v == pytest.approx(float(w[k]), nan_ok=True), (k, w)
            else:
                assert ("" if v is None else str(v)) == w[k], (k, w)
    if files == "handover":
        assert len(m.value_rows(rows)) == len(_csv("handover_value.csv"))


def test_s00_summary_leaves_the_settle_time_empty_when_no_plan_changed() -> None:
    m = _mod("s00_loss_comparison")
    rows = _csv("s00_loss_comparison.csv")
    for r in rows:
        r.update({k: float(r[k]) for k in (*m.METRICS, "loss")})
        if r["method"] in ("static_b0", "centralized_b1"):
            r["settle_s"] = ""
    out = {(r["method"], r["loss"]): r for r in m.summarize(rows)}
    b0, b3 = out[("static_b0", 0.3)], out[("cbba_b3", 0.3)]
    assert [b0[f"settle_s_{k}"] for k in ("mean", "sd", "ci95_lo", "ci95_hi")] == [""] * 4
    assert b0["utility_mean"] == 144
    want = next(r for r in _csv("s00_loss_comparison_summary.csv")
                if r["method"] == "cbba_b3" and float(r["loss"]) == 0.3)  # fmt: skip
    assert b3["settle_s_mean"] == float(want["settle_s_mean"]) > 0


def test_compute_cost_summary_leaves_an_entry_point_that_was_never_called_empty() -> None:
    m = _mod("compute_cost")
    rows = [r for r in _csv("compute_cost.csv") if r["case"] == "S00 1% loss"]
    for r in rows:
        r["observe_ms_max"] = ""
    out = m.summarize(rows)[0]
    assert out["observe_ms_max_median"] == out["observe_ms_max_max"] == ""
    assert out["step_ms_max_max"] > 0


# ---- checks against recorded runs -----------------------------------------------------------
def _cost_row(m: ModuleType, case: str, method: str) -> dict[str, Any]:
    want = m._recorded()[(case, method)]
    row = {k: v if k == "config_hash" else int(v) for k, v in want.items()}
    return {"case": case, "method": method, "repeat": 1, "config_hash": "h", **row}


def test_compute_cost_checks_duplicates_and_reports_the_known_difference() -> None:
    m = _mod("compute_cost")
    ok = _cost_row(m, "S01", "rule_b4")
    assert m.check([ok]) == []
    assert m.check([{**ok, "n_duplicates": 1}])
    s10 = _cost_row(m, "S10", "rule_b4")
    assert s10["n_duplicates"] == 6  # DL-060, before the DL-095 correction
    now = {**s10, "n_duplicates": 0}
    assert m.check([now]) == []
    assert m.known_differences([ok, now]) == {"S10/rule_b4/1": [6, 0]}
    assert m.check([{**s10, "n_duplicates": 3}])
    assert m.check([{**now, "utility": 0}])


def test_belief_calibration_checks_duplicates() -> None:
    m = _mod("belief_calibration")
    key = ("S04", "rule_b4", "H-B", 1)
    want = m.recorded()[key]
    assert int(want["n_duplicates"]) > 0
    row = dict(zip(("scenario", "planner", "model", "seed"), key, strict=True)) | want
    assert m.check([row], 1) == []
    assert m.check([row | {"n_duplicates": "0"}], 1)


def _fake_run(row: dict[str, str]) -> Any:
    return SimpleNamespace(summary={
        "operations": {k: int(row[k]) for k in ("utility", "n_completed", "n_duplicates")},
        "network": {"bytes_sent": int(row["bytes_sent"])}})  # fmt: skip


@pytest.mark.parametrize("column", ["utility", "n_completed", "n_duplicates", "bytes_sent"])
def test_demo_trace_checks_every_outcome(column: str, monkeypatch: pytest.MonkeyPatch) -> None:
    m = _mod("demo_trace")
    row = m.recorded()
    monkeypatch.setattr(m, "_protection_digest", lambda run: row["protection_digest"])
    assert m.check_recorded(_fake_run(row)) == []
    changed = _fake_run(row | {column: str(int(row[column]) + 1)})
    assert [x.split(":")[0] for x in m.check_recorded(changed)] == [column]
    monkeypatch.setattr(m, "_protection_digest", lambda run: "x")
    assert [x.split(":")[0] for x in m.check_recorded(_fake_run(row))] == ["protection_digest"]


def test_resync_checks_every_development_b4_run(monkeypatch: pytest.MonkeyPatch) -> None:
    m = _mod("resync_comparison")
    monkeypatch.setattr(m.current_results, "FOLDER", "none")  # recorded rows against recorded
    rows = _csv("resync_runs.csv")
    dev = [r for r in rows if r["variant"] == "b4" and r["group"] != "test"]
    rec = m.recorded_by_hash(m.EARLIER)
    assert len(dev) == 69
    assert all(r["config_hash"] in rec for r in dev)
    assert m.check_recorded(rows) == []
    for column in ("utility", "n_completed", "n_duplicates", "config_hash"):
        was, dev[0][column] = dev[0][column], "x"
        assert m.check_recorded(rows), column
        dev[0][column] = was


def test_recorded_diagnostics_checks_every_run_recorded_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    m = _mod("recorded_diagnostics")
    current = sys.modules["current_results"]
    monkeypatch.setattr(current, "FOLDER", "none")  # recorded runs against recorded rows
    res = json.loads((RESULTS / "recorded_diagnostics.json").read_text())["runs"]
    rec = m.recorded_by_hash(m.RECORDED)
    assert {n for n, r in res.items() if r["config_hash"] not in rec} == set(m.UNRECORDED)
    for n, r in res.items():  # a column added to the script after its recorded runs
        if n not in m.UNRECORDED:
            r["n_completed"] = rec[r["config_hash"]][0][1]["n_completed"]
    assert m.check_recorded(res) == []
    for column in ("utility", "n_completed", "n_duplicates", "bytes_sent"):
        run = res["d3_2000km_quiet_resync"]
        was, run[column] = run[column], -1
        assert len(m.check_recorded(res)) == 1, column
        run[column] = was
    res["d1_20km"]["config_hash"] = "x"
    assert "no recorded run" in m.check_recorded(res)[0]
