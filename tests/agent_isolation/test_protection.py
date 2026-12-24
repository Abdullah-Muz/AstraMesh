"""Gate P3: distributed task (re)planning cannot defeat protection. Only the agent's own
housekeeping and forecast change its mode; plans, catalogues and what messages say cannot.
RECOVERY also waits for a recent message from a peer believed available."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astramesh.agents.agent import DEFAULT_HEALTH, AgentSettings, SpacecraftAgent
from astramesh.agents.health import HealthSettings
from astramesh.agents.packets import (
    CatalogUplink,
    Housekeeping,
    NavigationFix,
    OwnTask,
    PlannedObservation,
    PlanUplink,
    PublicSlot,
    PublicTask,
    RiskForecast,
)
from astramesh.communications.messages import Delivery, Message, MessageType

S = 10**9
STEP = 10 * S
SET = AgentSettings(status_interval_ns=30 * S, status_lifetime_ns=60 * S,
                    battery_reserve_fraction=0.2)  # fmt: skip


def _hk(t: int, frac: float = 0.8, flags: tuple[str, ...] = ()) -> Housekeeping:
    return Housekeeping(t, 100.0 * frac, 100.0, 0.0, 10.0, flags)


def test_protective_mode_blocks_planned_observation_and_stops_running_one() -> None:
    a = SpacecraftAgent("sc00", ("sc01",), SET)
    a.observe(PlanUplink(0, "B0-static-greedy", 1, (PlannedObservation("T1", 0, 60 * S),)))
    a.observe(_hk(0))
    a.observe(RiskForecast(0, 0.1, 0.1, 0.1))
    assert a.payload_command(0, STEP, 0.1) == "T1"
    a.observe(_hk(STEP))
    a.observe(RiskForecast(STEP, 1.3, 0.1, 0.1))
    assert a.payload_command(STEP, STEP, 0.1) is None
    assert a.mode == "PROTECTIVE"
    assert a.execution_view()["declined"] == {"T1": "protection_protective"}


def test_cbba_agent_releases_claims_and_stops_bidding_when_protected() -> None:
    a = SpacecraftAgent("sc00", ("sc01",), SET)
    a.observe(CatalogUplink(0, "B3-cbba", ("T1",), (OwnTask("T1", 3, 600 * S, 660 * S, 0.1),),
                            10.0))  # fmt: skip
    a.step(0)
    assert [o.task_id for o in a.planned_observations()] == ["T1"]
    a.observe(_hk(STEP))
    a.observe(RiskForecast(STEP, 2.0, 0.1, 0.1))
    a.payload_command(STEP, STEP, 0.1)
    assert a.planned_observations() == ()
    msgs = a.step(2 * STEP)
    sync = [m for m in msgs if m.msg_type is MessageType.PLAN_SYNC]
    assert sync
    assert dict(sync[0].payload["z"]) == {}  # no claims while protected


def test_b4_takes_over_from_a_peer_reporting_a_protected_mode() -> None:
    a = SpacecraftAgent("sc01", ("sc00",), SET)
    slots = (PublicSlot("sc00", 900 * S, 960 * S), PublicSlot("sc01", 900 * S, 960 * S))
    a.observe(PlanUplink(0, "B4-rule-redistribution", 1, (),
                         (PublicTask("T1", 3, "sc00", slots, 0.1),)))  # fmt: skip
    status = Message("sc00", 0, 0, 60 * S, MessageType.STATUS, 1,
                     {"health": "nominal", "mode": "PROTECTIVE"})  # fmt: skip
    a.receive_messages([Delivery(status, "sc01", S)])
    assert [o.task_id for o in a.planned_observations()] == ["T1"]


junk = st.builds(
    lambda s, q, mt, payload: Delivery(Message(s, q, 0, 10**12, mt, 5, payload), "sc00", S),
    st.sampled_from(["sc01", "sc02"]), st.integers(0, 50), st.sampled_from(list(MessageType)),
    st.sampled_from([{"mode": "NOMINAL"}, {"health": "nominal", "mode": "NOMINAL"},
                     {"y": {"T1": 9.0}, "z": {"T1": "sc00"}, "s": {}}, {"bids": {"T1": 9.0}}]),
)  # fmt: skip


@settings(max_examples=150)
@given(st.lists(junk, max_size=25), st.integers(1, 5))
def test_no_message_or_plan_can_reactivate_a_protected_payload(
    batch: list[Delivery], version: int
) -> None:
    a = SpacecraftAgent("sc00", ("sc01", "sc02"), SET)
    a.observe(CatalogUplink(0, "B3-cbba", ("T1",), (OwnTask("T1", 3, 0, 600 * S, 0.1),), 10.0))
    a.observe(_hk(0, flags=("F1",)))  # critical flag: SAFE
    a.observe(RiskForecast(0, 0.0, 0.1, 0.1))
    assert a.payload_command(0, STEP, 0.1) is None
    a.receive_messages(batch)
    a.observe(PlanUplink(STEP, "B0-static-greedy", version + 100,
                         (PlannedObservation("T1", 0, 600 * S),)))  # fmt: skip
    a.step(STEP)
    for k in range(1, 20):
        a.observe(_hk(k * STEP, flags=("F1",)))
        assert a.payload_command(k * STEP, STEP, 0.1) is None
        assert a.mode == "SAFE"


def test_messages_alone_never_change_mode() -> None:
    a = SpacecraftAgent("sc00", ("sc01",), SET)
    payload: dict[str, Any] = {"health": "degraded", "mode": "SAFE"}
    for k in range(10):
        a.receive_messages([Delivery(Message("sc01", k, 0, 10**12, MessageType.STATUS, 0,
                                             payload), "sc00", S)])  # fmt: skip
    assert a.mode == "NOMINAL"


def _recovery_agent(health: HealthSettings) -> tuple[SpacecraftAgent, int]:
    """In RECOVERY after a critical fault, good battery, no fix and no peer heard yet."""
    a = SpacecraftAgent("sc00", ("sc01",), replace(SET, health=health))
    a.observe(_hk(0, flags=("F1",)))
    a.payload_command(0, STEP, 0.1)
    for k in range(1, 62):
        a.observe(_hk(k * STEP))
        a.payload_command(k * STEP, STEP, 0.1)
    assert a.mode == "RECOVERY"
    a.observe(PlanUplink(61 * STEP, "B0-static-greedy", 1,
                         (PlannedObservation("T1", 0, 10**15),)))  # fmt: skip
    assert a.payload_command(61 * STEP, STEP, 0.1) is None  # RECOVERY keeps the payload off
    return a, 62


def _hold(a: SpacecraftAgent, k0: int, *, nav: bool, status: bool) -> str:
    """400 s in which the agent gets housekeeping and, if asked, fixes and peer statuses."""
    for k in range(k0, k0 + 40):
        t = k * STEP
        a.observe(_hk(t))
        if nav:
            a.observe(NavigationFix(t, (7e6, 0.0, 0.0), (0.0, 7.5e3, 0.0), 10.0, 0.1))
        if status:
            a.receive_messages([Delivery(Message("sc01", k, t, t + 60 * S, MessageType.STATUS, 0,
                                                 {"health": "nominal"}), "sc00", t)])  # fmt: skip
        a.payload_command(t, STEP, 0.1)
    return a.mode


def test_recovery_waits_for_a_fresh_navigation_fix() -> None:
    a, k = _recovery_agent(DEFAULT_HEALTH)
    assert _hold(a, k, nav=False, status=True) == "RECOVERY"
    assert _hold(a, k + 40, nav=True, status=True) == "NOMINAL"


def test_recovery_waits_for_contact_with_a_peer_believed_up() -> None:
    """A slower health model still believes sc01 up when it was last heard 90 s ago."""
    a, k = _recovery_agent(HealthSettings(suspect_ns=3600 * S, lost_ns=7200 * S,
                                          recover_messages=2))  # fmt: skip
    a.receive_messages([Delivery(Message("sc01", 0, k * STEP, (k + 9) * STEP, MessageType.STATUS,
                                         0, {"health": "nominal"}), "sc00", k * STEP)])  # fmt: skip
    assert _hold(a, k, nav=True, status=False) == "RECOVERY"
    assert _hold(a, k + 40, nav=True, status=True) == "NOMINAL"


@pytest.mark.parametrize("lost", ["invalid", "expired"])
def test_recovery_waits_for_valid_radiation(lost: str) -> None:
    """DL-158: protected for a hazard, a critical fault takes the agent through SAFE while
    its forecast is invalid or too old. The payload stays off until valid values return."""
    a = SpacecraftAgent("sc00", (), replace(SET, forecast_max_age_ns=3600 * S))
    a.observe(PlanUplink(0, "B0-static-greedy", 1, (PlannedObservation("T1", 0, 10**15),)))

    def step(k: int, fc: RiskForecast, flags: tuple[str, ...] = ()) -> str | None:
        t = k * STEP
        a.observe(_hk(t, flags=flags))
        a.observe(NavigationFix(t, (7e6, 0.0, 0.0), (0.0, 7.5e3, 0.0), 10.0, 0.1))
        a.observe(fc)
        return a.payload_command(t, STEP, 0.1)

    def no_input(k: int) -> RiskForecast:
        if lost == "invalid":
            return RiskForecast(k * STEP, None, 0.1, 0.1, k * STEP)
        return RiskForecast(k * STEP, 0.1, 0.1, 0.1, k * STEP - 3601 * S)

    assert step(0, RiskForecast(0, 1.5, 0.1, 0.1, 0)) is None
    assert a.mode == "PROTECTIVE"
    assert step(1, no_input(1), flags=("F1",)) is None
    for k in range(2, 500):
        assert step(k, no_input(k)) is None
    assert a.mode == "RECOVERY"
    for k in range(500, 530):
        assert step(k, RiskForecast(k * STEP, 0.1, 0.1, 0.1, k * STEP)) is None
    step(530, RiskForecast(530 * STEP, 0.1, 0.1, 0.1, 530 * STEP))
    assert a.mode == "NOMINAL"


def _no_forecast_yet(service: bool, first_flags: tuple[str, ...] = ()) -> SpacecraftAgent:
    """1 h with housekeeping and fixes but no forecast packet, after ``first_flags`` at t = 0."""
    a = SpacecraftAgent("sc00", (), replace(SET, forecast_service=service))
    for k in range(360):
        t = k * STEP
        a.observe(_hk(t, flags=first_flags if k == 0 else ()))
        a.observe(NavigationFix(t, (7e6, 0.0, 0.0), (0.0, 7.5e3, 0.0), 10.0, 0.1))
        a.payload_command(t, STEP, 0.1)
    return a


def test_forecast_never_received_is_invalid_input_when_a_service_is_configured() -> None:
    """DL-160: missing from the start counts as missing: STORM_WATCH after 10 min."""
    a = _no_forecast_yet(service=True)
    assert [(t, new, why) for t, _, new, why in a.mode_history()] == [
        (610 * S, "STORM_WATCH", "forecast_invalid>600s")]  # fmt: skip
    notes = [e["note"] for e in a.drain_log() if e["kind"] == "supervisor_note"]
    assert notes == ["forecast_invalid:radiation,navcomms,orbital"]
    assert _no_forecast_yet(service=False).mode_history() == []


def test_recovery_waits_for_the_first_forecast_when_a_service_is_configured() -> None:
    """DL-160: the RECOVERY rule of DL-158 also holds before the first packet."""
    a = _no_forecast_yet(service=True, first_flags=("F1",))
    assert a.mode == "RECOVERY"
    for k in range(360, 391):
        assert a.mode == "RECOVERY"
        a.observe(_hk(k * STEP))
        a.observe(NavigationFix(k * STEP, (7e6, 0.0, 0.0), (0.0, 7.5e3, 0.0), 10.0, 0.1))
        a.observe(RiskForecast(k * STEP, 0.1, 0.1, 0.1))
        a.payload_command(k * STEP, STEP, 0.1)
    assert a.mode == "NOMINAL"
    assert _no_forecast_yet(service=False, first_flags=("F1",)).mode == "NOMINAL"


def test_older_own_packets_do_not_undo_protection() -> None:
    a = SpacecraftAgent("sc00", ("sc01",), SET)
    a.observe(PlanUplink(0, "B0-static-greedy", 1, (PlannedObservation("T1", 0, 60 * S),)))
    a.observe(_hk(STEP, flags=("F1",)))
    a.observe(_hk(0))  # older housekeeping, without the flag, arrives late
    assert a.payload_command(STEP, STEP, 0.1) is None
    assert a.mode == "SAFE"
    b = SpacecraftAgent("sc00", ("sc01",), SET)
    b.observe(PlanUplink(0, "B0-static-greedy", 1, (PlannedObservation("T1", 0, 60 * S),)))
    b.observe(_hk(STEP))
    b.observe(RiskForecast(STEP, 1.3, 0.1, 0.1))
    b.observe(RiskForecast(0, 0.1, 0.1, 0.1))  # older forecast arrives late
    assert b.payload_command(STEP, STEP, 0.1) is None
    assert b.mode == "PROTECTIVE"
