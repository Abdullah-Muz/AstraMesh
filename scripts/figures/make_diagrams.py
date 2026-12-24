"""The two diagrams of the README: one agent, and the five protection modes.

They show code, not results. Every box and arrow was read from ``src/astramesh``: the agent from
``simulation/``, ``agents/``, ``planning/`` and ``health/``; the modes and their default limits
from the protection supervisor, as ``docs/PROTECTION_MODES.md`` describes them. A change there
needs a change here.

    uv run python scripts/figures/make_diagrams.py [--out docs/figures] [--pdf FOLDER]
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import paper_style as ps
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Polygon, Rectangle

ROOT = Path(__file__).resolve().parents[2]
OFF = "#DDD3E4"  # payload off: a tint of the PROTECTIVE colour
Point = tuple[float, float]


def _canvas(height_in: float) -> tuple[Figure, Axes]:
    """One axes over the whole figure, in inches."""
    fig = Figure(figsize=(ps.WIDTH_IN, height_in))
    ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
    ax.set_axis_off()
    ax.set_xlim(0, ps.WIDTH_IN)
    ax.set_ylim(0, height_in)
    return fig, ax


def _box(ax: Axes, x0: float, x1: float, y0: float, y1: float, title: str, sub: str = "",
         fill: str = "white") -> None:  # fmt: skip
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=fill, ec=ps.BLACK, lw=0.8, gid="box"))
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    lines = sub.count("\n") + 1 if sub else 0
    ax.text(x, y + 0.065 * lines, title, ha="center", va="center", fontsize=9, linespacing=1.0)
    if sub:
        ax.text(x, y - 0.085 * (title.count("\n") + 1), sub, ha="center", va="center", fontsize=8,
                linespacing=1.0)  # fmt: skip


def _arrow(ax: Axes, points: Sequence[Point], both: bool = False, lw: float = 0.9) -> None:
    """Straight pieces along ``points`` with a head at the end, or at both ends."""
    size = 0.075 + 0.02 * lw
    pts = [list(p) for p in points]
    for end, before in ((-1, -2), (0, 1))[: 2 if both else 1]:
        (x, y), (bx, by) = pts[end], pts[before]
        length = ((x - bx) ** 2 + (y - by) ** 2) ** 0.5
        ux, uy = (x - bx) / length, (y - by) / length
        base = (x - size * ux, y - size * uy)
        w = 0.38 * size
        sides = [(base[0] - w * uy, base[1] + w * ux), (base[0] + w * uy, base[1] - w * ux)]
        ax.add_patch(Polygon([(x, y), *sides], fc=ps.BLACK, lw=0))
        pts[end] = [base[0] + 0.01 * ux, base[1] + 0.01 * uy]
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ps.BLACK, lw=lw,
            solid_joinstyle="miter", solid_capstyle="butt")  # fmt: skip


def _label(ax: Axes, x: float, y: float, text: str, **kw: Any) -> None:
    ax.text(x, y, text, **{"ha": "center", "va": "bottom", "fontsize": 8, "linespacing": 1.0} | kw)


@ps.styled()
def draw_agent() -> Figure:
    fig, ax = _canvas(3.55)
    ax.add_patch(Rectangle((2.62, 0.08), 3.42, 3.39, fill=False, ec=ps.GREY, lw=0.8,
                           ls=(0, (4, 3))))  # fmt: skip
    _label(ax, 4.33, 3.24, "One spacecraft agent", fontsize=9, style="italic")
    _box(ax, 0.06, 1.36, 2.36, 3.06, "Simulator", "no agent reads\nits truth")
    _box(ax, 0.06, 1.36, 0.22, 1.86, "Three other\nagents", "simulated\ncrosslinks")
    _box(ax, 2.78, 4.28, 2.36, 3.06, "Protection supervisor", "five modes")
    _box(ax, 2.78, 4.28, 1.26, 1.86, "Planner", "B3 + timeout or B4")
    _box(ax, 2.78, 4.28, 0.22, 0.76, "Health beliefs", "about the peers")
    _box(ax, 5.18, 5.90, 2.36, 3.06, "Payload\ncommand")
    _box(ax, 6.26, 6.94, 2.36, 3.06, "Payload", "simulated")

    _arrow(ax, [(1.36, 2.71), (2.78, 2.71)])
    _label(ax, 1.98, 2.76, "Sensor packets:")
    _label(ax, 1.98, 2.66, "own battery,\nposition,\nrisk forecast", va="top")
    _arrow(ax, [(1.36, 1.56), (2.78, 1.56)], both=True)
    _label(ax, 1.98, 1.61, "Status and bids")
    _arrow(ax, [(1.36, 0.49), (2.78, 0.49)])
    _label(ax, 1.98, 0.54, "Messages\nthat arrive")
    _arrow(ax, [(3.53, 2.36), (3.53, 1.86)])
    _label(ax, 3.60, 2.11, "Give up tasks\nwhen protected", ha="left", va="center")
    _arrow(ax, [(3.53, 0.76), (3.53, 1.26)])
    _label(ax, 3.60, 1.01, "A peer is lost", ha="left", va="center")
    _arrow(ax, [(4.28, 2.71), (5.18, 2.71)], lw=2.4)
    _label(ax, 4.72, 2.78, "Payload off,")
    _label(ax, 4.72, 2.64, "whatever the\nplan says", va="top")
    _arrow(ax, [(4.28, 1.56), (5.54, 1.56), (5.54, 2.36)])
    _label(ax, 4.90, 1.61, "Planned task")
    _arrow(ax, [(5.90, 2.71), (6.26, 2.71)])
    return fig


@ps.styled()
def draw_modes() -> Figure:
    fig, ax = _canvas(3.25)
    _box(ax, 0.06, 0.98, 1.22, 3.19, "NOMINAL")
    _box(ax, 2.84, 4.14, 2.50, 3.00, "STORM_WATCH")
    _box(ax, 5.92, 6.94, 1.22, 3.19, "PROTECTIVE", fill=OFF)
    _box(ax, 2.84, 4.14, 1.42, 1.92, "RECOVERY", fill=OFF)
    _box(ax, 2.84, 4.14, 0.16, 0.66, "SAFE", fill=OFF)

    _arrow(ax, [(0.98, 2.86), (2.84, 2.86)])
    _label(ax, 1.91, 2.91, "Any risk 0.6 or more,\nor invalid for over 10 min")
    _arrow(ax, [(2.84, 2.64), (0.98, 2.64)])
    _label(ax, 1.91, 2.59, "All risks valid and\nbelow 0.5 for 30 min", va="top")
    _arrow(ax, [(4.14, 2.75), (5.92, 2.75)])
    _label(ax, 5.03, 2.80, "Radiation 1.0 or more")
    _arrow(ax, [(4.14, 1.78), (5.92, 1.78)])
    _label(ax, 5.03, 1.83, "Radiation 1.0 or more")
    _arrow(ax, [(5.92, 1.56), (4.14, 1.56)])
    _label(ax, 5.03, 1.51, "Valid radiation\nbelow 0.8 for 30 min", va="top")
    _arrow(ax, [(2.84, 1.67), (0.98, 1.67)])
    _label(ax, 1.91, 1.72, "Valid radiation below 0.8\nfor 5 min, and checks pass")
    _arrow(ax, [(3.49, 0.66), (3.49, 1.42)])
    _label(ax, 3.56, 1.02, "No fault and battery\n50 % or more for 10 min", ha="left", va="center")
    _label(ax, 0.98, 0.41, "Any mode", ha="right", va="center", fontsize=9, style="italic")
    _arrow(ax, [(1.05, 0.41), (2.84, 0.41)])
    _label(ax, 1.94, 0.46, "Critical fault, or\nbattery 10 % or less")
    ax.legend(handles=[Patch(fc="white", ec=ps.BLACK, lw=0.8, label="Payload allowed"),
                       Patch(fc=OFF, ec=ps.BLACK, lw=0.8, label="Payload off")],
              loc="lower right", bbox_to_anchor=(6.98, 0.06), bbox_transform=ax.transData,
              borderaxespad=0.0)  # fmt: skip
    return fig


DIAGRAMS = {
    "d1_agent.png": draw_agent,
    "d2_protection_modes.png": draw_modes,
}


def make(out: Path, pdf: Path | None = None) -> list[Path]:
    for name, draw in DIAGRAMS.items():
        fig = draw()
        for text in ps.problems(fig):
            print(f"CHECK {name}: {text}")
        ps.save(fig, out / name, pdf)
    return [out / name for name in DIAGRAMS]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "figures")
    ap.add_argument("--pdf", type=Path, metavar="FOLDER",
                    help="also write vector PDFs with embedded fonts there")  # fmt: skip
    args = ap.parse_args(argv)
    for p in make(args.out, args.pdf):
        print(p)


if __name__ == "__main__":
    main()
