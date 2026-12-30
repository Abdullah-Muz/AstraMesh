"""The marks of DL-246 once more, from the published tables alone.

It imports nothing from ``recent_gain`` or ``switch_repair``, and uses only the standard library.

    python scripts/experiments/dl246_recount.py
"""

from __future__ import annotations

import csv
import json
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
T975 = {13: 2.160369, 48: 2.010635}  # Student's t for 14 and 49 storms
RECENT = {
    "20230716", "20230727", "20240127", "20240208", "20240321", "20240508", "20240606",
    "20241007", "20241025", "20241119", "20250330", "20250530", "20251109", "20260117",
}  # fmt: skip


def table(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(newline="") as f:
        return list(csv.DictReader(f))


def gains(name: str) -> dict[tuple[int, int], tuple[float, float, float, int]]:
    """By limits and restart time [min]: mean gain, its interval, and how many spacecraft have more
    unprotected time per pass."""
    rows = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r
            for r in table(name)}  # fmt: skip
    out = {}
    for case in ((1, 0), (1, 15), (5, 0), (5, 15)):
        diff, more = [], 0
        for storm in sorted({k[0] for k in rows}):
            old, new = rows[storm, *case, "baseline"], rows[storm, *case, "per_pass"]
            diff.append((int(new["best"]) - int(old["best"])) / int(old["quiet_best"]))
            a, b = (json.loads(r["unprotected_hazard_s"]) for r in (old, new))
            more += sum(b[k] > a[k] for k in a)
        half = T975[len(diff) - 1] * stdev(diff) / sqrt(len(diff))
        out[case] = (fmean(diff), fmean(diff) - half, fmean(diff) + half, more)
    return out


def part_a() -> dict[str, bool]:
    new, old = gains("recent_gain.csv"), gains("restart_times.csv")
    for case, (mean, lo, hi, more) in new.items():
        print(f"limits / {case[0]}, {case[1]:2} min: {mean:+.4f} [{lo:+.4f}, {hi:+.4f}], "
              f"more unprotected {more}; older storms {old[case][0]:+.4f}")  # fmt: skip
    rows = table("recent_gain.csv")
    best = {(r["storm"], r["divisor"], r["warmup_s"], r["arm"]): r for r in rows}
    gap, steps, n = 0.0, 0, 0
    for r in table("recent_gain_full.csv"):
        if r["arm"] != "quiet":
            b = best[r["storm"], r["divisor"], r["warmup_s"], r["arm"]]
            gap = max(gap, (int(b["best"]) - int(r["utility_dup_charged"])) / int(b["quiet_best"]))
            steps += int(r["payload_steps_in_protected_modes"])
            n += 1
    print(f"{n} simulations: at most {gap:.4f} below the best, {steps} steps in a protected mode")
    low = (new[5, 0], new[5, 15])
    return {
        "G": all(lo > 0 and mean >= 0.02 and not more for mean, lo, _, more in low),
        "Z": all(new[c][0] >= old[c][0] / 2 for c in ((5, 0), (5, 15))),
        "W": new[1, 15][1] > 0 and not new[1, 15][3],
        "C": gap <= 0.02 and not steps,
    }


def part_b() -> dict[str, bool]:
    kept = {(r["storm"], r["warmup_s"], r["measure"], r["case"], r["budget_per_day"]):
            int(r["kept"]) for r in table("switch_repair_test.csv")}  # fmt: skip
    every = sorted({k[0] for k in kept})
    marks = dict.fromkeys("LPHT", True)
    for m, half, full, old in (("science", "2", "4", "due_best"), ("team", "4", "8", "turns_keep")):
        for w in ("0", "900"):

            def share(case: str, b: str, storms: list[str], m: str = m, w: str = w) -> float:
                top = part = 0.0
                for s in storms:
                    quiet, base = kept[s, w, m, "quiet", ""], kept[s, w, m, "baseline", ""]
                    top += (kept[s, w, m, "hindsight", b] - base) / quiet
                    part += (kept[s, w, m, case, b] - base) / quiet
                return part / top

            new = f"{old}, ends"
            sets = (every, sorted(RECENT))
            halves = [share(new, half, s) for s in sets]
            turns = [share("fixed turns", full, s) for s in sets]
            whole = share(new, full, every)
            quiets = {s: kept[s, w, m, "quiet", ""] for s in every}
            step = fmean((kept[s, w, m, new, half] - kept[s, w, m, old, half]) / quiets[s]
                         for s in every)  # fmt: skip
            worst = max((kept[s, w, m, "hindsight", full] - kept[s, w, m, new, full]) / quiets[s]
                        for s in every)  # fmt: skip
            below = sum(kept[s, w, m, new, b] < kept[s, w, m, "baseline", ""]
                        for s in every for b in (half, full))  # fmt: skip
            print(f"{m} {int(w) // 60:2} min: half {halves[0]:.4f}, recent {halves[1]:.4f} "
                  f"(DL-235 {share(old, half, every):.4f}, {share(old, half, sets[1]):.4f}), "
                  f"change {step:+.5f}; full {whole:.4f}, worst {worst:.4f}; fixed turns "
                  f"{turns[0]:.4f}, recent {turns[1]:.4f}; below the baseline {below}")  # fmt: skip
            marks["L"] &= min(halves) >= 0.9
            marks["P"] &= step >= 0
            marks["H"] &= whole >= 0.95 and worst <= 0.01
            marks["T"] &= min(turns) >= 0.95
    return marks


if __name__ == "__main__":
    print("part A:", part_a())
    print("part B:", part_b())
