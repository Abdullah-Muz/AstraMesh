"""The magnetic field of the Earth on 10 May 2024, every 5 min, for the short film.

The field is the dipole plus the storm model of Tsyganenko and Sitnov (2005, TS05), driven by what
was measured that day: the pressure and the magnetic field of the solar wind and SYM-H (NASA OMNI,
DS-06), and the six sums over the hours before (W1 to W6) that the model asks for. Nothing is
drawn into it. Field lines start at fixed magnetic latitudes and local times. Protons of 10 MeV are
followed one by one through the field of the minute they arrive in. Coordinates are GSM, in radii
of the Earth. Needs ``geopack`` (MIT) and ``numba``, which the
project does not depend on, and the OMNI file:

    uv run --group viz --with geopack --with numba python scripts/figures/make_storm_field.py
"""

from __future__ import annotations

import ast
import datetime as dt
import inspect
import math
import sys
from functools import cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numba
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_field as mf
import make_globe as mg
import space_sky as sky

OMNI = mg.ROOT / "data/raw/DS-06/omni_min202405.asc"
OUT = sky.FOLDER / "storm_field.npz"
DAY = dt.datetime(2024, 5, 10, tzinfo=dt.UTC)
FROM_H, TO_H, STEP_H = 14.0, 23.0, 1 / 12  # more than the film shows
MEAN_MIN = 15  # running mean of the measurements: the field takes minutes to follow
# Columns of the OMNI file (1-min): By and Bz in GSM, speed, density, pressure, SYM-H; and gaps
COLUMNS = {"by": (17, 9999.0), "bz": (18, 9999.0), "v": (21, 99999.0), "n": (25, 999.0),
           "p": (27, 99.0), "symh": (41, 99999.0)}  # fmt: skip
# Of the six sums in TS05 (Tsyganenko and Sitnov 2005, table 3): decay per hour, and the powers of
# density, speed and southward field
SUMS = ((0.383403, 0.394732, 0.846509, 0.916555), (0.648176, 0.550920, 0.180725, 0.898772),
        (0.0318752, 0.387365, 2.26596, 1.29123), (0.581168, 0.436819, 1.28211, 1.33199),
        (1.15070, 0.405553, 1.62290, 0.699074), (0.843004, 1.26131, 2.42297, 0.537116))  # fmt: skip
HOURS = (0, 2.5, 5, 7.5, 10, 12, 14, 16.5, 19, 21.5)
FEET = [(lat, h) for h in HOURS for lat in (56, 62, 66, 69, 72, 76, 81, -76, -81)]
POINTS, OPEN_LENGTH = 90, 30.0
BEAM, TRIES = 1700, 9000  # protons from the Sun; and back in time from the ground
Vector = np.ndarray[Any, Any]


def measured() -> dict[str, Vector]:
    """5-min means from 8 to 11 May; gaps are bridged. ``h``: hours since 10 May, 00:00 UTC."""
    rows = [line.split() for line in OMNI.read_text().splitlines()]
    a = np.array([[float(x) for x in r] for r in rows if 129 <= int(r[1]) <= 132])
    out = {"h": ((a[:, 1] - 131) * 24 + a[:, 2] + a[:, 3] / 60).reshape(-1, 5).mean(axis=1)}
    for name, (column, gap) in COLUMNS.items():
        v = np.where(a[:, column] >= gap, np.nan, a[:, column]).reshape(-1, 5)
        good = ~np.isnan(v)
        mean = np.where(good, v, 0).sum(axis=1) / np.maximum(good.sum(axis=1), 1)
        have = good.any(axis=1)
        out[name] = np.interp(out["h"], out["h"][have], mean[have])
        out[f"{name}_gap"] = ~have
    return out


def sums(m: dict[str, Vector]) -> Vector:
    """W1 to W6 at every 5 min: what the solar wind has put in, less what has decayed."""
    south = np.maximum(-m["bz"], 0)
    out = np.zeros((len(south), 6))
    for k, (decay, density, speed, field) in enumerate(SUMS):
        put = (m["n"] / 5) ** density * (m["v"] / 400) ** speed * (south / 5) ** field
        kept = math.exp(-decay / 12)
        total = 0.0
        for i, s in enumerate(put):
            total = total * kept + s
            out[i, k] = decay / 12 * total
    return out


@cache
def drivers() -> tuple[Vector, Vector]:
    """Hours, and for each the ten numbers that TS05 takes."""
    m = measured()
    every = np.column_stack([m["p"], m["symh"], m["by"], m["bz"], sums(m)])
    n = MEAN_MIN // 5
    mean = np.stack([np.convolve(c, np.ones(n) / n, "same") for c in every.T], axis=1)
    at = np.arange(FROM_H, TO_H + 1e-9, STEP_H)
    return at, np.stack([np.interp(at, m["h"], c) for c in mean.T], axis=1)


def compiled() -> Any:
    """TS05 of ``geopack`` as machine code, 60 times faster. Its functions share global numbers,
    which numba does not allow: here they travel in an array ``G`` instead."""
    from geopack import t04  # type: ignore[import-not-found,unused-ignore]

    tree = ast.parse(inspect.getsource(t04))
    functions = [f for f in tree.body if isinstance(f, ast.FunctionDef)]
    names = {f.name for f in functions}
    shared = sorted({n for f in functions for s in ast.walk(f)
                     if isinstance(s, ast.Global) for n in s.names})  # fmt: skip
    for f in functions:
        declared = {n for s in ast.walk(f) if isinstance(s, ast.Global) for n in s.names}
        own = {a.arg for a in f.args.args} | {
            n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        }
        known = declared | (set(shared) - own)

        class Share(ast.NodeTransformer):
            def visit_Global(self, node: ast.Global) -> ast.AST:
                return ast.Pass()

            def visit_Name(self, node: ast.Name, known: set[str] = known) -> ast.AST:
                if node.id not in known:
                    return node
                place = ast.Constant(shared.index(node.id))
                new = ast.Subscript(ast.Name("G", ast.Load()), place, node.ctx)
                if node.id == "m" and isinstance(node.ctx, ast.Load):  # it counts
                    return ast.Call(ast.Name("int", ast.Load()), [new], [])
                return new

            def visit_Call(self, node: ast.Call) -> ast.AST:
                self.generic_visit(node)
                if isinstance(node.func, ast.Name) and node.func.id in names:
                    node.args.append(ast.Name("G", ast.Load()))
                return node

        Share().visit(f)
        f.args.args.append(ast.arg("G"))
        f.decorator_list = [ast.parse("numba.njit").body[0].value]  # type: ignore[attr-defined]
    space: dict[str, Any] = {"numba": numba}
    exec(compile(ast.fix_missing_locations(tree), "t04", "exec"), space)
    return space["t04"]


@cache
def tools() -> tuple[Any, Any, Any]:
    """Compiled: the whole field at a place, a field line, and the path of a proton."""
    ts05 = compiled()
    bend = mf.BEND

    @numba.njit
    def field(par: Vector, tilt: float, p: Vector) -> Vector:
        r = math.sqrt(p[0] ** 2 + p[1] ** 2 + p[2] ** 2)
        mx, mz = math.sin(tilt), math.cos(tilt)
        along = 3 * (mx * p[0] + mz * p[2])
        k = mf.SURFACE_NT / r**5
        x, y, z = ts05(par, tilt, p[0], p[1], p[2], np.zeros(32))
        return np.array([k * (mx * r * r - along * p[0]) + x, -k * along * p[1] + y,
                         k * (mz * r * r - along * p[2]) + z])  # fmt: skip

    @numba.njit
    def line(par: Vector, tilt: float, p: Vector, side: float) -> Vector:
        path = np.empty((1500, 3))
        path[0] = p
        for n in range(1, 1500):
            h = 0.02 + 0.03 * math.sqrt((p**2).sum())
            k = field(par, tilt, p)
            k = field(par, tilt, p + side * h / 2 * k / math.sqrt((k**2).sum()))
            p = p + side * h * k / math.sqrt((k**2).sum())
            path[n] = p
            if (p**2).sum() < 1 or p[0] < -32 or p[1] ** 2 + p[2] ** 2 > 22**2 or p[0] > 20:
                return path[: n + 1]
        return path

    @numba.njit
    def follow(par: Vector, tilt: float, p: Vector, v: Vector, sign: float) -> Vector:
        path = np.empty((9000, 3))
        path[0] = p
        way = 0.0
        for n in range(1, 9000):
            b = field(par, tilt, p)
            h = min(0.15, 0.2 / (bend * math.sqrt((b**2).sum()) + 1e-12))
            t = sign * bend * b * h / 2
            w = v + np.cross(v, t)
            v = v + np.cross(w, 2 * t / (1 + (t * t).sum()))
            p = p + h * v
            path[n] = p
            way += h
            r = math.sqrt((p**2).sum())
            if r < 1.01 or r > mf.NEARBY or way > mf.LONGEST:
                return path[: n + 1]
        return path

    return field, line, follow


def moment(hour: float) -> tuple[Vector, float]:
    """The drivers at an hour and the tilt of the dipole towards the Sun."""
    at, every = drivers()
    frame, north = mf.axes(DAY + dt.timedelta(hours=hour))
    return np.array([np.interp(hour, at, c) for c in every.T]), math.asin(float(north @ frame[0]))


def foot(tilt: float, lat: float, local_time: float) -> Vector:
    a, b = math.radians(lat), math.pi * (local_time / 12 - 1)
    q = (math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a))
    c, s = math.cos(tilt), math.sin(tilt)
    return np.array([c * q[0] + s * q[2], q[1], c * q[2] - s * q[0]])


def spaced(path: Vector, points: int = 0, longest: float = math.inf) -> Vector:
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    end = min(float(way[-1]), longest)
    at = np.linspace(0, end, points or round(end / mf.STEP) + 1)
    return np.stack([np.interp(at, way, path[:, i]) for i in range(3)], 1)


def lines(hour: float) -> Vector:
    """All field lines at an hour. Those that do not come back end after the same length."""
    par, tilt = moment(hour)
    out = []
    for lat, local_time in FEET:
        path = tools()[1](par, tilt, foot(tilt, lat, local_time), -1.0 if lat > 0 else 1.0)
        back = np.linalg.norm(path[-1]) < 1.3
        out.append(spaced(path, POINTS, math.inf if back else OPEN_LENGTH))
    return np.array(out)


def protons(job: tuple[int, int]) -> list[tuple[float, int, Vector]]:
    """Of a share of all: the hour it arrives, 0 if the field turns it away or 1 if it gets to the
    ground, and its path."""
    part, parts = job
    rng = np.random.default_rng([3, part])
    out = []
    for _ in range(BEAM // parts):  # a beam from the Sun
        hour = float(rng.uniform(FROM_H, TO_H))
        par, tilt = moment(hour)
        v = np.array([-1.0, *rng.normal(0, 0.12, 2)])
        start = np.array([13.0, *rng.uniform(-10.9, 10.9, 2)])
        path = tools()[2](par, tilt, start, v / np.linalg.norm(v), 1.0)
        if np.linalg.norm(path[-1]) > mf.NEARBY:
            out.append((hour, 0, spaced(path)))
    for _ in range(TRIES // parts):  # those that reach the ground, back in time
        hour = float(rng.uniform(FROM_H, TO_H))
        par, tilt = moment(hour)
        p = foot(tilt, rng.uniform(45, 89) * rng.choice([-1, 1]), rng.uniform(0, 24)) * 1.02
        v = rng.normal(0, 1, 3)
        v = v / np.linalg.norm(v)
        path = tools()[2](par, tilt, p, v if v @ p > 0 else -v, -1.0)
        if np.linalg.norm(path[-1]) > mf.NEARBY and path[-1][0] > 6:
            out.append((hour, 1, spaced(path[::-1])))
    return out


def main() -> None:
    at, par = drivers()
    field, _, _ = tools()
    lines(FROM_H), field(par[0], 0.1, np.ones(3) * 3), protons((0, BEAM))  # compile once
    with Pool(12) as pool:
        shape = np.array(pool.map(lines, at.tolist(), 2))
        found = [p for some in pool.imap(protons, [(k, 96) for k in range(96)]) for p in some]
    found.sort(key=lambda p: p[0])
    np.savez_compressed(
        OUT, hours=at, drivers=par.astype(np.float32), lines=np.round(shape * 200).astype(np.int16),
        when=np.array([p[0] for p in found]), kind=np.array([p[1] for p in found]),
        ends=np.cumsum([len(p[2]) for p in found]),
        paths=np.round(np.concatenate([p[2] for p in found]) * 200).astype(np.int16))  # fmt: skip
    print(
        OUT,
        round(OUT.stat().st_size / 1e6, 1),
        "MB;",
        len(at),
        "moments;",
        [sum(p[1] == k for p in found) for k in (0, 1)],
        "protons turned away, getting in",
    )


if __name__ == "__main__":
    main()
