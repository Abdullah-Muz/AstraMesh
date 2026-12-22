"""B3: Consensus-Based Bundle Algorithm (Choi, Brunet & How 2009, P06), per agent.

Faithful to the paper's Phase 1 (bundle construction), Phase 2 (consensus with
the Table I action rules and the Eq. (5) timestamp update) and the Eq. (6)
release rule; choices the paper leaves open are fixed by DL-045:

* score c_ij = priority if the agent's own slot for task j has not started,
  does not overlap any bundle task's slot, and the bundle's data still fits;
  else 0 (diminishing marginal gain holds: adding tasks only removes options);
* ties go to the lower agent ID, both when choosing tasks (then catalogue
  order) and when comparing bids;
* Table I compares the timestamps held *before* the message; the timestamp
  vector is updated after the table, per Eq. (5);
* no bundle-length limit; no stop rule (rounds continue all run).

Only the standard library is used; nothing here can see truth or other agents'
private state. Messages carry (y, z, s) with entries only for claimed tasks;
a missing task means (y = 0, z = none).

Performance (DL-071 (b)): claims are never pruned, so messages and the catalogue grow
with the run, and most messages repeat what the receiver already holds. The methods
below therefore skip work whose result cannot change, and give exactly the results of
the plain loops (see each docstring; ``tests/unit/test_cbba_fast_paths.py`` compares
them with a verbatim copy of the plain version). ``y`` and ``z`` are dicts that count
their writes (``_Rev``), so values derived from them are cached until the next write.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Self

from astramesh.agents.packets import CatalogUplink, OwnTask, PlannedObservation

_NUMBERS = frozenset({float, int})
_STR = frozenset({str})
_INT = frozenset({int})
_FLOAT = frozenset({float})
# dict and the read-only mapping type of frozen messages (types.MappingProxyType; agent code
# imports only the standard-library modules allowed by tests/agent_isolation).
_PLAIN_MAPS: tuple[type, ...] = (dict, type(type.__dict__))


def outbids(y1: float, z1: str | None, y2: float, z2: str | None) -> bool:
    """True if bid (y1 by z1) beats (y2 by z2): higher bid, ties to the lower agent ID."""
    if y1 != y2:
        return y1 > y2
    if z1 is None:
        return False
    if z2 is None:
        return True
    return z1 < z2


class _Rev[V](dict[str, V]):
    """A dict that counts its writes: every mutating method adds one to ``rev``.

    Reads are plain dict reads. Values derived from the dict can be cached with
    (the dict itself, ``rev``) as key and stay valid until the next write."""

    __slots__ = ("rev",)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.rev = 0

    def __setitem__(self, key: str, value: V) -> None:
        super().__setitem__(key, value)
        self.rev += 1

    def __delitem__(self, key: str) -> None:
        super().__delitem__(key)
        self.rev += 1

    def clear(self) -> None:
        super().clear()
        self.rev += 1

    def pop(self, *args: Any) -> Any:
        self.rev += 1
        return super().pop(*args)

    def popitem(self) -> tuple[str, V]:
        self.rev += 1
        return super().popitem()

    def setdefault(self, *args: Any) -> Any:
        self.rev += 1
        return super().setdefault(*args)

    def update(self, *args: Any, **kwargs: Any) -> None:
        self.rev += 1
        super().update(*args, **kwargs)

    def __ior__(self, other: Any) -> Self:  # type: ignore[override,misc]
        self.rev += 1
        return super().__ior__(other)


#: (y, y.rev, z, z.rev): which y and z, at which write, a cached value was derived from.
Stamp = tuple[Any, int, Any, int]


def _same(a: Stamp | None, b: Stamp | None) -> bool:
    return (a is not None and b is not None and a[0] is b[0] and a[1] == b[1]
            and a[2] is b[2] and a[3] == b[3])  # fmt: skip


def _first_after(starts: tuple[int, ...], t: int) -> int:
    """Index of the first value > ``t`` in the sorted ``starts`` (``bisect.bisect_right``)."""
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= t:
            lo = mid + 1
        else:
            hi = mid
    return lo


@dataclass(slots=True)
class CbbaState:
    me: str
    catalog: CatalogUplink
    bundle: list[str] = field(default_factory=list)
    y: dict[str, float] = field(default_factory=dict)
    z: dict[str, str | None] = field(default_factory=dict)
    s: dict[str, int] = field(default_factory=dict)
    _own: dict[str, OwnTask] = field(default_factory=dict)
    _order: dict[str, int] = field(default_factory=dict)
    window_end_ns: int = 0  # no bids on tasks starting before this (handover, DL-094)
    # Fast-path state (DL-071 (b)); none of it changes a result.
    _by_start: tuple[OwnTask, ...] = ()  # own tasks by slot start
    _starts: tuple[int, ...] = ()
    _plain: bool = True  # no message so far needed the plain Table I loop for its types
    _claims_cache: tuple[Any, ...] | None = None
    _idle_cache: tuple[Any, ...] | None = None
    _win_cache: tuple[Any, ...] | None = None
    _plan_cache: tuple[Any, ...] | None = None
    _obs: dict[str, PlannedObservation] = field(default_factory=dict)
    _sum_base: list[str] = field(default_factory=list)  # bundle the partial sums run over
    _sums: dict[str, tuple[int, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._own = {t.task_id: t for t in self.catalog.own}
        self._order = {tid: i for i, tid in enumerate(self.catalog.task_order)}
        self._by_start = tuple(sorted(self._own.values(), key=lambda t: t.start_ns))
        self._starts = tuple(t.start_ns for t in self._by_start)
        self.y = _Rev(self.y)
        self.z = _Rev(self.z)
        for tid in self.catalog.task_order:
            self.y[tid] = 0.0
            self.z[tid] = None

    def _stamp(self) -> Stamp | None:
        """Current (y, y.rev, z, z.rev); None if y or z was replaced by a plain dict."""
        y, z = self.y, self.z
        if type(y) is _Rev and type(z) is _Rev:
            return (y, y.rev, z, z.rev)
        return None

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

    def _score_candidate(self, t: OwnTask, live: list[OwnTask]) -> float:
        """``_score`` for an own task outside the bundle whose slot starts after now and
        not inside the window (as ``build_bundle`` picks them), with every bundle task
        an own task. A bundle slot can overlap only if it ends after now: ``live``
        holds those. The data total is the same sum in the same order (t's data, then
        each bundle task's), kept per task and extended as the bundle grows
        (``_sum_base``: the bundle prefix the kept sums run over)."""
        for o in live:
            if o.start_ns < t.stop_ns and t.start_ns < o.stop_ns:
                return 0.0
        base, own = self._sum_base, self._own
        k, data = self._sums.get(t.task_id, (0, t.data_mb))
        for b in base[k:]:
            data += own[b].data_mb
        self._sums[t.task_id] = (len(base), data)
        if data > self.catalog.storage_capacity_mb:
            return 0.0
        return float(t.priority)

    def _sync_sum_base(self) -> None:
        """Make ``_sum_base`` the bundle, keeping the partial sums if it only grew."""
        b, base = self.bundle, self._sum_base
        if len(b) < len(base) or b[: len(base)] != base:
            self._sums.clear()
        if b != base:
            self._sum_base = list(b)

    def build_bundle(self, now_ns: int) -> bool:
        """Add tasks greedily while some task can be won; return True if the bundle grew.

        Each pass picks the task with the highest (score, -catalogue position), which is
        unique, so only tasks that can score > 0 need to be looked at: own tasks whose
        slot starts after ``now_ns`` and not before ``window_end_ns``, not yet in the
        bundle. A task's score is its priority or 0, so a task whose priority would not
        outbid the current winner is skipped before the (longer) score is computed, by
        ``_score_candidate`` when every bundle task is an own task.

        A pass that adds nothing is remembered with what it depended on: y, z, the
        bundle, ``me``, ``window_end_ns`` and the first own slot after ``now_ns`` (later
        slots all start after ``now_ns``, so ``now_ns`` matters only through it). While
        all of these are unchanged, the next call adds nothing either.
        """
        lo = _first_after(self._starts, max(now_ns, self.window_end_ns - 1))
        key = (lo, self.window_end_ns, self.me)
        idle = self._idle_cache
        if (idle is not None and _same(self._stamp(), idle[0]) and idle[1] == key
                and idle[2] == self.bundle):  # fmt: skip
            return False
        grew = False
        y, z, me, order, own = self.y, self.z, self.me, self._order, self._own
        while True:
            in_bundle = set(self.bundle)
            all_own = all(map(own.__contains__, self.bundle))
            live: list[OwnTask] = []
            if all_own:
                self._sync_sum_base()
                live = [o for o in map(own.__getitem__, self.bundle) if o.stop_ns > now_ns]
            best: tuple[float, int] | None = None
            best_tid = ""
            for t in self._by_start[lo:]:
                tid = t.task_id
                if tid in in_bundle:
                    continue
                prio = float(t.priority)
                if prio <= 0.0 or not outbids(prio, me, y[tid], z[tid]):
                    continue  # the score (prio or 0) cannot win
                c = self._score_candidate(t, live) if all_own else self._score(tid, now_ns)
                if c <= 0.0:
                    continue
                key2 = (c, -order[tid])
                if best is None or key2 > best:
                    best, best_tid = key2, tid
            if best is None:
                stamp = self._stamp()
                self._idle_cache = None if stamp is None else (stamp, key, list(self.bundle))
                return grew
            self.bundle.append(best_tid)
            y[best_tid] = best[0]
            z[best_tid] = me
            grew = True

    # -- Phase 2: consensus ---------------------------------------------------------
    def _claims(self) -> tuple[dict[str, float], dict[str, str | None], bool]:
        """y and z of the claimed tasks (z not None) in catalogue order, as in a message,
        and whether every claimed y is an exact, non-zero float. Cached until y or z is
        written; callers must not modify the dicts."""
        stamp = self._stamp()
        c = self._claims_cache
        if c is not None and _same(stamp, c[0]):
            return c[1], c[2], c[3]
        claimed = [t for t in self.catalog.task_order if self.z[t] is not None]
        cy = {t: self.y[t] for t in claimed}
        cz = {t: self.z[t] for t in claimed}
        exact = set(map(type, cy.values())) <= _FLOAT and 0.0 not in cy.values()
        self._claims_cache = None if stamp is None else (stamp, cy, cz, exact)
        return cy, cz, exact

    def message_payload(self) -> dict[str, Any]:
        cy, cz, _ = self._claims()
        return {"y": dict(cy), "z": dict(cz), "s": dict(self.s)}

    @staticmethod
    def valid_payload(p: Mapping[str, Any]) -> bool:
        y, z, s = p.get("y"), p.get("z"), p.get("s")
        if not (isinstance(y, Mapping) and isinstance(z, Mapping) and isinstance(s, Mapping)):
            return False
        if type(y) in _PLAIN_MAPS and type(z) in _PLAIN_MAPS:
            if y.keys() != z.keys():  # same test as below, without building two sets
                return False
        elif set(y) != set(z):
            return False
        # Fast paths when every value has the exact expected type (checked at C level);
        # otherwise the per-value tests decide, as before. ``type(v) is`` is itself a
        # fast path in front of the isinstance tests. (For an int or float v,
        # 0.0 <= v is v >= 0.)
        yv = y.values()
        ok_y = (all(map((0.0).__le__, yv)) if set(map(type, yv)) <= _NUMBERS
                else all(v >= 0 if type(v) is float or type(v) is int
                         else isinstance(v, int | float) and not isinstance(v, bool) and v >= 0
                         for v in yv))  # fmt: skip
        ok_z = set(map(type, z.values())) <= _STR or all(
            type(v) is str or isinstance(v, str) for v in z.values())  # fmt: skip
        ok_s = set(map(type, s.values())) <= _INT or all(
            type(v) is int or (isinstance(v, int) and not isinstance(v, bool))
            for v in s.values())  # fmt: skip
        return ok_y and ok_z and ok_s

    def _differing(self, yk: Mapping[str, Any], zk: Mapping[str, Any],
                   sk: Mapping[str, Any]) -> list[str] | None:  # fmt: skip
        """The tasks Table I may change for this message, in catalogue order; None means
        every task (the plain loop).

        Table I leaves a task as it is when the sender's (y, z) equals the receiver's:
        every row with z_kj = z_ij either leaves it or updates it to the same values.
        Tasks claimed on neither side are (0, none) against (y_ij, none): left as they
        are. So only tasks claimed on one side, or with different claims, can change.
        They are found by comparing the message with this agent's own claims in message
        form (``_claims``), at C level: usually the two are equal and nothing changes.

        Equal values must also be bit-identical, so the fast path requires that every
        own claimed y is an exact non-zero float (a y in the message equal to it then
        converts to the same float, sign included) and that every z in the message is
        an exact str. It also requires a dict or read-only mapping for y and z, int
        timestamps (so no skipped task could have raised) and equal y and z keys when
        the claims differ (so a task in z but not in y, which means y = 0, is compared).
        A message whose types are not plain switches the fast path off for good: the
        plain loop may store values a later skip would not rewrite.
        """
        if not self._plain:
            return None
        if not (type(yk) in _PLAIN_MAPS and type(zk) in _PLAIN_MAPS
                and set(map(type, zk.values())) <= _STR
                and set(map(type, sk.values())) <= _INT):  # fmt: skip
            self._plain = False
            return None
        cy, cz, exact = self._claims()
        if not exact:
            return None
        if cz == zk and cy == yk:
            return []
        if yk.keys() != zk.keys():
            return None
        diff = {j for j, v in zk.items() if (j, v) not in cz.items()}
        diff.update(j for j, v in yk.items() if (j, v) not in cy.items())
        diff.update(cz.keys() - zk.keys())
        order = self._order
        return sorted(order.keys() & diff, key=order.__getitem__)

    def receive(self, k: str, p: Mapping[str, Any], now_ns: int) -> None:
        """Apply Table I for every task, then the Eq. (5) timestamps and Eq. (6) release.

        Table I runs only on the tasks ``_differing`` returns (it would leave the others
        as they are). Eq. (6) is skipped when every bundle task is still won by this
        agent (it would release nothing)."""
        yk: Mapping[str, float] = p["y"]
        zk: Mapping[str, str] = p["z"]
        sk: Mapping[str, int] = p["s"]
        i = self.me

        def s_k(m: str) -> int:
            return int(sk.get(m, -1))

        def s_i(m: str) -> int:
            return self.s.get(m, -1)

        tasks = self._differing(yk, zk, sk)
        for j in self.catalog.task_order if tasks is None else tasks:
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
        b = self.bundle
        try:
            if list(map(self.z.__getitem__, b)).count(i) == len(b):
                return  # every bundle task still won: nothing to release
        except KeyError:
            pass  # the loop below meets the same task (or releases before it)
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
        """Own tasks in the bundle still won by this agent. Cached (the same tuple is
        returned) while y, z, the bundle and ``me`` are unchanged."""
        stamp = self._stamp()
        w = self._win_cache
        if w is not None and _same(stamp, w[0]) and w[1] == self.me and w[2] == self.bundle:
            return w[3]  # type: ignore[no-any-return]
        won = tuple(self._own[t] for t in self.bundle if self.z[t] == self.me)
        self._win_cache = None if stamp is None else (stamp, self.me, list(self.bundle), won)
        return won

    def planned(self) -> tuple[PlannedObservation, ...]:
        """``winning()`` as planned observations sorted by slot start (stable), which is
        what the agent executes. Cached (the same tuple) while ``winning()`` returns the
        same tuple; one observation object per task is reused."""
        won = self.winning()
        c = self._plan_cache
        if c is not None and c[0] is won:
            return c[1]  # type: ignore[no-any-return]
        obs = self._obs
        plan = []
        for t in sorted(won, key=lambda t: t.start_ns):
            o = obs.get(t.task_id)
            if o is None:
                o = obs[t.task_id] = PlannedObservation(t.task_id, t.start_ns, t.stop_ns)
            plan.append(o)
        out = tuple(plan)
        self._plan_cache = (won, out)
        return out
