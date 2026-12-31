"""The marks of DL-257 counted again from the tables, without code of the study.

python3 scripts/experiments/dl257_recount.py
"""

import csv
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "docs/results"
T_13 = 2.1604  # two-sided 95 %, 13 degrees of freedom


def rows(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(newline="") as f:
        return list(csv.DictReader(f))


def marks() -> dict[str, bool]:
    full = {(r["storm"], r["arm"], r["warmup_s"]): r for r in rows("all_together_test_full.csv")}
    slow = sorted({s for s, _, w in full if w == "900"})
    fast = sorted({s for s, _, w in full if w == "0"})

    def gain(s: str, w: str) -> float:
        a, b = full[s, "together", w], full[s, "baseline", w]
        return (int(a["utility"]) - int(b["utility"])) / int(b["quiet"])

    g = [gain(s, "900") for s in slow]
    mean = sum(g) / len(g)
    half = T_13 * (sum((x - mean) ** 2 for x in g) / (len(g) - 1) / len(g)) ** 0.5
    kept = {(r["storm"], r["case"]): r for r in rows("all_together_test.csv")
            if r["warmup_s"] == "900" and r["budget_per_day"] == ""}  # fmt: skip
    free = sum((int(kept[s, "per_pass"]["kept"]) - int(kept[s, "baseline"]["kept"]))
               / int(kept[s, "baseline"]["quiet"]) for s in slow) / len(slow)  # fmt: skip
    ons = {a: sum(int(full[s, a, "900"]["switch_ons"]) for s in slow)
           for a in ("baseline", "together")}  # fmt: skip
    each = [int(r["most_by_one"]) / float(r["days"]) for (_, a, _), r in full.items()
            if a == "together"]  # fmt: skip
    gaps = [(int(r["possible"]) - int(r["utility"])) / int(r["quiet"]) for r in full.values()]
    bad = ("observed_off_s", "observed_over_limit_s", "observed_in_alarm_zone_s")
    print(f"gain {mean:+.4f} [{mean - half:+.4f}, {mean + half:+.4f}], least {min(g):+.4f}, "
          f"share {mean / free:.4f}, switch-ons {ons}, gap {max(gaps):.4f}")  # fmt: skip
    return {
        "G": len(slow) == 14 and mean - half > 0 and mean >= 0.02 and min(g) >= 0,
        "K": mean >= 0.9 * free,
        "N": 2 * ons["together"] <= ons["baseline"] and max(each) <= 4,
        "S": not any(float(r[c]) for r in full.values() for c in bad)
        and all(int(r["observed_in_danger_s"]) <= int(r["allowed_in_danger_s"])
                for r in full.values()),
        "C": min(gaps) >= 0 and max(gaps) <= 0.02 and all(gain(s, "0") > 0 for s in fast),
    }  # fmt: skip


if __name__ == "__main__":
    print(marks())
