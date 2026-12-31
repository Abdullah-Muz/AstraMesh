"""DL-264 again from the test table, without the study's code.

uv run python scripts/experiments/feed_watch_recount.py
"""

import csv
import math
from pathlib import Path

TABLE = Path(__file__).resolve().parents[2] / "docs" / "results" / "feed_watch_test.csv"
ARMS = ("baseline", "per_pass", "together")
T_34 = 2.0322  # 97.5 % point of Student's t with 34 degrees of freedom


def main() -> dict[str, bool]:
    with TABLE.open(newline="") as f:
        rows = list(csv.DictReader(f))
    storms = sorted({r["storm"] for r in rows})
    science, danger = {}, {}
    for r in rows:
        key = (r["storm"], r["arm"], r["outage"], float(r["at"]), bool(r["wait_min"]))
        science[key] = int(r["possible"]) / int(r["quiet"])
        danger[key] = int(r["danger_powered_s"])
    met = dict.fromkeys("DNCG", True)
    for arm in ARMS:
        own = {s: (science[s, arm, "none", 0.0, False], danger[s, arm, "none", 0.0, False])
               for s in storms}  # fmt: skip
        for h in (-12.0, -2.0, -1.0, 0.0):
            now = [danger[s, arm, "storm", h, False] - own[s][1] for s in storms]
            new = [danger[s, arm, "storm", h, True] - own[s][1] for s in storms]
            met["D"] &= sum(new) <= 0.03 * sum(now) and max(new) <= 7200
            print(f"{arm:9} {h:+4.0f} h: {sum(now) / len(storms):8.0f} s today, "
                  f"{sum(new) / len(storms):6.0f} s with the rule, most {max(new)}")  # fmt: skip
        lost = [own[s][0] - science[s, arm, "none", 0.0, True] for s in storms]
        kept = 1 - sum(lost) / sum(v for v, _ in own.values())
        met["N"] &= kept >= 0.995 and max(lost) <= 0.02
        print(f"{arm:9} without an outage: {kept:.4f} kept, most lost {max(lost):.4f}")
        for hours, top in ((2.0, 0.02), (6.0, 0.04), (24.0, 0.125)):
            calm = [own[s][0] - science[s, arm, "calm", hours, True] for s in storms
                    if (s, arm, "calm", hours, True) in science]  # fmt: skip
            met["C"] &= sum(calm) / len(calm) <= top
            print(
                f"{arm:9} {hours:2.0f} h in calm: {sum(calm) / len(calm):.4f}, {len(calm)} storms"
            )
    starts = (-12.0, -2.0, -1.0, 0.0, 6.0)
    lead = [sum(science[s, "together", "storm", h, True] - science[s, "baseline", "storm", h, True]
                for h in starts) / len(starts) for s in storms]  # fmt: skip
    mean = sum(lead) / len(lead)
    sd = math.sqrt(sum((x - mean) ** 2 for x in lead) / (len(lead) - 1))
    half = T_34 * sd / math.sqrt(len(lead))
    met["G"] = mean - half > 0
    print(f"together minus baseline: {mean:+.4f} [{mean - half:+.4f}, {mean + half:+.4f}]")
    print(met)
    return met


if __name__ == "__main__":
    main()
