"""The inner radiation belt over the South Atlantic (DL-190)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from astramesh.dynamics.geomagnetic import dipole_coefficients
from astramesh.dynamics.radiation_belt import (
    BeltAtHeight,
    BeltMap,
    Field,
    geodetic,
    position_km,
    track_flux,
)

DATA = Path(__file__).resolve().parents[2] / "configs" / "data"
IGRF, MAP = DATA / "igrf14_1995_2030.json", DATA / "belt_map.json"


def test_coefficients_agree_with_the_dipole_of_the_access_model() -> None:
    for year in (1998.3, 2012.0, 2027.5):
        f = Field.load(IGRF, year)
        got = (f.g[1, 0], f.g[1, 1], f.h[1, 1])
        np.testing.assert_allclose(got, dipole_coefficients(year), atol=0.01)
    with pytest.raises(ValueError, match="covers"):
        Field.load(IGRF, 1990.0)


def test_field_of_a_dipole_and_its_l_shell() -> None:
    g = np.zeros((14, 14))
    g[1, 0] = -30_000.0
    f = Field(g, np.zeros((14, 14)))
    r = np.array([[2 * 6371.2, 0.0, 0.0], [0.0, 1e-3, 6371.2]])
    np.testing.assert_allclose(f.at(r), [[0, 0, 3750.0], [0, 0, -60_000.0]], atol=0.1)
    lat = np.radians(40.0)  # on the shell L = 2: r = 2 cos^2(lat)
    r = 6371.2 * 2 * np.cos(lat) ** 2 * np.array([[np.cos(lat), 0.0, np.sin(lat)]])
    b, ell = f.b_and_l(r)
    np.testing.assert_allclose(ell, 2.0, atol=0.002)
    s = np.sin(lat) ** 2
    np.testing.assert_allclose(b, 30_000 / 8 * np.sqrt(1 + 3 * s) / (1 - s) ** 3, rtol=1e-6)


def test_field_is_weakest_over_south_america() -> None:
    """IGRF at 0 km has its minimum of about 22 100 nT near 26 S, 58 W in 2020."""
    f = Field.load(IGRF, 2020.0)
    lat, lon = np.meshgrid(np.arange(-60.0, 61, 2), np.arange(-180.0, 180, 2), indexing="ij")
    b = np.linalg.norm(f.at(position_km(lat.ravel(), lon.ravel(), 0.0)), axis=1)
    k = int(b.argmin())
    assert 21_900 < b[k] < 22_300
    assert abs(lat.ravel()[k] + 26) <= 2
    assert abs(lon.ravel()[k] + 58) <= 3


def test_geodetic_inverts_position() -> None:
    lat, lon = np.array([-70.0, -20.0, 0.0, 45.0]), np.array([-60.0, 10.0, 179.0, 0.0])
    a, o, h = geodetic(position_km(lat, lon, 525.0))
    np.testing.assert_allclose(a, lat, atol=1e-6)
    np.testing.assert_allclose(o, lon, atol=1e-9)
    np.testing.assert_allclose(h, 525.0, atol=1e-3)


def test_map_lies_over_the_south_atlantic_and_weakens_downwards() -> None:
    belt, field = BeltMap.load(MAP), Field.load(IGRF, 2003.0)
    assert np.isfinite(belt.flux).all()
    assert (belt.flux >= 0).all()
    at = {h: BeltAtHeight.build(field, h) for h in (525.0, 840.0)}
    lat, lon = np.array([-28.0, 60.0, -28.0, 0.0]), np.array([-45.0, -45.0, 120.0, 30.0])
    low, high = (at[h].flux(belt, lat, lon) for h in (525.0, 840.0))
    assert low[0] > 200
    assert high[0] > 3 * low[0]
    assert (low[1:] < 10).all()


def test_track_flux_equals_the_point_lookup() -> None:
    belt, field = BeltMap.load(MAP), Field.load(IGRF, 2003.0)
    lat = np.linspace(-60, 60, 61)
    r = position_km(lat, np.full(61, -45.0), 531.0) * 1e3
    want = BeltAtHeight.build(field, 531.0).flux(belt, lat, np.full(61, -45.0))
    np.testing.assert_allclose(track_flux(belt, field, r[:, None, :])[:, 0], want, rtol=1e-6)
    assert (track_flux(belt, field, r[-5:]) == 0).all()
