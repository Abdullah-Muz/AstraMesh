"""Opening of the film: the flare of 10 May 2024 as NASA's SDO saw it, and the way to the Earth.

Shot 1 is measured: images of the Atmospheric Imaging Assembly at 131 angstrom, one every 10 min,
in another false colour than NASA's. In the short film the images are of 304 angstrom, one every
72 s or less, so that the gas itself moves, in shot 2 too. Shot 2 is drawn: the Sun and the Earth
have their true sizes beside each other in every frame, the distance is shortened. Shot 3 is
computed: field lines and the paths of single protons from ``make_field.py``, and the edge of the
danger zone that the simulation has before and in the magnetic storm. In the short film shot 3
runs through eight hours of the day with the field that ``make_storm_field.py`` computes from the
solar wind measured then, the danger zone of the simulation at the same time and the turning
Earth. Stars as in ``space_sky.py``.

    uv run --group viz python scripts/figures/make_sun_intro.py --fetch
    uv run --group viz python scripts/figures/make_sun_intro.py --frames <dir> --workers 4
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_console as mc
import make_globe as mg
import make_storm_video as sv
import space_sky as sky

W, H, FPS = sv.WIDTH, sv.HEIGHT, sv.FPS
SUN_S, WAY_S, SHIELD_S, FADE_S = 4.6, 6.0, 9.6, 0.5
LENGTH = SUN_S + WAY_S + SHIELD_S
PINS = mg.ROOT / "scripts/figures/space_sources.json"
FLARE = dt.datetime(2024, 5, 10, 6, 54, tzinfo=dt.UTC)  # peak of the X3.9 flare (NASA DONKI)
SUN_R = 794.0  # radius of the Sun in the images of 2048 pixels, which it is in the middle of
SUN_IN_EARTHS = 695_700 / 6_371  # radii in km
GAP = 2.6  # from the centre of the Sun to the Earth in the drawing, in radii of the Sun; really 215
SHOW_S, LEAVE_S, NEAR_S = 1.5, 2.7, 5.3  # both in view; the zoom starts; it ends
FIELD = mg.ROOT / "scripts/figures/magnetic_field.json"
STORM_S = 6.2  # of shot 3: the magnetic storm begins
EDGES = (65.2, 50.2)  # deg, magnetic latitude of the danger zone in the trace: before, and widest
# Shot 3 of the short film: hours of 10 May 2024, and the field of make_storm_field.py
REAL_FIELD = sky.FOLDER / "storm_field.npz"
REAL_FROM, REAL_TO, REAL_RED = 14.5, 22.25, 2.8  # the danger zone appears after so many seconds
KNOT = 600.0  # degrees of winding(), from which a line is left out
LEAP = 3.0  # radii of the Earth: a line that moves more in 5 min has joined another
BLUE, ENTERS = (92, 168, 255), (255, 226, 130)
SPEED = 52.0  # of the protons in shot 3, in points of their paths a second
GOLD = ((0, (0, 0, 0)), (40, (58, 14, 2)), (110, (190, 72, 8)), (185, (255, 168, 40)),
        (255, (255, 252, 226)))  # fmt: skip
GAS_PINS = mg.ROOT / "scripts/figures/sun_gas_sources.json"
GAS_URL = "https://api.helioviewer.org/v2/getJP2Image/?date=2024-05-10T{}:{}:00Z&sourceId=13"
GAS = sky.FOLDER / "sun304"
GAS_R = 1583.5  # radius of the Sun in these images of 4096 pixels (R_SUN in their headers)
FLARE_AT = (0.557, 0.245)  # right of and below the middle of the Sun, in its radii
GAS_FROM, GAS_LEFT, GAS_TO = (dt.datetime(2024, 5, 10, h, m, tzinfo=dt.UTC)
                              for h, m in ((6, 24), (8, 0), (10, 18)))  # fmt: skip
FIRE = ((0, (0, 0, 0)), (22, (40, 7, 1)), (60, (138, 36, 3)), (105, (232, 98, 12)),
        (165, (255, 184, 66)), (255, (255, 252, 230)))  # fmt: skip
Picture = np.ndarray[Any, Any]


def fetch() -> None:
    sky.FOLDER.mkdir(parents=True, exist_ok=True)
    for name, (url, sha256) in json.loads(PINS.read_text()).items():
        path = sky.FOLDER / name
        if not path.exists():
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=180) as r:
                path.write_bytes(r.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
            raise SystemExit(f"{path}: not the pinned file from {url}")
        print("ok", name)
    fetch_gas()


def fetch_gas() -> None:
    """The images of the short film, from the archive of the Helioviewer Project: 260 MB."""
    GAS.mkdir(parents=True, exist_ok=True)
    pins = json.loads(GAS_PINS.read_text())
    for name, sha256 in pins.items():
        path = GAS / name
        if not path.exists():
            url = GAS_URL.format(name[7:9], name[9:11])
            with urllib.request.urlopen(url, timeout=180) as r:
                path.write_bytes(r.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
            raise SystemExit(f"{path}: not the pinned file")
    print("ok", len(pins), "images of 304 angstrom")


def taken(path: Path) -> dt.datetime:
    return dt.datetime.strptime(path.name[:15], "%Y%m%d_%H%M%S").replace(tzinfo=dt.UTC)


@cache
def images() -> tuple[tuple[dt.datetime, Path], ...]:
    return tuple((taken(p), p) for p in sorted(sky.FOLDER.glob("*_2048_0131.jpg")))


@cache
def sun(n: int) -> Picture:
    """Brightness of image ``n`` from 0 to 255, without its label and the noise of the sky."""
    with Image.open(images()[n][1]) as im:
        small = im.convert("L").filter(ImageFilter.GaussianBlur(1.6)).resize((1024, 1024))
    grey = np.asarray(small, dtype=float).copy()
    y, x = np.mgrid[0:1024, 0:1024]
    r = np.hypot(x - 512, y - 512) / (SUN_R / 2)
    corner = np.median(grey[20:120, 20:120])
    grey[970:, :520] = corner  # the label
    grey = np.clip(grey - corner, 0, None) * 255 / (255 - corner)
    return grey * np.clip((1.27 - r) / 0.2, 0, 1)


def gold(grey: Picture, hues: Any = GOLD) -> Picture:
    at = [a for a, _ in hues]
    return np.stack([np.interp(grey, at, [c[q] for _, c in hues]) for q in range(3)], axis=2)


@cache
def gases() -> tuple[tuple[dt.datetime, Path], ...]:
    """When each image of 304 angstrom was taken, as its header says."""
    out = []
    for path in sorted(GAS.glob("*.jp2")):
        found = re.search(rb"<T_OBS>([^<Z]+)", path.read_bytes())
        assert found, path
        out.append((dt.datetime.fromisoformat(found[1].decode()).replace(tzinfo=dt.UTC), path))
    return tuple(out)


@lru_cache(8)
def gas_image(n: int) -> Picture:
    with Image.open(gases()[n][1]) as im:
        im.reduce = 1  # half the size
        return np.asarray(im.convert("L"), dtype=np.float32)


@cache
def gas_mask() -> Picture:
    """Nothing far from the Sun, where the image ends."""
    y, x = np.ogrid[0:2048, 0:2048]
    r = np.hypot(x - 1023.5, y - 1023.5) / (GAS_R / 2)
    mask: Picture = np.clip((1.28 - r) / 0.16, 0, 1).astype(np.float32)
    return mask


def gas(when: dt.datetime) -> Picture:
    """The gas of the Sun at any time: a mean of the images around it, the nearest count most."""
    away = np.array([(t - when).total_seconds() for t, _ in gases()])
    near = np.flatnonzero(np.abs(away) < 130)
    w = np.exp(-0.5 * (away[near] / 50) ** 2)
    grey = sum(float(a) * gas_image(int(n)) for a, n in zip(w / w.sum(), near, strict=True))
    grey = np.clip((grey * gas_mask() - 8) * 1.05, 0, 255)
    return gold(grey, FIRE)


def gas_clock(second: float) -> dt.datetime:
    """In the short film half an hour passes in a second, without a stop between the shots."""
    knots = (0.0, SUN_S, SUN_S + WAY_S)
    when = [(t - GAS_FROM).total_seconds() for t in (GAS_FROM, GAS_LEFT, GAS_TO)]
    return GAS_FROM + dt.timedelta(seconds=float(np.interp(second, knots, when)))


def ease(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def clock(second: float) -> dt.datetime:
    """Time of the images at a second of the film: slower around the flare."""
    first, last = images()[0][0], images()[-1][0]
    knots = (0.0, 1.5, 3.2, SUN_S)
    when = (first, FLARE - dt.timedelta(minutes=30), FLARE + dt.timedelta(minutes=35), last)
    t = float(np.interp(second, knots, [(w - first).total_seconds() for w in when]))
    return first + dt.timedelta(seconds=t)


def disc(when: dt.datetime) -> Picture:
    """The Sun at any time, between the two nearest images."""
    times = [t for t, _ in images()]
    n = min(max(sum(t <= when for t in times) - 1, 0), len(times) - 2)
    u = ease((when - times[n]) / (times[n + 1] - times[n]))
    return gold((1 - u) * sun(n) + u * sun(n + 1))


def scaled(picture: Picture, at: tuple[float, float], size: float
           ) -> tuple[slice, slice, Picture] | None:  # fmt: skip
    """A square picture drawn ``size`` pixels wide around ``at``, to a fraction of a pixel: the
    rows and columns of the frame that it touches, and what belongs there."""
    x0, y0 = max(math.floor(at[0] - size / 2), 0), max(math.floor(at[1] - size / 2), 0)
    x1, y1 = min(math.ceil(at[0] + size / 2), W), min(math.ceil(at[1] + size / 2), H)
    if x0 >= x1 or y0 >= y1:
        return None
    n = picture.shape[0]
    edge = math.ceil(n / size) + 1  # so that the box below lies inside the picture
    wide = [(edge, edge), (edge, edge)] + [(0, 0)] * (picture.ndim - 2)
    im = Image.fromarray(np.pad(np.clip(picture, 0, 255).astype(np.uint8), wide))
    box = [(a - c + size / 2) * n / size + edge
           for a, c in ((x0, at[0]), (y0, at[1]), (x1, at[0]), (y1, at[1]))]  # fmt: skip
    new = im.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS, box=tuple(box))
    return slice(y0, y1), slice(x0, x1), np.asarray(new, dtype=float)


def lay(canvas: Picture, light: Picture, at: tuple[float, float], radius: float,
        part: float = SUN_R / 2048) -> None:  # fmt: skip
    """Put the Sun around ``at``: no star shines through it. Its radius is ``part`` of the image."""
    y, x = np.ogrid[0:H, 0:W]
    far = np.hypot(x - at[0], y - at[1]) / radius
    canvas *= np.clip((far - 1.0) / 0.12, 0.0, 1.0)[..., None]
    if at[0] + 1.3 * radius > 0 and (new := scaled(light, at, radius / part)):
        rows, columns, add = new
        canvas[rows, columns] = 255 - (255 - canvas[rows, columns]) * (255 - add) / 255


@cache
def camera() -> tuple[mg.Array, mg.Array, mg.Array]:
    """A view of the Earth with the Sun on the left and the north up."""
    x = sv.START_S
    epoch = dt.datetime.fromisoformat(json.loads(sv.TRACE.read_text())["epoch_utc"])
    s = mg.sun_direction(epoch + dt.timedelta(seconds=x), x)
    towards = np.cross([0.0, 0.0, 1.0], s)
    towards = towards / np.linalg.norm(towards) + 0.28 * np.array([0.0, 0.0, 1.0])
    towards = towards / np.linalg.norm(towards)
    right = np.cross([0.0, 0.0, 1.0], towards)
    right = right / np.linalg.norm(right)
    return right, np.cross(towards, right), towards


@cache
def stars() -> Picture:
    """Wider than the frame, so that it can drift."""
    return sv.film().earth.sky.picture(camera(), (H, W + 200), (W / 2 + 100, H / 2), 0.9)


@lru_cache(16)
def earth(edge: float = 120.0, x: float = sv.START_S) -> tuple[Picture, Picture]:
    """The Earth with the danger zone beyond ``edge`` (120: without one), ``x`` seconds into the
    simulation, and how much of each pixel it covers."""
    e = sv.film().earth
    kept, level = e.cutoff, e.level
    e.look(camera())
    e.cutoff, e.level = [edge] * len(kept), np.full(len(kept), 3.0)
    k = int(np.searchsorted(sv.film().s.t, x))
    colour, _, _, rim = e.ground(k, x)
    e.cutoff, e.level, e.painted = kept, level, None
    rgb, cover = np.zeros((*e.rho.shape, 3)), np.zeros(e.rho.shape)
    rgb[e.disc] = colour * (1 - rim) + np.array([96.0, 168.0, 255.0]) * rim
    cover[e.disc] = 1.0
    reach = round(e.radius * 1.02)
    rows = slice(round(e.cy) - reach, round(e.cy) + reach)
    columns = slice(round(e.cx) - reach, round(e.cx) + reach)
    return rgb[rows, columns], cover[rows, columns]


def words(im: Image.Image, lines: list[sv.Line], left: int, alpha: float) -> Image.Image:
    big = im.resize((W * sv.Z, H * sv.Z), Image.Resampling.BICUBIC)
    layer = big.copy()
    d = ImageDraw.Draw(layer)
    for y, text, size, colour, face in lines:
        sv.film().text(d, (left, y), text, size, colour, face)
    return Image.blend(big, layer, alpha).resize((W, H), Image.Resampling.LANCZOS)


def sun_radius(second: float) -> float:
    """Of the Sun in shot 1, in pixels."""
    return (1120 + 150 * ease(second / SUN_S)) / 2 / 1.28


def scene(second: float) -> tuple[tuple[float, float], float, tuple[float, float], float]:
    """Shot 2: place and radius of the Sun and of the Earth, in pixels. One drawing under one
    camera, which steps back until both are in view and then closes in on the Earth."""
    back, near = ease(second / SHOW_S), ease((second - LEAVE_S) / (NEAR_S - LEAVE_S))
    first = sun_radius(SUN_S)
    radius = first + (390 - first) * back
    radius *= (245 * SUN_IN_EARTHS / 390) ** near
    if near == 0:
        x = 1330 + (530 - 1330) * back
        return (x, 560.0), radius, (x + GAP * radius, 560.0), radius / SUN_IN_EARTHS
    home = 530 + GAP * 390
    return (home - GAP * radius, 560.0), radius, (home, 560.0), radius / SUN_IN_EARTHS


def pointed(im: Image.Image, radius: float, alpha: float) -> Image.Image:
    """A ring round the flare, and its name beside the Sun."""
    z = sv.Z
    big = im.resize((W * z, H * z), Image.Resampling.BICUBIC)
    layer = big.copy()
    d = ImageDraw.Draw(layer)
    x, y = (c + radius * part for c, part in zip((1330, 560), FLARE_AT, strict=True))
    ring, end = 0.17 * radius, (1716.0, 938.0)
    way = math.hypot(end[0] - x, end[1] - y)
    edge = (x + (end[0] - x) * ring / way, y + (end[1] - y) * ring / way)
    d.ellipse([(x - ring) * z, (y - ring) * z, (x + ring) * z, (y + ring) * z], outline=mc.WHITE,
              width=3 * z)  # fmt: skip
    d.line([(edge[0] * z, edge[1] * z), (end[0] * z, end[1] * z)], fill=mc.WHITE, width=3 * z)
    sv.film().text(d, (1640, 944), "X3.9 flare", 44, mc.WHITE, mc.SEMI)
    return Image.blend(big, layer, alpha).resize((W, H), Image.Resampling.LANCZOS)


def eruption(second: float, moving: bool = False) -> Image.Image:
    when = gas_clock(second) if moving else clock(second)
    canvas = stars()[:, 100 : 100 + W].copy() * 0.55
    if moving:
        lay(canvas, gas(when), (1330, 560), sun_radius(second), GAS_R / 4096)
    else:
        lay(canvas, disc(when), (1330, 560), sun_radius(second))
    im = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
    lines: list[sv.Line] = [
        (300, f"{when:%d %B %Y}".upper().lstrip("0"), 38, mc.AMBER, mc.SEMI),
        (348, f"{when:%H:%M} UTC", 38, mc.AMBER, mc.MONO_MEDIUM),
        (424, "The Sun erupts.", 84, mc.WHITE, mc.SEMI),
        (560, "A powerful X3.9 flare, photographed", 36, mc.TEXT, mc.REGULAR),
        (606, "by NASA's Solar Dynamics Observatory", 36, mc.TEXT, mc.REGULAR),
        (1020, "Extreme ultraviolet, false colour. Images: NASA/SDO and the AIA science team.", 24,
         mc.MUTED, mc.REGULAR),
    ]  # fmt: skip
    if moving:
        lines[-1:] = [
            (980, "Real images of its hot gas: half an hour passes in each second.", 24, mc.TEXT,
             mc.REGULAR),
            (1020, "Extreme ultraviolet, false colour. NASA/SDO and the AIA science team.", 24,
             mc.MUTED, mc.REGULAR),
        ]  # fmt: skip
        im = pointed(im, sun_radius(second), ease((second - 0.9) / 0.4))
    return words(im, lines, 90, ease(second / 0.5))


def protons(second: float) -> Picture:
    """Drawn: streaks from the Sun, or from outside the frame once it is out of view."""
    at, radius, home, size = scene(second)
    dust = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(dust)
    rng = np.random.default_rng(11)
    start, phase = rng.uniform(-1, 1, 420), rng.uniform(0, 1, 420)
    fast, aim = rng.uniform(0.35, 0.75, 420), rng.uniform(-1, 1, 420)
    x0, spread = max(at[0] + radius * 0.8, -150.0), min(radius * 0.7, 420.0)
    reach = max(size * 1.9, 110.0)
    for a, p, v, b in zip(start, phase, fast, aim, strict=True):
        s = second * v - p
        if s < 0:
            continue
        s %= 1.0
        ends = [(x0 + (home[0] - x0) * q, 560 + a * spread * (1 - q) + b * reach * q)
                for q in (s, min(s + 0.022, 1.0))]  # fmt: skip
        bright = min(s / 0.1, 1.0) * min((1 - s) / 0.05, 1.0) * ease(second / 0.8)
        d.line(ends, fill=tuple(round(bright * c) for c in mc.PARTICLE), width=3)
    soft = np.asarray(dust.filter(ImageFilter.GaussianBlur(4)), dtype=float)
    return np.clip(np.asarray(dust, dtype=float) * 0.9 + 1.2 * soft, 0, 255)


def globe(canvas: Picture, home: tuple[float, float], size: float, look: tuple[Picture, Picture]
          ) -> Picture:  # fmt: skip
    """The Earth with its air, ``size`` pixels in radius."""
    rgb, cover = look
    y, x = np.mgrid[0:H, 0:W]
    far = np.hypot(x - home[0], y - home[1]) / size
    facing = np.clip(0.35 - (x - home[0]) / size / np.maximum(far, 1e-6), 0.12, 1)
    air = np.where(far > 1, np.exp(-(far - 1) / 0.05), 0) * 0.7 * facing
    canvas = canvas * (1 - air[..., None]) + np.array([96.0, 170.0, 255.0]) * air[..., None]
    wide = 2 * 1.02 * size
    ball, mask = scaled(rgb, home, wide), scaled(255 * cover, home, wide)
    if ball and mask:
        rows, columns, a = ball[0], ball[1], mask[2][..., None] / 255
        canvas[rows, columns] = canvas[rows, columns] * (1 - a) + ball[2] * a
    return canvas


HEADLINE: sv.Line = (110, "Fast protons reach Earth within hours.", 64, mc.WHITE, mc.SEMI)
NOTE: sv.Line = (1020, "Sun and Earth: sizes to scale, distance shortened, particles drawn. "
                 "Stars: real positions. Images: NASA.", 24, mc.MUTED, mc.REGULAR)  # fmt: skip


def journey(second: float, when: dt.datetime | None = None) -> Image.Image:
    """Drawn: the Earth beside the Sun in true size, then closer to it with the particles. The Sun
    is the last image of shot 1, or its moving gas at the time ``when``."""
    drift = round(100 * ease(second / WAY_S))
    canvas = stars()[:, 100 + drift : 100 + drift + W].copy()
    canvas *= 0.55 + 0.45 * ease(second / SHOW_S)
    at, radius, home, size = scene(second)
    if when is None:
        lay(canvas, disc(images()[-1][0]), at, radius)
    elif at[0] + 1.3 * radius > 0:
        lay(canvas, gas(when), at, radius, GAS_R / 4096)
    canvas = 255 - (255 - canvas) * (255 - protons(second)) / 255
    look = earth() if when is None else earth(x=real_x(REAL_FROM))
    canvas = globe(canvas, home, size, look)
    im = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
    label = ease((second - 1.2) / 0.4) * (1 - ease((second - LEAVE_S) / 0.4))
    if label > 0:
        ring = im.resize((W * sv.Z, H * sv.Z), Image.Resampling.BICUBIC)
        hx, hy, q = home[0] * sv.Z, home[1] * sv.Z, 17 * sv.Z
        ImageDraw.Draw(ring).ellipse((hx - q, hy - q, hx + q, hy + q), outline=mc.WHITE, width=3)
        im = Image.blend(im, ring.resize((W, H), Image.Resampling.LANCZOS), label)
        im = words(im, [(600, "Earth, to scale", 40, mc.WHITE, mc.SEMI)], round(home[0]) + 32,
                   label)  # fmt: skip
    im = words(im, [NOTE], 90, ease((second - 0.8) / 0.6))
    return words(im, [HEADLINE], 90, ease((second - 3.9) / 0.6))


@cache
def magnet() -> tuple[dict[str, Any], Picture]:
    """Field lines and paths, and the matrix from their axes to right, up and towards."""
    import make_field as mf

    return json.loads(FIELD.read_text()), np.stack(camera()) @ mf.axes()[0].T


@cache
def lines() -> tuple[Picture, Picture]:
    """By level, line and point as seen by the camera; and which lines are drawn: not those that
    open, leap from level to level or pass in front of the Earth."""
    d, turn = magnet()
    at = np.array([d["lines"][str(k)] for k in d["levels"]]) @ turn.T
    ends = np.linalg.norm(at[:, :, -1], axis=2)
    closed, open_ = (ends < 1.3).all(axis=0), (ends > 1.3).all(axis=0)  # at every level
    jump = np.linalg.norm(np.diff(at, axis=0), axis=3).max(axis=(0, 2))
    front = ((np.hypot(at[..., 0], at[..., 1]) < 0.95) & (at[..., 2] > 1.2)).any(axis=(0, 2))
    front |= closed & (at[..., 2].max(axis=(0, 2)) > 9)  # a loop towards the camera
    return at, (((closed & (jump < 5)) | (open_ & (jump < 7))) & ~front).astype(float)


@cache
def paths(level: str, kind: str) -> list[Picture]:
    """As seen by the camera. Left out: those that turn in front of the Earth or behind it."""
    d, turn = magnet()
    at = [np.array(path) @ turn.T for path in d["tracks"][level][kind]]
    if kind == "turned":
        at = [p for p in at if np.hypot(p[:, 0], p[:, 1]).min() > 1.6]
    return at


def view(second: float, closest: float = 150.0) -> tuple[tuple[float, float], float]:
    """Shot 3: where the Earth is and its radius. It starts as shot 2 ends."""
    _, _, first, size = scene(WAY_S)
    back, near = ease(second / 1.8), ease((second - 3.4) / 1.6)
    at = (first[0] + (1020 - first[0]) * back, 560 + 30 * back)
    return at, size * (88 / size) ** back * (closest / 88) ** near


def real_hour(second: float) -> float:
    """Of 10 May 2024, at a second of shot 3 in the short film."""
    return REAL_FROM + (REAL_TO - REAL_FROM) * min(max(second / SHIELD_S, 0.0), 1.0)


def winding(path: Picture) -> Picture:
    """All turns of each line added up, in degrees: about 180 to 560 for a field line. The model
    winds a few into a knot where its field vanishes at the edge."""
    step = np.diff(path, axis=-2)
    step = step / np.maximum(np.linalg.norm(step, axis=-1, keepdims=True), 1e-9)
    along = (step[..., 1:, :] * step[..., :-1, :]).sum(axis=-1)
    out: Picture = np.degrees(np.arccos(np.clip(along, -1, 1))).sum(axis=-1)
    return out


def real_x(hour: float) -> float:
    """Seconds into the simulation."""
    epoch = dt.datetime.fromisoformat(json.loads(sv.TRACE.read_text())["epoch_utc"])
    day = dt.datetime(2024, 5, 10, tzinfo=dt.UTC)
    return (day - epoch).total_seconds() + 3600 * hour


def facing(hour: float) -> Picture:
    """From the axes of the field at an hour to right, up and towards: the axis of the magnet goes
    round with the Earth."""
    import make_field as mf

    when = dt.datetime(2024, 5, 10, tzinfo=dt.UTC) + dt.timedelta(hours=hour)
    out: Picture = np.stack(camera()) @ mf.axes(when)[0].T
    return out


@cache
def real() -> dict[str, Any]:
    """The computed field and protons, all as seen by the camera."""
    with np.load(REAL_FIELD) as f:
        d = {k: f[k] for k in f.files}
    hours = d["hours"]
    at = np.stack([p @ facing(h).T for p, h in zip(d["lines"] / 200.0, hours, strict=True)])
    front = ((np.hypot(at[..., 0], at[..., 1]) < 0.95) & (at[..., 2] > 1.2)).any(axis=2)
    soft = np.ones(7) / 7  # those in front of the Earth go and come within half an hour
    clear = np.stack([np.convolve(np.pad(c, 3, mode="edge"), soft, "valid")
                      for c in (~front).T.astype(float)], axis=1)  # fmt: skip
    clear = clear * (winding(at) < KNOT)
    tracks = []
    for path, hour, kind in zip(np.split(d["paths"] / 200.0, d["ends"][:-1]), d["when"], d["kind"],
                                strict=True):  # fmt: skip
        p = path @ facing(float(hour)).T
        if kind == 1 or np.hypot(p[:, 0], p[:, 1]).min() > 1.6:
            tracks.append((float(hour), int(kind), p))
    return {"hours": hours, "lines": at, "clear": clear, "tracks": tracks,
            "pressure": d["drivers"][:, 0]}  # fmt: skip


Lines = list[tuple[Picture, float]]  # a field line, and how bright it is
Streaks = list[tuple[Picture, float, float, bool]]  # a path, how far along, brightness, arrives


def real_lines(hour: float) -> Lines:
    """The lines move between two moments 5 min apart. One that has opened, closed or joined
    another gives way to its new shape: that is how the field itself changes."""
    d = real()
    k = float(np.interp(hour, d["hours"], np.arange(len(d["hours"]))))
    n = min(int(k), len(d["hours"]) - 2)
    u, a, b = k - n, d["lines"][n], d["lines"][n + 1]
    back = [np.linalg.norm(p[:, -1], axis=1) < 1.3 for p in (a, b)]
    same = (back[0] == back[1]) & (np.linalg.norm(b - a, axis=2).max(axis=1) < LEAP)
    before, after = (1 - u) * d["clear"][n], u * d["clear"][n + 1]
    out: Lines = []
    for p, q, one, v, w in zip(a, b, same, before, after, strict=True):
        if one:
            out.append((p + u * (q - p), float(v + w)))
        else:
            out += [(p, float(v)), (q, float(w))]
    return out


def real_streaks(second: float) -> Streaks:
    out: Streaks = []
    for hour, kind, path in real()["tracks"]:
        middle = (hour - REAL_FROM) / (REAL_TO - REAL_FROM) * SHIELD_S
        k = (second - middle) * SPEED + len(path) / 2
        if 0 < k < len(path) + 4:
            out.append((path, k, 1.0, kind == 1))
    return out


def model_lines(storm: float) -> Lines:
    every, drawn = lines()
    step = storm * (len(every) - 1)
    n = min(int(step), len(every) - 2)
    shape = every[n] + (step - n) * (every[n + 1] - every[n])
    return [(p, float(w)) for p, w in zip(shape, drawn, strict=True)]


def model_streaks(second: float, storm: float) -> Streaks:
    rng = np.random.default_rng(5)
    out: Streaks = []
    for level, kind, when in (
        ("3", "turned", 1 - storm),
        ("7", "turned", storm),
        ("3", "arrived", 1 - storm),
        ("7", "arrived", storm),
    ):
        for path in paths(level, kind):
            k = (second * SPEED + rng.uniform(0, 1e3)) % (len(path) + 8.0)
            if when > 0 and k < len(path) + 4:
                out.append((path, k, when, kind == "arrived"))
    return out


def strokes(second: float, at: tuple[float, float], size: float, shape: Lines, streaks: Streaks
            ) -> Picture:  # fmt: skip
    """Field lines and protons, as light to add. What is behind the Earth is not drawn."""
    z = 2
    thin, dust = Image.new("RGB", (W * z, H * z)), Image.new("RGB", (W * z, H * z))

    def pixels(p: Picture) -> tuple[Picture, Picture]:
        hidden = (np.hypot(p[:, 0], p[:, 1]) < 1.0) & (p[:, 2] < 0)
        return np.stack([at[0] + size * p[:, 0], at[1] - size * p[:, 1]], 1) * z, ~hidden

    d = ImageDraw.Draw(thin)
    shown = ease((second - 0.5) / 1.3)
    for path, w in sorted(shape, key=lambda one: one[1]):  # the brightest on top
        if w == 0:
            continue
        q, seen = pixels(path)
        far = np.linalg.norm(path, axis=1)
        light = w * shown * np.clip(1.15 - far / 26, 0.25, 1)
        light *= np.interp(path[:, 2], [-8, 8], [0.3, 0.8])
        for k in range(len(q) - 1):
            if seen[k] and seen[k + 1]:
                d.line([tuple(q[k]), tuple(q[k + 1])], width=3,
                       fill=tuple(round(float(light[k]) * c) for c in BLUE))  # fmt: skip
    d = ImageDraw.Draw(dust)
    for path, k, when, arrives in streaks:
        span = np.linspace(k - 5, k, 8).clip(0, len(path) - 1)
        p = np.stack([np.interp(span, np.arange(len(path)), path[:, i]) for i in range(3)], 1)
        q, seen = pixels(p)
        bright = when * ease(second / 0.8) * min(k / 8, 1.0)
        bright *= 1.0 if arrives else min(max(len(path) - k, 0) / 12, 1.0)
        hue = ENTERS if arrives else mc.PARTICLE
        for a in range(len(q) - 1):
            if seen[a] and seen[a + 1]:
                fade = bright * (0.2 + 0.8 * a / (len(q) - 2))
                d.line([tuple(q[a]), tuple(q[a + 1])], width=3 * z - 1,
                       fill=tuple(round(fade * c) for c in hue))  # fmt: skip
    out = np.zeros((H, W, 3))
    for im, wide, gain in ((thin, 5, 0.7), (dust, 4, 1.2)):
        small = im.resize((W, H), Image.Resampling.LANCZOS)
        soft = np.asarray(small.filter(ImageFilter.GaussianBlur(wide)), dtype=float)
        out += np.asarray(small, dtype=float) * 0.9 + gain * soft
    rows = np.interp(np.arange(H), [240, 310, 985, 1015], [0.3, 1, 1, 0.3])  # behind the words
    return np.clip(out, 0, 255) * rows[:, None, None]


MODEL_WORDS = (
    (0.5, 3.2, "Earth's magnetic field turns most of them away."),
    (3.5, 5.9, "Near the poles they get in. This is the danger zone."),
    (6.2, 99.0, "A magnetic storm weakens the shield: the danger zone grows."),
)
REAL_WORDS = (
    (0.4, 2.5, "Earth's magnetic field turns most of them away."),
    (2.8, 4.8, "Near the poles they get in. This is the danger zone."),
    (5.1, 99.0, "The storm distorts the shield: the danger zone grows."),
)


def red_earth(second: float, moving: bool) -> tuple[Picture, Picture]:
    """The Earth of shot 3 with the danger zone that comes into view."""
    if moving:
        x = real_x(real_hour(second))
        edge = float(np.interp(x, sv.film().s.t, sv.film().s.cutoff))
        rgb, (plain, cover), since = earth(edge, x)[0], earth(x=x), REAL_RED
    else:
        step = ease((second - STORM_S) / 2.0) * 10
        n = min(int(step), 9)
        low, high = (earth(EDGES[0] + (EDGES[1] - EDGES[0]) * k / 10) for k in (n, n + 1))
        rgb, (plain, cover), since = low[0] + (step - n) * (high[0] - low[0]), earth(), 3.5
    return plain + ease((second - since) / 0.7) * (rgb - plain), cover


def shield(second: float, moving: bool = False) -> Image.Image:
    """Computed: what the field of the Earth does to protons, before and in a magnetic storm; or,
    if it is ``moving``, hour by hour in the storm of May 2024."""
    at, size = view(second, 108.0 if moving else 150.0)  # the edge of the field stays in view
    storm = ease((second - STORM_S) / 2.0)
    canvas = stars()[:, 200 : 200 + W].copy() * (1 - 0.35 * ease(second / 1.5))
    early = 1 - ease(second / 0.7)
    if early > 0:
        canvas = 255 - (255 - canvas) * (255 - early * protons(WAY_S + second)) / 255
    canvas = globe(canvas, at, size, red_earth(second, moving))
    hour = real_hour(second)
    if moving:
        light = strokes(second, at, size, real_lines(hour), real_streaks(second))
    else:
        light = strokes(second, at, size, model_lines(storm), model_streaks(second, storm))
    canvas = 255 - (255 - canvas) * (255 - light) / 255
    im = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
    if second < 0.5:  # those of shot 2 go
        im = words(im, [HEADLINE, NOTE], 90, 1 - ease(second / 0.45))
    for a, b, text in REAL_WORDS if moving else MODEL_WORDS:
        shown = ease((second - a) / 0.4) * (1 - ease((second - b) / 0.3))
        if shown > 0:
            im = words(im, [(110, text, 60, mc.WHITE, mc.SEMI)], 90, shown)
    key = ease((second - 1.0) / 0.5)
    im = words(im, [(192, "Turned away", 34, mc.PARTICLE, mc.SEMI)], 90, key)
    im = words(im, [(192, "Getting in", 34, ENTERS, mc.SEMI)], 330, key)
    note = (
        "Computed: field lines (Tsyganenko 1989 model) and paths of 10 MeV protons, a selection. "
        "Red: danger zone in the simulation, 10 May 2024."
    )
    if moving:
        d = real()
        press = float(np.interp(hour, d["hours"], d["pressure"]))
        clock = f"{int(hour):02d}:{int(hour * 60) % 60:02d} UTC"
        im = words(im, [(192, clock, 34, mc.AMBER, mc.MONO_MEDIUM)], 620, key)
        im = words(im, [(192, f"Solar wind pressure {press:.0f} nPa, usually about 2", 34, mc.TEXT,
                         mc.REGULAR)], 830, key)  # fmt: skip
        note = (
            "Computed from the solar wind measured on 10 May 2024 (NASA OMNI): field lines "
            "(TS05 model) and paths of 10 MeV protons, a selection. Red: danger zone."
        )
    return words(im, [(1020, note, 24, mc.MUTED, mc.REGULAR)], 90, ease((second - 0.5) / 0.6))


def hurried(second: float) -> float:
    """For the short film: second of the whole opening at a second of the short one."""
    whole = np.cumsum([0.0, SUN_S, WAY_S, SHIELD_S])
    short = np.cumsum([0.0, SUN_S / 1.45, WAY_S / 1.25, SHIELD_S / 1.1])
    return float(np.interp(second, short, whole))


def frame(n: int, short: bool = False) -> Image.Image:
    second = hurried(n / FPS) if short else n / FPS
    if second < SUN_S - FADE_S:
        return eruption(second, moving=short)
    when = gas_clock(second) if short else None
    if second < SUN_S:
        u = ease((second - SUN_S + FADE_S) / FADE_S)
        return Image.blend(eruption(second, moving=short), journey(0.0, when), u)
    if second < SUN_S + WAY_S:
        return journey(second - SUN_S, when)
    return shield(second - SUN_S - WAY_S, moving=short)


def total(short: bool = False) -> int:
    return round((SUN_S / 1.45 + WAY_S / 1.25 + SHIELD_S / 1.1 if short else LENGTH) * FPS)


def render(job: tuple[Path, int, bool]) -> int:
    folder, n, short = job
    path = folder / f"{n:04d}.png"
    if not path.exists():
        part = path.with_suffix(".part")
        frame(n, short).save(part, "PNG", compress_level=2)
        part.rename(path)
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true", help="download the images and the stars")
    ap.add_argument("--frames", type=Path, default=None, help="folder for the single frames")
    ap.add_argument(
        "--short",
        action="store_true",
        help="for the short film: faster, the gas of the Sun and the field lines move",
    )
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    if args.fetch:
        fetch()
    if args.frames is not None:
        args.frames.mkdir(parents=True, exist_ok=True)
        if args.short:
            real()
        stars(), earth()  # once, before the workers fork: loading it takes 2.6 GB for a moment
        with ProcessPoolExecutor(args.workers) as pool:  # raises if a worker dies
            for _ in pool.map(
                render, [(args.frames, n, args.short) for n in range(total(args.short))]
            ):
                pass
        print(f"{total(args.short)} frames")


if __name__ == "__main__":
    main()
