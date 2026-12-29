"""Render the side-by-side animation of the two storm protections, as a GIF (DL-217).

Reads ``docs/results/demo_trace_current.json`` (orbit, measured flux, access region) and
``docs/results/protection_trace.json`` (modes with both protections, written by
``scripts/experiments/protection_trace.py``); no simulation is run.

Two globes show the same simulated spacecraft, sc00 with a limit of 100 pfu, in the same storm at
its true position. Left, the baseline protection switches its instruments off for the storm; right,
per-pass protection does so only near the region that storm protons reach. The spacecraft and the
last orbit of its track are blue while instruments are allowed on and red while they are off.

    uv run python scripts/figures/make_protection_globe.py
    uv run python scripts/figures/make_protection_globe.py --still <dir>/sheet.png
    uv run --group viz python scripts/figures/make_protection_globe.py --mp4 <dir>/two.mp4
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_globe as mg

MODES = mg.ROOT / "docs/results/protection_trace.json"
GIF = mg.ROOT / "docs/media/astramesh_two_protections.gif"
START_S, STOP_S = 219060.0, 247860.0  # 23 Mar 2024, 13:01 - 21:01 UTC
HOLD_MS = 4500
SPACECRAFT = 0  # sc00
ON_MODES = ("NOMINAL", "STORM_WATCH", "STORM_CLEAR")  # the supervisor lets the payload run
MARGIN_DEG = 5.0  # supervisor.per_pass default
ARMS = (("baseline", "Off for the whole storm"), ("per_pass", "Off only near the poles"))
CENTRES = ((205, 206), (595, 206))
EARTH_PX = 112
OFF_DEG, NORTH_DEG = 13.0, 5.0  # close to the orbit normal, so the spacecraft is never hidden
TRAIL_S = 5500.0
BAR_HALF, BAR_Y = 150, (356, 371)
ON: mg.Colour = mg.MODE_COLOURS["NOMINAL"]
OFF: mg.Colour = mg.MODE_COLOURS["PROTECTIVE"]
SAMPLES = (0.05, 0.3, 0.62, 1.0)


def frame_times() -> mg.Array:
    return np.arange(START_S, STOP_S + 1.0, mg.STEP_S)


def allowed(modes: dict[str, Any], arm: str) -> list[bool]:
    """Whether sc00's instruments are allowed on, at each frame of the trace."""
    return [m in ON_MODES for m in modes["arms"][arm]["mode"][SPACECRAFT]]


def build(trace: dict[str, Any], modes: dict[str, Any], scale: int = 1, ss: int = 2
          ) -> Callable[[float], Image.Image]:  # fmt: skip
    """``draw(t_s)``: the picture at one time, ``scale`` x (``WIDTH`` x ``HEIGHT``) pixels."""
    z = scale * ss
    shape = (mg.HEIGHT * z, mg.WIDTH * z)
    fr = trace["frames"]
    t = np.asarray(fr["t_s"], dtype=float)
    k0 = int(np.searchsorted(t, START_S))
    on = {arm: allowed(modes, arm) for arm, _ in ARMS}
    limit = trace["tolerance_pfu"][SPACECRAFT]
    ratio = 1.0 + trace["altitude_km"] / mg.R_EARTH_KM
    epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
    position = mg.track(trace)
    axes = mg.view(position, OFF_DEG, NORTH_DEG)
    earths = [mg.Globe(trace, axes, EARTH_PX * z, (cx * z, cy * z), shape,
                       MARGIN_DEG if arm == "per_pass" else None)
              for (cx, cy), (arm, _) in zip(CENTRES, ARMS, strict=True)]  # fmt: skip
    background = np.zeros((*shape, 3), dtype=float)
    background[:] = mg.SPACE
    rng = np.random.default_rng(5)  # decorative stars
    for x, y, grey in zip(rng.integers(4, 796, 130), rng.integers(66, 336, 130),
                          rng.integers(45, 130, 130), strict=True):  # fmt: skip
        background[y * z : (y + 1) * z - z // 3, x * z : (x + 1) * z - z // 3] = grey
    for e in earths:
        background = e.air(background)
    fonts: dict[tuple[float, bool], ImageFont.FreeTypeFont] = {}

    def font(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
        if (size, bold) not in fonts:
            name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
            path = Path(mpl.get_data_path()) / "fonts/ttf" / name
            fonts[size, bold] = ImageFont.truetype(str(path), round(size * z))
        return fonts[size, bold]

    def frame_at(x: float) -> int:
        return max(int(np.searchsorted(t, x, side="right") - 1), 0)

    def draw(x: float) -> Image.Image:
        k = frame_at(x)
        pixels = background.copy()
        for e in earths:
            e.paint(pixels, k, x)
        im = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
        dr = ImageDraw.Draw(im)
        glow = Image.new("RGB", im.size)
        gd = ImageDraw.Draw(glow)
        past = np.arange(TRAIL_S, -1.0, -40.0)
        for e, (arm, _) in zip(earths, ARMS, strict=True):
            pts = [e.project(position(x - u) * ratio) for u in past]
            for q in range(len(pts) - 1):
                if e.visible(pts[q]) and e.visible(pts[q + 1]):
                    c = ON if on[arm][frame_at(x - past[q + 1])] else OFF
                    w = 0.15 + 0.85 * (q / len(pts)) ** 0.8
                    fade = tuple(
                        round(w * a + (1 - w) * b) for a, b in zip(c, mg.SPACE, strict=True)
                    )
                    dr.line([pts[q][:2], pts[q + 1][:2]], fill=fade, width=round(2.4 * z))
            p, c = pts[-1], ON if on[arm][k] else OFF
            gd.ellipse([p[0] - 15 * z, p[1] - 15 * z, p[0] + 15 * z, p[1] + 15 * z],
                       fill=tuple(round(0.8 * a) for a in c))  # fmt: skip
        blur = np.asarray(glow.filter(ImageFilter.GaussianBlur(6 * z)), dtype=float)
        lit = 255.0 - (255.0 - np.asarray(im, dtype=float)) * (255.0 - blur) / 255.0
        im = Image.fromarray(lit.astype(np.uint8))
        dr = ImageDraw.Draw(im)
        for e, (arm, _) in zip(earths, ARMS, strict=True):
            mg.spacecraft(dr, e.project(position(x) * ratio), e.project(position(x + 60.0) * ratio),
                          ON if on[arm][k] else OFF, z)  # fmt: skip

        when = epoch + dt.timedelta(seconds=float(x))
        flux = fr["flux_pfu"][k]
        dr.text((16 * z, 12 * z), "Two ways to ride out a solar storm", font=font(18, True),
                fill=mg.WHITE)  # fmt: skip
        dr.text((16 * z, 39 * z), "AstraMesh: the same simulated satellite, measured radiation",
                font=font(11.5), fill=mg.MUTED)  # fmt: skip
        dr.text((784 * z, 14 * z), f"{when:%d %b %Y}  {when:%H:%M} UTC", font=font(13, True),
                fill=mg.WHITE, anchor="ra")  # fmt: skip
        level = "no data" if flux is None else f"{flux:,.0f} pfu"
        dr.text((784 * z, 39 * z), f"Proton flux {level}, limit {limit:g}", font=font(11.5),
                fill=mg.MUTED if flux is None or flux < limit else OFF, anchor="ra")  # fmt: skip
        last = x >= STOP_S
        for (cx, _), (arm, title) in zip(CENTRES, ARMS, strict=True):
            state = on[arm][k]
            dr.text((cx * z, 66 * z), title, font=font(13, True), fill=mg.TEXT, anchor="ma")
            dr.text((cx * z, 334 * z), f"Instruments {'on' if state else 'off'}",
                    font=font(12, True), fill=ON if state else OFF, anchor="ma")  # fmt: skip
            left, width = (cx - BAR_HALF) * z, 2 * BAR_HALF * z

            def bar_x(s: float, left: int = left, width: int = width) -> float:
                return left + width * (s - START_S) / (STOP_S - START_S)

            dr.rectangle([left, BAR_Y[0] * z, left + width, BAR_Y[1] * z], fill=mg.PANEL)
            for q in range(k0, k + (1 if last else 0)):
                end = t[min(q + 1, len(t) - 1)]
                dr.rectangle([bar_x(t[q]), BAR_Y[0] * z, bar_x(min(end, STOP_S)), BAR_Y[1] * z],
                             fill=ON if on[arm][q] else OFF)  # fmt: skip
            minutes = sum(on[arm][k0:k]) * mg.STEP_S / 60
            so_far = (x - START_S) / 60
            dr.text((cx * z, 378 * z), f"On for {minutes / 60:.1f} of {so_far / 60:.1f} hours",
                    font=font(11.5), fill=mg.TEXT, anchor="ma")  # fmt: skip
            if last:
                kept = modes["arms"][arm]["utility"] / modes["quiet_utility"]
                dr.text((cx * z, 396 * z), f"Team's science kept over 8 days: {kept:.0%}",
                        font=font(13, True), fill=mg.WHITE, anchor="ma")  # fmt: skip
        dr.text((400 * z, 428 * z), "Red caps: where storm protons reach the orbit. White line: "
                "safety margin. Instruments are assumed to restart at once.", font=font(10.5),
                fill=mg.MUTED, anchor="ma")  # fmt: skip
        return im.resize((mg.WIDTH * scale, mg.HEIGHT * scale), Image.Resampling.LANCZOS)

    return draw


def still(draw: Callable[[float], Image.Image], out: Path) -> None:
    """Four sample frames on one sheet, for a check by eye."""
    times = frame_times()
    sheet = Image.new("RGB", (mg.WIDTH * 2, mg.HEIGHT * 2))
    for n, at in enumerate(SAMPLES):
        frame = draw(float(times[int(at * (len(times) - 1))]))
        sheet.paste(frame, ((n % 2) * mg.WIDTH, (n // 2) * mg.HEIGHT))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--modes", type=Path, default=MODES)
    ap.add_argument("--out", type=Path, default=GIF)
    ap.add_argument("--still", type=Path, default=None, help="write four sample frames instead")
    ap.add_argument("--mp4", type=Path, default=None, help="write a video instead (viz group)")
    args = ap.parse_args()
    modes = json.loads(args.modes.read_text())
    draw = build(mg.load(), modes)
    if args.still is not None:
        still(draw, args.still)
        return
    if args.mp4 is not None:
        n = mg.write_mp4(build(mg.load(), modes, scale=2), frame_times(), args.mp4, HOLD_MS)
    else:
        n = mg.write_gif(draw, frame_times(), args.out, HOLD_MS)
    print(f"{n} frames, {(args.mp4 or args.out).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
