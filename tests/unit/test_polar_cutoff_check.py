"""The comparison with the polar satellites (DL-180) on made-up orbits with a known edge."""

import importlib.util
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from astramesh.forecast.replay import StormSeries

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/experiments/polar_cutoff_check.py"
spec = importlib.util.spec_from_file_location("polar_cutoff_check", SCRIPT)
assert spec is not None
assert spec.loader is not None
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

T0 = 1_067_385_600  # 29 Oct 2003
N = 5400


def _storm(sym: float) -> StormSeries:
    n = 300
    x = np.full(n, 1000.0)
    return StormSeries(T0 * 10**9, 300 * 10**9, 600 * 10**9, x, {}, np.full(n, sym), x)


def _day(edge_shift: float, sym: float, cps: float = 200.0) -> dict[str, Any]:
    """A polar orbit over the Pacific that counts ``cps`` where the invariant latitude is above the
    model's cutoff plus ``edge_shift``."""
    t = T0 + 16.0 * np.arange(N)
    phase = 2 * np.pi * (t - T0) / 6120
    d = {"t": t, "lat": np.degrees(np.arcsin(np.sin(phase) * np.sin(np.radians(98.7)))),
         "lon": np.full(N, 170.0)}  # fmt: skip
    lam = p.invariant_lat(d, T0)
    inside = lam >= p.cutoffs(np.array([sym]))[0] + edge_shift
    bg = p.background(lam)
    return d | {k: bg + np.where(inside, cps * f, 0.0) for k, f in
                (("p6", 1.0), ("p7", 0.5), ("p8", 0.1))}  # fmt: skip


def _study(monkeypatch: pytest.MonkeyPatch, d: dict[str, Any], sym: float) -> Any:
    monkeypatch.setattr(p, "read", lambda _: d)
    row, cross = p.study("x", _storm(sym), [Path("poes_n16_20031029.txt")])
    return row, cross, p.summarize([row], cross)


@pytest.mark.parametrize("sym", [0.0, -200.0])
def test_a_world_like_the_model_passes(monkeypatch: pytest.MonkeyPatch, sym: float) -> None:
    row, cross, res = _study(monkeypatch, _day(0.0, sym), sym)
    assert row["danger_100"] > 3600
    assert row["cleared_m5_100"] == 0
    assert row["danger_inside_100"] == row["danger_100"]
    assert row["danger_200"] == 0  # 200 counts are 180 pfu
    assert len(cross) > 20
    assert abs(res["edge_minus_model_deg"]["all"]["median"]) < 0.7  # one sample is 1 deg
    assert res["verdict"] == {"A_cleared_region_is_safe": True, "B_edge_matches_model": True}


def test_protons_far_beyond_the_edge_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    row, _, res = _study(monkeypatch, _day(-12.0, 0.0), 0.0)
    assert row["cleared_m5_100"] > 0
    # the 120 s guard is 7 deg of track, so it covers part of the 12 deg
    assert res["limits"]["100"]["smallest_margin_that_passes"] in range(6, 9)
    assert res["edge_minus_model_deg"]["all"]["median"] == pytest.approx(-12, abs=0.7)
    assert res["verdict"] == {"A_cleared_region_is_safe": False, "B_edge_matches_model": False}


def test_electrons_pulses_and_the_anomaly_are_not_protons() -> None:
    d = _day(0.0, 0.0)
    lam = p.invariant_lat(d, T0)
    d["p7"] = p.background(lam)
    pfu, electrons = p.flux(d, lam)
    assert electrons[pfu > 50].all()
    d["p6"][:3] = d["p7"][:3] = d["p8"][:3] = 264.0
    assert not p.usable(d)[:3].any()
    d["lon"][:] = -40.0
    assert not p.usable(d)[(d["lat"] > -60) & (d["lat"] < 15)].any()


def test_cleared_is_the_rule_as_flown() -> None:
    t = 16.0 * np.arange(200)
    lam = 40.0 + 0.2 * np.arange(200)
    out = p.cleared(t, lam, np.full(200, 65.2), 5.0)
    last = int(np.flatnonzero(out)[-1])
    assert lam[last + 8] < 60.2 <= lam[last + 9]  # 8 samples cover the 120 s guard
    t[100:] += 600
    assert not p.cleared(t, lam, np.full(200, 65.2), 5.0)[95:105].any()  # a gap in the track


def test_an_empty_file_gives_no_samples(tmp_path: Path) -> None:
    (tmp_path / "poes_n18_20061216.txt").touch()
    assert all(len(v) == 0 for v in p.read(tmp_path / "poes_n18_20061216.txt").values())
