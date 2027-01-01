"""When the payload has power: few switch-ons a day and a check of the payload (option; DL-272).

The protection supervisor says when the payload *may* be on. With this option the spacecraft also
chooses when it *is* on, by the rule tested in DL-235 and DL-257, from what it knows at each step:

* the predicted tracks of all spacecraft and their slots (``PowerOutlook``, from orbit prediction);
* its own alarm and the latitude below which its track is clear, from the newest reading;
* of each peer the newest report: powered since when, switch-ons left today, alarm. One that is
  older than ``report_max_age_ns`` no longer counts.

*Rule.* A payload that is off is switched on only for an observation that is due, as late as its
warm-up allows, if the track is predicted clear until the end and no powered peer will make it. In
an alarm also only if fewer better stretches are still to come today than the team has switch-ons
left. Who has more left goes first, the next one ``turn_wait_ns`` later. Without an alarm a
switch-on may be borrowed from the next day. Once on, it stays on until the supervisor or the belt
map takes the power away. So this can only keep a payload off longer.

*Check* (``CheckSettings``; DL-270). When the warm-up is over, and every ``every_ns`` while the
payload is on, the spacecraft looks whether it works. After ``failures`` bad results in a row,
``repeat_ns`` apart, the payload stays off for ``retry_ns`` and is reported as off with no
switch-ons left. Later it may be tried again, but it counts as off for the peers until it passes.

Standard library only (agent isolation rule).
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from astramesh.agents.packets import PowerOutlook

DAY_NS = 86400 * 10**9
Slot = tuple[int, int, int]  # task, first step, end
Report = tuple[int, int | None, int, bool]  # sent at, powered since, switch-ons left, alarm
Runs = tuple[list[int], list[int]]


@dataclass(frozen=True, slots=True)
class CheckSettings:
    every_ns: int = 300 * 10**9
    repeat_ns: int = 60 * 10**9
    failures: int = 2
    retry_ns: int = DAY_NS

    def __post_init__(self) -> None:
        if min(self.every_ns, self.repeat_ns, self.retry_ns, self.failures) <= 0:
            raise ValueError("the settings of the payload check must be positive")


@dataclass(frozen=True, slots=True)
class PowerSettings:
    step_ns: int
    switch_ons_per_day: int
    warmup_ns: int = 0
    check: CheckSettings | None = None
    turn_wait_ns: int = 30 * 10**9
    early_ns: int = 20 * 10**9  # ready so long before an observation, to have time to claim it
    report_max_age_ns: int = 60 * 10**9

    def __post_init__(self) -> None:
        if self.step_ns <= 0 or self.switch_ons_per_day < 1 or self.warmup_ns < 0:
            raise ValueError("need a positive step, at least one switch-on a day, no warm-up < 0")
        times = [self.warmup_ns, self.turn_wait_ns, self.early_ns, self.report_max_age_ns, DAY_NS]
        if self.check is not None:
            times += [self.check.every_ns, self.check.repeat_ns, self.check.retry_ns]
        if any(t % self.step_ns for t in times):
            raise ValueError("the times of the payload power must be multiples of the step")


@dataclass(slots=True)
class PayloadPower:
    """The power of one spacecraft's payload. Times inside are in steps."""

    me: str
    settings: PowerSettings
    since: int | None = None  # powered since this step; before the start: ready from the start
    left: int = 0  # switch-ons of today; below 0: borrowed from the next day
    switch_ons: list[int] = field(default_factory=list)  # when [ns]
    found_dead: list[int] = field(default_factory=list)  # when the check switched it off [ns]
    _alarm: bool = False
    _free: int | None = None  # could go since then, but for the order
    _day: int = 0
    _last: int | None = None
    _outlook: PowerOutlook | None = None
    _slots: dict[str, list[Slot]] = field(default_factory=dict)  # in order of time
    _first: dict[str, list[int]] = field(default_factory=dict)
    _where: dict[int, dict[str, Slot]] = field(default_factory=dict)
    _heard: dict[str, Report] = field(default_factory=dict)
    _clear: dict[tuple[str, float | None], Runs] = field(default_factory=dict)
    _clear_day: int = -1
    _until: int = 0  # off until then, because the check failed
    _bad: int = 0  # bad results in a row
    _due: int = 0  # next check
    _of: int | None = None  # the switch-on that ``_bad`` and ``_due`` belong to
    _shut: bool = False
    _trusted: bool = True

    def __post_init__(self) -> None:
        self.left = self.settings.switch_ons_per_day

    # -- inputs -------------------------------------------------------------------------------
    def plan(self, outlook: PowerOutlook) -> None:
        if self.me not in outlook.tracks:
            raise ValueError(f"no predicted track of {self.me}")
        step = self.settings.step_ns
        self._outlook, self._where, self._clear_day = outlook, {}, -1
        self._slots = {q: [] for q in outlook.tracks}
        for i, t in enumerate(outlook.tasks):
            for s in t.slots:
                x = (i, s.start_ns // step, s.stop_ns // step)
                self._slots[s.spacecraft].append(x)
                self._where.setdefault(i, {})[s.spacecraft] = x
        for own in self._slots.values():
            own.sort(key=lambda x: (x[1], x[0]))
        self._first = {q: [a for _, a, _ in own] for q, own in self._slots.items()}

    def hear(self, peer: str, sent_ns: int, report: Any) -> None:
        """A peer's report. One that is not well formed is not used."""
        if not isinstance(report, Mapping):
            return
        since, left, alarm = (report.get(x) for x in ("since_ns", "left", "alarm"))
        whole = all(isinstance(x, int) and not isinstance(x, bool)
                    for x in (left, 0 if since is None else since))  # fmt: skip
        step, last = self.settings.step_ns, self._heard.get(peer)
        if not whole or not isinstance(alarm, bool) or (last and last[0] > sent_ns // step):
            return
        assert isinstance(left, int)
        self._heard[peer] = (
            sent_ns // step, None if since is None else int(since) // step, left, alarm
        )  # fmt: skip

    def report(self) -> dict[str, Any]:
        """For the peers. A payload that failed its check is off for them until it passes one."""
        on = self.since is not None and self._trusted
        return {
            "since_ns": self.since * self.settings.step_ns if on and self.since is not None
            else None,
            "left": 0 if self._shut else self.left,
            "alarm": self._alarm,
        }  # fmt: skip

    # -- each step ----------------------------------------------------------------------------
    def step(self, now_ns: int, *, may: bool, alarm: bool, clear_below_deg: float | None,
             works: bool | None = None) -> bool:  # fmt: skip
        """True if the payload is powered and warm. ``may``: the supervisor allows it.
        ``clear_below_deg``: the track is clear below this latitude; None: no reading.
        ``works``: what a check at this step would say; None: nothing, which is a bad result."""
        o, s = self._outlook, self.settings
        if o is None:
            raise RuntimeError("the payload power has no outlook")
        k, warmup = now_ns // s.step_ns, s.warmup_ns // s.step_ns
        may = may and not o.tracks[self.me].closed[k]
        if self._last is None:
            self.since = -warmup if k == 0 and may else None
        elif self._last != k - 1:  # the spacecraft was down in between, and so was its payload
            self.since = self._free = None
        self._last, self._alarm = k, alarm
        while self._day < now_ns // DAY_NS:
            self._day += 1
            self.left = s.switch_ons_per_day + min(self.left, 0)
        self._shut = s.check is not None and self._failed(k, warmup, s.check, works)
        if not may or self._shut:
            self.since = self._free = None
        elif self.since is None and (self.left > 0 or not alarm):
            edge = o.widest_clear_below_deg if clear_below_deg is None else clear_below_deg
            self._consider(k, warmup, alarm, edge)
        return self.since is not None and k - self.since >= warmup

    def _consider(self, k: int, warmup: int, alarm: bool, edge: float) -> None:
        ahead = self._turn(k, warmup, alarm, edge)
        if ahead is None:
            self._free = None
            return
        if self._free is None:
            self._free = k
        if k >= self._free + self.settings.turn_wait_ns // self.settings.step_ns * ahead:
            self.since, self._free = k, None
            self.left -= 1
            self.switch_ons.append(k * self.settings.step_ns)

    def _turn(self, k: int, warmup: int, alarm: bool, edge: float) -> int | None:
        """How many peers go first if this one should switch on now; None if it should not."""
        s, me = self.settings, self.me
        first = self._first[me]
        lead = (s.turn_wait_ns * (len(self._first) - 1) + s.early_ns) // s.step_ns
        at = bisect_left(first, k + warmup)
        if at == len(first) or first[at] - warmup - lead > k:
            return None
        told = {q: r for q, r in self._heard.items()
                if k - r[0] <= s.report_max_age_ns // s.step_ns}  # fmt: skip
        peers = [(q, since + warmup, self._clear_until(k, q, a, edge))
                 for q, (_, since, _, a) in told.items() if since is not None]  # fmt: skip
        tasks = self._open(me, k, self._clear_until(k, me, alarm, edge), warmup, peers)
        if not tasks or tasks[0][1] - warmup - lead > k:
            return None
        if alarm:
            pool = self.left + sum(max(r[2], 0) for r in told.values())
            worth = self._worth(tasks)
            better = sum(self._worth(self._open(me, a, b, warmup, peers)) > worth
                         for a, b in self._later_today(k, me, alarm, edge))  # fmt: skip
            if better >= max(pool, 1):
                return None
        return sum(x > self.left or (x == self.left and q < me)
                   for q, (_, _, x, _) in told.items() if x > 0)  # fmt: skip

    def _worth(self, tasks: list[Slot]) -> int:
        assert self._outlook is not None
        return sum(self._outlook.tasks[i].priority for i, _, _ in tasks)

    def _open(self, j: str, k: int, end: int, warmup: int, peers: list[tuple[str, int, int]]
              ) -> list[Slot]:  # fmt: skip
        """Observations of ``j`` that begin once it is ready, fit before ``end``, and that no
        powered peer (spacecraft, ready from, predicted end) will make."""
        out, own = [], self._slots[j]
        for x in own[bisect_left(self._first[j], k + warmup) :]:
            if x[1] >= end:
                break
            theirs = self._where[x[0]]
            if x[2] <= end and not any(q in theirs and a <= theirs[q][1] and theirs[q][2] <= b
                                       for q, a, b in peers):  # fmt: skip
                out.append(x)
        return out

    # -- predicted clear stretches ------------------------------------------------------------
    def _clear_until(self, k: int, q: str, alarm: bool, edge: float) -> int:
        """Predicted end of ``q``'s present clear stretch; ``k`` if it is not in one."""
        starts, ends = self._runs(k, q, edge if alarm else None)
        r = bisect_left(ends, k + 1)
        return ends[r] if r < len(ends) and starts[r] <= k else k

    def _later_today(self, k: int, q: str, alarm: bool, edge: float) -> list[tuple[int, int]]:
        """Those that begin after ``k`` and before the day ends."""
        starts, ends = self._runs(k, q, edge if alarm else None)
        a = bisect_left(starts, k + 1)
        return list(zip(starts[a:], ends[a:], strict=True))

    def _runs(self, k: int, q: str, edge: float | None) -> Runs:
        """Starts and ends of the clear stretches that begin today; one that lasts since before
        today starts with the day. ``edge`` None: only the belt map closes."""
        per_day = DAY_NS // self.settings.step_ns
        if self._clear_day != k // per_day:
            self._clear_day = k // per_day
            self._clear.clear()
        if (q, edge) in self._clear:
            return self._clear[q, edge]
        assert self._outlook is not None
        t = self._outlook.tracks[q]
        a, n = self._clear_day * per_day, len(t.closed)
        b = min(a + per_day, n)
        if edge is None:
            shut = t.closed[a:b]
        else:
            shut = bytes(c or x >= edge for x, c in zip(t.highest_deg[a:b], t.closed_in_alarm[a:b],
                                                         strict=True))  # fmt: skip
        starts, ends, at = [], [], 0
        while (start := shut.find(0, at)) >= 0:
            at = shut.find(1, start)
            starts.append(a + start)
            if at >= 0:
                ends.append(a + at)
                continue
            end = b  # it goes on tomorrow
            while end < n and not (t.closed[end] if edge is None else t.closed_in_alarm[end]
                                   or t.highest_deg[end] >= edge):  # fmt: skip
                end += 1
            ends.append(end)
            break
        self._clear[q, edge] = starts, ends
        return starts, ends

    # -- the check ----------------------------------------------------------------------------
    def _failed(self, k: int, warmup: int, c: CheckSettings, works: bool | None) -> bool:
        """The payload is to stay off because it did not pass its check."""
        if k < self._until:
            return True
        if self.since != self._of:
            self._of, self._bad = self.since, 0
            self._due = 0 if self.since is None else self.since + warmup
        if self.since is None or k < self._due:
            return False
        step = self.settings.step_ns
        if works:
            self._bad, self._trusted = 0, True
            self._due = k + c.every_ns // step
            return False
        self._bad += 1
        self._due = k + c.repeat_ns // step
        if self._bad < c.failures:
            return False
        self._until, self._trusted, self._of = k + c.retry_ns // step, False, None
        self.found_dead.append(k * step)
        return True
