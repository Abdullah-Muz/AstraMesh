"""CBBA fast paths (DL-071 (b) follow-up) give exactly what the plain loops give.

``_OldCbba`` below is a verbatim copy of ``CbbaState`` before the fast paths (commit
2a238c6), renamed. Random scenarios drive both through the same bundle construction,
messages (frozen as sent, or raw), releases, peer loss, announced windows and crafted
payloads (int and zero bids, -0.0, str subclasses, unknown tasks, unequal y/z keys,
messages from oneself); after every step the bundles, the bids with their exact float
values and types, the timestamps, the outgoing payloads and the winning tasks must be
the same.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from astramesh.agents.cbba import CbbaState, outbids
from astramesh.agents.packets import CatalogUplink, OwnTask, PlannedObservation
from astramesh.communications.messages import freeze

S = 10**9


@dataclass(slots=True)
class _OldCbba:
    me: str
    catalog: CatalogUplink
    bundle: list[str] = field(default_factory=list)
    y: dict[str, float] = field(default_factory=dict)
    z: dict[str, str | None] = field(default_factory=dict)
    s: dict[str, int] = field(default_factory=dict)
    _own: dict[str, OwnTask] = field(default_factory=dict)
    _order: dict[str, int] = field(default_factory=dict)
    window_end_ns: int = 0  # no bids on tasks starting before this (handover, DL-094)

    def __post_init__(self) -> None:
        self._own = {t.task_id: t for t in self.catalog.own}
        self._order = {tid: i for i, tid in enumerate(self.catalog.task_order)}
        for tid in self.catalog.task_order:
            self.y[tid] = 0.0
            self.z[tid] = None

    # -- Phase 1: bundle construction ------------------------------------------------
    def _score(self, tid: str, now_ns: int) -> float:
        t = self._own.get(tid)
        if t is None or t.start_ns <= now_ns or tid in self.bundle:
            return 0.0
        if t.start_ns < self.window_end_ns:  # inside the own announced window
            return 0.0
        data = t.data_mb
        for b in self.bundle:
            o = self._own[b]
            if o.start_ns < t.stop_ns and t.start_ns < o.stop_ns:
                return 0.0
            data += o.data_mb
        if data > self.catalog.storage_capacity_mb:
            return 0.0
        return float(t.priority)

    def build_bundle(self, now_ns: int) -> bool:
        """Add tasks greedily while some task can be won; return True if the bundle grew."""
        grew = False
        while True:
            best: tuple[float, int, str] | None = None
            for tid in self.catalog.task_order:
                c = self._score(tid, now_ns)
                if c <= 0.0 or not outbids(c, self.me, self.y[tid], self.z[tid]):
                    continue
                key = (c, -self._order[tid], tid)
                if best is None or key[:2] > best[:2]:
                    best = key
            if best is None:
                return grew
            c, _, tid = best
            self.bundle.append(tid)
            self.y[tid] = c
            self.z[tid] = self.me
            grew = True

    # -- Phase 2: consensus ---------------------------------------------------------
    def message_payload(self) -> dict[str, Any]:
        claimed = [t for t in self.catalog.task_order if self.z[t] is not None]
        return {
            "y": {t: self.y[t] for t in claimed},
            "z": {t: self.z[t] for t in claimed},
            "s": dict(self.s),
        }

    @staticmethod
    def valid_payload(p: Mapping[str, Any]) -> bool:
        y, z, s = p.get("y"), p.get("z"), p.get("s")
        if not (isinstance(y, Mapping) and isinstance(z, Mapping) and isinstance(s, Mapping)):
            return False
        if set(y) != set(z):
            return False
        # The ``type(v) is`` tests are fast paths only; the isinstance tests decide.
        ok_y = all(v >= 0 if type(v) is float or type(v) is int
                   else isinstance(v, int | float) and not isinstance(v, bool) and v >= 0
                   for v in y.values())  # fmt: skip
        ok_z = all(type(v) is str or isinstance(v, str) for v in z.values())
        ok_s = all(type(v) is int or (isinstance(v, int) and not isinstance(v, bool))
                   for v in s.values())  # fmt: skip
        return ok_y and ok_z and ok_s

    def receive(self, k: str, p: Mapping[str, Any], now_ns: int) -> None:
        """Apply Table I for every task, then the Eq. (5) timestamps and Eq. (6) release."""
        yk: Mapping[str, float] = p["y"]
        zk: Mapping[str, str] = p["z"]
        sk: Mapping[str, int] = p["s"]
        i = self.me

        def s_k(m: str) -> int:
            return int(sk.get(m, -1))

        def s_i(m: str) -> int:
            return self.s.get(m, -1)

        for j in self.catalog.task_order:
            ykj = float(yk.get(j, 0.0))
            zkj = zk.get(j)
            yij, zij = self.y[j], self.z[j]
            beats = outbids(ykj, zkj, yij, zij)
            action = "leave"
            if zkj == k:
                if zij == i:
                    action = "update" if beats else "leave"
                elif zij == k or zij is None:
                    action = "update"
                else:  # zij = m
                    action = "update" if (s_k(zij) > s_i(zij) or beats) else "leave"
            elif zkj == i:
                if zij == k:
                    action = "reset"
                elif zij is not None and zij != i:  # m
                    action = "reset" if s_k(zij) > s_i(zij) else "leave"
            elif zkj is not None:  # sender thinks m (not i, not k)
                m = zkj
                if zij == i:
                    action = "update" if (s_k(m) > s_i(m) and beats) else "leave"
                elif zij == k:
                    action = "update" if s_k(m) > s_i(m) else "reset"
                elif zij == m or zij is None:
                    action = "update" if s_k(m) > s_i(m) else "leave"
                else:  # zij = n, not i, k, m
                    n = zij
                    if (s_k(m) > s_i(m) and s_k(n) > s_i(n)) or (s_k(m) > s_i(m) and beats):
                        action = "update"
                    elif s_k(n) > s_i(n) and s_i(m) > s_k(m):
                        action = "reset"
            else:  # sender thinks none
                if zij == k:
                    action = "update"
                elif zij is not None and zij != i:
                    action = "update" if s_k(zij) > s_i(zij) else "leave"
            if action == "update":
                self.y[j], self.z[j] = ykj, zkj
            elif action == "reset":
                self.y[j], self.z[j] = 0.0, None

        # Eq. (5): direct neighbour -> reception time; others -> newest known.
        for m, t in sk.items():
            if m not in (i, k):
                self.s[m] = max(self.s.get(m, -1), int(t))
        self.s[k] = now_ns

        # Eq. (6): release the first lost task and everything added after it.
        for n_bar, tid in enumerate(self.bundle):
            if self.z[tid] != i:
                for later in self.bundle[n_bar + 1 :]:
                    self.y[later], self.z[later] = 0.0, None
                del self.bundle[n_bar:]
                break

    def release_all(self) -> None:
        """Supervisor left NOMINAL (DL-054): give up every own claim; peers re-auction."""
        for tid in self.bundle:
            if self.z[tid] == self.me:
                self.y[tid], self.z[tid] = 0.0, None
        self.bundle.clear()

    def release_before(self, end_ns: int) -> tuple[str, ...]:
        """Give up own claims on tasks starting before ``end_ns`` (announced window,
        DL-094); scores are priorities, so the rest of the bundle stays valid."""
        gone = tuple(t for t in self.bundle if self.z[t] == self.me
                     and self._own[t].start_ns < end_ns)  # fmt: skip
        for tid in gone:
            self.y[tid], self.z[tid] = 0.0, None
        self.bundle[:] = [t for t in self.bundle if t not in gone]
        return gone

    def forget_peer(self, peer: str) -> None:
        """B3 + timeout (DL-052): drop every claim by a peer believed lost, so the tasks
        are re-auctioned. Not part of published CBBA."""
        for tid in self.catalog.task_order:
            if self.z[tid] == peer:
                self.y[tid], self.z[tid] = 0.0, None

    def winning(self) -> tuple[OwnTask, ...]:
        return tuple(self._own[t] for t in self.bundle if self.z[t] == self.me)


class Name(str):
    """A str subclass, as a crafted message might carry."""


def _tag(v: Any) -> Any:
    """Exact value: type and repr (so -0.0 / 0.0, 1 / 1.0 and str subclasses differ)."""
    if isinstance(v, Mapping):
        return tuple((type(k).__name__, k, _tag(x)) for k, x in v.items())
    return (type(v).__name__, repr(v))


def _state(s: CbbaState | _OldCbba) -> Any:
    return (list(s.bundle), _tag(s.y), _tag(s.z), _tag(s.s), _tag(s.message_payload()),
            s.winning(), s.window_end_ns)  # fmt: skip


def _plan(s: _OldCbba) -> tuple[PlannedObservation, ...]:
    """The agent's plan from the plain ``winning()`` (``SpacecraftAgent._refresh_plan``)."""
    return tuple(PlannedObservation(t.task_id, t.start_ns, t.stop_ns)
                 for t in sorted(s.winning(), key=lambda t: t.start_ns))  # fmt: skip


AGENTS = ("sc00", "sc01", "sc02", "sc03")
TASKS = tuple(f"T{j:02d}" for j in range(10))

own_task = st.one_of(st.none(), st.tuples(
    st.integers(0, 5),  # priority (0 included)
    st.integers(1, 60),  # slot start [s]
    st.integers(1, 20),  # slot length [s]
    st.sampled_from([0.1, 0.3, 0.7, 0.2]),  # data [MB]
))  # fmt: skip
catalogue = st.tuples(
    st.permutations(TASKS),
    st.lists(st.lists(own_task, min_size=len(TASKS), max_size=len(TASKS)),
             min_size=len(AGENTS), max_size=len(AGENTS)),
    st.sampled_from([100.0, 1.0, 0.6]),
)  # fmt: skip
bid = st.one_of(st.floats(0, 5), st.integers(0, 5), st.just(-0.0), st.just(0.0))
who = st.sampled_from([*AGENTS, "sc09", ""]) | st.sampled_from(AGENTS).map(Name)
crafted = st.tuples(
    st.dictionaries(st.sampled_from([*TASKS, "X"]), bid, max_size=5),
    st.dictionaries(st.sampled_from([*TASKS, "X"]), who, max_size=5),
    st.dictionaries(st.sampled_from([*AGENTS, "sc09"]), st.integers(-1, 80 * S), max_size=4),
    st.booleans(),  # make the z keys equal to the y keys
)  # fmt: skip
agent = st.integers(0, len(AGENTS) - 1)
# Edits to a copy of the receiver's own (y, z): messages that agree with it almost
# everywhere, which is where the Table I fast path skips tasks.
EDITS = ("y_neg0", "y_zero", "y_bump", "y_int", "claim", "drop_y", "drop_z", "drop", "z_name")
edits = st.lists(st.tuples(st.sampled_from(TASKS), st.sampled_from(EDITS)), max_size=3)
op = st.one_of(
    st.tuples(st.just("mirror"), agent, agent, edits, st.integers(-2, 2)),
    st.tuples(st.just("mirror"), agent, agent, edits, st.integers(-2, 2)),
    st.tuples(st.just("build"), agent),
    st.tuples(st.just("send"), agent, st.lists(agent, max_size=4), st.booleans()),
    st.tuples(st.just("tick"), st.integers(0, 8)),
    st.tuples(st.just("window"), agent, st.integers(0, 70)),
    st.tuples(st.just("release_all"), agent),
    st.tuples(st.just("forget"), agent, agent),
    st.tuples(st.just("craft"), agent, agent, crafted),
    # direct writes, bypassing the methods (caches must notice them)
    st.tuples(st.just("poke"), agent, st.sampled_from(TASKS), st.sampled_from([*AGENTS, None]),
              st.sampled_from([0.0, 1.0, 3.0])),
    st.tuples(st.just("bundle"), agent, st.sampled_from(TASKS), st.booleans()),
    st.tuples(st.just("replace"), agent),
)  # fmt: skip


def _catalog(order: tuple[str, ...], mine: list[Any], storage: float) -> CatalogUplink:
    own = tuple(OwnTask(t, p, st_ * S, (st_ + ln) * S, d)
                for t, spec in zip(TASKS, mine, strict=True) if spec is not None
                for p, st_, ln, d in [spec])  # fmt: skip
    return CatalogUplink(0, "B3-cbba", order, own, storage)


def _mirror(base: dict[str, Any], k: str, edit_list: list[tuple[str, str]],
            ds: int) -> dict[str, Any]:  # fmt: skip
    y, z = dict(base["y"]), dict(base["z"])
    for t, e in edit_list:
        if e in ("y_neg0", "y_zero", "y_bump", "claim"):
            y[t] = {"y_neg0": -0.0, "y_zero": 0.0, "y_bump": y.get(t, 0.0) + 1.0,
                    "claim": 2.0}[e]  # fmt: skip
            z[t] = k if e == "claim" else z.get(t, k)
        elif e == "y_int" and t in y:
            y[t] = int(y[t])
        elif e in ("drop_y", "drop"):
            y.pop(t, None)
        if e in ("drop_z", "drop"):
            z.pop(t, None)
        elif e == "z_name" and t in z:
            z[t] = Name(z[t])
    return {"y": y, "z": z, "s": {m: v + ds * S for m, v in base["s"].items()}}


def _same(new: list[CbbaState], old: list[_OldCbba]) -> None:
    for a, b in zip(new, old, strict=True):
        assert _state(a) == _state(b)
        assert a.planned() == _plan(b)


@settings(max_examples=400, deadline=None)
@given(catalogue, st.lists(op, max_size=60))
def test_fast_paths_match_the_plain_loops(cat: Any, ops: list[Any]) -> None:
    order, own, storage = cat
    cats = [_catalog(order, own[i], storage) for i in range(len(AGENTS))]
    new = [CbbaState(a, c) for a, c in zip(AGENTS, cats, strict=True)]
    old = [_OldCbba(a, c) for a, c in zip(AGENTS, cats, strict=True)]
    now = 0
    for o in ops:
        kind = o[0]
        if kind == "tick":
            now += o[1] * S
        elif kind == "build":
            assert new[o[1]].build_bundle(now) == old[o[1]].build_bundle(now)
        elif kind == "send":
            _, k, to, frozen = o
            pn, po = new[k].message_payload(), old[k].message_payload()
            assert _tag(pn) == _tag(po)
            for r in to:
                if r != k:
                    new[r].receive(AGENTS[k], freeze(pn) if frozen else pn, now + S)
                    old[r].receive(AGENTS[k], freeze(po) if frozen else po, now + S)
        elif kind == "window":
            _, r, end = o
            new[r].window_end_ns = old[r].window_end_ns = end * S
            assert new[r].release_before(end * S) == old[r].release_before(end * S)
        elif kind == "release_all":
            new[o[1]].release_all()
            old[o[1]].release_all()
        elif kind == "forget":
            new[o[1]].forget_peer(AGENTS[o[2]])
            old[o[1]].forget_peer(AGENTS[o[2]])
        elif kind == "poke":
            _, r, t, who_, yv = o
            for a in (new[r], old[r]):
                a.z[t], a.y[t] = who_, (yv if who_ is not None else 0.0)
        elif kind == "bundle":
            _, r, t, add = o
            for b in (new[r].bundle, old[r].bundle):
                if add and t not in b and t in old[r]._own:
                    b.append(t)
                elif not add and t in b:
                    b.remove(t)
        elif kind == "replace":  # plain dicts: no write counts, so nothing is cached
            new[o[1]].y, new[o[1]].z = dict(new[o[1]].y), dict(new[o[1]].z)
        else:  # crafted payload, possibly from the receiver itself
            if kind == "mirror":
                _, r, k, edit_list, ds = o
                p = _mirror(old[r].message_payload(), AGENTS[k], edit_list, ds)
            else:
                _, r, k, (y, z, s, same_keys) = o
                if same_keys:
                    z = {t: z.get(t, AGENTS[k]) for t in y}
                p = {"y": y, "z": z, "s": s}
            assert CbbaState.valid_payload(p) == _OldCbba.valid_payload(p)
            new[r].receive(AGENTS[k], p, now + S)
            old[r].receive(AGENTS[k], p, now + S)
        _same(new, old)


def test_zero_bids_keep_their_sign() -> None:
    """A held -0.0 bid, then messages that agree with it except in the sign of zero or a
    missing y entry: the plain loop rewrites the bid, so the fast path must not skip."""
    cat = CatalogUplink(0, "B3-cbba", ("A", "B"), (), 100.0)
    follow_ups: list[dict[str, Any]] = [
        {"y": {"A": 0.0}, "z": {"A": "sc02"}, "s": {}},
        {"y": {}, "z": {"A": "sc02"}, "s": {}},
        {"y": {"A": -0.0}, "z": {"A": "sc02"}, "s": {}},
        {"y": {"A": 0.0, "B": 0.0}, "z": {"A": "sc02", "B": "sc03"}, "s": {}},
    ]
    for second in follow_ups:
        for first in ({"y": {"A": -0.0}, "z": {"A": "sc02"}, "s": {}},
                      {"y": {"A": 0.0}, "z": {"A": "sc02"}, "s": {}}):  # fmt: skip
            a, b = CbbaState("sc01", cat), _OldCbba("sc01", cat)
            for p in (first, second):
                a.receive("sc02", freeze(p), S)  # type: ignore[arg-type]
                b.receive("sc02", freeze(p), S)  # type: ignore[arg-type]
                assert _state(a) == _state(b)


def test_window_boundary_and_started_slots() -> None:
    """A slot starting exactly at the window end is biddable; one starting now is not."""
    order = ("A", "B", "C")
    own = (OwnTask("A", 3, 10 * S, 20 * S, 0.1), OwnTask("B", 2, 30 * S, 40 * S, 0.1),
           OwnTask("C", 1, 50 * S, 60 * S, 0.1))  # fmt: skip
    cat = CatalogUplink(0, "B3-cbba", order, own, 100.0)
    for end, now in ((30, 0), (31, 0), (0, 10), (0, 30), (50, 49), (51, 0)):
        a, b = CbbaState("sc01", cat), _OldCbba("sc01", cat)
        a.window_end_ns = b.window_end_ns = end * S
        assert a.build_bundle(now * S) == b.build_bundle(now * S)
        assert a.bundle == b.bundle
    a = CbbaState("sc01", cat)
    a.window_end_ns = 30 * S
    a.build_bundle(0)
    assert a.bundle == ["B", "C"]


@settings(max_examples=300, deadline=None)
@given(catalogue, st.lists(st.tuples(agent, st.lists(agent, max_size=4)), max_size=40))
def test_honest_exchanges_stay_on_the_fast_path(cat: Any, rounds: list[Any]) -> None:
    """Messages as agents send them (frozen, exact floats and strs) never switch the
    Table I fast path off, and still give the plain loop's states."""
    order, own, storage = cat
    cats = [_catalog(order, own[i], storage) for i in range(len(AGENTS))]
    new = [CbbaState(a, c) for a, c in zip(AGENTS, cats, strict=True)]
    old = [_OldCbba(a, c) for a, c in zip(AGENTS, cats, strict=True)]
    for n, (k, to) in enumerate(rounds):
        now = n * 2 * S
        for a, b in zip(new, old, strict=True):
            assert a.build_bundle(now) == b.build_bundle(now)
        pn, po = freeze(new[k].message_payload()), freeze(old[k].message_payload())
        for r in to:
            if r != k:
                new[r].receive(AGENTS[k], pn, now + S)
                old[r].receive(AGENTS[k], po, now + S)
        _same(new, old)
    assert all(s._plain for s in new)


def test_direct_bundle_edits_reach_the_caches() -> None:
    """The bundle is a plain list: edits that bypass the methods (and leave y and z as
    they are) must still change ``winning()``, ``planned()`` and bundle construction
    (D overlaps A, so D can be added once A leaves the bundle)."""
    order = ("A", "B", "C", "D")
    own = (OwnTask("A", 3, 10 * S, 20 * S, 0.1), OwnTask("B", 2, 30 * S, 40 * S, 0.1),
           OwnTask("C", 1, 50 * S, 60 * S, 0.1), OwnTask("D", 2, 15 * S, 25 * S, 0.1))  # fmt: skip
    cat = CatalogUplink(0, "B3-cbba", order, own, 100.0)
    a, b = CbbaState("sc01", cat), _OldCbba("sc01", cat)
    assert a.build_bundle(0) == b.build_bundle(0)
    _same([a], [b])
    edits: list[Callable[[list[str]], None]] = [
        lambda x: x.remove("A"),
        lambda x: x.append("A"),
        lambda x: x.reverse(),
        lambda x: x.remove("B"),
        lambda x: x.clear(),
    ]
    for edit in edits:
        edit(a.bundle)
        edit(b.bundle)
        _same([a], [b])
        assert a.build_bundle(0) == b.build_bundle(0)
        _same([a], [b])
