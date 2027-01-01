"""Few switch-ons a day and a payload check in the agent (DL-272): off by default, only closes."""

from __future__ import annotations

import random
from typing import Any

import pytest

from astramesh.agents.agent import AgentSettings, SpacecraftAgent
from astramesh.agents.packets import (
    CatalogUplink,
    PowerOutlook,
    PredictedTrack,
    PublicSlot,
    PublicTask,
    RiskForecast,
)
from astramesh.agents.payload_power import CheckSettings, PayloadPower, PowerSettings
from astramesh.agents.supervisor import (
    PAYLOAD_OFF,
    SCIENCE_MODES,
    STORM_CLEAR,
    TASKING_MODES,
    Supervisor,
    SupervisorSettings,
)
from astramesh.communications.messages import Delivery, MessageType

S = 10**9
STEP = 10 * S
WARM = 90  # steps
DAY = 8640
IDS = ("sc00", "sc01")


def _settings(**kw: Any) -> PowerSettings:
    return PowerSettings(STEP, **({"switch_ons_per_day": 2, "warmup_ns": WARM * STEP} | kw))


def _outlook(slots: dict[str, list[int]], steps: int = 2 * DAY, closed: range = range(0),
             high: range = range(0), worth: dict[int, int] | None = None
             ) -> PowerOutlook:  # fmt: skip
    """Tasks at these steps, 6 steps each. ``high``: latitude 70 deg there, 40 elsewhere."""
    starts = sorted({a for own in slots.values() for a in own})
    tasks = tuple(
        PublicTask(f"T{a}", (worth or {}).get(a, 1), None, tuple(
            PublicSlot(q, a * STEP, (a + 6) * STEP) for q, own in slots.items() if a in own), 0.0)
        for a in starts)  # fmt: skip
    shut = bytes(k in closed for k in range(steps))
    track = PredictedTrack(tuple(70.0 if k in high else 40.0 for k in range(steps)), shut, shut)
    return PowerOutlook(0, tasks, dict.fromkeys(slots, track), 45.0)


def _run(p: PayloadPower, steps: range, alarm: bool = False, edge: float | None = 60.0,
         off: range = range(0), works: bool | None = True) -> list[int]:  # fmt: skip
    """The steps on which the payload is ready."""
    return [
        k
        for k in steps
        if p.step(k * STEP, may=k not in off, alarm=alarm, clear_below_deg=edge, works=works)
    ]


def test_a_payload_is_switched_on_as_late_as_an_observation_allows() -> None:
    p = PayloadPower("sc00", _settings())
    p.plan(_outlook({"sc00": [1000]}))
    ready = _run(p, range(1500), off=range(5))
    assert p.switch_ons == [(1000 - WARM - 2) * STEP]  # 20 s early
    assert ready[0] == 998
    assert ready == list(range(998, 1500))


def test_one_that_is_on_at_the_start_is_free_and_ready() -> None:
    p = PayloadPower("sc00", _settings())
    p.plan(_outlook({"sc00": [1000]}))
    assert _run(p, range(50)) == list(range(50))
    assert (p.switch_ons, p.left) == ([], 2)


def test_the_belt_map_takes_the_power_and_a_restart_follows() -> None:
    p = PayloadPower("sc00", _settings())
    p.plan(_outlook({"sc00": [1000]}, closed=range(300, 310)))
    ready = _run(p, range(1100))
    assert ready == [*range(300), *range(998, 1100)]


def test_in_an_alarm_the_day_has_only_so_many_and_without_one_it_borrows() -> None:
    starts = list(range(500, 4000, 500))
    off = {k for a in starts for k in range(a + 10, a + 20)} | set(range(5))
    for alarm in (True, False):
        p = PayloadPower("sc00", _settings())
        p.plan(_outlook({"sc00": starts}))
        for k in range(4000):
            p.step(k * STEP, may=k not in off, alarm=alarm, clear_below_deg=60.0)
        assert len(p.switch_ons) == (2 if alarm else len(starts))
        p.step(4000 * STEP, may=True, alarm=alarm, clear_below_deg=60.0)
        for k in range(4001, DAY + 1):
            p.step(k * STEP, may=True, alarm=alarm, clear_below_deg=60.0)
        assert p.left == (2 if alarm else 2 + 2 - len(starts))


def test_in_an_alarm_it_waits_for_the_more_valuable_stretches() -> None:
    worth = {1000: 1, 3000: 5, 5000: 5}
    p = PayloadPower("sc00", _settings())
    p.plan(_outlook({"sc00": [1000, 3000, 5000]}, high=range(2000, 2100), worth=worth))
    _run(p, range(1000), alarm=True, off=range(5))
    assert p.switch_ons != []  # one stretch is better, and there are two switch-ons
    p = PayloadPower("sc00", _settings(switch_ons_per_day=1))
    p.plan(_outlook({"sc00": [1000, 3000, 5000]}, high=range(2000, 2100), worth=worth))
    off = range(5)
    for k in range(3000):
        p.step(k * STEP, may=k not in off and k not in range(2000, 2100), alarm=True,
               clear_below_deg=60.0)  # fmt: skip
    assert p.switch_ons == [(3000 - WARM - 2) * STEP]


def test_it_leaves_an_observation_to_a_peer_that_is_on_unless_the_news_is_old() -> None:
    for age, switches in ((0, 0), (7, 1)):
        p = PayloadPower("sc00", _settings())
        p.plan(_outlook({"sc00": [1000], "sc01": [1000]}))
        for k in range(1000):
            p.hear("sc01", (k - 1 - age) * STEP, {"since_ns": 0, "left": 0, "alarm": False})
            p.step(k * STEP, may=k > 5, alarm=False, clear_below_deg=60.0)
        assert len(p.switch_ons) == switches


def test_a_peer_with_more_switch_ons_left_goes_first() -> None:
    p = PayloadPower("sc00", _settings())
    p.plan(_outlook({"sc00": [1000], "sc01": [1000]}))
    for k in range(1000):
        p.hear("sc01", (k - 1) * STEP, {"since_ns": None, "left": 3, "alarm": False})
        p.step(k * STEP, may=k > 5, alarm=False, clear_below_deg=60.0)
    lead = WARM + 3 + 2  # one peer: 30 s of turn and 20 s early
    assert p.switch_ons == [(1000 - lead + 3) * STEP]


@pytest.mark.parametrize("bad", [
    None, 3, {}, {"since_ns": "x", "left": 1, "alarm": False},
    {"since_ns": 0, "left": None, "alarm": False}, {"since_ns": 0, "left": 1, "alarm": 1},
    {"since_ns": True, "left": 1, "alarm": False},
])  # fmt: skip
def test_a_report_that_is_not_well_formed_is_not_used(bad: Any) -> None:
    p = PayloadPower("sc00", _settings())
    p.hear("sc01", 0, bad)
    assert p._heard == {}


def test_a_check_switches_a_dead_payload_off_and_the_peers_are_told() -> None:
    check = CheckSettings()
    p = PayloadPower("sc00", _settings(check=check))
    p.plan(_outlook({"sc00": [1000, 9500, 9800]}))
    assert _run(p, range(200)) == list(range(200))
    assert p.report() == {"since_ns": -WARM * STEP, "left": 2, "alarm": False}
    dead = _run(p, range(200, 800), works=False)
    assert dead == list(range(200, 216))  # due at 210, the second result a minute later
    assert p.found_dead == [216 * STEP]
    assert p.report() == {"since_ns": None, "left": 0, "alarm": False}
    _run(p, range(800, 9400), works=False)
    assert p.since is None  # off for a day
    seen = []
    for k in range(9400, 9520):
        on = p.step(k * STEP, may=True, alarm=False, clear_below_deg=60.0, works=True)
        seen.append((p.since is not None, on, p.report()["since_ns"] is not None))
    assert seen[-1] == (True, True, True)
    assert all(told == ready for _, ready, told in seen)  # while it warms up it is not told


def test_no_result_is_a_bad_result() -> None:
    p = PayloadPower("sc00", _settings(check=CheckSettings()))
    p.plan(_outlook({"sc00": [1000]}))
    _run(p, range(100), works=None)
    assert p.found_dead == [6 * STEP]


def test_settings_and_plans_that_make_no_sense_are_refused() -> None:
    for bad in ({"switch_ons_per_day": 0}, {"warmup_ns": 5 * S}, {"warmup_ns": -STEP}):
        with pytest.raises(ValueError, match=r"switch-on|step"):
            _settings(**bad)
    with pytest.raises(ValueError, match="positive"):
        CheckSettings(failures=0)
    with pytest.raises(ValueError, match="predicted track"):
        PayloadPower("sc09", _settings()).plan(_outlook({"sc00": [1000]}))
    with pytest.raises(ValueError, match="every step"):
        PredictedTrack((1.0,), b"", b"\0")
    with pytest.raises(RuntimeError, match="outlook"):
        PayloadPower("sc00", _settings()).step(0, may=True, alarm=False, clear_below_deg=None)


def test_the_supervisor_can_only_be_closed_further_and_runs_on_beneath() -> None:
    rng = random.Random(3)
    closed = 0
    for _ in range(12):
        kw: dict[str, Any] = {"per_pass": True, "missing_feed_ns": 240 * STEP}
        base, new = Supervisor(SupervisorSettings(**kw)), Supervisor(SupervisorSettings(**kw))
        rad, age, on, gone = 0.0, 0, True, False
        for k in range(3000):
            on = on if rng.random() > 0.02 else not on
            gone = gone if rng.random() > 0.003 else not gone
            rad = rng.choice([0.0, 0.7, 1.2]) if rng.random() < 0.01 else rad
            age = age + 1 if gone else 0
            args: dict[str, Any] = {
                "battery_fraction": 0.9, "critical_flags": ("x",) if rng.random() < 3e-4 else (),
                "risks": {"radiation": None if gone else rad, "navcomms": 0.0, "orbital": 0.0},
                "forecast_enabled": True, "track_clear": (k // 40) % 2 == 0 and not gone,
                "feed_age_ns": age * STEP, "blind_clear": (k // 50) % 3 == 0}  # fmt: skip
            asked: list[tuple[bool, bool, bool]] = []

            def power(may: bool, alarm: bool, blind: bool, on: bool = on,
                      asked: list[tuple[bool, bool, bool]] = asked) -> bool:  # fmt: skip
                asked.append((may, alarm, blind))
                return may and on

            base.update(k * STEP, **args)
            new.update(k * STEP, **args, power=power)
            may = base.mode in SCIENCE_MODES
            assert new.mode == (PAYLOAD_OFF if may and not on else base.mode)
            assert asked[0][0] == may
            assert asked[0][1] or base.mode != STORM_CLEAR
            assert asked[0][2] == (age >= 240)
            closed += may and not on
        assert [x[1] for x in new.history][1:] == [x[2] for x in new.history][:-1]
        assert all(x[1] != x[2] for x in new.history)
    assert closed > 1000
    assert PAYLOAD_OFF not in TASKING_MODES


def _agents(power: PowerSettings | None) -> list[SpacecraftAgent]:
    out = []
    for a in IDS:
        x = SpacecraftAgent(a, tuple(q for q in IDS if q != a),
                            AgentSettings(30 * S, 60 * S, power=power))  # fmt: skip
        x.observe(CatalogUplink(0, "B3-cbba+timeout", ("T1000",), (), 100.0))
        x.observe(_outlook({"sc00": [1000], "sc01": [1000]}))
        out.append(x)
    return out


def test_the_reports_travel_with_the_messages_of_the_planner() -> None:
    one, two = _agents(_settings())
    one._supervise(0)
    sent = one.step(0)
    assert {m.msg_type for m in sent} == {MessageType.STATUS, MessageType.PLAN_SYNC}
    assert all(m.payload["power"]["left"] == 2 for m in sent)
    two.receive_messages([Delivery(sent[-1], "sc01", STEP // 2)])
    assert two._power is not None
    assert two._power._heard == {"sc00": (0, -WARM, 2, False)}


def test_off_by_default_nothing_changes_in_an_agent_or_its_messages() -> None:
    one, two = _agents(None)
    one._supervise(0)
    sent = one.step(0)
    assert all("power" not in m.payload for m in sent)
    two.receive_messages([Delivery(m, "sc01", STEP // 2) for m in sent])
    assert two.power_state() is None
    assert two.rejected_counts()["malformed_payload"] == 0


def test_an_old_reading_or_a_missing_feed_leaves_only_the_widest_edge() -> None:
    a = _agents(_settings())[0]
    got = []
    assert a._power is not None

    def step(now_ns: int, *, clear_below_deg: float | None, **_: Any) -> bool:
        got.append(clear_below_deg)
        return True

    object.__setattr__(a.settings, "forecast_max_age_ns", 100 * STEP)
    a._power = type("Spy", (), {"step": staticmethod(step)})()
    a._powered(0, True, True, False)
    a.observe(RiskForecast(0, 1.0, 0.0, 0.0, 0, clear_below_deg=55.0))
    a._powered(50 * STEP, True, True, False)
    a._powered(50 * STEP, True, True, True)
    a._powered(101 * STEP, True, True, False)
    assert got == [None, 55.0, None, None]
