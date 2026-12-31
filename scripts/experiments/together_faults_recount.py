"""DL-261 again from the two tables, without the study's code.

uv run python scripts/experiments/together_faults_recount.py
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "docs" / "results"


def read(name: str) -> list[dict[str, str]]:
    with (HERE / name).open(newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    rows, full = read("together_faults.csv"), read("together_faults_full.csv")
    share: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    hot: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    for r in rows:
        share[r["fault"], r["arm"]][r["storm"]] = int(r["possible"]) / int(r["quiet"])
        hot[r["fault"], r["arm"]][r["storm"]] = int(r["danger_powered_s"])
    storms = sorted({r["storm"] for r in rows})
    n = len(storms)

    def total(fault: str, arm: str) -> float:
        return sum(share[fault, arm].values())

    gain0 = total("none", "together") - total("none", "baseline")
    failed: dict[str, list[str]] = {k: [] for k in "DAGFRC"}
    for f in dict.fromkeys(r["fault"] for r in rows):
        t, b = share[f, "together"], share[f, "baseline"]
        ht, hb, h0 = hot[f, "together"], hot[f, "baseline"], hot["none", "together"]
        left = (total(f, "together") - total(f, "baseline")) / gain0
        own = total(f, "together") / total("none", "together")
        usual = min(1.0, total(f, "baseline") / total("none", "baseline"))
        added = sum(ht[s] - h0[s] for s in storms) / n
        if f != "none":
            if any(ht[s] - hb[s] > 60 for s in storms):
                failed["D"].append(f)
            if added > 600:
                failed["A"].append(f)
            if left < 0.5 or any(t[s] < b[s] - 0.01 for s in storms):
                failed["G"].append(f)
            if own < usual - 0.02:
                failed["F"].append(f)
        w = "watched"
        if f != "none" and (f, w) in share:
            more = max(hot[f, w][s] - h0[s] for s in storms)
            if more > 60 or total(f, w) < 0.95 * total("none", "together"):
                failed["R"].append(f)
        print(f"{f:20} gain left {left:.3f} own {own:.3f} usual {usual:.3f} added {added:.0f} s")
    usual_full = {(r["storm"], r["fault"]): int(r["utility"]) for r in full
                  if r["arm"] == "baseline"}  # fmt: skip
    for r in full:
        bad = r["map_observed_s"] != "0" or r["not_ready_s"] != "0"
        if r["fault"] != "payload dead":
            bad |= abs(int(r["replay_possible"]) - int(r["utility"])) > 0.02 * int(r["quiet"])
        elif r["arm"] == "together" and (r["storm"], r["fault"]) in usual_full:
            bad |= int(r["utility"]) <= usual_full[r["storm"], r["fault"]]
        if bad:
            failed["C"].append("|".join((r["storm"], r["fault"], r["arm"])))
    print(json.dumps(failed, indent=1))
    said = json.loads((HERE / "together_faults_meta.json").read_text())["marks"]["by_case"]
    for k, v in failed.items():
        if sorted(v) != sorted(x for x, ok in said[k].items() if not ok):
            raise SystemExit(f"{k}: the study says otherwise")
    print("the same marks as in the study")


if __name__ == "__main__":
    main()
