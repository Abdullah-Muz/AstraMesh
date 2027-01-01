"""Local protection supervisor: the five-mode machine (spec §6, DL-054, DL-056).

**Local survival takes precedence over constellation science.** The supervisor
sits between the planner and the payload: ``allows_payload()`` is True only in
NOMINAL and STORM_WATCH, and the agent's ``payload_command`` asks it before every
step. No plan or message can set the mode; it follows from the agent's own inputs. One
of them depends on messages: RECOVERY waits until a peer believed available has been
heard recently, so silence can prolong RECOVERY.

Inputs (own packets only):

* housekeeping: battery fraction and critical-subsystem flags;
* risk forecast: three separate ratios to modelled tolerance (radiation,
  navigation/communications, orbital disturbance), each ``None`` when invalid;
* recovery checks prepared by the agent: battery above reserve, a fresh navigation
  fix, and peer contact (when any peer is believed available).

Guards (values are settings, PROVISIONAL):

* any -> SAFE: battery <= ``safe_battery_fraction`` or any critical flag (first).
* SAFE -> RECOVERY: no flag and battery >= ``safe_exit_battery_fraction`` held
  ``safe_exit_dwell_ns``. A better forecast never clears SAFE.
* NOMINAL -> STORM_WATCH: any valid input >= ``watch_ratio``, or the forecast has
  been invalid for longer than ``invalid_to_watch_ns`` (uncertainty policy).
* STORM_WATCH -> PROTECTIVE: valid radiation >= ``protect_ratio`` (only radiation
  has a modelled vulnerable function). The NOMINAL -> STORM_WATCH -> PROTECTIVE
  chain may happen in one update; both transitions are logged.
* STORM_WATCH -> NOMINAL: all inputs valid and < ``watch_release_ratio`` for
  ``watch_release_dwell_ns``.
* PROTECTIVE -> RECOVERY: valid radiation < ``release_ratio`` for ``release_dwell_ns``.
* RECOVERY -> PROTECTIVE: valid radiation >= ``protect_ratio``.
* RECOVERY -> NOMINAL: valid radiation < ``release_ratio`` for
  ``recovery_min_dwell_ns`` in RECOVERY, and all recovery checks pass (DL-158). Without a
  forecast service there is no radiation input, and only the time in RECOVERY counts.
* Invalid inputs never release a protected mode (dwell clocks restart) and never
  trigger PROTECTIVE on their own.

Per-pass protection (option, off by default; DL-170): the machine above runs unchanged as
the *storm alarm*. While it is in PROTECTIVE or RECOVERY and the agent's current own-track
input says that the spacecraft is clear of the region protons can reach, the mode acted on
is STORM_CLEAR, a science mode. Without a current input it stays protected. The alarm is
never released early by this, and SAFE is never affected.

A payload with a warm-up normally starts it once the track is clear. With ``early_warmup``
(option; DL-220) it starts when ``warmup_start`` says so and starts again if ``warmup_hold``
ends. It is still used on a clear track only.

Missing feed (option, off by default; DL-264, DL-266): a spacecraft without a new valid proton
reading for ``missing_feed_ns`` acts as in an alarm until the next one comes. It is then
PROTECTIVE unless its own track is clear of the widest region that protons can reach, and the
payload warms up again afterwards. The machine above runs on unchanged beneath. The option can
only close: what is off stays off, and SAFE is never affected.

Payload power (option, off by default; DL-272): ``update`` is given ``power``, which decides from
what this machine allows whether the payload is on and ready (``agents/payload_power.py``). While
it is not, the mode acted on is PAYLOAD_OFF, and the machine runs on unchanged beneath. This too
can only close.

Standard library only (agent isolation rule).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

NOMINAL = "NOMINAL"
STORM_WATCH = "STORM_WATCH"
PROTECTIVE = "PROTECTIVE"
RECOVERY = "RECOVERY"
SAFE = "SAFE"
STORM_CLEAR = "STORM_CLEAR"  # only with per-pass protection (DL-170)
PAYLOAD_OFF = "PAYLOAD_OFF"  # allowed, but without power or warming up; only with DL-272
MODES = (NOMINAL, STORM_WATCH, PROTECTIVE, RECOVERY, SAFE)
SCIENCE_MODES = frozenset({NOMINAL, STORM_WATCH, STORM_CLEAR})  # payload allowed
TASKING_MODES = SCIENCE_MODES  # available for new tasks (peers and own bidding)
RISKS = ("radiation", "navcomms", "orbital")


@dataclass(frozen=True, slots=True)
class SupervisorSettings:
    safe_battery_fraction: float = 0.10
    safe_exit_battery_fraction: float = 0.50
    safe_exit_dwell_ns: int = 600 * 10**9
    watch_ratio: float = 0.6
    watch_release_ratio: float = 0.5
    watch_release_dwell_ns: int = 1800 * 10**9
    protect_ratio: float = 1.0
    release_ratio: float = 0.8
    release_dwell_ns: int = 1800 * 10**9
    invalid_to_watch_ns: int = 600 * 10**9
    recovery_min_dwell_ns: int = 300 * 10**9
    per_pass: bool = False  # DL-170
    payload_warmup_ns: int = 0  # DL-183: the payload stays off this much longer at every switch-on
    early_warmup: bool = False  # DL-220: per pass, the warm-up may start before the track is clear
    missing_feed_ns: int | None = None  # DL-266: no new reading for so long counts as an alarm

    def __post_init__(self) -> None:
        if not 0.0 <= self.safe_battery_fraction < self.safe_exit_battery_fraction <= 1.0:
            raise ValueError("need 0 <= safe_battery_fraction < safe_exit_battery_fraction <= 1")
        if not 0.0 < self.release_ratio < self.protect_ratio:
            raise ValueError("need 0 < release_ratio < protect_ratio (hysteresis)")
        if not 0.0 < self.watch_release_ratio < self.watch_ratio <= self.protect_ratio:
            raise ValueError("need 0 < watch_release_ratio < watch_ratio <= protect_ratio")
        dwells = (self.safe_exit_dwell_ns, self.watch_release_dwell_ns, self.release_dwell_ns,
                  self.invalid_to_watch_ns, self.recovery_min_dwell_ns,
                  self.payload_warmup_ns)  # fmt: skip
        if min(dwells) < 0:
            raise ValueError("dwell times must be >= 0")
        if self.missing_feed_ns is not None and self.missing_feed_ns <= 0:
            raise ValueError("missing_feed_ns must be positive")


@dataclass(slots=True)
class Supervisor:
    settings: SupervisorSettings
    mode: str = NOMINAL
    history: list[tuple[int, str, str, str]] = field(default_factory=list)  # (t, old, new, why)
    notes: list[tuple[int, str]] = field(default_factory=list)
    _safe_ok_since: int | None = None
    _release_ok_since: int | None = None
    _invalid_since: int | None = None
    _clear_since: int | None = None  # track clear and not SAFE since then (DL-183), or with
    # early_warmup: warming up since then (DL-220)
    _alarm: str | None = None  # the alarm's own mode while STORM_CLEAR is acted on (DL-170)
    _beneath: str | None = None  # the mode without DL-266 while that holds the payload off
    _blind_ns: int | None = None  # last step on which it did, the warm-up not counted
    _unpowered: str | None = None  # the mode beneath PAYLOAD_OFF (DL-272)

    def allows_payload(self) -> bool:
        return self.mode in SCIENCE_MODES

    def warming(self) -> bool:
        """Off for a storm alarm, with the payload powered to warm up."""
        return self._clear_since is not None and not self.allows_payload()

    def accepts_tasks(self) -> bool:
        return self.mode in TASKING_MODES

    def _go(self, now_ns: int, new: str, why: str) -> None:
        if new != self.mode:
            self.history.append((now_ns, self.mode, new, why))
            self.mode = new
            self._safe_ok_since = None
            self._release_ok_since = None

    def _enter_recovery(self, now_ns: int, why: str, rad_clear: bool) -> None:
        """The RECOVERY dwell counts from the entry itself if radiation is clear then."""
        self._go(now_ns, RECOVERY, why)
        self._release_ok_since = now_ns if rad_clear else None

    def _dwell(self, ok: bool, now_ns: int, need_ns: int) -> bool:
        """Track a continuous condition; True once it has held for ``need_ns``."""
        if not ok:
            self._release_ok_since = None
            return False
        if self._release_ok_since is None:
            self._release_ok_since = now_ns
        return now_ns - self._release_ok_since >= need_ns

    def update(
        self,
        now_ns: int,
        *,
        battery_fraction: float | None,
        critical_flags: tuple[str, ...],
        risks: Mapping[str, float | None],
        forecast_enabled: bool,
        recovery_checks_ok: bool = True,
        track_clear: bool = False,
        warmup_start: bool = False,
        warmup_hold: bool = False,
        feed_age_ns: int | None = None,
        blind_clear: bool = False,
        power: Callable[[bool, bool, bool], bool] | None = None,
    ) -> None:
        """One step. ``track_clear`` matters only with ``per_pass`` (DL-170), the next two only
        with ``early_warmup`` (DL-220), the two after them only with ``missing_feed_ns`` (DL-266).
        ``power`` (DL-272) is told whether the payload may be on, whether an alarm is up and
        whether the feed is missing, and says whether the payload is on and ready."""
        acted, n, held = self.mode, len(self.history), self._unpowered is not None
        if self._unpowered is not None:
            self.mode, self._unpowered = self._unpowered, None
        self._with_watch(
            now_ns,
            battery_fraction=battery_fraction,
            critical_flags=critical_flags,
            risks=risks,
            forecast_enabled=forecast_enabled,
            recovery_checks_ok=recovery_checks_ok,
            track_clear=track_clear,
            warmup_start=warmup_start,
            warmup_hold=warmup_hold,
            feed_age_ns=feed_age_ns,
            blind_clear=blind_clear,
        )
        if power is None:
            return
        wait = self.settings.missing_feed_ns
        blind = (wait is not None and forecast_enabled
                 and feed_age_ns is not None and feed_age_ns >= wait)  # fmt: skip
        alarm = blind or (self._alarm or self._beneath or self.mode) in (PROTECTIVE, RECOVERY)
        may = self.mode in SCIENCE_MODES
        off = not power(may, alarm, blind) and may
        if off:
            self._unpowered, self.mode = self.mode, PAYLOAD_OFF
        if off or held:  # the history names the modes acted on
            steps = self.history[n:]
            del self.history[n:]
            if self.mode != acted:
                why = "payload_not_ready" if off else steps[-1][3] if steps else "payload_ready"
                self.history.append((now_ns, acted, self.mode, why))

    def _with_watch(
        self,
        now_ns: int,
        *,
        battery_fraction: float | None,
        critical_flags: tuple[str, ...],
        risks: Mapping[str, float | None],
        forecast_enabled: bool,
        recovery_checks_ok: bool,
        track_clear: bool,
        warmup_start: bool,
        warmup_hold: bool,
        feed_age_ns: int | None,
        blind_clear: bool,
    ) -> None:
        """The machine with the watch over a missing feed (DL-266)."""
        acted, n, held = self.mode, len(self.history), self._beneath is not None
        if self._beneath is not None:
            self.mode, self._beneath = self._beneath, None
        self._with_feed(
            now_ns,
            battery_fraction=battery_fraction,
            critical_flags=critical_flags,
            risks=risks,
            forecast_enabled=forecast_enabled,
            recovery_checks_ok=recovery_checks_ok,
            track_clear=track_clear,
            warmup_start=warmup_start,
            warmup_hold=warmup_hold,
        )
        wait = self.settings.missing_feed_ns
        if wait is None or not forecast_enabled:
            return
        if feed_age_ns is not None and feed_age_ns >= wait and not blind_clear:
            self._blind_ns = now_ns
        holds = (
            self.mode in SCIENCE_MODES
            and self._blind_ns is not None
            and now_ns - self._blind_ns <= self.settings.payload_warmup_ns
        )
        if holds:
            self._beneath, self.mode = self.mode, PROTECTIVE
        if holds or held:  # the history names the modes acted on
            steps = self.history[n:]
            del self.history[n:]
            if self.mode != acted:
                why = steps[-1][3] if steps else "reading_or_clear_track"
                self.history.append((now_ns, acted, self.mode, "no_new_reading" if holds else why))

    def _with_feed(
        self,
        now_ns: int,
        *,
        battery_fraction: float | None,
        critical_flags: tuple[str, ...],
        risks: Mapping[str, float | None],
        forecast_enabled: bool,
        recovery_checks_ok: bool,
        track_clear: bool,
        warmup_start: bool,
        warmup_hold: bool,
    ) -> None:
        """The storm alarm with per-pass protection on top of it."""
        acted, n = self.mode, len(self.history)
        if self._alarm is not None:
            self.mode, self._alarm = self._alarm, None
        self._advance(
            now_ns,
            battery_fraction=battery_fraction,
            critical_flags=critical_flags,
            risks=risks,
            forecast_enabled=forecast_enabled,
            recovery_checks_ok=recovery_checks_ok,
        )
        if not self.settings.per_pass:
            return
        if self.settings.early_warmup:
            stays_on = acted in SCIENCE_MODES and track_clear
            if self.mode not in (PROTECTIVE, RECOVERY) or stays_on or not warmup_hold:
                self._clear_since = None
            elif self._clear_since is None and warmup_start:
                self._clear_since = now_ns
        elif not track_clear or self.mode == SAFE:
            self._clear_since = None
        elif self._clear_since is None:
            self._clear_since = now_ns
        # a payload that is on stays on; one that is off has to warm up on a clear track first
        ready = acted in SCIENCE_MODES or (
            self._clear_since is not None
            and now_ns - self._clear_since >= self.settings.payload_warmup_ns
        )
        clear = self.mode in (PROTECTIVE, RECOVERY) and track_clear and ready
        if clear:
            self._alarm, self.mode = self.mode, STORM_CLEAR
        if clear or acted == STORM_CLEAR:  # the history names the modes acted on
            steps = self.history[n:]
            del self.history[n:]
            if self.mode != acted:
                why = steps[-1][3] if steps else "track_near_cutoff"
                self.history.append((now_ns, acted, self.mode, "track_clear" if clear else why))

    def _advance(
        self,
        now_ns: int,
        *,
        battery_fraction: float | None,
        critical_flags: tuple[str, ...],
        risks: Mapping[str, float | None],
        forecast_enabled: bool,
        recovery_checks_ok: bool,
    ) -> None:
        s = self.settings
        # What PROTECTIVE and RECOVERY need for release; SAFE does not look at it.
        rad = risks.get("radiation") if forecast_enabled else None
        rad_below = rad is not None and rad < s.release_ratio
        rad_clear = rad_below or not forecast_enabled
        # 1. Critical local fault -> SAFE from any mode (checked first: SAFE always wins).
        low = battery_fraction is not None and battery_fraction <= s.safe_battery_fraction
        if critical_flags or low:
            why = "critical_flag:" + ",".join(critical_flags) if critical_flags else "battery_low"
            self._go(now_ns, SAFE, why)
            self._safe_ok_since = None
            return
        if self.mode == SAFE:
            ok = battery_fraction is not None and battery_fraction >= s.safe_exit_battery_fraction
            if not ok:
                self._safe_ok_since = None
                return
            if self._safe_ok_since is None:
                self._safe_ok_since = now_ns
            if now_ns - self._safe_ok_since >= s.safe_exit_dwell_ns:
                self._enter_recovery(now_ns, "safe_exit_conditions_met", rad_clear)
            return

        # 2. Environmental inputs (three separate dimensions; never averaged).
        if forecast_enabled:
            vals = {k: risks.get(k) for k in RISKS}
            invalid = [k for k, v in vals.items() if v is None]
            if invalid:
                if self._invalid_since is None:
                    self._invalid_since = now_ns
                    self.notes.append((now_ns, "forecast_invalid:" + ",".join(invalid)))
            else:
                self._invalid_since = None
            valid = {k: v for k, v in vals.items() if v is not None}
        else:
            invalid, valid = [], {}
            self._invalid_since = None

        if self.mode == NOMINAL and forecast_enabled:
            high = sorted(k for k, v in valid.items() if v >= s.watch_ratio)
            stale = (self._invalid_since is not None
                     and now_ns - self._invalid_since > s.invalid_to_watch_ns)  # fmt: skip
            if high:
                self._go(now_ns, STORM_WATCH, "risk>=watch:" + ",".join(high))
            elif stale:
                self._go(
                    now_ns,
                    STORM_WATCH,
                    "forecast_invalid>" + str(s.invalid_to_watch_ns // 10**9) + "s",
                )
        if self.mode == STORM_WATCH:
            if rad is not None and rad >= s.protect_ratio:
                self._go(now_ns, PROTECTIVE, f"radiation>={s.protect_ratio}")
            else:
                calm = not invalid and all(v < s.watch_release_ratio for v in valid.values())
                if self._dwell(calm, now_ns, s.watch_release_dwell_ns):
                    self._go(now_ns, NOMINAL, "watch_released_after_dwell")
            return
        if self.mode == PROTECTIVE:
            if self._dwell(rad_below, now_ns, s.release_dwell_ns):
                self._enter_recovery(now_ns, "radiation_released_after_dwell", rad_clear)
            return
        if self.mode == RECOVERY:
            if rad is not None and rad >= s.protect_ratio:
                self._go(now_ns, PROTECTIVE, "hazard_returned_during_recovery")
            elif (
                self._dwell(rad_clear, now_ns, s.recovery_min_dwell_ns + s.payload_warmup_ns)
                and recovery_checks_ok
            ):
                self._go(now_ns, NOMINAL, "recovery_checks_passed")
