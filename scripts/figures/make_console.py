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
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_globe as mg
import make_protection_globe as mp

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
STRIPS_Y = (924, 951, 978)
COLUMNS = (RULE[2] - 190, RULE[2] - 62)  # A and B in the tables

# What protection does to each system of a spacecraft in the simulation. It switches the payload
# and stops new tasks (supervisor.allows_payload, accepts_tasks); the rest runs in every mode.
# The place of each block along the body is schematic: (name, from, to).
BLOCKS = (("Science instrument", 4.35, 5.55), ("Flight computer", 3.2, 4.1),
          ("Navigation", 2.2, 2.95), ("Power", 1.0, 1.95), ("Radio", 0.0, 0.75))  # fmt: skip
SWITCHED = "Science instrument"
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


class States:
    """What the console says about each frame of the trace."""

    def __init__(self, trace: dict[str, Any], modes: dict[str, Any]) -> None:
        fr = trace["frames"]
        sc = mp.SPACECRAFT
        self.t = np.asarray(fr["t_s"], dtype=float)
        self.flux = np.array([np.nan if f is None else f for f in fr["flux_pfu"]], dtype=float)
        self.cutoff = np.asarray(fr["cutoff_deg"], dtype=float)
        self.lat = np.asarray(fr["lat_deg"][sc], dtype=float)
        self.lon = np.asarray(fr["lon_deg"][sc], dtype=float)
        self.on = {arm: np.array(mp.allowed(modes, arm)) for arm in GLOBES}
        self.alarm = np.array([m in ("PROTECTIVE", "RECOVERY")
                               for m in modes["arms"]["baseline"]["mode"][sc]])  # fmt: skip
        grid = trace["invariant_grid"]
        g = np.asarray(grid["invariant_lat_deg"], dtype=float)
        fi = (self.lat + 90.0) / (grid["lat_deg"][1] - grid["lat_deg"][0])
        fj = (self.lon + 180.0) / (grid["lon_deg"][1] - grid["lon_deg"][0])
        i = np.clip(fi.astype(int), 0, g.shape[0] - 2)
        j = np.clip(fj.astype(int), 0, g.shape[1] - 2)
        u, v = fi - i, fj - j
        self.magnetic = ((1 - u) * ((1 - v) * g[i, j] + v * g[i, j + 1])
                         + u * ((1 - v) * g[i + 1, j] + v * g[i + 1, j + 1]))  # fmt: skip
        inside = self.magnetic >= self.cutoff - mp.MARGIN_DEG
        near = inside.copy()  # the guard of 2 min is one frame either side
        near[1:] |= inside[:-1]
        near[:-1] |= inside[1:]
        self.near = near
        above = np.nan_to_num(self.flux, nan=0.0) >= trace["tolerance_pfu"][sc]
        access = np.array(fr["in_access"][sc])
        self.hazard = access & above
        self.local = np.where(access, np.nan_to_num(self.flux, nan=0.0), 0.0)  # at the spacecraft
        self.team = {arm: [np.array([m in mp.ON_MODES for m in modes["arms"][arm]["mode"][j]])
                           for j in range(len(trace["tolerance_pfu"]))]
                     for arm in GLOBES}  # fmt: skip
        self.captions = self.events(dt.datetime.fromisoformat(trace["epoch_utc"]))

    def events(self, epoch: dt.datetime) -> list[tuple[float, str]]:
        """What happens, from the recorded states: (time, caption)."""
        a, b = self.on["baseline"], self.on["per_pass"]
        out = [(START_S, "Radiation is rising. Both satellites are working.")]
        first, last = self.index(START_S), self.index(STOP_S)
        for k in range(first + 1, last + 1):
            what = ""
            if self.alarm[k] and not self.alarm[k - 1]:
                what = "Storm alarm. A switches off. B keeps working."
            elif b[k - 1] and not b[k]:
                what = "B nears the danger zone and switches off."
            elif b[k] and not b[k - 1]:
                what = "B has left the danger zone and switches back on."
            if (a[k] != a[k - 1]) and not what:
                raise ValueError("a change of A without a caption")
            if what:
                when = epoch + dt.timedelta(seconds=float(self.t[k]))
                out.append((float(self.t[k]), f"{when:%H:%M}  {what}"))
        if (a & self.hazard)[first:last].any() or (b & self.hazard)[first:last].any():
            raise ValueError("a satellite was exposed with its instruments on")
        hours = [hours_minutes(float(on[first:last].sum()) * mg.STEP_S) for on in (a, b)]
        out.append((STOP_S, "Neither was exposed while on. Instrument time: "
                    f"A {hours[0]} h, B {hours[1]} h."))  # fmt: skip
        return out

    def changed(self, arm: str, x: float) -> bool:
        """Whether the instruments of ``arm`` were switched in the last moments."""
        k, first = self.index(x), self.index(START_S)
        back = np.arange(max(self.index(x - FLASH_S), first), k)
        return bool((self.on[arm][back] != self.on[arm][k]).any())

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
        self.inclination = math.degrees(math.acos(float(n[2] / np.linalg.norm(n))))
        self.speed = math.sqrt(MU_KM3_S2 / (mg.R_EARTH_KM + trace["altitude_km"]))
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
            hue = ON if on[self.s.index(x - past[q + 1])] else OFF
            line(p0, p1, hue, 3.4, w, q % 4 < 2)
        im = Image.alpha_composite(im.convert("RGBA"), hidden)
        im = Image.alpha_composite(im, near).convert("RGB")
        p, hue = track[-1], ON if on[k] else OFF
        halo = Image.new("RGB", im.size)
        ImageDraw.Draw(halo).ellipse([p[0] - 20 * Z, p[1] - 20 * Z, p[0] + 20 * Z, p[1] + 20 * Z],
                                     fill=tuple(round(0.7 * a) for a in hue))  # fmt: skip
        dim = 1.0 if e.visible(p) else 0.45
        streaks = self.particles(e, x, k)
        light = dim * np.asarray(halo.filter(ImageFilter.GaussianBlur(9 * Z)), dtype=float)
        light = light + np.asarray(streaks, dtype=float)
        soft = np.asarray(streaks.filter(ImageFilter.GaussianBlur(2 * Z)), dtype=float)
        light = np.clip(light + 0.8 * soft, 0, 255)
        lit = 255 - (255 - np.asarray(im, dtype=float)) * (255 - light) / 255
        im = Image.fromarray(lit.astype(np.uint8))
        nose = e.project(self.position(x + 60.0) * self.ratio)
        craft = im.copy()
        mg.spacecraft(ImageDraw.Draw(craft), p, nose, hue, round(1.9 * Z))
        return Image.blend(im, craft, dim)

    def globes(self, im: Image.Image, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        first = self.s.index(START_S)
        for arm, (box, tag, name) in GLOBES.items():
            im.paste(self.globe(arm, x, k), (box[0] * Z, box[1] * Z))
            d.rectangle([v * Z for v in box], outline=EDGE, width=Z)
            on = self.s.on[arm]
            hue, word = (ON, "ON") if on[k] else (OFF, "OFF")
            self.text(d, (box[0] + 16, box[1] + 11), tag, 24, WHITE, SEMI)
            self.text(d, (box[0] + 42, box[1] + 15), name, 20)
            chip = [(box[2] - 212) * Z, (box[1] + 12) * Z, (box[2] - 16) * Z, (box[1] + 46) * Z]
            back = tuple(round(0.2 * a + 0.8 * b) for a, b in zip(hue, PANEL, strict=True))
            d.rectangle(chip, fill=back, outline=hue, width=Z)
            self.text(d, (box[2] - 114, box[1] + 29), f"INSTRUMENTS {word}", 16, hue, SEMI, "mm")
            self.text(d, (box[0] + 16, box[3] - 56), "Instrument time", 15, MUTED)
            used = hours_minutes(float(on[first:k].sum()) * mg.STEP_S)
            self.text(d, (box[0] + 16, box[3] - 38), used, 26, ON, MONO_MEDIUM)
            passed = f"of {hours_minutes(x - START_S)} h"
            self.text(d, (box[0] + 84, box[3] - 31), passed, 18, MUTED, MONO)
            limits = self.trace["tolerance_pfu"]
            left = box[2] - 16 - 48 * len(limits) + 6
            self.text(d, (box[2] - 16, box[3] - 58), "All four satellites, by limit", 15, MUTED,
                      anchor="ra")  # fmt: skip
            for j, limit in enumerate(limits):
                hue = ON if self.s.team[arm][j][k] else OFF
                x0, y0 = left + 48 * j, box[3] - 36
                back = tuple(round(0.2 * a + 0.8 * b) for a, b in zip(hue, PANEL, strict=True))
                d.rectangle([x0 * Z, y0 * Z, (x0 + 42) * Z, (y0 + 24) * Z], fill=back, outline=hue,
                            width=Z)  # fmt: skip
                self.text(d, (x0 + 21, y0 + 12), f"{limit:g}", 14, hue, MONO_MEDIUM, "mm")

    def satellite(self, size: tuple[int, int], on: bool, flux: float, flash: bool) -> Image.Image:
        """Isometric drawing of the systems, with a glow for the protons that arrive."""
        unit = 29.0 * Z
        across, down = math.cos(math.radians(30)) * unit, 0.5 * unit
        origin = (size[0] * Z / 2 - 2.05 * across, size[1] * Z / 2 - 1.75 * down)

        def at(x: float, y: float, z: float) -> tuple[float, float]:
            return origin[0] + (x - y) * across, origin[1] + (x + y) * down - z * unit

        def box(d: ImageDraw.ImageDraw, x: tuple[float, float], y: tuple[float, float],
                z: tuple[float, float], colour: mg.Colour, edge: mg.Colour) -> None:  # fmt: skip
            (x0, x1), (y0, y1), (z0, z1) = x, y, z
            top = [at(x0, y0, z1), at(x1, y0, z1), at(x1, y1, z1), at(x0, y1, z1)]
            side = [at(x0, y1, z1), at(x1, y1, z1), at(x1, y1, z0), at(x0, y1, z0)]
            end = [at(x1, y0, z1), at(x1, y1, z1), at(x1, y1, z0), at(x1, y0, z0)]
            for face, light in ((top, 1.0), (side, 0.62), (end, 0.42)):
                d.polygon(face, fill=shade(colour, light))
                d.line([*face, face[0]], fill=edge, width=Z, joint="curve")

        halo = Image.new("RGB", (size[0] * Z, size[1] * Z))
        if flux > 1.0:
            g = ImageDraw.Draw(halo)
            g.line(
                [at(-0.2, 0.5, 0.5), at(5.8, 0.5, 0.5)], fill=heat(flux), width=round(2.2 * unit)
            )
            halo = halo.filter(ImageFilter.GaussianBlur(15 * Z))
        glow = np.asarray(halo, dtype=float)
        base = np.array(PANEL, dtype=float)
        lit = 255 - (255 - base) * (255 - np.clip(1.15 * glow, 0, 255)) / 255
        im = Image.fromarray(lit.astype(np.uint8))
        d = ImageDraw.Draw(im)
        running, rim = (38, 116, 178), (134, 206, 255)
        cells = (28, 74, 128)
        for y0, y1 in ((-2.75, -1.45), (-1.4, -0.1)):
            box(d, (1.05, 1.9), (y0, y1), (0.48, 0.54), cells, rim)
        for name, x0, x1 in reversed(BLOCKS):
            off = name == SWITCHED and not on
            colour, edge = ((120, 34, 36), OFF) if off else (running, rim)
            if name == SWITCHED and flash:
                edge = WHITE
            box(d, (x0, x1), (0.0, 1.0), (0.0, 1.0), colour, edge)
            if name == SWITCHED:  # its aperture
                box(d, (x1, x1 + 0.3), (0.25, 0.75), (0.25, 0.75), colour, edge)
            if name == "Radio":
                d.line([at(0.3, 0.5, 1.0), at(0.3, 0.5, 1.9)], fill=rim, width=2 * Z)
                tip = at(0.3, 0.5, 1.9)
                d.ellipse(
                    [tip[0] - 3 * Z, tip[1] - 3 * Z, tip[0] + 3 * Z, tip[1] + 3 * Z], fill=rim
                )
            number = str([b[0] for b in BLOCKS].index(name) + 1)
            middle = at((x0 + x1) / 2, 0.5, 1.0)
            d.text(middle, number, font=self.font(15, SEMI), fill=WHITE, anchor="mm")
        for y0, y1 in ((1.1, 2.4), (2.45, 3.75)):
            box(d, (1.05, 1.9), (y0, y1), (0.48, 0.54), cells, rim)
        return im

    def systems(self, im: Image.Image, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s, box = self.s, SYSTEMS_BOX
        self.panel(d, box, "SATELLITE SYSTEMS")
        flux = float(s.local[k])
        half = ((box[2] - box[0] - 32) // 2, 176)
        for q, (arm, (_, tag, _)) in enumerate(GLOBES.items()):
            left = box[0] + 16 + q * half[0]
            drawing = self.satellite(half, bool(s.on[arm][k]), flux, s.changed(arm, x))
            im.paste(drawing, (left * Z, (box[1] + 34) * Z))
            self.text(d, (left + 4, box[1] + 44), tag, 22, WHITE, SEMI)
        y = box[1] + 214
        self.text(d, (box[0] + 16, y), "Storm protons reaching the satellite", 16, MUTED)
        words = f"{flux:,.0f} pfu" if flux > 0 else "none"
        hue = shade(heat(flux), 1.15) if flux > 0 else TEXT
        self.text(d, (box[2] - 16, y - 2), words, 19, hue, MONO_MEDIUM, "ra")
        rows = [f"{q + 1}  {name}" for q, (name, _, _) in enumerate(BLOCKS)] + [
            "    Takes new tasks"
        ]
        for q, row in enumerate(rows):
            y = box[1] + 243 + q * 24
            switched = q in (0, len(rows) - 1)
            self.text(d, (box[0] + 16, y + 10), row, 16, TEXT if switched else MUTED,
                      SEMI if switched else REGULAR, "lm")  # fmt: skip
            for at, arm in zip(COLUMNS, GLOBES, strict=True):
                on = bool(s.on[arm][k]) or not switched
                hue = ON if on else OFF
                level = 0.42 if switched else 0.16
                fill = tuple(round(level * a + (1 - level) * b)
                             for a, b in zip(hue, PANEL, strict=True))  # fmt: skip
                cell = [(at - 46) * Z, y * Z, (at + 46) * Z, (y + 20) * Z]
                flash = switched and s.changed(arm, x)
                d.rectangle(cell, fill=fill, outline=WHITE if flash else None, width=2 * Z)
                word = ("YES" if on else "NO") if q == len(rows) - 1 else ("ON" if on else "OFF")
                self.text(d, (at, y + 10), word, 14, WHITE if switched else MUTED, SEMI, "mm")

    def readings(self, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        s, box = self.s, READINGS
        self.panel(d, box, "ORBIT")
        self.text(d, (box[2] - 16, box[1] + 13), "same for A and B", 14, MUTED, anchor="ra")
        lat, p = s.at(s.lat, x), self.position(x)
        turn = math.degrees(math.atan2(p[1], p[0]) - mg.EARTH_RATE_RAD_S * x)
        lon = (turn + 180.0) % 360.0 - 180.0
        flux, sym_h = s.flux[k], self.sym_h[k]
        peak = float(np.nanmax(s.flux[: k + 1]))
        north, east = "N" if lat >= 0 else "S", "E" if lon >= 0 else "W"
        hue = OFF if flux >= self.limit else TEXT
        cells: list[tuple[str, str, mg.Colour]] = [
            ("Latitude", f"{abs(lat):.1f}°{north}", TEXT),
            ("Longitude", f"{abs(lon):.1f}°{east}", TEXT),
            ("Magnetic latitude", f"{s.at(s.magnetic, x):.1f}°", TEXT),
            ("Mean altitude", f"{self.trace['altitude_km']:.0f} km", TEXT),
            ("Speed", f"{self.speed:.1f} km/s", TEXT),
            ("Inclination", f"{self.inclination:.1f}°", TEXT),
            ("Protons over 10 MeV", "no data" if np.isnan(flux) else f"{flux:,.0f} pfu", hue),
            ("Satellite's limit", f"{self.limit:g} pfu", TEXT),
            (
                "Compared to limit",
                "no data" if np.isnan(flux) else f"{flux / self.limit:.1f} times",
                hue,
            ),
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

        def answer(yes: bool) -> Cell:
            return ("YES", AMBER) if yes else ("NO", TEXT)

        first = s.index(START_S)
        done = x >= STOP_S

        def exposed(arm: str) -> Cell:
            minutes = float((s.on[arm] & s.hazard)[first:k].sum()) * mg.STEP_S
            return (f"{hours_minutes(minutes)} h", TEXT)

        def kept(arm: str) -> Cell:
            share = self.modes["arms"][arm]["utility"] / self.modes["quiet_utility"]
            return (f"{share:.0%}", WHITE) if done else ("at the end", MUTED)

        alarm = answer(bool(s.alarm[k]))
        rows: list[tuple[str, Cell, Cell]] = [
            ("Storm alarm on", alarm, alarm),
            ("Near the danger zone", ("not used", MUTED), answer(bool(s.near[k]))),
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
            (207, "A is off for as long as the alarm is on."),
            (
                230,
                f"B only if it is also within {mp.MARGIN_DEG:g}° or 2 min of the danger zone.",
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
        limit_y = flux_y(self.limit)
        for q in range(x0, x1, 10):
            d.line([q * Z, limit_y, (q + 5) * Z, limit_y], fill=AMBER, width=round(1.4 * Z))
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
            (FLUX_Y[0] + 20, "Proton flux", ["pfu, dashed: limit"]),
            (LAT_Y[0] + 8, "Magnetic latitude",
             ["red: danger zone", f"amber: {mp.MARGIN_DEG:g}° margin"]),
        ):  # fmt: skip
            self.text(d, (36, y), label, 17, TEXT, SEMI)
            for q, note in enumerate(notes):
                self.text(d, (36, y + 24 + 16 * q), note, 13, MUTED)
        lanes = [("Radiation at satellite", [heat(f) for f in s.local])]
        for arm, (_, tag, _) in GLOBES.items():
            lanes.append((f"{tag}  Instruments", [ON if on else OFF for on in s.on[arm]]))
        for y, (label, colours) in zip(STRIPS_Y, lanes, strict=True):
            self.text(d, (36, y + 9), label, 17, TEXT, SEMI, "lm")
            d.rectangle([x0 * Z, y * Z, x1 * Z, (y + 19) * Z], fill=EMPTY)
            for q in past:
                span = [tx(max(s.t[q], START_S)), y * Z, tx(min(s.t[q] + mg.STEP_S, x)),
                        (y + 19) * Z]  # fmt: skip
                d.rectangle(span, fill=colours[q])
        d.line([tx(x), FLUX_Y[0] * Z, tx(x), 1000 * Z], fill=WHITE, width=round(1.4 * Z))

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
            "Simulated satellite. Measured storm: GOES-18 protons, OMNI magnetic data. Assumes "
            "instruments restart at once. Particles and satellite drawings are illustrative. "
            "Earth images: NASA."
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
