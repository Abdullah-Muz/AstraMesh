"""Render the two storm protections as a console-style video, and a GIF of it (DL-218).

Reads ``docs/results/demo_trace_current.json`` (orbit, measured flux, access region) and
``docs/results/protection_trace.json`` (modes with both protections); no simulation is run. One
simulated spacecraft, sc00 with a limit of 100 pfu, flies through the same measured storm twice:
A with the baseline protection, B with per-pass protection.

Everything shown is recorded or computed from the recorded traces, except the particles. They are
illustrative: they follow dipole field lines into the access region, and their number grows with
the measured flux. Positions are interpolated between the frames of the trace (2 min); flux, access
region and instrument states change with those frames.

``--fetch`` downloads two NASA images of Earth and the IBM Plex fonts (SIL Open Font License) to
``data/raw/console`` and checks their SHA-256 hashes. Frames that exist are kept, so an interrupted
run goes on where it stopped.

    uv run python scripts/figures/make_console.py --fetch
    uv run python scripts/figures/make_console.py --still <dir>/sheet.png
    uv run --group viz python scripts/figures/make_console.py --frames <dir> --workers 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import subprocess
import sys
import urllib.request
from functools import cache
from itertools import pairwise
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_globe as mg
import make_protection_globe as mp
import satellite_model

from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis
from astramesh.forecast.replay import StormSeries

ASSETS = mg.ROOT / "data/raw/console"
MP4 = mg.ROOT / "docs/media/astramesh_console.mp4"
GIF = mg.ROOT / "docs/media/astramesh_console.gif"
SERIES = "configs/data/fold_mar23_2024_series.json"
SERIES_SHA256 = "0f63027f661df7e0c3ee3efb814c131b4d6f972dd963631183fc5f7c41a00acc"
MU_KM3_S2 = 398600.4418
PLEX = (
    "https://raw.githubusercontent.com/IBM/plex/63f350c122ddcf6d36be39d1a363bb623e45533a/packages"
)
SOURCES = {
    "day.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/"
        "bmng-topography-bathymetry/march/world.topo.bathy.200403.3x5400x2700.jpg",
        "1df1a3ff1067a5ccf99031280f77acc3fff4dab202b18b6b2c7f913a9a78a0a4"),
    "night.jpg": (
        "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1"
        "&REQUEST=GetMap&SRS=EPSG:4326&BBOX=-180,-90,180,90&WIDTH=4096&HEIGHT=2048"
        "&FORMAT=image/jpeg&STYLES=&LAYERS=VIIRS_Black_Marble&TIME=2016-01-01",
        "29588cbd1170ae1f3ee634e9acfd3bb77b0a3a5964d49dc272b3c300506941b2"),
    "Sans-Regular.ttf": (
        f"{PLEX}/plex-sans/fonts/complete/ttf/IBMPlexSans-Regular.ttf",
        "b47ebd72b5ce53b60f909033ff84d6fc12358cc147e2981f8c321ad3f36246b6"),
    "Sans-SemiBold.ttf": (
        f"{PLEX}/plex-sans/fonts/complete/ttf/IBMPlexSans-SemiBold.ttf",
        "c51119b25f4a296da2b66edf3201b9aa1735091ed7efc1fca0313346f3851a4d"),
    "Mono-Regular.ttf": (
        f"{PLEX}/plex-mono/fonts/complete/ttf/IBMPlexMono-Regular.ttf",
        "7c6fbddca4b700be918f5f6183d9bd4464fa427fe435f0b480d77fe2bb8c5a43"),
    "Mono-Medium.ttf": (
        f"{PLEX}/plex-mono/fonts/complete/ttf/IBMPlexMono-Medium.ttf",
        "98fbd727aae340b236955879dabed4d991aac9e8e90b3b2a67ce4a59221cc97c"),
}  # fmt: skip

START_S, STOP_S = 220860.0, 239460.0  # 23 Mar 2024, 13:31 - 18:41 UTC
FPS, SPEED = 30, 600.0  # simulated seconds per second of video
LEAD_S, HOLD_S = 1.0, 4.5  # still at the start and at the end
WIDTH, HEIGHT, Z = 1920, 1080, 2  # drawn Z times larger and reduced
GIF_SIZE, GIF_STEP, GIF_MS, GIF_HOLD_MS = (960, 540), 8, 110, 4500

Box = tuple[int, int, int, int]
Cell = tuple[str, mg.Colour]
BG: mg.Colour = (8, 11, 17)
PANEL: mg.Colour = (14, 19, 28)
EDGE: mg.Colour = (36, 48, 64)
GRID: mg.Colour = (28, 37, 50)
EMPTY: mg.Colour = (22, 29, 40)
TEXT: mg.Colour = (212, 220, 231)
MUTED: mg.Colour = (128, 143, 163)
WHITE: mg.Colour = (255, 255, 255)
ON: mg.Colour = (64, 178, 255)
OFF: mg.Colour = (255, 92, 76)
AMBER: mg.Colour = (255, 184, 72)
DANGER: mg.Colour = (226, 54, 60)
PARTICLE: mg.Colour = (255, 132, 104)

GLOBES: dict[str, tuple[Box, str, str]] = {
    "baseline": ((20, 76, 650, 684), "A", "Off for the whole storm"),
    "per_pass": ((662, 76, 1292, 684), "B", "Off only near the danger zone"),
}
SYSTEMS_BOX: Box = (1304, 76, 1900, 470)
READINGS: Box = (1304, 482, 1900, 766)
RULE: Box = (1304, 778, 1900, 1040)
TIMELINE: Box = (20, 696, 1292, 1040)
PLOT_X = (236, 1272)
FLUX_Y, LAT_Y = (724, 808), (826, 910)
STRIPS = ((922, 14), (942, 27), (974, 27))  # top and height
COLUMNS = (RULE[2] - 190, RULE[2] - 62)  # A and B in the tables

# What protection does to each system of a spacecraft in the simulation. It switches the payload
# and stops new tasks (supervisor.allows_payload, accepts_tasks); the rest runs in every mode.
BLOCKS = ("Science instrument", "Flight computer", "Navigation", "Power", "Radio")
# Where the number of each stands on the drawing, and the point it belongs to
BADGES = (((196, 158), (3.0, -0.36, -0.1)), ((150, 24), (1.32, 0.1, 0.69)),
          ((196, 38), (1.93, 0.24, 0.64)), ((262, 62), (1.3, 1.9, 0.0)),
          ((66, 22), (0.2, 0.0, 0.9)))  # fmt: skip
SPREAD_DEG = 4.0  # between neighbours along the orbit as drawn; 20 km is 0.17 deg
SWITCHED = "Science instrument"
GUARD_S = 120.0  # supervisor.per_pass default
DRAWING = (282, 178)
FLASH_S = 540.0  # a change is outlined for this long
HEAT = (((14, 19, 28), 0.0), ((72, 24, 84), 1.0), ((190, 44, 72), 2.0), ((255, 138, 48), 2.6),
        ((255, 226, 130), 3.1))  # colour at log10 of the flux in pfu  # fmt: skip
RADIUS, CENTRE_Y = 206, 378
# The camera looks down at the angle of an isometric view and moves slowly round the Earth,
# from the first to the last of these angles east of the orbit normal
NORTH_DEG = 35.264
EAST_DEG = (12.0, 55.0)
BEHIND = 95  # opacity of what is behind the Earth, of 255
PARTICLES = 420
REACH = 0.34  # height of the particles above the ground, in Earth radii

REGULAR, SEMI, MONO, MONO_MEDIUM = "Sans-Regular", "Sans-SemiBold", "Mono-Regular", "Mono-Medium"


def fetch(folder: Path = ASSETS) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (url, sha256) in SOURCES.items():
        path = folder / name
        if not path.exists():
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=120) as r:
                path.write_bytes(r.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
            raise SystemExit(f"{path}: not the pinned file from {url}")
        print("ok", name)


def heat(flux: float) -> mg.Colour:
    """Colour of a proton flux."""
    at = math.log10(max(flux, 1.0))
    r, g, b = (round(float(np.interp(at, [s for _, s in HEAT], [c[q] for c, _ in HEAT])))
               for q in range(3))  # fmt: skip
    return r, g, b


def shade(colour: mg.Colour, light: float) -> mg.Colour:
    r, g, b = (min(round(c * light), 255) for c in colour)
    return r, g, b


def frame_time(n: int) -> float:
    """Simulated time of video frame ``n``."""
    return float(np.clip(START_S + (n / FPS - LEAD_S) * SPEED, START_S, STOP_S))


def moving_frames() -> range:
    """The first still frame to the last one that differs from its predecessor."""
    lead = round(LEAD_S * FPS)
    return range(lead, lead + math.ceil((STOP_S - START_S) / SPEED * FPS) + 1)


def hours_minutes(seconds: float) -> str:
    m = round(seconds / 60)
    return f"{m // 60}:{m % 60:02d}"


def named(which: NDArray[np.bool_]) -> str:
    """The satellites of a mask in words, counted from 1."""
    if which.all():
        return "All four"
    n = [str(j + 1) for j in np.flatnonzero(which)]
    return f"Satellite {n[0]}" if len(n) == 1 else f"Satellites {', '.join(n[:-1])} and {n[-1]}"


def be(who: str) -> str:
    return "is" if who.startswith("Satellite ") else "are"


def together(share: float) -> mg.Colour:
    """Colour of a team: all on, some on or none on."""
    return ON if share >= 1.0 else AMBER if share > 0.0 else OFF


class States:
    """What the console says about each frame of the trace, as arrays [satellite, frame]."""

    def __init__(self, trace: dict[str, Any], modes: dict[str, Any]) -> None:
        fr, grid = trace["frames"], trace["invariant_grid"]
        self.t = np.asarray(fr["t_s"], dtype=float)
        self.flux = np.array([np.nan if f is None else f for f in fr["flux_pfu"]], dtype=float)
        self.cutoff = np.asarray(fr["cutoff_deg"], dtype=float)
        self.grid = np.asarray(grid["invariant_lat_deg"], dtype=float)
        self.step = (
            grid["lat_deg"][1] - grid["lat_deg"][0],
            grid["lon_deg"][1] - grid["lon_deg"][0],
        )
        lat = np.asarray(fr["lat_deg"], dtype=float)
        lon = np.asarray(fr["lon_deg"], dtype=float)
        self.lat = lat[mp.SPACECRAFT]
        self.magnetic = self.invariant(lat[mp.SPACECRAFT], lon[mp.SPACECRAFT])
        self.on = {arm: np.array([[m in mp.ON_MODES for m in row] for row in run["mode"]])
                   for arm, run in modes["arms"].items()}  # fmt: skip
        self.alarm = np.array([[m in ("PROTECTIVE", "RECOVERY") for m in row]
                               for row in modes["arms"]["baseline"]["mode"]])  # fmt: skip
        self.near = np.array([self.guarded(a, b) for a, b in zip(lat, lon, strict=True)])
        self.limits = np.asarray(trace["tolerance_pfu"], dtype=float)
        flux = np.nan_to_num(self.flux, nan=0.0)
        access = np.array(fr["in_access"])
        self.hazard = access & (flux >= self.limits[:, None])
        self.local = np.where(access[mp.SPACECRAFT], flux, 0.0)  # at satellite 1
        self.captions = self.events(dt.datetime.fromisoformat(trace["epoch_utc"]))

    def invariant(self, lat: mg.Array, lon: mg.Array) -> mg.Array:
        fi, fj = (lat + 90.0) / self.step[0], (lon + 180.0) / self.step[1]
        g = self.grid
        i = np.clip(fi.astype(int), 0, g.shape[0] - 2)
        j = np.clip(fj.astype(int), 0, g.shape[1] - 2)
        u, v = fi - i, fj - j
        out: mg.Array = ((1 - u) * ((1 - v) * g[i, j] + v * g[i, j + 1])
                         + u * ((1 - v) * g[i + 1, j] + v * g[i + 1, j + 1]))  # fmt: skip
        return out

    def guarded(self, lat: mg.Array, lon: mg.Array) -> NDArray[np.bool_]:
        """Within the margin of the danger zone, now or 2 min before or after."""
        la, lo = np.radians(lat), np.radians(lon) + mg.EARTH_RATE_RAD_S * self.t
        p = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=1)
        near = np.zeros(len(self.t), dtype=bool)
        for shift in np.arange(-GUARD_S, GUARD_S + 1.0, 10.0):  # the step of the simulation
            at = np.clip(self.t + shift, self.t[0], self.t[-1])
            i = np.clip(np.searchsorted(self.t, at) - 1, 0, len(self.t) - 2)
            u = ((at - self.t[i]) / (self.t[i + 1] - self.t[i]))[:, None]
            w = np.arccos(np.clip((p[i] * p[i + 1]).sum(axis=1), -1.0, 1.0))[:, None]
            q = (np.sin((1 - u) * w) * p[i] + np.sin(u * w) * p[i + 1]) / np.sin(w)
            turn = np.arctan2(q[:, 1], q[:, 0]) - mg.EARTH_RATE_RAD_S * at
            east = (np.degrees(turn) + 180.0) % 360.0 - 180.0
            north = np.degrees(np.arcsin(np.clip(q[:, 2], -1.0, 1.0)))
            near |= self.invariant(north, east) >= self.cutoff - mp.MARGIN_DEG
        return near

    def events(self, epoch: dt.datetime) -> list[tuple[float, str]]:
        """What happens, from the recorded states: (time, caption)."""
        out = [(START_S, "The same four satellites in the same storm, under two rules.")]
        first, last = self.index(START_S), self.index(STOP_S)
        for k in range(first + 1, last + 1):
            said = []
            for arm, (_, tag, _) in GLOBES.items():
                now, before = self.on[arm][:, k], self.on[arm][:, k - 1]
                went_off, came_on = before & ~now, now & ~before
                if came_on.any():
                    who = "All four" if now.all() else named(came_on)
                    said.append(f"{who} on team {tag} {be(who)} working again.")
                if went_off.any():
                    who = named(went_off) if now.any() or went_off.all() else "The rest"
                    why = ("for the storm alarm" if arm == "baseline" else
                           "near the danger zone")  # fmt: skip
                    verb = "switches" if who.startswith("Satellite ") else "switch"
                    said.append(f"{who} on team {tag} {verb} off {why}.")
            if said:
                when = epoch + dt.timedelta(seconds=float(self.t[k]))
                out.append((float(self.t[k]), f"{when:%H:%M}  {' '.join(said)}"))
        hours = []
        for on in (self.on[arm] for arm in GLOBES):
            if (on & self.hazard)[:, first:last].any():
                raise ValueError("a satellite was exposed with its instruments on")
            hours.append(hours_minutes(float(on[:, first:last].sum()) * mg.STEP_S))
        out.append((STOP_S, "No satellite was exposed while on. Instrument time: "
                    f"A {hours[0]} h, B {hours[1]} h."))  # fmt: skip
        return out

    def changed(self, arm: str, j: int, x: float) -> bool:
        """Whether the instruments of satellite ``j`` were switched in the last moments."""
        k, first = self.index(x), self.index(START_S)
        back = np.arange(max(self.index(x - FLASH_S), first), k)
        return bool((self.on[arm][j, back] != self.on[arm][j, k]).any())

    def caption(self, x: float) -> str:
        return [text for at, text in self.captions if at <= x][-1]

    def index(self, x: float) -> int:
        return max(int(np.searchsorted(self.t, x, side="right") - 1), 0)

    def at(self, values: mg.Array, x: float) -> float:
        return float(np.interp(x, self.t, values))


class Earth(mg.Globe):
    """The globe with NASA's images of the day and night side, in its own panel."""

    def __init__(self, trace: dict[str, Any], axes: tuple[mg.Array, mg.Array, mg.Array],
                 day: mg.Array, night: mg.Array) -> None:  # fmt: skip
        box = GLOBES["baseline"][0]
        w, h = (box[2] - box[0]) * Z, (box[3] - box[1]) * Z
        centre = (w / 2, (CENTRE_Y - box[1]) * Z)
        super().__init__(trace, axes, RADIUS * Z, centre, (h, w))
        self.painted: tuple[float, tuple[mg.Array, ...]] | None = None
        self.day, self.night = day, night
        flux = [1.0 if f is None else f for f in trace["frames"]["flux_pfu"]]
        self.level = np.log10(np.maximum(np.array(flux, dtype=float), 1.0))
        self.cutoff = trace["frames"]["cutoff_deg"]
        self.start = dt.datetime.fromisoformat(trace["epoch_utc"])
        lats = trace["invariant_grid"]["lat_deg"]
        self.d_lat = lats[1] - lats[0]
        self.across = ((np.nonzero(self.disc)[1] - self.cx) / self.radius)[:, None]
        self.upward = ((self.cy - np.nonzero(self.disc)[0]) / self.radius)[:, None]
        self.depth = np.sqrt(np.clip(1.0 - self.across**2 - self.upward**2, 0.0, 1.0))
        base = np.zeros((h, w, 3), dtype=float)
        base[:] = PANEL
        glow = np.where(self.rho > 1, np.exp(-(self.rho - 1) / 0.028), 0)[..., None] * 0.55
        self.base = base * (1 - glow) + np.array([84.0, 156.0, 255.0]) * glow

    def look(self, axes: tuple[mg.Array, mg.Array, mg.Array]) -> None:
        """Turn the camera."""
        self.right, self.up, self.towards = axes
        self.v = self.across * self.right + self.upward * self.up + self.depth * self.towards
        self.lat = np.degrees(np.arcsin(np.clip(self.v[:, 2], -1.0, 1.0)))
        self.lon0 = np.degrees(np.arctan2(self.v[:, 1], self.v[:, 0]))
        fi = (self.lat + 90.0) / self.d_lat
        self.i = np.clip(fi.astype(int), 0, self.g.shape[0] - 2)
        self.ui = fi - self.i

    def zone_edges(self, k: int, x: float) -> list[list[mg.Point]]:
        """The northern and southern edge of the access region, as points of the picture."""
        lats = np.linspace(-90.0, 90.0, self.g.shape[0])
        half = self.g.shape[0] // 2
        edges = []
        for rows in (np.arange(half, -1, -1), np.arange(half, self.g.shape[0])):
            points = []
            for j in range(self.g.shape[1]):
                rising = np.maximum.accumulate(self.g[rows, j])
                lat = math.radians(float(np.interp(self.cutoff[k], rising, lats[rows])))
                lon = math.radians(-180.0 + j * self.d_lon) + mg.EARTH_RATE_RAD_S * x
                points.append(self.project(np.array([math.cos(lat) * math.cos(lon),
                                                     math.cos(lat) * math.sin(lon),
                                                     math.sin(lat)])))  # fmt: skip
            edges.append(points)
        return edges

    def sample(self, im: mg.Array, lon: mg.Array) -> mg.Array:
        """Bilinear values of a latitude x longitude image at the pixels of the disc."""
        h, w = im.shape[:2]
        x = ((lon + 180) % 360) / 360 * w - 0.5
        y = np.clip((90 - self.lat) / 180 * h - 0.5, 0, h - 1.001)
        j, i = np.floor(x).astype(int), np.floor(y).astype(int)
        u, v = (x - j)[:, None], (y - i)[:, None]
        upper = (1 - u) * im[i, j % w] + u * im[i, (j + 1) % w]
        lower = (1 - u) * im[i + 1, j % w] + u * im[i + 1, (j + 1) % w]
        out: mg.Array = (1 - v) * upper + v * lower
        return out

    def ground(self, k: int, x: float) -> tuple[mg.Array, mg.Array, mg.Array, mg.Array]:
        """Colour of the disc without the margin line, and what the line needs."""
        lon = self.lon0 - math.degrees(mg.EARTH_RATE_RAD_S * x)
        sun = self.v @ mg.sun_direction(self.start + dt.timedelta(seconds=float(x)), x)
        d = np.clip((sun + 0.12) / 0.34, 0, 1)
        d = (d * d * (3 - 2 * d))[:, None]
        day, night = self.sample(self.day, lon), self.sample(self.night, lon)
        sea = np.clip((day[:, 2] - day[:, 0]) / 26, 0, 1)
        sea = sea * np.clip((95 - day.mean(axis=1)) / 50, 0, 1)  # lift the dark oceans
        lit = 255 * np.clip(day / 255 * 1.25, 0, 1) ** 0.82
        lit = lit + sea[:, None] * np.array([6.0, 30.0, 58.0])
        lit = lit * (0.34 + 0.66 * np.clip(sun, 0, 1)[:, None] ** 0.5)
        dark = day * 0.10 + np.array([4.0, 8.0, 18.0])
        dark = dark + np.clip(night - 28, 0, 255) * np.array([1.25, 1.1, 0.85])
        colour = lit * d + dark * (1 - d)
        meridian = np.abs((lon + 15.0) % 30.0 - 15.0) * np.cos(np.radians(self.lat))
        lines = np.minimum(meridian, np.abs((self.lat + 15.0) % 30.0 - 15.0))
        colour = colour + (np.exp(-((lines / 0.22) ** 2)) * 26.0)[:, None]
        beyond = self.invariant_lat(lon) - self.cutoff[k]
        strength = np.interp(self.level[k], [1, 2, 3], [0.18, 0.42, 0.62])
        a = np.clip(beyond / 1.2 + 0.5, 0, 1) * strength
        a = np.clip(a + np.exp(-(((beyond - 0.5) / 0.55) ** 2)) * 0.45, 0, 0.9)[:, None]
        colour = colour * (1 - a) + np.array(DANGER, dtype=float) * a
        return colour, beyond, lon, self.rim * (0.35 + 0.65 * d)

    def picture(self, k: int, x: float, margin: bool) -> mg.Array:
        """The Earth on its panel; both globes share all but the margin line."""
        if self.painted is None or self.painted[0] != x:
            self.painted = (x, self.ground(k, x))
        colour, beyond, lon, rim = self.painted[1]
        if margin:
            line = np.exp(-(((beyond + mp.MARGIN_DEG) / 0.33) ** 2))
            line = (line * (np.sin(np.radians(lon * 30)) > -0.2))[:, None] * 0.9
            colour = colour * (1 - line) + np.array(AMBER, dtype=float) * line
        pixels = self.base.copy()
        pixels[self.disc] = colour * (1 - rim) + np.array([96.0, 168.0, 255.0]) * rim
        return pixels


class Console:
    def __init__(self, trace: dict[str, Any], modes: dict[str, Any], assets: Path = ASSETS) -> None:
        self.trace, self.modes, self.assets = trace, modes, assets
        self.s = States(trace, modes)
        self.epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
        self.limit = float(trace["tolerance_pfu"][mp.SPACECRAFT])
        self.position = mg.track(trace)
        self.ratio = 1.0 + trace["altitude_km"] / mg.R_EARTH_KM
        axes = mg.view(self.position, EAST_DEG[0], NORTH_DEG)
        day, night = self.image("day.jpg"), self.image("night.jpg")
        self.earth = Earth(trace, axes, day, night)
        axis = dipole_axis(decimal_year(self.epoch))
        e1 = np.cross(axis, [0.0, 0.0, 1.0])
        e1 = e1 / np.linalg.norm(e1)
        self.dipole = (axis, e1, np.cross(axis, e1))
        rng = np.random.default_rng(7)
        self.particle = (rng.uniform(0, 2 * math.pi, PARTICLES), rng.uniform(0, 1, PARTICLES),
                         rng.uniform(0, 1, PARTICLES), rng.choice([-1, 1], PARTICLES))  # fmt: skip
        series = StormSeries.load(SERIES, SERIES_SHA256)
        epoch_ns = int(self.epoch.timestamp()) * 10**9
        self.sym_h = [series.sym_h_truth(epoch_ns + int(q * 1e9)) for q in self.s.t]
        n = np.cross(self.position(START_S), self.position(START_S + 720.0))
        self.normal = n / np.linalg.norm(n)
        self.inclination = math.degrees(math.acos(float(n[2] / np.linalg.norm(n))))
        self.speed = math.sqrt(MU_KM3_S2 / (mg.R_EARTH_KM + trace["altitude_km"]))
        self.model: satellite_model.Picture | None = None
        self.fonts: dict[tuple[float, str], ImageFont.FreeTypeFont] = {}

    def image(self, name: str, width: int = 3600) -> mg.Array:
        im = Image.open(self.assets / name).convert("RGB")
        small = im.resize((width, width // 2), Image.Resampling.LANCZOS)
        out: mg.Array = np.asarray(small, dtype=float)
        return out

    def font(self, size: float, face: str) -> ImageFont.FreeTypeFont:
        if (size, face) not in self.fonts:
            path = str(self.assets / f"{face}.ttf")
            self.fonts[size, face] = ImageFont.truetype(path, round(size * Z))
        return self.fonts[size, face]

    def text(self, d: ImageDraw.ImageDraw, at: tuple[float, float], text: str, size: float,
             colour: mg.Colour = TEXT, face: str = REGULAR,
             anchor: str = "la") -> None:  # fmt: skip
        d.text((at[0] * Z, at[1] * Z), text, font=self.font(size, face), fill=colour, anchor=anchor)

    def panel(self, d: ImageDraw.ImageDraw, box: Box, title: str) -> None:
        d.rectangle([v * Z for v in box], fill=PANEL, outline=EDGE, width=Z)
        self.text(d, (box[0] + 16, box[1] + 13), title, 15, MUTED, SEMI)

    def particles(self, e: Earth, x: float, k: int) -> Image.Image:
        """Illustrative streaks along dipole field lines into the region that protons reach."""
        n = int(PARTICLES * np.interp(e.level[k], [1, 2, 3], [0.06, 0.4, 1.0]))
        layer = Image.new("RGB", (e.rho.shape[1], e.rho.shape[0]))
        d = ImageDraw.Draw(layer)
        turn = mg.EARTH_RATE_RAD_S * x
        c, s = math.cos(turn), math.sin(turn)
        rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        axis, e1, e2 = self.dipole
        cutoff = self.s.cutoff[k]
        for azimuth, place, phase, side in zip(*(p[:n] for p in self.particle), strict=True):
            foot = math.radians(cutoff + (88.0 - cutoff) * place**0.8)
            r = 1.0 + REACH * (1.0 - (phase + (x - START_S) / 1100.0) % 1.0)
            ends = []
            for radius in (r, r + 0.035):
                lam = math.acos(min(math.sqrt(radius) * math.cos(foot), 1.0))
                across = math.cos(azimuth) * e1 + math.sin(azimuth) * e2
                v = math.cos(lam) * across + side * math.sin(lam) * axis
                ends.append(e.project(radius * (rot @ v)))
            if all(e.visible(p) for p in ends):
                a = min((1.0 + REACH - r) / 0.16, 1.0) * 0.9
                fade = tuple(round(a * q) for q in PARTICLE)
                d.line([ends[0][:2], ends[1][:2]], fill=fade, width=Z)
        return layer

    def globe(self, arm: str, x: float, k: int) -> Image.Image:
        e, on = self.earth, self.s.on[arm]
        share = on.mean(axis=0)
        u = (x - START_S) / (STOP_S - START_S)
        e.look(mg.view(self.position, EAST_DEG[0] + (EAST_DEG[1] - EAST_DEG[0]) * u, NORTH_DEG))
        pixels = e.picture(k, x, arm == "per_pass")
        im = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
        near = Image.new("RGBA", im.size)
        front = ImageDraw.Draw(near)
        hidden = Image.new("RGBA", im.size)
        back = ImageDraw.Draw(hidden)

        def line(p0: mg.Point, p1: mg.Point, colour: mg.Colour, width: float, alpha: float,
                 dash: bool) -> None:  # fmt: skip
            ends = [p0[:2], p1[:2]]
            if e.visible(p0) and e.visible(p1):
                front.line(ends, fill=(*colour, round(255 * alpha)), width=round(width * Z))
            elif dash:
                back.line(ends, fill=(*colour, round(BEHIND * alpha)), width=round(width * Z))

        for shore in e.zone_edges(k, x):
            for q, (p0, p1) in enumerate(pairwise(shore)):
                if not (e.visible(p0) and e.visible(p1)):
                    line(p0, p1, DANGER, 2.0, 1.0, q % 3 != 0)
        ahead = [e.project(self.position(x + u) * self.ratio) for u in np.arange(0, 1500, 30.0)]
        for q in range(0, len(ahead) - 1, 2):
            line(ahead[q], ahead[q + 1], (214, 222, 234), 1.4, 0.55, True)
        past = np.arange(5000.0, -1.0, -25.0)
        track = [e.project(self.position(x - u) * self.ratio) for u in past]
        for q, (p0, p1) in enumerate(pairwise(track)):
            w = 0.12 + 0.88 * (q / len(track)) ** 0.9
            hue = together(share[self.s.index(x - past[q + 1])])
            line(p0, p1, hue, 3.4, w, q % 4 < 2)
        im = Image.alpha_composite(im.convert("RGBA"), hidden)
        im = Image.alpha_composite(im, near).convert("RGB")
        crafts = []
        for j in reversed(range(len(on))):  # the last one first
            away = math.radians(((len(on) - 1) / 2 - j) * SPREAD_DEG)
            at, nose = (e.project(self.along(x, away + step) * self.ratio) for step in (0.0, 0.04))
            crafts.append((at, nose, ON if on[j, k] else OFF, 1.0 if e.visible(at) else 0.45))
        halo = Image.new("RGB", im.size)
        glow = ImageDraw.Draw(halo)
        r = 11 * Z
        for p, _, hue, dim in crafts:
            colour = tuple(round(0.7 * dim * a) for a in hue)
            glow.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=colour)
        streaks = self.particles(e, x, k)
        light = np.asarray(halo.filter(ImageFilter.GaussianBlur(8 * Z)), dtype=float)
        light = light + np.asarray(streaks, dtype=float)
        soft = np.asarray(streaks.filter(ImageFilter.GaussianBlur(2 * Z)), dtype=float)
        light = np.clip(light + 0.8 * soft, 0, 255)
        lit = 255 - (255 - np.asarray(im, dtype=float)) * (255 - light) / 255
        im = Image.fromarray(lit.astype(np.uint8))
        for p, nose, hue, dim in crafts:
            craft = im.copy()
            mg.spacecraft(ImageDraw.Draw(craft), p, nose, hue, round(1.0 * Z))
            im = Image.blend(im, craft, dim)
        return im

    def along(self, x: float, angle: float) -> mg.Array:
        """The position of satellite 1 at ``x``, turned forward along the orbit."""
        p = self.position(x)
        across = np.cross(self.normal, p)
        out: mg.Array = math.cos(angle) * p + math.sin(angle) * across
        return out

    def globes(self, im: Image.Image, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        first = self.s.index(START_S)
        for arm, (box, tag, name) in GLOBES.items():
            im.paste(self.globe(arm, x, k), (box[0] * Z, box[1] * Z))
            d.rectangle([v * Z for v in box], outline=EDGE, width=Z)
            on = self.s.on[arm]
            working = int(on[:, k].sum())
            hue = together(working / len(on))
            self.text(d, (box[0] + 16, box[1] + 11), tag, 24, WHITE, SEMI)
            self.text(d, (box[0] + 42, box[1] + 15), name, 20)
            chip = [(box[2] - 212) * Z, (box[1] + 12) * Z, (box[2] - 16) * Z, (box[1] + 46) * Z]
            back = tuple(round(0.2 * a + 0.8 * b) for a, b in zip(hue, PANEL, strict=True))
            d.rectangle(chip, fill=back, outline=hue, width=Z)
            self.text(
                d,
                (box[2] - 114, box[1] + 29),
                f"{working} OF {len(on)} WORKING",
                16,
                hue,
                SEMI,
                "mm",
            )
            self.text(d, (box[0] + 16, box[3] - 56), "Team's instrument time", 15, MUTED)
            used = hours_minutes(float(on[:, first:k].sum()) * mg.STEP_S)
            self.text(d, (box[0] + 16, box[3] - 38), used, 26, ON, MONO_MEDIUM)
            passed = f"of {hours_minutes(len(on) * (x - START_S))} h"
            self.text(d, (box[0] + 20 + 15.6 * len(used), box[3] - 31), passed, 18, MUTED, MONO)
            limits = self.trace["tolerance_pfu"]
            left = box[2] - 16 - 48 * len(limits) + 6
            self.text(d, (box[2] - 16, box[3] - 58), "Satellites 1 to 4, by limit", 15, MUTED,
                      anchor="ra")  # fmt: skip
            for j, limit in enumerate(limits):
                hue = ON if on[j, k] else OFF
                x0, y0 = left + 48 * j, box[3] - 36
                back = tuple(round(0.2 * a + 0.8 * b) for a, b in zip(hue, PANEL, strict=True))
                d.rectangle([x0 * Z, y0 * Z, (x0 + 42) * Z, (y0 + 24) * Z], fill=back, outline=hue,
                            width=Z)  # fmt: skip
                self.text(d, (x0 + 21, y0 + 12), f"{limit:g}", 14, hue, MONO_MEDIUM, "mm")

    def satellite(self, on: bool, flux: float, flash: bool) -> Image.Image:
        """Satellite 1 with its instrument on or off and a glow for the protons that arrive."""
        if self.model is None:
            w, h = DRAWING
            self.model = satellite_model.Picture((w * Z, h * Z), 54.0 * Z, (100.0 * Z, 74.0 * Z))
        m = self.model
        part = m.parts[satellite_model.INSTRUMENT]
        rgb = m.rgb
        if on:
            rgb = rgb + m.lens * np.array([30.0, 150.0, 235.0])
        else:
            grey = rgb.mean(axis=2, keepdims=True) * 0.42
            rgb = rgb * (1 - part) + (grey + np.array([74.0, 8.0, 8.0])) * part
        base = np.zeros_like(rgb)
        base[:] = PANEL
        if flux > 1.0:
            hot = np.array(heat(flux), dtype=float)
            shape = Image.fromarray((255 * m.alpha[..., 0]).astype(np.uint8))
            glow = np.asarray(shape.filter(ImageFilter.GaussianBlur(13 * Z)), dtype=float) / 255
            base = 255 - (255 - base) * (255 - np.clip(1.5 * glow[..., None], 0, 1) * hot) / 255
            rgb = 255 - (255 - np.clip(rgb, 0, 255)) * (255 - 0.16 * hot) / 255
        out = base * (1 - m.alpha) + rgb * m.alpha
        mask = Image.fromarray((255 * part[..., 0]).astype(np.uint8))
        edge = np.asarray(mask.filter(ImageFilter.MaxFilter(2 * Z + 1)), dtype=float)
        edge = (edge - np.asarray(mask, dtype=float))[..., None] / 255
        out = out * (1 - edge) + np.array(WHITE if flash else ON if on else OFF) * edge
        im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for q, ((x, y), point) in enumerate(BADGES):
            hue = ON if on or BLOCKS[q] != SWITCHED else OFF
            d.line([(x * Z, y * Z), m.at(*point)], fill=TEXT, width=Z)
            box = [(x - 9) * Z, (y - 9) * Z, (x + 9) * Z, (y + 9) * Z]
            d.ellipse(box, fill=shade(hue, 0.55), outline=hue, width=Z)
            d.text((x * Z, y * Z), str(q + 1), font=self.font(13, SEMI), fill=WHITE, anchor="mm")
        return im

    def systems(self, im: Image.Image, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s, box = self.s, SYSTEMS_BOX
        self.panel(d, box, "SATELLITE SYSTEMS")
        flux = float(s.local[k])
        for q, (arm, (_, tag, _)) in enumerate(GLOBES.items()):
            left = box[0] + 16 + q * DRAWING[0]
            sc = mp.SPACECRAFT
            drawing = self.satellite(bool(s.on[arm][sc, k]), flux, s.changed(arm, sc, x))
            im.paste(drawing, (left * Z, (box[1] + 32) * Z))
            self.text(d, (left + 2, box[1] + 40), f"{tag}{sc + 1}", 22, WHITE, SEMI)
        y = box[1] + 212
        self.text(d, (box[0] + 16, y), "Storm protons reaching the satellites", 16, MUTED)
        words = f"{flux:,.0f} pfu" if flux > 0 else "none"
        hue = shade(heat(flux), 1.15) if flux > 0 else TEXT
        self.text(d, (box[2] - 16, y - 2), words, 19, hue, MONO_MEDIUM, "ra")
        rows = [*(f"{q + 1}  {name}" for q, name in enumerate(BLOCKS)), "    Takes new tasks"]
        columns = [(arm, tag, j, box[0] + 212 + q * 194 + j * 44)
                   for q, (arm, (_, tag, _)) in enumerate(GLOBES.items())
                   for j in range(len(s.limits))]  # fmt: skip
        for _, tag, j, left in columns:
            self.text(d, (left + 20, box[1] + 246), f"{tag}{j + 1}", 14, TEXT, SEMI, "mm")
        for q, row in enumerate(rows):
            y = box[1] + 257 + q * 22
            switched = q in (0, len(rows) - 1)
            self.text(d, (box[0] + 16, y + 9), row, 16, TEXT if switched else MUTED,
                      SEMI if switched else REGULAR, "lm")  # fmt: skip
            for arm, _, j, left in columns:
                on = bool(s.on[arm][j, k]) or not switched
                hue = ON if on else OFF
                level = 0.46 if switched else 0.15
                fill = tuple(round(level * a + (1 - level) * b)
                             for a, b in zip(hue, PANEL, strict=True))  # fmt: skip
                flash = switched and s.changed(arm, j, x)
                cell = [left * Z, y * Z, (left + 40) * Z, (y + 19) * Z]
                d.rectangle(cell, fill=fill, outline=WHITE if flash else None, width=2 * Z)
                word = ("YES" if on else "NO") if q == len(rows) - 1 else ("ON" if on else "OFF")
                self.text(d, (left + 20, y + 9.5), word, 12, WHITE if switched else MUTED, SEMI,
                          "mm")  # fmt: skip

    def readings(self, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s, box = self.s, READINGS
        self.panel(d, box, "ORBIT OF SATELLITE 1")
        self.text(
            d, (box[2] - 16, box[1] + 13), "the others follow, 20 km apart", 14, MUTED, anchor="ra"
        )
        lat, p = s.at(s.lat, x), self.position(x)
        turn = math.degrees(math.atan2(p[1], p[0]) - mg.EARTH_RATE_RAD_S * x)
        lon = (turn + 180.0) % 360.0 - 180.0
        flux, sym_h = s.flux[k], self.sym_h[k]
        peak = float(np.nanmax(s.flux[: k + 1]))
        north, east = "N" if lat >= 0 else "S", "E" if lon >= 0 else "W"
        over = int((flux >= s.limits).sum())
        hue = OFF if over else TEXT
        cells: list[tuple[str, str, mg.Colour]] = [
            ("Latitude", f"{abs(lat):.1f}°{north}", TEXT),
            ("Longitude", f"{abs(lon):.1f}°{east}", TEXT),
            ("Magnetic latitude", f"{s.at(s.magnetic, x):.1f}°", TEXT),
            ("Mean altitude", f"{self.trace['altitude_km']:.0f} km", TEXT),
            ("Speed", f"{self.speed:.1f} km/s", TEXT),
            ("Inclination", f"{self.inclination:.1f}°", TEXT),
            ("Protons over 10 MeV", "no data" if np.isnan(flux) else f"{flux:,.0f} pfu", hue),
            ("Satellites' limits", f"{s.limits.min():g} to {s.limits.max():g}", TEXT),
            ("Over their limit", f"{over} of {len(s.limits)}", hue),
            ("Peak so far", f"{peak:,.0f} pfu", TEXT),
            ("Magnetic index SYM-H", "no data" if sym_h is None else f"{sym_h:.0f} nT", TEXT),
            ("Danger zone above", f"{s.cutoff[k]:.1f}°", TEXT),
        ]
        for q, (label, value, colour) in enumerate(cells):
            row, column = divmod(q, 3)
            at = (box[0] + 16 + column * 194, box[1] + 40 + row * 52 + 33 * (row >= 2))
            self.text(d, at, label, 14, MUTED)
            self.text(d, (at[0], at[1] + 18), value, 21, colour, MONO_MEDIUM)
        y = box[1] + 145
        d.line([(box[0] + 16) * Z, y * Z, (box[2] - 16) * Z, y * Z], fill=EDGE, width=Z)
        self.text(d, (box[0] + 16, y + 9), "STORM, AS MEASURED", 15, MUTED, SEMI)

    def rule(self, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s, box = self.s, RULE
        self.panel(d, box, "SHUTDOWN RULE AND RESULT")
        columns = COLUMNS
        for at, tag in zip(columns, "AB", strict=True):
            self.text(d, (at, box[1] + 12), tag, 20, WHITE, SEMI, "ma")

        first = s.index(START_S)
        done = x >= STOP_S

        def exposed(arm: str) -> Cell:
            minutes = float((s.on[arm] & s.hazard)[:, first:k].sum()) * mg.STEP_S
            return (f"{hours_minutes(minutes)} h", TEXT)

        def kept(arm: str) -> Cell:
            share = self.modes["arms"][arm]["utility"] / self.modes["quiet_utility"]
            return (f"{share:.0%}", WHITE) if done else ("at the end", MUTED)

        alarms, total = int(s.alarm[:, k].sum()), len(s.limits)
        alarm: Cell = (f"{alarms} of {total}", AMBER if alarms else TEXT)
        close: Cell = ("YES", AMBER) if s.near[:, k].any() else ("NO", TEXT)
        rows: list[tuple[str, Cell, Cell]] = [
            ("Satellites with a storm alarm", alarm, alarm),
            ("Near the danger zone", ("not used", MUTED), close),
            ("Exposed over limit while on", exposed("baseline"), exposed("per_pass")),
            ("Team's science kept, 8 days", kept("baseline"), kept("per_pass")),
        ]
        for q, (label, a, b) in enumerate(rows):
            y = box[1] + 54 + q * 37
            line = [(box[0] + 16) * Z, (y - 7) * Z, (box[2] - 16) * Z, (y - 7) * Z]
            d.line(line, fill=EDGE if q in (0, 2) else GRID, width=Z)
            self.text(d, (box[0] + 16, y), label, 18, TEXT)
            for at, (word, colour) in zip(columns, (a, b), strict=True):
                size, face = (16, REGULAR) if colour == MUTED else (19, SEMI)
                self.text(d, (at, y), word, size, colour, face, "ma")
        for dy, words in (
            (207, "A: a satellite is off for as long as its alarm is on."),
            (
                230,
                f"B: only if it is also within {mp.MARGIN_DEG:g}° or 2 min of the danger zone.",
            ),
        ):
            self.text(d, (box[0] + 16, box[1] + dy), words, 15, MUTED)

    def timeline(self, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s = self.s
        self.panel(d, TIMELINE, "TIMELINE")
        x0, x1 = PLOT_X

        def tx(at: float) -> float:
            return (x0 + (x1 - x0) * (at - START_S) / (STOP_S - START_S)) * Z

        def flux_y(f: float) -> float:
            u = (math.log10(min(max(f, 10.0), 2000.0)) - 1) / (math.log10(2000.0) - 1)
            return (FLUX_Y[1] - (FLUX_Y[1] - FLUX_Y[0]) * u) * Z

        def lat_y(v: float) -> float:
            return (LAT_Y[1] - (LAT_Y[1] - LAT_Y[0]) * v / 90) * Z

        past_hour = self.epoch.minute * 60 + self.epoch.second
        first = math.ceil((START_S + past_hour) / 3600) * 3600 - past_hour
        for at in range(first, int(STOP_S), 3600):
            when = self.epoch + dt.timedelta(seconds=at)
            d.line([tx(at), FLUX_Y[0] * Z, tx(at), 1002 * Z], fill=GRID, width=Z)
            self.text(d, (tx(at) / Z, 1008), f"{when:%H:%M}", 15, MUTED, MONO, "ma")
        for f in (10, 100, 1000):
            d.line([x0 * Z, flux_y(f), x1 * Z, flux_y(f)], fill=GRID, width=Z)
            self.text(d, (x0 - 8, flux_y(f) / Z), f"{f:,}", 14, MUTED, MONO, "rm")
        past = np.arange(s.index(START_S), k + 1)
        t = [*s.t[past], x]
        curve = [(tx(at), flux_y(f)) for at, f in zip(t, [*s.flux[past], s.flux[k]], strict=True)
                 if not np.isnan(f)]  # fmt: skip
        if len(curve) > 1:
            base = FLUX_Y[1] * Z
            d.polygon([(curve[0][0], base), *curve, (curve[-1][0], base)], fill=(56, 26, 32))
        for limit in np.unique(s.limits):
            y = flux_y(float(limit))
            for q in range(x0, x1, 10):
                d.line([q * Z, y, (q + 5) * Z, y], fill=shade(AMBER, 0.8), width=round(1.2 * Z))
        if len(curve) > 1:
            d.line(curve, fill=WHITE, width=round(2.2 * Z), joint="curve")
        top = [(tx(at), lat_y(90)) for at in reversed(t)]
        for below, fill in ((mp.MARGIN_DEG, (112, 82, 34)), (0.0, (88, 28, 34))):
            edge = [*s.cutoff[past], s.cutoff[k]]
            low = [(tx(at), lat_y(c - below)) for at, c in zip(t, edge, strict=True)]
            d.polygon([*low, *top], fill=fill)
        for v in (0, 45, 90):
            d.line([x0 * Z, lat_y(v), x1 * Z, lat_y(v)], fill=GRID, width=Z)
            self.text(d, (x0 - 8, lat_y(v) / Z), f"{v}°", 14, MUTED, MONO, "rm")
        values = [*s.magnetic[past], s.at(s.magnetic, x)]
        path = [(tx(at), lat_y(v)) for at, v in zip(t, values, strict=True)]
        d.line(path, fill=WHITE, width=round(2.2 * Z), joint="curve")
        for y, label, notes in (
            (FLUX_Y[0] + 20, "Proton flux", ["pfu, dashed: the limits"]),
            (LAT_Y[0] + 8, "Magnetic latitude",
             ["red: danger zone", f"amber: {mp.MARGIN_DEG:g}° margin"]),
        ):  # fmt: skip
            self.text(d, (36, y), label, 17, TEXT, SEMI)
            for q, note in enumerate(notes):
                self.text(d, (36, y + 24 + 16 * q), note, 13, MUTED)
        lanes = [("Radiation at satellite", [[heat(f) for f in s.local]])]
        for arm, (_, tag, _) in GLOBES.items():
            lanes.append((f"{tag}  Satellites 1 to 4",
                          [[ON if on else OFF for on in row] for row in s.on[arm]]))  # fmt: skip
        for (y, tall), (label, lines) in zip(STRIPS, lanes, strict=True):
            self.text(d, (36, y + tall / 2), label, 17, TEXT, SEMI, "lm")
            each = (tall + 1) / len(lines)
            for j, colours in enumerate(lines):
                top_y, low_y = (y + j * each) * Z, (y + (j + 1) * each - 1) * Z
                d.rectangle([x0 * Z, top_y, x1 * Z, low_y], fill=EMPTY)
                for q in past:
                    until = tx(min(s.t[q] + mg.STEP_S, x))
                    d.rectangle([tx(max(s.t[q], START_S)), top_y, until, low_y], fill=colours[q])
        d.line([tx(x), FLUX_Y[0] * Z, tx(x), 1003 * Z], fill=WHITE, width=round(1.4 * Z))

    def draw(self, x: float) -> Image.Image:
        """The console at one simulated time."""
        k = self.s.index(x)
        im = Image.new("RGB", (WIDTH * Z, HEIGHT * Z), BG)
        d = ImageDraw.Draw(im)
        when = self.epoch + dt.timedelta(seconds=float(x))
        clock = f"{when:%d %b %Y}  {when:%H:%M} UTC".upper()
        self.text(d, (20, 18), "ASTRAMESH", 28, WHITE, SEMI)
        d.line([204 * Z, 24 * Z, 204 * Z, 52 * Z], fill=EDGE, width=Z)
        self.text(d, (222, 24), self.s.caption(x), 22, TEXT)
        self.text(d, (1530, 27), "REPLAY", 16, AMBER, SEMI, "ra")
        self.text(d, (1900, 18), clock, 26, WHITE, MONO_MEDIUM, "ra")
        self.globes(im, d, x, k)
        self.systems(im, d, x, k)
        self.readings(d, x, k)
        self.rule(d, x, k)
        self.timeline(d, x, k)
        note = (
            "Simulated satellites, 20 km apart, drawn 24 times wider. Measured storm: GOES-18 "
            "protons, OMNI magnetic data. Assumes instruments restart at once. Particles and "
            "satellite drawings are illustrative. Earth images: NASA."
        )
        self.text(d, (20, 1052), note, 15, MUTED)
        self.text(d, (1900, 1052), "github.com/Abdullah-Muz/AstraMesh", 15, MUTED, anchor="ra")
        return im.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


@cache
def console() -> Console:
    return Console(mg.load(), json.loads(mp.MODES.read_text()))


def frame_path(folder: Path, n: int) -> Path:
    return folder / f"{n:04d}.png"


def render(job: tuple[Path, int]) -> int:
    path = frame_path(*job)
    if not path.exists():
        part = path.with_suffix(".part")
        console().draw(frame_time(job[1])).save(part, "PNG", compress_level=2)
        part.rename(path)
    return job[1]


def write_mp4(folder: Path, out: Path) -> None:
    import imageio_ffmpeg

    still = (f"tpad=start_duration={LEAD_S}:start_mode=clone"
             f":stop_duration={HOLD_S}:stop_mode=clone,format=yuv420p")  # fmt: skip
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-framerate", str(FPS),
         "-start_number", str(moving_frames().start), "-i", str(folder / "%04d.png"),
         "-vf", still, "-c:v", "libx264", "-preset", "slow", "-crf", "20",
         "-movflags", "+faststart", str(out)],
        check=True,
    )  # fmt: skip


def gif_frames() -> list[int]:
    frames = moving_frames()
    return [*range(frames.start, frames.stop - 1, GIF_STEP), frames.stop - 1]


def write_gif(folder: Path, out: Path) -> int:
    """A smaller, faster loop of the same frames for the README."""

    def draw(n: float) -> Image.Image:
        with Image.open(frame_path(folder, int(n))) as im:
            return im.convert("RGB").resize(GIF_SIZE, Image.Resampling.LANCZOS)

    return mg.write_gif(draw, np.asarray(gif_frames(), dtype=float), out, GIF_HOLD_MS, GIF_MS)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true", help="download the images and fonts")
    ap.add_argument("--still", type=Path, default=None, help="write four sample frames instead")
    ap.add_argument("--frames", type=Path, default=None, help="folder for the single frames")
    ap.add_argument("--workers", type=int, default=1, help="about 0.8 GB of memory each")
    ap.add_argument("--mp4", type=Path, default=MP4)
    ap.add_argument("--gif", type=Path, default=GIF)
    args = ap.parse_args()
    if args.fetch:
        fetch()
    if args.still is not None:
        half = (WIDTH // 2, HEIGHT // 2)
        sheet = Image.new("RGB", (WIDTH, HEIGHT))
        for q, u in enumerate((0.05, 0.3, 0.62, 1.0)):
            im = console().draw(START_S + u * (STOP_S - START_S))
            at = ((q % 2) * half[0], (q // 2) * half[1])
            sheet.paste(im.resize(half, Image.Resampling.LANCZOS), at)
        sheet.save(args.still)
    if args.frames is not None:
        args.frames.mkdir(parents=True, exist_ok=True)
        with Pool(args.workers) as pool:
            for _ in pool.imap_unordered(render, [(args.frames, n) for n in moving_frames()]):
                pass
        write_mp4(args.frames, args.mp4)
        n = write_gif(args.frames, args.gif)
        for path in (args.mp4, args.gif):
            print(path.name, f"{path.stat().st_size / 1e6:.1f} MB")
        print(n, "GIF frames")


if __name__ == "__main__":
    main()
