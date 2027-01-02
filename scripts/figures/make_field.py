"""Field lines and proton paths round the Earth for the film (``make_sun_intro.py``).

The field is the dipole plus the model of Tsyganenko (1989) for a calm to a stormy field (its
levels for Kp 2 to Kp 6 and more). Protons of 10 MeV are followed through it one by one; outside
a magnetopause of the shape of Shue et al. (1997) they fly straight. Coordinates are GSM, in radii
of the Earth. Needs ``geopack`` (MIT), which the project does not depend on:

    uv run --group viz --with geopack python scripts/figures/make_field.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from functools import partial
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_globe as mg
import make_storm_video as sv

from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis

OUT = mg.ROOT / "scripts/figures/magnetic_field.json"
LEVELS = (3, 4, 5, 6, 7)  # of the model: Kp 2, 3, 4, 5, 6 and more
SURFACE_NT = 29_800.0  # of the dipole at its equator
ENERGY_MEV, MASS_MEV = 10.0, 938.272
RIGIDITY_MV = math.sqrt(ENERGY_MEV**2 + 2 * ENERGY_MEV * MASS_MEV)
BEND = 299_792_458 * 1e-9 * 6.3712e6 / (RIGIDITY_MV * 1e6)  # per Earth radius and nT
NOSE, FLARE = {3: 10.8, 7: 7.5}, 0.58  # distance of the magnetopause towards the Sun
POINTS = 90  # of a field line
STEP, LONGEST, NEARBY = 0.25, 48.0, 17.0  # of a path, in radii: spacing, length, distance
NEAR = 2.0
Vector = np.ndarray[Any, Any]


def axes(when: dt.datetime | None = None) -> tuple[Vector, Vector]:
    """Rows: GSM x, y and z in the frame of the film, which does not turn with the Earth, at a
    time or at the start of the film. And the magnetic north."""
    epoch = dt.datetime.fromisoformat(json.loads(sv.TRACE.read_text())["epoch_utc"])
    when = when or epoch + dt.timedelta(seconds=sv.START_S)
    seconds = (when - epoch).total_seconds()
    x = mg.sun_direction(when, seconds)
    a = mg.EARTH_RATE_RAD_S * seconds
    turn = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    north = turn @ dipole_axis(decimal_year(epoch))
    y = np.cross(north, x)
    y = y / np.linalg.norm(y)
    return np.stack([x, y, np.cross(x, y)]), north


def field(level: int, tilt: float, p: Vector) -> Vector:
    from geopack import t89  # type: ignore[import-not-found,unused-ignore]

    m = np.array([math.sin(tilt), 0.0, math.cos(tilt)])
    r = math.sqrt(float(p @ p))
    dipole = SURFACE_NT / r**5 * (m * r * r - 3 * float(m @ p) * p)
    if r < NEAR:  # the rest is below a hundredth of the dipole
        return dipole  # type: ignore[no-any-return]
    return dipole + np.array(t89.t89(level, tilt, *(float(q) for q in p)))  # type: ignore[no-any-return]


def line(tilt: float, job: tuple[int, float, float]) -> list[list[float]]:
    """From the ground at a magnetic latitude and local time (0: midnight) until it is back or far
    away."""
    level, lat, hour = job
    a, b = math.radians(lat), math.pi * (hour / 12 - 1)
    q = np.array([math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a)])
    c, s = math.cos(tilt), math.sin(tilt)
    p = np.array([c * q[0] + s * q[2], q[1], c * q[2] - s * q[0]])
    path, side = [p], -1.0 if lat > 0 else 1.0
    while len(path) < 900:
        h = 0.03 + 0.03 * float(np.linalg.norm(p))
        k = field(level, tilt, p)
        k = field(level, tilt, p + side * h / 2 * k / np.linalg.norm(k))
        p = p + side * h * k / np.linalg.norm(k)
        path.append(p)
        if np.linalg.norm(p) < 1.0 or p[0] < -32 or np.linalg.norm(p[1:]) > 22:
            break
    return spaced(np.array(path), POINTS)


def spaced(path: Vector, points: int = 0) -> list[list[float]]:
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    at = np.linspace(0, way[-1], points or round(way[-1] / STEP) + 1)
    return np.stack([np.interp(at, way, path[:, i]) for i in range(3)], 1).round(2).tolist()  # type: ignore[no-any-return]


def follow(tilt: float, job: tuple[int, int, Vector, Vector]) -> Vector:
    """A proton (``sign`` 1), or its way back in time (-1), until it is out, on the ground or has
    come far enough: nothing is kept of those that bounce about for long."""
    level, sign, p, v = job
    path, way = [p], 0.0
    while way < LONGEST:
        r = float(np.linalg.norm(p))
        edge = NOSE[level] * (2 / (1 + p[0] / r)) ** FLARE if p[0] > -0.95 * r else 99.0
        if r > edge:
            h = 0.15
            p = p + h * v
        else:
            b = field(level, tilt, p)
            h = min(0.15, 0.2 / (BEND * float(np.linalg.norm(b))))
            t = sign * BEND * b * h / 2
            w = v + np.cross(v, t)
            v = v + np.cross(w, 2 * t / (1 + float(t @ t)))
            p = p + h * v
        path.append(p)
        way += h
        r = float(np.linalg.norm(p))
        if r < 1.01 or r > NEARBY:
            break
    return np.array(path)


def main() -> None:
    frame, north = axes()
    tilt = math.asin(float(north @ frame[0]))
    hours = (0, 2.5, 5, 7.5, 10, 12, 14, 16.5, 19, 21.5)
    feet = [(lat, h) for h in hours for lat in (56, 62, 66, 69, 72, 76, 81, -76, -81)]
    rng = np.random.default_rng(3)
    jobs: list[tuple[int, int, Vector, Vector]] = []
    for level in NOSE:
        for _ in range(330):  # a beam from the Sun
            p = np.array([13.0, *rng.uniform(-10.9, 10.9, 2)])
            v = np.array([-1.0, *rng.normal(0, 0.12, 2)])
            jobs.append((level, 1, p, v / np.linalg.norm(v)))
        for _ in range(1500):  # those that reach the ground, back in time
            lat = math.radians(rng.uniform(55, 89)) * rng.choice([-1, 1])
            lon = rng.uniform(0, 2 * math.pi)
            q = [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]
            c, s = math.cos(tilt), math.sin(tilt)
            p = np.array([c * q[0] + s * q[2], q[1], c * q[2] - s * q[0]])
            v = rng.normal(0, 1, 3)
            v = v / np.linalg.norm(v)
            jobs.append((level, -1, p * 1.02, v if v @ p > 0 else -v))
    with Pool(8) as pool:
        lines = pool.map(partial(line, tilt), [(k, *f) for k in LEVELS for f in feet], 4)
        paths = pool.map(partial(follow, tilt), jobs, 8)
    n = len(feet)
    tracks: dict[str, dict[str, list[Any]]] = {}
    for (level, sign, *_), path in zip(jobs, paths, strict=True):
        kind = tracks.setdefault(str(level), {"turned": [], "arrived": []})
        end = float(np.linalg.norm(path[-1]))
        if sign == 1 and end > NEARBY:
            kind["turned"].append(spaced(path))
        elif sign == -1 and end > NEARBY and path[-1][0] > 6:
            kind["arrived"].append(spaced(path[::-1]))
    for level, kind in tracks.items():
        print(level, {k: len(v) for k, v in kind.items()}, "tilt", round(math.degrees(tilt), 1))
    OUT.write_text(json.dumps({
        "about": "GSM, radii of the Earth; see make_field.py", "tilt_rad": round(tilt, 5),
        "levels": LEVELS, "feet": feet,
        "lines": {str(k): lines[i * n : (i + 1) * n] for i, k in enumerate(LEVELS)},
        "tracks": tracks}, separators=(",", ":")) + "\n")  # fmt: skip
    print(OUT, round(OUT.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
