"""scripts/experiments/s06_h4_faults.py: what counts as reproducing the recorded runs, and
unmeasured quantities left empty (DL-146 items 7 and 10)."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs" / "results"


def _mod() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "s06_h4_faults", ROOT / "scripts/experiments/s06_h4_faults.py"
    )
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


m = _mod()


def _recorded_rows() -> list[dict[str, Any]]:
    """The recorded S06 / H4 rows (from 4e39642), typed as ``run_one`` returns them."""
    with (RESULTS / "s06_h4_runs.csv").open() as f:
        rows: list[dict[str, Any]] = list(csv.DictReader(f))
    for r in rows:
        r["supervisor"] = r["supervisor"] == "True"
        for k in ("seed", "utility", "n_completed", "n_duplicates", "messages_sent", "bytes_sent",
                  "protected_payload_steps", "unsafe_payload_steps"):  # fmt: skip
            r[k] = int(r[k])
        r["a_mode_mismatch_s"] = float(r["a_mode_mismatch_s"]) if r["scenario"] == "S06" else ""
        if r["supervisor"]:
            r["unsafe_payload_steps"] = r["unsafe_by_reason"] = ""
    return rows


def _pick(rows: list[dict[str, Any]], scenario: str, method: str, seed: int) -> dict[str, Any]:
    key = (scenario, method, seed)
    return next(
        r for r in rows if r["supervisor"] and (r["scenario"], r["method"], r["seed"]) == key
    )


def test_known_b4_duplicate_difference_is_reported_and_does_not_fail() -> None:
    rows = _recorded_rows()
    assert m.check_recorded(rows) == []
    d = m.duplicate_differences(rows)
    assert d["unexpected"] == {}
    assert len(d["known"]) == 30
    assert {k.split("/")[0] for k in d["known"]} == {"S07", "S08", "S10"}
    assert {k.split("/")[1] for k in d["known"]} == {"rule_b4"}
    assert d["known"]["S10/rule_b4/1"] == [6, 0]
    assert all(4 <= was <= 9 and now == 0 for was, now in d["known"].values())


@pytest.mark.parametrize(
    ("run", "duplicates"),
    [(("S07", "cbba_b3", 1), 2), (("S00", "rule_b4", 1), 1), (("S07", "rule_b4", 1), 3)],
)
def test_any_other_duplicate_difference_is_unexpected(
    run: tuple[str, str, int], duplicates: int
) -> None:
    rows = _recorded_rows()
    _pick(rows, *run)["n_duplicates"] = duplicates
    assert m.check_recorded(rows) == []  # reported apart, not mixed with the other columns
    assert list(m.duplicate_differences(rows)["unexpected"]) == ["/".join(map(str, run))]


@pytest.mark.parametrize("column", m.RECORDED_COLUMNS)
def test_check_recorded_covers_every_listed_column(column: str) -> None:
    rows = _recorded_rows()
    r = _pick(rows, "S08", "auction_b2", 4)
    r[column] = "x" if column == "config_hash" else r[column] + 1
    assert m.check_recorded(rows) == [f"S08/auction_b2/4: {column}"]


def test_unmeasured_quantities_are_empty_and_measured_zeros_stay() -> None:
    assert m.mode_mismatch_s({}, "sc01") == ""
    assert m.mode_mismatch_s({"stale_status": {"mode_mismatch_s": {}}}, "sc01") == 0.0
    mm = {"sc00->sc01": 30.0, "sc02->sc01": 60.0, "sc00->sc02": 500.0}  # sc03 never wrong
    assert m.mode_mismatch_s({"stale_status": {"mode_mismatch_s": mm}}, "sc01") == 30.0
    assert m.unsafe_steps({}) == {"unsafe_payload_steps": "", "unsafe_by_reason": ""}
    shadow = {
        "unsafe_payload_steps": {"sc00": 3, "sc01": 2},
        "unsafe_payload_steps_by_reason": {"sc00": {"x": 3}, "sc01": {"x": 1, "y": 1}},
    }
    got = m.unsafe_steps({"supervisor_shadow": shadow})
    assert got["unsafe_payload_steps"] == 5
    assert json.loads(got["unsafe_by_reason"]) == {"x": 4, "y": 1}  # added over spacecraft
    none = {"unsafe_payload_steps": {"sc00": 0}, "unsafe_payload_steps_by_reason": {"sc00": {}}}
    assert m.unsafe_steps({"supervisor_shadow": none})["unsafe_payload_steps"] == 0


def test_x2_says_the_s06r_half_is_not_measured() -> None:
    e = m.expectations(_recorded_rows())
    assert e["X2_mismatch_s06_mean_s"] == 21648.0  # as recorded
    assert e["X2_s06_half_held"] is True
    assert e["X2_mismatch_s06r_mean_s"] is None
    assert e["X2_s06r_half"].startswith("not measured")
    assert "X2_held" not in e  # no verdict for the whole expectation


def test_summary_leaves_unmeasured_metrics_empty() -> None:
    out = {(r["supervisor"], r["scenario"], r["method"]): r for r in m.summarize(_recorded_rows())}
    s06r, s06 = out[(True, "S06R", "rule_b4")], out[(True, "S06", "rule_b4")]
    assert s06r["a_mode_mismatch_s_mean"] == s06r["a_mode_mismatch_s_ci95_hi"] == ""
    assert s06["a_mode_mismatch_s_mean"] == 21648.0
    assert s06["unsafe_payload_steps_mean"] == ""
    assert out[(False, "S07", "rule_b4")]["unsafe_payload_steps_mean"] == 18.1
    json.dumps(list(out.values()), allow_nan=False)
