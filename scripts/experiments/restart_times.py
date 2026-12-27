"""How fast must a payload restart, with radiation limits like those of a real satellite? (DL-202)

``lower_limits`` (DL-201) found a gain of +0.133 for per-pass protection with a fifth of the limits
(20 / 20 / 10 / 40 pfu, near CALIPSO's switch-off flux), with payloads that restart at once. With
the original limits half of the gain was gone at a warm-up of 15 min and all of it at 30 (DL-192).
Here the replay of ``lower_limits`` is repeated with a warm-up after every switch-on
(``supervisor.payload_warmup_s``), the same for both kinds of protection, from 0 to 3 h.

*Full simulations* (``--full``): B3 + timeout, a fifth of the limits and a warm-up of 15 min, on
every twelfth storm by date, with both kinds of protection.

*Check before any result is read:* without a warm-up the replay gives the rows of ``lower_limits``,
and with the original limits and 5, 15 and 30 min the time off, hazard and unprotected time of all
294 runs of ``switching_cost``, none of which may keep more science than the replay's best.

*Marks, fixed before the runs, for a fifth of the limits:*

 R  At 5 and at 15 min per-pass protection is worth having: the 95 % interval over the storms of
    its best assignment minus the baseline's lies above 0, its mean is at least 0.02 of the quiet
    value, and no spacecraft on any storm has more unprotected hazard.
 C  In each of the 10 full simulations the science, with duplicates charged, is at most 0.02 of the
    quiet value below the best assignment, and no payload runs in a protected mode.

The 0.02 is new: in DL-192 the interval alone called a gain of 0.0007 better. The *longest useful
warm-up* is the longest of the grid up to which every warm-up is worth having.

*Expected:* R and C are met, with about half of the gain left at 15 min. The longest useful warm-up
is 20 or 25 min, as with the original limits: it follows from the time between dangerous passes,
and the limit does not change the danger zone, only how long the storm lasts. At 60 min and more
the two kinds of protection are equal.

    uv run python scripts/experiments/restart_times.py --out <dir>             # replay, 49 storms
    uv run python scripts/experiments/restart_times.py --out <dir> --full      # 10 simulations
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import past_storms_comparison as ps
from resumable import progress_line, provenance, run_jobs

DIVISORS, WARMUPS_MIN = (1, ll.MAIN), (0, 5, 10, 15, 20, 25, 30, 45, 60, 180)
MARKED_MIN, FULL_MIN, USEFUL = (5, 15), 15, 0.02
RESULTS = ps.ROOT / "docs" / "results"
SECONDS = ("protected_s", "hazard_s", "unprotected_hazard_s")


def config(storm: str, arm: str) -> dict[str, Any]:
    raw = ll.config(storm, ll.MAIN, arm)
    raw["scenario_id"] += f"_W{FULL_MIN}"
    raw.setdefault("supervisor", {})["payload_warmup_s"] = FULL_MIN * 60.0
    return raw


def one(storm: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = ll.one(storm, DIVISORS, tuple(60 * m for m in WARMUPS_MIN))
    return rows


def full_one(job: tuple[str, str]) -> dict[str, Any]:
    storm, arm = job
    return {"storm": storm, "divisor": ll.MAIN, "warmup_s": FULL_MIN * 60, "arm": arm,
            **ps.run_config(config(storm, arm), keep_trace=False)}  # fmt: skip


def _table(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(newline="") as f:
        return list(csv.DictReader(f))


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded replay (no warm-up) and simulations (original limits)."""
    free = {(r["storm"], int(r["divisor"]), r["arm"]): r for r in _table("lower_limits.csv")}
    sims = {
        (r["storm"], int(r["warmup_s"]), r["arm"]): r for r in _table("switching_cost_runs.csv")
    }
    bad = []
    for r in rows:
        s, d, w, arm = r["storm"], int(r["divisor"]), int(r["warmup_s"]), r["arm"]
        name = f"{s} /{d} {w} s {arm}"
        if w == 0:
            bad += [f"{name} {k}: {r[k]} but recorded {v}" for k, v in free[s, d, arm].items()
                    if str(r[k]) != v]  # fmt: skip
        elif d == 1 and (s, w, arm) in sims:
            sim = sims[s, w, arm]
            bad += [f"{name} {k}: {r[k]} but simulated {sim[k]}" for k in SECONDS
                    if json.loads(r[k]) != json.loads(sim[k])]  # fmt: skip
            if int(sim["utility"]) > int(r["best"]):
                bad.append(f"{name}: simulated science {sim['utility']} above the best {r['best']}")
    return bad


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for d in DIVISORS:
        by: dict[str, Any] = {}
        for m in WARMUPS_MIN:
            b, p = ([at[s, d, m, a] for s in names] for a in ll.ARMS)
            kept = [[int(r["best"]) / int(r["quiet_best"]) for r in rs] for rs in (b, p)]
            diff = [y - x for x, y in zip(*kept, strict=True)]
            gain = ps.interval(diff)
            left = [[json.loads(r["unprotected_hazard_s"]) for r in rs] for rs in (b, p)]
            more = [f"{s} {k}" for s, x, y in zip(names, *left, strict=True)
                    for k, v in y.items() if v > x[k]]  # fmt: skip
            off = [sum(sum(json.loads(r["protected_s"]).values()) for r in rs) for rs in (b, p)]
            better = bool(gain["ci_lo"] > 0 and not more)
            by[str(m)] = {
                "kept_baseline": round(float(np.mean(kept[0])), 4),
                "kept_per_pass": round(float(np.mean(kept[1])), 4),
                "gain": gain, "storms_better": sum(x > 0 for x in diff),
                "storms_worse": sum(x < 0 for x in diff), "more_unprotected": more,
                "off_h_per_storm": [round(x / 3600 / len(names), 1) for x in off],
                "better": better, "useful": bool(better and np.mean(diff) >= USEFUL),
            }  # fmt: skip
        longest = None
        for m in WARMUPS_MIN:
            if not by[str(m)]["useful"]:
                break
            longest = m
        res[str(d)] = {"by_warmup_min": by, "longest_useful_warmup_min": longest,
                       "R": all(by[str(m)]["useful"] for m in MARKED_MIN)}  # fmt: skip
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="only compare with the recorded results")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows: list[dict[str, Any]] = []
    if args.full:
        todo = [(s, a) for s in names[:: 1 if args.storms else ll.EVERY] for a in ll.ARMS]
        for _, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["storm"], r["arm"]))
        ps._write(args.out / "restart_times_full.csv", rows)
        meta = {"experiment": "Full simulations, a fifth of the limits, 15 min warm-up (DL-202)",
                **head, "n_runs": len(rows)}  # fmt: skip
        (args.out / "restart_times_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    bad = []
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded results")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["divisor"], r["warmup_s"], r["arm"]))
    ps._write(args.out / "restart_times.csv", rows)
    meta = {"experiment": "Restart times with lower radiation limits (DL-202)", **head,
            "n_storms": len(names), "by_divisor": summarize(rows)}  # fmt: skip
    (args.out / "restart_times_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
