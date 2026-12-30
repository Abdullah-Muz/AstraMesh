"""Count the marks of DL-251 again from its tables, without the code of the study.

Standard library only. ``--old`` gives the older storms from ``wider_zone.csv`` instead.

    python3 scripts/experiments/dl251_recount.py [--results docs/results] [--old]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

T95 = {13: 2.160369, 48: 2.010635}  # Student's t, two-sided 95 %, by degrees of freedom


def gain(path: Path, zone: str, warmup: str) -> tuple[float, float, float, int]:
    """Mean, interval and number of storms of per pass (zone) minus the baseline (map)."""
    kept: dict[tuple[str, str], float] = {}
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["warmup_s"] == warmup and (r["zone"], r["arm"]) in (
                ("map", "baseline"),
                (zone, "per_pass"),
            ):
                kept[r["storm"], r["arm"]] = int(r["best"]) / int(r["quiet_best"])
    storms = {s for s, _ in kept}
    d = [kept[s, "per_pass"] - kept[s, "baseline"] for s in storms]
    n = len(d)
    mean = math.fsum(d) / n
    half = T95[n - 1] * math.sqrt(math.fsum((x - mean) ** 2 for x in d) / (n - 1) / n)
    return mean, mean - half, mean + half, n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=Path("docs/results"))
    ap.add_argument("--old", action="store_true")
    args = ap.parse_args()
    past = Path("docs/results/wider_zone.csv")
    table = past if args.old else args.results / "recent_belt.csv"
    out: dict[str, object] = {}
    g = z = True
    for w in ("0", "900"):
        mean, lo, hi, n = gain(table, "alarm", w)
        out[w] = [round(mean, 4), round(lo, 4), round(hi, 4), n]
        g &= lo > 0 and mean >= 0.02
        z &= mean >= 0.5 * gain(past, "alarm", w)[0]
    out |= {"G": g, "Z": z}
    if not args.old and (full := args.results / "recent_belt_full.csv").exists():
        best, closed = {}, {}
        with table.open(newline="") as f:
            for r in csv.DictReader(f):
                if r["warmup_s"] == "0":
                    best[r["storm"], r["zone"], r["arm"]] = (int(r["best"]), int(r["quiet_best"]))
                    if r["zone"] == "map":
                        closed[r["storm"]] = float(r["closed_h"])
        with full.open(newline="") as f:
            runs = list(csv.DictReader(f))
        got = {(r["storm"], r["arm"]): int(r["utility"]) for r in runs}
        c = len(runs) == 8
        gaps = []
        for r in runs:
            top, quiet = best[r["storm"], r["zone"], r["arm"]]
            gaps.append((top - int(r["utility"])) / quiet)
            c &= 0 <= gaps[-1] <= 0.02 and abs(float(r["closed_h"]) - closed[r["storm"]]) < 0.002
            c &= float(r["observed_over_limit_s"]) == float(r["observed_in_alarm_zone_s"]) == 0
            c &= got[r["storm"], "per_pass"] > got[r["storm"], "baseline"]
        out |= {"largest_gap": round(max(gaps), 5), "C": c}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
