"""Per-pass protection (DL-170): the storm alarm is the recorded supervisor's; only what is
acted on while it is up depends on the own track. Off by default."""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from astramesh.agents.agent import AgentSettings, SpacecraftAgent
from astramesh.agents.packets import Housekeeping, RiskForecast
from astramesh.agents.supervisor import (
    NOMINAL,
    PROTECTIVE,
    RECOVERY,
    SAFE,
    SCIENCE_MODES,
    STORM_CLEAR,
    Supervisor,
    SupervisorSettings,
)

S = 10**9
STEP = 10 * S


def _update(s: Supervisor, k: int, rad: float | None, clear: bool, **kw: Any) -> str:
    args: dict[str, Any] = {"battery_fraction": 0.9, "critical_flags": (), "forecast_enabled": True}
    s.update(k * STEP, risks={"radiation": rad, "navcomms": 0.0, "orbital": 0.0},
             track_clear=clear, **(args | kw))  # fmt: skip
    return s.mode


def test_alarm_is_the_recorded_supervisor_and_history_names_acted_modes() -> None:
    rng = random.Random(4)
    for _ in range(20):
        base, new = Supervisor(SupervisorSettings()), Supervisor(SupervisorSettings(per_pass=True))
        rad: float | None = 0.0
        for k in range(1500):
            if rng.random() < 0.02:
                rad = rng.choice([0.0, 0.4, 0.7, 0.9, 1.2, None])
            clear = (k // 40) % 2 == 0
            flags = ("x",) if rng.random() < 0.0005 else ()
            b = _update(base, k, rad, clear, critical_flags=flags)
            n = _update(new, k, rad, clear, critical_flags=flags)
            want = STORM_CLEAR if clear and b in (PROTECTIVE, RECOVERY) else b
            assert n == want
        acted = [NOMINAL, *[x[2] for x in new.history]]
        assert [x[1] for x in new.history] == acted[:-1]  # each entry starts where the last ended
        assert all(x != y for x, y in itertools.pairwise(acted))
        assert acted[-1] == new.mode


def test_off_by_default_and_safe_is_never_cleared() -> None:
    s = Supervisor(SupervisorSettings())
    assert _update(s, 0, 2.0, True) == PROTECTIVE
    p = Supervisor(SupervisorSettings(per_pass=True))
    assert _update(p, 0, 2.0, True) == STORM_CLEAR
    assert p.allows_payload()
    assert p.accepts_tasks()
    assert _update(p, 1, 2.0, True, critical_flags=("bus",)) == SAFE
    assert _update(p, 2, 2.0, False) == SAFE


@pytest.mark.parametrize(("age", "want"), [(0, STORM_CLEAR), (1, PROTECTIVE)])
def test_an_old_track_input_does_not_clear(age: int, want: str) -> None:
    settings = AgentSettings(
        status_interval_ns=30 * S, status_lifetime_ns=60 * S, battery_reserve_fraction=0.2,
        supervisor=SupervisorSettings(per_pass=True),
    )  # fmt: skip
    a = SpacecraftAgent("sc00", ("sc01",), settings)
    a.observe(RiskForecast(0, 2.0, 0.0, 0.0, 0, True))
    a.observe(Housekeeping(age * STEP, 80.0, 100.0, 0.0, 1000.0, ()))
    a.payload_command(age * STEP, STEP, 0.1)
    assert a.mode == want
    assert (a.mode in SCIENCE_MODES) == (want == STORM_CLEAR)


def test_a_warm_up_delays_every_switch_on() -> None:
    warm = 5
    p = Supervisor(SupervisorSettings(per_pass=True, payload_warmup_ns=warm * STEP))
    assert _update(p, 0, 2.0, True) == STORM_CLEAR  # the payload was on: nothing to warm up
    for k in range(1, 4):
        assert _update(p, k, 2.0, False) == PROTECTIVE
    got = [_update(p, k, 2.0, True) for k in range(4, 4 + warm + 2)]
    assert got == [PROTECTIVE] * warm + [STORM_CLEAR] * 2
    _update(p, 20, 2.0, False)
    _update(p, 21, 2.0, True)
    _update(p, 22, 2.0, False)  # a clear moment that is too short starts again
    assert [_update(p, k, 2.0, True) for k in range(23, 29)] == [PROTECTIVE] * 5 + [STORM_CLEAR]


def test_a_warm_up_follows_the_recovery_of_the_baseline() -> None:
    def off_steps(warmup: int) -> int:
        s = Supervisor(SupervisorSettings(payload_warmup_ns=warmup * STEP))
        _update(s, 0, 2.0, False)
        return sum(_update(s, k, 0.0, False) != NOMINAL for k in range(1, 600))

    assert off_steps(90) == off_steps(0) + 90
