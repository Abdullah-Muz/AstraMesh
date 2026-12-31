"""What the learned edge of DL-255 sees in the storm of May 2024: a picture and an animation.

*Map:* the chance that the frozen model gives of meeting 10 pfu or more, at the height of the polar
satellites, from the inputs known at that time. Blue: where the learned rule stops work (chance of
1 %, at least 3 deg below the modelled edge). Amber: where today's rule does (5 deg in the dipole).
Both before their guard time. Grey: 8 deg and more beyond the modelled edge the learned rule is
closed without asking the model, so no chance is drawn there. *Dots:* what the polar satellites
measured in the last 50 min; counts that look like electrons are marked; the study left them out.
*Tree:* the top of the first of the 250 trees as it is in the file, with the way of one satellite
through it.

The storm is one of the 14 on which the model was tested once (DL-256). Nothing is chosen here.

    uv run python scripts/figures/make_model_view.py --still <png> --at 2024-05-11T09:10
    uv run --group viz python scripts/figures/make_model_view.py --frames <dir> --workers 4
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
from functools import cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_model as em
import edge_samples as es
import make_console as mc
import make_globe as mg
import polar_cutoff_check as polar
import recent_storms as rs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.forecast.replay import StormSeries

STORM = "20240508"
START = dt.datetime(2024, 5, 10, 13, 30, tzinfo=dt.UTC)
STOP = dt.datetime(2024, 5, 11, 20, 0, tzinfo=dt.UTC)
STEP_S, FPS, HOLD = 300, 24, 72
WIDTH, HEIGHT, Z = 1920, 1080, 2
CENTRE, RADIUS, SOUTH = (560, 566), 440, 38.0  # of the map; its southern rim
DOWN_LON = -80.0  # the meridian that points down
CELLS = 340
TRAIL_S = 3000
SATELLITES = {"m01": "MetOp-B", "m03": "MetOp-C", "n18": "NOAA-18", "n19": "NOAA-19"}
UNCLEAR: mg.Colour = (178, 140, 226)
CORE: mg.Colour = (58, 65, 80)
LEARNED: mg.Colour = (60, 159, 232)
TODAY: mg.Colour = (212, 146, 44)
HEAT = ((14, 19, 28), (64, 22, 34), (128, 32, 42), (190, 50, 50), (226, 86, 66), (246, 134, 104))
#: LEARNED_EDGE.md; a test compares them with its tables
RESULT = (
    ("Danger missed", "0 s", "of 369 h, protons"),
    ("Storm time free to work", "49.0%", "fixed distance: 44.5%"),
    ("Science gained", "+0.9", "points: too little"),
)
TREE_BOX = (1130, 420, 1880, 782)


def colour(p: np.ndarray) -> np.ndarray:
    """One hue, dark to light; even steps in the square root, so that small chances show."""
    u = np.sqrt(np.clip(p, 0, 1)) * (len(HEAT) - 1)
    return np.stack([np.interp(u, range(len(HEAT)), [h[i] for h in HEAT]) for i in range(3)], -1)


def on_map(lat: Any, lon: Any) -> tuple[Any, Any]:
    r = (90.0 - np.asarray(lat)) / (90.0 - SOUTH) * RADIUS
    a = np.radians(np.asarray(lon) - DOWN_LON)
    return CENTRE[0] + r * np.sin(a), CENTRE[1] + r * np.cos(a)


class View:
    def __init__(self, measured: bool = True) -> None:
        facts = rs.storms()[STORM]
        self.ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
        self.model = em.frozen()
        self.tracks = {}
        for sat, names in rs.files(STORM).items() if measured else ():
            if sat in SATELLITES:
                d = es.samples(facts, [rs.DATA / n for n in names], rs.read_own)
                near = (d["t"] > START.timestamp() - TRAIL_S) & (d["t"] < STOP.timestamp())
                self.tracks[sat] = {k: v[near & (d["lat"] > SOUTH)] for k, v in d.items()}
        axis = (np.arange(CELLS) + 0.5) / CELLS * 2 - 1
        x, y = np.meshgrid(axis, axis)
        r = np.hypot(x, y)
        self.inside = r <= 1
        lat = 90.0 - r[self.inside] * (90.0 - SOUTH)
        lon = np.degrees(np.arctan2(x, y))[self.inside] + DOWN_LON
        self.lat, self.lon = lat, (lon + 180.0) % 360.0 - 180.0
        t0 = self.ser.start_ns / 1e9
        self.field = es.grid(decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC))).at(
            self.lat, self.lon)  # fmt: skip
        self.dipole = polar.invariant_lat({"lat": self.lat, "lon": self.lon}, t0)
        shapes = json.loads(mg.LAND.read_text())["polygons"]
        self.land = [np.array(ring, dtype=float) for shape in shapes for ring in shape]
        self.fonts: dict[tuple[float, str], ImageFont.FreeTypeFont] = {}

    def text(self, d: ImageDraw.ImageDraw, at: tuple[float, float], text: str, size: float,
             hue: Any = mc.TEXT, face: str = mc.REGULAR, anchor: str = "la") -> None:  # fmt: skip
        if (size, face) not in self.fonts:
            self.fonts[size, face] = ImageFont.truetype(str(mc.ASSETS / f"{face}.ttf"),
                                                        round(size * Z))  # fmt: skip
        d.text((at[0] * Z, at[1] * Z), text, font=self.fonts[size, face], fill=hue, anchor=anchor)

    def known(self, t: float, n: int) -> dict[str, np.ndarray]:
        out = es.known(self.ser, np.full(n, t))
        sym = polar.lookup(self.ser.sym_h_nt, self.ser, np.full(n, t), self.ser.latency_ns / 1e9)
        out["seen"] = polar.cutoffs(sym)
        return out

    def chances(self, t: float) -> tuple[np.ndarray, ...]:
        """On the cells of the map: the model's chance, where each rule stops work, and the core."""
        n = len(self.lat)
        d = {"lat": self.lat, "lon": self.lon, **self.known(t, n),
             "mlt": es.local_time(np.full(n, t), self.lat, self.lon)}  # fmt: skip
        lam = {"field": self.field, "dipole": self.dipole}
        p = em.chances(self.model.chance, d, lam, np.arange(n))
        c = em.CHOSEN
        learned = (p >= c.chance) | (self.field - d["seen"] >= -c.cap_deg)
        core = self.field - d["seen"] >= em.NEAR[1]
        return p, learned, self.dipole >= d["seen"] - 5.0, core

    def grid(self, x: np.ndarray, fill: float) -> np.ndarray:
        out = np.full((CELLS, CELLS), fill)
        out[self.inside] = x
        return out

    def map(self, im: Image.Image, t: float) -> None:
        p, learned, today, core = self.chances(t)
        side = 2 * RADIUS * Z
        size = (side, side)
        asked = self.grid((~core).astype(float), 0.0)  # smooth the cells, but not across its rim
        near = gaussian_filter(asked, 1.2)
        even = gaussian_filter(self.grid(p, 0.0) * asked, 1.2) / np.maximum(near, 1e-3)
        small = Image.fromarray(even.astype(np.float32))
        smooth = np.asarray(small.resize(size, Image.Resampling.BICUBIC))
        soft = gaussian_filter(self.grid(core.astype(float), 0.0), 0.8).astype(np.float32)
        shut = Image.fromarray(soft).resize(size, Image.Resampling.BICUBIC)
        dim = np.clip((np.asarray(shut) - 0.5) * 8 + 0.5, 0, 1)[..., None]
        ink = colour(smooth) * (1 - dim) + np.array(CORE) * dim
        paint = Image.fromarray(np.clip(ink, 0, 255).astype(np.uint8))
        disc = Image.new("L", size)
        ImageDraw.Draw(disc).ellipse([0, 0, side - 1, side - 1], fill=255)
        corner = ((CENTRE[0] - RADIUS) * Z, (CENTRE[1] - RADIUS) * Z)
        im.paste(paint, corner, disc)
        d = ImageDraw.Draw(im)
        for lat in (40, 50, 60, 70, 80):
            r = (90 - lat) / (90 - SOUTH) * RADIUS * Z
            c = (CENTRE[0] * Z, CENTRE[1] * Z)
            d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(70, 80, 98), width=Z)
        for ring in self.land:
            x, y = on_map(ring[:, 1], ring[:, 0])
            keep = ring[:, 1] > SOUTH
            for i in range(len(x) - 1):
                if keep[i] and keep[i + 1]:
                    d.line([x[i] * Z, y[i] * Z, x[i + 1] * Z, y[i + 1] * Z],
                           fill=(222, 226, 234), width=round(1.2 * Z))  # fmt: skip
        d.ellipse([corner[0], corner[1], corner[0] + side, corner[1] + side], outline=mc.EDGE,
                  width=2 * Z)  # fmt: skip
        self.rim(d, today, TODAY, True)
        self.rim(d, learned, LEARNED, False)

    def rim(self, d: ImageDraw.ImageDraw, shut: np.ndarray, hue: mg.Colour, dashed: bool) -> None:
        """The outer edge of a closed area, by bearing from the pole."""
        g = self.grid(shut.astype(float), 0.0) > 0.5
        points = []
        for a in np.arange(0, 360, 1.0):
            r = np.arange(0, 1, 0.5 / CELLS)
            x = ((r * math.sin(math.radians(a)) + 1) / 2 * CELLS).astype(int)
            y = ((r * math.cos(math.radians(a)) + 1) / 2 * CELLS).astype(int)
            hit = np.flatnonzero(g[np.clip(y, 0, CELLS - 1), np.clip(x, 0, CELLS - 1)])
            points.append(r[hit[-1]] if len(hit) else np.nan)
        r = np.array(points)
        if np.isnan(r).any():
            return
        k = np.ones(9) / 9
        r = np.convolve(np.concatenate([r[-4:], r, r[:4]]), k, "valid") * RADIUS
        a = np.radians(np.arange(0, 361, 1.0))
        r = np.append(r, r[0])
        x, y = CENTRE[0] + r * np.sin(a), CENTRE[1] + r * np.cos(a)
        line = np.column_stack([x, y]) * Z
        for wide, ink in ((6.4, (14, 19, 28)), (3.4, hue)):  # a dark rim, to be seen on the red
            for i in range(360):
                if not dashed or i % 6 < 4:
                    d.line([*line[i], *line[i + 1]], fill=ink, width=round(wide * Z))

    def dots(self, d: ImageDraw.ImageDraw, t: float) -> None:
        for sat, s in self.tracks.items():
            now = np.flatnonzero((s["t"] <= t) & (s["t"] > t - TRAIL_S) & s["use"])
            for i in now[::2]:
                x, y = (float(v) for v in on_map(s["lat"][i], s["lon"][i]))
                hot, r = s["pfu"][i] >= em.HOT_PFU, 4.6
                if hot and s["electrons"][i]:
                    r = 3.2
                    box = [(x - r) * Z, (y - r) * Z, (x + r) * Z, (y + r) * Z]
                    d.ellipse(box, fill=UNCLEAR, outline=(20, 20, 26), width=Z)
                    continue
                box = [(x - r) * Z, (y - r) * Z, (x + r) * Z, (y + r) * Z]
                if hot:
                    d.ellipse(box, fill=mc.WHITE, outline=(20, 20, 26), width=Z)
                else:
                    d.ellipse(box, fill=(20, 26, 36), outline=(170, 182, 200), width=round(1.4 * Z))
            if len(now) and t - s["t"][now[-1]] < 120:
                x, y = (float(v) for v in on_map(s["lat"][now[-1]], s["lon"][now[-1]]))
                if (x - CENTRE[0]) ** 2 + (y - CENTRE[1]) ** 2 < (RADIUS - 8) ** 2:
                    r = 11
                    d.ellipse([(x - r) * Z, (y - r) * Z, (x + r) * Z, (y + r) * Z],
                              outline=mc.WHITE, width=3 * Z)  # fmt: skip
                    d.rounded_rectangle([(x + 17) * Z, (y - 13) * Z, (x + 104) * Z, (y + 13) * Z],
                                        radius=5 * Z, fill=(14, 19, 28))  # fmt: skip
                    self.text(d, (x + 24, y), SATELLITES[sat], 17, mc.WHITE, mc.SEMI, "lm")

    def guide(self, t: float) -> dict[str, Any] | None:
        """The newest sample of a satellite on the map: the one nearest to the edge."""
        found = []
        for sat, s in self.tracks.items():
            now = np.flatnonzero((s["t"] <= t) & (s["t"] > t - 120) & s["use"])
            if len(now):
                pick = now[-1:]
                x = em.table(s, s, pick)[0]
                found.append({
                    "x": x, "name": SATELLITES[sat], "pfu": float(s["pfu"][pick[0]]),
                    "unclear": bool(s["electrons"][pick[0]] and s["pfu"][pick[0]] >= em.HOT_PFU),
                    "chance": float(em.chances(self.model.chance, s, s, pick)[0]),
                })  # fmt: skip
        return min(found, key=lambda g: abs(g["x"][0]), default=None)

    def tree(self, d: ImageDraw.ImageDraw, g: dict[str, Any] | None) -> None:
        """The first tree down to its third question."""
        m, x0, x1, y0 = self.model, TREE_BOX[0] + 26, TREE_BOX[2] - 26, TREE_BOX[1] + 82

        def draw(k: int, depth: int, at: int, lit: bool) -> None:
            wide = (x1 - x0) / 2**depth
            x, y = x0 + wide * (at + 0.5), y0 + 70 * depth
            name = em.FEATURES[m.feature[k]] if m.feature[k] >= 0 else ""
            half = (124, 112, 86, 40)[depth]
            if depth < 3 and name:
                low = bool(g is not None and g["x"][m.feature[k]] <= m.threshold[k])
                for side, (child, way) in enumerate(((m.left[k], low), (m.right[k], not low))):
                    cx = x0 + wide / 2 * (2 * at + side + 0.5)
                    on = lit and way and g is not None
                    end = (y + 70 - (19 if depth < 2 else 9)) * Z
                    d.line([x * Z, (y + 19) * Z, cx * Z, end], width=(4 if on else 2) * Z,
                           fill=mc.WHITE if on else (66, 78, 98))  # fmt: skip
                    draw(int(child), depth + 1, 2 * at + side, lit and way)
            hue = mc.WHITE if lit and g is not None else (92, 106, 128)
            if depth == 3 or not name:
                r = 8
                d.ellipse([(x - r) * Z, (y - r) * Z, (x + r) * Z, (y + r) * Z], fill=hue)
                return
            d.rounded_rectangle([(x - half) * Z, (y - 19) * Z, (x + half) * Z, (y + 19) * Z],
                                radius=7 * Z, fill=mc.PANEL, outline=hue, width=2 * Z)  # fmt: skip
            v = float(m.threshold[k])
            near = f"within {-v:.1f}° of the edge?" if v < 0 else f"{v:.1f}° past the edge?"
            words = {"log_flux_10": f"over {10**v:,.0f} pfu?", "below_field": near}[name]
            self.text(d, (x, y), words, (18, 17, 14)[depth], mc.TEXT, mc.REGULAR, "mm")

        draw(int(m.root[0]), 0, 0, True)

    def panel(self, d: ImageDraw.ImageDraw, box: tuple[int, int, int, int], step: str,
              title: str) -> None:  # fmt: skip
        d.rectangle([v * Z for v in box], fill=mc.PANEL, outline=mc.EDGE, width=Z)
        self.text(d, (box[0] + 22, box[1] + 14), step, 28, LEARNED, mc.SEMI)
        self.text(d, (box[0] + 48, box[1] + 14), title, 28, mc.WHITE, mc.SEMI)

    def scene(self, t: float) -> Image.Image:
        im = Image.new("RGB", (WIDTH * Z, HEIGHT * Z), mc.BG)
        d = ImageDraw.Draw(im)
        self.text(d, (24, 18), "What the machine learning model sees in a solar storm", 38,
                  mc.WHITE, mc.SEMI)  # fmt: skip
        when = dt.datetime.fromtimestamp(t, dt.UTC)
        self.text(d, (1896, 22), f"{when:%d %b %Y  %H:%M} UTC".upper(), 30, mc.WHITE,
                  mc.MONO_MEDIUM, "ra")  # fmt: skip
        d.rectangle([20 * Z, 80 * Z, 1100 * Z, 1040 * Z], fill=mc.PANEL, outline=mc.EDGE, width=Z)
        self.map(im, t)
        self.dots(d, t)
        self.text(d, (40, 94), "Chance of dangerous", 24, mc.TEXT, mc.SEMI)
        self.text(d, (40, 124), "radiation, seen from", 24, mc.TEXT, mc.SEMI)
        self.text(d, (40, 154), "above the North Pole", 24, mc.TEXT, mc.SEMI)
        self.legend(im, d)
        k = {n: float(v[0]) for n, v in self.known(t, 1).items()}
        self.panel(d, (1120, 80, 1900, 398), "1", "It reads the storm and the place")
        cells = (("Protons now", f"{10 ** k['log_flux']:.0f} pfu"),
                 ("Magnetic storm", f"{k['sym']:.0f} nT"),
                 ("Lowest in 24 hours", f"{k['sym_min_24h']:.0f} nT"))  # fmt: skip
        for q, (name, value) in enumerate(cells):
            self.text(d, (1144 + 252 * q, 142), name, 21, mc.MUTED)
            self.text(d, (1144 + 252 * q, 168), value, 42, mc.WHITE, mc.SEMI)
        for q, line in enumerate((
            "The lower the magnetic reading, the further the danger spreads. In all it",
            "takes 18 inputs: also how both changed in the last hours, how close the",
            "place is to the usual edge of the danger zone, and the local time there.",
            "Storm readings are 10 minutes old, as they would reach a satellite.",
        )):  # fmt: skip
            self.text(d, (1144, 246 + 32 * q), line, 22, mc.TEXT)
        self.panel(d, (1120, 410, 1900, 782), "2", "250 small decision trees add up their votes")
        g = self.guide(t)
        asked = g is not None and em.NEAR[0] < g["x"][0] < em.NEAR[1]
        self.tree(d, g if asked else None)
        self.text(d, (1144, 744), "Top of tree 1. Left: no, right: yes.", 19, mc.MUTED)
        if g is not None:
            chance = "under 1%" if g["chance"] < 0.01 else f"{g['chance']:.0%}"
            found = "reading unclear" if g["unclear"] else f"measured {g['pfu']:.0f} pfu"
            says = f"{g['name']}: chance {chance}, {found}"
            if not asked:
                says = f"{g['name']}: not asked here, {found}"
            self.text(d, (1880, 742), says, 21, mc.WHITE, mc.SEMI, "ra")
        self.panel(d, (1120, 794, 1900, 1040), "3", "Is it better than a fixed safety distance?")
        for q, (name, value, more) in enumerate(RESULT):
            x = 1144 + 252 * q
            self.text(d, (x, 850), name, 20, mc.MUTED)
            self.text(d, (x, 874), value, 46, mc.WHITE, mc.SEMI)
            self.text(d, (x, 934), more, 20, mc.TEXT)
        words = "Tested on 14 storms it had not seen. Left out: small gain, and electrons got in."
        self.text(d, (1144, 986), words, 20, mc.TEXT)
        self.text(d, (22, 1050), "Storm: NOAA GOES, NASA OMNI. Dots: NOAA and MetOp polar "
                  "satellites, about 830 km up. Model: gradient boosted trees, trained on 102 "
                  "storms of 1998 to 2014. Danger: 10 pfu or more.", 17, mc.MUTED)  # fmt: skip
        return im.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    def legend(self, im: Image.Image, d: ImageDraw.ImageDraw) -> None:
        x, y, w = 40, 942, 210
        self.text(d, (x, y - 30), "Chance given by the model", 19, mc.MUTED)
        bar = colour(np.linspace(0, 1, w * Z) ** 2)[None].repeat(16 * Z, axis=0)
        im.paste(Image.fromarray(np.clip(bar, 0, 255).astype(np.uint8)), (x * Z, y * Z))
        for p in (0.0, 0.1, 0.5, 1.0):
            at = x + w * math.sqrt(p)
            self.text(d, (at, y + 21), f"{p:.0%}", 17, mc.MUTED, mc.REGULAR, "ma")
        x, y = 830, 100
        for q, (hue, words) in enumerate(((LEARNED, "Model stops work here"),
                                          (TODAY, "Fixed distance stops here"))):  # fmt: skip
            for part in range(4) if hue == TODAY else (0,):
                a = x + 10 * part
                d.line([a * Z, (y + 30 * q) * Z, (a + (6 if hue == TODAY else 36)) * Z,
                        (y + 30 * q) * Z], fill=hue, width=round(3.4 * Z))  # fmt: skip
            self.text(d, (x + 46, y + 30 * q), words, 17, mc.TEXT, mc.REGULAR, "lm")
        self.text(d, (x + 46, y + 60), "Always off, model not asked", 17, mc.TEXT, mc.REGULAR, "lm")
        d.rectangle([(x + 6) * Z, (y + 52) * Z, (x + 30) * Z, (y + 68) * Z], fill=CORE)
        x, y = 884, 948
        self.text(d, (x - 8, y - 32), "Measured, last 50 min", 19, mc.MUTED)
        rim = (170, 182, 200)
        for q, (r, ink, edge, words) in enumerate((
            (5.5, mc.WHITE, (20, 20, 26), "danger"), (5.5, (20, 26, 36), rim, "safe"),
            (3.8, UNCLEAR, (20, 20, 26), "unclear: electrons"),
        )):  # fmt: skip
            a, b = x, y + 28 * q + 6
            d.ellipse([(a - r) * Z, (b - r) * Z, (a + r) * Z, (b + r) * Z], fill=ink, outline=edge,
                      width=round(1.4 * Z))  # fmt: skip
            self.text(d, (a + 16, b), words, 19, mc.TEXT, mc.REGULAR, "lm")


@cache
def view() -> View:
    return View()


def moments() -> list[float]:
    n = int((STOP - START).total_seconds()) // STEP_S
    return [START.timestamp() + STEP_S * i for i in range(n + 1)]


def render(job: tuple[Path, int]) -> int:
    folder, n = job
    path = folder / f"{n:04d}.png"
    if not path.exists():
        part = path.with_suffix(".part")
        view().scene(moments()[n]).save(part, "PNG", compress_level=2)
        part.rename(path)
    return n


def write(folder: Path, mp4: Path, gif: Path) -> None:
    import imageio_ffmpeg

    n = len(moments())
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-framerate", str(FPS), "-i",
         str(folder / "%04d.png"), "-vf", f"tpad=stop_mode=clone:stop={HOLD}", "-c:v", "libx264",
         "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         str(mp4)], check=True)  # fmt: skip
    pictures = [Image.open(folder / f"{i:04d}.png").resize((960, 540), Image.Resampling.LANCZOS)
                for i in range(0, n, 4)]  # fmt: skip
    sample = pictures[2 * len(pictures) // 3].copy()  # with the thin lines' colours made sure of
    for q, hue in enumerate((LEARNED, TODAY, UNCLEAR, mc.WHITE)):
        sample.paste(hue, (0, 60 * q, 120, 60 * q + 60))
    palette = sample.quantize(192, dither=Image.Dither.NONE)
    flat = [x.quantize(palette=palette, dither=Image.Dither.NONE) for x in pictures]
    flat[0].save(gif, save_all=True, append_images=flat[1:], loop=0, optimize=True,
                 duration=[140] * (len(flat) - 1) + [2500])  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--still", type=Path)
    ap.add_argument("--at", default="2024-05-11T09:10")
    ap.add_argument("--frames", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mp4", type=Path, default=mg.ROOT / "docs/media/learned_edge_may_2024.mp4")
    ap.add_argument("--gif", type=Path, default=mg.ROOT / "docs/media/learned_edge_may_2024.gif")
    args = ap.parse_args()
    if args.still:
        t = dt.datetime.fromisoformat(args.at).replace(tzinfo=dt.UTC).timestamp()
        view().scene(t).save(args.still)
    if args.frames:
        args.frames.mkdir(parents=True, exist_ok=True)
        with Pool(args.workers) as pool:
            for _ in pool.imap_unordered(render, [(args.frames, i) for i in range(len(moments()))]):
                pass
        write(args.frames, args.mp4, args.gif)


if __name__ == "__main__":
    main()
