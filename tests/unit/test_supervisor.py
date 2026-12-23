"""Five-mode protection supervisor (DL-054, DL-056) and Gate P3 properties: SAFE always
overrides, invalid forecasts are not zero risk, no mode chatter under brief noise."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astramesh.agents.supervisor import (
    MODES,
    NOMINAL,
    PROTECTIVE,
    RECOVERY,
    SAFE,
    SCIENCE_MODES,
    STORM_WATCH,
    Supervisor,
    SupervisorSettings,
)

S = 10**9
STEP = 10 * S


def _sup() -> Supervisor:
    return Supervisor(SupervisorSettings())


def _risks(
    rad: float | None = 0.1, nav: float | None = 0.1, orb: float | None = 0.1
) -> dict[str, float | None]:
    return {"radiation": rad, "navcomms": nav, "orbital": orb}


def _feed(sup: Supervisor, t: int, *, batt: float | None = 0.8, flags: tuple[str, ...] = (),
          risks: dict[str, float | None] | None = None, enabled: bool = True,
          checks: bool = True) -> str:  # fmt: skip
    sup.update(t, battery_fraction=batt, critical_flags=flags,
               risks=_risks() if risks is None else risks, forecast_enabled=enabled,
               recovery_checks_ok=checks)  # fmt: skip
    return sup.mode


def _run(sup: Supervisor, t0: int, n: int, **kw: object) -> int:
    """Feed ``n`` steps from ``t0`` with the same inputs; return the next time."""
    for k in range(n):
        _feed(sup, t0 + k * STEP, **kw)  # type: ignore[arg-type]
    return t0 + n * STEP


def test_watch_entry_on_any_dimension_without_protection() -> None:
    for dim in ("navcomms", "orbital"):
        s = _sup()
        r = _risks(**{"nav" if dim == "navcomms" else "orb": 0.9})
        assert _feed(s, 0, risks=r) == STORM_WATCH
        assert _feed(s, STEP, risks={**r, dim: 5.0}) == STORM_WATCH  # never PROTECTIVE
        assert s.history[0][3] == f"risk>=watch:{dim}"


def test_full_protective_cycle_with_chain_recovery_and_checks() -> None:
    s = _sup()
    assert _feed(s, 0, risks=_risks(rad=1.2)) == PROTECTIVE
    assert [h[2] for h in s.history] == [STORM_WATCH, PROTECTIVE]  # chained, both logged
    t = _run(s, STEP, 180, risks=_risks(rad=0.5))  # 30 min below release (incl. first sample)
    assert s.mode == PROTECTIVE
    assert _feed(s, t, risks=_risks(rad=0.5)) == RECOVERY
    t += STEP
    t = _run(s, t, 29, risks=_risks(rad=0.5), checks=True)  # < 5 min in RECOVERY
    assert s.mode == RECOVERY
    assert _feed(s, t, risks=_risks(rad=0.5), checks=False) == RECOVERY  # checks fail: wait
    assert _feed(s, t + STEP, risks=_risks(rad=0.5), checks=True) == NOMINAL


def test_hazard_returning_during_recovery_goes_back_to_protective() -> None:
    s = _sup()
    _feed(s, 0, risks=_risks(rad=1.5))
    t = _run(s, STEP, 181, risks=_risks(rad=0.5))
    assert s.mode == RECOVERY
    assert _feed(s, t, risks=_risks(rad=1.1)) == PROTECTIVE


def test_watch_release_needs_all_valid_and_calm_for_dwell() -> None:
    s = _sup()
    _feed(s, 0, risks=_risks(nav=0.7))
    t = _run(s, STEP, 170, risks=_risks(nav=0.4))
    _feed(s, t, risks=_risks(nav=None))  # invalid: dwell restarts
    t += STEP
    t = _run(s, t, 180, risks=_risks(nav=0.4))
    assert s.mode == STORM_WATCH
    assert _feed(s, t, risks=_risks(nav=0.4)) == NOMINAL


def test_invalid_forecast_policy() -> None:
    s = _sup()
    t = _run(s, 0, 61, risks=_risks(rad=None))  # exactly 600 s invalid: still NOMINAL
    assert s.mode == NOMINAL
    assert _feed(s, t, risks=_risks(rad=None)) == STORM_WATCH  # > 10 min: uncertainty
    assert s.history[-1][3] == "forecast_invalid>600s"
    t = _run(s, t + STEP, 500, risks=_risks(rad=None))
    assert s.mode == STORM_WATCH  # invalid alone never triggers PROTECTIVE nor releases
    assert [n for _, n in s.notes] == ["forecast_invalid:radiation"]  # once per episode


def test_invalid_never_releases_protective() -> None:
    s = _sup()
    _feed(s, 0, risks=_risks(rad=2.0))
    _run(s, STEP, 1000, risks=_risks(rad=None))
    assert s.mode == PROTECTIVE


@pytest.mark.parametrize("start", [_risks(), _risks(nav=0.7), _risks(rad=1.5)])
def test_safe_overrides_from_any_mode_and_exits_to_recovery(start: dict[str, float | None]) -> None:
    s = _sup()
    _feed(s, 0, risks=start)
    assert _feed(s, STEP, flags=("F1",), risks=start) == SAFE
    t = _run(s, 2 * STEP, 50, flags=("F1",), risks=_risks(rad=0.0))  # good forecast: no exit
    assert s.mode == SAFE
    t = _run(s, t, 60, batt=0.6, risks=_risks(rad=0.0))  # 10 min clear + battery >= 50%
    assert s.mode == SAFE
    assert _feed(s, t, batt=0.6, risks=_risks(rad=0.0)) == RECOVERY
    s2 = _sup()
    _feed(s2, 0, risks=start)
    assert _feed(s2, STEP, batt=0.10, risks=start) == SAFE  # battery_low


def test_no_forecast_service_means_no_environmental_input() -> None:
    s = _sup()
    _run(s, 0, 100, risks={}, enabled=False)
    assert s.mode == NOMINAL
    assert s.notes == []


def test_brief_noise_does_not_chatter() -> None:
    """Radiation jittering across every threshold each step for 3 h."""
    s = _sup()
    for k in range(1080):
        _feed(s, k * STEP, risks=_risks(rad=(1.01, 0.79, 0.59, 0.49)[k % 4]))
    assert [h[2] for h in s.history] == [STORM_WATCH, PROTECTIVE]


def _to_safe_exit_dwell(sup: Supervisor) -> int:
    """SAFE on a critical flag, then 300 s of the 600 s exit dwell; return the next time."""
    _feed(sup, 0, flags=("F1",))
    t = _run(sup, STEP, 30, batt=0.6)
    assert sup.mode == SAFE
    return t


def test_critical_flag_returning_in_safe_restarts_the_exit_dwell() -> None:
    s = _sup()
    t = _to_safe_exit_dwell(s)
    _feed(s, t, batt=0.6, flags=("F1",))
    t = _run(s, t + STEP, 60, batt=0.6)
    assert s.mode == SAFE
    assert _feed(s, t, batt=0.6) == RECOVERY


@pytest.mark.parametrize("batt", [0.49, None])
def test_battery_below_exit_level_or_unknown_restarts_the_safe_exit_dwell(
    batt: float | None,
) -> None:
    s = _sup()
    t = _to_safe_exit_dwell(s)
    _feed(s, t, batt=batt)
    t = _run(s, t + STEP, 60, batt=0.6)
    assert s.mode == SAFE
    assert _feed(s, t, batt=0.6) == RECOVERY


def test_safe_is_not_left_without_battery_telemetry() -> None:
    s = _sup()
    _feed(s, 0, flags=("F1",))
    _run(s, STEP, 200, batt=None)
    assert s.mode == SAFE


def test_calm_time_in_storm_watch_does_not_count_towards_protective_release() -> None:
    s = _sup()
    _feed(s, 0, risks=_risks(nav=0.7))
    t = _run(s, STEP, 170, risks=_risks(rad=0.4))  # 28 min calm in STORM_WATCH
    assert _feed(s, t, risks=_risks(rad=1.2)) == PROTECTIVE
    t = _run(s, t + STEP, 180, risks=_risks(rad=0.4))
    assert s.mode == PROTECTIVE  # 30 min below release needed from here
    assert _feed(s, t, risks=_risks(rad=0.4)) == RECOVERY


def test_brief_radiation_rise_restarts_the_protective_release_dwell() -> None:
    s = _sup()
    _feed(s, 0, risks=_risks(rad=1.2))
    t = _run(s, STEP, 170, risks=_risks(rad=0.5))
    _feed(s, t, risks=_risks(rad=0.9))  # above release, below protect
    t = _run(s, t + STEP, 180, risks=_risks(rad=0.5))
    assert s.mode == PROTECTIVE
    assert _feed(s, t, risks=_risks(rad=0.5)) == RECOVERY


def test_invalid_time_is_counted_per_episode() -> None:
    s = _sup()
    t = _run(s, 0, 40, risks=_risks(nav=None))
    _feed(s, t)  # valid again
    t = _run(s, t + STEP, 61, risks=_risks(nav=None))  # exactly 600 s in this episode
    assert s.mode == NOMINAL
    assert _feed(s, t, risks=_risks(nav=None)) == STORM_WATCH
    assert len(s.notes) == 2  # one note per episode


def test_thresholds_at_their_exact_values() -> None:
    """DL-056: enter at >= 0.6 and >= 1.0; release only below 0.8 and below 0.5."""
    assert _feed(_sup(), 0, risks=_risks(nav=0.6)) == STORM_WATCH
    s = _sup()
    assert _feed(s, 0, risks=_risks(rad=1.0)) == PROTECTIVE
    _run(s, STEP, 400, risks=_risks(rad=0.8))
    assert s.mode == PROTECTIVE
    w = _sup()
    _feed(w, 0, risks=_risks(nav=0.7))
    _run(w, STEP, 400, risks=_risks(nav=0.5))
    assert w.mode == STORM_WATCH


def _in_recovery(how: str, risks: dict[str, float | None]) -> tuple[Supervisor, int]:
    """Protected at 1.5, then in RECOVERY by a normal release or through SAFE, with
    ``risks`` from the entry into RECOVERY on; return the next time."""
    s = _sup()
    _feed(s, 0, risks=_risks(rad=1.5))
    if how == "release":
        t = _run(s, STEP, 181, risks=_risks(rad=0.5))
    else:
        _feed(s, STEP, flags=("F1",), risks=_risks(rad=None))
        t = _run(s, 2 * STEP, 60, risks=_risks(rad=None))
        _feed(s, t, risks=risks)
        t += STEP
    assert s.mode == RECOVERY
    return s, t


@pytest.mark.parametrize("how", ["release", "safe"])
@pytest.mark.parametrize("rad", [None, 0.8, 0.99])
def test_recovery_is_not_left_without_valid_radiation_below_release(
    how: str, rad: float | None
) -> None:
    """DL-158: RECOVERY is a protected mode, so an invalid input does not release it, nor
    does a value at which PROTECTIVE would not release."""
    s, t = _in_recovery(how, _risks(rad=rad))
    t = _run(s, t, 1000, risks=_risks(rad=rad))
    assert s.mode == RECOVERY
    t = _run(s, t, 30, risks=_risks(rad=0.79))
    assert s.mode == RECOVERY  # 5 min of valid radiation below release needed from here
    assert _feed(s, t, risks=_risks(rad=0.79)) == NOMINAL


@pytest.mark.parametrize("rad", [None, 0.8])
def test_radiation_not_clear_for_one_step_restarts_the_recovery_dwell(rad: float | None) -> None:
    s, t = _in_recovery("release", _risks(rad=0.5))
    t = _run(s, t, 29, risks=_risks(rad=0.5))
    _feed(s, t, risks=_risks(rad=rad))
    t = _run(s, t + STEP, 30, risks=_risks(rad=0.5))
    assert s.mode == RECOVERY
    assert _feed(s, t, risks=_risks(rad=0.5)) == NOMINAL


@pytest.mark.parametrize(("enabled", "risks"), [(True, _risks()), (False, {})])
def test_recovery_after_safe_counts_from_entry_when_radiation_is_clear(
    enabled: bool, risks: dict[str, float | None]
) -> None:
    """Also without a forecast service, which gives no radiation input to wait for."""
    s = _sup()
    _feed(s, 0, flags=("F1",), risks=risks, enabled=enabled)
    t = _run(s, STEP, 61, risks=risks, enabled=enabled)
    assert s.mode == RECOVERY
    t = _run(s, t, 29, risks=risks, enabled=enabled)
    assert s.mode == RECOVERY
    assert _feed(s, t, risks=risks, enabled=enabled) == NOMINAL


def test_other_invalid_inputs_do_not_hold_recovery() -> None:
    """Only radiation protects, so only radiation holds RECOVERY."""
    s, t = _in_recovery("release", _risks(rad=0.5))
    _run(s, t, 31, risks=_risks(rad=0.5, nav=None, orb=5.0))
    assert [h[2] for h in s.history][-2:] == [NOMINAL, STORM_WATCH]


def test_payload_is_allowed_only_in_nominal_and_storm_watch() -> None:
    """Written out rather than compared with SCIENCE_MODES; `test_properties` rarely
    reaches RECOVERY, which needs a long steady condition."""
    allowed = {m: Supervisor(SupervisorSettings(), mode=m).allows_payload() for m in MODES}
    assert allowed == {NOMINAL: True, STORM_WATCH: True, PROTECTIVE: False, RECOVERY: False,
                       SAFE: False}  # fmt: skip


inputs = st.lists(
    st.tuples(
        st.one_of(st.none(), st.floats(0.0, 1.0)),
        st.lists(st.sampled_from(["F1", "F2"]), max_size=2, unique=True),
        st.tuples(*(st.one_of(st.none(), st.floats(0.0, 3.0)) for _ in range(3))),
        st.booleans(),
        st.booleans(),
    ),
    max_size=400,
)


@settings(max_examples=200)
@given(inputs)
def test_properties(
    seq: list[tuple[float | None, list[str], tuple[float | None, ...], bool, bool]],
) -> None:
    s = _sup()
    for k, (batt, flags, (rad, nav, orb), enabled, checks) in enumerate(seq):
        s.update(k * STEP, battery_fraction=batt, critical_flags=tuple(flags),
                 risks=_risks(rad, nav, orb), forecast_enabled=enabled,
                 recovery_checks_ok=checks)  # fmt: skip
        assert s.mode in MODES
        assert s.allows_payload() == (s.mode in SCIENCE_MODES)
        if flags or (batt is not None and batt <= 0.10):
            assert s.mode == SAFE  # SAFE always overrides
    for t, old, new, _ in s.history:
        assert not (old == SAFE and new != RECOVERY)  # SAFE only exits through RECOVERY
        assert not (old == PROTECTIVE and new == NOMINAL)  # PROTECTIVE exits via RECOVERY
        assert not (new == PROTECTIVE and old == NOMINAL)  # always via STORM_WATCH
        assert t >= 0


held = st.lists(
    st.tuples(
        st.integers(1, 200),  # steps for which the input is held (up to 2000 s)
        st.sampled_from([0.8, 0.8, 0.8, 0.3, 0.05, None]),
        st.sampled_from([(), (), (), ("F1",)]),
        st.sampled_from([0.1, 0.5, 0.79, 0.8, 0.9, 1.0, 1.5, None]),
        st.sampled_from([0.1, 0.1, 0.7, None]),
        st.booleans(),
    ),
    max_size=20,
)


@settings(max_examples=200)
@given(held)
def test_properties_with_held_inputs(
    seq: list[tuple[int, float | None, tuple[str, ...], float | None, float | None, bool]],
) -> None:
    """`test_properties` changes every input at each step, so dwells rarely complete and
    RECOVERY is rarely reached. Here each input is held, and the exits are checked as well."""
    s = _sup()
    t, below_release = 0, 0
    for n, batt, flags, rad, nav, checks in seq:
        for _ in range(n):
            before = s.mode
            s.update(t, battery_fraction=batt, critical_flags=flags, risks=_risks(rad, nav),
                     forecast_enabled=True, recovery_checks_ok=checks)  # fmt: skip
            below_release = below_release + 1 if rad is not None and rad < 0.8 else 0
            if flags or (batt is not None and batt <= 0.10):
                assert s.mode == SAFE
            if s.mode in (PROTECTIVE, RECOVERY, SAFE):
                assert not s.allows_payload()
            if before == SAFE:
                assert s.mode in (SAFE, RECOVERY)
            if before == PROTECTIVE:
                assert s.mode in (PROTECTIVE, SAFE, RECOVERY)
                if s.mode == RECOVERY:  # 30 min of valid radiation below release, no less
                    assert below_release > 180
            if before == RECOVERY and s.mode in SCIENCE_MODES:  # and 5 min to leave RECOVERY
                assert below_release > 30
            t += STEP


@pytest.mark.parametrize(
    "kw",
    [{"safe_battery_fraction": 0.6}, {"release_ratio": 1.0}, {"watch_ratio": 1.2},
     {"watch_release_ratio": 0.7}, {"recovery_min_dwell_ns": -1}],
)  # fmt: skip
def test_settings_validated(kw: dict[str, float]) -> None:
    with pytest.raises(ValueError, match=r"need|dwell"):
        SupervisorSettings(**kw)  # type: ignore[arg-type]
