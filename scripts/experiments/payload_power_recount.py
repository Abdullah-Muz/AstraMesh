"""All marks of DL-272 once more, from the tables alone and without shared code.

uv run python scripts/experiments/payload_power_recount.py
"""

from __future__ import annotations

import csv
from pathlib import Path
from statistics import mean, stdev

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
T975 = 2.0322445093  # Student, 34 degrees of freedom


def read(name: str) -> list[dict[str, str]]:
    with (RESULTS / f"{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def main() -> dict[str, bool]:
    rows, runs = read("payload_power_replay"), read("payload_power_full")
    test = sorted({r["storm"] for r in read("feed_watch_test")})
    assert len(test) == 35
    assert len({r["storm"] for r in rows}) == 43
    faults = sorted({(r["dead"], r["feed"]) for r in rows})
    assert len(faults) == 6
    mine = [r for r in rows if r["arm"] == "option"]
    assert len(mine) == 43 * 6
    off = ("power_differs", "ready_differs", "second_wait_in_danger")
    share, danger = {}, {}
    for r in rows:
        key = (r["dead"], r["feed"], r["arm"], r["storm"])
        share[key] = int(r["kept"]) / int(r["quiet"])
        danger[key] = int(r["danger_powered_s"])

    g = True
    for dead in ("best", "two"):
        gain = [share[dead, "gone", "option", s] - share[dead, "gone", "conventional", s]
                for s in test]  # fmt: skip
        low = mean(gain) - T975 * stdev(gain) / len(gain) ** 0.5
        g &= low > 0 and mean(gain) >= 0.02 and min(gain) >= -0.01
    d = all(danger[*x, "option", s] - danger[*x, "conventional", s] <= 60
            for x in faults for s in test)  # fmt: skip
    own = [share["none", "none", "unrepaired", s] for s in test]
    now = [share["none", "none", "option", s] for s in test]
    n = sum(now) / sum(own) >= 0.995 and max(
        a - b for a, b in zip(own, now, strict=True)) <= 0.02  # fmt: skip

    full = {(r["storm"], r["arm"], r["dead"], r["feed"]): r for r in runs}
    assert len(full) == 16
    w = c = True
    pairs = checked = 0
    for (storm, arm, *fault), r in full.items():
        own_run = full[storm, "option", fault[0], fault[1]]
        if arm == "wrapped":
            pairs += 1
            w &= r["observations_sha256"] == own_run["observations_sha256"]
        if arm == "option":
            checked += 1
            usual = full[storm, "conventional", fault[0], fault[1]]
            c &= r["observed_off_s"] == r["observed_in_danger_s"] == "0"
            c &= 0 <= int(r["possible"]) - int(r["utility"]) <= 0.02 * int(r["quiet"])
            c &= int(r["utility"]) > int(usual["possible"])
    assert (pairs, checked) == (4, 6)
    return {
        "A": all(r[x] == "0" for r in mine for x in off),
        "W": w,
        "G": g,
        "D": d,
        "N": n,
        "C": c,
    }


if __name__ == "__main__":
    print(main())
