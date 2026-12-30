"""How often does the repair of ``switch_repair`` borrow a switch-on? (after the result of DL-246)

It changes no rule and no mark. For the two repaired rules on the 76 test storms, at both budgets
and restart times, from the recorded decisions made again: days with more switch-ons than budgeted,
the most that a payload owes at the end of a day, and what is still owed at the end of the window.
A storm on which no payload ever has more in a day than budgeted borrows nothing (``most_a_day`` in
the table of the test), so only the others are repeated.

    uv run python scripts/experiments/switch_repair_borrowed.py --out <dir> --workers 3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import online_switching as on
import past_storms_comparison as ps
import recent_gain as rg
import restart_times as rt
import switch_repair as sr
from resumable import provenance, run_jobs


def debt(by_day: list[int], budget: int) -> tuple[int, int, int]:
    """(days over the budget, largest debt at the end of a day, debt at the end)."""
    owed = most = 0
    for used in by_day:
        owed = max(0, owed + used - budget)
        most = max(most, owed)
    return sum(x > budget for x in by_day), most, owed


def one(storm: str) -> list[dict[str, Any]]:
    kind = sr.group(storm)
    with rg.with_recent():
        sc = on.scene(storm)
        may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1]
               for a in ll.ARMS for w in on.WARMUPS_MIN}  # fmt: skip
    rows = []
    for w in on.WARMUPS_MIN:
        v = on.view(sc, may, w)
        steps, n = v.allowed.shape
        heard, days = on.silence(steps, n, on.LOSS, int(storm)), -(-steps // v.per_day)
        for m, name in sr.REPAIRED.items():
            for b in (on.MARKED[m] // 2, on.MARKED[m]):
                power, _, count = on.fly(v, sr.CANDIDATES[m][name], b, 60 * w // sc.step_s, heard)
                used = np.zeros((n, days), dtype=int)
                for j, a, _ in on.sb.runs(power):
                    used[j, a // v.per_day] += a > 0
                got = [debt(x, b) for x in used.tolist()]
                rows.append({"storm": storm, "set": kind, "warmup_s": 60 * w, "measure": m,
                             "budget_per_day": b, "switch_ons": count,
                             "days_over_budget": sum(x for x, _, _ in got),
                             "largest_debt": max(x for _, x, _ in got),
                             "owed_at_the_end": sum(x for _, _, x in got)})  # fmt: skip
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    table = [r for r in rt._table("switch_repair_test.csv")
             if r["case"] == sr.REPAIRED[r["measure"]]]  # fmt: skip
    known = {(r["storm"], int(r["warmup_s"]), r["measure"], r["case"], r["budget_per_day"]):
             int(r["switch_ons"]) for r in table}  # fmt: skip
    names = sorted({r["storm"] for r in table if int(r["most_a_day"]) > int(r["budget_per_day"])})
    rows: list[dict[str, Any]] = [
        {"storm": r["storm"], "set": r["set"], "warmup_s": int(r["warmup_s"]),
         "measure": r["measure"], "budget_per_day": int(r["budget_per_day"]),
         "switch_ons": int(r["switch_ons"]), "days_over_budget": 0, "largest_debt": 0,
         "owed_at_the_end": 0} for r in table if r["storm"] not in names]  # fmt: skip
    for _, got, _ in run_jobs(one, names, args.out, args.workers, prov):
        for r in got:
            key = (r["storm"], r["warmup_s"], r["measure"], sr.REPAIRED[r["measure"]])
            if known[*key, str(r["budget_per_day"])] != r["switch_ons"]:
                raise SystemExit(f"{key}: not the recorded switch-ons")
        rows += got
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["measure"], r["budget_per_day"]))
    ps._write(args.out / "switch_repair_borrowed.csv", rows)
    cases = {}
    for kind in ("recent", "small"):
        for m in sr.REPAIRED:
            for w in on.WARMUPS_MIN:
                for b in (on.MARKED[m] // 2, on.MARKED[m]):
                    mine = [
                        r
                        for r in rows
                        if (r["set"], r["measure"], r["warmup_s"], r["budget_per_day"])
                        == (kind, m, 60 * w, b)
                    ]
                    cases[f"{kind}|{m}|{w}|{b}"] = {
                        "storms": len(mine),
                        "storms_that_borrow": sum(r["days_over_budget"] > 0 for r in mine),
                        "days_over_budget": sum(r["days_over_budget"] for r in mine),
                        "largest_debt": max(r["largest_debt"] for r in mine),
                        "owed_at_the_end": sum(r["owed_at_the_end"] for r in mine),
                        "switch_ons": sum(r["switch_ons"] for r in mine),
                    }  # fmt: skip
    meta = {"experiment": "Borrowed switch-ons (after DL-246)", "git_commit": git["commit"],
            "git_dirty": git["dirty"], "cases": cases}  # fmt: skip
    (args.out / "switch_repair_borrowed_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
