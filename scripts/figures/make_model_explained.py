"""How the learned edge of DL-255 decides, on one page: inputs, what counts, trees, output.

*1:* the 18 inputs of one reading of a polar satellite in the storm of May 2024. *2:* how much each
counts: the rise of the log loss if it is shuffled (``edge_inputs.py``). *3:* the 250 trees with
their votes on this reading; a bright thread is an input that the tree asked. *4:* the votes added
up and turned into a chance, the rule, and what the satellite measured. *Surfaces:* the model's
chance for made-up readings that hold steady, with a calm and a stormy magnetic field.

    uv run python scripts/figures/make_model_explained.py --samples <npz> --still <png>
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache, cached_property
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_model as em
import make_console as mc
import make_model_art as ma
import make_model_view as mv
import polar_cutoff_check as polar

W, H = ma.W, ma.H
WEIGHTS = mv.mg.ROOT / "docs/results/learned_edge_inputs.json"
AT, SAT = dt.datetime(2024, 5, 11, 7, 14, 55, tzinfo=dt.UTC), "m01"
HUES = dict(zip(ma.GROUPS, ma.HUES, strict=True))
DANGER, SAFE = np.array([1.0, 0.45, 0.16]), np.array([0.30, 0.62, 1.0])
CALM, STORM = np.array([0.33, 0.68, 0.92]), np.array([1.0, 0.62, 0.22])
ORDER = ("Distance to the edge", "Protons", "Magnetic storm", "Place and time")
NAMES = {
    "below_field": "Past the usual edge", "below_dipole": "Past it, simpler map",
    "field": "Magnetic latitude", "seen": "Latitude of the edge",
    "log_flux_10": "Protons now", "log_flux_3h": "Change in 3 hours",
    "log_flux_max_12h": "Most in 12 hours", "sym": "Storm strength now",
    "sym_1h": "Change in 1 hour", "sym_3h": "Change in 3 hours",
    "sym_min_6h": "Strongest in 6 hours", "sym_min_24h": "Strongest in 24 hours",
    "ae_1h": "Aurora activity, 1 hour", "ae_6h": "Aurora activity, 6 hours",
    "south": "Hemisphere", "lon": "Longitude", "mlt_sin": "Dawn or dusk side",
    "mlt_cos": "Night or day side",
}  # fmt: skip
NAME_X, VALUE_X, BAR_X, BAR_W = 48, 398, 430, 150
TREE_X, TREE_Y, TREE_W, TREE_H = 850, 206, 190, 740
OUT = (1310, 306)
RING = (96.0, 12.0)  # its inner radius and its width
BOX = np.array([3.6, 3.0, 2.5])
LAT, FLUX = (46.0, 72.0), (0.0, 3.5)  # degrees; decades of pfu
NET = (110, 90)
PASS = (dt.datetime(2024, 5, 11, 7, 11, 11, tzinfo=dt.UTC),
        dt.datetime(2024, 5, 11, 7, 15, 27, tzinfo=dt.UTC))  # fmt: skip
BETWEEN, FPS = 40, 24  # frames from one reading to the next
START = dict(zip(ORDER, (0.0, 0.065, 0.13, 0.195), strict=True))  # each colour in its turn
TRAVEL, REACH, LAND = 0.27, 0.45, 0.86  # parts of a beat; at the first trees, at the output
SYM = (0.0, -300.0)
AE = (60.0, 900.0)


def flat(p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return p[..., 0], p[..., 1], p[..., 2]


class Corner:
    """The view of the surfaces, in the lower right."""

    def __init__(self, turn: float = 38.0) -> None:
        self.turn, self.tilt, self.away = math.radians(turn), math.radians(23), 14.0

    def __call__(self, p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        q = p - np.array([0.0, 0.0, 1.0])
        right = q[..., 0] * math.cos(self.turn) + q[..., 1] * math.sin(self.turn)
        ahead = -q[..., 0] * math.sin(self.turn) + q[..., 1] * math.cos(self.turn)
        depth = self.away + ahead * math.cos(self.tilt) - q[..., 2] * math.sin(self.tilt)
        up = ahead * math.sin(self.tilt) + q[..., 2] * math.cos(self.tilt)
        k = 1010.0 / np.maximum(depth, 0.5)
        return 1515 + right * k, 755 - up * k, depth


def learned(model: em.Forest, sym: float, ae: float) -> np.ndarray:
    """The chance by magnetic latitude and protons, with all else steady; mean over local time."""
    lat, flux = np.meshgrid(np.linspace(*LAT, NET[0]), np.linspace(*FLUX, NET[1]), indexing="ij")
    n, seen = lat.size, float(polar.cutoffs(np.array([sym]))[0])
    out = np.zeros(n)
    hours = np.arange(0, 24, 3.0)
    for hour in hours:
        d = {k: np.full(n, v) for k, v in {
            "seen": seen, "lat": 60.0, "lon": 0.0, "mlt": hour, "sym": sym, "sym_1h": 0.0,
            "sym_3h": 0.0, "sym_min_6h": sym, "sym_min_24h": sym, "ae_1h": ae, "ae_6h": ae,
            "log_flux_3h": 0.0}.items()}  # fmt: skip
        d |= {"log_flux": flux.ravel(), "log_flux_max_12h": flux.ravel()}
        lam = {"field": lat.ravel(), "dipole": lat.ravel()}
        out += model.chance(em.table(d, lam, np.arange(n))) / len(hours)
    return out.reshape(NET)


def ease(x: Any) -> Any:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def comet(s: np.ndarray, head: np.ndarray) -> np.ndarray:
    """A pulse on its way: a sharp front and a fading tail behind it."""
    back = head - s
    tail = np.where(back >= 0, np.exp(-np.maximum(back, 0) / 0.11), np.exp(-((back / 0.015) ** 2)))
    return np.asarray(tail * np.clip((1.5 - head) / 0.5, 0, 1))


class Page:
    """``large``: the version of the short film, for a phone. The same flow with the inputs named
    by group, a larger output, and no surfaces."""

    def __init__(self, d: dict[str, np.ndarray], large: bool = False) -> None:
        self.large = large
        places = (530, 990, 232) if large else (BAR_X, TREE_X, TREE_Y)
        self.bar_x, self.tree_x, self.tree_y = places
        self.out, self.ring = ((1610, 440), (176.0, 22.0)) if large else (OUT, RING)
        self.art = ma.Art(d)
        self.d, self.model = self.art.d, self.art.model
        self.weights = json.loads(WEIGHTS.read_text())
        self.rng = np.random.default_rng(6)
        n = len(self.model.root)
        col, row = np.arange(n) % 10, np.arange(n) // 10
        jitter = self.rng.normal(0, 1.6, (n, 2))
        self.trees = np.column_stack([self.tree_x + col * TREE_W / 9,
                                      self.tree_y + 14 + row * TREE_H / 25,
                                      np.full(n, 10.0)])  # fmt: skip
        self.trees[:, :2] += jitter
        self.rows: dict[str, float] = {}
        self.heads: dict[str, float] = {}
        y = 240.0 if large else 186.0
        for g in ORDER:
            self.heads[g] = y
            y += 0 if large else 34
            names = sorted(ma.GROUPS[g], key=lambda f: -self.weights["rise"][f])
            for f in names:
                self.rows[f] = y
                y += 31
            y += 64 if large else 19
        self.group = {f: g for g, fs in ma.GROUPS.items() for f in fs}
        self.wave = self.rng.normal(0, 1, (len(self.art.tree), 2))
        self.nets = [learned(self.model, s, a) for s, a in zip(SYM, AE, strict=True)]

    # -- the flow ----------------------------------------------------------------------------
    def bar(self, f: str) -> float:
        top = max(self.weights["rise"].values())
        return max(BAR_W * float(self.weights["rise"][f]) / top, 2.0)

    def curve(self, a: np.ndarray, b: np.ndarray, bend: np.ndarray, steps: int = 520) -> np.ndarray:
        s = np.linspace(0, 1, steps)[None, :, None]
        c1, c2 = a.copy(), b.copy()
        c1[:, 0] += 0.45 * (b[:, 0] - a[:, 0]) + bend[:, 0] * 14
        c2[:, 0] -= 0.45 * (b[:, 0] - a[:, 0]) + bend[:, 1] * 14
        a, b, c1, c2 = (v[:, None, :] for v in (a, b, c1, c2))
        out: np.ndarray = ((1 - s) ** 3 * a + 3 * (1 - s) ** 2 * s * c1
                           + 3 * (1 - s) * s**2 * c2 + s**3 * b)  # fmt: skip
        return out

    @cached_property
    def wires(self) -> dict[str, Any]:
        """All that stays in place: threads, bars and ring, and how they fall on the pixels."""
        rng = np.random.default_rng(6)
        names = [em.FEATURES[k] for k in self.art.input]
        n, many = len(self.trees), len(names)
        a = np.array([(self.bar_x + 8 + self.bar(f), self.rows[f] + 13, 10.0) for f in names])
        into = self.curve(a, self.trees[self.art.tree] - np.array([5.0, 0, 0]), self.wave)
        edge = self.out[0] - sum(self.ring) - 4  # of the ring, on the left
        end = np.column_stack([np.full(n, edge), self.out[1] + rng.normal(0, 3, n),
                               np.full(n, 10.0)])  # fmt: skip
        away = self.curve(self.trees + np.array([6.0, 0, 0]), end, self.wave[:n], 620)
        bars, tint, along = [], [], []
        for f, y in self.rows.items():
            m, w = 26_000, self.bar(f)
            u, v = rng.random((2, m))
            bars.append(np.column_stack([self.bar_x + u * w, y + 7 + v * 12, np.full(m, 10.0)]))
            tint.append(np.tile(HUES[self.group[f]] * 0.62 * w * 12 / m, (m, 1)))
            along.append(u * w / BAR_W)
        m = 260_000
        turn, rad = rng.random(m) * 2 * np.pi, self.ring[0] + self.ring[1] * rng.random(m)
        ring = np.column_stack([self.out[0] + rad * np.sin(turn),
                                self.out[1] - rad * np.cos(turn),
                                np.full(m, 10.0)])  # fmt: skip
        parts = (into.reshape(-1, 3), away.reshape(-1, 3), np.concatenate(bars), ring)
        xy = np.concatenate(parts)[:, :2]
        base = np.floor(xy).astype(int)
        fx, fy = (xy - base).T
        rows, cols, share = [], [], []
        for dx, dy in np.ndindex(2, 2):
            x, y2 = base[:, 0] + dx, base[:, 1] + dy
            ok = np.flatnonzero((x >= 0) & (x < W) & (y2 >= 0) & (y2 < H))
            rows.append((y2 * W + x)[ok])
            cols.append(ok)
            share.append(((fx if dx else 1 - fx) * (fy if dy else 1 - fy))[ok])
        falls = csr_matrix((np.concatenate(share).astype(np.float32),
                            (np.concatenate(rows), np.concatenate(cols))),
                           shape=(H * W, len(xy)))  # fmt: skip
        return {
            "falls": falls, "hue": np.array([HUES[self.group[f]] for f in names]),
            "late": rng.normal(0, 0.012, many),
            "start": np.array([START[self.group[f]] for f in names]),
            "own": rng.random(many), "own_out": rng.random(n),
            "tint": np.concatenate(tint), "along": np.concatenate(along), "turn": turn,
        }  # fmt: skip

    def arrival(self) -> np.ndarray:
        """When in a beat the pulse reaches each tree: the left column first."""
        far = (self.trees[:, 0] - self.tree_x) / TREE_W
        return np.asarray(REACH + 0.07 * np.clip(far, 0, 1))

    def flow(self, light: ma.Light, now: dict[str, Any], chance: float,
             beat: float | None, clock: float) -> None:  # fmt: skip
        """Threads, bars, trees and ring; with ``beat`` a pulse of light runs through them."""
        w, vote = self.wires, now["vote"]
        t, i = self.art.tree, self.art.input
        size = np.abs(vote) / np.quantile(np.abs(vote), 0.95)
        side = np.where((vote > 0)[:, None], DANGER, SAFE)
        level = 0.018 + 0.182 * now["on"][t, i]
        into = np.repeat((w["hue"] * level[:, None])[:, None], 520, 1)
        glow = side * (0.03 + 0.24 * np.minimum(size, 1.3))[:, None]
        away = np.repeat(glow[:, None], 620, 1)
        bars, flash, ring = w["tint"], np.zeros(len(vote)), 1.0
        if beat is not None:
            reach = self.arrival()
            s = np.linspace(0, 1, 520)[None]
            far = (reach[t] - REACH) + TRAVEL + w["late"]
            head = ((beat - w["start"]) / far)[:, None]
            run = comet(s, head)
            bead = np.exp(-(((s - (0.55 * clock + w["own"][:, None]) % 1.15) / 0.012) ** 2))
            asked = now["next_on"][t, i][:, None]
            white = 0.92 * w["hue"][:, None] + 0.08
            into = into * 0.45 + white * (asked * (0.62 * run + 0.35 * bead))[..., None]
            s = np.linspace(0, 1, 620)[None]
            head = ((beat - reach) / (LAND - reach))[:, None]
            run = comet(s, head)
            bead = np.exp(-(((s - (0.55 * clock + w["own_out"][:, None]) % 1.15) / 0.012) ** 2))
            force = np.minimum(size, 1.3)[:, None]
            white = 0.93 * side[:, None] + 0.07
            thin = 1 - 0.8 * s**3  # the threads meet at the end
            away = (
                away * 0.45 + white * ((0.12 + force) * thin * (1.1 * run + 0.4 * bead))[..., None]
            )
            flash = np.exp(-np.maximum(beat - reach, 0) / 0.16) * (beat >= reach - 0.02)
            flash = flash + 0.12 * np.sin(2 * np.pi * (0.5 * clock + w["own_out"]))
            wave = np.exp(-(((w["along"] - 1.6 * (beat / 0.10 - 0.6)) / 0.35) ** 2))
            bars = bars * (0.85 + 0.9 * wave)[:, None]
            late = beat - LAND if beat >= LAND else beat + 1 - LAND
            ring = 0.9 + 0.75 * math.exp(-late / 0.18)
        area, usual = (width * (2 * inner + width) for inner, width in (self.ring, RING))
        ring *= area / usual  # as bright when it is larger
        inside = w["turn"] < 2 * np.pi * chance
        arc = np.where(inside[:, None], DANGER * 0.9 + 0.1, np.array([0.1, 0.12, 0.15]))
        shine = np.concatenate([into.reshape(-1, 3), away.reshape(-1, 3), bars,
                                arc * 0.034 * ring])  # fmt: skip
        light.layers[0] += (w["falls"] @ shine.astype(np.float32)).reshape(H, W, 3)
        for k, at in enumerate(self.trees):
            r, m = (2.2 + 4.6 * min(size[k], 1.3)) * (1 + 0.28 * flash[k]), 2600
            ang, rad = self.rng.random(m) * 2 * np.pi, r * np.sqrt(self.rng.random(m))
            q = at + np.column_stack([rad * np.cos(ang), rad * np.sin(ang), np.zeros(m)])
            rgb = (side[k] * 0.95 + 0.05) * 0.62 * (1 + 0.9 * flash[k])
            light.splat(q, np.tile(rgb * math.pi * r**2 / m, (m, 1)))

    # -- the surfaces ------------------------------------------------------------------------
    def place(self, lat: Any, flux: Any, share: Any) -> np.ndarray:
        u = (np.asarray(lat, float) - LAT[0]) / (LAT[1] - LAT[0]) * 2 - 1
        v = (np.asarray(flux, float) - FLUX[0]) / (FLUX[1] - FLUX[0]) * 2 - 1
        u, v, w = np.broadcast_arrays(u * BOX[0], v * BOX[1], np.asarray(share, float) * BOX[2])
        return np.stack([u, v, w], -1)

    def net(self, light: ma.Light, z: np.ndarray, hue: np.ndarray) -> None:
        lat, flux = np.linspace(*LAT, NET[0]), np.linspace(*FLUX, NET[1])
        a = np.linspace(0, NET[0] - 1, 900)
        b = np.linspace(0, NET[1] - 1, 800)
        for k in range(0, NET[1], 2):
            p = self.place(np.interp(a, range(NET[0]), lat), flux[k],
                           np.interp(a, range(NET[0]), z[:, k]))  # fmt: skip
            light.splat(p, np.tile(hue * (0.30 if k in (0, NET[1] - 1) else 0.085), (len(a), 1)))
        for k in range(0, NET[0], 2):
            p = self.place(lat[k], np.interp(b, range(NET[1]), flux),
                           np.interp(b, range(NET[1]), z[k]))  # fmt: skip
            light.splat(p, np.tile(hue * (0.30 if k in (0, NET[0] - 1) else 0.085), (len(b), 1)))
        n = 160_000
        i, j = self.rng.random(n) * (NET[0] - 1), self.rng.random(n) * (NET[1] - 1)
        p = self.place(np.interp(i, range(NET[0]), lat), np.interp(j, range(NET[1]), flux),
                       z[i.astype(int), j.astype(int)])  # fmt: skip
        light.splat(p, np.tile(hue * 0.05, (n, 1)))

    def room(self, light: ma.Light) -> None:
        x, y, z = BOX
        grey = np.array([0.62, 0.68, 0.74]) * 0.07

        def line(a: Any, b: Any, hue: np.ndarray, n: int = 700) -> None:
            s = np.linspace(0, 1, n)[:, None]
            light.splat(np.asarray(a, float) * (1 - s) + np.asarray(b, float) * s,
                        np.tile(hue, (n, 1)))  # fmt: skip

        for u in np.linspace(-x, x, 9):
            line((u, y, 0), (u, y, z), grey)
            line((u, -y, 0), (u, y, 0), grey)
        for v in np.linspace(-y, y, 8):
            line((-x, v, 0), (x, v, 0), grey)
            line((x, v, 0), (x, v, z), grey)
        for w in np.linspace(0, z, 5):
            line((-x, y, w), (x, y, w), grey)
            line((x, -y, w), (x, y, w), grey)
        white = np.array([0.9, 0.95, 1.0]) * 0.35
        for e in ((x, -y, 0), (-x, y, 0), (-x, -y, z)):
            line((-x, -y, 0), e, white, 1500)

    # -- the page ----------------------------------------------------------------------------
    def reading(self, k: int) -> dict[str, Any]:
        """One reading: its inputs, the questions asked, the votes, and what was measured."""
        kept, ma.RECENT = ma.RECENT, 1
        try:
            on, vote = self.art.asked(k)
        finally:
            ma.RECENT = kept
        x = em.table(self.d, self.d, np.array([k]))[0].astype(float)
        return {"x": x, "on": on, "vote": vote, "t": float(self.d["t"][k]),
                "pfu": float(self.d["pfu"][k])}  # fmt: skip

    def between(self, k: int, after: int, beat: float | None) -> tuple[dict[str, Any], float]:
        """What the page shows. In a beat the inputs change first, then trees, then the output."""
        a, b = self.reading(k), self.reading(after)
        at = 0.0 if beat is None else beat
        early, late = ease(at / 0.08), ease((at - LAND) / 0.08)
        tree = ease((at - self.arrival()) / 0.05)
        now = {n: a[n] * (1 - early) + b[n] * early for n in ("x", "t")}
        now["pfu"] = a["pfu"] * (1 - late) + b["pfu"] * late
        now["vote"] = a["vote"] * (1 - tree) + b["vote"] * tree
        now["on"] = a["on"] * (1 - tree)[:, None] + b["on"] * tree[:, None]
        now["next_on"] = b["on"] if beat is not None else a["on"]
        now["whole"] = (b if tree[0] >= 0.5 else a)["x"]
        now["off"] = bool(self.art.off[after if late >= 0.5 else k])
        now["moving"] = beat is not None
        total = self.model.base + a["vote"].sum() * (1 - late) + b["vote"].sum() * late
        return now, float(1 / (1 + math.exp(-total)))

    def scene(self, k: int, turn: float = 38.0, after: int | None = None,
              beat: float | None = None, clock: float = 0.0) -> Image.Image:  # fmt: skip
        """The reading ``k``; with ``beat`` (0 to 1) on its way to the reading ``after``."""
        self.rng = np.random.default_rng(6)
        now, chance = self.between(k, k if after is None else after, beat)
        left = ma.Light(flat, 10.0)
        self.flow(left, now, chance, beat, clock)
        cam = Corner(turn)
        shine = left.sharp()
        if not self.large:
            right = ma.Light(cam, 13.5, 7.0)
            self.room(right)
            for z, hue in zip(self.nets, (CALM, STORM), strict=True):
                self.net(right, z, hue)
            shine = shine + right.sharp()
        yy, xx = np.mgrid[0:H, 0:W]
        cold = np.exp(-(((xx - 300) / 800) ** 2 + ((yy - 200) / 600) ** 2))[..., None]
        warm = np.exp(-(((xx - 1650) / 650) ** 2 + ((yy - 850) / 420) ** 2))[..., None]
        base = np.array([0.026, 0.031, 0.040]) + cold * np.array([0.006, 0.014, 0.024])
        base = base + warm * np.array([0.018, 0.011, 0.006])
        rgb = 1 - np.exp(-1.25 * (ma.bloom(shine) + base))
        grey = rgb.mean(-1, keepdims=True)
        rgb = np.clip(grey + (rgb - grey) * 1.3, 0, 1)
        im = Image.fromarray((rgb ** (1 / 1.12) * 255 + 0.5).astype(np.uint8))
        if self.large:
            self.few_words(im, now, chance)
        else:
            self.words(im, now, chance, cam)
        return im

    def few_words(self, im: Image.Image, now: dict[str, Any], chance: float) -> None:
        d = ImageDraw.Draw(im)

        def put(at: tuple[float, float], text: str, size: int, hue: Any = (232, 238, 246),
                face: str = mc.SEMI, anchor: str = "la") -> None:  # fmt: skip
            font = ImageFont.truetype(str(mc.ASSETS / f"{face}.ttf"), size)
            d.text(at, text, font=font, fill=hue, anchor=anchor)

        def ink(hue: np.ndarray) -> tuple[int, ...]:
            return tuple(int(v) for v in (hue * 0.72 + 0.28) * 255)

        dim, x = (184, 196, 212), self.out[0]
        when = dt.datetime.fromtimestamp(now["t"], dt.UTC)
        put((48, 26), "How the machine learning model decides", 58)
        story = f"Real readings of the {mv.SATELLITES[SAT]} satellite, {when:%d %B %Y, %H:%M} UTC"
        put((48, 104), story, 34, dim, mc.REGULAR)
        put((48, 176), "18 inputs", 40)
        put((self.bar_x, 176), "What counts", 40)
        put((self.tree_x - 12, 176), "250 trees vote", 40)
        for g in ORDER:
            y = [self.rows[f] for f in ma.GROUPS[g]]
            put((48, (min(y) + max(y)) / 2 + 13), g, 42, ink(HUES[g]), anchor="lm")
        put((self.tree_x - 12, 1006), "danger", 40, ink(DANGER))
        put((self.tree_x + 142, 1006), "safe", 40, ink(SAFE))
        put((x, self.out[1] - 16), f"{chance:.{0 if chance >= 0.0995 else 1}%}", 108, anchor="mm")
        put((x, self.out[1] + 62), "chance of danger", 34, dim, mc.REGULAR, "mm")
        off = now["off"]
        put((x, 738), *(("SWITCH OFF", 78) if off else ("KEEP WORKING", 62)),
            ink(DANGER if off else SAFE), anchor="mm")  # fmt: skip
        put((x, 818), "Off at a chance of 1%,", 36, dim, mc.REGULAR, "mm")
        put((x, 864), "or 3° before the usual edge", 36, dim, mc.REGULAR, "mm")

    def value(self, f: str, x: float) -> str:
        if f.startswith("log_flux"):
            many = 10**x
            return (
                f"\N{MULTIPLICATION SIGN} {many:.1f}" if f == "log_flux_3h" else f"{many:,.0f} pfu"
            )
        return {
            "below_field": f"{x:+.1f}°", "below_dipole": f"{x:+.1f}°", "field": f"{x:.0f}°",
            "seen": f"{x:.0f}°", "south": "south" if x > 0.5 else "north",
            "lon": f"{abs(x):.0f}° {'E' if x >= 0 else 'W'}",
            "mlt_sin": "dawn" if x > 0 else "dusk", "mlt_cos": "night" if x > 0 else "day",
            "sym_1h": f"{x:+.0f} nT", "sym_3h": f"{x:+.0f} nT",
        }.get(f, f"{x:.0f} nT").replace("-", "\N{MINUS SIGN}")  # fmt: skip

    def path(self, x: np.ndarray, tree: int = 0) -> str:
        """The first questions of a tree for this reading, and its vote."""
        m, i, said = self.model, int(self.model.root[tree]), []
        while m.feature[i] >= 0:
            f, v = em.FEATURES[m.feature[i]], float(m.threshold[i])
            yes = not x[m.feature[i]] <= m.threshold[i]
            what = {
                "log_flux_10": f"over {10 ** min(v, 9):,.0f} pfu?",
                "below_field": f"within {-v:.1f}° of the edge?" if v < 0 else f"{v:.1f}° past it?",
            }.get(f, f"{NAMES[f].lower()} over {v:.0f}?")
            said.append(f"{what} {'yes' if yes else 'no'}")
            i = int(m.right[i] if yes else m.left[i])
        vote = "danger" if m.value[i] > 0 else "safe"
        return "   ".join(said[:2]) + f"  ...  its vote: {vote}"

    def words(self, im: Image.Image, now: dict[str, Any], chance: float, cam: Corner) -> None:
        d = ImageDraw.Draw(im)

        def put(at: Any, text: str, size: int, hue: Any = (232, 238, 246), face: str = mc.REGULAR,
                anchor: str = "la") -> None:  # fmt: skip
            if size < 24:  # small words are made larger for phones
                size = round(1.17 * size)
            font = ImageFont.truetype(str(mc.ASSETS / f"{face}.ttf"), size)
            x = float(at[0])
            x -= max(d.textbbox((x, 0), text, font=font, anchor=anchor)[2] - (W - 14), 0)
            d.text((x, float(at[1])), text, font=font, fill=hue, anchor=anchor)

        def ink(hue: np.ndarray) -> tuple[int, ...]:
            return tuple(int(v) for v in (hue * 0.72 + 0.28) * 255)

        dim = (158, 171, 190)
        vote, x = now["vote"], now["x"]
        when = dt.datetime.fromtimestamp(now["t"], dt.UTC)
        put((48, 26), "How the machine learning model decides", 38, face=mc.SEMI)
        story = (
            f"One reading of the {mv.SATELLITES[SAT]} satellite in the solar storm of May 2024, "
        )
        story += f"{when:%d May, %H:%M} UTC"
        if now["moving"]:
            story = f"The {mv.SATELLITES[SAT]} satellite in the solar storm of May 2024, "
            story += f"{when:%d May, %H:%M:%S} UTC. Each pulse is one new reading."
        put((48, 78), story, 22, dim)
        blue = (110, 186, 255)
        for column, n, title, more in (
            (NAME_X, "1", "Inputs", "18 readings"),
            (BAR_X, "2", "What counts", "three do most of the work"),
            (TREE_X - 12, "3", "250 trees vote", "bright thread: a question it asked"),
            (OUT[0] - 110, "4", "Output", ""),
        ):  # fmt: skip
            put((column, 124), n, 26, blue, mc.SEMI)
            put((column + 24, 124), title, 26, face=mc.SEMI)
            put((column, 157), more, 17, dim)
        for g, y in self.heads.items():
            put((NAME_X, y + 6), g, 20, ink(HUES[g]), mc.SEMI)
        for f, y in self.rows.items():
            put((NAME_X, y + 1), NAMES[f], 19)
            put((VALUE_X, y + 1), self.value(f, float(x[em.FEATURES.index(f)])), 19, ink(
                HUES[self.group[f]]), mc.SEMI, "ra")  # fmt: skip
        yes = int((vote > 0).sum())
        put(
            (TREE_X - 12, 958),
            f"{yes} say danger, strength {vote[vote > 0].sum():.1f}",
            20,
            ink(DANGER),
            mc.SEMI,
        )
        put(
            (TREE_X - 12, 984),
            f"{len(vote) - yes} say safe, strength {-vote[vote < 0].sum():.1f}",
            20,
            ink(SAFE),
            mc.SEMI,
        )
        put((TREE_X - 12, 1012), "bigger dot: stronger vote", 17, dim)
        put((NAME_X, 958), "For example, tree 1 asked:", 19, ink(HUES["Magnetic storm"]), mc.SEMI)
        put((NAME_X, 986), self.path(now["whole"]), 19)
        put(
            (OUT[0], OUT[1] - 14),
            f"{chance:.{0 if chance >= 0.0995 else 1}%}",
            58,
            face=mc.SEMI,
            anchor="mm",
        )
        put((OUT[0], OUT[1] + 32), "chance", 20, dim, anchor="mm")
        right = OUT[0] + 142
        put((right, OUT[1] - 98), "The votes add up to a chance of danger.", 21)
        put((right, OUT[1] - 62), "Off at 1%, or 3° before the usual edge:", 21)
        off = now["off"]
        put((right, OUT[1] - 28), "SWITCH OFF" if off else "KEEP WORKING", 34,
            ink(DANGER if off else SAFE), mc.SEMI)  # fmt: skip
        pfu = now["pfu"]
        put((right, OUT[1] + 34), f"Measured by the satellite: {pfu:.0f} pfu.", 21)
        put((right, OUT[1] + 62), "Danger starts at 10.", 21, dim)
        self.map_words(put, ink, dim, cam)
        put((NAME_X, H - 34), "Trees have no weights like a neural network. What counts: how much "
            "worse the model gets when that input is shuffled.", 17, dim)  # fmt: skip

    def map_words(self, put: Any, ink: Any, dim: Any, cam: Corner) -> None:
        def at(lat: float, flux: float, share: float) -> tuple[Any, Any]:
            x, y, _ = cam(self.place(lat, flux, share))
            return x, y

        put((1210, 468), "What it has learned", 26, face=mc.SEMI)
        put((1210, 501), "Chance of danger, by place and protons", 17, dim)
        put((1880, 474), "stormy magnetic field", 19, ink(STORM), mc.SEMI, "ra")
        put((1880, 500), "calm magnetic field", 19, ink(CALM), mc.SEMI, "ra")
        for share in (0.0, 0.5, 1.0):
            a = at(LAT[0], FLUX[0], share)
            put((a[0] - 10, a[1]), f"{share:.0%}", 17, dim, anchor="rm")
        for lat in (50, 60, 70):
            a = at(lat, FLUX[0], 0)
            put((a[0] - 4, a[1] + 8), f"{lat}°", 17, dim, anchor="mt")
        a = at(60, FLUX[0], 0)
        put((a[0] - 40, a[1] + 34), "magnetic latitude", 18, anchor="mt")
        for flux in (0, 1, 2, 3):
            a = at(LAT[1], flux, 0)
            put((a[0] + 10, a[1] + 4), f"{10**flux:,}", 17, dim, anchor="lm")
        a = at(LAT[1], 1.5, 0)
        put((a[0] + 62, a[1] + 22), "protons, pfu", 18, anchor="lm")


@cache
def page(samples: Path, large: bool = False) -> Page:
    return Page(ma.readings(samples), large)


def example(d: dict[str, np.ndarray], at: dt.datetime) -> int:
    return int(np.argmin(np.abs(d["t"] - at.timestamp()) + 1e6 * (d["satellite"] != SAT)))


def frames(d: dict[str, np.ndarray]) -> list[tuple[int, int, float]]:
    """The flight towards the pole, one beat a reading; one beat of rest before, two after."""
    first, last = example(d, PASS[0]), example(d, PASS[1])
    own = [int(k) for k in np.flatnonzero(d["satellite"] == SAT) if first <= k <= last]
    beats = [(own[0], own[0]), *pairwise(own), *[(own[-1], own[-1])] * 2]
    return [(a, b, n / BETWEEN) for a, b in beats for n in range(BETWEEN)]


def frame(job: tuple[Path, Path, int, bool]) -> int:
    samples, folder, n, large = job
    path = folder / f"{n:04d}.png"
    if not path.exists():
        p = page(samples, large)
        todo = frames(p.d)
        part = path.with_suffix(".part")
        turn = 38.0 + 7.0 * math.sin(2 * math.pi * n / len(todo))
        k, after, beat = todo[n]
        p.scene(k, turn, after, beat, n / FPS).save(part, "PNG", compress_level=2)
        part.rename(path)
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--still", type=Path)
    ap.add_argument("--frames", type=Path)
    ap.add_argument("--large", action="store_true",
                    help="fewer and larger words, for the short film; frames only")  # fmt: skip
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mp4", type=Path,
                    default=mv.mg.ROOT / "docs/media/learned_edge_explained.mp4")  # fmt: skip
    args = ap.parse_args()
    if args.still:
        p = page(args.samples, args.large)
        p.scene(example(p.d, AT)).save(args.still)
    if args.frames:
        args.frames.mkdir(parents=True, exist_ok=True)
        many = len(frames(ma.readings(args.samples)))
        jobs = [(args.samples, args.frames, n, args.large) for n in range(many)]
        with ProcessPoolExecutor(args.workers) as pool:  # raises if a worker dies
            for _ in pool.map(frame, jobs):
                pass
        if args.large:
            return
        ma.encode(args.frames, args.mp4, FPS, crf=28)  # the pulses take many bits


if __name__ == "__main__":
    main()
