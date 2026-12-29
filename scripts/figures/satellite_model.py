"""A small satellite seen at the angle of an isometric view, for the console video (DL-219).

A generic small satellite, not the design of a real one: the simulation has no spacecraft geometry.
Boxes and cylinders are ray-traced once with sunlight, shadows and simple materials. The console
then colours the parts by their state.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
Vec = tuple[float, float, float]

SQRT2, SQRT3, SQRT6 = 2**0.5, 3**0.5, 6**0.5
TOWARDS: Array = np.array([1.0, -1.0, 1.0]) / SQRT3  # x to the lower right, y to the upper right
RIGHT: Array = np.array([1.0, 1.0, 0.0]) / SQRT2
UP: Array = np.array([-1.0, 1.0, 2.0]) / SQRT6
SUN: Array = np.array([0.42, -0.50, 0.76]) / np.linalg.norm([0.42, -0.50, 0.76])
SAMPLES = 3  # per pixel and axis
NONE, INSTRUMENT, COMPUTER, NAVIGATION, POWER, RADIO = range(6)


@dataclass(frozen=True)
class Solid:
    """An axis-aligned box, or a cylinder along ``axis`` that fills it."""

    lo: Vec
    hi: Vec
    material: str
    part: int = NONE
    axis: int | None = None


def _box(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float], material: str,
         part: int = NONE) -> Solid:  # fmt: skip
    return Solid((x[0], y[0], z[0]), (x[1], y[1], z[1]), material, part)


def _tube(axis: int, along: tuple[float, float], centre: tuple[float, float], r: float,
          material: str, part: int = NONE) -> Solid:  # fmt: skip
    lo, hi = [0.0] * 3, [0.0] * 3
    across = [a for a in range(3) if a != axis]
    lo[axis], hi[axis] = along
    for a, c in zip(across, centre, strict=True):
        lo[a], hi[a] = c - r, c + r
    return Solid((lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2]), material, part, axis)


def solids() -> list[Solid]:
    out = [_box((0.0, 2.2), (-0.5, 0.5), (-0.5, 0.5), "foil")]
    for x in (0.0, 1.1, 2.2):
        out.append(_box((x - 0.03, x + 0.03), (-0.525, 0.525), (-0.525, 0.525), "metal"))
    for y in (-0.5, 0.5):
        for z in (-0.5, 0.5):
            out.append(_box((0.0, 2.2), (y - 0.03, y + 0.03), (z - 0.03, z + 0.03), "metal"))
    # The instrument: housing, barrel, front ring and lens
    out += [
        _box((2.23, 2.72), (-0.44, 0.44), (-0.44, 0.44), "white", INSTRUMENT),
        _tube(0, (2.72, 3.36), (0.0, 0.0), 0.36, "black", INSTRUMENT),
        _tube(0, (2.86, 2.92), (0.0, 0.0), 0.385, "metal", INSTRUMENT),
        _tube(0, (3.30, 3.42), (0.0, 0.0), 0.40, "lens", INSTRUMENT),
    ]
    out += [_box((x, x + 0.03), (-0.36, 0.36), (0.44, 0.54), "white", INSTRUMENT)
            for x in np.arange(2.30, 2.68, 0.085)]  # fmt: skip
    # The flight computer: a finned box on the top deck
    out.append(_box((1.02, 1.62), (-0.30, 0.30), (0.5, 0.62), "graphite", COMPUTER))
    out += [_box((x, x + 0.03), (-0.28, 0.28), (0.62, 0.69), "graphite", COMPUTER)
            for x in np.arange(1.06, 1.60, 0.075)]  # fmt: skip
    # Navigation: two antenna pucks and a star tracker
    out += [
        _tube(2, (0.5, 0.60), (1.93, 0.24), 0.13, "white", NAVIGATION),
        _tube(2, (0.60, 0.64), (1.93, 0.24), 0.08, "white", NAVIGATION),
        _box((1.80, 2.04), (-0.36, -0.12), (0.5, 0.64), "metal", NAVIGATION),
        _tube(2, (0.64, 0.86), (1.92, -0.24), 0.10, "black", NAVIGATION),
    ]
    # The radio: a dish on a mast
    out += [
        _tube(2, (0.5, 0.80), (0.42, 0.0), 0.045, "metal", RADIO),
        _tube(2, (0.80, 0.90), (0.42, 0.0), 0.40, "dish", RADIO),
        _tube(2, (0.86, 1.16), (0.42, 0.0), 0.025, "metal", RADIO),
        _tube(2, (1.14, 1.20), (0.42, 0.0), 0.075, "white", RADIO),
    ]
    # The solar wings
    for side in (-1.0, 1.0):
        for x in (0.65, 1.55):
            ends = sorted((side * 0.5, side * 0.78))
            out.append(_tube(1, (ends[0], ends[1]), (x, 0.0), 0.028, "metal", POWER))
        for near, far in ((0.78, 1.66), (1.71, 2.59)):
            y0, y1 = sorted((side * near, side * far))
            out.append(_box((0.38, 1.82), (y0, y1), (-0.022, 0.022), "cells", POWER))
    return out


def _hit(s: Solid, o: Array, d: Array) -> tuple[Array, Array]:
    """Distance along each ray (inf for a miss) and the normal there."""
    lo, hi = np.array(s.lo), np.array(s.hi)
    n = np.zeros_like(o)
    if s.axis is None:
        a, b = (lo - o) / d, (hi - o) / d
        near, far = np.minimum(a, b), np.maximum(a, b)
        axis = near.argmax(axis=1)
        t0, t1 = near.max(axis=1), far.min(axis=1)
        n[np.arange(len(o)), axis] = -np.sign(d[axis])
        return np.where((t1 >= t0) & (t0 > 1e-6), t0, np.inf), n
    ax = s.axis
    p, q = (a for a in range(3) if a != ax)
    centre, r = (lo + hi) / 2, (hi[p] - lo[p]) / 2
    ox, oy = o[:, p] - centre[p], o[:, q] - centre[q]
    aa = d[p] ** 2 + d[q] ** 2
    if aa < 1e-12:
        side = np.full(len(o), np.inf)
    else:
        bb, cc = ox * d[p] + oy * d[q], ox**2 + oy**2 - r**2
        disc = bb**2 - aa * cc
        side = np.where(disc > 0, (-bb - np.sqrt(np.maximum(disc, 0.0))) / aa, np.inf)
        at = o[:, ax] + np.where(np.isfinite(side), side, 0.0) * d[ax]
        side = np.where((side > 1e-6) & (at >= lo[ax]) & (at <= hi[ax]), side, np.inf)
    face = hi[ax] if d[ax] < 0 else lo[ax]
    cap = (face - o[:, ax]) / d[ax]
    x, y = ox + cap * d[p], oy + cap * d[q]
    cap = np.where((x**2 + y**2 <= r**2) & (cap > 1e-6), cap, np.inf)
    t = np.minimum(side, cap)
    on_side = np.isfinite(side) & (side <= cap)
    n[on_side, p] = (ox + side * d[p])[on_side] / r if on_side.any() else 0.0
    n[on_side, q] = (oy + side * d[q])[on_side] / r if on_side.any() else 0.0
    n[~on_side, ax] = -np.sign(d[ax])
    return t, n


def _crinkle(points: Array, normals: Array) -> Array:
    """Normals of a crumpled foil: small flat facets."""
    rng = np.random.default_rng(3)
    seeds = rng.uniform((-0.1, -0.6, -0.6), (2.3, 0.6, 0.6), (3000, 3))
    tilt = rng.normal(0.0, 0.34, (3000, 3))
    nearest = np.empty(len(points), dtype=int)
    for i in range(0, len(points), 20000):
        part = points[i : i + 20000]
        nearest[i : i + 20000] = ((part[:, None] - seeds[None]) ** 2).sum(axis=2).argmin(axis=1)
    out: Array = normals + tilt[nearest]
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def _surface(s: Solid, p: Array, n: Array) -> tuple[Array, Array, float, float]:
    """Colour, normal, strength and sharpness of the highlight."""
    c = np.empty_like(p)
    if s.material == "foil":
        c[:] = (0.90, 0.56, 0.16)
        return c, _crinkle(p, n), 0.85, 22.0
    if s.material == "metal":
        c[:] = (0.66, 0.69, 0.73)
        return c, n, 0.5, 30.0
    if s.material == "white":
        c[:] = (0.86, 0.87, 0.89)
        return c, n, 0.10, 12.0
    if s.material == "graphite":
        c[:] = (0.20, 0.22, 0.26)
        return c, n, 0.35, 18.0
    if s.material == "black":
        c[:] = (0.10, 0.11, 0.13)
        return c, n, 0.45, 16.0
    centre = (np.array(s.lo) + np.array(s.hi)) / 2
    if s.material == "dish":
        c[:] = (0.88, 0.89, 0.91)
        top = n[:, 2] > 0.5
        bowl = n.copy()
        bowl[top, :2] = -(p[top, :2] - centre[:2]) * 1.9  # a hollow, not a plate
        return c, bowl / np.linalg.norm(bowl, axis=1, keepdims=True), 0.15, 14.0
    if s.material == "lens":
        c[:] = (0.62, 0.65, 0.70)
        front = n[:, 0] > 0.5
        r = np.hypot(p[:, 1], p[:, 2])
        glass = front & (r < 0.30)
        c[glass] = np.array([0.04, 0.09, 0.17]) + (r[glass, None] / 0.30) ** 2 * 0.05
        c[front & (r >= 0.30) & (r < 0.325)] = (0.05, 0.05, 0.06)
        return c, n, 0.6, 24.0
    # Solar cells: 8 x 5 on each panel, with silver lines between them
    c[:] = (0.05, 0.09, 0.24)
    u = (p[:, 0] - s.lo[0]) / (s.hi[0] - s.lo[0]) * 8
    v = (p[:, 1] - s.lo[1]) / (s.hi[1] - s.lo[1]) * 5
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    c *= (0.82 + 0.36 * ((i * 7 + j * 13) % 5) / 4)[:, None]
    finger = np.abs((u * 6) % 1 - 0.5) > 0.44
    c[finger] = c[finger] * 0.7 + np.array([0.30, 0.34, 0.42]) * 0.3
    gap = np.minimum(np.minimum(u % 1, 1 - u % 1) / 8 * (s.hi[0] - s.lo[0]),
                     np.minimum(v % 1, 1 - v % 1) / 5 * (s.hi[1] - s.lo[1]))  # fmt: skip
    c[(gap < 0.010) | (np.abs(n[:, 2]) < 0.5)] = (0.72, 0.75, 0.79)
    return c, n, 0.55, 40.0


class Picture:
    """The satellite as layers of ``size`` (width, height) pixels, ``unit`` pixels per unit."""

    def __init__(self, size: tuple[int, int], unit: float, centre: tuple[float, float]) -> None:
        self.size, self.unit, self.centre = size, unit, centre
        w, h, m = size[0], size[1], SAMPLES
        xx, yy = np.meshgrid((np.arange(w * m) + 0.5) / m, (np.arange(h * m) + 0.5) / m)
        a, b = (xx.ravel() - centre[0]) / unit, (centre[1] - yy.ravel()) / unit
        o = a[:, None] * RIGHT + b[:, None] * UP + 30.0 * TOWARDS
        d = -TOWARDS
        things = solids()
        best, which = np.full(len(o), np.inf), np.full(len(o), -1)
        normal = np.zeros_like(o)
        for q, s in enumerate(things):
            t, n = _hit(s, o, d)
            closer = t < best
            best[closer], which[closer], normal[closer] = t[closer], q, n[closer]
        rgb, part = np.zeros_like(o), np.zeros(len(o), dtype=int)
        lens = np.zeros(len(o))
        half = SUN + TOWARDS
        half = half / np.linalg.norm(half)
        for q, s in enumerate(things):
            mine = np.flatnonzero(which == q)
            if not len(mine):
                continue
            p = o[mine] + best[mine, None] * d
            colour, n, strength, sharp = _surface(s, p, normal[mine])
            start = p + normal[mine] * 1e-3
            lit = np.ones(len(mine))
            for other in things:
                t, _ = _hit(other, start, SUN)
                lit[np.isfinite(t)] = 0.0
            sun = np.clip(n @ SUN, 0, 1) * lit
            sky = 0.20 + 0.10 * np.clip(n[:, 2], 0, 1)
            shine = strength * np.clip(n @ half, 0, 1) ** sharp * lit
            earth = np.clip(-n[:, 2] * 0.5 + 0.5, 0, 1)[:, None] * np.array([0.05, 0.09, 0.16])
            rgb[mine] = colour * ((1.15 * sun + sky)[:, None] + earth)
            rgb[mine] += shine[:, None] * (0.45 + 0.55 * colour)
            part[mine] = s.part
            if s.material == "lens":
                r = np.hypot(p[:, 1], p[:, 2])
                lens[mine] = np.where((n[:, 0] > 0.5) & (r < 0.30), 1 - (r / 0.30) ** 2 * 0.6, 0)
        hit = np.isfinite(best).astype(float)
        rgb = 1.0 - np.exp(-1.35 * rgb)  # soften the bright end
        rgb = np.clip(rgb, 0, 1) ** (1 / 1.45)

        def small(layer: Array) -> Array:
            out: Array = layer.reshape(h, m, w, m, -1).mean(axis=(1, 3))
            return out

        self.alpha = small(hit)
        self.rgb = 255.0 * small(rgb * hit[:, None]) / np.maximum(self.alpha, 1e-6)
        self.parts = {q: small((part == q) * hit) for q in range(1, 6)}
        self.lens = small(lens)

    def at(self, x: float, y: float, z: float) -> tuple[float, float]:
        """Pixel of a point of the model."""
        v = np.array([x, y, z])
        return (self.centre[0] + self.unit * float(v @ RIGHT),
                self.centre[1] - self.unit * float(v @ UP))  # fmt: skip
