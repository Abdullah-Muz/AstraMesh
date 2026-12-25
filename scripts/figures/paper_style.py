"""One style for every figure of the repository: type, lines, colours, labels and a text check.

Importing this module changes no global Matplotlib setting. A draw function is decorated with
``@styled()``, and ``save`` and ``problems`` enter the same settings again, because Matplotlib
creates some ticks only while it draws.

**Type.** STIX, which comes with Matplotlib: 9 pt labels, 8 pt ticks and legends, at least 7 pt
everywhere, at 7.0 in width.

**Colours** (colour-blind safe, after Okabe-Ito and Tol). A planner has one colour and one marker
in every figure, and nothing else uses them: ``PLANNERS``. Protection arms (``ARMS``), forecast
models (``MODELS``) and storms (``STORMS``) share the other hues and never appear together.
Marker, fill or line style tells the series apart without colour.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.path import Path as Outline
from matplotlib.text import Text
from matplotlib.transforms import Bbox

WIDTH_IN = 7.0
DPI = 300
MIN_PT = 7.0
MINUS = "\N{MINUS SIGN}"

RC: dict[str, Any] = {
    "font.family": "STIXGeneral",
    "mathtext.fontset": "stix",
    "font.size": 8.0,
    "axes.labelsize": 9.0,
    "axes.titlesize": 9.0,
    "axes.titlelocation": "left",
    "axes.titlepad": 4.0,
    "axes.linewidth": 0.6,
    "axes.grid": False,
    "axes.unicode_minus": True,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "legend.fontsize": 8.0,
    "legend.frameon": False,
    "legend.handlelength": 1.8,
    "legend.columnspacing": 1.6,
    "lines.linewidth": 1.0,
    "lines.markersize": 4.5,
    "lines.markeredgewidth": 0.9,
    "errorbar.capsize": 2.0,
    "hatch.linewidth": 0.5,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
} | {
    f"{axis}tick.{key}": value
    for axis in "xy"
    for key, value in {
        "direction": "in",
        "major.size": 3.5,
        "major.width": 0.6,
        "minor.size": 2.0,
        "minor.width": 0.5,
        "minor.visible": True,
    }.items()
} | {"xtick.top": True, "ytick.right": True}  # fmt: skip


@dataclass(frozen=True)
class Series:
    label: str
    colour: str
    marker: str
    filled: bool = True
    line: str = "-"

    @property
    def face(self) -> str:
        return self.colour if self.filled else "white"

    def points(self) -> dict[str, Any]:
        """Keywords for ``plot`` and ``errorbar``."""
        return {"color": self.colour, "marker": self.marker, "mfc": self.face,
                "mec": self.colour}  # fmt: skip


BLACK, GREY, FAINT = "#000000", "#6E6E6E", "#C8C8C8"
PLANNERS = {
    "static_b0": Series("B0 (static schedule)", "#595959", "D"),
    "cbba_b3_timeout": Series("B3 + timeout", "#0072B2", "o"),
    "rule_b4": Series("B4", "#D55E00", "s", filled=False),
    "b4_resync": Series("B4 + re-sync", "#7F3B08", "s"),
    "b4_provisional": Series("B4 with provisional hand-on", "#882255", "s", line="--"),
}
GREEN, PURPLE, OLIVE, TEAL = "#117733", "#AA4499", "#8C8C2E", "#1A8A7D"
ARMS = {
    "baseline": Series("Baseline protection", BLACK, "^"),
    "shorter": Series("Shorter protection", GREEN, "v", filled=False, line="--"),
    "ratio": Series("Release margin, ratio 0.9", PURPLE, "P", filled=False),
    "q90": Series("Release margin, 0.9 quantile", OLIVE, "X", filled=False),
    "per_pass": Series("Only around the dangerous passes", GREEN, "o"),
}
MODELS = {
    "P-A": Series("P-A, persistence", BLACK, "v"),
    "P-B": Series("P-B", TEAL, "^"),
    "P-C": Series("P-C", PURPLE, "P", filled=False),
}
STORMS = (  # in the order in which a figure needs them
    Series("", BLACK, "^"),
    Series("", GREEN, "v"),
    Series("", OLIVE, "X"),
    Series("", PURPLE, "P"),
)
# Modes: darker is more protected. None of these is a planner's colour.
MODES = {"NOMINAL": "#E3E6E8", "STORM_WATCH": "#E3C75F", "PROTECTIVE": "#5D3A72",
         "RECOVERY": "#B49BC2", "SAFE": "#000000"}  # fmt: skip
MODE_HATCH = {"RECOVERY": "//////"}  # its grey is close to that of STORM_WATCH


def styled(scale: float = 1.0) -> Any:
    """Context manager and decorator with the settings above; ``scale`` enlarges the type for a
    canvas that is not a page."""
    sizes = {k: v * scale for k, v in RC.items() if k.endswith(("font.size", "labelsize",
             "titlesize", "legend.fontsize"))}  # fmt: skip
    return mpl.rc_context(RC | sizes)


def new(height_in: float, ncols: int = 1, nrows: int = 1, **kw: Any) -> tuple[Figure, list[Axes]]:
    """Figure of text width; panels are lettered when there is more than one."""
    fig = Figure(figsize=(WIDTH_IN, height_in), layout="constrained")
    axes = [ax for row in fig.subplots(nrows, ncols, squeeze=False, **kw) for ax in row]
    if len(axes) > 1:
        for letter, ax in zip("abcdefgh", axes, strict=False):
            ax.set_title(f"({letter})")
    return fig, axes


def number(x: float, _pos: object = None) -> str:
    """Tick label with a thin space between thousands (STIX has no such character, but its
    mathematics has)."""
    text = f"{abs(x):,.10g}".replace(",", r"\,")
    return f"${MINUS if x < 0 else ''}{text}$"


def categories(axis: Any, positions: Sequence[float], labels: Sequence[str]) -> None:
    """Named rows or columns: labels without tick marks."""
    axis.set_ticks(positions, labels)
    axis.set_tick_params(which="both", length=0)


def legend_above(fig: Figure, handles: Sequence[Any], ncols: int, **kw: Any) -> None:
    """One frameless row above the panels, where it covers no data."""
    fig.legend(handles=handles, loc="outside upper center", ncols=ncols, borderaxespad=0.2, **kw)


def end_labels(ax: Axes, items: Sequence[tuple[float, str, str]], size: float = 8.0) -> None:
    """Label lines beside the right-hand axis at the height of their last value. ``items``: the
    value, the text and its colour. Labels that would touch are moved apart, with a thin line
    back to the value. Call it last: it lays the figure out to know the heights."""
    fig = ax.get_figure(root=True)
    assert fig is not None
    texts = [ax.annotate(text, (1.0, y), xycoords=("axes fraction", "data"), xytext=(7, 0),
                         textcoords="offset points", fontsize=size, color=colour, va="center",
                         linespacing=1.0) for y, text, colour in items]  # fmt: skip
    fig.draw_without_rendering()
    per_pt = fig.dpi / 72.0
    order = sorted(range(len(items)), key=lambda i: items[i][0])
    at = [float(ax.transData.transform((0.0, items[i][0]))[1]) / per_pt for i in order]
    half = [texts[i].get_window_extent().height / per_pt / 2 + 0.8 for i in order]
    pos = list(at)
    for _ in range(200):  # push neighbours apart evenly
        for k in range(len(pos) - 1):
            short = half[k] + half[k + 1] - (pos[k + 1] - pos[k])
            if short > 1e-3:
                pos[k] -= short / 2
                pos[k + 1] += short / 2
    for k, i in enumerate(order):
        shift = pos[k] - at[k]
        texts[i].set_position((7, shift))
        if abs(shift) > 1.0:
            ax.annotate("", (1.0, items[i][0]), xycoords=("axes fraction", "data"),
                        xytext=(6.5, shift), textcoords="offset points",
                        arrowprops={"arrowstyle": "-", "lw": 0.4, "color": items[i][2],
                                    "shrinkA": 0, "shrinkB": 0})  # fmt: skip


@styled()
def save(fig: Figure, png: Path, pdf: Path | None = None) -> None:
    """PNG, and with a folder in ``pdf`` a vector PDF with embedded TrueType fonts."""
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, dpi=DPI, pil_kwargs={"optimize": True})
    if pdf is not None:
        pdf.mkdir(parents=True, exist_ok=True)
        fig.savefig(pdf / f"{png.stem}.pdf", metadata={"CreationDate": None})


# -- the text check ------------------------------------------------------------------------------
def _texts(fig: Figure) -> list[Text]:
    """Every text that is drawn: tick labels outside the axis limits are not."""
    skip: set[int] = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            shown = {id(t) for t in axis._update_ticks()} if ax.axison else set()  # type: ignore[attr-defined]
            for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]:
                if id(tick) not in shown:
                    skip |= {id(tick.label1), id(tick.label2)}
    return [t for t in fig.findobj(Text) if isinstance(t, Text) and id(t) not in skip
            and t.get_visible() and t.get_text().strip()]  # fmt: skip


def _drawn(ax: Axes) -> list[tuple[str, Outline, bool]]:
    """Outlines of the lines, intervals and bars in ``ax`` in pixels, and whether each is an area.
    Artists whose gid is "box" hold their own text and are left out."""
    out = []
    for line in ax.lines:
        if not line.get_visible() or len(np.asarray(line.get_xdata())) == 0:
            continue
        path = line.get_transform().transform_path(line.get_path())
        ok = np.isfinite(path.vertices).all(axis=1)
        if str(line.get_linestyle()) not in ("None", "none", "", " "):
            out.append(("line", Outline(np.asarray(path.vertices)[ok]), False))
        if str(line.get_marker()) not in ("None", "none", "", " "):
            r = line.get_markersize() / 2 * ax.figure.dpi / 72.0
            out += [("marker", Outline([(x - r, y - r), (x + r, y - r), (x + r, y + r),
                                        (x - r, y + r), (x - r, y - r)]), True)
                    for x, y in np.asarray(path.vertices)[ok]]  # fmt: skip
    for c in ax.collections:
        out += [("interval", c.get_transform().transform_path(p), False) for p in c.get_paths()
                if len(p.vertices)]  # fmt: skip
    for patch in ax.patches:
        if patch.get_gid() != "box" and patch.get_visible():
            path = patch.get_transform().transform_path(patch.get_path())
            if patch.get_clip_on():
                path = path.clip_to_bbox(ax.bbox)
                if not len(path.vertices):
                    continue
            out.append(("patch", path, bool(patch.get_fill())))
    return out


@styled()
def problems(fig: Figure) -> list[str]:
    """Text that leaves the figure, is smaller than ``MIN_PT``, or touches other text, a line, a
    marker, an interval or a bar. Empty when the figure is clean."""
    if not isinstance(fig.canvas, FigureCanvasAgg):
        FigureCanvasAgg(fig)
    fig.canvas.draw()
    found = []
    boxes: list[tuple[str, Bbox]] = []
    for t in _texts(fig):
        name = t.get_text().replace("\n", " ")
        if t.get_fontsize() < MIN_PT:
            found.append(f"{name!r} is {t.get_fontsize():g} pt")
        b = Text.get_window_extent(t)  # of an annotation: the text without its arrow
        if b.x0 < 0 or b.y0 < 0 or b.x1 > fig.bbox.x1 or b.y1 > fig.bbox.y1:
            found.append(f"{name!r} leaves the figure")
        boxes.append((name, Bbox.from_extents(b.x0 + 0.5, b.y0 + 0.5, b.x1 - 0.5, b.y1 - 0.5)))
    found += [f"{n1!r} overlaps {n2!r}" for (n1, b1), (n2, b2) in combinations(boxes, 2)
              if b1.overlaps(b2)]  # fmt: skip
    for ax in fig.axes:
        for box in (p.get_window_extent() for p in ax.patches if p.get_gid() == "box"):
            found += [f"{name!r} leaves its box" for name, b in boxes
                      if box.contains(*b.p0 + b.size / 2)
                      and not (box.contains(*b.p0) and box.contains(*b.p1))]  # fmt: skip
        for kind, path, area in _drawn(ax):
            found += [f"{name!r} lies on a {kind}" for name, b in boxes
                      if path.intersects_bbox(b, filled=area)]  # fmt: skip
    return found
