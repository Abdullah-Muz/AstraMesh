"""Independent recount of DL-235: the marks and main shares from the tables alone.

Imports nothing from the study's script or from the package. Values are compared unrounded.

    python scripts/experiments/online_switching_recount.py [test|build] [table.csv]
"""

import csv
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs" / "results"
kind = sys.argv[1] if len(sys.argv) > 1 else "test"
table = Path(sys.argv[2]) if len(sys.argv) > 2 else DOCS / f"online_switching_{kind}.csv"


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


mine = {}
for r in read(table):
    key = (r["storm"], r["warmup_s"], r["rule"], r["budget_per_day"], r["report_loss"])
    assert key not in mine, key
    mine[key] = r
storms = sorted({k[0] for k in mine})
odd = 1 if kind == "test" else 0
assert all(int(s[:4]) % 2 == odd for s in storms)
assert len(storms) == (21 if kind == "test" else 28)

quiet, base, full, top = {}, {}, {}, {}
for r in read(DOCS / "restart_times.csv"):
    if r["divisor"] == "5":
        quiet["science", r["storm"]] = int(r["quiet_best"])
        side = base if r["arm"] == "baseline" else full
        side["science", r["storm"], r["warmup_s"]] = int(r["best"])
for r in read(DOCS / "switch_budget.csv"):
    if r["budget_per_day"]:
        top["science", r["storm"], r["warmup_s"], r["budget_per_day"]] = int(r["best"])
for r in read(DOCS / "always_on.csv"):
    if r["arm"] == "quiet":
        quiet["team", r["storm"]] = int(r["team"])
    elif r["divisor"] == "5" and r["choice"] == "turns":
        top["team", r["storm"], r["warmup_s"], r["budget_per_day"]] = int(r["team"])
    elif r["divisor"] == "5" and r["choice"] == "" and r["arm"] in ("baseline", "per_pass"):
        side = base if r["arm"] == "baseline" else full
        side["team", r["storm"], r["warmup_s"]] = int(r["team"])


def look(what: str, rule: str, w: str, b: str, loss: str) -> dict[str, float]:
    """Sums of shares of the quiet week over the storms, and the worst storm."""
    won = best = whole = 0.0
    worst, where, below = -1.0, "", 0
    for s in storms:
        q = quiet[what, s]
        got, old = int(mine[s, w, rule, b, loss][what]), base[what, s, w]
        assert got <= full[what, s, w], (s, rule)
        most = top[what, s, w, b]
        won += (got - old) / q
        best += (most - old) / q
        whole += (full[what, s, w] - old) / q
        below += got < old
        if (most - got) / q > worst:
            worst, where = (most - got) / q, s
    return {
        "of_hindsight": won / best,
        "of_gain": won / whole,
        "worst": worst,
        "below": below,
        "storm": where,
    }  # type: ignore[dict-item]


unsafe = [k for k, r in mine.items() if k[2] not in ("baseline", "per_pass")
          and int(r["unprotected_hazard_s"])
          > int(mine[k[0], k[1], "per_pass", "", ""]["unprotected_hazard_s"])]  # fmt: skip
print(f"{len(storms)} storms, {len(mine)} rows, less safe than today's rule: {len(unsafe)}")
met = {"H": True, "E": True, "L": True, "R": True}
for what, rule, b in (("science", "due_best", 4), ("team", "turns_keep", 8)):
    for w in ("0", "900"):
        a = look(what, rule, w, str(b), "0.01")
        half = look(what, rule, w, str(b // 2), "0.01")
        poor = look(what, rule, w, str(b), "0.3")
        none = look(what, rule, w, str(b), "1.0")
        naive = look(what, "naive", w, str(b), "0.01")
        ok = {"H": a["of_hindsight"] >= 0.95, "E": a["worst"] <= 0.01,
              "L": half["of_hindsight"] >= 0.9 and half["below"] == 0,
              "R": poor["of_hindsight"] >= 0.95}  # fmt: skip
        met = {k: met[k] and ok[k] for k in met}
        print(f"\n{what} {int(w) // 60} min, {b} a day: {ok}")
        for name, x in (("chosen", a), ("half the budget", half), ("30 % lost", poor),
                        ("no contact", none), ("naive", naive)):  # fmt: skip
            print(f"  {name:16} of hindsight {x['of_hindsight']:.4f}, of the gain "
                  f"{x['of_gain']:.4f}, worst storm {x['worst']:.4f} ({x['storm']}), "
                  f"below the baseline {x['below']}")  # fmt: skip
print("\nmarks:", met)
