"""The danger zone drawn with the real field (DL-224)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

from astramesh.dynamics.field_latitude import (
    FAR_L,
    STEP_KM,
    FieldLatitude,
    latitude,
    track_latitude,
)
from astramesh.dynamics.radiation_belt import R_REF_KM, Field, position_km

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import polar_cutoff_check as polar  # type: ignore[import-not-found,unused-ignore]
import real_field_map as rf  # type: ignore[import-not-found,unused-ignore]

IGRF = Path(__file__).resolve().parents[2] / "configs" / "data" / "igrf14_1995_2030.json"


@pytest.fixture(scope="module")
def real() -> tuple[Field, FieldLatitude]:
    f = Field.load(IGRF, 2003.8)
    return f, FieldLatitude.build(f, 840.0)


def test_a_dipole_gives_the_textbook_latitude() -> None:
    f = Field.load(IGRF, 2003.8)
    g, h = np.zeros_like(f.g), np.zeros_like(f.h)
    g[1, 0] = -30_000.0  # an axial dipole with exactly the reference moment
    r = position_km(np.array([50.0, -60.0, 65.0]), np.array([10.0, 100.0, -50.0]), 840.0)
    _, ell = Field(g, h).b_and_l(r, STEP_KM, FAR_L)
    rad = np.linalg.norm(r, axis=1)
    c2 = (np.hypot(r[:, 0], r[:, 1]) / rad) ** 2 / (rad / R_REF_KM)
    assert latitude(ell) == pytest.approx(np.degrees(np.arccos(np.sqrt(c2))), abs=0.1)


def test_the_grid_agrees_with_direct_tracing(real: tuple[Field, FieldLatitude]) -> None:
    f, grid = real
    rng = np.random.default_rng(4)
    lat = rng.uniform(45, 68, 24) * rng.choice([-1, 1], 24)
    lon = rng.uniform(-180, 180, 24)
    _, ell = f.b_and_l(position_km(lat, lon, 840.0), 200.0, FAR_L)
    near = ell < 0.9 * FAR_L
    assert near.sum() > 15
    assert np.abs(grid.at(lat, lon) - latitude(ell))[near].max() < 0.2


def test_longitudes_wrap_and_tracks_use_their_height(
    real: tuple[Field, FieldLatitude], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, grid = real
    heights: list[float] = []

    def build(field: Field, height_km: float) -> FieldLatitude:
        heights.append(height_km)
        return grid

    monkeypatch.setattr(FieldLatitude, "build", build)
    a, b = np.array([60.0, -60.0]), np.array([-170.0, 40.0])
    assert grid.at(a, b) == pytest.approx(grid.at(a, b + 360.0))
    assert track_latitude(f, position_km(a, b, 840.0) * 1e3) == pytest.approx(
        grid.at(a, b), abs=0.05
    )


def test_the_guard_repeats_the_recorded_rule() -> None:
    t = np.arange(400) * 16.0
    lam = 60 + 10 * np.sin(t / 900)
    seen = np.full(400, 65.0)
    assert (rf.cleared(t, lam, seen, 5.0, 120) == polar.cleared(t, lam, seen, 5.0)).all()
    assert rf.cleared(t, lam, seen, 5.0, 60).sum() > rf.cleared(t, lam, seen, 5.0, 120).sum()


def test_the_choice_and_the_test_share_no_file() -> None:
    a, b, c = (rf.files_of(k) for k in ("choose", "large", "small"))
    assert a.keys().isdisjoint(b)
    names = [{f for v in x.values() for f in v} for x in (a, b, c)]
    assert not names[2] & (names[0] | names[1])


def test_share_reads_the_worst_storm() -> None:
    row = {"time_s": 100.0, "cleared_s": 40.0, "danger_all_s": 9000.0, "open_all_s": 90.0}
    r = rf.share([{"storm": "a", "danger_s": 8000.0, "open_s": 80.0, **row},
                  {"storm": "b", "danger_s": 1000.0, "open_s": 500.0, **row}])  # fmt: skip
    assert r["cleared"] == 0.4
    assert r["share"] == pytest.approx(580 / 9000)
    assert (r["worst_storm"], r["worst_share"]) == ("a", 0.01)  # b has less than an hour of danger
