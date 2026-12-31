"""The learned edge of DL-255 as light: an artistic picture that is drawn from the real model.

*Streams:* the 18 inputs in four groups. *Threads:* one for every input that a tree uses, brighter
the more often it was asked for the newest 40 readings that the model was asked about. *Dots:* the
250 trees in the colour of the group they ask most, brighter the more they add to those readings.
*Digits:* the rule's decisions for readings of polar satellites in the storm of May 2024, one after
another: 1 is switch off, 0 is keep working. Far from the edge the rule decides without the model.
The digits before the streams are the readings now, in binary, leading digit first into the
stream. Places, curves, blur and flicker are free; ``make_model_view.py`` is the picture to read
values from.

    uv run python scripts/figures/make_model_art.py --samples <npz> --still <png>
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import subprocess
import sys
from collections.abc import Callable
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
import make_console as mc
import make_model_view as mv

W, H = 1920, 1080
GROUPS = {
    "Magnetic storm": ("sym", "sym_1h", "sym_3h", "sym_min_6h", "sym_min_24h", "ae_1h", "ae_6h"),
    "Protons": ("log_flux_10", "log_flux_3h", "log_flux_max_12h"),
    "Distance to the edge": ("below_field", "below_dipole", "field", "seen"),
    "Place and time": ("south", "lon", "mlt_sin", "mlt_cos"),
}
HUES = np.array([(0.25, 0.55, 1.0), (1.0, 0.22, 0.40), (1.0, 0.66, 0.22), (1.0, 0.42, 0.10)])
SOURCES = np.array([(-5.6, 4.3, 1.7), (-5.5, 1.6, 1.3), (-5.6, -1.3, 0.9), (-4.3, -4.3, 0.6)])
ROWS, ACROSS = 5, 50  # the trees
EYE, AIM, TURN, LENS = 15.5, np.array([1.6, 0.0, 0.0]), math.radians(24), 1.95
TILT = math.radians(33)
FOCUS = 14.6
ALONG, WIDE, STEP = 62, 40, 0.300  # the digits
PLANES = (0.0, 0.22, 0.5)
PIX = 40
FPS, SECONDS, ROWS_A_SECOND, PULSE = 24, 20, 3.6, 0.32
END = "2024-05-11T10:30"
RECENT = 40  # readings whose way through the trees is lit


def project(p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """World (flow, across, up) to picture; the flow runs right and a little to the viewer."""
    q = p - AIM
    right = q[..., 0] * math.cos(TURN) + q[..., 1] * math.sin(TURN)
    ahead = -q[..., 0] * math.sin(TURN) + q[..., 1] * math.cos(TURN)
    depth = EYE + ahead * math.cos(TILT) - q[..., 2] * math.sin(TILT)
    up = ahead * math.sin(TILT) + q[..., 2] * math.cos(TILT)
    k = LENS * H / 2 * 1.25 / np.maximum(depth, 0.5)
    return W * 0.50 + right * k, H * 0.505 - up * k, depth


class Light:
    """Adds light in layers of rising blur, for the depth of field."""

    BLUR = (0.0, 2.2, 5.0, 11.0)

    def __init__(self, project: Callable[..., Any] = project, focus: float = FOCUS,
                 blur: float = 17.0) -> None:  # fmt: skip
        self.project, self.focus, self.blur = project, focus, blur
        self.layers = np.zeros((len(self.BLUR), H, W, 3))
        self.points: list[tuple[np.ndarray, np.ndarray]] = []

    def level(self, depth: np.ndarray) -> np.ndarray:
        want = self.blur * np.abs(1 - self.focus / depth)
        return np.interp(want, self.BLUR, range(len(self.BLUR)))

    def splat(self, p: np.ndarray, light: np.ndarray) -> None:
        self.points.append((p, light))

    def settle(self) -> None:
        """All points at once."""
        p, light = (np.concatenate(v) for v in zip(*self.points, strict=True))
        self.points.clear()
        x, y, depth = self.project(p)
        lev = self.level(depth)
        ix, iy, il = np.floor(x).astype(int), np.floor(y).astype(int), np.floor(lev).astype(int)
        fx, fy, fl = x - ix, y - iy, lev - il
        shape = self.layers.shape
        many = self.layers.size // 3
        flat = self.layers.reshape(-1, 3)
        for dx, dy, dl in np.ndindex(2, 2, 2):
            w = (fx if dx else 1 - fx) * (fy if dy else 1 - fy) * (fl if dl else 1 - fl)
            a, b, c = ix + dx, iy + dy, np.minimum(il + dl, len(self.BLUR) - 1)
            ok = (a >= 0) & (a < W) & (b >= 0) & (b < H) & (w > 0)
            if not ok.any():
                continue
            at, w, rgb = (c[ok] * H + b[ok]) * W + a[ok], w[ok], light[ok]
            for ch in range(3):
                flat[:, ch] += np.bincount(at, w * rgb[:, ch], many)
        self.layers = flat.reshape(shape)

    def sheet(self, rgb: np.ndarray, depth: np.ndarray) -> None:
        lev = self.level(depth)
        for i in range(len(self.BLUR)):
            self.layers[i] += rgb * np.clip(1 - np.abs(lev - i), 0, 1)[..., None]

    def sharp(self) -> np.ndarray:
        """The layers put together, before the glow."""
        self.settle()
        out = self.layers[0].copy()
        for i, s in enumerate(self.BLUR[1:], 1):
            if self.layers[i].any():
                out += gaussian_filter(self.layers[i], (s, s, 0), truncate=3)
        return np.asarray(out)

    def picture(self) -> np.ndarray:
        return bloom(self.sharp())


def bloom(out: np.ndarray) -> np.ndarray:
    """Bright places glow into their surroundings."""
    glow = np.zeros_like(out)
    for shrink, s, part in ((2, 2.0, 0.55), (4, 5.0, 0.40), (8, 9.0, 0.30)):
        small = out.reshape(H // shrink, shrink, W // shrink, shrink, 3).mean((1, 3))
        soft = gaussian_filter(small, (s, s, 0), truncate=3).astype(np.float32)
        for ch in range(3):
            big = Image.fromarray(soft[..., ch]).resize((W, H), Image.Resampling.BILINEAR)
            glow[..., ch] += part * np.asarray(big)
    return np.asarray(out + glow)


class Art:
    def __init__(self, samples: dict[str, np.ndarray]) -> None:
        self.model, self.d = em.frozen(), samples
        m = self.model
        name = {f: g for g, fs in enumerate(GROUPS.values()) for f in fs}
        self.group = np.array([name[f] for f in em.FEATURES])
        ends = [*m.root[1:], len(m.feature)]
        self.uses = np.zeros((len(m.root), len(em.FEATURES)), int)
        for k, (a, b) in enumerate(zip(m.root, ends, strict=True)):
            f = m.feature[a:b]
            self.uses[k] = np.bincount(f[f >= 0], minlength=len(em.FEATURES))
        rng = np.random.default_rng(3)
        n = len(m.root)
        order = np.arange(n)
        row, col = order % ROWS, order // ROWS
        self.trees = np.column_stack([
            0.1 + 0.34 * row + rng.normal(0, 0.05, n),
            (col - (ACROSS - 1) / 2) * 0.235 + rng.normal(0, 0.03, n),
            rng.uniform(0, 0.18, n)])  # fmt: skip
        by = np.stack([self.uses[:, self.group == g].sum(1) for g in range(len(GROUPS))], 1)
        self.main = by.argmax(1)
        self.tree, self.input = np.nonzero(self.uses)
        self.wave = rng.normal(0, 1, (len(self.tree), 4))
        many = len(self.d["t"])
        self.flicker = rng.uniform(0, 1, many)
        self.plane = rng.choice(len(PLANES), many, p=(0.62, 0.26, 0.12))
        self.shift = rng.uniform(-0.16, 0.16, (many, 2))
        p = em.chances(m.chance, self.d, self.d, np.arange(len(self.d["t"])))
        c = em.CHOSEN
        self.off = (p >= c.chance) | (self.d["field"] - self.d["seen"] >= -c.cap_deg)
        self.chance = p
        below = self.d["field"] - self.d["seen"]
        self.near = np.flatnonzero((below > em.NEAR[0]) & (below < em.NEAR[1]))

    def asked(self, last: int) -> tuple[np.ndarray, np.ndarray]:
        """Over the newest readings: how often each tree asks an input, and the mean it adds."""
        m = self.model
        until = np.searchsorted(self.near, last, "right")
        pick = self.near[max(until - RECENT, 0) : until]
        x = em.table(self.d, self.d, pick)
        at = np.tile(m.root.astype(int), (len(pick), 1))
        on = np.zeros((len(pick), *self.uses.shape), bool)
        who, tree = np.indices(at.shape)
        while (inner := m.feature[at] >= 0).any():
            a, b, i = who[inner], tree[inner], at[inner]
            f = m.feature[i]
            on[a, b, f] = True
            at[inner] = np.where(x[a, f] <= m.threshold[i], m.left[i], m.right[i])
        return on.mean(0), m.value[at].mean(0)

    def threads(self, light: Light, on: np.ndarray, phase: float) -> None:
        n, steps = len(self.tree), 620
        s = np.linspace(0, 1, steps)[None, :, None]
        g = self.group[self.input]
        a = SOURCES[g] + self.wave[:, None, 0, None][:, 0] * np.array([0.0, 0.035, 0.03])
        b = self.trees[self.tree]
        reach = 2.5 + 0.5 * self.wave[:, 1:2]
        c1 = a + np.concatenate([reach, 0.10 * self.wave[:, 2:3], 0.2 + 0 * reach], 1)
        c2 = b - np.concatenate([reach * 1.05, 0.08 * self.wave[:, 3:4], -0.75 + 0 * reach], 1)
        a, b, c1, c2 = (v[:, None, :] for v in (a, b, c1, c2))
        p = (1 - s) ** 3 * a + 3 * (1 - s) ** 2 * s * c1 + 3 * (1 - s) * s**2 * c2 + s**3 * b
        lit = on[self.tree, self.input]
        power = (0.035 + 0.265 * lit) * (0.5 + 0.5 * np.minimum(
            self.uses[self.tree, self.input], 4) / 4)  # fmt: skip
        u = s[..., 0]
        head = np.exp(-u * 9)  # the threads lie on each other at the source
        fade = (0.35 + 0.65 * u) * (1 - 0.8 * head)
        run = (u - phase - self.wave[:, 1:2] * 0.37) % 1.0
        pulse = 1 + 5.0 * np.exp(-(((run - 0.5) / 0.018) ** 2)) * lit[:, None]
        white = 0.30 * lit[:, None] * u**3
        hue = HUES[g][:, None, :] * (1 - white[..., None]) + white[..., None]
        glow = hue * (power[:, None] * fade * pulse)[..., None]
        light.splat(p.reshape(-1, 3), glow.reshape(-1, 3))
        assert len(p) == n

    def dots(self, light: Light, vote: np.ndarray) -> None:
        size = np.abs(vote) / np.quantile(np.abs(vote), 0.95)
        rng = np.random.default_rng(5)
        for k, at in enumerate(self.trees):
            r = 0.028 + 0.030 * min(size[k], 1.4)
            m = 700
            rad, ang = r * np.sqrt(rng.random(m)), rng.random(m) * 2 * np.pi
            p = at + np.column_stack([rad * np.cos(ang), rad * np.sin(ang), np.zeros(m)])
            hue = HUES[self.main[k]] * 0.75 + 0.25
            light.splat(p, np.tile(hue * (0.035 + 0.11 * min(size[k], 1.4)), (m, 1)))

    def digits(self, light: Light, front: float) -> None:
        """The newest reading is at the trees; the older ones have moved on."""
        cell = ImageFont.truetype(str(mc.ASSETS / f"{mc.MONO_MEDIUM}.ttf"), 38)
        glyph = []
        for char in "01":
            im = Image.new("L", (PIX, PIX))
            ImageDraw.Draw(im).text((PIX / 2, PIX / 2), char, font=cell, fill=255, anchor="mm")
            glyph.append(np.asarray(im)[::-1] / 255.0)  # upright for the viewer
        first = 2.0
        for q, up in enumerate(PLANES):
            sheet = np.zeros((WIDE * PIX, ALONG * PIX, 3), np.float32)
            new = int(front)
            row = np.arange(max((new // WIDE - ALONG + 2) * WIDE, 0), new + 1)
            for k in row[self.plane[row] == q]:
                f = self.flicker[k]
                if self.off[k]:
                    warm = min(self.chance[k], 1.0)
                    hue = np.array([1.0, 0.70 - 0.42 * warm * f, 0.30 + 0.16 * warm * f])
                    hue = hue * 0.85 + 0.15
                else:
                    hue = np.array([0.36, 0.66, 1.0]) * 0.75 + 0.25 * f
                dx, dy = self.shift[k] * PIX
                y = int(np.clip((k % WIDE) * PIX + dy, 0, (WIDE - 1) * PIX))
                x = round((front / WIDE - k // WIDE) * PIX + dx)
                if not 0 <= x <= (ALONG - 1) * PIX:
                    continue
                ink = (
                    glyph[int(self.off[k])][..., None]
                    * hue
                    * (0.22 + 1.28 * f**2.0)
                    * min(x / PIX / 1.5, 1.0)
                )
                here = sheet[y : y + PIX, x : x + PIX]
                np.maximum(here, ink, out=here)
            half = WIDE * STEP / 2
            corner = np.array([(first, -half, up), (first + ALONG * STEP, -half, up),
                               (first + ALONG * STEP, half, up), (first, half, up)])  # fmt: skip
            x, y, _ = project(corner)
            src = [(0, 0), (ALONG * PIX, 0), (ALONG * PIX, WIDE * PIX), (0, WIDE * PIX)]
            rows, right = [], []
            for (u, v), a, b in zip(src, x * 2, y * 2, strict=True):
                rows += [[a, b, 1, 0, 0, 0, -u * a, -u * b], [0, 0, 0, a, b, 1, -v * a, -v * b]]
                right += [u, v]
            k8 = np.linalg.solve(np.array(rows, float), np.array(right, float))
            flat = Image.fromarray((np.clip(sheet / 1.5, 0, 1) * 255).astype(np.uint8))
            big = flat.transform((2 * W, 2 * H), Image.Transform.PERSPECTIVE, tuple(k8),
                                 Image.Resampling.BICUBIC)  # fmt: skip
            seen = np.asarray(big.resize((W, H), Image.Resampling.BOX)) / 255.0 * 1.5
            yy, xx = np.mgrid[0:H, 0:W] * 2.0
            down = k8[6] * xx + k8[7] * yy + 1
            across = (k8[3] * xx + k8[4] * yy + k8[5]) / down / PIX * STEP - half
            flow = (k8[0] * xx + k8[1] * yy + k8[2]) / down / PIX * STEP + first
            _, _, depth = project(np.stack([flow, across, np.full_like(flow, up)], -1))
            light.sheet(seen * 1.7, np.clip(depth, 2, 60))

    def feed(self, light: Light, now: dict[str, float]) -> None:
        """The readings of this moment in binary, on their way into the streams."""
        for g, value in enumerate(now.values()):
            bits = f"{round(abs(value)):b}"
            for i, bit in enumerate((bits + " ") * 3):
                if bit == " ":
                    continue
                at = SOURCES[g] - np.array([0.45 + 0.27 * i, 0, 0])
                self.stamp(light, at, bit, HUES[g] * 0.6 + 0.4, 0.9 * math.exp(-i / 14))

    def stamp(self, light: Light, at: np.ndarray, char: str, hue: np.ndarray,
              power: float) -> None:  # fmt: skip
        font = ImageFont.truetype(str(mc.ASSETS / f"{mc.MONO_MEDIUM}.ttf"), 60)
        im = Image.new("L", (64, 80))
        ImageDraw.Draw(im).text((32, 40), char, font=font, fill=255, anchor="mm")
        y, x = np.nonzero(np.asarray(im) > 90)
        flow, up = (x - 32) / 64 * 0.32, (40 - y) / 64 * 0.32
        p = at + np.column_stack([flow, np.zeros(len(x)), up])
        light.splat(p, np.tile(hue * power * 0.22, (len(x), 1)))

    def scene(self, front: float, phase: float, words: bool, shown: int = 0) -> Image.Image:
        """``front``: the newest reading; ``shown``: the one whose values are written."""
        on, vote = self.asked(int(front))
        last = shown or int(front)
        last = int(self.near[np.searchsorted(self.near, last, "right") - 1])
        light = Light()
        self.threads(light, on, phase)
        self.dots(light, vote)
        self.digits(light, front)
        flux = 10 ** float(self.d["log_flux"][last])
        near = float(self.d["field"][last] - self.d["seen"][last])
        now = {
            "Magnetic storm": float(self.d["sym"][last]),
            "Protons": flux,
            "Distance to the edge": near,
            "Place and time": float(self.d["mlt"][last]),
        }
        self.feed(light, now)
        yy, xx = np.mgrid[0:H, 0:W]
        back = np.exp(-(((xx - 1350) / 900) ** 2 + ((yy - 60) / 420) ** 2))
        base = np.array([0.020, 0.040, 0.075]) + back[..., None] * np.array([0.05, 0.10, 0.17])
        rgb = 1 - np.exp(-1.35 * (light.picture() + base))
        grey = rgb.mean(-1, keepdims=True)
        rgb = grey + (rgb - grey) * 1.45
        edge = 1 - 0.45 * np.clip(np.hypot((xx - W / 2) / W, (yy - H / 2) / H) * 1.5 - 0.35, 0, 1)
        im = Image.fromarray((np.clip(rgb * edge[..., None], 0, 1) ** (1 / 1.12) * 255 + 0.5)
                             .astype(np.uint8))  # fmt: skip
        if words:
            self.words(im, now, last)
        return im

    def words(self, im: Image.Image, now: dict[str, float], last: int) -> None:
        d = ImageDraw.Draw(im)

        def put(at: tuple[float, float], text: str, size: int, hue: Any = (232, 238, 248),
                face: str = mc.REGULAR, anchor: str = "la") -> None:  # fmt: skip
            font = ImageFont.truetype(str(mc.ASSETS / f"{face}.ttf"), size)
            d.text(at, text, font=font, fill=hue, anchor=anchor)

        dim = (168, 184, 208)
        when = dt.datetime.fromtimestamp(float(self.d["t"][last]), dt.UTC)
        put((48, 36), "Inside the machine learning model", 40, face=mc.SEMI)
        put((48, 90), f"Solar storm of May 2024, {when:%d May %H:%M} UTC", 24, dim)
        past = "past" if now["Distance to the edge"] > 0 else "before"
        units = ("{:.0f} nT", "{:.0f} pfu", "{:.0f}° " + past, "{:.0f} h")
        for g, ((name, value), unit) in enumerate(zip(now.items(), units, strict=True)):
            x, y, _ = project(SOURCES[g])
            hue = tuple(int(v) for v in (HUES[g] * 0.6 + 0.4) * 255)
            value = abs(value) if "°" in unit else value
            put((float(x) - 20, float(y) + 22), f"{name}: {unit.format(value)}", 20, hue,
                anchor="ra")  # fmt: skip
        put((48, H - 88), "Each thread: an input that one of the 250 trees uses", 22, dim)
        put((48, H - 56), "Each digit: a decision for one satellite reading. 1 switch off, 0 keep "
            "working", 22, dim)  # fmt: skip


def readings(path: Path) -> dict[str, np.ndarray]:
    """Readings of the four satellites on the northern map, in the order of time. ``path`` is
    written on the first use."""
    if not path.exists():
        facts, parts = mv.rs.storms()[mv.STORM], []
        for sat, names in mv.rs.files(mv.STORM).items():
            d = mv.es.samples(facts, [mv.rs.DATA / n for n in names], mv.rs.read_own)
            parts.append({**d, "satellite": np.full(len(d["t"]), sat)})
        np.savez_compressed(path, **{k: np.concatenate([d[k] for d in parts]) for k in parts[0]})
    with np.load(path) as f:
        d = {k: f[k] for k in f.files}
    keep = np.isin(d["satellite"], list(mv.SATELLITES)) & d["use"] & (d["lat"] > mv.SOUTH)
    keep &= np.isfinite(d["sym"]) & np.isfinite(d["log_flux"])
    i = np.flatnonzero(keep)
    i = i[np.argsort(d["t"][i], kind="stable")]
    return {k: v[i] for k, v in d.items()}


@cache
def art(path: Path) -> Art:
    return Art(readings(path))


def frame(job: tuple[Path, Path, int]) -> int:
    """The storm runs on with the digits; the values written change twice a second."""
    samples, folder, n = job
    path = folder / f"{n:04d}.png"
    if not path.exists():
        a = art(samples)
        end = dt.datetime.fromisoformat(END).replace(tzinfo=dt.UTC).timestamp()
        pace = ROWS_A_SECOND * WIDE / FPS
        start = float(np.searchsorted(a.d["t"], end)) - pace * FPS * SECONDS
        part = path.with_suffix(".part")
        shown = int(start + pace * (n - n % (FPS // 2)))
        a.scene(start + pace * n, PULSE * n / FPS, True, shown).save(part, "PNG", compress_level=2)
        part.rename(path)
    return n


def encode(folder: Path, mp4: Path, fps: int, crf: int = 20) -> None:
    import imageio_ffmpeg

    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-framerate", str(fps), "-i",
         str(folder / "%04d.png"), "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], check=True)  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--at", default="2024-05-11T09:20")
    ap.add_argument("--still", type=Path)
    ap.add_argument("--plain", action="store_true", help="without words")
    ap.add_argument("--frames", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mp4", type=Path, default=mv.mg.ROOT / "docs/media/learned_edge_art.mp4")
    args = ap.parse_args()
    if args.still:
        a = art(args.samples)
        t = dt.datetime.fromisoformat(args.at).replace(tzinfo=dt.UTC).timestamp()
        later = np.flatnonzero((a.d["t"] > t) & (np.abs(a.chance - 0.5) < 0.3))
        a.scene(float(later[0]), 0.3, not args.plain).save(args.still)
    if args.frames:
        args.frames.mkdir(parents=True, exist_ok=True)
        jobs = [(args.samples, args.frames, n) for n in range(FPS * SECONDS)]
        with Pool(args.workers) as pool:
            for _ in pool.imap_unordered(frame, jobs):
                pass
        encode(args.frames, args.mp4, FPS)


if __name__ == "__main__":
    main()
