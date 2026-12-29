"""Warm-up ahead of a clear track (DL-220): when it may start, and what the supervisor does."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from astramesh.agents.supervisor import PROTECTIVE, STORM_CLEAR, Supervisor, SupervisorSettings
from astramesh.forecast.access import EarlyWarmup

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import early_warmup as ew  # type: ignore[import-not-found,unused-ignore]

STEP, CUT, MARGIN, USE = 10 * 10**9, 60.0, 5.0, 6


def _track(n: int = 1200, period: int = 280) -> np.ndarray:
    return np.asarray(np.abs(80.0 * np.sin(np.pi * np.arange(n) / period)))[:, None]


def _guard(lam: np.ndarray, g: int = 12) -> np.ndarray:
    return np.array([lam[max(0, k - g) : k + g + 1].max(axis=0) for k in range(len(lam))])


def _run(warm: int, how: str | None) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(on, warming, clear, latitude) with the alarm up all the time."""
    lam = _track()
    guard = _guard(lam)
    clear = guard[:, 0] < CUT - MARGIN
    early = EarlyWarmup.build(lam, guard, warm, USE, how == "zone")
    s = Supervisor(SupervisorSettings(per_pass=True, payload_warmup_ns=warm * STEP,
                                      early_warmup=how is not None))  # fmt: skip
    on, warming = np.zeros(len(lam), dtype=bool), np.zeros(len(lam), dtype=bool)
    for k in range(len(lam)):
        start, hold = early.at(k, 0, CUT, MARGIN)
        kw: dict[str, Any] = {"battery_fraction": 1.0, "critical_flags": (),
                              "forecast_enabled": True}  # fmt: skip
        risks = {"radiation": 2.0, "navcomms": 0.0, "orbital": 0.0}
        s.update(k * STEP, risks=risks, track_clear=bool(clear[k]),
                 warmup_start=start, warmup_hold=hold, **kw)  # fmt: skip
        assert s.mode in (PROTECTIVE, STORM_CLEAR)
        on[k], warming[k] = s.allows_payload(), s.warming()
    return on, warming, clear, lam[:, 0]


@pytest.mark.parametrize("warm", [30, 60, 90])
def test_a_warm_up_inside_the_zone_is_over_when_the_track_is_clear(warm: int) -> None:
    on, warming, clear, lam = _run(warm, "zone")
    assert (on == clear)[: len(on) - warm - USE].all()  # as if it restarted at once
    assert (warming & (lam >= CUT)).any()


@pytest.mark.parametrize("warm", [30, 60, 90, 120, 150, 180])
def test_a_warm_up_at_the_edge_stays_outside_the_zone(warm: int) -> None:
    now, _, clear, _ = _run(warm, None)
    on, warming, _, lam = _run(warm, "edge")
    known = len(on) - warm - USE
    assert not (warming & (lam >= CUT)).any()
    assert not (on & ~clear).any()
    # never later than now, but for gaps too short for one observation
    lost = np.flatnonzero((now & ~on)[:known])
    assert len(lost) == 0 or not on[known // 2 : known].any()
    if warm <= 90:
        assert on.sum() > now.sum()


def test_no_warm_up_starts_for_a_gap_that_is_too_short() -> None:
    _, clear_warming, clear, _ = _run(250, None)
    on, warming, _, _ = _run(250, "edge")
    assert clear.any()
    assert clear_warming.any()  # now: it starts and is cut short
    assert not warming[300:].any()
    assert not on[300:].any()


def test_a_payload_that_was_switched_off_needs_its_whole_warm_up() -> None:
    for how in (None, "edge", "zone"):
        for warm in (30, 100, 200, 300):
            on = _run(warm, how)[0]
            up = np.flatnonzero(~on[:-1] & on[1:]) + 1
            down = np.flatnonzero(on[:-1] & ~on[1:]) + 1
            for u in up:
                assert u - max([d for d in down if d < u], default=0) >= warm


def test_the_end_of_the_known_track_starts_nothing() -> None:
    lam = np.zeros((50, 1))
    early = EarlyWarmup.build(lam, lam, 20, USE, True)
    assert early.at(0, 0, CUT, MARGIN) == (True, True)
    assert early.at(30, 0, CUT, MARGIN)[0] is False


def test_the_recorded_runs_meet_the_marks() -> None:
    replay = ew.rt._table("early_warmup.csv")
    assert ew.problems(replay) == []
    res = ew.summarize(replay)
    main, old = res[str(ew.ll.MAIN)], res["1"]
    assert main["E"]
    assert main["Z"]
    assert main["longest_useful_warmup_min"] == {"per_pass": 20, "edge": 20, "zone": 30}
    assert old["longest_useful_warmup_min"] == {"per_pass": 15, "edge": 20, "zone": 30}
    by = main["by_warmup_min"]
    extra = [round(by[m]["edge"]["over_present_rule"]["mean"], 3) for m in ("10", "15", "20", "25")]
    assert extra == [0.023, 0.003, 0.023, 0.002]
    assert [round(by[m]["zone"]["gain"]["mean"], 3) for m in ("15", "25", "45", "60")] == [
        0.135, 0.134, 0.009, 0.119]  # fmt: skip
    assert round(by["15"]["zone"]["warming_share_of_danger"], 2) == 0.83


def test_no_storm_is_worse_than_with_the_present_rule() -> None:
    replay = ew.rt._table("early_warmup.csv")
    now = {(r["storm"], r["divisor"], r["warmup_s"]): r for r in replay if r["arm"] == "per_pass"}
    early = [r for r in replay if r["arm"] in ew.EARLY]
    assert len(early) == 49 * 2 * 9 * 2
    for r in early:
        known = now[r["storm"], r["divisor"], r["warmup_s"]]
        assert int(r["best"]) >= int(known["best"])
        assert r["unprotected_hazard_s"] == known["unprotected_hazard_s"]


def test_the_recorded_simulations_equal_the_replay() -> None:
    case = (ew.ll.MAIN, 60 * ew.rt.FULL_MIN)
    at = {(r["storm"], r["arm"]): r for r in ew.rt._table("early_warmup.csv")
          if (int(r["divisor"]), int(r["warmup_s"])) == case}  # fmt: skip
    runs, gaps = ew.rt._table("early_warmup_full.csv"), []
    assert len(runs) == 10
    for r in runs:
        known = at[r["storm"], r["arm"]]
        gaps.append((int(known["best"]) - int(r["utility_dup_charged"])) / int(known["quiet_best"]))
        assert int(r["payload_steps_in_protected_modes"]) == 0
        for k in ew.SAME:
            assert json.loads(r[k]) == json.loads(known[k])
    assert gaps.count(0) == 7
    assert max(gaps) == pytest.approx(0.0053, abs=5e-5)  # mark C: at most 0.02


def test_few_observations_begin_in_the_time_that_the_edge_gains_at_15_min() -> None:
    gaps = json.loads((ew.rt.RESULTS / "early_warmup_gaps.json").read_text())
    assert (gaps["git_dirty"], gaps["n_storms"], gaps["n_starts"]) == (False, 49, 9554)
    assert sum(gaps["starts_by_minute"][11:15]) == 157
    used = {k: v["share_of_clear_time"] for k, v in gaps["use"].items()}
    assert (used["15 per_pass"], used["15 edge"]) == (0.442, 0.572)
    assert used["45 zone"] < used["60 zone"]
