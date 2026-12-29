"""MP4 demonstration (DL-125, DL-126) and 3D animation: the traced run reuses the recorded
configuration, the window and coordinate helpers, and the renderers draw frames from a small
synthetic trace without ffmpeg. When the recorded trace is committed, it must carry the
recorded hash."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest
from PIL import Image

from astramesh.agents import supervisor
from astramesh.core.config import parse_scenario

ROOT = Path(__file__).resolve().parents[2]


def _load(rel: str, name: str) -> ModuleType:
    path = ROOT / rel
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(path.parent))
    return m


def _trace_mod() -> ModuleType:
    return _load("scripts/experiments/demo_trace.py", "demo_trace")


def _demo_mod() -> ModuleType:
    return _load("scripts/figures/make_demo.py", "make_demo")


def test_trace_reuses_the_recorded_configuration() -> None:
    m = _trace_mod()
    want = m.recorded()
    assert parse_scenario(m.config()).config_hash() == want["config_hash"]
    assert want["utility"] == "969"  # DL-124: phase5 / mar23_2024 / baseline, B4, seed 1


def test_window_starts_before_the_onset_and_is_clipped() -> None:
    m = _trace_mod()
    t = np.arange(0.0, 100 * 3600.0, 600.0)
    flux = np.full(t.size, 5.0)
    flux[t >= 20 * 3600] = 150.0
    assert m.window(t, flux) == (14 * 3600.0, 14 * 3600.0 + m.WINDOW_S)
    flux_early = np.where(t >= 3600, 150.0, 5.0)
    assert m.window(t, flux_early)[0] == 0.0  # clipped at the run start
    with pytest.raises(ValueError, match="onset"):
        m.window(t, np.full(t.size, 5.0))


def test_geocentric_lat_lon() -> None:
    m = _trace_mod()
    r = np.array([[7.0e6, 0.0, 0.0], [0.0, 7.0e6, 0.0], [0.0, 0.0, 7.0e6], [-1.0, -1.0e-9, 0.0]])
    lat, lon = m.geocentric_lat_lon(r)
    np.testing.assert_allclose(lat, [0.0, 0.0, 90.0, 0.0], atol=1e-9)
    np.testing.assert_allclose(lon[:2], [0.0, 90.0], atol=1e-9)
    assert abs(abs(lon[3]) - 180.0) < 1e-6


def _synthetic(n: int = 6) -> dict[str, Any]:
    ids = ["sc00", "sc01", "sc02", "sc03"]
    t = [1000.0 + 120.0 * i for i in range(n)]
    modes = ["NOMINAL", "STORM_WATCH", "PROTECTIVE", "PROTECTIVE", "RECOVERY", "NOMINAL"][:n]
    return {
        "epoch_utc": "2024-03-21T00:00:00+00:00",
        "spacecraft": ids, "tolerance_pfu": [100.0, 100.0, 50.0, 200.0],
        "modes": ["NOMINAL", "STORM_WATCH", "PROTECTIVE", "RECOVERY", "SAFE"],
        "frames": {
            "t_s": t, "flux_pfu": [5.0, None, 300.0, 400.0, 80.0, 20.0][:n],
            "cutoff_deg": [62.0] * n,
            "lat_deg": [[-60.0 + 25.0 * i for i in range(n)]] * 4,
            "lon_deg": [[170.0 + 5.0 * i - (360.0 if 170.0 + 5.0 * i > 180 else 0.0)
                         for i in range(n)]] * 4,  # crosses +-180 deg
            "mode": [modes] * 4,
            "in_access": [[i % 2 == 0 for i in range(n)]] * 4,
            "in_hazard": [[i in (2, 3) for i in range(n)]] * 4,
        },
        "segments": [{"spacecraft": "sc00", "task": "T1", "start_s": 1000.0, "stop_s": 1100.0,
                      "outcome": "completed"}],
        "takeovers": [{"t_s": 1240.0, "agent": "sc01", "task": "T2", "from": "sc00"}],
        "invariant_grid": {"lat_deg": [-90.0, 0.0, 90.0], "lon_deg": [-180.0, 0.0, 180.0],
                           "invariant_lat_deg": [[90.0] * 3, [0.0] * 3, [90.0] * 3]},
    }  # fmt: skip


def test_renderer_draws_every_frame_and_a_still(tmp_path: Path) -> None:
    d = _demo_mod()
    trace = _synthetic()
    _fig, update = d.build(trace)
    for i in range(len(trace["frames"]["t_s"])):
        update(i)  # no ffmpeg needed to draw
    out = tmp_path / "still.png"
    d.still(trace, out)
    assert out.stat().st_size > 10_000


def _globe_mod() -> ModuleType:
    return _load("scripts/figures/make_globe.py", "make_globe")


def test_globe_renders_a_gif_with_one_frame_per_trace_frame(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    g = _globe_mod()
    trace = _synthetic() | {"altitude_km": 525.0}
    t = trace["frames"]["t_s"]
    monkeypatch.setattr(g, "START_S", t[0])
    monkeypatch.setattr(g, "STOP_S", t[-1])
    out = tmp_path / "globe.gif"
    assert g.render(trace, out) == len(t)  # one frame has no flux value
    with Image.open(out) as im:
        assert im.size == (g.WIDTH, g.HEIGHT)
        assert getattr(im, "n_frames", 1) == len(t)


def test_globe_land_mask_and_cap_colour() -> None:
    g = _globe_mod()
    mask = g.land_mask()
    per_deg = mask.shape[0] // 180

    def land(lat: float, lon: float) -> bool:
        return bool(mask[int((lat + 90) * per_deg), int((lon + 180) * per_deg)] > 0.5)

    assert land(45.0, -100.0) and land(23.0, 10.0) and land(-85.0, 0.0)  # noqa: PT018
    assert not land(0.0, -30.0) and not land(30.0, -150.0) and not land(42.0, 51.0)  # noqa: PT018
    below, _ = g.cap_style(49.0)
    at, _ = g.cap_style(50.0)
    assert below[1] > 150 > at[1]  # yellow below the lowest tolerance, red from it
    np.testing.assert_allclose(g.cap_style(None)[0], g.cap_style(0.5)[0])


def test_sun_is_over_the_equator_near_noon_at_the_march_equinox() -> None:
    g = _globe_mod()
    v = g.sun_direction(dt.datetime(2024, 3, 20, 12, tzinfo=dt.UTC), 0.0)
    assert abs(np.degrees(np.arcsin(v[2]))) < 1.0
    assert abs(np.degrees(np.arctan2(v[1], v[0]))) < 3.0  # equation of time: about 2 deg


def test_committed_globe_gif_matches_the_script() -> None:
    g = _globe_mod()
    trace = g.load()
    assert set(g.frame_times()) <= set(trace["frames"]["t_s"])  # recorded frames only
    assert g.GIF.stat().st_size < 6_000_000
    with Image.open(g.GIF) as im:
        assert im.size == (g.WIDTH, g.HEIGHT)
        assert getattr(im, "n_frames", 1) == len(g.frame_times())


@pytest.mark.parametrize("name", ["demo_trace.json", "demo_trace_current.json"])
def test_committed_trace_matches_the_recorded_run(name: str) -> None:
    path = ROOT / "docs/results" / name
    if not path.exists():
        pytest.skip("trace not recorded yet (DL-126 order: code, then the recorded trace)")
    m = _trace_mod()
    trace = json.loads(path.read_text())
    want = m.recorded()
    assert trace["config_hash"] == want["config_hash"]
    assert str(trace["utility"]) == want["utility"]
    assert trace["git_dirty"] is False
    keys = set(_synthetic()["frames"])
    assert set(trace["frames"]) == keys
    n = len(trace["frames"]["t_s"])
    assert all(len(trace["frames"][k]) in (n, len(trace["spacecraft"])) for k in keys)


def _two_mod() -> ModuleType:
    return _load("scripts/figures/make_protection_globe.py", "make_protection_globe")


def test_two_protections_gif_draws_every_frame(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    g = _two_mod()
    trace = _synthetic() | {"altitude_km": 525.0}
    t = trace["frames"]["t_s"]
    clear = ["STORM_CLEAR" if m == "PROTECTIVE" else m for m in trace["frames"]["mode"][0]]
    modes = {"quiet_utility": 100,
             "arms": {"baseline": {"utility": 80, "mode": trace["frames"]["mode"]},
                      "per_pass": {"utility": 90, "mode": [clear] * 4}}}  # fmt: skip
    assert g.allowed(modes, "per_pass").count(True) > g.allowed(modes, "baseline").count(True)
    monkeypatch.setattr(g, "START_S", t[0])
    monkeypatch.setattr(g, "STOP_S", t[-1])
    monkeypatch.setattr(g, "TRAIL_S", 200.0)
    out = tmp_path / "two.gif"
    assert g.mg.write_gif(g.build(trace, modes), np.asarray(t), out, 500) == len(t)
    with Image.open(out) as im:
        assert im.size == (g.mg.WIDTH, g.mg.HEIGHT)


def test_the_spacecraft_is_never_behind_earth_in_the_two_protections_gif() -> None:
    g = _two_mod()
    trace = g.mg.load()
    position = g.mg.track(trace)
    earth = g.mg.Globe(trace, g.mg.view(position, g.OFF_DEG, g.NORTH_DEG), 50.0, (60.0, 60.0),
                       (120, 120))  # fmt: skip
    ratio = 1.0 + trace["altitude_km"] / g.mg.R_EARTH_KM
    assert all(earth.visible(earth.project(position(float(x)) * ratio)) for x in g.frame_times())


def test_committed_two_protections_gif_and_modes_match_the_recorded_runs() -> None:
    g = _two_mod()
    if not g.MODES.exists():
        pytest.skip("modes not recorded yet (DL-217 order: code, then the recorded modes)")
    m = _load("scripts/experiments/protection_trace.py", "protection_trace")
    modes = json.loads(g.MODES.read_text())
    assert modes["git_dirty"] is False
    trace = g.mg.load()
    for arm, run in modes["arms"].items():
        want = m.recorded(arm)
        assert (run["config_hash"], str(run["utility"])) == (want["config_hash"], want["utility"])
        assert {len(x) for x in run["mode"]} == {len(trace["frames"]["t_s"])}
    assert modes["arms"]["baseline"]["mode"] == trace["frames"]["mode"]
    # The baseline never lets instruments run where per pass does not.
    pairs = zip(g.allowed(modes, "baseline"), g.allowed(modes, "per_pass"), strict=True)
    assert all(per_pass or not baseline for baseline, per_pass in pairs)
    assert g.GIF.stat().st_size < 6_000_000
    with Image.open(g.GIF) as im:
        assert im.size == (g.mg.WIDTH, g.mg.HEIGHT)
        assert getattr(im, "n_frames", 1) == len(g.frame_times())


def _console_mod() -> ModuleType:
    return _load("scripts/figures/make_console.py", "make_console")


def test_the_rule_on_the_console_gives_the_recorded_states() -> None:
    c = _console_mod()
    trace, modes = c.mg.load(), json.loads(c.mp.MODES.read_text())
    s = c.States(trace, modes)
    shown = np.flatnonzero((s.t >= c.START_S) & (s.t <= c.STOP_S))
    assert len(shown) > 100
    assert (~s.on["baseline"] == s.alarm)[:, shown].all()
    off = ~s.on["per_pass"]
    differs = [(j, k) for j in range(4) for k in shown if off[j, k] != (s.alarm & s.near)[j, k]]
    # A spacecraft acts on its own estimate of the zone: one frame at a switch may differ.
    assert len(differs) <= 4
    assert all(off[j, k - 1] != off[j, k] or off[j, k] != off[j, k + 1] for j, k in differs)
    for on in s.on.values():
        assert s.hazard.any(axis=1).all()
        assert not (on & s.hazard).any()
    # The systems panel: a science mode allows the payload and new tasks, and nothing else changes.
    assert set(c.mp.ON_MODES) == supervisor.SCIENCE_MODES == supervisor.TASKING_MODES
    assert c.BLOCKS.count(c.SWITCHED) == 1
    assert (s.local[~np.array(trace["frames"]["in_access"][0])] == 0).all()
    times = [t for t, _ in s.captions]
    assert times == sorted(times)
    assert "A 2:24 h, B 12:22 h" in s.caption(c.STOP_S)


def test_console_draws_a_frame_without_the_downloaded_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import matplotlib

    c = _console_mod()
    for name in ("day.jpg", "night.jpg"):
        Image.new("RGB", (64, 32), (40, 60, 90)).save(tmp_path / name)
    font = Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
    for face in (c.REGULAR, c.SEMI, c.MONO, c.MONO_MEDIUM):
        (tmp_path / f"{face}.ttf").write_bytes(font.read_bytes())
    console = c.Console(c.mg.load(), json.loads(c.mp.MODES.read_text()), tmp_path)
    assert console.inclination == pytest.approx(97.5, abs=0.05)
    # Drawn further apart than they fly, no spacecraft may seem exposed with its instruments on.
    s = console.s
    for x in np.arange(c.START_S, c.STOP_S, 60.0):
        k = s.index(x)
        for j in range(4):
            v = console.along(x, np.radians((1.5 - j) * c.SPREAD_DEG))
            lon = np.degrees(np.arctan2(v[1], v[0]) - c.mg.EARTH_RATE_RAD_S * x)
            at = s.invariant(np.degrees(np.arcsin(v[2:])), np.array([(lon + 180) % 360 - 180]))
            if at[0] >= s.cutoff[k] and s.flux[k] >= s.limits[j]:
                assert not any(on[j, k] for on in s.on.values())
    monkeypatch.setattr(c.satellite_model, "SAMPLES", 1)
    im = console.draw(c.STOP_S)
    assert im.size == (c.WIDTH, c.HEIGHT)
    assert len(im.getcolors(c.WIDTH * c.HEIGHT) or []) > 1000


def test_committed_console_video_and_gif() -> None:
    c = _console_mod()
    assert c.MP4.stat().st_size < 25_000_000
    assert c.GIF.stat().st_size < 10_000_000
    with Image.open(c.GIF) as im:
        assert im.size == c.GIF_SIZE
        assert getattr(im, "n_frames", 1) == len(c.gif_frames())
