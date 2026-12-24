"""Draw the May 2024 loss of B4 beside its optional repair (DL-155, DL-162), from a trace.

One still figure with three panels on one time axis:

* the measured proton flux and the tolerance of the spacecraft;
* one strip per spacecraft with its mode. The option leaves protection unchanged, so the strips
  hold for both runs; the script stops if the two runs differ;
* the science completed so far, for B4 and for B4 with ``agents.provisional_hand_on``.

A dashed line marks the first step in which all spacecraft leave the tasking modes together.
There B4 hands every remaining task to a spacecraft that is protected as well, and drops it.

It is a still and not an animation because the point is one moment and the flat line after it,
which can be seen at once; an animation would only reveal the same curves from left to right.

**Input.** One JSON file. ``b4_provisional.py`` does not write it: its tables have the tasks each
run completed, but neither when nor the mode transitions. An export would run its two jobs
``may2024/may2024/P-B/b4/1`` and ``.../b4_provisional/1`` again, as ``demo_trace.py`` does for
the video, and check both against ``b4_provisional_runs.csv``. No such export exists yet. Keys:

* ``git_commit``, ``git_dirty``, ``epoch_utc``, ``duration_s``, ``spacecraft``,
  ``tolerance_pfu`` (one value for all spacecraft);
* ``flux``: ``t_s`` and ``pfu`` (null where missing), the measured records;
* ``runs``: ``b4`` and ``b4_provisional``, each with ``utility``, ``transitions`` (as in the run
  summary: per spacecraft, ``t_s``, ``from``, ``to``, ``reason``) and ``completed`` (``t_s``, the
  end of the observation, and ``priority``);
* ``synthetic``: true for test data, which is stamped on the figure.

All ``t_s`` are seconds after ``epoch_utc``. A synthetic trace, or one from an uncommitted tree,
is not drawn into ``docs/``.

    uv run python scripts/figures/make_b4_repair.py --trace <dir>/trace.json --out <dir>/b4.png
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

import matplotlib.dates as mdates
import numpy as np
import paper_style as ps
from matplotlib.figure import Figure
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]
TASKING = ("NOMINAL", "STORM_WATCH")
RUNS = {"b4_provisional": ps.PLANNERS["b4_provisional"], "b4": ps.PLANNERS["rule_b4"]}


def check(trace: dict[str, Any]) -> None:
    """The two runs must belong together, and each must add up to its recorded utility."""
    if set(trace["runs"]) != set(RUNS):
        raise ValueError(f"need exactly the runs {sorted(RUNS)}, got {sorted(trace['runs'])}")
    if trace["runs"]["b4"]["transitions"] != trace["runs"]["b4_provisional"]["transitions"]:
        raise ValueError("the modes of the two runs differ: one set of strips cannot show both")
    for name, run in trace["runs"].items():
        total = sum(c["priority"] for c in run["completed"])
        if total != run["utility"]:
            raise ValueError(f"{name}: completed tasks add up to {total}, not {run['utility']}")


def joint_exit_s(transitions: dict[str, list[dict[str, Any]]]) -> float:
    """First time at which every spacecraft leaves the tasking modes in the same step."""
    exits = [{x["t_s"] for x in tr if x["from"] in TASKING and x["to"] not in TASKING}
             for tr in transitions.values()]  # fmt: skip
    together = set.intersection(*exits)
    if not together:
        raise ValueError("the spacecraft never leave the tasking modes in the same step")
    return float(min(together))


def mode_spans(transitions: list[dict[str, Any]], end_s: float) -> list[tuple[float, float, str]]:
    """(start, end, mode) over the run; a spacecraft starts in NOMINAL."""
    starts = [0.0, *[float(x["t_s"]) for x in transitions]]
    modes = ["NOMINAL", *[str(x["to"]) for x in transitions]]
    return [(a, b, m) for a, b, m in zip(starts, [*starts[1:], end_s], modes, strict=True) if b > a]


@ps.styled()
def draw(trace: dict[str, Any]) -> Figure:
    check(trace)
    epoch = dt.datetime.fromisoformat(trace["epoch_utc"])
    end_s = float(trace["duration_s"])
    test = bool(trace.get("synthetic"))
    measured, simulated = ("synthetic",) * 2 if test else ("measured", "simulated")

    def when(t_s: float) -> float:
        return float(mdates.date2num(epoch + dt.timedelta(seconds=t_s)))

    transitions = trace["runs"]["b4"]["transitions"]
    exit_s = joint_exit_s(transitions)
    fig, (a_flux, a_mode, a_done) = ps.new(5.4, nrows=3, sharex=True, height_ratios=(1.2, 1.0, 2.0))

    flux = np.array([np.nan if x is None else x for x in trace["flux"]["pfu"]], dtype=float)
    a_flux.semilogy([when(t) for t in trace["flux"]["t_s"]], flux, color=ps.BLACK, lw=0.7)
    tol = trace["tolerance_pfu"]
    a_flux.axhline(tol, color=ps.GREY, ls=(0, (4, 3)), lw=0.6)
    a_flux.annotate(f"Tolerance,\n{tol:g} pfu", (1.0, tol), xycoords=("axes fraction", "data"),
                    xytext=(5, 0), textcoords="offset points", va="center",
                    linespacing=1.0)  # fmt: skip
    a_flux.set_ylabel("Flux (pfu)")
    a_flux.set_title(f"(a) GOES ≥ 10 MeV proton flux, {measured}")

    seen: set[str] = set()
    for j, sc in enumerate(trace["spacecraft"]):
        for a, b, mode in mode_spans(transitions[sc], end_s):
            a_mode.broken_barh([(when(a), when(b) - when(a))], (j - 0.36, 0.72),
                               fc=ps.MODES[mode], hatch=ps.MODE_HATCH.get(mode),
                               ec=ps.BLACK, lw=0.3)  # fmt: skip
            seen.add(mode)
    ps.categories(a_mode.yaxis, range(len(trace["spacecraft"])), trace["spacecraft"])
    a_mode.set_ylim(len(trace["spacecraft"]) - 0.4, -0.6)
    a_mode.set_title(f"(b) Mode of each spacecraft, {simulated}; the same in both runs")

    ends = []
    for name, series in RUNS.items():
        run = trace["runs"][name]
        done = sorted((float(c["t_s"]), int(c["priority"])) for c in run["completed"])
        x = [0.0, *[t for t, _ in done], end_s]
        y = [0, *np.cumsum([p for _, p in done]).tolist(), run["utility"]]
        after = sum(t > exit_s for t, _ in done)
        ends.append((float(run["utility"]), f"{series.label.replace('l h', 'l\nh')}:\n"
                     f"{run['utility']} points,\n{after} task{'' if after == 1 else 's'} "
                     "completed\nafter the line", series.colour))  # fmt: skip
        a_done.step([when(t) for t in x], y, where="post", color=series.colour,
                    ls=series.line, lw=1.4)  # fmt: skip
    a_done.set_ylim(bottom=0)
    a_done.set_ylabel("Priority points")
    a_done.set_title(f"(c) Science completed so far, {simulated}")
    a_done.annotate("All spacecraft leave the\ntasking modes in one step", (when(exit_s), 0.06),
                    xycoords=("data", "axes fraction"), xytext=(6, 0),
                    textcoords="offset points", linespacing=1.0)  # fmt: skip
    for ax in (a_flux, a_mode, a_done):
        ax.axvline(when(exit_s), color=ps.BLACK, ls=(0, (4, 3)), lw=0.8)
        ax.set_xlim(when(0.0), when(end_s))
    a_done.xaxis.set_major_locator(mdates.DayLocator())  # type: ignore[no-untyped-call]
    a_done.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))  # type: ignore[no-untyped-call]
    a_done.set_xlabel(f"UTC ({epoch:%Y})")
    ps.legend_above(fig, [Patch(fc=c, ec=ps.BLACK, lw=0.3, hatch=ps.MODE_HATCH.get(m),
                                label=m.replace("_", " ").capitalize())
                          for m, c in ps.MODES.items() if m in seen], ncols=5)  # fmt: skip
    ps.end_labels(a_done, ends)
    if test:
        fig.text(0.5, 0.5, "SYNTHETIC TEST DATA", fontsize=34, color="0.5", alpha=0.35,
                 rotation=30, ha="center", va="center")  # fmt: skip
    return fig


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="the PNG")
    ap.add_argument("--pdf", type=Path, metavar="FOLDER",
                    help="also write a vector PDF with embedded fonts there")  # fmt: skip
    args = ap.parse_args(argv)
    trace = json.loads(args.trace.read_text(encoding="utf-8"))
    in_docs = ROOT / "docs" in args.out.resolve().parents
    if in_docs and (trace.get("synthetic") or trace["git_dirty"]):
        raise SystemExit("docs/ takes only figures of a recorded run from a clean commit")
    fig = draw(trace)
    for text in ps.problems(fig):
        if "SYNTHETIC" not in text:  # the stamp is meant to lie over everything
            print(f"CHECK {args.out.name}: {text}")
    ps.save(fig, args.out, args.pdf)
    print(args.out)


if __name__ == "__main__":
    main()
