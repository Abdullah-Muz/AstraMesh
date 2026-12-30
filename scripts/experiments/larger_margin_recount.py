"""The marks of DL-244 decided a second time from the recorded table (DL-245).

Standard library only, and nothing from ``larger_margin``. It reads ``larger_margin.csv`` (and, if
it is there, ``larger_margin_full.csv``) and prints every case of every mark.

    python scripts/experiments/larger_margin_recount.py --results docs/results
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

T_48 = 2.010635  # 97.5 % point of Student's t with 48 degrees of freedom
LEAST = 0.02


def table(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def marks(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    """One row per setting, limits, restart and measure."""
    cases: dict[tuple[str, str, str], dict[str, dict[str, str]]] = {}
    for r in rows:
        cases.setdefault((r["divisor"], r["warmup_s"], r["storm"]), {})[r["arm"]] = r
    storms = sorted({r["storm"] for r in rows})
    if len(storms) != 49:
        raise SystemExit(f"{len(storms)} storms instead of 49")
    out: list[dict[str, object]] = []
    for arm in ("m10", "m12", "m15"):
        for mark, divisor in (("F", "5"), ("N", "1")):
            for warmup in ("0", "900"):
                unsafe = 0
                for s in storms:
                    c = cases[divisor, warmup, s]
                    a = json.loads(c["baseline"]["unprotected_hazard_s"])
                    b = json.loads(c[arm]["unprotected_hazard_s"])
                    unsafe += sum(b[k] > a[k] for k in a)
                for what in ("targets", "monitor"):
                    diff = []
                    for s in storms:
                        c = cases[divisor, warmup, s]
                        more = int(c[arm][what]) - int(c["baseline"][what])
                        diff.append(more / int(c[arm]["quiet_" + what]))
                    mean = statistics.fmean(diff)
                    half = T_48 * statistics.stdev(diff) / math.sqrt(49)
                    met = mean - half > 0 and mean >= LEAST and not unsafe
                    out.append(
                        {
                            "setting": arm,
                            "mark": mark,
                            "restart_min": int(warmup) // 60,
                            "measure": what,
                            "gain": round(mean, 4),
                            "ci_lo": round(mean - half, 4),
                            "ci_hi": round(mean + half, 4),
                            "more_unprotected": unsafe,
                            "met": met,
                        }
                    )
    return out


def full(sims: list[dict[str, str]], rows: list[dict[str, str]]) -> dict[str, object]:
    by = {(r["storm"], r["warmup_s"]): r for r in rows if (r["arm"], r["divisor"]) == ("m10", "5")}
    short, wrong = [], 0
    for s in sims:
        r = by[s["storm"], s["warmup_s"]]
        short.append((int(r["targets"]) - int(s["utility_dup_charged"])) / int(r["quiet_targets"]))
        wrong += int(s["payload_steps_in_protected_modes"]) != 0
        for k in ("protected_s", "hazard_s", "unprotected_hazard_s"):
            wrong += json.loads(s[k]) != json.loads(r[k])
    return {"simulations": len(sims), "largest_shortfall": round(max(short), 4), "wrong": wrong,
            "met": len(sims) == 10 and max(short) <= LEAST and wrong == 0}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--results", type=Path, required=True)
    folder = ap.parse_args().results
    rows = table(folder / "larger_margin.csv")
    got = marks(rows)
    for g in got:
        print(*g.values())
    for arm in ("m10", "m12", "m15"):
        for mark in "FN":
            met = all(g["met"] for g in got if (g["setting"], g["mark"]) == (arm, mark))
            print(mark, arm, "met" if met else "failed")
    if (folder / "larger_margin_full.csv").exists():
        print("C", full(table(folder / "larger_margin_full.csv"), rows))


if __name__ == "__main__":
    main()
