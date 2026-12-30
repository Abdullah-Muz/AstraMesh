"""A closer look at DL-244 after its marks were known (DL-245). Nothing here changes a mark.

* ``larger_margin_storms.csv``: what every setting keeps in every storm, beside the storm's size.
* ``larger_margin_step.csv``: the guard of ``ion_access`` (DL-243) reaches one sample of its track
  further than the simulator's. Both are applied here to the same circular orbit and to iron that
  just gets through a wall, and the margins that keep it out are looked for again.
* printed and in the meta file: margin against guard, storm by storm; which storms lose most.

    uv run python scripts/experiments/larger_margin_after.py --results docs/results --out docs/results
"""  # noqa: E501

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ion_access as ia
import larger_margin as lm
import past_storms_comparison as ps

STEP_S = 10


def by_storm(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    facts = {**ps.storms(), **ps.storms(ps.ADDED)}
    out = []
    for s in sorted({r["storm"] for r in rows}):
        for d in lm.DIVISORS:
            for w in lm.MARKED_MIN:
                base = at[s, d, w, "baseline"]
                row: dict[str, Any] = {
                    "storm": s, "divisor": d, "restart_min": w, "peak_pfu": facts[s]["peak_pfu"],
                    "sym_h_min_nt": facts[s]["sym_h_min_nt"], "off_baseline_h": round(
                        sum(json.loads(base["protected_s"]).values()) / 4 / 3600, 2)}  # fmt: skip
                for m in lm.MARKED_MEASURES:
                    for a in ("baseline", "today", *lm.SETTINGS):
                        r = at[s, d, w, a]
                        row[f"{m}_{a}"] = round(int(r[m]) / int(r[f"quiet_{m}"]), 4)
                out.append(row)
    return out


def compare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Means over the storms: margin minus guard for the same end, and the storms that lose most
    against today's rule."""
    out: dict[str, Any] = {}
    for d in lm.DIVISORS:
        for w in lm.MARKED_MIN:
            mine = [r for r in rows if (r["divisor"], r["restart_min"]) == (d, w)]
            case: dict[str, Any] = {}
            for m in lm.MARKED_MEASURES:
                case[m] = {
                    f"{a} - {b}": ps.interval([r[f"{m}_{a}"] - r[f"{m}_{b}"] for r in mine])
                    for a, b in (("m10", "g230"), ("m12", "g260"), ("m24", "g460"))
                }
            for a in lm.MARKED:
                lost = np.array([r["monitor_today"] - r[f"monitor_{a}"] for r in mine])
                order = np.argsort(-lost, kind="stable")[:5]
                case[f"{a} loses most"] = {mine[i]["storm"]: round(float(lost[i]), 4)
                                           for i in order}  # fmt: skip
                case[f"{a} correlation of loss"] = {
                    k: round(float(np.corrcoef(lost, [abs(r[k]) for r in mine])[0, 1]), 2)
                    for k in ("off_baseline_h", "sym_h_min_nt")}  # fmt: skip
                case[f"{a} below baseline"] = {
                    m: [r["storm"] for r in mine if r[f"{m}_{a}"] < r[f"{m}_baseline"]]
                    for m in lm.MARKED_MEASURES}  # fmt: skip
            out[f"limits / {d}, {w} min"] = case
    return out


def guard_step() -> list[dict[str, Any]]:
    lam = ia.track()
    grid = np.arange(0.0, 90.01, 0.1)
    reached = np.array([(lam >= g).mean() for g in grid])
    rows = []
    for depth in (2.0, 5.0, 10.0, 20.0):
        least = ia.through("Fe", depth)
        e = np.geomspace(least, 100 * least, 2000)
        for q in (13.7, 20.7):
            edge = float(ia.quiet_edge_deg(ia.rigidity_gv("Fe", least, q)))
            at = ia.quiet_edge_deg(ia.rigidity_gv("Fe", e, q))
            for name, k in (("DL-243", 13), ("simulator", 12)):
                top = np.lib.stride_tricks.sliding_window_view(lam, 2 * k + 1).max(axis=1)

                def look(margin: float, top: Any = top, k: int = k) -> tuple[Any, float]:
                    on = np.zeros(len(lam), dtype=bool)
                    on[k:-k] = top < ia.QUIET_EDGE_DEG - margin
                    return np.array([(on & (lam >= g)).mean() for g in grid]), float(lam[on].max())

                def part(leaks: Any, gamma: float, at: Any = at, e: Any = e) -> float:
                    w = e ** (1.0 - gamma)
                    return float((w * np.interp(at, grid, leaks)).sum()
                                 / (w * np.interp(at, grid, reached)).sum())  # fmt: skip

                leaks, top_deg = look(ia.MARGIN_DEG)
                row: dict[str, Any] = {
                    "depth_mm": depth, "charge": q, "guard_as_in": name,
                    "samples_each_side": k, "highest_open_deg_today": round(top_deg, 1),
                    "open_share_just_through": float(
                        f"{np.interp(edge, grid, leaks) / np.interp(edge, grid, reached):.3g}"),
                    "open_share_spectrum_3": float(f"{part(leaks, 3.0):.3g}"),
                    "open_share_spectrum_5": float(f"{part(leaks, 5.0):.3g}")}  # fmt: skip
                if depth == 10.0:
                    seen = {m / 2: look(m / 2) for m in range(10, 61)}
                    row["margin_for_none"] = next(m for m, x in seen.items() if x[1] <= edge)
                    for g in (5, 3):
                        row[f"margin_for_1_percent_{g}"] = next(
                            m for m, x in seen.items() if part(x[0], float(g)) <= 0.01
                        )
                rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    steps = guard_step()
    keys = list(dict.fromkeys(k for r in steps for k in r))
    steps = [{k: r.get(k, "") for k in keys} for r in steps]
    with (args.results / "larger_margin.csv").open(newline="") as f:
        storms = by_storm(list(csv.DictReader(f)))
    ps._write(args.out / "larger_margin_step.csv", steps)
    ps._write(args.out / "larger_margin_storms.csv", storms)
    meta = {"experiment": "A closer look at the larger margins, after the marks (DL-245)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], **compare(storms)}  # fmt: skip
    (args.out / "larger_margin_after_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
