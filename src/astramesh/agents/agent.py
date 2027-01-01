"""``SpacecraftAgent``: local state, message handling, outbound queue (spec §5.1-§5.3).

Phase 2 increment 1 implements the communication-facing parts of an agent:

* ``observe``: accept its own navigation fixes (sensor packets).
* ``receive_messages``: validate delivered messages and update the peer table.
* ``step``: emit due periodic messages (status) into the outbound queue, which
  the simulator collects; the agent never sends anything itself.

Message acceptance rules (applied in this order; the first that fails rejects
the message and increments a per-reason counter; nothing else changes):

1. ``malformed``      - not a :class:`Delivery` of a :class:`Message`, or addressed
                        to another receiver.
2. ``from_self``      - sender is this agent.
3. ``unknown_sender`` - sender is not a configured peer.
4. ``expired``        - delivery time is at or after ``expires_ns``.
5. ``duplicate``      - (sender, seq) already accepted.
6. ``unhandled_type`` - a message type this agent does not handle yet.
7. ``stale``          - seq lower than the newest accepted from that sender (an
                        older message must not overwrite newer peer state).

The plan (``plan_version``) is not modified by any message in this increment;
allocation logic comes later. Nothing in this module may import simulator,
dynamics-truth, scenario, or network modules (checked by tests).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any

from astramesh.agents.auction import AuctionState
from astramesh.agents.cbba import CbbaState
from astramesh.agents.handover import HandoverAction, HandoverObservation, HandoverPolicy
from astramesh.agents.health import (
    AVAILABLE_BELIEFS,
    UNAVAILABLE_BELIEFS,
    HealthSettings,
    HealthTracker,
    PayloadBelief,
    PayloadSettings,
)
from astramesh.agents.packets import (
    CatalogUplink,
    GroundNotice,
    Housekeeping,
    NavigationFix,
    PayloadCheck,
    PlannedObservation,
    PlanUplink,
    PowerOutlook,
    PublicTask,
    RiskForecast,
    SelfCheck,
    TrackOutlook,
)
from astramesh.agents.payload_power import PayloadPower, PowerSettings
from astramesh.agents.supervisor import (
    NOMINAL,
    STORM_WATCH,
    TASKING_MODES,
    Supervisor,
    SupervisorSettings,
)
from astramesh.communications.messages import Delivery, Message, MessageType

REJECT_REASONS = (
    "malformed",
    "from_self",
    "unknown_sender",
    "expired",
    "duplicate",
    "unhandled_type",
    "stale",
    "malformed_payload",
)
HANDLED_TYPES = frozenset({MessageType.STATUS})
ALLOCATION_TYPES = {
    "B2-auction": MessageType.TASK_BID,
    "B3-cbba": MessageType.PLAN_SYNC,
    "B3-cbba+timeout": MessageType.PLAN_SYNC,
}
REDISTRIBUTING = {"B3-cbba+timeout", "B4-rule-redistribution"}  # react to lost peers (DL-052)
DEFAULT_SUPERVISOR = SupervisorSettings()
DEFAULT_HEALTH = HealthSettings(suspect_ns=90 * 10**9, lost_ns=300 * 10**9, recover_messages=2)


@dataclass(frozen=True, slots=True)
class OwnershipSync:
    """B4 ownership re-sync settings (DL-122)."""

    horizon_ns: int  # claim only own slots starting within this, or in progress
    grace_status_intervals: int  # orphan grace after this view last changed the owner

    def __post_init__(self) -> None:
        if self.horizon_ns <= 0 or self.grace_status_intervals < 1:
            raise ValueError("ownership_sync needs a positive horizon and grace >= 1")


@dataclass(frozen=True, slots=True)
class AgentSettings:
    status_interval_ns: int
    status_lifetime_ns: int
    battery_reserve_fraction: float = 0.0  # do not start an observation below this charge
    allocation_lifetime_ns: int = 20_000_000_000  # task_bid / plan_sync expiry (DL-045)
    auction_deadline_ns: int = 5_000_000_000  # B2 decides at the first round at/after this
    health: HealthSettings = DEFAULT_HEALTH
    supervisor: SupervisorSettings = DEFAULT_SUPERVISOR
    watch_status_interval_ns: int = 10 * 10**9  # STORM_WATCH monitoring (DL-056)
    recovery_nav_max_age_ns: int = 60 * 10**9
    recovery_peer_heard_ns: int = 90 * 10**9
    payload_check: PayloadSettings | None = None  # H-C onboard detector (DL-066)
    forecast_max_age_ns: int | None = None  # environment inputs expire (DL-090)
    handover: HandoverPolicy | None = None  # None = reactive baseline (DL-094)
    share_window: bool = True  # announce the window in status (False: ablation)
    ownership_sync: OwnershipSync | None = None  # None = B4 as recorded (DL-122)
    status_on_mode_change: bool = False  # extra STATUS on entering/leaving tasking (DL-146)
    provisional_hand_on: bool = False  # B4: a hand-on needs confirmation (DL-162)
    supervisor_enabled: bool = True  # False = H4 "without" arm: shadow supervisor (DL-146)
    forecast_service: bool = False  # True: nothing received yet is invalid input (DL-160)
    power: PowerSettings | None = None  # few switch-ons and a payload check (DL-272)

    def __post_init__(self) -> None:
        if self.status_interval_ns <= 0 or self.status_lifetime_ns <= 0:
            raise ValueError("intervals must be positive")
        if self.forecast_max_age_ns is not None and self.forecast_max_age_ns <= 0:
            raise ValueError("forecast_max_age_ns must be positive")
        if not 0.0 <= self.battery_reserve_fraction < 1.0:
            raise ValueError("battery_reserve_fraction must be in [0, 1)")


@dataclass(frozen=True, slots=True)
class HandOn:
    """A task handed on for protection that its new owner has not confirmed yet (DL-162)."""

    holder: str  # the spacecraft it came from; it goes back there if nobody confirms it
    since_ns: int | None  # only a STATUS of the owner created after this can confirm it;
    # None until this agent's own exit is reported: peers may still count on this agent
    planned: bool  # this agent is the holder and had the task in its plan
    version: int = -1  # the owner's plan version before that; taking tasks over raises it


@dataclass(slots=True)
class PeerRecord:
    """What this agent believes about a peer, from delivered messages only."""

    newest_seq: int = -1
    last_heard_ns: int | None = None
    last_status_created_ns: int | None = None
    reported_plan_version: int | None = None
    reported_r_m: tuple[float, ...] | None = None
    reported_mode: str | None = None
    reported_payload: str | None = None  # "ok" / "degraded" (H-C status field)
    window_end_ns: int | None = None  # announced handover window end (DL-094)
    claims: frozenset[str] | None = None  # peer's latest B4 claims (DL-122)
    claims_created_ns: int | None = None  # creation time of the status that carried them


@dataclass(slots=True)
class SpacecraftAgent:
    agent_id: str
    peers: tuple[str, ...]
    settings: AgentSettings
    plan_version: int = 0
    _seq: int = 0
    _nav: NavigationFix | None = None
    _next_status_ns: int = 0
    _peer_table: dict[str, PeerRecord] = field(default_factory=dict)
    _accepted: set[tuple[str, int]] = field(default_factory=set)
    _rejected: Counter[str] = field(default_factory=Counter)
    _outbox: list[Message] = field(default_factory=list)
    _log: list[dict[str, Any]] = field(default_factory=list)
    _hk: Housekeeping | None = None
    _plan: tuple[PlannedObservation, ...] = ()
    _plan_algorithm: str | None = None
    _observing: PlannedObservation | None = None
    _alloc: CbbaState | AuctionState | None = None
    _last_plan_change_ns: int | None = None
    _health: HealthTracker | None = None
    _sup: Supervisor | None = None
    _sup_seen: int = 0
    _forecast: RiskForecast | None = None
    _new_reading_ns: int = 0  # when the latest new valid radiation input came (DL-266)
    _outlook: TrackOutlook | None = None
    _power: PayloadPower | None = None  # DL-272
    _self_check: SelfCheck | None = None
    _history_seen: int = 0
    _public: dict[str, PublicTask] = field(default_factory=dict)
    _finished: set[str] = field(default_factory=set)
    _declined: dict[str, str] = field(default_factory=dict)
    _payload: PayloadBelief | None = None
    _window_end_ns: int | None = None  # own announced window end (DL-094)
    _owner_set_ns: dict[str, int] = field(default_factory=dict)  # re-sync (DL-122)
    _view_since_ns: int = 0  # re-sync: when the plan was accepted
    _held: dict[str, HandOn] = field(default_factory=dict)  # unconfirmed hand-ons (DL-162)
    _exit_unreported: bool = False  # no STATUS yet says that this agent takes no tasks (DL-162)
    _reported_tasking: bool = True  # own latest STATUS names a tasking mode (as peers assume)
    _reported_version: int | None = None  # plan version in this agent's latest STATUS (DL-162)

    def __post_init__(self) -> None:
        if self.agent_id in self.peers:
            raise ValueError("an agent cannot be its own peer")
        self._peer_table = {p: PeerRecord() for p in self.peers}
        self._health = HealthTracker(self.settings.health, self.peers)
        self._sup = Supervisor(self.settings.supervisor)
        if self.settings.payload_check is not None:
            self._payload = PayloadBelief(self.settings.payload_check)
        if self.settings.power is not None:
            self._power = PayloadPower(self.agent_id, self.settings.power)

    @property
    def payload_degraded(self) -> bool:
        """Own belief that the payload is degraded (H-C only; always False otherwise)."""
        return self._payload is not None and self._payload.degraded

    # -- inputs -----------------------------------------------------------------
    def observe(
        self,
        packet: NavigationFix
        | TrackOutlook
        | Housekeeping
        | PlanUplink
        | CatalogUplink
        | GroundNotice
        | RiskForecast
        | PayloadCheck
        | PowerOutlook
        | SelfCheck,
    ) -> None:
        if isinstance(packet, NavigationFix):
            if self._nav is None or packet.t_ns >= self._nav.t_ns:
                self._nav = packet
        elif isinstance(packet, Housekeeping):
            if self._hk is None or packet.t_ns >= self._hk.t_ns:
                self._hk = packet
        elif isinstance(packet, CatalogUplink):
            if self._alloc is not None or packet.algorithm not in ALLOCATION_TYPES:
                self._log.append({"kind": "catalog_rejected", "algorithm": packet.algorithm})
                return
            if packet.algorithm.startswith("B3-cbba"):
                self._alloc = CbbaState(self.agent_id, packet)
            else:
                self._alloc = AuctionState(self.agent_id, packet, self.settings.auction_deadline_ns)
            self._plan_algorithm = packet.algorithm
            self._log.append(
                {
                    "kind": "catalog_accepted",
                    "algorithm": packet.algorithm,
                    "n_tasks": len(packet.task_order),
                    "n_own": len(packet.own),
                }
            )
        elif isinstance(packet, PlanUplink):
            if packet.version <= self.plan_version:
                self._log.append({"kind": "plan_rejected", "reason": "not_newer",
                                  "version": packet.version})  # fmt: skip
                return
            self._plan = tuple(sorted(packet.observations, key=lambda o: o.start_ns))
            self._plan_algorithm = packet.algorithm
            self.plan_version = packet.version
            self._public = {t.task_id: t for t in packet.public_tasks}
            self._held.clear()  # they belong to the plan it replaces (DL-162)
            self._view_since_ns = packet.t_ns
            self._log.append(
                {
                    "kind": "plan_accepted",
                    "algorithm": packet.algorithm,
                    "version": packet.version,
                    "n_observations": len(self._plan),
                }
            )
        elif isinstance(packet, RiskForecast):
            last = self._forecast
            if last is None or packet.t_ns >= last.t_ns:
                again = (last is not None and last.radiation is not None
                         and packet.issued_ns is not None
                         and packet.issued_ns == last.issued_ns)  # fmt: skip
                if packet.radiation is not None and not again:
                    self._new_reading_ns = packet.t_ns
                self._forecast = packet
        elif isinstance(packet, TrackOutlook):
            self._outlook = packet
        elif isinstance(packet, SelfCheck):
            self._self_check = packet
        elif isinstance(packet, PowerOutlook):
            if self._power is not None:
                self._power.plan(packet)
        elif isinstance(packet, PayloadCheck):
            if self._payload is None:
                self._log.append({"kind": "payload_check_ignored", "t_ns": packet.t_ns})
                return
            if self._payload.update(packet.t_ns, packet.prob):
                self._on_payload_belief(packet.t_ns)
        elif isinstance(packet, GroundNotice):
            assert self._health is not None
            for p in packet.confirmed_failed:
                if p in self._peer_table:
                    self._health.confirm_failed(p, packet.t_ns)
            self._after_health_change(packet.t_ns)
        else:
            raise TypeError(f"unsupported sensor packet {type(packet).__name__}")

    # -- plan execution (spec §5.2 validate_plan_against_resources) ---------------
    def payload_command(self, now_ns: int, step_ns: int, data_mb_per_step: float) -> str | None:
        """Task to observe during the step starting at ``now_ns``, or None (payload off).

        Before *starting* an observation the agent checks its own housekeeping:
        battery at or above the reserve and room for the remaining data. Once
        started it continues until the planned stop unless housekeeping shows an
        empty battery or full storage. It never acts on another agent's state.

        The protection supervisor is consulted first (DL-054/056): outside NOMINAL and
        STORM_WATCH the
        payload stays off and any running observation stops, whatever the plan says.
        """
        if not self._supervise(now_ns):  # protection first: the planner cannot override it
            if self._observing is not None:
                obs, self._observing = self._observing, None
                self._decline(obs, "protection_" + self.mode.lower())
            return None
        if self._observing is not None and now_ns >= self._observing.stop_ns:
            self._finished.add(self._observing.task_id)
            self._observing = None
        if self.payload_degraded:  # own detector says the payload is bad (DL-066)
            if self._observing is not None:
                obs, self._observing = self._observing, None
                return self._decline(obs, "payload_degraded")
            due = next((o for o in self._plan if o.start_ns <= now_ns < o.stop_ns
                        and o.task_id not in self._declined), None)  # fmt: skip
            return None if due is None else self._decline(due, "payload_degraded")
        if self._observing is not None:  # committed: finish it even if the plan changed
            current: PlannedObservation | None = self._observing
        else:
            current = next((o for o in self._plan if o.start_ns <= now_ns < o.stop_ns), None)
        if (
            current is None
            or current.task_id in self._finished
            or current.task_id in self._declined
        ):
            return None
        hk = self._hk
        if hk is None:
            return self._decline(current, "no_housekeeping")
        if self._observing is current:
            if hk.battery_wh <= 0.0 or hk.storage_used_mb >= hk.storage_capacity_mb:
                self._observing = None
                return self._decline(current, "resources_exhausted")
            return current.task_id
        remaining_steps = -(-(current.stop_ns - now_ns) // step_ns)
        if hk.battery_wh < self.settings.battery_reserve_fraction * hk.battery_capacity_wh:
            return self._decline(current, "battery_reserve")
        if hk.storage_used_mb + remaining_steps * data_mb_per_step > hk.storage_capacity_mb:
            return self._decline(current, "storage")
        self._observing = current
        return current.task_id

    @property
    def mode(self) -> str:
        """The mode the agent acts on: NOMINAL throughout when the supervisor is off (H4)."""
        if self._sup is None or not self.settings.supervisor_enabled:
            return NOMINAL
        return self._sup.mode

    @property
    def shadow_mode(self) -> str:
        """The supervisor's own mode, acted on or not (evaluation only; DL-146)."""
        return self._sup.mode if self._sup is not None else NOMINAL

    def shadow_reason(self) -> str | None:
        """Reason of the supervisor's latest transition (evaluation only; DL-146)."""
        return self._sup.history[-1][3] if self._sup is not None and self._sup.history else None

    def risk_inputs(self, now_ns: int) -> dict[str, float | None]:
        """The environment inputs the supervisor sees at ``now_ns`` (read-only; for metrics)."""
        return dict(self._risks(now_ns))

    def _risks(self, now_ns: int) -> dict[str, float | None]:
        """Own environment inputs; expired ones (issued more than ``forecast_max_age_ns``
        ago, DL-090) are invalid, never zero risk. Empty before the first packet: the
        supervisor reads a missing dimension as invalid if there is a forecast service."""
        fc = self._forecast
        if fc is None:
            return {}
        age_limit = self.settings.forecast_max_age_ns
        if age_limit is not None and fc.issued_ns is not None and now_ns - fc.issued_ns > age_limit:
            return dict.fromkeys(fc.as_mapping())
        return fc.as_mapping()

    def payload_warming(self) -> bool:
        """The payload is off for a storm alarm and warming up (DL-220)."""
        return self._sup is not None and self._sup.warming()

    def power_state(self) -> PayloadPower | None:
        """Read-only view of the payload's power (evaluation only; DL-272)."""
        return self._power

    def _powered(self, now_ns: int, may: bool, alarm: bool, blind: bool) -> bool:
        """The payload is on and ready (DL-272)."""
        assert self._power is not None
        fc, limit, check = self._forecast, self.settings.forecast_max_age_ns, self._self_check
        old = fc is None or (limit is not None and fc.issued_ns is not None
                             and now_ns - fc.issued_ns > limit)  # fmt: skip
        return self._power.step(
            now_ns,
            may=may,
            alarm=alarm,
            clear_below_deg=None if fc is None or old or blind else fc.clear_below_deg,
            works=check.works if check is not None and check.t_ns == now_ns else None,
        )

    def _supervise(self, now_ns: int) -> bool:
        """Update the supervisor from own housekeeping and forecast; True if science allowed."""
        sup = self._sup
        if sup is None:
            return True
        hk = self._hk
        frac = hk.battery_wh / hk.battery_capacity_wh if hk and hk.battery_capacity_wh else None
        fc = self._forecast  # an old packet says nothing about now
        now = fc if fc is not None and fc.t_ns == now_ns else None
        own = self._outlook
        sup.update(
            now_ns,
            battery_fraction=frac,
            critical_flags=hk.critical_flags if hk else (),
            risks=self._risks(now_ns),
            # a configured service that has delivered nothing is missing input, not no service
            forecast_enabled=self.settings.forecast_service or self._forecast is not None,
            recovery_checks_ok=self._recovery_checks_ok(now_ns),
            track_clear=now is not None and now.track_clear,
            warmup_start=now is not None and now.warmup_start,
            warmup_hold=now is not None and now.warmup_hold,
            feed_age_ns=now_ns - self._new_reading_ns,
            blind_clear=own is not None and own.t_ns == now_ns and own.clear,
            power=None if self._power is None else partial(self._powered, now_ns),
        )
        if not self.settings.supervisor_enabled:  # H4 "without" arm: log, never act (DL-146)
            for t, old, new, why in sup.history[self._sup_seen :]:
                self._log.append({"kind": "shadow_mode_changed", "from": old, "to": new,
                                  "reason": why, "t_ns": t})  # fmt: skip
            self._sup_seen = len(sup.history)
            for t, note in sup.notes:
                self._log.append({"kind": "supervisor_note", "note": note, "t_ns": t})
            sup.notes.clear()
            return True
        crossed = False
        for t, old, new, why in sup.history[self._sup_seen :]:
            self._log.append({"kind": "mode_changed", "from": old, "to": new, "reason": why,
                              "t_ns": t})  # fmt: skip
            crossed = crossed or ((old in TASKING_MODES) != (new in TASKING_MODES))
            leaving = old in TASKING_MODES and new not in TASKING_MODES
            if leaving and isinstance(self._alloc, CbbaState):
                self._alloc.release_all()  # stop claiming; peers re-auction (DL-054)
                self._refresh_plan(now_ns)
            elif (
                leaving
                and self._plan_algorithm == "B4-rule-redistribution"
                and (self._reported_tasking or not self.settings.provisional_hand_on)
            ):
                # DL-094: hand tasks on, as for a bad payload. DL-162: not after a return that
                # was never reported; the peers did not see it and hand nothing on either
                self._b4_hand_on(now_ns, provisional=self.settings.provisional_hand_on)
        if (crossed and self.settings.status_on_mode_change
                and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
            self._outbox.append(self._status(now_ns))  # peers see the new mode now (DL-146)
            interval = (self.settings.watch_status_interval_ns if self.mode == STORM_WATCH
                        else self.settings.status_interval_ns)  # fmt: skip
            self._next_status_ns = now_ns + interval
        self._sup_seen = len(sup.history)
        for t, note in sup.notes:
            self._log.append({"kind": "supervisor_note", "note": note, "t_ns": t})
        sup.notes.clear()
        return sup.allows_payload()

    def _recovery_checks_ok(self, now_ns: int) -> bool:
        """RECOVERY -> NOMINAL checks from own state (DL-056): battery above the science
        reserve, a fresh navigation fix, and contact with a peer if any is believed up."""
        st = self.settings
        hk = self._hk
        if hk is None or hk.battery_wh < st.battery_reserve_fraction * hk.battery_capacity_wh:
            return False
        if self._nav is None or now_ns - self._nav.t_ns > st.recovery_nav_max_age_ns:
            return False
        if self._health is None:
            return True
        up = [p for p, b in self._health.beliefs().items()
              if b in ("HEALTHY", "DEGRADED", "RECOVERING")]  # fmt: skip
        if not up:
            return True
        return any(
            (h := self._peer_table[p].last_heard_ns) is not None
            and now_ns - h <= st.recovery_peer_heard_ns
            for p in up
        )

    def _decline(self, obs: PlannedObservation, reason: str) -> str | None:
        """Record that a planned observation will not be made; always returns None."""
        self._declined[obs.task_id] = reason
        self._log.append({"kind": "observation_declined", "task": obs.task_id, "reason": reason})
        return None

    def receive_messages(self, deliveries: list[Delivery]) -> None:
        for d in deliveries:
            reason = self._check(d)
            if reason is not None:
                self._rejected[reason] += 1
                self._log.append({"kind": "message_rejected", "reason": reason,
                                  **self._describe(d)})  # fmt: skip
                continue
            self._accept(d)

    def _describe(self, d: Any) -> dict[str, Any]:
        m = getattr(d, "message", None)
        if isinstance(d, Delivery) and isinstance(m, Message):
            return {"sender": m.sender, "seq": m.seq, "type": str(m.msg_type),
                    "t_ns": d.delivered_ns}  # fmt: skip
        return {"object": type(d).__name__}

    def _check(self, d: Any) -> str | None:
        if not isinstance(d, Delivery) or not isinstance(d.message, Message):
            return "malformed"
        if d.receiver != self.agent_id:
            return "malformed"
        m = d.message
        if m.sender == self.agent_id:
            return "from_self"
        if m.sender not in self._peer_table:
            return "unknown_sender"
        if d.delivered_ns >= m.expires_ns:
            return "expired"
        if m.key in self._accepted:
            return "duplicate"
        if m.msg_type not in self._handled_types():
            return "unhandled_type"
        if m.seq < self._peer_table[m.sender].newest_seq:
            return "stale"
        if m.msg_type is not MessageType.STATUS and not self._alloc_valid(m):
            return "malformed_payload"
        return None

    def _handled_types(self) -> frozenset[MessageType]:
        if self._plan_algorithm in ALLOCATION_TYPES and self._alloc is not None:
            return HANDLED_TYPES | {ALLOCATION_TYPES[self._plan_algorithm]}
        return HANDLED_TYPES

    def _alloc_valid(self, m: Message) -> bool:
        return self._alloc is not None and self._alloc.valid_payload(m.payload)

    def _accept(self, d: Delivery) -> None:
        m = d.message
        self._accepted.add(m.key)
        rec = self._peer_table[m.sender]
        rec.newest_seq = m.seq
        rec.last_heard_ns = d.delivered_ns
        if self._power is not None:
            self._power.hear(m.sender, m.created_ns, m.payload.get("power"))
        if self._health is not None:
            is_status = m.msg_type is MessageType.STATUS
            h = m.payload.get("health") if is_status else None
            degraded = (h == "degraded") if isinstance(h, str) else None
            self._health.heard(m.sender, d.delivered_ns, status=is_status, degraded=degraded)
            self._after_health_change(d.delivered_ns)
        if m.msg_type is not MessageType.STATUS and self._alloc is not None:
            self._alloc.receive(m.sender, m.payload, d.delivered_ns)
            self._refresh_plan(d.delivered_ns)
        if m.msg_type is MessageType.STATUS:
            rec.last_status_created_ns = m.created_ns
            rec.reported_plan_version = m.plan_version
            r = m.payload.get("r_m")
            rec.reported_r_m = tuple(float(x) for x in r) if isinstance(r, tuple) else None
            pl = m.payload.get("payload")
            if isinstance(pl, str):
                was_pl = rec.reported_payload
                rec.reported_payload = pl
                if (pl == "degraded" and was_pl != "degraded"
                        and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
                    self._respond_to_loss(m.sender, d.delivered_ns)
            w = m.payload.get("window_end_ns", None)
            if isinstance(w, int) and not isinstance(w, bool):
                old_w = rec.window_end_ns
                rec.window_end_ns = w
                if ((old_w is None or w > old_w) and w > d.delivered_ns
                        and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
                    self._respond_to_loss(m.sender, d.delivered_ns, before_ns=w)
            elif "window_end_ns" in m.payload:
                rec.window_end_ns = None
            mode = m.payload.get("mode")
            if isinstance(mode, str):
                was = rec.reported_mode
                rec.reported_mode = mode
                if (mode not in TASKING_MODES and was in (None, *TASKING_MODES)
                        and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
                    self._respond_to_loss(
                        m.sender, d.delivered_ns, provisional=self.settings.provisional_hand_on
                    )
                elif mode in TASKING_MODES:
                    self._confirm(m.sender, m.created_ns, m.plan_version)  # DL-162
            cl = m.payload.get("claims")
            if (self.settings.ownership_sync is not None and isinstance(cl, tuple)
                    and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
                rec.claims = frozenset(x for x in cl if isinstance(x, str))
                rec.claims_created_ns = m.created_ns
                self._reconcile(m.sender, d.delivered_ns, m.created_ns)

    # -- outputs ----------------------------------------------------------------
    def step(self, now_ns: int) -> list[Message]:
        """Queue due periodic messages and hand over the outbound queue."""
        if self._health is not None:
            self._health.tick(now_ns)
            self._after_health_change(now_ns)
        if self.settings.handover is not None:
            self._handover(now_ns)
        if now_ns >= self._next_status_ns:
            self._outbox.append(self._status(now_ns))
            interval = (self.settings.watch_status_interval_ns if self.mode == STORM_WATCH
                        else self.settings.status_interval_ns)  # fmt: skip
            self._next_status_ns = now_ns + interval
        self._allocation_round(now_ns)
        out, self._outbox = self._outbox, []
        return out

    def _handover(self, now_ns: int) -> None:
        """Consult the handover policy (DL-094); release own tasks inside the window."""
        policy = self.settings.handover
        assert policy is not None
        risks = self._risks(now_ns)
        obs = HandoverObservation(
            now_ns, risks.get("radiation"), self.mode, self._plan,
            {p: r.window_end_ns for p, r in self._peer_table.items()
             if r.window_end_ns is not None and r.window_end_ns > now_ns},
        )  # fmt: skip
        act: HandoverAction = policy.decide(obs)
        old = self._window_end_ns
        self._window_end_ns = act.window_end_ns
        alloc = self._alloc
        if isinstance(alloc, CbbaState):
            alloc.window_end_ns = act.window_end_ns or 0
        end = act.window_end_ns
        if end is None or (old is not None and end <= old):
            return
        if isinstance(alloc, CbbaState):
            if alloc.release_before(end):
                self._log.append({"kind": "window_release", "until_ns": end, "t_ns": now_ns})
                self._refresh_plan(now_ns)
        elif self._plan_algorithm == "B4-rule-redistribution":
            n = len(self._plan)
            self._b4_hand_on(now_ns, before_ns=end)
            if len(self._plan) != n:
                self._log.append({"kind": "window_release", "until_ns": end, "t_ns": now_ns})

    def _allocation_round(self, now_ns: int) -> None:
        alloc = self._alloc
        if isinstance(alloc, CbbaState):
            if self.mode in TASKING_MODES and not self.payload_degraded:  # else: no bids
                alloc.build_bundle(now_ns)
            self._refresh_plan(now_ns)
            sync = alloc.message_payload()
            if self._power is not None:
                sync["power"] = self._power.report()
            self._outbox.append(self._message(now_ns, MessageType.PLAN_SYNC, sync))
        elif isinstance(alloc, AuctionState):
            if not alloc.sent:
                self._outbox.append(self._message(now_ns, MessageType.TASK_BID,
                                                  {"bids": alloc.own_bids()}))  # fmt: skip
                alloc.sent = True
            if not alloc.decided and now_ns >= alloc.deadline_ns:
                alloc.decide()
                self._refresh_plan(now_ns)

    def _message(self, now_ns: int, mtype: MessageType, payload: dict[str, Any]) -> Message:
        msg = Message(self.agent_id, self._seq, now_ns,
                      now_ns + self.settings.allocation_lifetime_ns, mtype, self.plan_version,
                      payload)  # fmt: skip
        self._seq += 1
        return msg

    def _refresh_plan(self, now_ns: int) -> None:
        """Rebuild the executable plan from the allocation state (B2/B3)."""
        alloc = self._alloc
        if isinstance(alloc, CbbaState):
            plan = alloc.planned()  # the same tuple, cached, while nothing changed (DL-071 (b))
        else:
            tasks = alloc.won if isinstance(alloc, AuctionState) else ()
            plan = tuple(PlannedObservation(t.task_id, t.start_ns, t.stop_ns)
                         for t in sorted(tasks, key=lambda t: t.start_ns))  # fmt: skip
        if plan != self._plan:
            self._plan = plan
            self.plan_version += 1
            self._last_plan_change_ns = now_ns
            self._log.append({"kind": "plan_changed", "version": self.plan_version,
                              "n_observations": len(plan)})  # fmt: skip

    def _self_health(self) -> str:
        hk = self._hk
        if hk is not None and hk.battery_wh < self.settings.battery_reserve_fraction * (
            hk.battery_capacity_wh
        ):
            return "degraded"
        return "nominal"

    def _after_health_change(self, now_ns: int) -> None:
        """Log new belief changes and run the method's response to lost peers (DL-052)."""
        h = self._health
        if h is None:
            return
        new = h.history[self._history_seen :]
        self._history_seen = len(h.history)
        for t, peer, old, belief in new:
            self._log.append({"kind": "belief_changed", "peer": peer, "from": old, "to": belief,
                              "t_ns": t})  # fmt: skip
            if belief in UNAVAILABLE_BELIEFS and self.settings.ownership_sync is not None:
                self._peer_table[peer].claims = None  # forget a lost peer's claims (DL-122)
            if belief in UNAVAILABLE_BELIEFS and self._plan_algorithm in REDISTRIBUTING:
                self._respond_to_loss(peer, now_ns)

    # -- B4 provisional hand-on (DL-162), opt-in, off by default ----------------------------
    def _confirm(self, owner: str, created_ns: int, version: int) -> None:
        """``owner`` reported a tasking mode and its plan ``version`` in a STATUS created at
        ``created_ns``. The tasks it was given before that are now its own, if its plan has
        changed since: one that missed the exit report has taken nothing over."""
        for tid, h in list(self._held.items()):
            if self._public[tid].owner != owner:
                continue
            if h.since_ns is None or created_ns < h.since_ns:
                self._held[tid] = replace(h, version=version)
            elif created_ns > h.since_ns and version > h.version:
                del self._held[tid]

    def _may_hold(self, sc: str, beliefs: dict[str, str]) -> bool:
        """Whether a task may go back to ``sc``: not believed lost, payload not degraded."""
        if sc == self.agent_id:
            return not self.payload_degraded
        rec = self._peer_table[sc]
        return beliefs.get(sc) not in UNAVAILABLE_BELIEFS and rec.reported_payload != "degraded"

    def _respond_to_loss(self, peer: str, now_ns: int, before_ns: int | None = None,
                         provisional: bool = False) -> None:  # fmt: skip
        if isinstance(self._alloc, CbbaState):  # B3 + timeout: re-auction the peer's claims
            self._alloc.forget_peer(peer)
            self._log.append({"kind": "claims_forgotten", "peer": peer})
            self._refresh_plan(now_ns)
            return
        assert self._health is not None
        beliefs = self._health.beliefs()  # B4: fixed rule, lowest available ID with a slot
        mine = {o.task_id for o in self._plan}
        taken: list[PlannedObservation] = []
        for tid, t in sorted(self._public.items()):
            if t.owner != peer:  # owner moves with each hand-off, so chains work
                continue
            slots = {s.spacecraft: s for s in t.slots if s.start_ns > now_ns}
            if before_ns is not None and (peer not in slots or slots[peer].start_ns >= before_ns):
                continue  # window hand-on: only tasks the owner would start inside it
            ok = [sc for sc in sorted(slots) if self._can_take(sc, beliefs, slots[sc].start_ns)]
            held = self._held.get(tid)  # always None unless DL-162 is on
            replan = True
            if ok:
                winner = ok[0]
                if provisional or held is not None:
                    waits = self._exit_unreported and (  # for this agent's own report
                        peer == self.agent_id or (held is not None and held.since_ns is None)
                        or (self.agent_id in slots and self.agent_id < winner)
                    )  # fmt: skip
                    seen = self._reported_version if winner == self.agent_id else (
                        self._peer_table[winner].reported_plan_version)  # fmt: skip
                    self._held[tid] = HandOn(
                        holder=peer if held is None else held.holder,
                        since_ns=None if waits else now_ns,
                        planned=(peer == self.agent_id and tid in mine) if held is None
                        else held.planned,
                        version=-1 if seen is None else seen,
                    )  # fmt: skip
            elif held is None:
                continue
            else:  # nobody confirmed it and no candidate is left: back to the holder
                del self._held[tid]
                if held.holder == peer or not self._may_hold(held.holder, beliefs):
                    continue  # it stays with its present owner
                winner, replan = held.holder, held.planned and held.holder in slots
                self._log.append({"kind": "hand_on_returned", "task": tid, "to": winner})
            self._public[tid] = PublicTask(t.task_id, t.priority, winner, t.slots, t.data_mb)
            if self.settings.ownership_sync is not None and winner != t.owner:
                self._owner_set_ns[tid] = now_ns
            if winner != self.agent_id or tid in mine or not replan:
                continue
            s = slots[winner]
            obs = PlannedObservation(tid, s.start_ns, s.stop_ns)
            plan = list(self._plan) + taken
            if any(o.start_ns < obs.stop_ns and obs.start_ns < o.stop_ns for o in plan):
                self._log.append({"kind": "takeover_skipped", "task": tid, "reason": "overlap"})
                continue
            taken.append(obs)
            self._log.append({"kind": "task_taken_over", "task": tid, "from": peer})
        self._add_to_plan(taken, now_ns)

    def _add_to_plan(self, new: list[PlannedObservation], now_ns: int) -> None:
        if not new:
            return
        self._plan = tuple(sorted(list(self._plan) + new, key=lambda o: o.start_ns))
        self.plan_version += 1
        self._last_plan_change_ns = now_ns
        self._log.append({"kind": "plan_changed", "version": self.plan_version,
                          "n_observations": len(self._plan)})  # fmt: skip

    # -- B4 ownership re-sync ("claims", DL-122), opt-in, off by default --------------------
    def _own_claims(self, now_ns: int) -> list[str]:
        """Tasks this agent owns in its own view and will still do: in its plan, not
        finished or declined, own slot starting after now and within the horizon, or in
        progress. Nothing while outside the tasking modes or with a degraded payload."""
        sync = self.settings.ownership_sync
        assert sync is not None
        if self.mode not in TASKING_MODES or self.payload_degraded:
            return []
        end = now_ns + sync.horizon_ns
        obs = self._observing.task_id if self._observing is not None else None
        out = set()
        for o in self._plan:
            t = self._public.get(o.task_id)
            if (t is None or t.owner != self.agent_id or o.task_id in self._finished
                    or o.task_id in self._declined):  # fmt: skip
                continue
            if now_ns < o.start_ns <= end or o.task_id == obs:
                out.add(o.task_id)
        cur = self._public.get(obs) if obs is not None else None
        if obs is not None and cur is not None and cur.owner == self.agent_id:
            out.add(obs)
        return sorted(out)

    def _set_owner(self, tid: str, owner: str, now_ns: int, why: str) -> None:
        t = self._public[tid]
        self._public[tid] = PublicTask(t.task_id, t.priority, owner, t.slots, t.data_mb)
        self._owner_set_ns[tid] = now_ns
        self._log.append({"kind": "owner_resynced", "task": tid, "from": t.owner, "to": owner,
                          "why": why, "t_ns": now_ns})  # fmt: skip

    def _reconcile(self, sender: str, now_ns: int, created_ns: int) -> None:
        """Reconcile own owner view with ``sender``'s claims (deterministic rules).

        Conflict: ``sender`` claims a task this view gives to another: the owner becomes
        the winner among the current claimants (own claim included; a claimant whose slot
        has already started, i.e. in progress, first, then the lowest ID).
        Orphan: this view gives the task to ``sender`` but it does not claim it, its slot
        for ``sender`` has not started, and the view has not changed that owner within
        the grace period: hand it on by B4's rule, ``sender`` excluded. Only slots
        ``sender`` would have claimed (start <= created + horizon). Stored claims older than
        the status lifetime are ignored."""
        sync = self.settings.ownership_sync
        assert sync is not None
        assert self._health is not None
        beliefs = self._health.beliefs()
        claims = self._peer_table[sender].claims or frozenset()
        grace = sync.grace_status_intervals * self.settings.status_interval_ns
        fresh = now_ns - self.settings.status_lifetime_ns
        mine = set(self._own_claims(now_ns))
        observing = self._observing.task_id if self._observing is not None else None
        planned = {o.task_id for o in self._plan}
        drop: set[str] = set()
        taken: list[PlannedObservation] = []
        horizon = sync.horizon_ns
        relevant = set(claims) | {tid for tid, t in self._public.items() if t.owner == sender}
        for tid in sorted(relevant):
            t = self._public.get(tid)
            if t is None:
                continue
            slots = {s.spacecraft: s for s in t.slots}
            if tid in claims:
                if t.owner == sender:
                    continue
                claimants = {sender} | {p for p, r in self._peer_table.items()
                                        if r.claims is not None and tid in r.claims
                                        and r.claims_created_ns is not None
                                        and r.claims_created_ns >= fresh
                                        and beliefs.get(p) in AVAILABLE_BELIEFS}  # fmt: skip
                if tid in mine:
                    claimants.add(self.agent_id)
                winner = min(claimants, key=lambda p: (
                    0 if p in slots and slots[p].start_ns <= now_ns else 1, p))  # fmt: skip
                if winner != t.owner:
                    self._set_owner(tid, winner, now_ns, "conflict")
                if winner != self.agent_id and tid in planned and tid != observing:
                    drop.add(tid)
            elif t.owner == sender:
                s = slots.get(sender)
                if s is None or s.start_ns <= now_ns:
                    continue
                if s.start_ns > created_ns + horizon:
                    continue
                if now_ns - max(self._owner_set_ns.get(tid, 0), self._view_since_ns) < grace:
                    continue
                future = {sc: x for sc, x in slots.items() if x.start_ns > now_ns and sc != sender}
                ok = [sc for sc in sorted(future)
                      if self._can_take(sc, beliefs, future[sc].start_ns)]  # fmt: skip
                if not ok:
                    continue
                winner = ok[0]
                self._set_owner(tid, winner, now_ns, "orphan")
                if winner != self.agent_id or tid in planned:
                    continue
                x = future[winner]
                obs = PlannedObservation(tid, x.start_ns, x.stop_ns)
                if any(o.start_ns < obs.stop_ns and obs.start_ns < o.stop_ns
                       for o in list(self._plan) + taken if o.task_id not in drop):  # fmt: skip
                    self._log.append({"kind": "takeover_skipped", "task": tid,
                                      "reason": "overlap"})  # fmt: skip
                    continue
                taken.append(obs)
                self._log.append({"kind": "task_taken_over", "task": tid, "from": sender})
        if drop or taken:
            kept = [o for o in self._plan if o.task_id not in drop]
            self._plan = tuple(sorted(kept + taken, key=lambda o: o.start_ns))
            self.plan_version += 1
            self._last_plan_change_ns = now_ns
            self._log.append({"kind": "plan_changed", "version": self.plan_version,
                              "n_observations": len(self._plan)})  # fmt: skip

    def _can_take(self, sc: str, beliefs: dict[str, str], start_ns: int | None = None) -> bool:
        """B4: believed available for new tasks (health, reported mode, and no announced
        window covering the slot start, DL-094)."""
        if sc == self.agent_id:
            if self.settings.provisional_hand_on and not self._reported_tasking:
                return False  # the peers do not know of the return yet (DL-162)
            in_window = (start_ns is not None and self._window_end_ns is not None
                         and start_ns < self._window_end_ns)  # fmt: skip
            return self.mode in TASKING_MODES and not self.payload_degraded and not in_window
        rec = self._peer_table.get(sc)
        mode_ok = rec is None or rec.reported_mode in (None, *TASKING_MODES)
        payload_ok = rec is None or rec.reported_payload != "degraded"
        window_ok = (rec is None or rec.window_end_ns is None or start_ns is None
                     or start_ns >= rec.window_end_ns)  # fmt: skip
        return beliefs.get(sc) in AVAILABLE_BELIEFS and mode_ok and payload_ok and window_ok

    def _on_payload_belief(self, now_ns: int) -> None:
        """Own payload belief changed (DL-066): the same response under every health model.

        Degraded: stop observing; B3 releases its claims and stops bidding (peers
        re-auction), B4 hands its tasks to peers by the fixed rule (peers do the same
        when they receive the status). Recovered: B3 bids again; B4 has no handback.
        """
        assert self._payload is not None
        degraded = self._payload.degraded
        self._log.append({"kind": "payload_belief_changed", "degraded": degraded,
                          "p": self._payload.p, "t_ns": now_ns})  # fmt: skip
        if not degraded:
            return
        if isinstance(self._alloc, CbbaState):
            self._alloc.release_all()
            self._refresh_plan(now_ns)
        elif self._plan_algorithm == "B4-rule-redistribution":
            self._b4_hand_on(now_ns)

    def _b4_hand_on(self, now_ns: int, before_ns: int | None = None,
                    provisional: bool = False) -> None:  # fmt: skip
        """B4: hand own tasks on by the fixed rule and drop those now owned by a peer
        (degraded payload, DL-066; leaving the tasking modes or an announced window,
        DL-094). ``before_ns``: only tasks whose own slot starts before it."""
        self._exit_unreported = True
        self._respond_to_loss(self.agent_id, now_ns, before_ns, provisional)
        kept = tuple(o for o in self._plan if (t := self._public.get(o.task_id)) is None
                     or t.owner == self.agent_id)  # fmt: skip
        if kept != self._plan:
            self._plan = kept
            self.plan_version += 1
            self._last_plan_change_ns = now_ns
            self._log.append({"kind": "plan_changed", "version": self.plan_version,
                              "n_observations": len(kept)})  # fmt: skip

    def payload_belief_history(self) -> list[tuple[int, bool, float]]:
        return list(self._payload.history) if self._payload is not None else []

    def mode_history(self) -> list[tuple[int, str, str, str]]:
        """Transitions of the mode acted on (none when the supervisor is off, DL-146)."""
        if self._sup is None or not self.settings.supervisor_enabled:
            return []
        return list(self._sup.history)

    def shadow_history(self) -> list[tuple[int, str, str, str]]:
        """The supervisor's own transitions, acted on or not (evaluation only; DL-146)."""
        return list(self._sup.history) if self._sup is not None else []

    def health_beliefs(self) -> dict[str, str]:
        return self._health.beliefs() if self._health is not None else {}

    def belief_history(self) -> list[tuple[int, str, str, str]]:
        return list(self._health.history) if self._health is not None else []

    def _status(self, now_ns: int) -> Message:
        payload: dict[str, Any] = {"nav_t_ns": None, "r_m": None, "sigma_r_m": None}
        if self._nav is not None:
            payload = {
                "nav_t_ns": self._nav.t_ns,
                "r_m": list(self._nav.r_m),
                "sigma_r_m": self._nav.sigma_r_m,
            }
        payload["health"] = self._self_health()
        payload["mode"] = self.mode
        self._exit_unreported = False  # this STATUS tells the peers
        self._reported_version = self.plan_version
        self._reported_tasking = self.mode in TASKING_MODES
        if self._held:  # DL-162; empty when off
            if self.mode in TASKING_MODES:
                # the peers draw the same conclusion from this report
                self._confirm(self.agent_id, now_ns, self.plan_version)
            self._held = {k: h if h.since_ns is not None else replace(h, since_ns=now_ns)
                          for k, h in self._held.items()}  # fmt: skip
        if self._payload is not None:  # H-C only, so other runs' messages are unchanged
            payload["payload"] = "degraded" if self._payload.degraded else "ok"
        if self._power is not None:  # DL-272 only
            payload["power"] = self._power.report()
        if self.settings.handover is not None and self.settings.share_window:  # DL-094
            w = self._window_end_ns
            payload["window_end_ns"] = w if w is not None and w > now_ns else None
        if (self.settings.ownership_sync is not None
                and self._plan_algorithm == "B4-rule-redistribution"):  # fmt: skip
            payload["claims"] = self._own_claims(now_ns)  # DL-122
        msg = Message(
            sender=self.agent_id,
            seq=self._seq,
            created_ns=now_ns,
            expires_ns=now_ns + self.settings.status_lifetime_ns,
            msg_type=MessageType.STATUS,
            plan_version=self.plan_version,
            payload=payload,
        )
        self._seq += 1
        return msg

    # -- read-only views for logging/evaluation ------------------------------------
    def rejected_counts(self) -> dict[str, int]:
        return {r: self._rejected[r] for r in REJECT_REASONS}

    def peer_view(self) -> dict[str, dict[str, Any]]:
        return {
            p: {
                "newest_seq": r.newest_seq,
                "last_heard_ns": r.last_heard_ns,
                "reported_plan_version": r.reported_plan_version,
            }
            for p, r in sorted(self._peer_table.items())
        }

    def reported_modes(self) -> dict[str, str | None]:
        """Each peer's mode as last reported to this agent (evaluation only; DL-146)."""
        return {p: r.reported_mode for p, r in self._peer_table.items()}

    def drain_log(self) -> list[dict[str, Any]]:
        out, self._log = self._log, []
        return out

    @property
    def n_accepted(self) -> int:
        return len(self._accepted)

    def execution_view(self) -> dict[str, Any]:
        return {
            "plan_algorithm": self._plan_algorithm,
            "plan_version": self.plan_version,
            "planned": len(self._plan),
            "believed_finished": len(self._finished) + (1 if self._observing else 0),
            "declined": dict(sorted(self._declined.items())),
            "last_plan_change_ns": self._last_plan_change_ns,
        }

    def planned_observations(self) -> tuple[PlannedObservation, ...]:
        """Read-only copy of the current plan (for evaluation after a run)."""
        return self._plan
