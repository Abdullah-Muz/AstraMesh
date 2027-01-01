"""One film: a flare on the Sun, satellites in the storm that followed, then the learned edge.

Nothing is simulated or drawn again: the frames of ``make_sun_intro.py``, ``make_storm_video.py``
and ``make_model_explained.py`` are joined with three cards. The first is the result card of the
storm video without the link. The second says why the model was tried, the third what it was worth.

    uv run --group viz python scripts/figures/make_film.py --intro <dir> --storm <dir> \\
        --model <dir> --frames <dir>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from functools import cache
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_console as mc
import make_model_art as ma
import make_storm_video as sv

FPS, FADE = sv.FPS, 15  # the model's frames run at 30 instead of 24 a second
RESULT, BRIDGE, END = 165, 175, 240  # frames of each card, its fade in included
MP4 = sv.mg.ROOT / "docs/media/astramesh_film.mp4"
Shot = tuple[Path, Path | None, float]  # a frame, the one it fades into, and how far


def bridge(storm: Image.Image) -> Image.Image:
    return sv.film().card([
        (230, "11 MAY 2024, 07:11 UTC", 34, mc.AMBER, mc.SEMI),
        (282, "Where does the danger zone begin?", 68, mc.WHITE, mc.SEMI),
        (420, "Team B used a simple rule with a wide safety margin.", 42, mc.TEXT, mc.REGULAR),
        (474, "Can machine learning find the edge more precisely?", 42, mc.TEXT, mc.REGULAR),
        (590, "A look inside the model, with real readings", 46, mc.WHITE, mc.SEMI),
        (650, "from a real satellite flying north to Alaska", 46, mc.WHITE, mc.SEMI),
        (780, "250 decision trees, trained on 102 older storms", 30, mc.MUTED, mc.REGULAR),
    ], behind=storm)  # fmt: skip


def verdict(model: Image.Image) -> Image.Image:
    return sv.film().card([
        (120, "Was the model worth it?", 60, mc.WHITE, mc.SEMI),
        (200, "tested on 14 recent storms, against the simple rule", 32, mc.MUTED, mc.REGULAR),
        (292, "As safe against protons", 38, sv.OBSERVED, mc.SEMI),
        (344, "It missed none of the 369 hours of danger that satellites measured.", 34, mc.TEXT,
         mc.REGULAR),
        (430, "Hardly more science", 38, mc.AMBER, mc.SEMI),
        (482, "0.9 percentage points more at best, 0.2 with a 15-minute restart.", 34,
         mc.TEXT, mc.REGULAR),
        (568, "It let in more electrons", 38, sv.OFF, mc.SEMI),
        (620, "The wide margin of the simple rule keeps most of them out.", 34, mc.TEXT,
         mc.REGULAR),
        (730, "So AstraMesh keeps the simple rule.", 46, mc.WHITE, mc.SEMI),
        (890, "AstraMesh", 44, mc.WHITE, mc.SEMI),
        (948, "github.com/Abdullah-Muz/AstraMesh", 32, sv.READY, mc.REGULAR),
    ], behind=model)  # fmt: skip


def shots(intro: list[Path], storm: list[Path], model: list[Path],
          cards: list[Path]) -> list[Shot]:  # fmt: skip
    """Every frame of the film in order; ``storm`` ends before its own closing card."""
    result, why, worth = cards

    def fade(a: Path, b: Path) -> list[Shot]:
        return [(a, b, (n + 1) / (FADE + 1)) for n in range(FADE)]

    def hold(a: Path, many: int) -> list[Shot]:
        return [(a, None, 0.0)] * many

    return [*((p, None, 0.0) for p in intro), *fade(intro[-1], storm[0]),
            *((p, None, 0.0) for p in storm), *fade(storm[-1], result),
            *hold(result, RESULT - FADE), *fade(result, why), *hold(why, BRIDGE - FADE),
            *fade(why, model[0]), *((p, None, 0.0) for p in model), *fade(model[-1], worth),
            *hold(worth, END - FADE)]  # fmt: skip


def draw(path: Path, make: Callable[[], Image.Image]) -> Path:
    if not path.exists():
        make().save(path)
    return path


@cache
def picture(path: Path) -> Image.Image:
    with Image.open(path) as im:
        return im.convert("RGB")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--intro", type=Path, required=True, help="frames of make_sun_intro.py")
    ap.add_argument("--storm", type=Path, required=True, help="frames of make_storm_video.py")
    ap.add_argument("--model", type=Path, required=True, help="frames of make_model_explained.py")
    ap.add_argument("--frames", type=Path, required=True, help="empty folder for the film")
    ap.add_argument("--mp4", type=Path, default=MP4)
    ap.add_argument("--crf", type=int, default=28)
    ap.add_argument("--cards", action="store_true", help="draw the cards only")
    args = ap.parse_args()
    args.frames.mkdir(parents=True, exist_ok=True)
    intro = sorted(args.intro.glob("*.png"))
    storm = sorted(args.storm.glob("*.png"))[: round(sv.MOVE_END * FPS)]
    model = sorted(args.model.glob("*.png"))
    cards = [
        draw(args.frames / "result.png", lambda: sv.film().closing(link=False)),
        draw(args.frames / "why.png", lambda: bridge(picture(storm[-1]))),
        draw(args.frames / "worth.png", lambda: verdict(picture(model[-1]))),
    ]
    if args.cards:
        return
    for n, (a, b, u) in enumerate(shots(intro, storm, model, cards)):
        path = args.frames / f"{n:04d}.png"
        path.unlink(missing_ok=True)
        if b is None:
            path.symlink_to(a.resolve())
        else:
            Image.blend(picture(a), picture(b), u).save(path, compress_level=1)
    ma.encode(args.frames, args.mp4, FPS, args.crf)
    print(f"{(n + 1) / FPS:.1f} s, {args.mp4.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
