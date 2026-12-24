"""Render the 3D storm animation (GIF) from a recorded trace.

Reads ``docs/results/demo_trace.json`` (written by ``scripts/experiments/demo_trace.py``)
and nothing else; no simulation is run. It draws the storm onset (about 6 h) on a globe seen
from a fixed direction in inertial space:

* Earth and the orbit altitude to scale, with latitude and longitude lines every 30 deg and
  no coastlines;
* the access region for the current cutoff as shaded caps, red while the measured flux is at
  or above the lowest spacecraft tolerance;
* the four spacecraft, coloured by mode, at ``EXAGGERATION`` times their real along-track
  spacing. At the real 20 km they would share one pixel. All four are placed on sc00's
  track, so only the spacing is not to scale;
* the flux, and one box per spacecraft with its tolerance and mode.

The formation and modes are simulated; the flux is measured (GOES-18). Pillow (a matplotlib
dependency) writes the GIF. Its bytes depend on the Pillow version, so it is not hashed.

    uv run python scripts/figures/make_globe.py
    uv run python scripts/figures/make_globe.py --still <dir>/sheet.png    # four sample frames
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / "docs/results/demo_trace.json"
GIF = ROOT / "docs/media/astramesh_3d_storm.gif"

START_S, STOP_S = 205500.0, 227400.0  # 23 Mar 2024, 09:15 - 15:20 UTC
STEP_S = 120.0  # one drawn frame per trace frame
FPS = 12
WIDTH, HEIGHT = 480, 590
SUPERSAMPLE = 2
EARTH_PX = 172
CENTRE_PX = (240, 254)
EXAGGERATION = 50  # drawn spacing / real spacing
SPACING_KM = 20.0
R_EARTH_KM = 6378.137
MU_KM3_S2 = 398600.4418
EARTH_RATE_RAD_S = 7.2921159e-5
TRAIL_S = 5500.0  # just under one orbit
SAMPLES = (0.05, 0.33, 0.45, 0.97)  # positions in the clip shown by --still

Colour = tuple[int, int, int]
Array = NDArray[np.float64]
Point = tuple[float, float, float]  # x and y in pixels, depth towards the viewer
# The hues of make_demo.py, lightened for a dark background
MODE_COLOURS: dict[str, Colour] = {
    "NOMINAL": (64, 156, 235),
    "STORM_WATCH": (240, 180, 40),
    "PROTECTIVE": (240, 100, 30),
    "RECOVERY": (220, 140, 185),
    "SAFE": (235, 235, 235),
}
SPACE: Colour = (9, 13, 24)
SEA: Colour = (34, 66, 104)
CAP: Colour = (70, 104, 140)
CAP_STORM: Colour = (176, 44, 48)
WHITE: Colour = (255, 255, 255)
TEXT: Colour = (205, 213, 226)
ALERT: Colour = (255, 120, 110)
BOX: Colour = (22, 29, 46)
TRAIL_END: Colour = (62, 84, 116)


def load(path: Path = TRACE) -> dict[str, Any]:
    trace: dict[str, Any] = json.loads(path.read_text())
    return trace


def frame_times() -> Array:
    return np.arange(START_S, STOP_S + 1.0, STEP_S)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "STIXGeneralBol.ttf" if bold else "STIXGeneral.ttf"  # as in the figures
    return ImageFont.truetype(
        str(Path(mpl.get_data_path()) / "fonts/ttf" / name), size * SUPERSAMPLE
    )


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


def _view(position: Callable[[float], Array]) -> tuple[Array, Array, Array]:
    """Right, up and towards-the-viewer axes: 26 deg off the orbit normal, 27 deg north."""
    n = np.cross(position(START_S), position(START_S + 720.0))
    az = math.atan2(n[1], n[0]) + math.radians(26.0)
    el = math.radians(27.0)
    towards = np.array(
        [math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)], dtype=float
    )
    right = np.array([-math.sin(az), math.cos(az), 0.0], dtype=float)
    return right, np.cross(towards, right), towards


def build(trace: dict[str, Any]) -> Callable[[float], Image.Image]:
    """``draw(t_s)``: the picture at one time of the trace, ``WIDTH`` x ``HEIGHT``."""
    ss = SUPERSAMPLE
    fr = trace["frames"]
    t = np.asarray(fr["t_s"], dtype=float)
    tolerance: list[float] = trace["tolerance_pfu"]
    lowest = min(tolerance)
    altitude_ratio = 1.0 + trace["altitude_km"] / R_EARTH_KM
    speed_km_s = math.sqrt(MU_KM3_S2 / (R_EARTH_KM + trace["altitude_km"]))
    lag_s = EXAGGERATION * SPACING_KM / speed_km_s  # drawn delay between neighbours
    epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
    notes = (
        "Flux measured (GOES-18); spacecraft simulated.",
        f"Spacing not to scale: {SPACING_KM:g} km, drawn {EXAGGERATION} times wider.",
        f"Caps: where storm protons reach the orbit; red from {lowest:g} pfu.",
        "Boxes: flux tolerance and mode. Rings: behind Earth.",
    )
    position = track(trace)
    right, up, towards = _view(position)
    radius, cx, cy = EARTH_PX * ss, CENTRE_PX[0] * ss, CENTRE_PX[1] * ss

    def project(v: Array) -> Point:
        return (
            float(cx + radius * (v @ right)),
            float(cy - radius * (v @ up)),
            float(v @ towards),
        )

    def visible(p: Point) -> bool:
        return p[2] > 0 or (p[0] - cx) ** 2 + (p[1] - cy) ** 2 > radius**2

    # Latitude and inertial longitude of every pixel on the visible hemisphere
    yy, xx = np.mgrid[0 : HEIGHT * ss, 0 : WIDTH * ss]
    a, b = (xx - cx) / radius, (cy - yy) / radius
    disc = a * a + b * b <= 1.0
    depth = np.sqrt(1.0 - (a * a + b * b)[disc])
    v = a[disc][:, None] * right + b[disc][:, None] * up + depth[:, None] * towards
    lat = np.degrees(np.arcsin(np.clip(v[:, 2], -1.0, 1.0)))
    lon0 = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
    shade = (0.42 + 0.58 * depth)[:, None]

    grid = trace["invariant_grid"]
    g = np.asarray(grid["invariant_lat_deg"], dtype=float)
    d_lat = grid["lat_deg"][1] - grid["lat_deg"][0]
    d_lon = grid["lon_deg"][1] - grid["lon_deg"][0]
    fi = (lat + 90.0) / d_lat
    i = np.clip(fi.astype(int), 0, g.shape[0] - 2)
    ui = fi - i

    def invariant_lat(lon: Array) -> Array:
        fj = ((lon + 180.0) % 360.0) / d_lon
        j = np.clip(fj.astype(int), 0, g.shape[1] - 2)
        uj = fj - j
        south = (1 - uj) * g[i, j] + uj * g[i, j + 1]
        north = (1 - uj) * g[i + 1, j] + uj * g[i + 1, j + 1]
        out: Array = (1 - ui) * south + ui * north
        return out

    background = np.zeros((HEIGHT * ss, WIDTH * ss, 3), dtype=np.uint8)
    background[:] = SPACE
    rng = np.random.default_rng(3)  # decorative stars
    for x, y, grey in zip(
        rng.integers(0, WIDTH * ss, 90),
        rng.integers(50 * ss, 450 * ss, 90),
        rng.integers(60, 150, 90),
        strict=True,
    ):
        background[y : y + ss, x : x + ss] = grey

    def globe(k: int, x: float) -> Image.Image:
        lon = lon0 - math.degrees(EARTH_RATE_RAD_S * x)
        colour = np.tile(np.array(SEA, dtype=float), (len(lat), 1))
        inside = invariant_lat(lon) >= fr["cutoff_deg"][k]
        flux = fr["flux_pfu"][k]
        colour[inside] = CAP_STORM if flux is not None and flux >= lowest else CAP
        off_lat = np.abs((lat + 15.0) % 30.0 - 15.0)
        off_lon = np.abs((lon + 15.0) % 30.0 - 15.0) * np.cos(np.radians(lat))
        lines = (off_lat < 0.5) | ((off_lon < 0.5) & (np.abs(lat) < 88.0))
        colour[lines] = colour[lines] * 0.72 + 60.0
        pixels = background.copy()
        pixels[disc] = np.clip(colour * shade, 0, 255).astype(np.uint8)
        return Image.fromarray(pixels)

    def draw(x: float) -> Image.Image:
        k = int(np.searchsorted(t, x, side="right") - 1)
        flux = fr["flux_pfu"][k]
        im = globe(k, x)
        dr = ImageDraw.Draw(im)

        trail = [project(position(x - u) * altitude_ratio) for u in np.arange(0.0, TRAIL_S, 50.0)]
        for q, (p0, p1) in enumerate(pairwise(trail)):
            if visible(p0) and visible(p1):
                w = q / len(trail)
                fade = tuple(round((1 - w) * c0 + w * c1)
                             for c0, c1 in zip(TEXT, TRAIL_END, strict=True))  # fmt: skip
                dr.line([p0[:2], p1[:2]], fill=fade, width=2 * ss)
        for s in reversed(range(len(tolerance))):
            px, py, _ = p = project(position(x - s * lag_s) * altitude_ratio)
            mode = MODE_COLOURS[fr["mode"][s][k]]
            r = (6 if visible(p) else 4) * ss
            if visible(p):
                dr.ellipse([px - r, py - r, px + r, py + r], fill=mode, outline=WHITE, width=ss)
            else:
                dr.ellipse([px - r, py - r, px + r, py + r], outline=mode, width=2 * ss)

        left, end = 14 * ss, (WIDTH - 14) * ss
        dr.text((left, 8 * ss), "AstraMesh: simulated spacecraft in the March 2024 storm",
                font=_font(18, True), fill=WHITE)  # fmt: skip
        when = epoch + dt.timedelta(seconds=float(x))
        dr.text((left, 32 * ss), f"{when:%d %b %Y  %H:%M} UTC", font=_font(16), fill=TEXT)
        label = "Proton flux n/a" if flux is None else f"Proton flux {flux:.0f} pfu"
        high = flux is not None and flux >= lowest
        dr.text((end, 32 * ss), label, font=_font(16, True), fill=ALERT if high else TEXT,
                anchor="ra")  # fmt: skip
        for s, (name, tol) in enumerate(zip(trace["spacecraft"], tolerance, strict=True)):
            state = fr["mode"][s][k]
            x0, y0 = (14 + 114 * s) * ss, 456 * ss
            dr.rectangle([x0, y0, x0 + 110 * ss, y0 + 46 * ss], fill=BOX,
                         outline=MODE_COLOURS[state], width=round(1.5 * ss))  # fmt: skip
            dr.text((x0 + 8 * ss, y0 + 5 * ss), f"{name}: {tol:g} pfu", font=_font(15), fill=TEXT)
            dr.text((x0 + 8 * ss, y0 + 23 * ss), state.replace("_", " ").capitalize(),
                    font=_font(16, True), fill=MODE_COLOURS[state])  # fmt: skip
        for row, note in enumerate(notes):
            dr.text((left, (508 + 19 * row) * ss), note, font=_font(15), fill=TEXT)
        return im.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    return draw


def still(trace: dict[str, Any], out: Path | None = None) -> Image.Image:
    """Four sample frames on one sheet, for a check by eye and as the source of the palette."""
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


def _palette(sheet: Image.Image) -> Image.Image:
    """One palette for the whole clip, so that colours do not flicker between frames."""
    base = sheet.quantize(44, method=Image.Quantize.MEDIANCUT).getpalette() or []
    solid = [*MODE_COLOURS.values(), WHITE, ALERT, TEXT, BOX, SPACE]
    edge = [tuple((u + w) // 2 for u, w in zip(c, BOX, strict=True))
            for c in MODE_COLOURS.values()]  # fmt: skip
    lines: list[Colour] = [(110, 135, 161), (187, 92, 95), (84, 108, 135)]
    tones = [tuple(int(u * z) for u in c) for c in (CAP, CAP_STORM, SEA, *lines)
             for z in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)]  # fmt: skip
    values = base[: 44 * 3] + [u for c in [*solid, *edge, *tones] for u in c]
    pal = Image.new("P", (1, 1))
    pal.putpalette(values + values[:3] * (256 - len(values) // 3))
    return pal


def render(trace: dict[str, Any], out: Path, fps: int = FPS) -> int:
    """Write the GIF; returns the number of frames."""
    draw = build(trace)
    pal = _palette(still(trace))
    frames = [draw(float(x)).quantize(palette=pal, dither=Image.Dither.NONE)
              for x in frame_times()]  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=round(1000 / fps),
                   loop=0, optimize=True, disposal=1)  # fmt: skip
    return len(frames)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trace", type=Path, default=TRACE)
    ap.add_argument("--out", type=Path, default=GIF)
    ap.add_argument("--still", type=Path, default=None, help="write four sample frames instead")
    args = ap.parse_args()
    trace = load(args.trace)
    if args.still is not None:
        still(trace, args.still)
    else:
        n = render(trace, args.out)
        print(f"{n} frames, {args.out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
