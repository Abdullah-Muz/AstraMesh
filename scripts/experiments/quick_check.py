"""Repeat six recorded runs and compare them with the published numbers. About two minutes.

Run:  uv run --locked --no-default-groups python scripts/experiments/quick_check.py

Repeats the simulated day without a fault (S00) and with one spacecraft lost for good (S01) under
the static schedule (B0), rule-based reassignment (B4) and consensus bidding with a health timeout
(B3 + timeout), all with seed 1. Every column of ``docs/results/fault_comparison.csv`` except the
wall time must be equal: science points, repeated observations, messages, bytes, and the hashes of
the task list and of the configuration.

It needs no downloaded data, one process and about 300 MB of memory. It checks that this computer
reproduces 6 of the 600 recorded runs. It does not check that the model is right, and one seed is
not the mean over ten that the report gives.

Exit status: 0 if every run is equal, 1 if any value differs.
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fault_comparison as fc  # noqa: E402

RECORDED = ROOT / "docs/results/fault_comparison.csv"
SCENARIOS = {"S00": "no fault", "S01": "one spacecraft lost"}
METHODS = {
    "static_b0": "static schedule (B0)",
    "rule_b4": "rule-based reassignment (B4)",
    "cbba_b3_timeout": "consensus + timeout (B3)",
}
SEED, HOURS = 1, 24.0
# Wall time depends on the computer. Retention is computed from the utilities compared here.
NOT_COMPARED = {"wall_s", "retention"}


def recorded() -> dict[tuple[str, str], dict[str, str]]:
    """The recorded rows of the repeated runs, by scenario and method."""
    with RECORDED.open(encoding="utf-8", newline="") as fh:
        return {
            (r["scenario"], r["method"]): r
            for r in csv.DictReader(fh)
            if r["scenario"] in SCENARIOS and r["method"] in METHODS and r["seed"] == str(SEED)
        }


def differences(got: dict[str, Any], want: dict[str, str]) -> list[str]:
    """Every compared column that is not equal. A column present on one side only differs."""
    keys = [k for k in (*want, *(k for k in got if k not in want)) if k not in NOT_COMPARED]
    values = [(k, str(got[k]) if k in got else None, want.get(k)) for k in keys]
    return [f"{k}: {g} here, {w} recorded" for k, g, w in values if g != w]


def main() -> int:
    want = recorded()
    points: dict[tuple[str, str], int] = {}
    failed = 0
    start = time.perf_counter()
    for scenario, fault in SCENARIOS.items():
        for method, name in METHODS.items():
            got = fc.run_one((scenario, method, SEED, HOURS))
            points[scenario, method] = got["utility"]
            wrong = differences(got, want[scenario, method])
            failed += bool(wrong)
            verdict = "DIFFERENT" if wrong else "equal to the recorded run"
            print(f"{fault:20} {name:29} {got['utility']:3} points  {verdict}", flush=True)
            for line in wrong:
                print(f"    {line}", flush=True)
    print("\nScience kept with one spacecraft lost (seed 1):")
    for method, name in METHODS.items():
        print(f"    {name:29} {points['S01', method] / points['S00', method]:.3f}")
    n = len(points)
    print(f"\n{n - failed} of {n} runs equal, {time.perf_counter() - start:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
