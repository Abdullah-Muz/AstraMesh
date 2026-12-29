"""Protons of the inner radiation belt over the South Atlantic (DL-190).

A static map of the measured proton flux as a function of two magnetic coordinates: the field
strength B at the point, and L = (M / B_min)^(1/3) with B_min the smallest field on the line through
it and M = 30 000 nT. Trapped protons are ordered by these, so a map measured at about 830 km gives
the flux at other heights with the same B and L. The field is IGRF-14 to degree 13.

The map (``configs/data/belt_map.json``, ``scripts/data/make_belt_map.py``) is an upper value: the
detector behind it also counts protons that come through its shield. It is a model input built from
measurements, not a radiation dose.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

Floats = npt.NDArray[np.float64]

R_REF_KM = 6371.2
M_NT = 30_000.0
L_STOP = 3.3
WGS84_A_KM, WGS84_E2 = 6378.137, 0.00669437999014
#: where the map is looked up: outside this box it is 0 (geodetic latitude, east longitude [deg])
BOX_LAT, BOX_LON = (-62.0, 20.0), (-120.0, 60.0)
GRID_DEG = 2.0


def pinned(name: str, sha256: str) -> Path:
    """The repo-relative data file, if it is the one the configuration names."""
    path = Path(__file__).resolve().parents[3] / name
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha256:
        raise ValueError(f"{name}: sha256 {got} != pinned {sha256}")
    return path


def widened(hot: npt.NDArray[np.bool_], n: int) -> npt.NDArray[np.bool_]:
    """True where ``hot`` holds within ``n`` samples, along the first axis."""
    out = hot.copy()
    for k in range(1, n + 1):
        out[k:] |= hot[:-k]
        out[:-k] |= hot[k:]
    return out


@dataclass(frozen=True)
class Field:
    """IGRF Gauss coefficients [nT] at one date, indexed [n, m]."""

    g: Floats
    h: Floats

    @classmethod
    def load(cls, path: Path, year: float) -> Field:
        d: dict[str, Any] = json.loads(path.read_text())
        epochs = d["epochs"]
        if not epochs[0] <= year <= epochs[-1]:
            raise ValueError(f"IGRF table covers {epochs[0]} - {epochs[-1]}, got {year}")
        k = min(int(np.searchsorted(epochs, year, side="right")) - 1, len(epochs) - 2)
        w = (year - epochs[k]) / (epochs[k + 1] - epochs[k])
        g, h = np.zeros((14, 14)), np.zeros((14, 14))
        for kind, n, m, values in d["coefficients"]:
            (g if kind == "g" else h)[n, m] = (1 - w) * values[k] + w * values[k + 1]
        return cls(g, h)

    def at(self, r_km: Floats) -> Floats:
        """Field [nT] at Earth-fixed positions (n, 3) [km], in the same axes."""
        r = np.linalg.norm(r_km, axis=1)
        rho = np.maximum(np.hypot(r_km[:, 0], r_km[:, 1]), 1e-6)
        ct, st = r_km[:, 2] / r, rho / r
        cp, sp = r_km[:, 0] / rho, r_km[:, 1] / rho
        one, zero = np.ones_like(r), np.zeros_like(r)
        cm, sm = [one], [zero]
        for _ in range(13):
            cm.append(cm[-1] * cp - sm[-1] * sp)
            sm.append(sm[-1] * cp + cm[-2] * sp)
        p = {(0, 0): one}  # Schmidt semi-normalised functions and their derivatives
        dp = {(0, 0): zero}
        b_r, b_t, b_p = zero.copy(), zero.copy(), zero.copy()
        q = (R_REF_KM / r) ** 2
        for n in range(1, 14):
            q = q * R_REF_KM / r
            for m in range(n + 1):
                if n == m:
                    f = 1.0 if n == 1 else np.sqrt((2 * n - 1) / (2 * n))
                    p[n, m] = f * st * p[n - 1, m - 1]
                    dp[n, m] = f * (ct * p[n - 1, m - 1] + st * dp[n - 1, m - 1])
                else:
                    a = (2 * n - 1) / np.sqrt(n * n - m * m)
                    p[n, m] = a * ct * p[n - 1, m]
                    dp[n, m] = a * (ct * dp[n - 1, m] - st * p[n - 1, m])
                    if n - 2 >= m:
                        c = np.sqrt(((n - 1) ** 2 - m * m) / (n * n - m * m))
                        p[n, m] = p[n, m] - c * p[n - 2, m]
                        dp[n, m] = dp[n, m] - c * dp[n - 2, m]
                even = self.g[n, m] * cm[m] + self.h[n, m] * sm[m]
                odd = self.h[n, m] * cm[m] - self.g[n, m] * sm[m]
                b_r += (n + 1) * q * even * p[n, m]
                b_t -= q * even * dp[n, m]
                b_p -= q * m * odd * p[n, m] / np.maximum(st, 1e-9)
        return np.column_stack([
            b_r * st * cp + b_t * ct * cp - b_p * sp,
            b_r * st * sp + b_t * ct * sp + b_p * cp,
            b_r * ct - b_t * st,
        ])  # fmt: skip

    def b_and_l(
        self, r_km: Floats, step_km: float = 100.0, l_stop: float = L_STOP
    ) -> tuple[Floats, Floats]:
        """(B [nT], L) at each position. The line is followed both ways to its weakest field, or
        until L exceeds ``l_stop``, beyond the map; such an L is only a lower bound."""

        def along(x: Floats) -> Floats:
            b = self.at(x)
            return np.asarray(b / np.linalg.norm(b, axis=1)[:, None])

        here = np.linalg.norm(self.at(r_km), axis=1)
        least = here.copy()
        for h in (step_km, -step_km):
            x, last, live = r_km.copy(), here.copy(), np.arange(len(r_km))
            for _ in range(1000):
                if len(live) == 0:
                    break
                y = x[live]
                k1 = along(y)
                k2 = along(y + h / 2 * k1)
                k3 = along(y + h / 2 * k2)
                y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + along(y + h * k3))
                b = np.linalg.norm(self.at(y), axis=1)
                least[live] = np.minimum(least[live], b)
                go = (b < last[live]) & (np.linalg.norm(y, axis=1) > R_REF_KM)
                go &= b > M_NT / l_stop**3
                x[live], last[live] = y, b
                live = live[go]
        return np.asarray(here), np.asarray((M_NT / least) ** (1 / 3))


def position_km(lat_deg: Floats, lon_deg: Floats, height_km: float) -> Floats:
    """Earth-fixed position from geodetic latitude, longitude and height above WGS 84."""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    n = WGS84_A_KM / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
    return np.column_stack([
        (n + height_km) * np.cos(lat) * np.cos(lon),
        (n + height_km) * np.cos(lat) * np.sin(lon),
        (n * (1 - WGS84_E2) + height_km) * np.sin(lat),
    ])  # fmt: skip


def geodetic(r_km: Floats) -> tuple[Floats, Floats, Floats]:
    """(latitude, longitude [deg], height [km]) on WGS 84 of positions (..., 3) in low orbit."""
    x, y, z = r_km[..., 0], r_km[..., 1], r_km[..., 2]
    rho = np.hypot(x, y)
    lat = np.arctan2(z, rho * (1 - WGS84_E2))
    for _ in range(4):
        n = WGS84_A_KM / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
        lat = np.arctan2(z + WGS84_E2 * n * np.sin(lat), rho)
    n = WGS84_A_KM / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
    height = rho * np.cos(lat) + z * np.sin(lat) - WGS84_A_KM**2 / n
    return np.degrees(lat), np.degrees(np.arctan2(y, x)), np.asarray(height)


def bilinear(table: Floats, x0: float, dx: float, y0: float, dy: float,
             x: Floats, y: Floats) -> Floats:  # fmt: skip
    """``table[i, j]`` at (x0 + i dx, y0 + j dy), held constant beyond its sides."""
    u = np.clip((x - x0) / dx, 0, table.shape[0] - 1)
    v = np.clip((y - y0) / dy, 0, table.shape[1] - 1)
    i = np.minimum(u.astype(int), table.shape[0] - 2)
    j = np.minimum(v.astype(int), table.shape[1] - 2)
    a, b = u - i, v - j
    return np.asarray(
        (1 - a) * ((1 - b) * table[i, j] + b * table[i, j + 1])
        + a * ((1 - b) * table[i + 1, j] + b * table[i + 1, j + 1])
    )


@dataclass(frozen=True)
class BeltMap:
    """Mean flux [pfu] on a regular grid of L and B; 0 beyond the last measured B of each L."""

    l0: float
    dl: float
    b0: float
    db: float
    flux: Floats

    @classmethod
    def load(cls, path: Path) -> BeltMap:
        d: dict[str, Any] = json.loads(path.read_text())
        return cls(d["l0"], d["dl"], d["b0_nt"], d["db_nt"], np.array(d["flux_pfu"], dtype=float))

    def at(self, b_nt: Floats, l_shell: Floats) -> Floats:
        inside = (
            (l_shell >= self.l0 - self.dl / 2)
            & (l_shell <= self.l0 + (self.flux.shape[0] - 0.5) * self.dl)
            & (b_nt <= self.b0 + (self.flux.shape[1] - 0.5) * self.db)
        )
        f = bilinear(self.flux, self.l0, self.dl, self.b0, self.db, l_shell, b_nt)
        return np.where(inside, f, 0.0)


@dataclass(frozen=True)
class BeltAtHeight:
    """B and L over the box at one height and date, to look many positions up quickly."""

    b_nt: Floats
    l_shell: Floats

    @classmethod
    def build(cls, field: Field, height_km: float) -> BeltAtHeight:
        lat = np.arange(BOX_LAT[0], BOX_LAT[1] + GRID_DEG / 2, GRID_DEG)
        lon = np.arange(BOX_LON[0], BOX_LON[1] + GRID_DEG / 2, GRID_DEG)
        la, lo = np.meshgrid(lat, lon, indexing="ij")
        b, ell = field.b_and_l(position_km(la.ravel(), lo.ravel(), height_km))
        return cls(b.reshape(la.shape), ell.reshape(la.shape))

    def coordinates(self, lat_deg: Floats, lon_deg: Floats) -> tuple[Floats, Floats]:
        """(B [nT], L) at positions inside the box."""
        g = (BOX_LAT[0], GRID_DEG, BOX_LON[0], GRID_DEG, lat_deg, lon_deg)
        return bilinear(self.b_nt, *g), bilinear(self.l_shell, *g)

    def flux(self, belt: BeltMap, lat_deg: Floats, lon_deg: Floats) -> Floats:
        """Flux [pfu]; 0 outside the box."""
        lon = (lon_deg + 180.0) % 360.0 - 180.0
        box = ((lat_deg >= BOX_LAT[0]) & (lat_deg <= BOX_LAT[1])
               & (lon >= BOX_LON[0]) & (lon <= BOX_LON[1]))  # fmt: skip
        return np.where(box, belt.at(*self.coordinates(lat_deg, lon)), 0.0)


def track_flux(belt: BeltMap, field: Field, r_itrs_m: Floats) -> Floats:
    """Flux [pfu] along Earth-fixed tracks (..., 3) [m] of nearly circular orbits, with the field
    taken at their mean height over the box (0.2 % in B for 5 km)."""
    lat, lon, height = geodetic(r_itrs_m / 1e3)
    box = (lat >= BOX_LAT[0]) & (lat <= BOX_LAT[1]) & (lon >= BOX_LON[0]) & (lon <= BOX_LON[1])
    if not box.any():
        return np.zeros(lat.shape)
    return BeltAtHeight.build(field, float(height[box].mean())).flux(belt, lat, lon)


# -- the wider closed zone (DL-211): where the field can hold a drifting particle -----------------
ZONE_OUTER_L, FOOT_KM = 3.0, 100.0


def weakest_at_foot(field: Field) -> tuple[Floats, Floats]:
    """(L, smallest field [nT] at 100 km over all longitudes), in steps of 0.1 L. A particle that
    drifts around the Earth on a shell stays trapped only if it turns back below this field."""
    lat, lon = np.arange(-75, 75.1, 1.0), np.arange(-180, 180, 5.0)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    b, ell = field.b_and_l(position_km(la.ravel(), lo.ravel(), FOOT_KM))
    e = np.arange(1.0, 3.31, 0.1)
    least = [b[(ell >= x) & (ell < y)].min() for x, y in pairwise(e)]
    return (e[:-1] + e[1:]) / 2, np.array(least)


def trapped(b_nt: Floats, l_shell: Floats, foot: tuple[Floats, Floats],
            outer: float = ZONE_OUTER_L, margin: float = 0.0) -> npt.NDArray[np.bool_]:  # fmt: skip
    return np.asarray((l_shell <= outer) & (b_nt <= np.interp(l_shell, *foot) * (1 + margin)))


def coordinates_in_box(
    grid: BeltAtHeight, lat_deg: Floats, lon_deg: Floats
) -> tuple[Floats, Floats]:
    """(B, L) inside the box of the belt; far too large outside it."""
    box = ((lat_deg >= BOX_LAT[0]) & (lat_deg <= BOX_LAT[1])
           & (lon_deg >= BOX_LON[0]) & (lon_deg <= BOX_LON[1]))  # fmt: skip
    b, ell = np.full(lat_deg.shape, 9e9), np.full(lat_deg.shape, 99.0)
    b[box], ell[box] = grid.coordinates(lat_deg[box], lon_deg[box])
    return b, ell


def track_in_zone(field: Field, r_itrs_m: Floats) -> npt.NDArray[np.bool_]:
    """Whether Earth-fixed tracks (..., 3) [m] of nearly circular orbits lie in the wider zone, with
    the field taken at their mean height."""
    lat, lon, height = geodetic(r_itrs_m / 1e3)
    grid = BeltAtHeight.build(field, float(height.mean()))
    return trapped(*coordinates_in_box(grid, lat, lon), weakest_at_foot(field))
