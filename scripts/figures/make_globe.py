"""Render the 3D storm animation from a recorded trace, as a GIF or an MP4.

Reads ``docs/results/demo_trace_current.json`` (written by ``scripts/experiments/demo_trace.py``)
and the coastlines in ``scripts/figures/ne_110m_land.json``; no simulation is run. It draws the
storm from its first hours to just after the highest flux.

Left, a globe seen from a fixed direction in inertial space:

* Earth and the orbit altitude to scale, with Natural Earth coastlines and the real day side;
* the access region for the current cutoff as glowing caps: the colour follows the measured flux,
  and is red from the lowest spacecraft tolerance;
* the four spacecraft, coloured by mode, at ``EXAGGERATION`` times their simulated along-track
  spacing. At 20 km they would share one pixel. All four are placed on sc00's track, so only the
  spacing is not to scale.

Right, on one time axis: the flux so far with the tolerances, and the modes so far.

The formation and modes are simulated; the flux is measured (GOES-18). The bytes of the files
depend on the Pillow and ffmpeg versions, so they are not hashed.

    uv run python scripts/figures/make_globe.py
    uv run python scripts/figures/make_globe.py --still <dir>/sheet.png    # four sample frames
    uv run --group viz python scripts/figures/make_globe.py --mp4 <dir>/storm.mp4    # 1600 x 900
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from collections.abc import Callable
from itertools import groupby, pairwise
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / "docs/results/demo_trace_current.json"
LAND = Path(__file__).resolve().parent / "ne_110m_land.json"
GIF = ROOT / "docs/media/astramesh_3d_storm.gif"

START_S, STOP_S = 205500.0, 241740.0  # 23 Mar 2024, 09:15 - 19:19 UTC
STEP_S = 120.0  # one drawn frame per trace frame
FRAME_MS = 60
HOLD_MS = 2500  # the last frame
WIDTH, HEIGHT = 800, 450
EARTH_PX = 160
CENTRE_PX = (206, 214)
EXAGGERATION = 50  # drawn spacing / real spacing
SPACING_KM = 20.0
R_EARTH_KM = 6378.137
MU_KM3_S2 = 398600.4418
EARTH_RATE_RAD_S = 7.2921159e-5
TRAIL_S = 5000.0  # just under one orbit
PAYLOAD_MODES = ("NOMINAL", "STORM_WATCH")
PALETTE_FRAMES = 12
DITHER = 10.0  # width of the pattern that hides colour steps, of 255
SAMPLES = (0.04, 0.42, 0.62, 1.0)  # positions in the clip shown by --still

Colour = tuple[int, int, int]
Array = NDArray[np.float64]
Point = tuple[float, float, float]  # x and y in pixels, depth towards the viewer
MODE_COLOURS: dict[str, Colour] = {
    "NOMINAL": (72, 187, 255),
    "STORM_WATCH": (255, 196, 61),
    "PROTECTIVE": (255, 92, 70),
    "RECOVERY": (200, 150, 235),
    "SAFE": (235, 235, 235),
}
SPACE: Colour = (6, 9, 18)
SEA: Colour = (16, 48, 92)
GROUND: Colour = (74, 104, 92)
RIM: Colour = (88, 160, 255)
TRAIL_NEW: Colour = (170, 196, 235)
TRAIL_OLD: Colour = (40, 58, 92)
PANEL: Colour = (28, 38, 60)
GRID: Colour = (52, 66, 96)
MUTED: Colour = (150, 163, 188)
TEXT: Colour = (214, 222, 236)
WHITE: Colour = (255, 255, 255)
# flux [pfu] -> cap colour and opacity; red starts at the lowest tolerance
CAP_RAMP = ((1.0, (70, 170, 190), 0.22), (10.0, (120, 180, 150), 0.32), (49.0, (240, 180, 70), 0.5),
            (50.0, (235, 80, 50), 0.6), (1000.0, (255, 48, 62), 0.78))  # fmt: skip

CHART_X = (478, 716)
CHART_Y = (112, 236)
FLUX_RANGE = (1.0, 2000.0)
ROW_Y, ROW_H = 282, 24


def load(path: Path = TRACE) -> dict[str, Any]:
    trace: dict[str, Any] = json.loads(path.read_text())
    return trace


def frame_times() -> Array:
    return np.arange(START_S, STOP_S + 1.0, STEP_S)


def land_mask(path: Path = LAND, per_deg: int = 8) -> NDArray[np.float64]:
    """Share of land (0 - 1) on a latitude x longitude grid that starts at -90 deg, -180 deg."""
    im = Image.new("L", (360 * per_deg, 180 * per_deg), 0)
    dr = ImageDraw.Draw(im)
    for rings in json.loads(path.read_text())["polygons"]:
        for n, ring in enumerate(rings):  # the first ring is the outline, the others are holes
            dr.polygon([((x + 180.0) * per_deg, (y + 90.0) * per_deg) for x, y in ring],
                       fill=0 if n else 255)  # fmt: skip
    out: NDArray[np.float64] = np.asarray(im.filter(ImageFilter.GaussianBlur(1)), dtype=float) / 255
    return out


def cap_style(flux: float | None) -> tuple[Array, float]:
    """Colour and opacity of the access region; without a flux value that of the lowest flux."""
    x = math.log10(max(flux or 0.0, CAP_RAMP[0][0]))
    levels = [math.log10(f) for f, _, _ in CAP_RAMP]
    colour = np.array([np.interp(x, levels, [c[i] for _, c, _ in CAP_RAMP]) for i in range(3)])
    return colour, float(np.interp(x, levels, [a for _, _, a in CAP_RAMP]))


def track(trace: dict[str, Any]) -> Callable[[float], Array]:
    """Inertial unit position of sc00 at any time: great-circle interpolation of the trace."""
    fr = trace["frames"]
    t = np.asarray(fr["t_s"], dtype=float)
    lat = np.radians(np.asarray(fr["lat_deg"][0], dtype=float))
    lon = np.radians(np.asarray(fr["lon_deg"][0], dtype=float)) + EARTH_RATE_RAD_S * t
    p = np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], axis=1)

    def at(x: float) -> Array:
        i = int(np.clip(np.searchsorted(t, x) - 1, 0, len(t) - 2))
        u = (x - t[i]) / (t[i + 1] - t[i])
        w = math.acos(float(np.clip(p[i] @ p[i + 1], -1.0, 1.0)))
        out: Array = (math.sin((1 - u) * w) * p[i] + math.sin(u * w) * p[i + 1]) / math.sin(w)
        return out

    return at


def sun_direction(when: dt.datetime, t_s: float) -> Array:
    """Unit vector to the Sun in the inertial axes of ``track`` (about 1 deg: for shading only)."""
    day = when.timetuple().tm_yday + when.hour / 24
    b = 2 * math.pi * (day - 81) / 365
    dec = math.radians(23.44) * math.sin(b)
    eot_min = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    hours = when.hour + when.minute / 60 + when.second / 3600
    lon = math.radians(-15.0 * (hours - 12.0 + eot_min / 60)) + EARTH_RATE_RAD_S * t_s
    return np.array([math.cos(dec) * math.cos(lon), math.cos(dec) * math.sin(lon), math.sin(dec)])


def view(position: Callable[[float], Array], off_deg: float = 34.0, north_deg: float = 30.0
         ) -> tuple[Array, Array, Array]:  # fmt: skip
    """Right, up and towards-the-viewer axes: ``off_deg`` east of the orbit normal, ``north_deg``
    north of the equator."""
    n = np.cross(position(START_S), position(START_S + 720.0))
    az = math.atan2(n[1], n[0]) + math.radians(off_deg)
    el = math.radians(north_deg)
    towards = np.array(
        [math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)], dtype=float
    )
    right = np.array([-math.sin(az), math.cos(az), 0.0], dtype=float)
    return right, np.cross(towards, right), towards


class Globe:
    """The Earth with its access region on a picture of ``shape`` (rows, columns) pixels.

    ``ring_deg``: also draw a thin line where the invariant latitude is that far below the cutoff.
    """

    def __init__(self, trace: dict[str, Any], axes: tuple[Array, Array, Array], radius: float,
                 centre: tuple[float, float], shape: tuple[int, int],
                 ring_deg: float | None = None) -> None:  # fmt: skip
        self.frames = trace["frames"]
        self.epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
        self.right, self.up, self.towards = axes
        self.radius, (self.cx, self.cy) = radius, centre
        self.ring_deg = ring_deg
        # Latitude and inertial longitude of every pixel on the visible hemisphere
        yy, xx = np.mgrid[0 : shape[0], 0 : shape[1]]
        a, b = (xx - self.cx) / radius, (self.cy - yy) / radius
        self.rho = np.sqrt(a * a + b * b)
        self.disc = self.rho <= 1.0
        depth = np.sqrt(1.0 - self.rho[self.disc] ** 2)
        self.v = (a[self.disc][:, None] * self.right + b[self.disc][:, None] * self.up
                  + depth[:, None] * self.towards)  # fmt: skip
        self.lat = np.degrees(np.arcsin(np.clip(self.v[:, 2], -1.0, 1.0)))
        self.lon0 = np.degrees(np.arctan2(self.v[:, 1], self.v[:, 0]))
        self.rim = ((1.0 - depth) ** 3)[:, None] * 0.55
        self.mask = land_mask()
        self.per_deg = self.mask.shape[0] // 180
        self.row = np.clip(((self.lat + 90.0) * self.per_deg).astype(int), 0,
                           self.mask.shape[0] - 1)  # fmt: skip
        self.parallels = np.abs((self.lat + 15.0) % 30.0 - 15.0) < 0.35
        grid = trace["invariant_grid"]
        self.g = np.asarray(grid["invariant_lat_deg"], dtype=float)
        self.d_lon = grid["lon_deg"][1] - grid["lon_deg"][0]
        fi = (self.lat + 90.0) / (grid["lat_deg"][1] - grid["lat_deg"][0])
        self.i = np.clip(fi.astype(int), 0, self.g.shape[0] - 2)
        self.ui = fi - self.i

    def project(self, v: Array) -> Point:
        return (float(self.cx + self.radius * (v @ self.right)),
                float(self.cy - self.radius * (v @ self.up)), float(v @ self.towards))  # fmt: skip

    def visible(self, p: Point) -> bool:
        return p[2] > 0 or (p[0] - self.cx) ** 2 + (p[1] - self.cy) ** 2 > self.radius**2

    def invariant_lat(self, lon: Array) -> Array:
        g, i, ui = self.g, self.i, self.ui
        fj = ((lon + 180.0) % 360.0) / self.d_lon
        j = np.clip(fj.astype(int), 0, g.shape[1] - 2)
        uj = fj - j
        south = (1 - uj) * g[i, j] + uj * g[i, j + 1]
        north = (1 - uj) * g[i + 1, j] + uj * g[i + 1, j + 1]
        out: Array = (1 - ui) * south + ui * north
        return out

    def air(self, pixels: Array) -> Array:
        """``pixels`` with the glow of the atmosphere around the disc."""
        glow = np.where(self.rho > 1.0, np.exp(-(self.rho - 1.0) / 0.035), 0.0)[..., None] * 0.6
        out: Array = pixels * (1 - glow) + np.array(RIM, dtype=float) * glow
        return out

    def paint(self, pixels: Array, k: int, x: float) -> None:
        """Draw the globe of trace frame ``k`` at time ``x`` into ``pixels``."""
        lat, mask = self.lat, self.mask
        lon = self.lon0 - math.degrees(EARTH_RATE_RAD_S * x)
        col = (((lon + 180.0) % 360.0) * self.per_deg).astype(int) % mask.shape[1]
        land = mask[self.row, col][:, None]
        colour = np.array(SEA, dtype=float) * (1 - land) + np.array(GROUND, dtype=float) * land
        meridians = np.abs((lon + 15.0) % 30.0 - 15.0) * np.cos(np.radians(lat)) < 0.35
        lines = self.parallels | (meridians & (np.abs(lat) < 88.0))
        colour[lines] = colour[lines] * 0.88 + 16.0
        sun = self.v @ sun_direction(self.epoch + dt.timedelta(seconds=float(x)), x)
        light = 0.50 + 0.75 * np.clip(sun * 2.5 + 0.35, 0.0, 1.0)
        colour *= light[:, None]
        beyond = self.invariant_lat(lon) - self.frames["cutoff_deg"][k]
        hue, opacity = cap_style(self.frames["flux_pfu"][k])
        edge = np.exp(-(((beyond - 0.8) / 0.9) ** 2)) * 0.35
        alpha = np.clip(np.clip(beyond / 1.5 + 0.5, 0, 1) * opacity + edge * opacity, 0, 0.95)
        colour = colour * (1 - alpha[:, None]) + hue * alpha[:, None]
        if self.ring_deg is not None:
            line = np.exp(-(((beyond + self.ring_deg) / 0.45) ** 2))[:, None] * 0.75
            colour = colour * (1 - line) + 235.0 * line
        colour = colour * (1 - self.rim) + np.array(RIM, dtype=float) * self.rim
        pixels[self.disc] = colour


def spacecraft(dr: ImageDraw.ImageDraw, p: Point, ahead: Point, colour: Colour, z: int
               ) -> None:  # fmt: skip
    """A body and two solar panels, the panels across the track."""
    ux, uy = ahead[0] - p[0], ahead[1] - p[1]
    length = math.hypot(ux, uy) or 1.0
    ux, uy = ux / length, uy / length

    def quad(along: float, across: float, half_a: float, half_c: float) -> list[Any]:
        c = (p[0] + (along * ux - across * uy) * z, p[1] + (along * uy + across * ux) * z)
        return [(c[0] + (s * half_a * ux - q * half_c * uy) * z,
                 c[1] + (s * half_a * uy + q * half_c * ux) * z)
                for s, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]  # fmt: skip

    for side in (-1, 1):
        dr.polygon(quad(0, side * 9.5, 3.6, 5.4), fill=colour)
    dr.line([*quad(0, 0, 0, 4)[1:3]], fill=WHITE, width=z)
    dr.polygon(quad(0, 0, 4.2, 3.6), fill=WHITE)


def build(trace: dict[str, Any], scale: int = 1, ss: int = 2) -> Callable[[float], Image.Image]:
    """``draw(t_s)``: the picture at one time, ``scale`` x (``WIDTH`` x ``HEIGHT``) pixels, drawn
    ``ss`` times larger and reduced."""
    z = scale * ss
    fr = trace["frames"]
    t = np.asarray(fr["t_s"], dtype=float)
    flux_all = np.array([np.nan if f is None else f for f in fr["flux_pfu"]], dtype=float)
    tolerance: list[float] = trace["tolerance_pfu"]
    altitude_ratio = 1.0 + trace["altitude_km"] / R_EARTH_KM
    speed_km_s = math.sqrt(MU_KM3_S2 / (R_EARTH_KM + trace["altitude_km"]))
    lag_s = EXAGGERATION * SPACING_KM / speed_km_s  # drawn delay between neighbours
    epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
    position = track(trace)
    earth = Globe(trace, view(position), EARTH_PX * z, (CENTRE_PX[0] * z, CENTRE_PX[1] * z),
                  (HEIGHT * z, WIDTH * z))  # fmt: skip
    project, visible = earth.project, earth.visible
    fonts: dict[tuple[float, bool], ImageFont.FreeTypeFont] = {}

    def font(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
        if (size, bold) not in fonts:
            name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
            path = Path(mpl.get_data_path()) / "fonts/ttf" / name
            fonts[size, bold] = ImageFont.truetype(str(path), round(size * z))
        return fonts[size, bold]

    background = np.zeros((HEIGHT * z, WIDTH * z, 3), dtype=float)
    background[:] = SPACE
    rng = np.random.default_rng(3)  # decorative stars
    for x, y, grey in zip(rng.integers(4, 420, 110), rng.integers(4, 404, 110),
                          rng.integers(45, 150, 110), strict=True):  # fmt: skip
        background[y * z : (y + 1) * z - z // 3, x * z : (x + 1) * z - z // 3] = grey
    background = earth.air(background)

    def globe(k: int, x: float) -> Image.Image:
        pixels = background.copy()
        earth.paint(pixels, k, x)
        return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))

    def time_x(x: float) -> float:
        return (CHART_X[0] + (CHART_X[1] - CHART_X[0]) * (x - START_S) / (STOP_S - START_S)) * z

    def flux_y(f: float) -> float:
        lo, hi = (math.log10(q) for q in FLUX_RANGE)
        u = (math.log10(min(max(f, FLUX_RANGE[0]), FLUX_RANGE[1])) - lo) / (hi - lo)
        return (CHART_Y[1] - (CHART_Y[1] - CHART_Y[0]) * u) * z

    lowest_first = sorted({tol: 0 for tol in tolerance})
    hours = [h for h in np.arange(math.ceil(START_S / 600) * 600.0, STOP_S + 1, 600.0)
             if (epoch + dt.timedelta(seconds=float(h))).strftime("%H:%M")
             in ("10:00", "12:00", "14:00", "16:00", "18:00")]  # fmt: skip

    def chart(im: Image.Image, dr: ImageDraw.ImageDraw, k: int, k0: int) -> None:
        left, end, bottom = CHART_X[0] * z, CHART_X[1] * z, CHART_Y[1] * z
        for f in (1, 10, 100, 1000):
            dr.line([(left, flux_y(f)), (end, flux_y(f))], fill=PANEL, width=z)
            dr.text((left - 6 * z, flux_y(f)), f"{f:,}", font=font(10.5), fill=MUTED, anchor="rm")
        for h in hours:
            dr.line([(time_x(h), CHART_Y[0] * z), (time_x(h), (ROW_Y + 4 * ROW_H - 6) * z)],
                    fill=PANEL, width=z)  # fmt: skip
        pts = [(time_x(t[q]), flux_y(flux_all[q])) for q in range(k0, k + 1)
               if not np.isnan(flux_all[q])]  # fmt: skip
        if len(pts) > 1:
            hue = cap_style(fr["flux_pfu"][k])[0]
            fill = tuple(round(0.32 * c + 0.68 * s) for c, s in zip(hue, SPACE, strict=True))
            dr.polygon([(pts[0][0], bottom), *pts, (pts[-1][0], bottom)], fill=fill)
        for tol in lowest_first:
            y = flux_y(tol)
            for x0 in np.arange(left, end, 7 * z):
                dr.line([(x0, y), (min(x0 + 4 * z, end), y)], fill=GRID, width=z)
            dr.text((end + 6 * z, y), f"{tol:g}", font=font(10.5), fill=TEXT, anchor="lm")
        if len(pts) > 1:
            dr.line(pts, fill=WHITE, width=2 * z, joint="curve")
        if pts:
            x, y = pts[-1]
            dr.ellipse([x - 3.5 * z, y - 3.5 * z, x + 3.5 * z, y + 3.5 * z], fill=WHITE)

    def draw(x: float) -> Image.Image:
        k = int(np.searchsorted(t, x, side="right") - 1)
        k0 = max(int(np.searchsorted(t, START_S)), 0)
        flux = fr["flux_pfu"][k]
        im = globe(k, x)
        dr = ImageDraw.Draw(im)

        trail = [project(position(x - u) * altitude_ratio) for u in np.arange(0.0, TRAIL_S, 40.0)]
        for q, (p0, p1) in enumerate(pairwise(trail)):
            if visible(p0) and visible(p1):
                w = (q / len(trail)) ** 0.7
                fade = tuple(round((1 - w) * c0 + w * c1)
                             for c0, c1 in zip(TRAIL_NEW, TRAIL_OLD, strict=True))  # fmt: skip
                dr.line([p0[:2], p1[:2]], fill=fade, width=round(1.5 * z))
        craft = []
        for s in range(len(tolerance)):
            at = x - s * lag_s
            craft.append((project(position(at) * altitude_ratio),
                          project(position(at + 60.0) * altitude_ratio),
                          MODE_COLOURS[fr["mode"][s][k]]))  # fmt: skip
        glow = Image.new("RGB", im.size)
        gd = ImageDraw.Draw(glow)
        for p, _, colour in craft:
            if visible(p):
                gd.ellipse([p[0] - 13 * z, p[1] - 13 * z, p[0] + 13 * z, p[1] + 13 * z],
                           fill=tuple(round(0.75 * c) for c in colour))  # fmt: skip
        left_half = (0, 0, 430 * z, HEIGHT * z)
        blur = np.asarray(glow.crop(left_half).filter(ImageFilter.GaussianBlur(6 * z)), dtype=float)
        lit = np.asarray(im.crop(left_half), dtype=float)
        lit = 255.0 - (255.0 - lit) * (255.0 - blur) / 255.0
        im.paste(Image.fromarray(lit.astype(np.uint8)), (0, 0))
        dr = ImageDraw.Draw(im)
        for p, ahead, colour in reversed(craft):
            if visible(p):
                spacecraft(dr, p, ahead, colour, z)
            else:  # behind Earth
                r = 3 * z
                dim = tuple(round(0.6 * c) for c in colour)
                dr.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], outline=dim, width=z)

        when = epoch + dt.timedelta(seconds=float(x))
        x0 = 440 * z
        dr.text((x0, 20 * z), "Riding out a solar storm", font=font(18, True), fill=WHITE)
        dr.text((x0, 47 * z), "AstraMesh: simulated spacecraft, measured radiation",
                font=font(11.5), fill=MUTED)  # fmt: skip
        dr.text((x0, 80 * z), "Proton flux (pfu)", font=font(11, True), fill=TEXT)
        label = "no data" if flux is None else f"{flux:,.0f}"
        dr.text((CHART_X[1] * z, 76 * z), label, font=font(16, True), fill=WHITE, anchor="ra")
        dr.text(((CHART_X[1] + 6) * z, 95 * z), "Limits", font=font(10.5), fill=MUTED)
        chart(im, dr, k, k0)
        for h in hours:
            text = (epoch + dt.timedelta(seconds=float(h))).strftime("%H:%M")
            dr.text((time_x(h), 243 * z), text, font=font(10.5), fill=MUTED, anchor="ma")

        dr.text((x0, 261 * z), "Spacecraft mode", font=font(11, True), fill=TEXT)
        for s, name in enumerate(trace["spacecraft"]):
            y0, y1 = (ROW_Y + s * ROW_H) * z, (ROW_Y + s * ROW_H + 15) * z
            state = fr["mode"][s][k]
            dr.text((x0, (y0 + y1) / 2), name, font=font(10.5), fill=TEXT, anchor="lm")
            q = k0
            for mode, run in groupby(fr["mode"][s][k0 : k + 1]):
                n = len(list(run))
                stop = x if q + n > k else t[q + n]
                dr.rectangle([time_x(t[q]), y0, max(time_x(stop), time_x(t[q]) + z), y1],
                             fill=MODE_COLOURS[mode])  # fmt: skip
                q += n
            dr.text(((CHART_X[1] + 6) * z, (y0 + y1) / 2), f"{tolerance[s]:g}", font=font(10.5),
                    fill=MODE_COLOURS[state], anchor="lm")  # fmt: skip
        xk = x0
        for mode in ("NOMINAL", "STORM_WATCH", "PROTECTIVE", "RECOVERY"):
            text = mode.replace("_", " ").capitalize()
            dr.rectangle([xk, 384 * z, xk + 9 * z, 393 * z], fill=MODE_COLOURS[mode])
            dr.text((xk + 13 * z, 388.5 * z), text, font=font(10.5), fill=MUTED, anchor="lm")
            xk += 27 * z + round(font(10.5).getlength(text))

        on = sum(fr["mode"][s][k] in PAYLOAD_MODES for s in range(len(tolerance)))
        dr.text((16 * z, 14 * z), f"{when:%d %b %Y}", font=font(11), fill=MUTED)
        dr.text((16 * z, 29 * z), f"{when:%H:%M} UTC", font=font(16, True), fill=WHITE)
        dr.text((x0, 406 * z), f"Instruments allowed on: {on} of {len(tolerance)}",
                font=font(12, True), fill=WHITE if on else MODE_COLOURS["PROTECTIVE"])  # fmt: skip
        dr.text((16 * z, 430 * z), "Glowing caps: where storm protons reach the orbit, red from "
                f"{lowest_first[0]:g} pfu. Spacecraft are drawn {EXAGGERATION} times farther apart "
                f"than the simulated {SPACING_KM:g} km.", font=font(10.5), fill=MUTED)  # fmt: skip
        return im.resize((WIDTH * scale, HEIGHT * scale), Image.Resampling.LANCZOS)

    return draw


def still(trace: dict[str, Any], out: Path | None = None) -> Image.Image:
    """Four sample frames on one sheet, for a check by eye."""
    draw = build(trace)
    times = frame_times()
    sheet = Image.new("RGB", (WIDTH * 2, HEIGHT * 2))
    for n, at in enumerate(SAMPLES):
        frame = draw(float(times[int(at * (len(times) - 1))]))
        sheet.paste(frame, ((n % 2) * WIDTH, (n // 2) * HEIGHT))
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
    return sheet


def palette(draw: Callable[[float], Image.Image], times: Array) -> Image.Image:
    """One palette for the whole clip, so that colours do not flicker between frames.

    Each colour of the sampled frames counts by the square root of its area: the dark
    background would otherwise take the entries that the shading of the globe needs.
    """
    solid = [*MODE_COLOURS.values(), WHITE, TEXT, MUTED, PANEL, GRID, SPACE]
    picks = np.unique(np.linspace(0, len(times) - 1, PALETTE_FRAMES).astype(int))
    pixels = np.concatenate([np.asarray(draw(float(times[q]))).reshape(-1, 3) for q in picks])
    colours, counts = np.unique(pixels // 3, axis=0, return_counts=True)
    many = np.repeat(colours * 3 + 1, np.ceil(np.sqrt(counts)).astype(int), axis=0)
    n = 256 - len(solid)
    sheet = Image.fromarray(many[None].astype(np.uint8))
    base = sheet.quantize(n, method=Image.Quantize.MEDIANCUT, kmeans=4).getpalette() or []
    values = [u for c in solid for u in c] + base[: 3 * n]
    pal = Image.new("P", (1, 1))
    pal.putpalette(values + [0] * (768 - len(values)))
    return pal


def to_palette(im: Image.Image, pal: Image.Image) -> Image.Image:
    """``im`` in the colours of ``pal``. A fixed fine pattern hides the steps in the shading of the
    globe; it stays in place from frame to frame, so it does not flicker and compresses well."""
    a = np.asarray(im, dtype=np.int16)
    shaded = (np.abs(a - np.array(SPACE)).max(axis=2) > 6)[..., None]
    pattern = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 15.0 - 0.5
    tiled = np.tile(pattern, (a.shape[0] // 4 + 1, a.shape[1] // 4 + 1))[: a.shape[0], : a.shape[1]]
    b = np.clip(a + shaded * np.round(DITHER * tiled)[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(b).quantize(palette=pal, dither=Image.Dither.NONE)


def write_gif(draw: Callable[[float], Image.Image], times: Array, out: Path, hold_ms: int,
              frame_ms: int = FRAME_MS) -> int:  # fmt: skip
    """One frame per time, the last shown for ``hold_ms``; returns the number of frames."""
    pal = palette(draw, times)
    frames = [to_palette(draw(float(x)), pal) for x in times]
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], loop=0, optimize=True, disposal=1,
                   duration=[frame_ms] * (len(frames) - 1) + [hold_ms])  # fmt: skip
    return len(frames)


def render(trace: dict[str, Any], out: Path) -> int:
    """Write the GIF; returns the number of frames."""
    return write_gif(build(trace), frame_times(), out, HOLD_MS)


def write_mp4(draw: Callable[[float], Image.Image], times: Array, out: Path, hold_ms: int) -> int:
    """An H.264 video of pictures twice the size of the GIF, for sites that do not play one."""
    import imageio_ffmpeg

    out.parent.mkdir(parents=True, exist_ok=True)
    fps = 1000 / FRAME_MS
    writer = imageio_ffmpeg.write_frames(
        str(out), (WIDTH * 2, HEIGHT * 2), fps=fps, codec="libx264", quality=None,
        output_params=["-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart"],
        macro_block_size=2,
    )  # fmt: skip
    writer.send(None)
    data = b""
    for x in times:
        data = draw(float(x)).tobytes()
        writer.send(data)
    hold = round(hold_ms / FRAME_MS)
    for _ in range(hold):
        writer.send(data)
    writer.close()
    return len(times) + hold


def render_mp4(trace: dict[str, Any], out: Path) -> int:
    return write_mp4(build(trace, scale=2, ss=2), frame_times(), out, HOLD_MS)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--trace", type=Path, default=TRACE)
    ap.add_argument("--out", type=Path, default=GIF)
    ap.add_argument("--still", type=Path, default=None, help="write four sample frames instead")
    ap.add_argument("--mp4", type=Path, default=None, help="write a video instead (viz group)")
    args = ap.parse_args()
    trace = load(args.trace)
    if args.still is not None:
        still(trace, args.still)
        return
    out = args.mp4 or args.out
    n = render_mp4(trace, out) if args.mp4 else render(trace, out)
    print(f"{n} frames, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
