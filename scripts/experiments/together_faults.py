"""What happens to the combined protection when something fails? (DL-261)

*Combined protection:* today's per-pass rule with the belt map and the wider zone in alarms, a
restart of 15 min after every switch-off, a fifth of the limits (20 / 20 / 10 / 40 pfu), and on top
at most 4 switch-ons a day that the spacecraft choose themselves (``RULE``).

*Three arms, each with the same fault:* ``baseline``, the conventional shutdown with the belt map;
``per_pass``, today's rule with map and zone and as many switch-ons as it likes; ``together``.

*The rule decides inside the running simulation.* ``Shell`` stands between the agent and its
supervisor and lets the supervisor run unchanged. ``Chooser`` is the rule of ``online_switching``
for one spacecraft, step by step, from what this spacecraft has:

* its own alarm and the clear track that the supervisor was told;
* the edge of the danger zone, worked out from the magnetic reading in its own risk input, so a
  stuck or late reading misleads the rule and the supervisor alike;
* its peers' last reports. A report travels with every message of the simulator that is accepted,
  and is lost, cut or silent with it. One older than 60 s no longer counts.

*A repair* (``REPAIRED``), tried on the two faults of the feed: no radiation input for 10 min counts
as an alarm, with the edge of the danger zone where it is taken without any magnetic reading.

A payload that is held off is reported as off for protection, so that its spacecraft makes no bids
(``online_switching_sim``). Nothing in ``src/`` changes.

*Faults* (``FAULTS``), all through the simulator's own fault schedule and network model, except the
magnetic reading, which the simulator cannot fail alone: there the series that it reads is wrapped.
Onset is the first alarm of the storm on any spacecraft without a fault.

*Replay* (13 storms): the same shells and choosers on the same inputs, without planner and
messages; reports are lost at random. *Full simulations* (``--full``, 2 of these storms) show what
the replay cannot: who takes over an observation. Storms: every second of the large ones of even
years, without the two on which the marks were set.

*Marks, set on the storms of November 2004 and January 2012, which are not judged:*

 D  Danger: with each fault, on no storm is the power on in danger more than 60 s longer than with
    the conventional shutdown and the same fault (all four spacecraft together).
 A  Danger, in itself: no fault adds more than 600 s of it per storm on the mean.
 G  Science: with each fault at least half of the gain over the conventional shutdown is left, and
    no storm is more than 0.01 of a quiet week below it.
 F  Not more fragile: no fault costs the combination a larger share of its science than it costs
    the conventional shutdown of its own, by more than 0.02.
 R  The repair: with a feed that is gone, on no storm more than 60 s more danger than without the
    fault, and at least 0.95 of the science without the fault.
 C  In every simulation nothing is observed with a payload that is not ready or in the closed map,
    and the science is within 0.02 of a quiet week of the replay's. With a dead payload the replay
    is only an upper bound; there the combination must keep more than the conventional shutdown.

    uv run python scripts/experiments/together_faults.py --out <dir> --workers 4
    uv run python scripts/experiments/together_faults.py --out <dir> --full --workers 4
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from bisect import bisect_left
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import low_limit_belt as st
import online_switching as on
import past_storms_comparison as ps
import wider_zone_full as wzf
from resumable import provenance, run_jobs

from astramesh.agents.supervisor import (
    NOMINAL,
    PROTECTIVE,
    RECOVERY,
    SAFE,
    SCIENCE_MODES,
    STORM_CLEAR,
    Supervisor,
)

RULE = on.Rule(due=True, shared=True, best=True, owed=True)
BUDGET, WARMUP_MIN = 4, 15
ARMS = ("baseline", "per_pass", "together")
REPAIRED = "watched"
BLIND_S = 600  # as ``invalid_to_watch_s``: after that the supervisor itself calls the feed invalid
TRIED = ("20041105", "20120121")  # used to set the marks, so not judged
HOUR = 3600
LOST = "sc03"  # the highest limit: its alarm is the shortest and it brings the most
Row = dict[str, Any]


@dataclass(frozen=True)
class Fault:
    """``kind`` is a fault type of the simulator, or ``loss`` (network) or ``sym`` (the magnetic
    reading). Times in seconds from the onset; ``None``: from the start or to the end."""

    kind: str
    spacecraft: tuple[str, ...] = ()
    start: int | None = None
    end: int | None = None
    value: float = 0.0  # loss, delay [s]; sym: delay [s], or stuck if 0


EVERY = ("sc00", "sc01", "sc02", "sc03")
FAULTS: dict[str, Fault | None] = {
    "none": None,
    "lost": Fault("unavailable", (LOST,), 0),
    "payload dead": Fault("payload_degraded", (LOST,), 0),
    "loss 30 %": Fault("loss", value=0.3),
    "no contact": Fault("comms_outage", EVERY, 0),
    "feed gone before": Fault("forecast_outage", EVERY, -2 * HOUR, 22 * HOUR),
    "feed gone in alarm": Fault("forecast_outage", EVERY, 6 * HOUR, 30 * HOUR),
    "feed late": Fault("forecast_delay", EVERY, value=45 * 60),
    "reading late": Fault("sym", value=HOUR),
    "reading stuck": Fault("sym", start=0),
}


# -- the rule on board ------------------------------------------------------------------------
@dataclass
class Tracks:
    """What orbit prediction gives, the same for all: valid under every fault."""

    guard: np.ndarray  # highest invariant latitude within the guard time, by step and spacecraft
    known: np.ndarray  # closed by the belt map
    wide: np.ndarray  # closed by map or zone in an alarm
    slots: list[list[tuple[int, int, int]]]
    prio: list[int]
    steps: int
    step_s: int
    per_day: int
    _clear: dict[tuple[int, float], tuple[list[int], list[int]]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.first = [[a for _, a, _ in own] for own in self.slots]
        self.where: dict[int, dict[int, tuple[int, int, int]]] = {}
        for j, own in enumerate(self.slots):
            for x in own:
                self.where.setdefault(x[0], {})[j] = x

    def runs(self, j: int, alarm: bool, edge: float) -> tuple[list[int], list[int]]:
        key = (j, edge if alarm else np.inf)
        if key not in self._clear:
            n = self.steps
            ok = ~self.known[:n, j]
            if alarm:
                ok = (self.guard[:n, j] < edge) & ~self.wide[:n, j]
            e = np.flatnonzero(np.diff(np.concatenate(([0], ok.astype(int), [0]))))
            self._clear[key] = (e[::2].tolist(), e[1::2].tolist())
        return self._clear[key]

    def until(self, k: int, j: int, alarm: bool, edge: float) -> int:
        """Predicted end of the present clear stretch."""
        starts, ends = self.runs(j, alarm, edge)
        r = bisect_left(ends, k + 1)
        return ends[r] if r < len(ends) and starts[r] <= k else k

    def later_today(self, k: int, j: int, alarm: bool, edge: float) -> list[tuple[int, int]]:
        starts, ends = self.runs(j, alarm, edge)
        a = bisect_left(starts, k + 1)
        b = bisect_left(starts, (k // self.per_day + 1) * self.per_day)
        return list(zip(starts[a:b], ends[a:b], strict=True))


Report = tuple[int | None, int, bool]  # powered since, switch-ons left, alarm


@dataclass
class Chooser:
    """``online_switching.fly`` for one spacecraft (rules with ``due`` and ``shared``)."""

    j: int
    tr: Tracks
    rule: on.Rule
    budget: int
    warmup: int  # steps
    n: int = 4
    since: int | None = None
    free: int | None = None
    count: int = 0

    def __post_init__(self) -> None:
        if not (self.rule.due and self.rule.shared) or self.rule.keep or self.rule.ends:
            raise ValueError("only due and shared rules, without keep or ends")
        self.left = self.budget
        self.day = 0
        self.wait = on.TURN_WAIT_S // self.tr.step_s
        self.lead = self.wait * (self.n - 1)

    def step(self, k: int, may: bool, alarm: bool, edge: float,
             news: Callable[[], dict[int, Report]]) -> None:  # fmt: skip
        while self.day < k // self.tr.per_day:
            self.day += 1
            self.left = self.budget + min(self.left, 0)
        if k == 0:
            self.since = -self.warmup if may else None
        if not may:
            self.since = self.free = None
        elif self.since is None and (self.left > 0 or (self.rule.owed and not alarm)):
            ahead = self._turn(k, alarm, edge, news)
            if ahead is None:
                self.free = None
                return
            if self.free is None:
                self.free = k
            if k >= self.free + self.wait * ahead:
                self.since, self.free = k, None
                self.left -= 1
                self.count += 1

    def _open(self, j: int, k: int, end: int, peers: list[tuple[int, int, int]]
              ) -> list[tuple[int, int, int]]:  # fmt: skip
        out, tr = [], self.tr
        for x in tr.slots[j][bisect_left(tr.first[j], k + self.warmup) :]:
            if x[1] >= end:
                break
            theirs = tr.where[x[0]]
            if x[2] <= end and not any(q in theirs and a <= theirs[q][1] and theirs[q][2] <= b
                                       for q, a, b in peers):  # fmt: skip
                out.append(x)
        return out

    def _turn(self, k: int, alarm: bool, edge: float, news: Callable[[], dict[int, Report]]
              ) -> int | None:  # fmt: skip
        """How many peers go first if this one should switch on now; None if it should not."""
        j, tr = self.j, self.tr
        at = bisect_left(tr.first[j], k + self.warmup)
        if at == len(tr.first[j]) or tr.first[j][at] - self.warmup - self.lead > k:
            return None
        end, told = tr.until(k, j, alarm, edge), news()
        peers = [(q, s + self.warmup, tr.until(k, q, a, edge)) for q, (s, _, a) in told.items()
                 if s is not None]  # fmt: skip
        tasks = self._open(j, k, end, peers)
        if not tasks or tasks[0][1] - self.warmup - self.lead > k:
            return None
        if self.rule.best and (alarm or not self.rule.owed):
            pool = self.left + sum(max(x, 0) for _, x, _ in told.values())
            worth = sum(tr.prio[i] for i, _, _ in tasks)
            others = [sum(tr.prio[i] for i, _, _ in self._open(j, a, b, peers))
                      for a, b in tr.later_today(k, j, alarm, edge)]  # fmt: skip
            if sum(x > worth for x in others) >= max(pool, 1):
                return None
        return sum(x > self.left or (x == self.left and q < j)
                   for q, (_, x, _) in told.items() if x > 0)  # fmt: skip


@dataclass
class Board:
    """What all shells of one run share: the arm, the masks and the record. A spacecraft reads of a
    peer only the report of the last step that it has ``heard``."""

    arm: str
    tr: Tracks
    held: np.ndarray  # closed by the map now or within the restart time
    cut: Any  # CutoffModel
    margin_deg: float
    sym_scale: float  # nT for a risk of 1
    warmup: int
    n: int = 4

    def __post_init__(self) -> None:
        shape = (self.tr.steps, self.n)
        self.power, self.ready, self.alarm = (np.zeros(shape, dtype=bool) for _ in range(3))
        self.told: list[dict[int, Report]] = [{} for _ in range(self.n)]
        self.heard = np.full((self.n, self.n), -1, dtype=np.int64)
        self.made: list[Shell] = []
        self.step_ns = self.tr.step_s * 10**9

    def news(self, j: int, k: int) -> dict[int, Report]:
        out = {}
        expiry = on.EXPIRY_S // self.tr.step_s
        for q in range(self.n):
            if q != j:
                h = int(self.heard[j, q])
                fresh = h >= 0 and k - h <= expiry
                out[q] = self.told[q][h] if fresh else (None, 0, False)
        return out

    def edge(self, risks: Any) -> float:
        """The clear edge from the magnetic reading that this spacecraft has been given."""
        x = risks.get("orbital")
        reading = None if x is None else -float(x) * self.sym_scale
        return float(self.cut.cutoff_deg(reading)) - self.margin_deg

    def make(self, settings: Any) -> Shell:
        self.made.append(Shell(self, len(self.made), settings))
        return self.made[-1]


class Shell:
    """In the agent's place of ``Supervisor``: that one runs inside, unchanged, and the payload is
    on only where it and the arm allow it. A twin without a restart time runs beside it. As in
    ``online_switching.view`` the power may be on where either of the two allows it, and the payload
    is ready only where the first does: the difference is the restart at the end of an alarm."""

    def __init__(self, board: Board, j: int, settings: Any) -> None:
        self.inner, self.board, self.j = Supervisor(settings), board, j
        self.twin = Supervisor(replace(settings, payload_warmup_ns=0))
        self.mode, self.notes = NOMINAL, self.inner.notes
        self.history: list[tuple[int, str, str, str]] = []
        self.off = False
        self.last = -1
        self.blind_since: int | None = None
        self.choose: Chooser | None = None
        if board.arm in ("together", REPAIRED):
            self.choose = Chooser(j, board.tr, RULE, BUDGET, board.warmup, board.n)

    def allows_payload(self) -> bool:
        return self.mode in SCIENCE_MODES

    def warming(self) -> bool:
        return False  # only used with the early warm-up

    def _blind(self, k: int, risks: Any) -> bool:
        """The repair acts: no radiation input for too long."""
        if risks.get("radiation") is not None:
            self.blind_since = None
        elif self.blind_since is None:
            self.blind_since = k
        return (self.board.arm == REPAIRED and self.blind_since is not None
                and (k - self.blind_since) * self.board.tr.step_s >= BLIND_S)  # fmt: skip

    def update(self, now_ns: int, **inputs: Any) -> None:
        b, j, inner, twin = self.board, self.j, self.inner, self.twin
        k, n = now_ns // b.step_ns, len(inner.history)
        inner.update(now_ns, **inputs)
        twin.update(now_ns, **inputs)
        if k >= b.tr.steps:
            return
        works = inner.mode in SCIENCE_MODES
        may = works or twin.mode in SCIENCE_MODES
        blind = self._blind(k, inputs["risks"])
        if self.choose is None:
            alarm = (inner._alarm or inner.mode) in (PROTECTIVE, RECOVERY)
            ready = works and not bool(b.held[k, j])
            b.power[k, j] = may and not bool(b.tr.known[k, j])
        else:
            alarm = (twin._alarm or twin.mode) in (PROTECTIVE, RECOVERY)
            if blind:  # no feed counts as an alarm, with the edge as for no magnetic reading
                alarm = True
                may = inner.mode != SAFE and not bool(b.tr.wide[k, j]) and bool(
                    b.tr.guard[k, j] < b.edge({}))  # fmt: skip
            c = self.choose
            if self.last != k - 1:  # it was down in between, and so was its payload
                c.since = c.free = None
            c.step(k, may and not bool(b.tr.known[k, j]), alarm, b.edge(inputs["risks"]),
                   lambda: b.news(j, k))  # fmt: skip
            ready = c.since is not None and k - c.since >= b.warmup
            ready = ready and (blind or (works and not bool(b.held[k, j])))
            b.told[j][k] = (c.since, c.left, alarm)
            b.told[j].pop(k - 20, None)
            b.power[k, j] = c.since is not None
        self.last = k
        b.ready[k, j], b.alarm[k, j] = ready, alarm
        off, was, acted = blind or (works and not ready), self.off, self.mode
        self.off, self.mode = off, PROTECTIVE if off else inner.mode
        if blind and ready:
            self.mode = STORM_CLEAR
        if not (off or was):
            self.history += inner.history[n:]
        elif self.mode != acted:
            why = inner.history[-1][3] if len(inner.history) > n else "payload_power"
            self.history.append((now_ns, acted, self.mode, why))


# -- one storm --------------------------------------------------------------------------------
@dataclass
class Storm:
    name: str
    sc: Any
    tr: Tracks
    hot: np.ndarray  # protons at or above the limit on the track, by step and spacecraft
    limits: np.ndarray
    onset_s: int
    alarm: np.ndarray  # without a fault


def raw_config(storm: str, arm: str, fault: Fault | None, onset_s: int) -> dict[str, Any]:
    """The recorded configuration of the zone runs, with the restart time and the fault."""
    raw = (st.full_config(storm, arm) if arm == "baseline"
           else wzf.config(storm, "alarm", "per_pass"))  # fmt: skip
    raw.setdefault("supervisor", {})["payload_warmup_s"] = 60.0 * WARMUP_MIN
    raw["scenario_id"] += f"_{arm}"
    if fault is None or fault.kind == "sym":
        return raw
    if fault.kind == "loss":
        raw["network"]["loss_probability"] = fault.value
        return raw
    f: dict[str, Any] = {
        "fault_id": "F1", "type": fault.kind, "spacecraft": list(fault.spacecraft),
        "start_s": 0.0 if fault.start is None else float(max(onset_s + fault.start, 0)),
        "cause": "injected (DL-261)", "observability": "effects_only",
        "consequences": "see DL-261",
    }  # fmt: skip
    if fault.end is not None:
        f["end_s"] = float(onset_s + fault.end)
    if fault.kind == "forecast_delay":
        f["delay_s"] = fault.value
    raw["faults"] = [f]
    return raw


class Reading:
    """A storm series whose magnetic reading fails for the spacecraft; the truth does not."""

    def __init__(self, ser: Any, fault: Fault, onset_unix_ns: int) -> None:
        self._ser, self._late = ser, int(fault.value) * 10**9
        self._stuck = onset_unix_ns if fault.value == 0 else None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._ser, name)

    def indices(self, t_unix_ns: int) -> tuple[float | None, float | None]:
        t = t_unix_ns - self._late if self._stuck is None else min(t_unix_ns, self._stuck)
        return self._ser.indices(t)[0], self._ser.indices(t_unix_ns)[1]


def as_read(ser: Any, fault: Fault | None, sc: Any, onset_s: int) -> Any:
    if fault is None or fault.kind != "sym":
        return ser
    return Reading(ser, fault, sc.t[0] + onset_s * 10**9)


def load(storm: str) -> Storm:
    if storm not in building():
        raise PermissionError(f"{storm} is not a building storm")
    sc = on.scene(storm)
    from astramesh.core.config import parse_scenario
    from astramesh.scenarios.nominal_operations import _radiation_belt

    cfg: Any = parse_scenario(raw_config(storm, "per_pass", None, 0))
    belt = _radiation_belt(cfg, sc.geo.r_itrs)
    assert belt is not None
    assert belt.alarm is not None
    tasks, slots = on.fixed_slots(sc)
    steps = len(sc.t) - 1
    tr = Tracks(sc.guard, belt.closed, belt.alarm, slots, [t.priority for t in tasks], steps,
                sc.step_s, 86400 // sc.step_s)  # fmt: skip
    limits = np.array([cfg.environment.replay.tolerance_pfu(j) for j in range(sc.lam.shape[1])])
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    hot = ((flux[:, None] >= limits) & (sc.lam >= sc.true[:, None]))[:steps]
    s = Storm(storm, sc, tr, hot, limits, 0, np.zeros_like(hot))
    s.alarm = replay(s, "baseline", None).alarm
    if not s.alarm.any():
        raise ValueError(f"{storm}: no alarm")
    s.onset_s = int(np.argmax(s.alarm.any(axis=1))) * sc.step_s
    return s


def board(s: Storm, arm: str) -> Board:
    q = 60 * WARMUP_MIN // s.sc.step_s
    return Board(arm, s.tr, st.held(s.tr.known, q), s.sc.cut, s.sc.pp.margin_deg,
                 s.sc.rp.orbital_tolerance_nt, q, s.sc.lam.shape[1])  # fmt: skip


def replay(s: Storm, arm: str, fault: Fault | None) -> Board:
    """The shells on the inputs that the simulator would give them. No planner and no messages."""
    from astramesh.core.config import parse_scenario
    from astramesh.scenarios.nominal_operations import (
        fault_schedule,
        replay_risks,
        supervisor_settings,
    )

    sc, b = s.sc, board(s, arm)
    cfg: Any = parse_scenario(raw_config(s.name, arm, fault, s.onset_s))
    faults = fault_schedule(cfg, list(EVERY))
    ser = as_read(sc.ser, fault, sc, s.onset_s)
    settings, age = supervisor_settings(cfg), int(cfg.environment.replay.forecast_max_age_s * 1e9)
    shells = [b.make(settings) for _ in range(b.n)]
    loss = cfg.network.loss_probability
    got = np.random.default_rng([261, int(s.name)]).random((s.tr.steps, b.n, b.n)) >= loss
    per_pass, zone = arm != "baseline", s.tr.wide
    last: list[tuple[int | None, dict[str, float | None]] | None] = [None] * b.n
    none = dict.fromkeys(("radiation", "navcomms", "orbital"))
    given: dict[tuple[int, int], tuple[float | None, float | None, float | None, float]] = {}
    for k in range(s.tr.steps):
        t = k * b.step_ns
        for j, a in enumerate(EVERY):
            if faults and faults.unavailable(a, t):
                continue
            clear = False
            if not faults or faults.forecast_delivered(a, t):
                tu = sc.t[k] - (faults.forecast_delay_ns(a, t) if faults else 0)
                at = (
                    (tu - ser.start_ns - ser.latency_ns) // ser.step_ns,
                    j,
                )  # one record, one answer
                if at not in given:
                    given[at] = (*replay_risks(cfg, ser, tu, j),
                                 sc.cut.cutoff_deg(ser.indices(tu)[0]))  # fmt: skip
                rad, nav, orb, edge = given[at]
                if rad is not None and sc.ahead[k, j] < edge:
                    rad = 0.0
                clear = bool(per_pass and sc.guard[k, j] < edge - sc.pp.margin_deg
                             and not zone[k, j])  # fmt: skip
                last[j] = ser.issued_ns(tu), {"radiation": rad, "navcomms": nav, "orbital": orb}
            now = last[j]
            risks: Any = {} if now is None else now[1]
            if now is not None and now[0] is not None and sc.t[k] - now[0] > age:
                risks = none
            shells[j].update(t, battery_fraction=1.0, critical_flags=(), risks=risks,
                             forecast_enabled=True, track_clear=clear)  # fmt: skip
        for q, a in enumerate(EVERY):  # the reports of this step, used from the next one on
            if not faults or faults.radio_up(a, t):
                for j, r in enumerate(EVERY):
                    if j != q and got[k, j, q] and (not faults or faults.radio_up(r, t)):
                        b.heard[j, q] = k
    return b


@contextmanager
def built_in(s: Storm, b: Board, fault: Fault | None) -> Iterator[None]:
    """The simulator with the shells, the ears and the faulty reading in place."""
    import astramesh.agents.agent as agent_module
    import astramesh.scenarios.nominal_operations as ops

    class Agent(ops.SpacecraftAgent):  # type: ignore[misc,name-defined,unused-ignore]
        def _accept(self, d: Any) -> None:
            super()._accept(d)
            j, q = EVERY.index(self.agent_id), EVERY.index(d.message.sender)
            b.heard[j, q] = max(b.heard[j, q], d.message.created_ns // b.step_ns)

    class Series:
        @staticmethod
        def load(path: str, sha256: str) -> Any:
            return as_read(kept[2].load(path, sha256), fault, s.sc, s.onset_s)

    kept = agent_module.Supervisor, ops.SpacecraftAgent, ops.StormSeries
    patched: Any = (b.make, Agent, Series)
    agent_module.Supervisor, ops.SpacecraftAgent, ops.StormSeries = patched
    try:
        yield
    finally:
        agent_module.Supervisor, ops.SpacecraftAgent, ops.StormSeries = kept


def simulate(s: Storm, arm: str, fault: Fault | None) -> tuple[Board, Any, str]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(raw_config(s.name, arm, fault, s.onset_s))
    assert isinstance(cfg, NominalOperationsScenario)
    b = board(s, arm)
    with built_in(s, b, fault):
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                     keep_trace=False)  # fmt: skip
    return b, run, cfg.config_hash()


# -- what is counted --------------------------------------------------------------------------
def powered(b: Board) -> np.ndarray:
    """Steps with the power on, restart included. The conventional shutdown restarts so that the
    payload is ready when it lets it work."""
    if b.arm != "baseline":
        return b.power
    out = b.ready.copy()
    for j, a, _ in on.sb.runs(b.ready):
        if a > 0:
            out[max(0, a - b.warmup) : a, j] = True
    return out


def works(fault: Fault | None, onset_s: int, shape: tuple[int, int], step_s: int) -> np.ndarray:
    """Steps on which a payload gives valid data."""
    ok = np.ones(shape, dtype=bool)
    if fault is not None and fault.kind == "payload_degraded":
        for a in fault.spacecraft:
            ok[(onset_s + (fault.start or 0)) // step_s :, EVERY.index(a)] = False
    return ok


def counted(s: Storm, fault: Fault | None, b: Board, run: Any = None) -> Row:
    step, n = s.sc.step_s, s.tr.steps
    power = powered(b)
    ok = works(fault, s.onset_s, b.ready.shape, step)
    stretches = [(j, x // s.tr.per_day) for j, x, _ in on.sb.runs(power) if x > 0]
    zone = s.tr.wide[:n] & ~s.tr.known[:n] & s.alarm  # with the alarm that a sound feed gives
    can = on.sb.holders(on.sb.runs(b.ready & ok), s.tr.slots)
    row: Row = {
        "switch_ons": len(stretches),
        "most_a_day": max((stretches.count(x) for x in stretches), default=0),
        "powered_h": round(float(power.sum()) * step / HOUR, 2),
        "danger_powered_s": int((power & s.hot).sum()) * step,
        "danger_ready_s": int((b.ready & s.hot).sum()) * step,
        "map_ready_s": int((b.ready & s.tr.known[:n]).sum()) * step,
        "zone_ready_s": int((b.ready & zone).sum()) * step,
        "possible": sum(s.tr.prio[i] for i in can),
        "quiet": sum(s.tr.prio),
    }
    if run is None:
        return row
    seen = np.zeros_like(b.ready)
    for g in run.segments:
        seen[g.start_tick : g.stop_tick, int(g.spacecraft[2:])] = True
    outcome = [g.outcome for g in run.segments]
    return {**row, "utility": run.summary["operations"]["utility"],
            "danger_observed_s": int((seen & s.hot).sum()) * step,
            "map_observed_s": int((seen & s.tr.known[:n]).sum()) * step,
            "zone_observed_s": int((seen & zone).sum()) * step,
            "duplicates": outcome.count("duplicate"),
            "invalid_payload": outcome.count("invalid_payload"),
            "cut_short": sum((x.startswith("invalid") and x != "invalid_payload") or
                             x.startswith("aborted") for x in outcome),
            "not_ready_s": int((seen & ~b.ready).sum()) * step}  # fmt: skip


# -- jobs -------------------------------------------------------------------------------------
# A fault that touches neither the inputs nor the limits leaves the switching of these two arms.
SAME = ("loss", "comms_outage", "payload_degraded")
FEED = ("feed gone before", "feed gone in alarm")  # the repair is tried on these
FULL_STORMS = ("20000712", "20120305")
# What the replay cannot show: who takes over, what is made twice or not at all. In this order.
FULL = tuple(
    (s, f, a)
    for f, a in (
        ("payload dead", "together"),
        ("lost", "together"),
        ("none", "together"),
        ("feed gone before", "together"),
        ("payload dead", "baseline"),
        ("no contact", "together"),
    )
    for s in FULL_STORMS
)
MORE_S, HALF, BELOW, FRAGILE, MEAN_S, KEEP, GAP = 60, 0.5, 0.01, 0.02, 600, 0.95, 0.02
Job = tuple[str, str, str]  # storm, fault, arm


def building() -> list[str]:
    return [s for s in sorted([*ps.storms(), *ps.storms(ps.ADDED)]) if not on.is_test(s)]


def judged() -> list[str]:
    """Every second building storm but the two tried: the time allowed no more."""
    return [s for s in building() if s not in TRIED][1::2]


def kept_storm(storm: str, store: Path | None) -> Storm:
    """From the replay's store, which holds storms of this commit only."""
    path = None if store is None else store / f"{storm}.pkl"
    if path is not None and path.exists():
        out: Storm = pickle.loads(path.read_bytes())
        return out
    s = load(storm)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pickle.dumps(s))
    return s


def one_replay(job: tuple[str, str]) -> list[Row]:
    storm, store = job
    s, rows = kept_storm(storm, Path(store) if store else None), []
    sound = {a: replay(s, a, None) for a in ARMS}
    for name, f in FAULTS.items():
        own = {a: sound[a] if f is None or (f.kind in SAME and a != "together")
               else replay(s, a, f) for a in ARMS}  # fmt: skip
        mine, today = own["together"], own["per_pass"]
        if (powered(mine) & ~powered(today)).any() or (mine.ready & ~today.ready).any():
            raise RuntimeError(f"{storm} {name}: on where today's rule is off")
        if f is None or name in FEED:
            own[REPAIRED] = replay(s, REPAIRED, f)
        for a, b in own.items():
            rows.append({"storm": storm, "fault": name, "arm": a,
                         "onset_h": round(s.onset_s / HOUR, 2), **counted(s, f, b)})  # fmt: skip
    return rows


def one_full(job: tuple[Job, str]) -> Row:
    (storm, name, arm), store = job
    s, f = kept_storm(storm, Path(store) if store else None), FAULTS[name]
    b, run, digest = simulate(s, arm, f)
    back = replay(s, arm, f)
    return {"storm": storm, "fault": name, "arm": arm, **counted(s, f, b, run),
            "replay_possible": counted(s, f, back)["possible"],
            "ready_differs_h": round(float((b.ready != back.ready).sum()) * s.sc.step_s / HOUR, 2),
            "config_hash": digest}  # fmt: skip


# -- result -----------------------------------------------------------------------------------
def table(rows: list[Row]) -> dict[str, dict[str, Any]]:
    """By fault: science as a share of a week without storm and belt, and seconds of all four."""
    at = {(r["storm"], r["fault"], r["arm"]): r for r in rows}
    names = sorted({r["storm"] for r in rows})

    def get(fault: str, arm: str, what: str) -> np.ndarray:
        return np.array([float(at[s, fault, arm][what]) for s in names])

    def kept(fault: str, arm: str) -> np.ndarray:
        out: np.ndarray = get(fault, arm, "possible") / get(fault, arm, "quiet")
        return out

    def per_storm(fault: str, what: str, arms: list[str]) -> dict[str, float]:
        return {a: round(float(get(fault, a, what).mean()), 1) for a in arms}

    sound, usual = kept("none", "together"), kept("none", "baseline")
    calm = get("none", "together", "danger_powered_s")
    out: dict[str, dict[str, Any]] = {}
    for f in FAULTS:
        arms = [a for a in (*ARMS, REPAIRED) if (names[0], f, a) in at]
        x, base = kept(f, "together"), kept(f, "baseline")
        mine = get(f, "together", "danger_powered_s")
        more = mine - get(f, "baseline", "danger_powered_s")
        out[f] = {
            "kept": {a: round(float(kept(f, a).mean()), 4) for a in arms},
            "share_of_own_sound": {
                "together": round(float(x.mean() / sound.mean()), 4),
                "baseline": round(float(base.mean() / usual.mean()), 4)},
            "share_of_sound_gain": round(float((x - base).mean() / (sound - usual).mean()), 4),
            "worst_storm_minus_baseline": round(float((x - base).min()), 4),
            "danger_powered_s": per_storm(f, "danger_powered_s", arms),
            "danger_ready_s": per_storm(f, "danger_ready_s", arms),
            "map_ready_s": per_storm(f, "map_ready_s", arms),
            "zone_ready_s": per_storm(f, "zone_ready_s", arms),
            "added_by_the_fault_s": round(float((mine - calm).mean()), 1),
            "worst_storm_more_danger_than_baseline_s": int(more.max()),
            "switch_ons_per_spacecraft": {a: round(float(get(f, a, "switch_ons").mean()) / 4, 1)
                                          for a in arms},
            "most_a_day": int(get(f, "together", "most_a_day").max()),
        }  # fmt: skip
        if REPAIRED in arms:
            fixed = get(f, REPAIRED, "danger_powered_s")
            out[f]["repair"] = {
                "worst_storm_more_danger_than_sound_s": int((fixed - calm).max()),
                "share_of_sound": round(float(kept(f, REPAIRED).mean() / sound.mean()), 4),
            }
    return out


def marks(res: dict[str, dict[str, Any]], full: list[Row]) -> dict[str, Any]:
    """D, G, F, A by fault, R by fault of the feed, C by simulation. None: not run."""
    faults = [f for f in res if f != "none"]
    own = {f: (r["share_of_own_sound"]["together"], r["share_of_own_sound"]["baseline"])
           for f, r in res.items()}  # fmt: skip
    by: dict[str, dict[str, bool]] = {
        "D": {f: res[f]["worst_storm_more_danger_than_baseline_s"] <= MORE_S for f in faults},
        "G": {f: res[f]["share_of_sound_gain"] >= HALF
              and res[f]["worst_storm_minus_baseline"] >= -BELOW for f in faults},
        "F": {f: own[f][0] >= min(own[f][1], 1.0) - FRAGILE for f in faults},
        "A": {f: res[f]["added_by_the_fault_s"] <= MEAN_S for f in faults},
        "R": {f: res[f]["repair"]["worst_storm_more_danger_than_sound_s"] <= MORE_S
              and res[f]["repair"]["share_of_sound"] >= KEEP for f in FEED},
        "C": {},
    }  # fmt: skip
    base = {(r["storm"], r["fault"]): int(r["utility"]) for r in full if r["arm"] == "baseline"}
    for r in full:
        ok = int(r["map_observed_s"]) == 0 == int(r["not_ready_s"])
        if r["fault"] != "payload dead":
            gap = int(r["replay_possible"]) - int(r["utility"])
            ok = ok and abs(gap) / int(r["quiet"]) <= GAP
        elif r["arm"] == "together" and (r["storm"], r["fault"]) in base:
            ok = ok and int(r["utility"]) > base[r["storm"], r["fault"]]
        by["C"]["|".join((r["storm"], r["fault"], r["arm"]))] = ok
    return {**{k: all(v.values()) if v else None for k, v in by.items()}, "by_case": by}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true", help="then the simulations; else the replay")
    ap.add_argument("--first", type=int, default=len(FULL), help="only so many simulations")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    args.out.mkdir(parents=True, exist_ok=True)
    store = str(args.out / f"storms_{git['commit'][:12]}") if prov else ""
    rows: list[Row] = []
    todo = [(s, store) for s in judged()]
    for (s, _), got, reused in run_jobs(one_replay, todo, args.out / "replay", args.workers, prov):
        rows += got
        print(s, "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["storm"], list(FAULTS).index(r["fault"]), r["arm"]))
    ps._write(args.out / "together_faults.csv", rows)
    full: list[Row] = []
    if args.full:
        jobs = [(j, store) for j in FULL[: args.first]]
        for (j, _), r, reused in run_jobs(one_full, jobs, args.out / "full", args.workers, prov):
            full.append(r)
            print(*j, "(kept)" if reused else "", json.dumps(r), flush=True)
        full.sort(key=lambda r: (r["storm"], list(FAULTS).index(r["fault"]), r["arm"]))
        ps._write(args.out / "together_faults_full.csv", full)
    res = table(rows)
    meta = {"experiment": "The combined protection when something fails (DL-261)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "rule": asdict(RULE), "budget_per_day": BUDGET, "warmup_min": WARMUP_MIN,
            "storms": judged(), "simulations": len(full), "simulations_planned": len(FULL),
            "marks": marks(res, full), "by_fault": res}  # fmt: skip
    (args.out / "together_faults_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"], indent=2))


if __name__ == "__main__":
    main()
