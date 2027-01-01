"""Real stars, the Milky Way and an illustrative aurora behind and around the drawn Earth.

Stars: Yale Bright Star Catalogue, 5th edition (positions J2000, magnitudes, colours). Milky Way:
NASA/Goddard Scientific Visualization Studio, Deep Star Maps 2020. Both are turned to the axes in
which the videos draw the orbit, so the sky behind the Earth is the one that was there, to about
half a degree: precession since 2000 is left out. The aurora is not measured: a band a little
poleward of the edge that storm protons reach, where it is night.
"""

from __future__ import annotations

import datetime as dt
import gzip
import math
import subprocess
from itertools import pairwise
from pathlib import Path
from typing import Any

import make_globe as mg
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

FOLDER = mg.ROOT / "data/raw/space"
MILKY_WAY = (4096, 2048)
TILT = 30.0  # degrees of sky from the middle of a picture to its upper edge
AURORA_DEG, RAYS = 3.2, 900


def sidereal_rad(when: dt.datetime) -> float:
    """Greenwich mean sidereal time."""
    j2000 = dt.datetime(2000, 1, 1, 12, tzinfo=dt.UTC)
    days = (when.astimezone(dt.UTC) - j2000).total_seconds() / 86400
    return math.radians((280.46061837 + 360.98564736629 * days) % 360.0)


def catalogue(path: Path) -> tuple[mg.Array, mg.Array, mg.Array]:
    """Right ascension and declination (rad), magnitude and B-V of every star that has them."""
    place, mag, hue = [], [], []
    with gzip.open(path, "rt", encoding="ascii", errors="replace") as f:
        for s in f:
            if not s[75:77].strip() or not s[102:107].strip():
                continue
            ra = int(s[75:77]) + int(s[77:79]) / 60 + float(s[79:83]) / 3600
            dec = int(s[84:86]) + int(s[86:88]) / 60 + int(s[88:90]) / 3600
            place.append((math.radians(15 * ra), math.radians(-dec if s[83] == "-" else dec)))
            mag.append(float(s[102:107]))
            hue.append(float(s[109:114]) if s[109:114].strip() else 0.4)
    return np.array(place), np.array(mag), np.array(hue)


def milky_way(path: Path) -> mg.Array:
    """Brightness of the map, 0 to 1, with declination +90 first and right ascension to the left."""
    import imageio_ffmpeg

    raw = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "rawvideo",
         "-pix_fmt", "gbrpf32le", "-"], check=True, capture_output=True).stdout  # fmt: skip
    w, h = MILKY_WAY
    green, blue, red = np.frombuffer(raw, dtype="<f4").reshape(3, h, w)
    rgb = np.clip(np.stack([red, green, blue], axis=2), 0, None)
    rgb = gaussian_filter(rgb, (3, 3, 0), mode=("nearest", "wrap", "nearest"))
    return np.clip(rgb / np.percentile(rgb.max(axis=2), 99.99), 0, 1) ** 0.72


class Sky:
    def __init__(self, epoch: dt.datetime, folder: Path = FOLDER) -> None:
        place, self.mag, hue = catalogue(folder / "bsc5.dat.gz")
        self.turn = sidereal_rad(epoch)
        lon, dec = place[:, 0] - self.turn, place[:, 1]
        self.v = np.stack([np.cos(dec) * np.cos(lon), np.cos(dec) * np.sin(lon), np.sin(dec)], 1)
        u = np.clip((hue + 0.1) / 1.6, 0, 1)[:, None]  # blue to orange, softened
        self.colour = (1 - u) * np.array([190, 210, 255.0]) + u * np.array([255, 205, 160.0])
        store = folder / "milkyway.npy"
        if not store.exists():
            np.save(store, milky_way(folder / "milkyway.exr").astype(np.float16))
        self.band = np.load(store)[::2, ::2].astype(np.float32)

    def picture(self, axes: tuple[mg.Array, mg.Array, mg.Array], shape: tuple[int, int],
                middle: tuple[float, float], light: float = 1.0) -> mg.Array:  # fmt: skip
        """What a camera sees past the Earth: ``shape`` (height, width), its axis at ``middle``."""
        right, up, towards = axes
        h, w = shape
        scale = math.tan(math.radians(TILT)) / (h / 2)
        step = 4  # the glow is smooth: drawn small and enlarged
        x = (np.arange(0, w + step, step) - middle[0]) * scale
        y = (middle[1] - np.arange(0, h + step, step)) * scale
        v = x[None, :, None] * right + y[:, None, None] * up - towards
        v = v / np.linalg.norm(v, axis=2, keepdims=True)
        ra = np.degrees(np.arctan2(v[..., 1], v[..., 0]) + self.turn)
        rows, columns = self.band.shape[:2]
        i = (90 - np.degrees(np.arcsin(np.clip(v[..., 2], -1, 1)))) / 180 * rows - 0.5
        j = ((180 - ra) % 360) / 360 * columns - 0.5
        glow = np.stack([map_coordinates(self.band[..., c], [i, j], order=1, mode="grid-wrap")
                         for c in range(3)], axis=2)  # fmt: skip
        small = Image.fromarray(
            np.clip(glow * np.array([72, 82, 112]) * light, 0, 255).astype(np.uint8)
        )
        full = small.resize((small.width * step, small.height * step), Image.Resampling.BICUBIC)
        out: mg.Array = np.asarray(full, dtype=float)[:h, :w] + np.array([3.0, 5.0, 11.0])
        ahead = -(self.v @ towards)
        seen = ahead > 0.2
        px = middle[0] + (self.v[seen] @ right) / ahead[seen] / scale
        py = middle[1] - (self.v[seen] @ up) / ahead[seen] / scale
        r = 7
        grid = np.arange(-r, r + 1)
        for a, b, m, hue in zip(px, py, self.mag[seen], self.colour[seen], strict=True):
            p, q = round(float(a)), round(float(b))
            if not (r <= p < w - r and r <= q < h - r):
                continue
            wide = float(np.interp(m, [-1, 2, 6], [2.8, 1.7, 1.05]))
            peak = float(np.interp(m, [-1, 2, 4, 6.5], [1.6, 1.2, 0.75, 0.22])) * light
            spot = np.exp(-((grid[None, :] + p - a) ** 2 + (grid[:, None] + q - b) ** 2)
                          / (2 * wide**2))  # fmt: skip
            out[q - r : q + r + 1, p - r : p + r + 1] += peak * spot[..., None] * hue
        return np.clip(out, 0, 255)


def aurora(earth: Any, dipole: tuple[mg.Array, mg.Array, mg.Array], x: float, cutoff: float,
           sun: mg.Array, power: float) -> Image.Image:  # fmt: skip
    """Illustrative rays above a band just poleward of the edge of the protons, where it is dark."""
    layer = Image.new("RGB", (earth.rho.shape[1], earth.rho.shape[0]))
    d = ImageDraw.Draw(layer)
    a = mg.EARTH_RATE_RAD_S * x
    c, s = math.cos(a), math.sin(a)
    rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    axis, e1, e2 = dipole
    stops = ((1.010, (70, 255, 150)), (1.022, (50, 215, 130)), (1.038, (64, 110, 130)),
             (1.056, (92, 40, 96)), (1.078, (0, 0, 0)))  # fmt: skip
    for side in (1, -1):
        for n in range(RAYS):
            t = 2 * math.pi * n / RAYS
            wave = 1.1 * math.sin(5 * t + x / 2600) + 0.6 * math.sin(13 * t - x / 1700)
            lam = math.radians(cutoff + AURORA_DEG + wave)
            v = rot @ (math.cos(lam) * (math.cos(t) * e1 + math.sin(t) * e2)
                       + side * math.sin(lam) * axis)  # fmt: skip
            night = min(max((0.08 - float(v @ sun)) / 0.3, 0.0), 1.0)
            ripple = 0.5 + 0.5 * math.sin(31 * t + x / 900) * math.sin(7 * t - x / 2100)
            bright = power * night * (0.25 + 0.75 * ripple)
            if bright < 0.03:
                continue
            points = [earth.project(r * v) for r, _ in stops]
            for (p, q), (_, hue) in zip(pairwise(points), stops, strict=False):
                if earth.visible(p) and earth.visible(q):
                    d.line([p[:2], q[:2]], fill=tuple(round(bright * h) for h in hue), width=5)
    return layer
