"""What do the smaller storms cost, and does per-pass protection help there too? (DL-207)

The 49 recorded storms of 1997 - 2017 all peak at 100 pfu or more. With limits near the flux at
which CALIPSO was switched off (20 / 20 / 10 / 40 pfu, DL-200) smaller storms count too. Here the
replay of ``restart_times`` is run on all storms of those years that peak from 10 to below 100 pfu
(``scripts/data/make_small_storms.py``). Nothing else changes. No method, setting or forecast was
made or chosen with them.

*Full simulations* (``--full``): B3 + timeout with a warm-up of 15 min on every twelfth of these
storms by date, both kinds of protection.

*Check before any result is read:* two recorded storms give the rows of ``restart_times``.

*Marks, fixed before the runs, for the small storms:*

 H  No spacecraft on any storm has more unprotected hazard per pass than with the baseline, at any
    warm-up.
 G  Per pass keeps more science at 5 and at 15 min: the 95 % interval of its gain lies above 0.
 C  In each full simulation the science, with duplicates charged, is at most 0.02 of the quiet
    value below the best assignment, and time off and hazard equal the replay's.

*Reported without a mark:* whether the gain is at least 0.02 ("worth having", DL-202), and what all
storms together cost in a year with these limits. For the year the definitions of DL-196 hold:
science days lost are (1 - science kept) x window length, hours that two windows share count once.
About a tenth of the hours at or above 20 pfu lie in no window (``events.json``), so the yearly
loss is somewhat low. The science is that of the best assignment, not of full simulations. Active
years are the seven of DL-196, so that the numbers compare.

*Expected:* H, G and C are met. A small storm costs about a third of a large one, so per pass gains
less, about 0.02 at 15 min, near the edge of being worth having. The small storms add a quarter to
a third to the yearly loss.

    uv run python scripts/experiments/small_storms.py --out <dir>             # replay
    uv run python scripts/experiments/small_storms.py --out <dir> --full      # simulations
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
import past_storms_comparison as ps
import restart_times as rt
import yearly_storm_cost as yc
from resumable import progress_line, provenance, run_jobs

WARMUPS_MIN = (0, 5, 10, 15, 20, 25, 30)
CHECKED = ("20010814", "20120121")
ACTIVE = (1998, 2000, 2001, 2002, 2003, 2005, 2012)  # DL-196
LIMITS = tuple(x / ll.MAIN for x in ll.PATTERN)


def one(storm: str) -> list[dict[str, Any]]:
    return ll.one(storm, (ll.MAIN,), tuple(60 * m for m in WARMUPS_MIN))


def full_jobs() -> list[tuple[str, str]]:
    return [(s, a) for s in sorted(ps.storms(ps.SMALL))[:: ll.EVERY] for a in ll.ARMS]


def problems(rows: list[dict[str, Any]]) -> list[str]:
    known = {(r["storm"], r["warmup_s"], r["arm"]): r for r in rt._table("restart_times.csv")
             if int(r["divisor"]) == ll.MAIN}  # fmt: skip
    return [f"{r['storm']} {r['warmup_s']} {r['arm']} {k}: {r[k]} but recorded {v}" for r in rows
            for k, v in known[r["storm"], str(r["warmup_s"]), r["arm"]].items()
            if str(r[k]) != v]  # fmt: skip


def by_warmup(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}

    def hours(rs: list[dict[str, Any]], key: str) -> float:
        return round(sum(sum(json.loads(r[key]).values()) for r in rs) / 3600 / len(rs), 2)

    for m in WARMUPS_MIN:
        b, p = ([at[s, m, a] for s in names] for a in ll.ARMS)
        kept = [[int(r["best"]) / int(r["quiet_best"]) for r in rs] for rs in (b, p)]
        diff = [y - x for x, y in zip(*kept, strict=True)]
        gain = ps.interval(diff)
        left = [[json.loads(r["unprotected_hazard_s"]) for r in rs] for rs in (b, p)]
        more = [f"{s} {k}" for s, x, y in zip(names, *left, strict=True)
                for k, v in y.items() if v > x[k]]  # fmt: skip
        res[str(m)] = {
            "kept_baseline": round(float(np.mean(kept[0])), 4),
            "kept_per_pass": round(float(np.mean(kept[1])), 4), "gain": gain,
            "storms_better": sum(x > 0 for x in diff), "storms_worse": sum(x < 0 for x in diff),
            "more_unprotected": more, "danger_h_per_storm": hours(b, "hazard_s"),
            "off_h_per_storm": [hours(rs, "protected_s") for rs in (b, p)],
            "better": bool(gain["ci_lo"] > 0 and not more),
            "useful": bool(gain["ci_lo"] > 0 and not more and np.mean(diff) >= rt.USEFUL),
        }  # fmt: skip
    return res


def yearly(small: list[dict[str, Any]], large: list[dict[str, Any]]) -> dict[str, Any]:
    """Science days lost per year at the lower limits, by warm-up and kind of protection."""
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["arm"]): r for r in [*small, *large]}
    few, res = ps.storms(ps.SMALL), {}
    ws = yc.windows({**yc.facts(), **few}, LIMITS)
    for m in WARMUPS_MIN:
        for a in ll.ARMS:
            lost = {k: dict.fromkeys(yc.YEARS, 0.0) for k in ("small", "large")}
            for w in ws:
                r = at[w["storm"], m, a]
                days = (1 - int(r["best"]) / int(r["quiet_best"])) * yc.RUN_S / yc.DAY_S
                lost["small" if w["storm"] in few else "large"][w["year"]] += days * (
                    1 - w["share"]
                )
            total = {y: lost["small"][y] + lost["large"][y] for y in yc.YEARS}
            x = list(total.values())
            res[f"{m}|{a}"] = {
                "median_active_year": round(float(np.median([total[y] for y in ACTIVE])), 2),
                "median_year": round(float(np.median(x)), 2),
                "mean_year": round(float(np.mean(x)), 2),
                "worst_year": max(total, key=lambda y: total[y]), "worst": round(max(x), 2),
                "total": round(sum(x), 2),
                "small_share": round(sum(lost["small"].values()) / sum(x), 4),
                "by_year": {str(y): round(v, 2) for y, v in total.items()},
            }  # fmt: skip
    return res


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    large = [r for r in rt._table("restart_times.csv") if int(r["divisor"]) == ll.MAIN
             and int(r["warmup_s"]) // 60 in WARMUPS_MIN]  # fmt: skip
    small = by_warmup(rows)
    marks = {"H": not any(w["more_unprotected"] for w in small.values()),
             "G": all(small[str(m)]["better"] for m in rt.MARKED_MIN)}  # fmt: skip
    return {"marks": marks, "small": small, "large": by_warmup(large), "both": by_warmup([
        *rows, *large]), "yearly": yearly(rows, large)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--check", action="store_true", help="only the two recorded storms")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    rows: list[dict[str, Any]] = []
    if args.full:
        jobs = full_jobs()
        for _, r, reused in run_jobs(rt.full_one, jobs, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["storm"], r["arm"]))
        ps._write(args.out / "small_storms_full.csv", rows)
        meta = {"experiment": "Full simulations of small storms (DL-207)", **head,
                "n_runs": len(rows)}  # fmt: skip
        (args.out / "small_storms_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    for _, got, _ in run_jobs(one, list(CHECKED), args.out / "check", args.workers, prov):
        if bad := problems(got):
            raise SystemExit("\n".join(bad[:5]) + f"\n{len(bad)} differences")
    print("two recorded storms agree", flush=True)
    if args.check:
        return
    names = sorted(ps.storms(ps.SMALL))
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        rows += got
        print(s, "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["arm"]))
    ps._write(args.out / "small_storms.csv", rows)
    meta = {"experiment": "The storms below 100 pfu with lower limits (DL-207)", **head,
            "n_storms": len(names), **summarize(rows)}  # fmt: skip
    (args.out / "small_storms_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"]))


if __name__ == "__main__":
    main()
