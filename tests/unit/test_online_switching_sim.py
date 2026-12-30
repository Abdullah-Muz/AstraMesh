"""What was added after DL-235: the rule in the simulator, and turns fixed for lost contact."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest

from astramesh.agents.supervisor import Supervisor, SupervisorSettings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import online_switching_fallback as fb  # type: ignore[import-not-found,unused-ignore]
import online_switching_hours as hours  # type: ignore[import-not-found,unused-ignore]
import online_switching_sim as sim  # type: ignore[import-not-found,unused-ignore]

STEP = 10 * 10**9
RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"


def test_the_wrapped_supervisor_only_keeps_a_payload_off_longer() -> None:
    steps, rng = 6000, np.random.default_rng(1)
    risk = np.repeat(rng.choice([0.0, 0.7, 2.0], steps // 300, p=[0.5, 0.2, 0.3]), 300)
    clear = np.repeat(rng.random(steps // 100) < 0.5, 100)
    ready = np.repeat(rng.random((steps // 40, 2)) < 0.6, 40, axis=0)
    settings = SupervisorSettings(per_pass=True)
    plain = Supervisor(settings)
    make = sim.powered_supervisor(np.column_stack((np.ones(steps, dtype=bool), ready[:, 1])), STEP)
    free, bound = make(settings), make(settings)
    seen = set()
    for k in range(steps):
        for s in (plain, free, bound):
            s.update(k * STEP, battery_fraction=1.0, critical_flags=(), forecast_enabled=True,
                     risks={"radiation": float(risk[k]), "navcomms": 0.0, "orbital": 0.0},
                     track_clear=bool(clear[k]))  # fmt: skip
        assert free.mode == plain.mode
        assert bound.allows_payload() == (plain.allows_payload() and bool(ready[k, 1]))
        seen.add(plain.mode)
    assert {"NOMINAL", "PROTECTIVE", "STORM_CLEAR"} <= seen
    assert free.history == plain.history
    assert all(a[2] == b[1] for a, b in zip(bound.history, bound.history[1:], strict=False))


def test_only_building_storms_are_simulated() -> None:
    assert not any(sim.on.is_test(s) for s, _, _ in sim.JOBS)


def test_fixed_turns_give_every_pass_to_one_spacecraft() -> None:
    t = np.arange(5000)[:, None] + np.arange(4)[None, :]
    guard = np.abs(80.0 * np.sin(np.pi * t / 280))
    n = fb.passes(guard)
    assert (np.diff(n[:, 0]) >= 0).all()
    assert n[-1, 0] == 5000 // 280 + (5000 % 280 > 140)
    alarm = np.ones((5000, 4), dtype=bool)
    alarm[4000:, 3] = False
    allowed = (guard < 55) | ~alarm
    v = fb.on.View(allowed, allowed, alarm, np.full(5000, 55.0), guard, [[]] * 4, [], 8640, 10, 3)
    turns = fb.fixed_turns(v)
    assert not (turns.allowed & ~allowed).any()
    assert turns.allowed[4000:, 3].all()  # no alarm, no turns
    clear = guard[:4000].max(axis=1) < 55
    assert (turns.allowed[:4000][clear].sum(axis=1) == 1).all()
    with pytest.raises(PermissionError, match="test storm"):
        fb.one("20010401")


def test_switch_ons_are_used_up_until_the_day_ends() -> None:
    power = np.array([1, 0, 1, 1, 0, 1, 0, 0, 0, 1, 0, 0], dtype=bool)[:, None]
    assert hours.spent(power, 8, 2)[:, 0].tolist() == [False] * 5 + [True] * 3 + [False] * 4


def _meta(name: str) -> dict[str, Any]:
    path = RESULTS / f"online_switching_{name}_meta.json"
    return cast(dict[str, Any], json.loads(path.read_text()))


def test_recorded_simulations_need_the_planner_to_know_the_powered_payload() -> None:
    with (RESULTS / "online_switching_sim.csv").open(newline="") as f:
        rows = {(r["storm"], r["case"], int(r["warmup_s"])): r for r in csv.DictReader(f)}
    assert len(rows) == 6
    made = {k: int(r["made_by_powered_payload"]) for k, r in rows.items()}
    possible = {k: int(r["rule_science"]) for k, r in rows.items()}
    assert (made["20041105", "not told", 0], made["20120121", "not told", 0]) == (542, 426)
    assert min(made[k] / possible[k] for k in rows if k[1] == "told") >= 0.986
    assert {r["n_duplicates"] for r in rows.values()} == {"0"}


def test_recorded_naive_loses_its_hours_with_no_switch_ons_left() -> None:
    mean = _meta("hours")["mean_hours_per_storm"]["test|0|naive|4"]
    assert mean["team_won_h"] == 6.9
    assert mean["team_lost_h"] == mean["team_lost_none_left_h"] == 11.6


def test_recorded_fixed_turns_are_from_building_storms_only() -> None:
    with (RESULTS / "online_switching_fallback.csv").open(newline="") as f:
        storms = {r["storm"] for r in csv.DictReader(f)}
    assert len(storms) == 28
    assert all(int(s[:4]) % 2 == 0 for s in storms)
    share = {k: v["share_of_gain"] for k, v in _meta("fallback")["cases"].items()}
    assert [share[k] for k in ("science|0|4", "science|15|4", "team|0|8", "team|15|8")] == [
        0.989, 0.98, 0.969, 0.96]  # fmt: skip


def test_recorded_worst_storms_lose_after_a_returning_alarm() -> None:
    for case in _meta("worst")["cases"]:
        alarm = case["alarm_h"][case["highest_limit"]]
        start, end = max(case["team_off_where_baseline_on_h"], key=lambda x: x[1] - x[0])
        day = 24 * (start // 24)
        assert sum(day < b <= start for _, b in alarm) >= 2  # the alarm had ended twice that day
        assert end - start > 2
