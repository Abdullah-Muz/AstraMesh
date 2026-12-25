"""Report figures F1 - F10, F12 and F13 from committed results only (DL-125).

Every figure reads committed files under ``docs/results/`` and the pinned storm series in
``configs/data/``. Nothing is simulated or re-estimated here: each draw function reads,
selects and plots, and the only arithmetic is shown in the code (sums over a storm's arms
and spacecraft, absolute values, a change since day 0). Each caption says what is
*simulated* (formation, utility, hazard, protection) and what is *measured* (GOES flux,
OMNI SYM-H), as spec §19 requires. The PNGs are not byte-reproducible (as
``formation_plots.py`` notes), so they are not hashed; ``README.md`` in the output folder
lists each figure's source files.

``--current`` draws F2 - F7 from the rerun of DL-159 (``docs/results/rerun_current/``) instead,
into a folder of its own; without it the recorded files are read, also once a rerun is
recorded. A figure whose runs are not all rerun yet is skipped.

``paper_style.py`` holds the type, line and colour choices of the whole set. ``--pdf`` adds vector
versions for a paper. Text that touches other text, a line or the edge of a figure is reported.

    uv run python scripts/figures/make_figures.py [--out docs/figures]
    uv run python scripts/figures/make_figures.py --current [--out docs/figures/rerun_current]
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import matplotlib.dates as mdates
import numpy as np
import paper_style as ps
from matplotlib.axes import Axes
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import LogLocator, MaxNLocator, MultipleLocator, NullLocator

ROOT = Path(__file__).resolve().parents[2]
COMPARED = ("cbba_b3_timeout", "rule_b4")  # the planners of the storm studies
ARM_LABELS = {
    "handover": "Forecast handover",
    "shorter": "Shorter protection",
    "no_lookahead": "No look-ahead (A1)",
    "no_forecast": "No forecast (A2)",
    "no_hysteresis": "No hysteresis (A3)",
    "no_reconciliation": "No reconciliation (A4)",
}
STORM_LABELS = {
    "jul18_2023": "18 Jul 2023",
    "jul29_2023": "29 Jul 2023",
    "jan29_2024": "29 Jan 2024",
    "mar23_2024": "23 Mar 2024",
    "may2024": "May 2024",
    "20240606": "6 Jun 2024",
    "20241007": "7 Oct 2024",
    "20241025": "25 Oct 2024",
    "20250330": "30 Mar 2025",
    "20251109": "9 Nov 2025",
    "20260117": "17 Jan 2026",
    "2000km": r"$2\,000$ km",
    "5000km": r"$5\,000$ km",
}


@dataclass(frozen=True)
class FigureSpec:
    name: str
    title: str
    caption: str
    sources: tuple[str, ...]
    draw: Callable[[Path], Figure]


# -- readers -------------------------------------------------------------------------------
def read_csv(root: Path, rel: str) -> list[dict[str, str]]:
    with (root / rel).open(newline="") as f:
        return list(csv.DictReader(f))


def read_json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text())


def _f(x: str) -> float:
    return float(x) if x != "" else float("nan")


# -- F1 the 23 Mar 2024 storm -------------------------------------------------------------------
F1_SERIES = "configs/data/fold_mar23_2024_series.json"


@ps.styled()
def draw_f1(root: Path) -> Figure:
    d = read_json(root, F1_SERIES)
    start = np.datetime64(d["record_start_utc"].rstrip("Z"), "s")
    step = int(d["step_s"])
    lat = int(d["latency_s"])
    n = len(d["truth_flux_pfu"])
    t_rec = start + np.arange(n) * np.timedelta64(step, "s")  # record start
    t_issue = t_rec + np.timedelta64(lat, "s")  # issued when its record arrives

    def arr(xs: list[float | None]) -> np.ndarray[Any, np.dtype[np.float64]]:
        return np.array([np.nan if x is None else x for x in xs], dtype=float)

    fig, (ax, ax2) = ps.new(4.4, nrows=2, sharex=True, height_ratios=(1.35, 1.0))
    teal = ps.MODELS["P-B"].colour
    forecasts = d["forecast_flux_pfu"]
    # the measured line is thin and on top, so that neither forecast can hide it
    (q90,) = ax.plot(t_issue, arr(forecasts["P-B/q90"]), color="#A9D8D1", lw=0.8,
                     label="P-B forecast, 0.9 quantile")  # fmt: skip
    (q50,) = ax.plot(t_issue, arr(forecasts["P-B/q50"]), color=teal, lw=2.0,
                     label="P-B forecast, median")  # fmt: skip
    (truth,) = ax.plot(t_rec, arr(d["truth_flux_pfu"]), color=ps.BLACK, lw=0.6,
                       label="GOES-18, measured")  # fmt: skip
    for tol, who in ((50, "sc02"), (100, "sc00, sc01"), (200, "sc03")):
        ax.axhline(tol, color=ps.GREY, lw=0.6, ls=(0, (4, 3)), zorder=1)
        ax.annotate(f"{tol} pfu ({who})", (1.0, tol),
                    xycoords=("axes fraction", "data"), xytext=(5, 0),
                    textcoords="offset points", va="center")  # fmt: skip
    ax.set_yscale("log")
    ax.set_ylabel("≥ 10 MeV proton flux (pfu)")
    ax2.plot(t_rec, arr(d["sym_h_nt"]), color=ps.BLACK, lw=0.7)
    ax2.set_ylabel("SYM-H (nT)")
    ax2.set_xlabel("UTC (2024)")
    ax2.xaxis.set_major_locator(mdates.DayLocator())  # type: ignore[no-untyped-call]
    ax2.xaxis.set_minor_locator(mdates.HourLocator(byhour=(6, 12, 18)))  # type: ignore[no-untyped-call]
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))  # type: ignore[no-untyped-call]
    ax2.set_xlim(t_rec[0], t_issue[-1])
    ps.legend_above(fig, [truth, q50, q90], ncols=3)
    return fig


# -- F2 held-out storms ------------------------------------------------------------------------
F2_SRC = "docs/results/heldout_summary.csv"


def _intervals(ax: Axes, rows: list[dict[str, str]], y: np.ndarray[Any, Any], planner: str,
               stem: tuple[str, str, str] = ("mean", "ci_lo", "ci_hi")) -> Any:  # fmt: skip
    """Means with their 95 % intervals, one row each; no bar where the interval is one value."""
    m, lo, hi = (np.array([_f(r[c]) for r in rows]) for c in stem)
    err = np.where(hi > lo, [m - lo, hi - m], np.nan)
    p = ps.PLANNERS[planner]
    return ax.errorbar(m, y, xerr=err, ls="none", lw=0.9, label=p.label, **p.points())


@ps.styled()
def draw_f2(root: Path) -> Figure:
    rows = [r for r in read_csv(root, F2_SRC) if r["scope"] == "pooled: all test storms"]
    fig, (ax,) = ps.new(3.1)
    arms = list(ARM_LABELS)
    y = np.arange(len(arms), dtype=float)
    handles = []
    for planner, off in zip(COMPARED, (-0.15, 0.15), strict=True):  # drawn in legend order
        by = {r["compared"]: r for r in rows if r["planner"] == planner}
        handles.append(_intervals(ax, [by[a] for a in arms], y + off, planner))
    ax.axvline(0.0, color=ps.BLACK, lw=0.6, zorder=1)
    ax.axhline(1.5, color=ps.FAINT, lw=0.6, zorder=1)  # candidates above, ablations below
    ps.categories(ax.yaxis, y.tolist(), [ARM_LABELS[a] for a in arms])
    ax.set_ylim(len(arms) - 0.5, -0.5)
    ax.set_xlabel("Change in retention against baseline protection")
    ps.legend_above(fig, handles, ncols=2)
    return fig


# -- F3 ablations ------------------------------------------------------------------------------
F3_DEV = "docs/results/ablation_summary.csv"
F3_HELD = "docs/results/heldout_summary.csv"
ABLATIONS = ("no_lookahead", "no_forecast", "no_hysteresis", "no_reconciliation")


@ps.styled()
def draw_f3(root: Path) -> Figure:
    dev = [r for r in read_csv(root, F3_DEV) if r["scope"] == "pooled over storms"]
    held = [r for r in read_csv(root, F3_HELD) if r["scope"] == "pooled: all test storms"]
    fig, axes = ps.new(4.1, ncols=2, nrows=2, sharey=True, width_ratios=(1.6, 1.0))
    y = np.arange(len(ABLATIONS), dtype=float)
    handles = []
    for left, right, rows, key, title in (
        (axes[0], axes[1], dev, "ablation", "Phase 5 storms ($n$ = 5)"),
        (axes[2], axes[3], held, "compared", "Held-out storms ($n$ = 6)"),
    ):
        handles = []
        for planner, off in zip(COMPARED, (-0.15, 0.15), strict=True):
            by = {r[key]: r for r in rows if r["planner"] == planner}
            sel = [by[a] for a in ABLATIONS]
            handles.append(_intervals(left, sel, y + off, planner))
            hazard = [_f(r["max_extra_unprotected_s"]) for r in sel]
            right.plot(hazard, y + off, ls="none", **ps.PLANNERS[planner].points())
        left.axvline(0.0, color=ps.BLACK, lw=0.6, zorder=1)
        left.set_title(f"{left.get_title(loc='left')} {title}")
        ps.categories(left.yaxis, y.tolist(), [ARM_LABELS[a] for a in ABLATIONS])
        right.tick_params(axis="y", which="both", length=0)
        right.xaxis.set_major_formatter(ps.number)
    axes[1].sharex(axes[3])
    axes[1].tick_params(axis="x", labelbottom=False)
    axes[3].set_xlim(left=-0.05 * max(axes[3].dataLim.x1, axes[1].dataLim.x1))
    axes[0].set_ylim(len(ABLATIONS) - 0.5, -0.5)
    axes[2].set_xlabel("Change in retention against baseline protection")
    axes[3].set_xlabel("Worst extra unprotected hazard (s)")
    ps.legend_above(fig, handles, ncols=2)
    return fig


# -- F4 protection tuning ----------------------------------------------------------------------
F4_SRC = "docs/results/protection_tuning_summary.csv"
CHOSEN = "pt:600:600:none"  # the DL-101 choice (PROTECTION_TUNING.md)
ELIGIBLE_LIMIT_S = 600.0  # DL-101 rule: at most 600 s more unprotected hazard than the baseline


@ps.styled()
def draw_f4(root: Path) -> Figure:
    rows = read_csv(root, F4_SRC)
    fig, (ax, bx) = ps.new(3.3, ncols=2, sharey=True, width_ratios=(1.15, 1.0))
    styles = {"none": ps.ARMS["shorter"], "ratio_0.9": ps.ARMS["ratio"], "q90": ps.ARMS["q90"]}
    arms = [r["arm"].split(":") for r in rows if r["arm"] != "baseline"]
    looks = sorted({int(a[1]) for a in arms})
    dwells = sorted({int(a[2]) for a in arms})
    column = {(h, d): i * (len(dwells) + 0.6) + j
              for i, h in enumerate(looks) for j, d in enumerate(dwells)}  # fmt: skip
    ring: dict[str, Any] = {"marker": "o", "ms": 10, "mfc": "none", "mec": ps.BLACK, "mew": 0.8,
                            "ls": "none"}  # fmt: skip
    struck: dict[str, Any] = {"marker": "_", "ms": 11, "mec": ps.BLACK, "mew": 0.8, "ls": "none"}
    base = ps.ARMS["baseline"]
    xmax = ELIGIBLE_LIMIT_S
    for r in rows:
        x, y = _f(r["max_extra_unprotected_s"]), _f(r["mean_retention"])
        xmax = max(xmax, x)
        if r["arm"] == "baseline":
            ax.plot(x, y, ls="none", **base.points())
            bx.axhline(y, color=base.colour, lw=0.8, ls=(0, (4, 3)), zorder=1)
            continue
        _, h, dw, margin = r["arm"].split(":")
        for a, at in ((ax, x), (bx, column[int(h), int(dw)])):
            a.plot(at, y, ls="none", **styles[margin].points())
            if x > ELIGIBLE_LIMIT_S:
                a.plot(at, y, **struck)
            if r["arm"] == CHOSEN:
                a.plot(at, y, **ring)
    ax.axvline(ELIGIBLE_LIMIT_S, color=ps.GREY, lw=0.8, ls=(0, (4, 3)), zorder=1)
    ax.annotate(f"Limit, {ELIGIBLE_LIMIT_S:g} s", (ELIGIBLE_LIMIT_S, 1.0),
                xycoords=("data", "axes fraction"), xytext=(0, 4), textcoords="offset points",
                ha="center", va="bottom", color=ps.GREY)  # fmt: skip
    ax.set_xlim(-0.06 * xmax, 1.08 * xmax)
    ax.set_xlabel("Worst extra unprotected hazard (s)")
    ax.xaxis.set_major_formatter(ps.number)
    ax.set_ylabel("Retention, mean of three seeds")
    ps.categories(bx.xaxis, list(column.values()), [str(d) for _, d in column])
    bx.tick_params(axis="y", labelleft=False)
    for i, h in enumerate(looks):
        mid = i * (len(dwells) + 0.6) + (len(dwells) - 1) / 2
        bx.annotate(f"$H$ = {ps.number(h)} s", (mid, 0.0), xycoords=("data", "axes fraction"),
                    xytext=(0, -16), textcoords="offset points", ha="center", va="top")  # fmt: skip
        if i:
            bx.axvline(mid - (len(dwells) + 0.6) / 2, color=ps.FAINT, lw=0.6, zorder=1)
    bx.set_xlim(-0.7, max(column.values()) + 0.7)
    bx.set_xlabel("Release dwell $D$ (s), by look-ahead $H$", labelpad=16)
    handles = [
        Line2D([], [], ls="none", label=base.label, **base.points()),
        Line2D([], [], ls="none", label="No margin", **styles["none"].points()),
        Line2D([], [], ls="none", label="Margin, ratio 0.9", **styles["ratio_0.9"].points()),
        Line2D([], [], ls="none", label="Margin, 0.9 quantile", **styles["q90"].points()),
        Line2D([], [], label="Chosen", **ring),
        Line2D([], [], label="Not eligible", **struck),
    ]
    ps.legend_above(fig, handles, ncols=6, columnspacing=1.0, handletextpad=0.4)
    return fig


# -- F5 spread formation -----------------------------------------------------------------------
F5_SRC = "docs/results/spread_summary.csv"


@ps.styled()
def draw_f5(root: Path) -> Figure:
    rows = read_csv(root, F5_SRC)
    fig, (a1, a2) = ps.new(2.9, ncols=2)
    handles = []
    for arm, size in (("baseline", 5.5), ("shorter", 4.5)):
        s = ps.ARMS[arm]
        sel = sorted((r for r in rows if r["arm"] == arm), key=lambda r: float(r["spacing_km"]))
        x = [float(r["spacing_km"]) for r in sel]
        for a, col in ((a1, "retention"), (a2, "all_four_out_h")):
            (line,) = a.plot(x, [float(r[col]) for r in sel], ls=s.line, ms=size, label=s.label,
                             **s.points())  # fmt: skip
        handles.append(line)
    spacings = sorted({float(r["spacing_km"]) for r in rows})
    for a in (a1, a2):
        a.set_xscale("log")
        a.set_xticks(spacings, [ps.number(x) for x in spacings])
        a.set_xlabel("Along-track spacing (km)")
    a1.margins(y=0.15)
    a1.set_ylabel("Retention")
    a2.set_ylabel("All four out of tasking modes (h)")
    a2.set_ylim(0, 1.1 * a2.dataLim.y1)
    ps.legend_above(fig, handles, ncols=2)
    return fig


# -- F6 data latency ---------------------------------------------------------------------------
F6_SRC = "docs/results/negative_results.json"
LATENCIES_S = (0, 300, 600, 900, 1200)
RECORDED_LATENCY_S = 600


@ps.styled()
def draw_f6(root: Path) -> Figure:
    n6 = read_json(root, F6_SRC)["N6"]
    fig, (ax,) = ps.new(3.0)
    ax.axvline(RECORDED_LATENCY_S, color=ps.GREY, ls=(0, (4, 3)), lw=0.8, zorder=1)
    ends = []
    for (storm, by_lat), s in zip(n6.items(), ps.STORMS, strict=True):
        y = [
            sum(sum(sc["unprotected_s"].values()) for sc in by_lat[f"{lat}s"].values())
            for lat in LATENCIES_S
        ]  # sum over the four spacecraft
        ax.plot(LATENCIES_S[1:], y[1:], **s.points())
        ax.plot(LATENCIES_S[:2], y[:2], ls=":", color=s.colour)
        ax.plot(0, y[0], ls="none", marker=s.marker, mec=s.colour, mfc="none", ms=6)
        ends.append((float(y[-1]), STORM_LABELS[storm], s.colour))
    ax.annotate("Recorded setting", (RECORDED_LATENCY_S, 1.0), xycoords=("data", "axes fraction"),
                xytext=(0, 3), textcoords="offset points", ha="center", va="bottom",
                color=ps.GREY)  # fmt: skip
    ax.set_xticks(LATENCIES_S)
    ax.xaxis.set_major_formatter(ps.number)
    ax.xaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(ps.number)
    ax.set_xlabel("Latency of the measured data (s)")
    ax.set_ylabel("Unprotected hazard, four spacecraft (s)")
    ps.end_labels(ax, ends)
    return fig


# -- F7 re-sync --------------------------------------------------------------------------------
F7_SRC = "docs/results/resync_pairs.csv"
F7_GROUPS = {"phase5": "Phase 5 storms", "heldout": "Held-out storms", "spread": "Spread"}
BREAK_AT = 2.5  # break the axis if the longest bar is this many times the next one


@ps.styled()
def draw_f7(root: Path) -> Figure:
    rows = [r for r in read_csv(root, F7_SRC) if r["group"] != "test"]
    order = list(STORM_LABELS)  # Phase 5, held-out, then spread
    group = {r["storm"]: r["group"] for r in rows}
    storms = sorted(group, key=order.index)
    tot: dict[str, dict[str, int]] = {
        s: dict.fromkeys(("b4", "b4_split", "rs", "rs_split"), 0) for s in storms
    }
    for r in rows:  # sum over the storm's arms
        t = tot[r["storm"]]
        t["b4"] += int(r["b4_lost_available"])
        t["b4_split"] += int(r["b4_lost_available_split"])
        t["rs"] += int(r["resync_lost_available"])
        t["rs_split"] += int(r["resync_lost_available_split"])
    first, second = sorted((t[k] for t in tot.values() for k in ("b4", "rs")), reverse=True)[:2]
    broken = second > 0 and first > BREAK_AT * second
    main = 1.18 * (second if broken else max(first, 1))
    share = 0.24  # of the main part's length, at the same scale
    if broken:
        fig, axes = ps.new(4.5, ncols=2, sharey=True, width_ratios=(1.0, share))
        fig.get_layout_engine().set(wspace=0.0, w_pad=0.02)  # type: ignore[union-attr]
        axes[1].set_xlim(first - 0.5 * share * main, first + 0.5 * share * main)
        for ax in axes:
            ax.set_title("")
        _break_marks(axes[0], axes[1])
    else:
        fig, axes = ps.new(4.5)
    axes[0].set_xlim(0, main)
    y = np.arange(len(storms), dtype=float)
    h = 0.36
    for off, key, planner in ((-h / 2, "b4", "rule_b4"), (h / 2, "rs", "b4_resync")):
        colour = ps.PLANNERS[planner].colour
        total = np.array([tot[s][key] for s in storms])
        split = np.array([tot[s][key + "_split"] for s in storms])
        for ax in axes:
            ax.barh(y + off, split, h, color=colour, ec=colour, lw=0.6)
            ax.barh(y + off, total - split, h, left=split, fc="white", ec=colour, lw=0.6,
                    hatch="//////")  # fmt: skip
        for yy, v in zip(y + off, total, strict=True):
            ax = axes[1] if broken and v > main else axes[0]
            ax.annotate(str(v), (v, yy), xytext=(3, 0), textcoords="offset points",
                        va="center_baseline", fontsize=7)  # fmt: skip
    ps.categories(axes[0].yaxis, y.tolist(), [STORM_LABELS.get(s, s) for s in storms])
    axes[0].set_ylim(len(storms) - 0.4, -0.6)
    for ax in axes:
        ticks = 6 if ax is axes[0] else 1
        ax.xaxis.set_major_locator(MaxNLocator(ticks, integer=True, steps=[1, 2, 5, 10]))
        for k in range(1, len(storms)):
            if group[storms[k]] != group[storms[k - 1]]:
                ax.axhline(k - 0.5, color=ps.FAINT, lw=0.6, zorder=0)
    for g, text in F7_GROUPS.items():
        at = [k for k, s in enumerate(storms) if group[s] == g]
        if at:
            axes[-1].annotate(text, (1.0, float(np.mean(at))), xytext=(7, 0),
                              xycoords=("axes fraction", "data"), textcoords="offset points",
                              rotation=270, ha="left", va="center", color=ps.GREY)  # fmt: skip
    fig.supxlabel("Tasks lost while a spacecraft was available, summed over arms", fontsize=9)
    handles = [Patch(color=ps.PLANNERS[p].colour, label=ps.PLANNERS[p].label)
               for p in ("rule_b4", "b4_resync")]  # fmt: skip
    handles += [Patch(fc=ps.GREY, ec=ps.GREY, label="Owner views split"),
                Patch(fc="white", ec=ps.GREY, hatch="//////", lw=0.6,
                      label="Not split")]  # fmt: skip
    ps.legend_above(fig, handles, ncols=4)
    return fig


def _break_marks(left: Axes, right: Axes) -> None:
    """Two slanted strokes on each side of the gap between the parts of a broken x axis."""
    left.spines["right"].set_visible(False)
    right.spines["left"].set_visible(False)
    left.tick_params(axis="y", which="both", right=False)
    right.tick_params(axis="y", which="both", left=False, labelleft=False, length=0)
    stroke: dict[str, Any] = {"marker": [(-0.5, -1), (0.5, 1)], "ms": 7, "ls": "none",
                              "mec": ps.BLACK, "mew": 0.7, "clip_on": False}  # fmt: skip
    left.plot([1, 1], [0, 1], transform=left.transAxes, **stroke)
    right.plot([0, 0], [0, 1], transform=right.transAxes, **stroke)


# -- F8 Basilisk -------------------------------------------------------------------------------
F8_SRC = "docs/results/basilisk_daily.csv"


@ps.styled()
def draw_f8(root: Path) -> Figure:
    rows = [r for r in read_csv(root, F8_SRC) if int(r["day"]) > 0]  # day 0 is 0 by design
    s0 = float(read_csv(root, F8_SRC)[0]["K4_spacing_m"])
    day = [int(r["day"]) for r in rows]
    fig, (a1, a2) = ps.new(3.2, ncols=2, sharey=True)
    reference: dict[str, Any] = {"color": ps.GREY, "ls": (0, (4, 3))}
    drag = [float(r["K3_drag_effect_m"]) for r in rows]
    a1.plot(day, drag, **reference)
    ends = [(drag[-1], "Effect of drag\nin K3", ps.GREY)]
    for col, marker, face, text in (
        ("K1_dr_m", "o", "white", "K1, two-body"),
        ("K2_dr_m", "^", ps.BLACK, "K2, $J_2$"),
        ("K3_dr_m", "D", "white", "K3, $J_2$ and drag"),
    ):
        y = [float(r[col]) for r in rows]
        a1.plot(day, y, color=ps.BLACK, marker=marker, mfc=face, lw=0.8)
        ends.append((y[-1], text, ps.BLACK))
    change = [abs(float(r["K4_spacing_m"]) - s0) for r in rows]
    diff = [abs(float(r["K4_d_spacing_m"])) for r in rows]
    a2.plot(day, change, **reference)
    a2.plot(day, diff, color=ps.BLACK, marker="s", mfc="white", lw=0.8)
    a1.set_yscale("log")
    a1.yaxis.set_major_locator(LogLocator(numticks=7))
    a1.yaxis.set_minor_locator(LogLocator(subs=(1.0,), numticks=20))
    for a in (a1, a2):
        a.set_xlim(0.5, day[-1] + 0.5)
        a.xaxis.set_major_locator(MultipleLocator(2))
        a.xaxis.set_minor_locator(MultipleLocator(1))
        a.set_xlabel("Time (days)")
    a2.tick_params(axis="y", labelleft=False)
    a1.set_ylabel("$|\\Delta r|$ and $|\\Delta s|$ (m)")
    a1.set_title("(a) Position")
    a2.set_title("(b) Spacing of sc00 and sc01")
    ps.end_labels(a1, ends)
    ps.end_labels(a2, [(change[-1], "Change since\nday 0", ps.GREY),
                       (diff[-1], "K4", ps.BLACK)])  # fmt: skip
    return fig


# -- F9 forecast skill -------------------------------------------------------------------------
F9_SRC = "docs/results/storm_forecast.csv"


@ps.styled()
def draw_f9(root: Path) -> Figure:
    rows = [r for r in read_csv(root, F9_SRC) if r["split"] == "storm" and r["quantile"] == "0.5"]
    fig, (a1, a2) = ps.new(3.0, ncols=2)
    horizons = sorted({int(r["horizon_s"]) for r in rows})
    handles = []
    for k, (model, s) in enumerate(ps.MODELS.items()):
        sel = {int(r["horizon_s"]): r for r in rows if r["model"] == model}
        x = np.arange(len(horizons)) + 0.16 * (k - 1)  # the models side by side
        for a, col in ((a1, "pinball"), (a2, "pod_100pfu")):
            m = np.array([_f(sel[h][col]) for h in horizons])
            lo = np.array([_f(sel[h][col + "_lo"]) for h in horizons])
            hi = np.array([_f(sel[h][col + "_hi"]) for h in horizons])
            bars = a.errorbar(x, m, yerr=[m - lo, hi - m], ls="none", lw=0.9, label=s.label,
                              **s.points())  # fmt: skip
        handles.append(bars)
    names = {1800: "30 min", 3600: "1 h", 10800: "3 h"}
    for a in (a1, a2):
        ps.categories(a.xaxis, range(len(horizons)), [names[h] for h in horizons])
        a.set_xlim(-0.5, len(horizons) - 0.5)
        a.set_xlabel("Forecast horizon")
    a1.set_ylabel("Pinball loss of the median ($\\log_{10}$ pfu)")
    a1.set_ylim(bottom=0)
    a2.set_ylabel("Probability of detection, 100 pfu")
    a2.set_ylim(0, 1.05)
    ps.legend_above(fig, handles, ncols=3)
    return fig


# -- F10 fault scenarios -------------------------------------------------------------------------
F10_SRC = "docs/results/fault_comparison_summary.csv"
F10_PLANNERS = {  # said in full, because this figure is the first in the README
    "static_b0": "Static schedule (B0)",
    "cbba_b3_timeout": "CBBA with timeout (B3 + timeout)",
    "rule_b4": "Rule-based redistribution (B4)",
}
F10_SCENARIOS = {  # every scenario of the recorded comparison; S00 is the fault-free reference
    "S01": "One spacecraft lost",
    "S02": "Two spacecraft lost",
    "S03": "Payload degraded, 12 h",
    "S04": "Radio off, 3 h",
    "S05": "Network split, 6 h",
    "S07": "Radiation alert, 6 h",
    "S08": "Radiation alert, 10 min",
    "S09": "Alert and network split",
    "S10": "Alert and critical fault",
}
F10_NOTES = {  # where reacting does not win
    "S03": "Not noticed by\nany planner",
    "S04": "Nothing lost; reacting\nadds duplicates",
    "S05": "Nothing lost; reacting\nadds duplicates",
}


@ps.styled()
def draw_f10(root: Path) -> Figure:
    by = {(r["scenario"], r["method"]): r for r in read_csv(root, F10_SRC)}
    fig, (ax,) = ps.new(4.4)
    y0 = np.arange(len(F10_SCENARIOS), dtype=float)
    ax.axvline(1.0, color=ps.BLACK, lw=0.6, zorder=1)
    stem = ("retention_mean", "retention_ci95_lo", "retention_ci95_hi")
    handles = []
    for k, (method, label) in enumerate(F10_PLANNERS.items()):
        rows = [by[s, method] for s in F10_SCENARIOS]
        y = y0 + 0.25 * (k - 1)
        handles.append(_intervals(ax, rows, y, method, stem))
        handles[-1].set_label(label)
        for r, yy in zip(rows, y, strict=True):
            if _f(r["retention_mean"]) < 0.985:  # the means that are visibly below 1
                ax.annotate(f"{_f(r['retention_mean']):.2f}", (_f(r["retention_ci95_lo"]), yy),
                            xytext=(-6, 0), textcoords="offset points", fontsize=7,
                            color=ps.PLANNERS[method].colour, ha="right", va="center")  # fmt: skip
    for yy in y0[:-1] + 0.5:
        ax.axhline(yy, color=ps.FAINT, lw=0.4, zorder=0)
    for s, note in F10_NOTES.items():
        ax.annotate(note, (1.0, list(F10_SCENARIOS).index(s)), xycoords=("axes fraction", "data"),
                    xytext=(7, 0), textcoords="offset points", va="center",
                    linespacing=1.05)  # fmt: skip
    ps.categories(ax.yaxis, y0.tolist(), [f"{text} ({s})" for s, text in F10_SCENARIOS.items()])
    ax.set_ylim(len(F10_SCENARIOS) - 0.5, -0.5)
    x0, x1 = ax.dataLim.x0, ax.dataLim.x1
    ax.set_xlim(x0 - 0.12 * (x1 - x0), x1 + 0.05 * (x1 - x0))
    ax.set_xlabel("Retention")
    ps.legend_above(fig, handles, ncols=3)
    return fig


# -- F12 twenty years of storms ----------------------------------------------------------------
F12_SRC = "docs/results/past_storms_summary.csv"


@ps.styled()
def draw_f12(root: Path) -> Figure:
    rows = [r for r in read_csv(root, F12_SRC) if r["planner"] == "cbba_b3_timeout"]
    x = [_f(r["peak_pfu"]) for r in rows]
    fig, (ax,) = ps.new(3.1)
    ends = [[_f(r[f"{arm}_retention"]) for r in rows] for arm in ("baseline", "per_pass")]
    ax.vlines(x, *ends, color=ps.GREY, lw=0.6, zorder=1)
    handles = [
        ax.plot(x, y, ls="none", label=ps.ARMS[arm].label, **ps.ARMS[arm].points())[0]
        for arm, y in zip(("baseline", "per_pass"), ends, strict=True)
    ]
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(ps.number)
    ax.set_xlabel("Peak of the measured flux (pfu)")
    ax.set_ylabel("Retention, B3 + timeout")
    ps.legend_above(fig, handles, ncols=2)
    return fig


# -- F13 the cleared region against polar satellites -------------------------------------------
F13_SRC = "docs/results/polar_check_crossings.csv"
F13_BINS = (-500.0, -300.0, -200.0, -150.0, -100.0, -50.0, -20.0, 100.0)


@ps.styled()
def draw_f13(root: Path) -> Figure:
    rows = read_csv(root, F13_SRC)
    sym = np.array([_f(r["sym_h_nt"]) for r in rows])
    model = 65.2 - np.minimum(np.maximum(-sym, 0) / 19.11, 15)  # DL-091
    edge = model + np.array([_f(r["edge_minus_model_deg"]) for r in rows])
    fig, (ax,) = ps.new(3.3)
    ax.plot(sym, edge, ls="none", marker=".", ms=1.2, color=ps.GREY, alpha=0.35, rasterized=True)
    x = np.array([sym.min(), -286.65, 0.0, sym.max()])
    line = 65.2 - np.minimum(np.maximum(-x, 0) / 19.11, 15)
    handles = [
        ax.plot(x, line, color="black", lw=1.2, label="Model's edge")[0],
        ax.plot(x, line - 5, color="black", lw=1.0, ls="--", label="5° below it")[0],
    ]
    for lo, hi in pairwise(F13_BINS):
        q = (sym >= lo) & (sym < hi)
        a, b, c = np.percentile(edge[q], [5, 50, 95])
        bar = ax.errorbar(np.median(sym[q]), b, [[b - a], [c - b]], fmt="o", ms=4, lw=1.2,
                          capsize=2, color=ps.PLANNERS["cbba_b3_timeout"].colour, zorder=4,
                          label="Measured, median and 5 - 95 %")  # fmt: skip
    ax.set_xlabel("SYM-H (nT)")
    ax.set_ylabel("Invariant latitude of the edge (°)")
    ps.legend_above(fig, [bar, *handles], ncols=3)
    return fig


SIM = "Simulated"
FIGURES: tuple[FigureSpec, ...] = (
    FigureSpec(
        "f1_storm_mar2024.png",
        "F1. The March 2024 storm window (21 - 28 March)",
        "(a) Measured GOES ≥ 10 MeV proton flux (5-min records) and the P-B forecasts of the "
        "next-hour maximum, plotted at their issue time (record start + 600 s latency), with the "
        "three modelled spacecraft tolerances (dashed). (b) Measured OMNI SYM-H. The forecasts "
        "are model outputs from the pinned series; the tolerances are synthetic limits, not "
        "properties of a real payload. The whole 8-day pinned window is shown (21 - 28 Mar 2024); "
        "the onset is on 23 Mar.",
        (F1_SERIES,),
        draw_f1,
    ),
    FigureSpec(
        "f2_heldout_retention.png",
        "F2. Held-out storms: retention change by arm",
        f"{SIM}: pooled change in retention against the baseline protection over the six held-out "
        "storms (mean and 95 % t-interval, n = 6), for both planners, driven by measured storm "
        "data (HELDOUT.md, DL-115). Retention is utility divided by the same planner's utility "
        "in the same window without the storm. The wide B4 interval under A1 measures B4's "
        "ownership-split defect, not the value of look-ahead.",
        (F2_SRC,),
        draw_f2,
    ),
    FigureSpec(
        "f3_ablations.png",
        "F3. Ablations: science against hazard",
        f"{SIM}: what each part of the protection is worth. (a, c) Pooled change in retention "
        "when the part is removed (mean and 95 % t-interval). (b, d) Worst extra unprotected "
        "hazard on any spacecraft and storm in the same runs; it is equal for both planners, "
        "because protection does not depend on the planner. (a, b) The five Phase 5 storms "
        "(ABLATIONS.md, DL-108); (c, d) the six held-out storms (HELDOUT.md, DL-115). By spec "
        "§10.2 a gain that adds unprotected hazard is not better.",
        (F3_DEV, F3_HELD),
        draw_f3,
    ),
    FigureSpec(
        "f4_protection_tuning.png",
        "F4. Protection tuning on the February 2024 storm",
        f"{SIM}: retention (mean of seeds 1 - 3) of each protection arm, planner B4, on the "
        "tuning storm (PROTECTION_TUNING.md). (a) Against the worst extra unprotected hazard. "
        "Arms right of the 600 s limit were not eligible (DL-101). The arms with a release margin "
        "share one hazard value per margin, and some points coincide. (b) The same arms by "
        "look-ahead H and release dwell D, which separates them; the dashed line is the baseline "
        "protection. The ring marks the chosen arm and the stroke the arms that were not "
        "eligible. The retention axis does not start at 0.",
        (F4_SRC,),
        draw_f4,
    ),
    FigureSpec(
        "f5_spread_formation.png",
        "F5. Spread formation on 23 - 24 March 2024",
        f"{SIM}: (a) retention against QUIET at the same spacing, and (b) hours with all four "
        "spacecraft out of the tasking modes at once, against along-track spacing (B4, "
        "seeds 1 - 3 identical; SPREAD_FORMATION.md). The retention axis does not start at 0. "
        "Duplicates are not charged here: at 2 000 km shorter protection makes 108 duplicates "
        "and, charged, falls below the baseline.",
        (F5_SRC,),
        draw_f5,
    ),
    FigureSpec(
        "f6_latency.png",
        "F6. Data latency and onset hazard",
        f"{SIM}: baseline unprotected hazard (summed over the four spacecraft; all of it at "
        "onsets) against the latency of the measured-data series, on the four storms whose "
        "baseline has unprotected hazard (NEGATIVE_RESULTS.md N6). Open symbols, "
        "reached by dotted lines: 0 s is non-causal (the 5-min average is not yet complete) and "
        "is a bound only.",
        (F6_SRC,),
        draw_f6,
    ),
    FigureSpec(
        "f7_resync_lost.png",
        "F7. B4 ownership re-sync: tasks lost while available",
        f"{SIM}: tasks completed in the storm's B4 QUIET but lost while some spacecraft was in "
        "a tasking mode for a whole window, summed over the storm's arms, B4 against B4 + "
        "re-sync, on the development storms (five Phase 5 and six held-out storms) and the "
        "two spread runs (2 000 and 5 000 km) (seed 1; RESYNC_COMPARISON.md, DL-124). The number "
        "at each bar is its total; the upper bar of each pair is B4. The horizontal "
        "axis is broken where the slanted strokes are; both parts have the same scale. "
        "Solid: tasks whose owner views were split. These storms were used to develop the "
        "re-sync; on the two test storms nothing changed. Not shown: in the 2 000 km spread run "
        "the re-sync raised duplicates from 15 to 111.",
        (F7_SRC,),
        draw_f7,
    ),
    FigureSpec(
        "f8_basilisk.png",
        "F8. AstraMesh against Basilisk",
        f"{SIM}: daily differences between AstraMesh and Basilisk propagations of the same "
        "cases over 8 days (BASILISK_COMPARISON.md, DL-118), on one logarithmic scale. (a) "
        "Position difference |Δr| for K1 - K3; dashed, drag's own effect under K3 for scale. (b) "
        "Difference |Δs| in the along-track spacing for K4; dashed, the spacing change it is "
        "compared with. Day 0 is left out: both programs start from the same state.",
        (F8_SRC,),
        draw_f8,
    ),
    FigureSpec(
        "f9_forecast_skill.png",
        "F9. Proton forecast skill against horizon",
        "Forecasts (P-B, P-C) and persistence (P-A) scored against measured GOES flux on the "
        "held-out storm week, 8 - 15 May 2024: (a) pinball loss of the median (lower is better) "
        "and (b) row-wise probability of detection at 100 pfu, with 95 % day-bootstrap intervals "
        "(STORM_FORECAST.md, DL-073). The three models are drawn side by side at each horizon. "
        "One storm week; intervals are coarse.",
        (F9_SRC,),
        draw_f9,
    ),
    FigureSpec(
        "f10_fault_retention.png",
        "F10. Fault scenarios: science kept by planner",
        f"{SIM}: retention, the utility under each synthetic fault divided by the same planner's "
        "utility without it (mean and 95 % t-interval over 10 seeds; no bar where all ten runs "
        "are equal), for all nine scenarios of the recorded comparison (FAULT_COMPARISON.md, "
        "DL-058). Means below 0.985 are printed. No run can keep more than 1.00 (vertical line). "
        "The intervals are symmetric about the mean and are drawn as recorded, so three of them "
        "cross that line. Reacting to a fault does not always "
        "help. In S03 no planner notices the bad payload: B4 keeps as little as the static "
        "schedule, and B3 + timeout has a higher mean only because it gives all tasks to one "
        "spacecraft, which was the faulty one in one seed of ten. In S04 and S05 nothing is lost "
        "to begin with, and the reacting planners add 6 to 33 duplicate observations a run, which "
        "utility does not charge. Recorded at commit 311477a. The later changes to protection "
        "and to B4 (DL-095, DL-158) do not change the values shown, only B4's duplicates in "
        "S07 - S10. B1, B2 and B3 without a timeout are on the results page.",
        (F10_SRC,),
        draw_f10,
    ),
    FigureSpec(
        "f12_past_storms.png",
        "F12. Twenty years of storms: protection only around the dangerous passes",
        f"{SIM}: retention of B3 + timeout on each of 47 storms of 1997 - 2017 with the baseline "
        "protection and with protection only around the dangerous passes, joined by a line, "
        "against the peak of the measured GOES ≥ 10 MeV proton flux (PAST_STORMS.md, DL-176). "
        "One seed. No spacecraft has more unprotected hazard with the option, within the model "
        "of where protons reach. The retention axis does not start at 0.",
        (F12_SRC,),
        draw_f12,
    ),
    FigureSpec(
        "f13_polar_check.png",
        "F13. The edge of the storm danger zone, measured by polar satellites",
        "Measured: the invariant latitude at which NOAA POES and MetOp satellites saw the rate of "
        "protons above 16 MeV fall to half its polar value, for 15 888 crossings in 44 storms of "
        "1998 - 2014 (points), with the median and the 5 - 95 % range in seven ranges of SYM-H, "
        "against the edge that the access model uses and the line 5° below it, under which "
        "per-pass protection lets a payload work (POLAR_CHECK.md, DL-181). The upper tail was not "
        "analysed.",
        (F13_SRC,),
        draw_f13,
    ),
)


#: drawn by make_b4_repair.py from its own trace; listed here so that one page has every figure
F11_TITLE = "F11. B4 on the May 2024 storm, with and without its experimental repair"
F11_CAPTION = (
    "(a) Measured GOES ≥ 10 MeV proton flux, 8 - 15 May 2024. (b, c) Simulated, with "
    "one tolerance of 100 pfu for all four spacecraft (P-B, seed 1): the mode of each"
    " spacecraft, the same in both runs, and the priority points of the tasks "
    "completed so far. At the dashed line all four enter protection in the same step "
    "and B4 loses every remaining task (DL-155). With the provisional hand-on the "
    "tasks return to the spacecraft they came from. The repair is an experiment that "
    "failed one of its nine expectations: in two other storm runs at 20 km it repeats"
    " work that B4 does not (B4_PROVISIONAL.md, DL-164). This storm had been seen "
    "before."
)


def readme(figures: tuple[FigureSpec, ...]) -> str:
    out = [
        "# Report figures",
        "",
        "Drawn by `scripts/figures/make_figures.py` from committed files only "
        "(`docs/results/` and the pinned `configs/data/` series); the script computes no new "
        "result. The PNGs are not byte-reproducible, so they are not hashed. Regenerate with:",
        "",
        "    uv run python scripts/figures/make_figures.py",
        "",
        "The style is set in `scripts/figures/paper_style.py`. `--pdf <folder>` also writes "
        "vector PDFs, which are not committed. A planner has the same colour and symbol in every "
        "figure.",
        "",
        "**Two sets.** This folder holds every figure as first recorded; the dated results and "
        "gate pages use it. [`rerun_current/`](rerun_current/README.md) holds F2 - F7 drawn from "
        "the rerun at the current code (DL-159); the project README and the report use those. "
        "F1 and F8 - F13 have one version: the rerun replaced none of their data.",
        "",
        "Simulated: the formation, utility, hazard and protection. Measured: GOES proton flux and "
        "OMNI SYM-H. No figure shows a real mission.",
        "",
        "Data credits (GOES-18 SGPS: NOAA NCEI and GOES-R SEISS; OMNI: NASA/GSFC SPDF "
        "OMNIWeb, with the data citation) are in the project "
        "[README](../../README.md#external-data).",
        "",
    ]
    for f in figures:
        out += [
            f"## {f.title}",
            "",
            f"![{f.title}]({f.name})",
            "",
            f.caption,
            "",
            "Sources: " + ", ".join(f"`{s}`" for s in f.sources),
            "",
        ]
    out += [
        f"## {F11_TITLE}",
        "",
        f"![{F11_TITLE}](f11_b4_repair.png)",
        "",
        F11_CAPTION,
        "",
        "Drawn by `scripts/figures/make_b4_repair.py`. Source: `docs/results/b4_repair_trace.json`",
        "",
        "## Diagrams",
        "",
        "[`d1_agent.png`](d1_agent.png) and [`d2_protection_modes.png`](d2_protection_modes.png), "
        "used in the project README, are drawn by `scripts/figures/make_diagrams.py`. They show "
        "how the code works and hold no results.",
        "",
    ]
    return "\n".join(out)


def make(out: Path, root: Path = ROOT, pdf: Path | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for spec in FIGURES:
        fig = spec.draw(root)
        check(spec, fig)
        ps.save(fig, out / spec.name, pdf)
        written.append(out / spec.name)
    (out / "README.md").write_text(readme(FIGURES))
    written.append(out / "README.md")
    return written


# -- F2 - F7 from the rerun (DL-159) --------------------------------------------------------------
#: source -> the run table it summarises; the JSON of F6 is written only from complete runs
CURRENT: dict[str, str | None] = {
    F2_SRC: "heldout_runs.csv",
    F3_DEV: "ablation_runs.csv",
    F4_SRC: "protection_tuning.csv",
    F5_SRC: "spread_runs.csv",
    F6_SRC: None,
    F7_SRC: "resync_runs.csv",
}
#: what the recorded captions say that the current data do not show, or need added
CURRENT_CAPTIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "f3_ablations.png": ((
        "a gain that adds unprotected hazard is not better.",
        "a gain that adds unprotected hazard is not better. In (a) the B3 + timeout intervals of "
        "A1 and A2 lie just above zero, and the B4 interval of A4 ends at zero; Findings 4 and 5 "
        "of RERUN_CURRENT.md say how fragile that is.",
    ),),
    "f4_protection_tuning.png": ((
        "The arms with a release margin share one hazard value per margin, and some points "
        "coincide.",
        "At H = 1 200 s and D = 600 s no arm adds hazard, whatever its margin. "
        "Of the other arms, those with a "
        "ratio margin all add 70 s and those with a quantile margin none, and some points "
        "coincide.",
    ),),
}  # fmt: skip


def current_caption(spec: FigureSpec) -> str:
    text = spec.caption
    for old, new in CURRENT_CAPTIONS.get(spec.name, ()):
        if text.count(old) != 1:
            raise ValueError(f"{spec.name}: the caption no longer says {old!r}")
        text = text.replace(old, new)
    return text


def current_sources(root: Path) -> dict[str, str | None]:
    """Source -> its file in the recorded rerun; None while runs behind it are out of date.
    ``current_results.rows`` refuses a rerun that is a preview, from a dirty tree, or of other
    recorded files."""
    sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
    import current_results as cr

    results = root / "docs" / "results"
    if not (results / cr.FOLDER / cr.META).is_file():
        raise SystemExit(f"no recorded rerun in {results / cr.FOLDER}")
    out: dict[str, str | None] = {}
    for rel, runs in CURRENT.items():
        cr.rows(runs or "resync_runs.csv", results)  # checks the rerun in every case
        withdrawn = runs is not None and len(cr.rows(runs, results)) < len(cr.read(results / runs))
        new = results / cr.FOLDER / Path(rel).name
        out[rel] = None if withdrawn or not new.is_file() else new.relative_to(root).as_posix()
    return out


def outside_axes(fig: Figure) -> bool:
    """True if a drawn point or interval lies outside the axes, whose limits may have been set for
    the recorded values. Bars are not checked: a broken axis cuts them on purpose."""
    for ax in fig.axes:
        (x0, x1), (y0, y1) = sorted(ax.get_xlim()), sorted(ax.get_ylim())
        points = [(np.asarray(x, float), np.asarray(y, float))
                  for x, y in (line.get_data(orig=False) for line in ax.get_lines()
                               if line.get_transform() == ax.transData)]  # fmt: skip
        points += [(seg[:, 0], seg[:, 1]) for c in ax.collections if isinstance(c, LineCollection)
                   for seg in c.get_segments() if len(seg)]  # fmt: skip
        if any(np.any((x < x0) | (x > x1) | (y < y0) | (y > y1)) for x, y in points):
            return True
    return False


def check(spec: FigureSpec, fig: Figure) -> None:
    """Say what a reader of this figure would stumble over."""
    if outside_axes(fig):
        print(f"CHECK {spec.name}: a point or interval lies outside the axes")
    for text in ps.problems(fig):
        print(f"CHECK {spec.name}: {text}")


def make_current(out: Path, root: Path = ROOT, pdf: Path | None = None) -> list[Path]:
    """F2 - F7 with the draw functions above, reading the rerun files under the recorded names."""
    sources = current_sources(root)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    text = ["# Report figures F2 - F7 at the current code (DL-159)", "",
            "Drawn by `scripts/figures/make_figures.py --current` from the rerun in "
            "`docs/results/rerun_current/`, described in "
            "[`RERUN_CURRENT.md`](../../results/RERUN_CURRENT.md). They show the current values "
            "that the project README and the report quote. The same figures as first recorded are "
            "in the [folder above](../README.md), which also holds F1 and F8 - F13.", "",
            "Regenerate with `uv run python scripts/figures/make_figures.py --current`. The rerun "
            "replaced only runs that the changed code affects; the other points are the recorded "
            "ones. The captions were checked against these data.", ""]  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        for rel, new in sources.items():
            if new is not None:
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / new, Path(tmp) / rel)
        for spec in FIGURES:
            if not set(spec.sources) <= set(sources):
                continue
            if any(sources[s] is None for s in spec.sources):
                print(f"skipped {spec.name}: runs behind it are not rerun yet")
                text += [f"## {spec.title}", "", "Not drawn: runs behind it are not rerun yet.", ""]
                continue
            fig = spec.draw(Path(tmp))
            check(spec, fig)
            ps.save(fig, out / spec.name, pdf)
            written.append(out / spec.name)
            used = "Sources: " + ", ".join(f"`{sources[s]}`" for s in spec.sources)
            text += [f"## {spec.title}", "", f"![{spec.title}]({spec.name})", "",
                     current_caption(spec), "", used, ""]  # fmt: skip
    (out / "README.md").write_text("\n".join(text))
    return [*written, out / "README.md"]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, help="default docs/figures, or its folder rerun_current")
    ap.add_argument("--current", action="store_true", help="F2 - F7 from the recorded rerun")
    ap.add_argument("--pdf", type=Path, metavar="FOLDER",
                    help="also write vector PDFs with embedded fonts there")  # fmt: skip
    args = ap.parse_args(argv)
    figures = ROOT / "docs" / "figures"
    if args.current:
        out = args.out or figures / "rerun_current"
        if out.resolve() == figures:
            raise SystemExit("--current does not replace the recorded figures")
        paths = make_current(out, pdf=args.pdf)
    else:
        paths = make(args.out or figures, pdf=args.pdf)
    for p in paths:
        print(p)


if __name__ == "__main__":
    main()
