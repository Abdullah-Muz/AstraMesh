"""B4 provisional hand-on (DL-162), agent level: a task handed on for protection is the new
owner's once its STATUS confirms it, and goes back to the holder if nobody does. Off by
default. No simulator: ticks of 10 s, messages arrive after 1 s."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace

import pytest

from astramesh.agents.agent import AgentSettings, SpacecraftAgent
from astramesh.agents.packets import (
    GroundNotice,
    Housekeeping,
    NavigationFix,
    PlannedObservation,
    PlanUplink,
    PublicSlot,
    PublicTask,
    RiskForecast,
)
from astramesh.agents.supervisor import SupervisorSettings
from astramesh.communications.messages import Delivery, Message, MessageType

S = 10**9
STEP = 10 * S
IDS = ("sc00", "sc01", "sc02", "sc03")
OWN = {sc: [f"T{i}"] for i, sc in enumerate(IDS)}
NEVER = 10**9
SHORT = SupervisorSettings(release_dwell_ns=300 * S)  # out of the tasking modes 10 min or more
Drop = Callable[[str, str, int], bool]  # (sender, receiver, created [s]) -> lost


class Team:
    """Four B4 agents. Each owns one task that all can do (or those in ``able``), in disjoint
    slots from ``first_s``. Radiation is high while ``enter[sc] <= t < leave[sc]`` [s]; in
    STORM_WATCH before, or in NOMINAL (``watch`` False)."""

    def __init__(
        self,
        on: bool = True,
        first_s: int = 7200,
        phase: tuple[int, ...] = (0, 0, 0, 0),
        watch: bool = True,
        able: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self.t = 0
        self.rest = 0.7 if watch else 0.1
        self.queue: list[Delivery] = []
        self.enter: dict[str, int] = {}
        self.leave: dict[str, int] = {}
        self.flags: dict[str, tuple[str, ...]] = {}
        self.silent: dict[str, int] = {}  # spacecraft -> radio off from this time [s]
        self.tasks = [
            PublicTask(f"T{i}", 3, IDS[i], tuple(
                PublicSlot(sc, (first_s + 600 * i) * S, (first_s + 60 + 600 * i) * S)
                for sc in (able or {}).get(f"T{i}", IDS)), 0.1)
            for i in range(4)
        ]  # fmt: skip
        self.agents: dict[str, SpacecraftAgent] = {}
        for i, me in enumerate(IDS):
            a = SpacecraftAgent(me, tuple(p for p in IDS if p != me), AgentSettings(
                30 * S, 60 * S, supervisor=SHORT, provisional_hand_on=on))  # fmt: skip
            s = next(x for x in self.tasks[i].slots if x.spacecraft == me)
            a.observe(PlanUplink(0, "B4-rule-redistribution", 1,
                                 (PlannedObservation(f"T{i}", s.start_ns, s.stop_ns),),
                                 tuple(self.tasks)))  # fmt: skip
            a._next_status_ns = phase[i] * S
            self.agents[me] = a

    def run(self, until_s: int, drop: Drop = lambda *_: False, copies: int = 1) -> Team:
        """Advance to ``until_s``; every message to a receiver is sent ``copies`` times."""
        while self.t < until_s:
            now = self.t * S
            due = [d for d in self.queue if d.delivered_ns <= now]
            self.queue = [d for d in self.queue if d.delivered_ns > now]
            for d in due:
                self.agents[d.receiver].receive_messages([d])
            out: list[Message] = []
            for sc, a in self.agents.items():
                a.observe(Housekeeping(now, 80.0, 100.0, 0.0, 10.0, self.flags.get(sc, ())))
                a.observe(NavigationFix(now, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0, 1.0))
                high = self.enter.get(sc, NEVER) <= self.t < self.leave.get(sc, NEVER)
                a.observe(RiskForecast(now, 1.5 if high else self.rest, 0.1, 0.1))
                a.payload_command(now, STEP, 0.0)
                out += a.step(now)
            for m in out:
                if self.t >= self.silent.get(m.sender, NEVER):
                    continue
                for sc in IDS:
                    if (sc != m.sender and not drop(m.sender, sc, self.t)
                            and self.t < self.silent.get(sc, NEVER)):  # fmt: skip
                        self.queue += [Delivery(m, sc, now + S)] * copies
            self.t += 10
        return self

    def plans(self) -> dict[str, list[str]]:
        return {sc: sorted(o.task_id for o in a.planned_observations())
                for sc, a in self.agents.items()}  # fmt: skip

    def planned(self) -> list[str]:
        return sorted(x for p in self.plans().values() for x in p)

    def views(self) -> set[tuple[str | None, ...]]:
        """The owners of T0 - T3 in each agent's view."""
        return {tuple(a._public[t.task_id].owner for t in self.tasks)
                for a in self.agents.values()}  # fmt: skip


def _enter(team: Team, at: dict[str, int]) -> Team:
    team.enter = at
    return team


# -- the DL-155 failure ---------------------------------------------------------------------
def test_same_step_entry_keeps_every_task_with_its_holder() -> None:
    off = _enter(Team(on=False), dict.fromkeys(IDS, 100)).run(300)
    on = _enter(Team(), dict.fromkeys(IDS, 100)).run(300)
    assert off.planned() == []  # DL-155: B4 loses every task
    assert on.plans() == OWN
    assert on.views() == {IDS}


@pytest.mark.parametrize("enter", [
    {"sc00": 100}, {"sc00": 100, "sc01": 100}, {"sc00": 100, "sc01": 110},
    {"sc00": 100, "sc01": 110, "sc02": 120}, {"sc00": 100, "sc01": 110, "sc02": 120, "sc03": 130},
    {"sc01": 100, "sc02": 100, "sc03": 110, "sc00": 110}, {"sc03": 100, "sc00": 200},
])  # fmt: skip
def test_each_task_has_one_owner_and_one_plan(enter: dict[str, int]) -> None:
    team = _enter(Team(), enter).run(400)
    assert team.planned() == ["T0", "T1", "T2", "T3"]
    assert len(team.views()) == 1
    if len(enter) < 4:  # someone can still observe: nothing stays with a protected holder
        assert all(not p for sc, p in team.plans().items() if sc in enter)


def test_two_holders_handing_on_to_each_other() -> None:
    # sc00 gives T0 to sc01 and sc01 gives T1 to sc00, in the same step
    team = _enter(Team(), {"sc00": 100, "sc01": 100}).run(300)
    assert team.plans() == {"sc00": [], "sc01": [], "sc02": ["T0", "T1", "T2"], "sc03": ["T3"]}
    assert team.views() == {("sc02", "sc02", "sc02", "sc03")}


def test_a_confirmed_task_stays_with_its_new_owner() -> None:
    # sc00 reports as the owner of T3 at 110 s; its own exit at 200 s finds nobody left
    team = _enter(Team(), {"sc03": 100, "sc01": 150, "sc02": 150, "sc00": 200}).run(400)
    assert team.plans() == {"sc00": ["T0", "T1", "T2", "T3"], "sc01": [], "sc02": [], "sc03": []}
    assert len(team.views()) == 1


# -- when a hand-on may be confirmed ----------------------------------------------------------
def test_a_status_before_the_own_exit_report_confirms_nothing() -> None:
    # Status reports 30 s apart, sc03's at 20, 50, ... s. It leaves at 100 s and reports it at
    # 110 s. sc00's report of 100 s still names a tasking mode but knows nothing of the exit.
    team = _enter(Team(phase=(10, 10, 10, 20), watch=False), {"sc03": 100}).run(110)
    held = team.agents["sc03"]._held["T3"]
    assert (held.holder, held.since_ns) == ("sc03", None)
    team.run(120)
    held = team.agents["sc03"]._held["T3"]
    assert held.since_ns == 110 * S
    team.run(150)
    assert team.plans()["sc00"] == ["T0", "T3"]
    assert all("T3" not in a._held for a in team.agents.values())  # confirmed in every view


def test_a_successor_of_the_new_owner_cannot_confirm_before_the_own_report_either() -> None:
    """sc00 and sc03 leave at 100 s. sc03 gives T3 to sc00, hears of sc00's exit and gives it to
    sc01, but reports its own exit only at 120 s. sc01's report of 110 s has a new plan (with
    T0), not T3; it leaves at 120 s, so T3 has to go back to sc03."""
    team = Team(phase=(10, 20, 0, 0), watch=False)
    _enter(team, {"sc00": 100, "sc03": 100, "sc01": 120, "sc02": 120}).run(400)
    assert team.plans()["sc03"] == ["T3"]
    assert team.planned() == ["T0", "T1", "T2", "T3"]


def test_a_lower_agent_whose_exit_is_unreported_confirms_nothing_either() -> None:
    """sc02 and sc03 report their exit at 110 s, sc00 its own only at 120 s. Until then sc01
    leaves T2 to sc00, but takes T3, which sc00 cannot do: its report of 120 s has a new plan
    without T2. sc00 must not read it as confirming T2, or its view of the owner is wrong for
    good."""
    team = Team(phase=(0, 0, 20, 20), watch=False, able={"T3": ("sc01", "sc03")})
    _enter(team, {"sc00": 100, "sc02": 100, "sc03": 100, "sc01": 130}).run(400)
    assert len(team.views()) == 1
    assert team.plans()["sc02"] == ["T2"]


@pytest.mark.parametrize("seed", [*range(20), 25, 32, 61])
def test_no_task_is_lost_or_doubled_when_every_message_arrives(seed: int) -> None:
    """Random entry times within 50 s, twice, and reports in any phase: every task has one
    plan and all views agree. The first prototype failed this: a peer's report counted as a
    confirmation before the agent's own exit was reported."""
    rng = random.Random(seed)
    team = Team(first_s=9000, phase=tuple(rng.randrange(0, 30, 10) for _ in IDS), watch=False)
    for start in (200, 2400):
        team.enter = {sc: start + rng.randrange(0, 60, 10) for sc in IDS if rng.random() < 0.9}
        team.leave = {sc: t + rng.randrange(10, 600, 10) for sc, t in team.enter.items()}
        team.run(start + 2100)
        assert team.planned() == ["T0", "T1", "T2", "T3"]
        assert len(team.views()) == 1


# -- lost, late, duplicated and out-of-order reports --------------------------------------------
def test_an_owner_that_missed_the_exit_report_does_not_confirm() -> None:
    """sc03's exit report of 100 s is lost to sc00, which goes on reporting a tasking mode and
    leaves at 120 s, before the next one (130 s). Its plan never changed, so nobody takes its
    reports for a confirmation and T3 goes back to sc03."""

    def drop(sender: str, receiver: str, t: int) -> bool:
        return (sender, receiver, t) == ("sc03", "sc00", 100)

    enter = {"sc03": 100, "sc00": 120, "sc01": 120, "sc02": 120}
    team = _enter(Team(), enter).run(400, drop)
    assert team.plans()["sc03"] == ["T3"]
    assert team.planned().count("T3") == 1
    late = _enter(Team(), {"sc03": 100}).run(400, drop)  # sc00 stays: the next report serves
    assert late.plans()["sc00"] == ["T0", "T3"]
    assert late.planned() == ["T0", "T1", "T2", "T3"]


def test_a_lost_confirmation_can_double_a_task() -> None:
    """The known limit: sc00 confirms T3 once, only sc03 misses it, and sc00 leaves before its
    next report. Both keep T3. B4 loses all four tasks here."""

    def drop(sender: str, receiver: str, t: int) -> bool:
        return (sender, receiver) == ("sc00", "sc03") and t == 110

    enter = {"sc03": 100, "sc00": 120, "sc01": 120, "sc02": 120}
    assert _enter(Team(), enter).run(400, drop).planned() == ["T0", "T1", "T2", "T3", "T3"]
    assert _enter(Team(on=False), enter).run(400, drop).planned() == []


def test_duplicated_reports_change_nothing() -> None:
    enter = {"sc00": 100, "sc01": 110, "sc02": 120, "sc03": 130}
    one, three = (_enter(Team(), enter).run(400, copies=n) for n in (1, 3))
    assert one.plans() == three.plans()
    assert one.views() == three.views()


def test_late_and_out_of_order_reports_confirm_nothing() -> None:
    team = _enter(Team(), dict.fromkeys(IDS, 100)).run(110)
    a = team.agents["sc03"]
    assert a._held["T3"].since_ns == 100 * S
    old = Message("sc00", 900, 90 * S, 150 * S, MessageType.STATUS,
                  9, {"mode": "STORM_WATCH"})  # fmt: skip
    a.receive_messages([Delivery(old, "sc03", 111 * S)])  # created before the exit report
    assert "T3" in a._held
    newer = replace(old, seq=899, created_ns=110 * S)  # a lower number than one already seen
    a.receive_messages([Delivery(newer, "sc03", 112 * S)])
    assert a.rejected_counts()["stale"] == 1
    assert "T3" in a._held
    a.receive_messages([Delivery(replace(newer, seq=901, plan_version=10), "sc03", 113 * S)])
    assert "T3" not in a._held  # a newer report with a newer plan does confirm


def test_a_new_plan_ends_the_open_hand_ons_of_the_old_one() -> None:
    team = _enter(Team(), {"sc03": 100}).run(110)
    a = team.agents["sc03"]
    assert "T3" in a._held
    a.observe(PlanUplink(110 * S, "B4-rule-redistribution", 50, (), tuple(team.tasks[:1])))
    assert a._held == {}
    team.run(200)  # the next reports find nothing of the old plan


# -- failures ---------------------------------------------------------------------------------
def test_a_new_owner_that_goes_silent_before_confirming() -> None:
    # sc00 is given T3 and is never heard again; sc01 and sc02 are protected
    team = Team()
    team.silent = {"sc00": 100}
    _enter(team, dict.fromkeys(IDS[1:], 100)).run(350)
    assert team.plans()["sc03"] == []  # not yet believed lost
    team.run(500)
    assert team.plans()["sc03"] == ["T3"]  # lost after 300 s: back to the holder
    team.agents["sc00"]._plan = ()
    assert team.planned() == ["T1", "T2", "T3"]


@pytest.mark.parametrize("why", ["lost", "degraded"])
def test_a_holder_that_cannot_use_the_task_does_not_get_it_back(why: str) -> None:
    # sc00 has T3 unconfirmed when sc03 fails (or its payload does) and sc00 has to leave
    team = _enter(Team(), {"sc03": 100, "sc01": 100, "sc02": 100}).run(110)
    a = team.agents["sc00"]
    a.receive_messages([d for d in team.queue if d.receiver == "sc00"])
    assert a._held["T3"].holder == "sc03"
    if why == "lost":
        a.observe(GroundNotice(111 * S, ("sc03",)))
    else:
        bad = Message("sc03", 900, 111 * S, 171 * S, MessageType.STATUS, 2,
                      {"mode": "PROTECTIVE", "payload": "degraded"})  # fmt: skip
        a.receive_messages([Delivery(bad, "sc00", 112 * S)])
    a.observe(RiskForecast(120 * S, 1.5, 0.1, 0.1))
    a.payload_command(120 * S, STEP, 0.0)
    assert [o.task_id for o in a.planned_observations()] == ["T0", "T3"]


def test_a_holder_in_safe_gets_its_task_back() -> None:
    team = Team()
    team.flags = {"sc03": ("thermal",)}
    _enter(team, dict.fromkeys(IDS[:3], 0)).run(100)
    assert team.agents["sc03"].mode == "SAFE"
    assert team.plans() == OWN
    team.agents["sc03"].payload_command(7200 * S + 1800 * S, STEP, 0.0)
    assert team.agents["sc03"].mode == "SAFE"  # and the supervisor still decides


# -- time passes ------------------------------------------------------------------------------
def test_a_task_whose_slot_has_passed_is_not_planned_again() -> None:
    # T0 starts at 200 s. sc01 is silent; the others learn it only 300 s later
    team = Team(first_s=200)
    team.silent = {"sc01": 100}
    _enter(team, {"sc00": 100, "sc02": 100, "sc03": 100}).run(600)
    a = team.agents["sc00"]
    assert a._public["T0"].owner == "sc00"
    assert team.plans()["sc00"] == []


def test_a_task_already_done_is_not_done_again_after_its_return() -> None:
    # sc03 has already observed T3, but peers have later slots: B4 hands it on all the same
    team = _enter(Team(), dict.fromkeys(IDS, 100))
    team.leave = dict.fromkeys(IDS, 200)
    a = team.agents["sc03"]
    a._finished.add("T3")
    team.run(1500)
    assert a._public["T3"].owner == "sc03"
    start = team.tasks[3].slots[3].start_ns
    a.observe(RiskForecast(start, 0.7, 0.1, 0.1))
    assert a.payload_command(start, STEP, 0.0) is None
    assert a.mode == "STORM_WATCH"


def test_the_holder_observes_after_its_return_to_science() -> None:
    team = _enter(Team(), dict.fromkeys(IDS, 100))
    team.leave = dict.fromkeys(IDS, 200)
    team.run(1500)
    assert {a.mode for a in team.agents.values()} <= {"NOMINAL", "STORM_WATCH"}
    for i, sc in enumerate(IDS):
        s = team.tasks[i].slots[i]
        a = team.agents[sc]
        a.observe(RiskForecast(s.start_ns, 0.7, 0.1, 0.1))
        assert a.payload_command(s.start_ns, STEP, 0.0) == f"T{i}"
    # while protected the supervisor refused, whatever the plan said
    held = _enter(Team(), dict.fromkeys(IDS, 100)).run(300).agents["sc00"]
    held.observe(RiskForecast(7200 * S, 1.5, 0.1, 0.1))
    assert held.payload_command(7200 * S, STEP, 0.0) is None


def test_the_supervisor_and_the_messages_are_the_same_with_and_without() -> None:
    teams = [_enter(Team(on=on), {"sc00": 100, "sc01": 110, "sc02": 120, "sc03": 130})
             for on in (False, True)]  # fmt: skip
    for t in teams:
        t.leave = dict.fromkeys(IDS, 400)
        t.run(1500)
    off, on = teams
    for sc in IDS:
        assert off.agents[sc].mode_history() == on.agents[sc].mode_history()
        assert off.agents[sc]._seq == on.agents[sc]._seq  # as many messages sent
        fields = [set(a._status(1500 * S).payload) for a in (off.agents[sc], on.agents[sc])]
        assert fields[0] == fields[1]
    assert all(not a._held for a in off.agents.values())


def test_an_agent_counts_its_own_return_only_once_it_has_reported_it() -> None:
    """Peers judge an agent by its last STATUS, so it must do the same: one that has not reported
    its return takes nothing over, and leaving again hands nothing on."""
    team = _enter(Team(watch=False), {"sc00": 100})
    team.leave = {"sc00": 200}
    a = team.agents["sc00"]
    while a.mode != "NOMINAL" or team.t < 200:
        team.run(team.t + 10)
        a._next_status_ns = NEVER * S if a.mode == "RECOVERY" else a._next_status_ns
    assert not a._can_take("sc00", {})
    before = {k: t.owner for k, t in a._public.items()}
    team.enter["sc00"], team.leave["sc00"] = team.t, NEVER
    team.run(team.t + 10)
    assert a.mode == "PROTECTIVE"
    assert {k: t.owner for k, t in a._public.items()} == before
