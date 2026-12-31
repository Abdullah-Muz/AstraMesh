"""The combined protection with faults (DL-261): the rule inside the simulation is the rule of the
replay, a spacecraft knows only what it has been given, and the marks follow from the tables."""

from __future__ import annotations

import sys
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import online_switching as on  # type: ignore[import-not-found,unused-ignore]
import together_faults as tf  # type: ignore[import-not-found,unused-ignore]

DAY, PASS, N, STEPS = 1000, 280, 4, 4000


class _BeltView(on.View):  # type: ignore[misc,unused-ignore]
    """``online_switching.View`` with a map that is closed at any time and a zone in alarms."""

    known: Any
    wide: Any

    def clear_runs(self, j: int, edge: float) -> tuple[list[int], list[int]]:
        n = len(self.allowed)
        ok = ~self.known[:n, j]
        if edge != np.inf:
            ok = (self.guard[:n, j] < edge) & ~self.wide[:n, j]
        e = np.flatnonzero(np.diff(np.concatenate(([0], ok.astype(int), [0]))))
        return e[::2].tolist(), e[1::2].tolist()

    def clear_until(self, k: int, j: int, alarm: bool, edge: float) -> int:
        end: int = super().clear_until(k, j, True, edge if alarm else np.inf)
        return end

    def later_today(self, k: int, j: int, edge: float) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = super().later_today(k, j, edge if self.alarm[k, j] else np.inf)
        return out


def _case(seed: int) -> Any:
    rng = np.random.default_rng(seed)
    t = np.arange(STEPS + 1)[:, None] + np.arange(N)[None, :]
    guard = np.abs(80.0 * np.sin(np.pi * t / PASS))
    edge = np.repeat(rng.uniform(50, 60, STEPS // 30 + 1), 30)[:STEPS]
    alarm = np.repeat(rng.random((STEPS // 400 + 1, N)) < 0.7, 400, axis=0)[:STEPS]
    known = np.repeat(rng.random((STEPS // 60 + 1, 1)) < 0.1, 60, axis=0)[: STEPS + 1] | (t < 0)
    wide = known | (np.repeat(rng.random((STEPS // 80 + 1, 1)) < 0.2, 80, axis=0)[: STEPS + 1])
    allowed = (~alarm | ((guard[:STEPS] < edge[:, None]) & ~wide[:STEPS])) & ~known[:STEPS]
    slots: list[list[tuple[int, int, int]]] = [[] for _ in range(N)]
    for i, a in enumerate(np.sort(rng.choice(np.arange(5, STEPS - 20), 60, replace=False))):
        for j in range(N):
            slots[j].append((i, int(a) - j, int(a) - j + 6))
    prio = rng.integers(1, 5, 60).tolist()
    v = _BeltView(allowed, allowed, alarm, edge, guard, slots, prio, DAY, 10, 3)
    v.known, v.wide = known, wide
    return v, tf.Tracks(guard, known, wide, slots, prio, STEPS, 10, DAY)


@pytest.mark.parametrize(("seed", "budget", "warmup"), [*product(range(4), (1, 4), (0, 90))])
def test_the_rule_on_board_is_that_of_the_replay(seed: int, budget: int, warmup: int) -> None:
    v, tr = _case(seed)
    heard = on.silence(STEPS, N, 0.3, seed)
    power, _, count = on.fly(v, tf.RULE, budget, warmup, heard)
    board = tf.Board("together", tr, tr.known, None, 5.0, 1.0, warmup)
    ones = [tf.Chooser(j, tr, tf.RULE, budget, warmup) for j in range(N)]
    mine = np.zeros_like(power)
    for k in range(STEPS):
        if k:
            board.heard[:] = heard[k - 1]
        for j, c in enumerate(ones):
            news = {q: r for q, r in board.news(j, k).items()}
            c.step(
                k, bool(v.allowed[k, j]), bool(v.alarm[k, j]), float(v.edge[k]), lambda n=news: n
            )
            mine[k, j] = c.since is not None
        for j, c in enumerate(ones):
            board.told[j][k] = (c.since, c.left, bool(v.alarm[k, j]))
    assert (mine == power).all()
    assert sum(c.count for c in ones) == count > 0


def test_the_edge_comes_from_the_reading_on_board() -> None:
    from astramesh.forecast.access import CutoffModel

    _, tr = _case(0)
    b = tf.Board("together", tr, tr.known, CutoffModel(), 5.0, 200.0, 90)
    for sym in (-400.0, -90.0, 0.0, 30.0):
        risk = max(-sym, 0.0) / 200.0  # as ``replay_risks`` gives it
        assert b.edge({"orbital": risk}) == pytest.approx(CutoffModel().cutoff_deg(sym) - 5.0)
    assert b.edge({}) == b.edge({"orbital": None}) == CutoffModel().cutoff_deg(None) - 5.0


def test_old_news_of_a_peer_is_no_news() -> None:
    _, tr = _case(0)
    b = tf.Board("together", tr, tr.known, None, 5.0, 1.0, 90)
    b.told[1][100], b.heard[0, 1] = (40, 3, True), 100
    assert b.news(0, 101)[1] == b.news(0, 106)[1] == (40, 3, True)
    assert b.news(0, 107)[1] == b.news(0, 101)[2] == (None, 0, False)


def test_only_the_magnetic_reading_fails() -> None:
    ser = SimpleNamespace(indices=lambda t: (-float(t), float(t)), start=5)
    late = tf.Reading(ser, tf.Fault("sym", value=3), 0)
    assert late.indices(10 * 10**9) == (-7e9, 1e10)
    stuck = tf.Reading(ser, tf.Fault("sym", start=0), 4)
    assert stuck.indices(3) == (-3.0, 3.0)
    assert stuck.indices(9) == (-4.0, 9.0)
    assert stuck.start == 5


def test_power_includes_the_restart() -> None:
    _, tr = _case(0)
    b = tf.Board("per_pass", tr, tr.known, None, 5.0, 1.0, 90)
    b.ready[:50, 0] = b.ready[300:400, 0] = True
    p = tf.powered(b)[:, 0]
    assert p.sum() == 50 + 100 + 90
    assert p[210]
    assert not p[209]


def test_only_building_storms() -> None:
    for storm in ("20010814", "20240510", "20230717"):
        with pytest.raises(PermissionError):
            tf.load(storm)


def test_a_feed_that_is_gone_counts_as_an_alarm_only_with_the_repair() -> None:
    from astramesh.agents.supervisor import STORM_WATCH, SupervisorSettings
    from astramesh.forecast.access import CutoffModel

    _, tr = _case(0)
    tr.known[:], tr.wide[:] = False, False
    tr.guard[:], tr.guard[200:] = 70.0, 40.0
    modes = {}
    for arm in ("per_pass", tf.REPAIRED):
        b = tf.Board(arm, tr, tr.known, CutoffModel(), 5.0, 200.0, 0)
        shells = [b.make(SupervisorSettings(per_pass=True)) for _ in range(N)]
        for k in range(300):
            risks = {"radiation": 0.1, "navcomms": 0.1, "orbital": 0.1} if k < 100 else {}
            shells[0].update(k * 10**10, battery_fraction=1.0, critical_flags=(), risks=risks,
                             forecast_enabled=True, track_clear=False)  # fmt: skip
        modes[arm] = shells[0].mode, b.alarm[:, 0], b.ready[:, 0]
    assert modes["per_pass"][0] == STORM_WATCH
    assert modes["per_pass"][2][:300].all()  # the weakness: it works on without knowing
    alarm, ready = modes[tf.REPAIRED][1:]
    assert not alarm[:160].any()
    assert alarm[160:300].all()
    assert ready[:160].all()
    assert not ready[160:200].any()  # its own track says where protons can come


def test_the_storms_judged_are_not_those_tried() -> None:
    names = tf.judged()
    assert len(names) == 13
    assert not set(names) & set(tf.TRIED)
    assert set(tf.FULL_STORMS) <= set(names)
    assert all(not on.is_test(s) and int(s[:4]) <= 2014 for s in names)


def _row(storm: str, fault: str, arm: str, possible: int, danger: int) -> dict[str, Any]:
    zero = dict.fromkeys(("danger_ready_s", "map_ready_s", "zone_ready_s", "switch_ons"), 0)
    return {"storm": storm, "fault": fault, "arm": arm, "possible": possible, "quiet": 1000,
            "danger_powered_s": danger, "most_a_day": 2, **zero}  # fmt: skip


def test_each_mark_can_fail() -> None:
    rows = []
    for storm, f in product(("a", "b"), tf.FAULTS):
        rows += [_row(storm, f, "baseline", 400, 100), _row(storm, f, "per_pass", 510, 100),
                 _row(storm, f, "together", 500, 0)]  # fmt: skip
        if f == "none" or f in tf.FEED:
            rows.append(_row(storm, f, tf.REPAIRED, 500, 0))
    full = [{"storm": "a", "fault": f, "arm": a, "utility": u, "replay_possible": 500,
             "quiet": 1000, "map_observed_s": 0, "not_ready_s": 0}
            for f, a, u in (("none", "together", 500), ("payload dead", "together", 450),
                            ("payload dead", "baseline", 400))]  # fmt: skip

    def judge() -> dict[str, Any]:
        out: dict[str, Any] = tf.marks(tf.table(rows), full)
        return {k: out[k] for k in "DAGFRC"}

    assert all(judge().values())
    at = {(r["storm"], r["fault"], r["arm"]): r for r in rows}
    for mark, key, what, value in (
        ("D", ("a", "lost", "together"), "danger_powered_s", 161),
        ("G", ("a", "lost", "together"), "possible", 389),
        ("F", ("a", "lost", "together"), "possible", 470),
        ("A", ("b", "feed late", "together"), "danger_powered_s", 1202),
        ("R", ("b", "feed gone before", tf.REPAIRED), "danger_powered_s", 61),
        ("R", ("b", "feed gone in alarm", tf.REPAIRED), "possible", 449),
    ):
        old = at[key][what]
        at[key][what] = value
        assert not judge()[mark], mark
        at[key][what] = old
    full[1]["utility"] = 400
    assert not judge()["C"]
