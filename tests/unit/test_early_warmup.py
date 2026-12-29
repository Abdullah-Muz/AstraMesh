"""Warm-up ahead of a clear track (DL-220): when it may start, and what the supervisor does."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from astramesh.agents.supervisor import PROTECTIVE, STORM_CLEAR, Supervisor, SupervisorSettings
from astramesh.forecast.access import EarlyWarmup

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
