"""Marks G, K, N and D of DL-270 once more, from the table alone and without shared code.

uv run python scripts/experiments/payload_check_recount.py
"""

from __future__ import annotations

import csv
from pathlib import Path
from statistics import mean, stdev

TABLE = Path(__file__).resolve().parents[2] / "docs" / "results" / "payload_check_test.csv"
T975 = 2.0322445093  # Student, 34 degrees of freedom
CHECK = "5/2/24"


def main() -> dict[str, dict[str, bool]]:
    with TABLE.open(newline="") as f:
        rows = list(csv.DictReader(f))
    share, danger = {}, {}
    for r in rows:
        key = (r["death"], r["case"], r["quality"], r["storm"])
        share[key] = int(r["kept"]) / int(r["quiet"])
        danger[key] = int(r["danger_powered_s"])
    storms = sorted({r["storm"] for r in rows})
    deaths = sorted({r["death"] for r in rows} - {"none"})
    assert len(storms) == 35
    assert len(deaths) == 6
    out = {}
    for q in ("good", "poor"):
        g = k = d = True
        for death in [*deaths, "none"]:
            mine = [share[death, CHECK, q, s] for s in storms]
            usual = [share[death, "baseline", "", s] for s in storms]
            bound = [share[death, "known", "", s] for s in storms]
            gain = [a - b for a, b in zip(mine, usual, strict=True)]
            low = mean(gain) - T975 * stdev(gain) / len(gain) ** 0.5
            if death != "none":
                g &= low > 0 and mean(gain) >= 0.02 and min(gain) >= -0.01
                k &= mean(bound) - mean(mine) <= 0.01
            on = [danger[death, CHECK, q, s] for s in storms]
            d &= all(a - danger[death, "baseline", "", s] <= 60
                     for a, s in zip(on, storms, strict=True))  # fmt: skip
            d &= mean(on) - mean(danger[death, "together", "", s] for s in storms) <= 60
        own = [share["none", "together", "", s] for s in storms]
        now = [share["none", CHECK, q, s] for s in storms]
        n = sum(now) / sum(own) >= 0.995 and max(
            a - b for a, b in zip(own, now, strict=True)) <= 0.02  # fmt: skip
        out[q] = {"G": g, "K": k, "N": n, "D": d}
    return out


if __name__ == "__main__":
    for quality, marks in main().items():
        print(quality, marks)
