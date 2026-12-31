"""A missing radiation feed as an alarm (DL-266): off by default, and it can only close."""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from astramesh.agents.agent import AgentSettings, SpacecraftAgent
from astramesh.agents.packets import Housekeeping, NavigationFix, RiskForecast, TrackOutlook
from astramesh.agents.supervisor import (
    NOMINAL,
    PROTECTIVE,
    SAFE,
    SCIENCE_MODES,
    Supervisor,
    SupervisorSettings,
)

S = 10**9
STEP = 10 * S
WAIT = 240  # steps, 40 min


def _update(s: Supervisor, k: int, rad: float | None, age: int, blind_clear: bool, clear: bool,
            **kw: Any) -> str:  # fmt: skip
    args: dict[str, Any] = {"battery_fraction": 0.9, "critical_flags": (), "forecast_enabled": True}
    s.update(k * STEP, risks={"radiation": rad, "navcomms": 0.0, "orbital": 0.0},
             track_clear=clear, feed_age_ns=age * STEP, blind_clear=blind_clear,
             **(args | kw))  # fmt: skip
    return s.mode


def _settings(**kw: Any) -> SupervisorSettings:
    return SupervisorSettings(missing_feed_ns=WAIT * STEP, **kw)


@pytest.mark.parametrize("per_pass", [False, True])
@pytest.mark.parametrize("warmup", [0, 90])
def test_it_only_closes_and_the_machine_beneath_is_the_recorded_one(
    per_pass: bool, warmup: int
) -> None:
    rng = random.Random(7)
    closed = 0
    for _ in range(12):
        kw: dict[str, Any] = {"per_pass": per_pass, "payload_warmup_ns": warmup * STEP}
        base, new = Supervisor(SupervisorSettings(**kw)), Supervisor(_settings(**kw))
        rad: float | None = 0.0
        age, blind, gone = 0, -(10**9), False
        for k in range(4000):
            if rng.random() < 0.004:
                gone = not gone
            if rng.random() < 0.01:
                rad = rng.choice([0.0, 0.4, 0.7, 1.2])
            age = age + 1 if gone or k % 30 else 0
            seen = None if age > 360 else rad
            wide, clear = (k // 50) % 3 == 0, (k // 40) % 2 == 0
            flags = ("x",) if rng.random() < 0.0003 else ()
            b = _update(base, k, seen, age, wide, clear, critical_flags=flags)
            n = _update(new, k, seen, age, wide, clear, critical_flags=flags)
            if age >= WAIT and not wide:
                blind = k
            hold = k - blind <= warmup and b in SCIENCE_MODES
            assert n == (PROTECTIVE if hold else b)
            closed += hold
        assert [x[1] for x in new.history] == [NOMINAL, *[x[2] for x in new.history]][:-1]
        assert all(x[1] != x[2] for x in new.history)
        assert new.history[-1][2] == new.mode
        assert all(a[0] <= b[0] for a, b in itertools.pairwise(new.history))
    assert closed > 100


def test_off_by_default_and_safe_is_never_touched() -> None:
    assert SupervisorSettings().missing_feed_ns is None
    plain, new = Supervisor(SupervisorSettings()), Supervisor(_settings())
    assert _update(plain, 0, 0.0, 10 * WAIT, False, False) == NOMINAL
    assert _update(new, 0, 0.0, WAIT - 1, False, False) == NOMINAL
    assert _update(new, 1, 0.0, WAIT, False, False) == PROTECTIVE
    assert new.history == [(STEP, NOMINAL, PROTECTIVE, "no_new_reading")]
    assert _update(new, 2, 0.0, WAIT, False, False, critical_flags=("bus",)) == SAFE
    assert _update(new, 3, 0.0, 0, True, True) == SAFE
    with pytest.raises(ValueError, match="missing_feed_ns"):
        SupervisorSettings(missing_feed_ns=0)


def _agent(**kw: Any) -> SpacecraftAgent:
    return SpacecraftAgent("sc00", (), AgentSettings(
        status_interval_ns=30 * S, status_lifetime_ns=60 * S, forecast_max_age_ns=3600 * S,
        supervisor=_settings(**kw)))  # fmt: skip


def _step(a: SpacecraftAgent, k: int, packet: tuple[float | None, int] | None,
          outlook: bool | None = False) -> str:  # fmt: skip
    t = k * STEP
    a.observe(NavigationFix(t, (7e6, 0.0, 0.0), (0.0, 7e3, 0.0), 1.0, 0.01))
    a.observe(Housekeeping(t, 80.0, 100.0, 0.0, 1000.0, ()))
    if outlook is not None:
        a.observe(TrackOutlook(t, outlook))
    if packet is not None:
        a.observe(RiskForecast(t, packet[0], 0.0, 0.0, packet[1] * STEP))
    a.payload_command(t, STEP, 0.1)
    return a.mode


@pytest.mark.parametrize("how", ["no packet", "the same reading again", "invalid readings"])
def test_the_agent_counts_from_the_last_new_valid_reading(how: str) -> None:
    a = _agent()
    assert _step(a, 0, (0.0, 0)) == NOMINAL
    for k in range(1, WAIT + 1):
        packet = {"no packet": None, "the same reading again": (0.0, 0),
                  "invalid readings": (None, k)}[how]  # fmt: skip
        mode = _step(a, k, packet)
        assert (mode == PROTECTIVE) == (k == WAIT)
    assert _step(a, WAIT + 1, None, outlook=True) in SCIENCE_MODES  # clear of the widest region
    assert _step(a, WAIT + 2, None, outlook=None) == PROTECTIVE  # an old outlook does not clear
    assert _step(a, WAIT + 3, (0.0, WAIT + 3)) in SCIENCE_MODES  # a new reading does


def test_a_feed_that_never_came_counts_from_the_start() -> None:
    a = SpacecraftAgent("sc00", (), AgentSettings(
        status_interval_ns=30 * S, status_lifetime_ns=60 * S, forecast_service=True,
        supervisor=_settings()))  # fmt: skip
    modes = [_step(a, k, None) for k in range(WAIT + 1)]
    assert modes.index(PROTECTIVE) == WAIT
