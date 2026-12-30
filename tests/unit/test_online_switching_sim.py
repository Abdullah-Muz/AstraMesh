"""What was added after DL-235: the rule in the simulator, and turns fixed for lost contact."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

from astramesh.agents.supervisor import Supervisor, SupervisorSettings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import online_switching_fallback as fb  # type: ignore[import-not-found,unused-ignore]
import online_switching_hours as hours  # type: ignore[import-not-found,unused-ignore]
import online_switching_sim as sim  # type: ignore[import-not-found,unused-ignore]

STEP = 10 * 10**9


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
