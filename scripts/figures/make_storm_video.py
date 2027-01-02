"""The May 2024 storm with everything at once, as a video and a GIF (DL-263).

Reads ``docs/results/video_trace.json`` (four full simulations, ``video_trace.py``); no simulation
is run. Two teams of four satellites fly through the same measured storm: A switches off for as
long as its storm alarm is on, B only near the danger zones and with few switch-ons. Satellite 4
falls silent in both teams at the same time.

States, areas, observations and numbers are recorded. The particles are illustrative, and the
satellites are drawn wider apart than they fly. Images and fonts: ``make_console.py --fetch``.

    uv run python scripts/figures/make_storm_video.py --still <dir>/sheet.png
    uv run --group viz python scripts/figures/make_storm_video.py --frames <dir> --workers 4
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_console as mc
import make_globe as mg
import satellite_model as sm
import space_sky as sky
from demo_trace import invariant_grid

from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis

TRACE = mg.ROOT / "docs/results/video_trace.json"
MP4 = mg.ROOT / "docs/media/astramesh_may_2024.mp4"
GIF = mg.ROOT / "docs/media/astramesh_may_2024.gif"
WIDTH, HEIGHT, Z, FPS = 1920, 1080, 2, 30
OPEN_S, CLOSE_S, FADE_S = 3.8, 6.5, 0.5
# Hours after the start of the run and the simulated seconds per second of video from there on
PACE = ((60.7, 1000.0), (66.35, 3000.0), (69.25, 900.0), (71.1, 500.0), (72.45, 0.0))
GIF_SIZE, GIF_STEP, GIF_MS = (800, 450), 7, 110
MARGIN_DEG, GUARD_S, FLASH_S = 5.0, 120.0, 540.0
LARGE_FLASH_S = 600.0  # in the large boxes: no flicker between two observations in a row
READ_S = 2600.0  # simulated time for which the caption of the exposure stays
SPREAD_DEG = 4.5

TEAMS = (("baseline", "A", "Off until the storm is over", (20, 84, 950, 742)),
         ("together", "B", "Off only near the danger zones", (970, 84, 1900, 742)))  # fmt: skip
GLOBE = (926, 654)  # size of the picture in a panel
RADIUS, CENTRE = 226, (286, 342)
LINE_BOX = (20, 754, 1900, 1042)
PLOT_X = (250, 1880)
FLUX_Y = (772, 848)
LANES = (862, 942)
LANE_H = 17
# The strip of the short film: one row for the storm and one for each team
KEY_Y, STORM_Y, ROWS, ROW_H, HOURS_Y = 781, (804, 868), (882, 942), 50, 1006

OBSERVED: mg.Colour = (92, 230, 140)
READY: mg.Colour = (64, 178, 255)
RESTART: mg.Colour = (255, 184, 72)
OFF: mg.Colour = (232, 74, 66)
STANDBY: mg.Colour = (74, 96, 128)
EXPOSED: mg.Colour = (255, 52, 120)
LOST: mg.Colour = (112, 116, 124)
BELT: mg.Colour = (206, 92, 226)
STATES: dict[str, tuple[mg.Colour, str]] = {
    "observed": (OBSERVED, "OBSERVING"), "ready": (READY, "ON"),
    "restart": (RESTART, "RESTARTING"), "alarm": (OFF, "OFF: storm alarm"),
    "danger": (OFF, "OFF: danger zone"), "belt": (BELT, "OFF: South Atlantic"),
    "standby": (STANDBY, "STANDBY"), "exposed": (EXPOSED, "ON IN DANGER"), "lost": (LOST, "SILENT"),
}  # fmt: skip
# What is on in a satellite. In the simulation protection switches the instrument; the rest runs in
# every mode. Of a silent satellite nobody knows.
WORKS = {"observed": "ON", "ready": "ON", "exposed": "ON", "restart": "WARM-UP"}
SYSTEMS = ("Instrument", "Computer", "Navigation", "Power", "Radio")
CARD = (584, 12, 912, 152, 160)  # in a panel: left, top, right, height, distance to the next
MODEL = (164, 112)
# The boxes of the short film, for a phone: fewer and larger words
LARGE = (552, 12, 914, 152, 160)
SAYS = {
    "observed": ("OBSERVING", "instrument on"), "ready": ("ON", "ready"),
    "restart": ("RESTARTING", "warming up"), "alarm": ("OFF", "storm alarm"),
    "danger": ("OFF", "danger zone"), "belt": ("OFF", "radiation belt"),
    "standby": ("STANDBY", "no target"), "exposed": ("ON IN DANGER", "instrument on"),
    "lost": ("SILENT", "no contact"),
}  # fmt: skip
Line = tuple[int, str, float, mg.Colour, str]  # height, words, size, colour, font
Bar = tuple[int, str, float, mg.Colour]  # height, name, share, colour


def pieces() -> list[tuple[float, float, float]]:
    """(video second, simulated second, speed) at the start of each part of ``PACE``."""
    out, at = [], OPEN_S
    for (h, speed), (nxt, _) in pairwise((*PACE, PACE[-1])):
        out.append((at, 3600 * h, speed))
        at += 3600 * (nxt - h) / speed if speed else 0.0
    return out


START_S, STOP_S = 3600 * PACE[0][0], 3600 * PACE[-1][0]
MOVE_END = pieces()[-1][0]
LENGTH = MOVE_END + CLOSE_S


def simulated(second: float) -> float:
    """Simulated time at a second of the video."""
    at, start, speed = [p for p in pieces() if p[0] <= max(second, OPEN_S)][-1]
    return min(start + (max(second, OPEN_S) - at) * speed, STOP_S)


def within(stretches: list[list[float]], x: float) -> bool:
    return any(a <= x < b for a, b in stretches)


class Story:
    """What each satellite does at any time, from the trace."""

    def __init__(self, trace: dict[str, Any]) -> None:
        self.trace = trace
        self.lost = trace["lost"]
        self.t = np.asarray(trace["t_s"], dtype=float)
        self.flux = np.array([np.nan if f is None else f for f in trace["flux_pfu"]], dtype=float)
        self.cutoff = np.asarray(trace["cutoff_deg"], dtype=float)
        self.invariant = np.asarray(trace["invariant_deg"], dtype=float)
        self.epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
        self.n = len(trace["limits_pfu"])
        self.runs = {team: trace["arms"][f"{team}_lost"] for team, *_ in TEAMS}
        self.made = {team: [g for g in run["observations"]
                            if g["outcome"] == "completed" and START_S <= g["start_s"] < STOP_S]
                     for team, run in self.runs.items()}  # fmt: skip
        self.captions = self.written()

    def clock(self, x: float) -> str:
        return f"{self.epoch + dt.timedelta(seconds=x):%H:%M}"

    def exposed(self, team: str, j: int) -> list[list[float]]:
        """Stretches ready to observe while protons above the limit arrive."""
        return [[max(a, c), min(b, d)] for a, b in self.runs[team]["ready_s"][j]
                for c, d in self.trace["danger_s"][j] if a < d and c < b]  # fmt: skip

    def state(self, team: str, j: int, x: float, glow: float = FLASH_S) -> str:
        """``glow``: how long short events stay visible, 0 for what is true at ``x``."""
        run, tr = self.runs[team], self.trace
        if j == self.lost["spacecraft"] and x >= self.lost["t_s"]:
            return "lost"
        if any(a <= x < b + glow for a, b in self.exposed(team, j)):
            return "exposed"
        if any(g["spacecraft"] == j and g["start_s"] <= x < g["stop_s"] + glow
               for g in self.made[team]):  # fmt: skip
            return "observed"
        if within(run["ready_s"][j], x):
            return "ready"
        if within(run["power_s"][j], x):
            return "restart"
        alarm = within(tr["alarm_s"][j], x)
        if team == "baseline":
            return "alarm" if alarm else "belt"
        if alarm and self.near(j, x):
            return "danger"
        return "belt" if within(tr["zone_s" if alarm else "map_s"][j], x) else "standby"

    def all_off(self, team: str, x: float) -> bool:
        """Whether protection keeps off every satellite of the team that still answers."""
        states = [self.state(team, j, x, 0.0) for j in range(self.n)]
        return all(s in ("alarm", "danger", "belt", "lost") for s in states)

    def off_times(self, team: str, step: float = 60.0) -> list[tuple[float, float]]:
        """Stretches of the video in which the whole team is off."""
        out: list[tuple[float, float]] = []
        for at in np.arange(START_S, STOP_S, step):
            if self.all_off(team, float(at)):
                joined = bool(out) and out[-1][1] == at
                out[-1:] = [(out[-1][0], at + step)] if joined else [*out[-1:], (at, at + step)]
        return out

    def near(self, j: int, x: float) -> bool:
        at = np.linspace(x - GUARD_S, x + GUARD_S, 9)
        lat = np.interp(at, self.t, self.invariant[j])
        return bool((lat >= np.interp(at, self.t, self.cutoff) - MARGIN_DEG).any())

    def written(self) -> list[tuple[float, str]]:
        """Captions at the times of the recorded events they tell of."""
        tr, gone = self.trace, float(self.lost["t_s"])
        caught = [(a, j + 1) for j in range(self.n) for a, _ in self.exposed("baseline", j)
                  if START_S <= a < STOP_S]  # fmt: skip
        if len(caught) != 1 or any(self.exposed("together", j) for j in range(self.n)):
            raise ValueError("another exposure than the one the captions tell of")
        all_off = max(own[0][0] for own in tr["alarm_s"] if own)
        b = self.made["together"]
        only_b = [g for g in b if all_off <= g["start_s"] < gone
                  and not any(within(own, g["start_s"])
                              for own in self.runs["baseline"]["ready_s"])]  # fmt: skip
        if not only_b:
            raise ValueError("team B makes nothing while team A is off")
        first = only_b[0]
        j = first["spacecraft"]
        woke = max(x for x, _ in self.runs["together"]["power_s"][j] if x < first["start_s"])
        whole = {g["task"] for g in tr["arms"]["together"]["observations"]
                 if g["spacecraft"] == self.lost["spacecraft"]}  # fmt: skip
        taken = [g for g in b if g["start_s"] > gone and g["task"] in whole]
        if not taken:
            raise ValueError("the takeover is not the one the captions tell of")
        k = taken[0]["spacecraft"]
        may = max(b for _, b in tr["alarm_s"][k] if b < taken[0]["start_s"])
        return [
            (START_S, "Two teams of four satellites fly into the same storm."),
            (
                caught[0][0],
                f"The storm beats the warning: satellite {caught[0][1]} on team A is exposed.",
            ),
            (caught[0][0] + READ_S, "The storm keeps growing."),
            (all_off, "Team A switches its instruments off and waits."),
            (woke, "Team B uses a safe gap to observe the ionosphere while team A is off."),
            (PACE[1][0] * 3600, "Fast forward: three hours later."),
            (gone, "Satellite 4 falls silent in both teams."),
            (may, f"Protons fall below the limit of satellite {k + 1}: it may work again."),
            (
                taken[0]["start_s"],
                f"On team B, satellite {k + 1} takes over work from "
                f"satellite {self.lost['spacecraft'] + 1}.",
            ),
        ]

    def caption(self, x: float) -> str:
        return [text for at, text in self.captions if at <= x][-1]

    def share(self, arm: str) -> float:
        run = self.trace["arms"][arm]
        return float(run["utility"] / run["quiet"])


class Earth(mc.Earth):
    """The console's Earth at another size, with the closed areas over the South Atlantic."""

    def __init__(self, trace: dict[str, Any], axes: tuple[mg.Array, mg.Array, mg.Array],
                 day: mg.Array, night: mg.Array, belt: dict[str, Any]) -> None:  # fmt: skip
        w, h = GLOBE[0] * Z, GLOBE[1] * Z
        mg.Globe.__init__(self, trace, axes, RADIUS * Z, (CENTRE[0] * Z, CENTRE[1] * Z), (h, w))
        self.painted = None
        self.day, self.night = day, night
        flux = [1.0 if f is None else f for f in trace["frames"]["flux_pfu"]]
        self.level = np.log10(np.maximum(np.array(flux, dtype=float), 1.0))
        self.cutoff = trace["frames"]["cutoff_deg"]
        self.start = dt.datetime.fromisoformat(trace["epoch_utc"])
        lats = trace["invariant_grid"]["lat_deg"]
        self.d_lat = lats[1] - lats[0]
        rows, columns = np.nonzero(self.disc)
        self.across = ((columns - self.cx) / self.radius)[:, None]
        self.upward = ((self.cy - rows) / self.radius)[:, None]
        self.depth = np.sqrt(np.clip(1.0 - self.across**2 - self.upward**2, 0.0, 1.0))
        self.sky = sky.Sky(self.start)
        air, self.air_at = np.where(self.rho > 1, self.rho - 1, 9.0), np.maximum(self.rho, 1e-6)
        self.air = (np.exp(-air / 0.012) * 0.8 + np.exp(-air / 0.05) * 0.3)[..., None]
        self.belt = {k: np.asarray(belt[k], dtype=float) for k in ("map", "zone")}
        self.belt_step = belt["lat_deg"][1] - belt["lat_deg"][0]

    def space(self, x: float) -> mg.Array:
        """Stars and the air round the Earth, bright where the Sun lights it."""
        h, w = self.rho.shape
        axes = (self.right, self.up, self.towards)
        base = self.sky.picture(axes, (h, w), (self.cx, self.cy))
        rows, columns = np.mgrid[0:h, 0:w]
        sun = mg.sun_direction(self.start + dt.timedelta(seconds=float(x)), x)
        lit = ((columns - self.cx) * float(self.right @ sun)
               + (self.cy - rows) * float(self.up @ sun)) / self.radius / self.air_at  # fmt: skip
        glow = np.clip(self.air * (0.22 + 0.78 * np.clip(lit + 0.35, 0, 1)[..., None]), 0, 1)
        out: mg.Array = base * (1 - glow) + np.array([96.0, 170.0, 255.0]) * glow
        return out

    def closed(self, kind: str, lon: mg.Array) -> mg.Array:
        """How far inside the closed area each pixel of the disc is, 0 to 1."""
        g, step = self.belt[kind], self.belt_step
        fi = (self.lat + 90.0) / step
        fj = ((lon + 180.0) % 360.0) / step
        i = np.clip(fi.astype(int), 0, g.shape[0] - 2)
        j = np.clip(fj.astype(int), 0, g.shape[1] - 2)
        u, v = fi - i, fj - j
        out: mg.Array = ((1 - u) * ((1 - v) * g[i, j] + v * g[i, j + 1])
                         + u * ((1 - v) * g[i + 1, j] + v * g[i + 1, j + 1]))  # fmt: skip
        return out

    def team(self, k: int, x: float, margin: bool, zone: bool) -> mg.Array:
        """The Earth for one team: with the margin line, and the wider zone during an alarm."""
        if self.painted is None or self.painted[0] != x:
            self.painted = (x, self.ground(k, x))
            self.base = self.space(x)
        colour, beyond, lon, rim = self.painted[1]
        inside = self.closed("zone" if zone else "map", lon)
        a = np.clip((inside - 0.35) / 0.3, 0, 1) * 0.42
        a = (a + np.exp(-(((inside - 0.5) / 0.16) ** 2)) * 0.4)[:, None]
        colour = colour * (1 - a) + np.array(BELT, dtype=float) * a
        if margin:
            line = np.exp(-(((beyond + MARGIN_DEG) / 0.33) ** 2))
            line = (line * (np.sin(np.radians(lon * 30)) > -0.2))[:, None] * 0.9
            colour = colour * (1 - line) + np.array(mc.AMBER, dtype=float) * line
        pixels = self.base.copy()
        pixels[self.disc] = colour * (1 - rim) + np.array([96.0, 168.0, 255.0]) * rim
        return pixels


class Film:
    for_phone = False  # larger words in the boxes

    def __init__(self, trace: dict[str, Any]) -> None:
        self.s, self.trace = Story(trace), trace
        epoch = self.s.epoch
        axis = dipole_axis(decimal_year(epoch))
        radius_km = mg.R_EARTH_KM + trace["altitude_km"]
        frames = {k: trace[k] for k in ("t_s", "flux_pfu", "cutoff_deg", "lat_deg", "lon_deg")}
        globe = {"frames": frames, "epoch_utc": trace["epoch_utc"],
                 "altitude_km": trace["altitude_km"],
                 "invariant_grid": invariant_grid(radius_km * 1e3, axis)}  # fmt: skip
        self.position = mg.track(globe)
        self.ratio = radius_km / mg.R_EARTH_KM
        self.east = (10.0, 48.0)
        axes = mg.view(self.position, self.east[0], mc.NORTH_DEG)
        day, night = self.image("day.jpg"), self.image("night.jpg")
        self.earth = Earth(globe, axes, day, night, trace["grid"])
        n = np.cross(self.position(START_S), self.position(START_S + 720.0))
        self.normal = n / np.linalg.norm(n)
        e1 = np.cross(axis, [0.0, 0.0, 1.0])
        e1 = e1 / np.linalg.norm(e1)
        self.dipole = (axis, e1, np.cross(axis, e1))
        rng, many = np.random.default_rng(7), mc.PARTICLES
        self.particle = (rng.uniform(0, 2 * math.pi, many), rng.uniform(0, 1, many),
                         rng.uniform(0, 1, many), rng.choice([-1, 1], many))  # fmt: skip
        self.fonts: dict[tuple[float, str], ImageFont.FreeTypeFont] = {}
        w, h = MODEL
        self.model = sm.Picture((w * Z, h * Z), 31.0 * Z, (68.0 * Z, 50.0 * Z))
        self.drawn: dict[str, Image.Image] = {}
        self.lights: tuple[float, Image.Image] | None = None
        self.off = {team: self.s.off_times(team) for team, *_ in TEAMS}

    def image(self, name: str, width: int = 3600) -> mg.Array:
        with Image.open(mc.ASSETS / name) as im:
            small = im.convert("RGB").resize((width, width // 2), Image.Resampling.LANCZOS)
        out: mg.Array = np.asarray(small, dtype=float)
        return out

    def text(self, d: ImageDraw.ImageDraw, at: tuple[float, float], text: str, size: float,
             colour: mg.Colour = mc.TEXT, face: str = mc.REGULAR,
             anchor: str = "la") -> None:  # fmt: skip
        if (size, face) not in self.fonts:
            path = str(mc.ASSETS / f"{face}.ttf")
            self.fonts[size, face] = ImageFont.truetype(path, round(size * Z))
        d.text((at[0] * Z, at[1] * Z), text, font=self.fonts[size, face], fill=colour,
               anchor=anchor)  # fmt: skip

    def particles(self, x: float, k: int) -> Image.Image:
        """Illustrative streaks along dipole field lines into the region that protons reach."""
        e = self.earth
        n = int(mc.PARTICLES * np.interp(e.level[k], [0.7, 1, 2, 2.4], [0.0, 0.1, 0.7, 1.0]))
        layer = Image.new("RGB", (e.rho.shape[1], e.rho.shape[0]))
        d = ImageDraw.Draw(layer)
        turn = mg.EARTH_RATE_RAD_S * x
        c, s = math.cos(turn), math.sin(turn)
        rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        axis, e1, e2 = self.dipole
        cutoff = float(self.s.cutoff[k])
        for azimuth, place, phase, side in zip(*(p[:n] for p in self.particle), strict=True):
            foot = math.radians(cutoff + (88.0 - cutoff) * place**0.8)
            r = 1.0 + mc.REACH * (1.0 - (phase + (x - START_S) / 1500.0) % 1.0)
            ends = []
            for radius in (r, r + 0.035):
                lam = math.acos(min(math.sqrt(radius) * math.cos(foot), 1.0))
                across = math.cos(azimuth) * e1 + math.sin(azimuth) * e2
                v = math.cos(lam) * across + side * math.sin(lam) * axis
                ends.append(e.project(radius * (rot @ v)))
            if all(e.visible(p) for p in ends):
                a = min((1.0 + mc.REACH - r) / 0.16, 1.0) * 0.9
                fade = tuple(round(a * q) for q in mc.PARTICLE)
                d.line([ends[0][:2], ends[1][:2]], fill=fade, width=Z)
        return layer

    def aurora(self, x: float, k: int) -> Image.Image:
        """Stronger the further the magnetic storm has moved the edge of the protons."""
        if self.lights is None or self.lights[0] != x:
            edge = self.s.cutoff
            power = 0.25 + 0.75 * (edge.max() - edge[k]) / (edge.max() - edge.min())
            sun = mg.sun_direction(self.s.epoch + dt.timedelta(seconds=float(x)), x)
            rays = sky.aurora(self.earth, self.dipole, x, float(edge[k]), sun, float(power))
            self.lights = (x, rays)
        return self.lights[1]

    def along(self, x: float, angle: float) -> mg.Array:
        p = self.position(x)
        out: mg.Array = math.cos(angle) * p + math.sin(angle) * np.cross(self.normal, p)
        return out

    def over(self, x: float, at: float) -> mg.Array:
        """Where the ground below the satellites at ``at`` has turned to by ``x``."""
        p, a = self.position(at), mg.EARTH_RATE_RAD_S * (x - at)
        c, s = math.cos(a), math.sin(a)
        return np.array([c * p[0] - s * p[1], s * p[0] + c * p[1], p[2]])

    def glow(self) -> float:
        """Simulated time for which a satellite is shown as observing after it has."""
        return LARGE_FLASH_S if self.for_phone else FLASH_S

    def globe(self, team: str, x: float, k: int) -> Image.Image:
        e, st = self.earth, self.s
        alarm = any(within(own, x) for own in self.trace["alarm_s"])
        im = Image.fromarray(np.clip(e.team(k, x, team == "together" and alarm,
                                            team == "together" and alarm), 0, 255)
                             .astype(np.uint8))  # fmt: skip
        near, hidden = Image.new("RGBA", im.size), Image.new("RGBA", im.size)
        front, back = ImageDraw.Draw(near), ImageDraw.Draw(hidden)

        def line(p0: mg.Point, p1: mg.Point, colour: mg.Colour, width: float, alpha: float) -> None:
            if e.visible(p0) and e.visible(p1):
                front.line([p0[:2], p1[:2]], fill=(*colour, round(255 * alpha)),
                           width=round(width * Z))  # fmt: skip
            else:
                back.line([p0[:2], p1[:2]], fill=(*colour, round(80 * alpha)),
                          width=round(width * Z))  # fmt: skip

        for shore in e.zone_edges(k, x):
            for p0, p1 in pairwise(shore):
                if e.visible(p0) and e.visible(p1):
                    line(p0, p1, mc.DANGER, 2.0, 1.0)
        past = np.arange(4600.0, -1.0, -25.0)
        track = [e.project(self.position(x - u) * self.ratio) for u in past]
        for q, (p0, p1) in enumerate(pairwise(track)):
            if q % 4 != 3:
                line(p0, p1, (206, 216, 230), 2.2, 0.08 + 0.7 * (q / len(track)))
        im = Image.alpha_composite(Image.alpha_composite(im.convert("RGBA"), hidden), near)
        im = im.convert("RGB")
        marks = []
        for g in st.made[team]:
            if g["start_s"] <= x:
                p = e.project(self.over(x, g["start_s"]))
                if e.visible(p):
                    marks.append((p, (x - g["start_s"]) / (2 * FLASH_S)))
        crafts = []
        for j in reversed(range(st.n)):
            away = math.radians(((st.n - 1) / 2 - j) * SPREAD_DEG)
            at, nose = (e.project(self.along(x, away + step) * self.ratio) for step in (0.0, 0.04))
            hue = STATES[st.state(team, j, x, self.glow())][0]
            crafts.append((at, nose, hue, 1.0 if e.visible(at) else 0.4))
        halo = Image.new("RGB", im.size)
        glow = ImageDraw.Draw(halo)
        for p, _, hue, dim in crafts:
            r = (17 if hue == OBSERVED else 11) * Z
            glow.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r],
                         fill=tuple(round((0.95 if hue == OBSERVED else 0.6) * dim * a)
                                    for a in hue))  # fmt: skip
        for p, _ in marks:
            r = 9 * Z
            glow.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r],
                         fill=tuple(round(0.6 * a) for a in OBSERVED))  # fmt: skip
        streaks = self.particles(x, k)
        light = np.asarray(halo.filter(ImageFilter.GaussianBlur(8 * Z)), dtype=float)
        light = light + np.asarray(streaks, dtype=float)
        rays = self.aurora(x, k)
        for blur, share in ((1.2, 0.55), (6.0, 0.8)):
            light = light + share * np.asarray(rays.filter(ImageFilter.GaussianBlur(blur * Z)),
                                               dtype=float)  # fmt: skip
        soft = np.asarray(streaks.filter(ImageFilter.GaussianBlur(2 * Z)), dtype=float)
        light = np.clip(light + 0.8 * soft, 0, 255)
        lit = 255 - (255 - np.asarray(im, dtype=float)) * (255 - light) / 255
        im = Image.fromarray(lit.astype(np.uint8))
        d = ImageDraw.Draw(im)
        for p, age in marks:
            r = 5 * Z
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=OBSERVED, outline=mc.WHITE,
                      width=Z)  # fmt: skip
            if age < 1:
                r = round((6 + 34 * age) * Z)
                hue = tuple(round((1 - age) * a + age * 40) for a in OBSERVED)
                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], outline=hue, width=2 * Z)
        for p, nose, hue, dim in crafts:
            craft = im.copy()
            mg.spacecraft(ImageDraw.Draw(craft), p, nose, hue, round(1.25 * Z))
            im = Image.blend(im, craft, dim)
        return im

    def panels(self, im: Image.Image, d: ImageDraw.ImageDraw, x: float, k: int) -> None:
        e = self.earth
        u = (x - START_S) / (STOP_S - START_S)
        e.look(mg.view(self.position, self.east[0] + (self.east[1] - self.east[0]) * u,
                       mc.NORTH_DEG))  # fmt: skip
        for team, tag, name, box in TEAMS:
            d.rectangle([v * Z for v in box], fill=mc.PANEL)
            im.paste(self.globe(team, x, k), ((box[0] + 2) * Z, (box[1] + 2) * Z))
            d.rectangle([v * Z for v in box], outline=mc.EDGE, width=Z)
            self.text(d, (box[0] + 20, box[1] + 12), tag, 34, mc.WHITE, mc.SEMI)
            self.text(d, (box[0] + 54, box[1] + 15), name, 32)
            made = [g for g in self.s.made[team] if g["start_s"] <= x]
            fresh = bool(made) and x < made[-1]["stop_s"] + self.glow()
            hue = OBSERVED if fresh else mc.WHITE
            self.text(d, (box[0] + 20, box[3] - 116), str(len(made)), 76, hue, mc.SEMI)
            noun = "observation" if len(made) == 1 else "observations"
            if self.for_phone:
                noun = f"ionosphere {noun}"
            self.text(d, (box[0] + 20, box[3] - 36), noun, 25, mc.TEXT)
            for j in range(self.s.n):
                draw = self.large if self.for_phone else self.satellite
                state = self.s.state(team, j, x, self.glow())
                draw(im, d, (box[0], box[1] + CARD[1] + CARD[4] * j), j, state)

    def satellite(self, im: Image.Image, d: ImageDraw.ImageDraw, at: tuple[int, int], j: int,
                  state: str) -> None:  # fmt: skip
        """One satellite of a team: its model, and which of its systems are on."""
        colour, word = STATES[state]
        left, right, y = at[0] + CARD[0], at[0] + CARD[2], at[1]
        d.rectangle([left * Z, y * Z, right * Z, (y + CARD[3]) * Z], fill=mc.BG, outline=colour,
                    width=2 * Z)  # fmt: skip
        bar = tuple(round(0.34 * a + 0.66 * b) for a, b in zip(colour, mc.PANEL, strict=True))
        d.rectangle([(left + 2) * Z, (y + 2) * Z, (right - 2) * Z, (y + 32) * Z], fill=bar)
        self.text(d, (left + 11, y + 17), str(j + 1), 27, mc.WHITE, mc.SEMI, "lm")
        self.text(d, (left + 36, y + 17), word, 24, mc.WHITE, mc.SEMI, "lm")
        limit = f"{self.trace['limits_pfu'][j]:g} pfu"
        self.text(d, (right - 10, y + 17), limit, 20, mc.TEXT, mc.REGULAR, "rm")
        im.paste(self.drawing(state), ((right - 4 - MODEL[0]) * Z, (y + 34) * Z))
        for q, name in enumerate(SYSTEMS):
            row = y + 46 + 23 * q
            if state == "lost":
                hue, says = LOST, "?"
            elif q == 0:
                hue, says = colour, WORKS.get(state, "OFF")
            else:
                hue, says = READY, "ON"
            self.text(d, (left + 11, row), name, 20, mc.WHITE if q == 0 else mc.MUTED,
                      mc.SEMI if q == 0 else mc.REGULAR, "lm")  # fmt: skip
            self.text(d, (left + 122, row), says, 20 if q == 0 else 19,
                      mc.shade(hue, 1.15 if q == 0 else 0.8), mc.SEMI, "lm")  # fmt: skip

    def large(self, im: Image.Image, d: ImageDraw.ImageDraw, at: tuple[int, int], j: int,
              state: str) -> None:  # fmt: skip
        """As ``satellite``, for a small screen: the state of the instrument, why, and the rest in
        one word, which is the same for all four other systems."""
        colour, (word, why) = STATES[state][0], SAYS[state]
        left, right, y = at[0] + LARGE[0], at[0] + LARGE[2], at[1]
        d.rectangle([left * Z, y * Z, right * Z, (y + LARGE[3]) * Z], fill=mc.BG, outline=colour,
                    width=2 * Z)  # fmt: skip
        im.paste(self.drawing(state), ((right - 3 - MODEL[0]) * Z, (y + 38) * Z))
        bar = tuple(round(0.5 * a + 0.5 * b) for a, b in zip(colour, mc.PANEL, strict=True))
        d.rectangle([(left + 2) * Z, (y + 2) * Z, (right - 2) * Z, (y + 47) * Z], fill=bar)
        self.text(d, (left + 13, y + 25), str(j + 1), 38, mc.WHITE, mc.SEMI, "lm")
        self.text(d, (left + 48, y + 25), word, 38, mc.WHITE, mc.SEMI, "lm")
        hue = tuple(round(0.55 * c + 0.45 * 255) for c in colour)
        self.text(d, (left + 13, y + 69), why, 28, hue, mc.SEMI, "lm")
        self.text(d, (left + 13, y + 103), "Other systems", 23, mc.TEXT, mc.REGULAR, "lm")
        lost = state == "lost"
        self.text(d, (left + 13, y + 131), "unknown" if lost else "ON", 27, LOST if lost else READY,
                  mc.SEMI, "lm")  # fmt: skip

    def drawing(self, state: str) -> Image.Image:
        """The model with its instrument in the colour of the state; dark if it is silent."""
        if state in self.drawn:
            return self.drawn[state]
        m, hue = self.model, np.array(STATES[state][0], dtype=float)
        part, rgb = m.parts[sm.INSTRUMENT], m.rgb
        if state == "lost":
            rgb = rgb.mean(axis=2, keepdims=True) * 0.34 + np.array([4.0, 6.0, 10.0])
        elif WORKS.get(state) == "ON":
            rgb = rgb + 1.1 * m.lens * hue
        else:
            grey = rgb.mean(axis=2, keepdims=True) * 0.42
            rgb = rgb * (1 - part) + (grey + 0.34 * hue) * part
        base = np.zeros_like(rgb)
        base[:] = mc.BG
        out = base * (1 - m.alpha) + np.clip(rgb, 0, 255) * m.alpha
        if state != "lost":
            mask = Image.fromarray((255 * part[..., 0]).astype(np.uint8))
            edge = np.asarray(mask.filter(ImageFilter.MaxFilter(2 * Z + 1)), dtype=float)
            edge = (edge - np.asarray(mask, dtype=float))[..., None] / 255
            out = out * (1 - edge) + hue * edge
        if WORKS.get(state) == "ON":  # light from the lens
            lens = Image.fromarray(np.clip(255 * m.lens[..., 0], 0, 255).astype(np.uint8))
            glow = np.asarray(lens.filter(ImageFilter.GaussianBlur(7 * Z)), dtype=float) / 255
            out = 255 - (255 - out) * (255 - np.clip(1.3 * glow, 0, 1)[..., None] * hue) / 255
        self.drawn[state] = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        return self.drawn[state]

    def timeline(self, d: ImageDraw.ImageDraw, x: float) -> None:
        s = self.s
        d.rectangle([v * Z for v in LINE_BOX], fill=mc.PANEL, outline=mc.EDGE, width=Z)
        x0, x1 = PLOT_X

        def tx(at: float) -> float:
            u = (min(max(at, START_S), STOP_S) - START_S) / (STOP_S - START_S)
            return (x0 + (x1 - x0) * u) * Z

        def fy(f: float) -> float:
            u = math.log10(min(max(f, 1.0), 400.0)) / math.log10(400.0)
            return (FLUX_Y[1] - (FLUX_Y[1] - FLUX_Y[0]) * u) * Z

        past_hour = s.epoch.minute * 60 + s.epoch.second
        first = math.ceil((START_S + past_hour) / 7200) * 7200 - past_hour
        for at in range(round(first), round(STOP_S), 7200):
            d.line([tx(at), FLUX_Y[0] * Z, tx(at), 1013 * Z], fill=mc.GRID, width=Z)
            self.text(d, (tx(at) / Z, 1016), s.clock(at), 22, mc.TEXT, mc.MONO, "ma")
        for limit in sorted(set(self.trace["limits_pfu"])):
            for q in range(x0, x1, 12):
                d.line([q * Z, fy(limit), (q + 6) * Z, fy(limit)], fill=mc.shade(mc.AMBER, 0.7),
                       width=Z)  # fmt: skip
        keep = (s.t >= START_S) & (s.t <= x) & ~np.isnan(s.flux)
        curve = [(tx(a), fy(f)) for a, f in zip(s.t[keep], s.flux[keep], strict=True)]
        if len(curve) > 1:
            base = FLUX_Y[1] * Z
            d.polygon([(curve[0][0], base), *curve, (curve[-1][0], base)], fill=(70, 30, 38))
            d.line(curve, fill=mc.WHITE, width=round(2.4 * Z), joint="curve")
        self.text(d, (38, FLUX_Y[0] + 14), "Storm protons", 26, mc.TEXT, mc.SEMI)
        self.text(d, (38, FLUX_Y[0] + 42), "dashed: limits", 22, mc.MUTED)
        step = 120.0
        for (team, tag, _, _), top in zip(TEAMS, LANES, strict=True):
            self.text(d, (38, top + 2 * LANE_H), f"Team {tag}", 26, mc.TEXT, mc.SEMI, "lm")
            for j in range(s.n):
                y = top + j * LANE_H
                d.rectangle([x0 * Z, y * Z, x1 * Z, (y + LANE_H - 2) * Z], fill=mc.EMPTY)
                for at in np.arange(START_S, x, step):
                    colour = STATES[s.state(team, j, at, 0.0)][0]
                    d.rectangle([tx(at), y * Z, tx(min(at + step, x)), (y + LANE_H - 2) * Z],
                                fill=mc.shade(colour, 0.8))  # fmt: skip
            for g in s.made[team]:
                if g["start_s"] <= x:
                    y, at = top + g["spacecraft"] * LANE_H, tx(g["start_s"])
                    d.rectangle([at - 3 * Z, (y - 2) * Z, at + 3 * Z, (y + LANE_H) * Z],
                                fill=OBSERVED)  # fmt: skip
        d.line([tx(x), FLUX_Y[0] * Z, tx(x), 1013 * Z], fill=mc.WHITE, width=round(1.6 * Z))

    def strip(self, d: ImageDraw.ImageDraw, x: float) -> None:
        """As ``timeline``, for a small screen: the storm, and for each team only when it observed
        and when all of it was off."""
        s, (x0, x1) = self.s, PLOT_X
        d.rectangle([v * Z for v in LINE_BOX], fill=mc.PANEL, outline=mc.EDGE, width=Z)

        def tx(at: float) -> float:
            u = (min(max(at, START_S), STOP_S) - START_S) / (STOP_S - START_S)
            return (x0 + (x1 - x0) * u) * Z

        def dot(at: float, y: float) -> None:
            for size, hue in ((13, mc.BG), (10.5, OBSERVED)):
                d.ellipse([at - size * Z, (y - size) * Z, at + size * Z, (y + size) * Z], fill=hue)

        red = mc.shade(OFF, 0.72)
        dot((x0 + 12) * Z, KEY_Y)
        self.text(d, (x0 + 34, KEY_Y), "ionosphere observed", 28, mc.WHITE, mc.SEMI, "lm")
        d.rectangle([(x0 + 350) * Z, (KEY_Y - 11) * Z, (x0 + 394) * Z, (KEY_Y + 11) * Z], fill=red)
        self.text(d, (x0 + 406, KEY_Y), "whole team off for safety", 28, mc.WHITE, mc.SEMI, "lm")

        past_hour = s.epoch.minute * 60 + s.epoch.second
        first = math.ceil((START_S + past_hour) / 7200) * 7200 - past_hour
        for at in range(round(first), round(STOP_S), 7200):
            self.text(d, (tx(at) / Z, HOURS_Y), s.clock(at), 25, mc.TEXT, mc.MONO, "ma")
        keep = (s.t >= START_S) & (s.t <= x) & ~np.isnan(s.flux)
        low, high = STORM_Y[1] * Z, STORM_Y[0] * Z
        curve = [(tx(a), low - (low - high) * math.log10(min(max(f, 1.0), 400.0)) / math.log10(400))
                 for a, f in zip(s.t[keep], s.flux[keep], strict=True)]  # fmt: skip
        d.line([x0 * Z, low, x1 * Z, low], fill=mc.EDGE, width=Z)
        if len(curve) > 1:
            d.polygon([(curve[0][0], low), *curve, (curve[-1][0], low)], fill=(92, 62, 30))
            d.line(curve, fill=mc.AMBER, width=3 * Z, joint="curve")
        self.text(d, (38, sum(STORM_Y) / 2), "Storm strength", 29, mc.WHITE, mc.SEMI, "lm")
        for (team, tag, _, _), top in zip(TEAMS, ROWS, strict=True):
            middle = top + ROW_H / 2
            self.text(d, (38, middle), f"Team {tag}", 34, mc.WHITE, mc.SEMI, "lm")
            d.rectangle([x0 * Z, top * Z, x1 * Z, (top + ROW_H) * Z], fill=mc.EMPTY)
            d.rectangle([x0 * Z, top * Z, tx(x), (top + ROW_H) * Z], fill=mc.shade(STANDBY, 0.8))
            for a, b in self.off[team]:
                if a < x:
                    d.rectangle([tx(a), top * Z, tx(min(b, x)), (top + ROW_H) * Z], fill=red)
            for g in s.made[team]:
                if g["start_s"] <= x:
                    dot(tx(g["start_s"]), middle)
        d.line([tx(x), high, tx(x), (ROWS[1] + ROW_H) * Z], fill=mc.WHITE, width=2 * Z)

    def scene(self, x: float) -> Image.Image:
        k = int(np.clip(np.searchsorted(self.s.t, x, side="right") - 1, 0, len(self.s.t) - 1))
        im = Image.new("RGB", (WIDTH * Z, HEIGHT * Z), mc.BG)
        d = ImageDraw.Draw(im)
        self.text(d, (22, 18), self.s.caption(x), 36, mc.WHITE, mc.SEMI)
        when = self.s.epoch + dt.timedelta(seconds=x)
        self.text(d, (1900, 20), f"{when:%d %b %Y  %H:%M} UTC".upper(), 30, mc.WHITE,
                  mc.MONO_MEDIUM, "ra")  # fmt: skip
        self.panels(im, d, x, k)
        (self.strip if self.for_phone else self.timeline)(d, x)
        note = (
            "Simulated satellites, drawn wider apart. Storm: NOAA GOES, NASA OMNI. Red: protons "
            "get in. Dashed: margin. Purple: radiation belt. Aurora, particles, models: "
            "illustrative. Earth: NASA."
        )
        self.text(d, (22, 1048), note, 20, mc.MUTED)
        return im.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    def card(self, lines: list[Line], bars: list[Bar] | None = None,
             behind: Image.Image | None = None) -> Image.Image:  # fmt: skip
        """Words on a dark, still scene."""
        behind = behind or (card("last") if bars else card("first"))
        im = Image.blend(behind.filter(ImageFilter.GaussianBlur(7)),
                         Image.new("RGB", (WIDTH, HEIGHT), mc.BG), 0.84)  # fmt: skip
        im = im.resize((WIDTH * Z, HEIGHT * Z), Image.Resampling.BICUBIC)
        d = ImageDraw.Draw(im)
        for y, words, size, colour, face in lines:
            self.text(d, (190, y), words, size, colour, face)
        for y, name, share, colour in bars or []:
            x0, x1 = 860, 1560
            self.text(d, (190, y + 27), name, 32, mc.TEXT, mc.REGULAR, "lm")
            d.rectangle([x0 * Z, y * Z, x1 * Z, (y + 54) * Z], fill=mc.EMPTY)
            d.rectangle([x0 * Z, y * Z, (x0 + (x1 - x0) * share) * Z, (y + 54) * Z], fill=colour)
            self.text(d, (x1 + 24, y + 27), f"{share:.0%}", 46, mc.WHITE, mc.SEMI, "lm")
        return im.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    def first(self) -> Image.Image:
        return self.scene(START_S)

    def last(self) -> Image.Image:
        return self.scene(STOP_S)

    def opening(self) -> Image.Image:
        if self.for_phone:
            return self.card([
                (190, "MAY 2024", 38, mc.AMBER, mc.SEMI),
                (246, "The strongest solar storm in two decades", 72, mc.WHITE, mc.SEMI),
                (390, "Four satellites are observing the ionosphere:", 48, OBSERVED, mc.SEMI),
                (454, "the layer of the upper atmosphere that affects GPS and radio.", 44, mc.TEXT,
                 mc.REGULAR),
                (580, "How should they protect their instruments?", 48, mc.WHITE, mc.SEMI),
                (668, "A   Switch off until the storm is over", 48, mc.TEXT, mc.REGULAR),
                (740, "B   Switch off only near the danger zones", 48, mc.TEXT, mc.REGULAR),
                (880, "Simulated satellites, measured storm", 32, mc.MUTED, mc.REGULAR),
            ])  # fmt: skip
        return self.card([
            (270, "MAY 2024", 34, mc.AMBER, mc.SEMI),
            (322, "The strongest solar storm in two decades", 68, mc.WHITE, mc.SEMI),
            (450, "Four satellites have to get through it without", 42, mc.TEXT, mc.REGULAR),
            (504, "damaging their instruments. Two ways to try:", 42, mc.TEXT, mc.REGULAR),
            (610, "A   Switch off until the storm is over", 46, mc.WHITE, mc.SEMI),
            (680, "B   Switch off only near the danger zones", 46, mc.WHITE, mc.SEMI),
            (800, "Simulated satellites, measured storm", 30, mc.MUTED, mc.REGULAR),
        ])  # fmt: skip

    def closing(self, link: bool = True) -> Image.Image:
        s, a, b = self.s, mc.shade(OFF, 0.85), mc.shade(READY, 0.9)
        name = [
            (890, "AstraMesh", 44, mc.WHITE, mc.SEMI),
            (948, "github.com/Abdullah-Muz/AstraMesh", 32, READY, mc.REGULAR),
        ]  # fmt: skip
        return self.card([
            (120, "Science kept over the 8 days", 60, mc.WHITE, mc.SEMI),
            (200, "compared with the same 8 days without a storm", 32, mc.MUTED, mc.REGULAR),
            (282, "All four satellites working", 34, mc.AMBER, mc.SEMI),
            (522, "Satellite 4 lost on 10 May", 34, mc.AMBER, mc.SEMI),
            (772, "One storm, in simulation. Sensitive instruments that need 15 minutes to "
                  "restart.", 28, mc.TEXT, mc.REGULAR),
            (812, "Checked against protons only, not heavy ions.", 28, mc.TEXT, mc.REGULAR),
            *(name if link else []),
        ], [
            (336, "A  Off until it is over", s.share("baseline"), a),
            (406, "B  Off only near danger", s.share("together"), b),
            (576, "A  Off until it is over", s.share("baseline_lost"), a),
            (646, "B  Off only near danger", s.share("together_lost"), b),
        ])  # fmt: skip


@cache
def film() -> Film:
    return Film(json.loads(TRACE.read_text()))


@cache
def card(name: str) -> Image.Image:
    out: Image.Image = getattr(film(), name)()
    return out


def frame(n: int) -> Image.Image:
    """Video frame ``n``: cards at both ends, with a short fade into and out of the scenes."""
    second = n / FPS
    if second < OPEN_S:
        u = (second - (OPEN_S - FADE_S)) / FADE_S
        return card("opening") if u <= 0 else Image.blend(card("opening"), card("first"), u)
    if second >= MOVE_END:
        u = (second - MOVE_END) / FADE_S
        return card("closing") if u >= 1 else Image.blend(card("last"), card("closing"), u)
    return film().scene(simulated(second))


def total() -> int:
    return round(LENGTH * FPS)


def render(job: tuple[Path, int]) -> int:
    folder, n = job
    path = folder / f"{n:04d}.png"
    if not path.exists():
        part = path.with_suffix(".part")
        frame(n).save(part, "PNG", compress_level=2)
        part.rename(path)
    return n


def write_mp4(folder: Path, out: Path) -> None:
    import imageio_ffmpeg

    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-framerate", str(FPS), "-i",
         str(folder / "%04d.png"), "-c:v", "libx264", "-preset", "slow", "-crf", "19",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
        check=True,
    )  # fmt: skip


def write_gif(folder: Path, out: Path) -> int:
    """The moving part only, smaller and faster, for the README."""

    def draw(n: float) -> Image.Image:
        with Image.open(folder / f"{int(n):04d}.png") as im:
            return im.convert("RGB").resize(GIF_SIZE, Image.Resampling.LANCZOS)

    frames = [*range(round(OPEN_S * FPS), round(MOVE_END * FPS), GIF_STEP), total() - 1]
    return mg.write_gif(draw, np.asarray(frames, dtype=float), out, 5000, GIF_MS)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--still", type=Path, default=None, help="write six sample frames instead")
    ap.add_argument("--frames", type=Path, default=None, help="folder for the single frames")
    ap.add_argument("--large", action="store_true",
                    help="larger words in the boxes, for the short film; frames only")  # fmt: skip
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mp4", type=Path, default=MP4)
    ap.add_argument("--gif", type=Path, default=GIF)
    args = ap.parse_args()
    if args.still is not None:
        s = film().s
        at = {text: t for t, text in s.captions}
        times = [t + 500 for text, t in at.items() if "exposed" in text or "safe gap" in text
                 or "takes over" in text]  # fmt: skip
        pictures = [card("opening"), *(film().scene(t) for t in times), card("closing")]
        for q, im in enumerate(pictures):
            im.save(args.still.with_name(f"{args.still.stem}_{q}.png"))
        return
    if args.frames is not None:
        args.frames.mkdir(parents=True, exist_ok=True)
        # once, before the workers fork: loading it takes 2.6 GB for a moment
        film().for_phone = args.large
        with ProcessPoolExecutor(args.workers) as pool:  # raises if a worker dies
            for _ in pool.map(render, [(args.frames, n) for n in range(total())]):
                pass
        if args.large:
            return
        write_mp4(args.frames, args.mp4)
        n = write_gif(args.frames, args.gif)
        for path in (args.mp4, args.gif):
            print(path.name, f"{path.stat().st_size / 1e6:.1f} MB")
        print(f"{LENGTH:.1f} s, {n} GIF frames")


if __name__ == "__main__":
    main()
