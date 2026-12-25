"""Does protection only around the dangerous passes survive a cost for switching? (DL-183)

Per-pass protection (DL-170) switches a payload off about 55 times a storm instead of twice, and so
far that was free. Here the payload needs a warm-up after every switch-on before it can observe,
the same for both kinds of protection (``supervisor.payload_warmup_s``). In per-pass protection the
warm-up starts when the track is clear, in the baseline it follows the recovery dwell. During it a
spacecraft takes no tasks, so the others can. When the alarm itself ends, the warm-up counts from
the recovery, also if the last dangerous pass ended later. That favours per-pass protection by at
most one warm-up per alarm.

    uv run python scripts/experiments/switching_cost.py --out <dir>

*Runs:* B3 + timeout on the 49 storms of DL-174 and DL-179 with the baseline and with per-pass
protection, each with a warm-up of 5, 15 and 30 min (294 runs). The runs without a warm-up and
without a storm are the recorded ones.

*Rule, set before the runs, for each warm-up:* per-pass protection is still better if the 95 %
interval of the retention change lies above 0 and no spacecraft on any storm has more unprotected
hazard. *Expected* from the recorded runs, where one more switch-off saves 27 min of protected
time on average: better at 5 and 15 min, not better at 30 min.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from resumable import progress_line, provenance, run_jobs

WARMUPS_S = (300, 900, 1800)
ARMS = ("per_pass", "baseline")
RECORDED = [ps.ROOT / "docs" / "results" / f"past_storms_{k}runs.csv" for k in ("", "added_")]
Job = tuple[str, str, int]  # (storm, arm, warm-up [s])


def config(job: Job) -> dict[str, Any]:
    storm, arm, warmup = job
    if arm not in ARMS:
        raise ValueError(f"unknown job {job!r}")
    raw = ps.config((storm, ps.B3, arm))
    raw["scenario_id"] = f"SWITCH_{storm}_{arm}_{warmup}"
    raw.setdefault("supervisor", {})["payload_warmup_s"] = float(warmup)
    return raw


def run_one(job: Job) -> dict[str, Any]:
    return {"storm": job[0], "arm": job[1], "warmup_s": job[2], **ps.run_config(config(job))}


def recorded() -> list[dict[str, Any]]:
    out = []
    for path in RECORDED:
        with path.open(newline="") as f:
            out += [{**r, "utility": int(r["utility"]), "warmup_s": 0}
                    for r in csv.DictReader(f) if r["planner"] == ps.B3]  # fmt: skip
    return out


def summarize(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by = {(r["storm"], r["arm"], int(r["warmup_s"])): r for r in rows}
    storms = sorted({r["storm"] for r in rows})
    per, res = [], {}
    for w in (0, *WARMUPS_S):
        mine = []
        for s in storms:
            quiet = by[(s, "quiet", 0)]["utility"]
            p, b = by[(s, "per_pass", w)], by[(s, "baseline", w)]
            mine.append({
                "storm": s, "warmup_s": w, "quiet": quiet, "baseline": b["utility"],
                "per_pass": p["utility"],
                "baseline_retention": round(b["utility"] / quiet, 6),
                "per_pass_retention": round(p["utility"] / quiet, 6),
                "change": round((p["utility"] - b["utility"]) / quiet, 6),
                "protected_h_baseline": round(sum(json.loads(b["protected_s"]).values()) / 3600, 2),
                "protected_h_per_pass": round(sum(json.loads(p["protected_s"]).values()) / 3600, 2),
                "extra_unprotected_s": ps.extra_unprotected_s(p, b),
                "clear_hazard_s": max(json.loads(p["clear_hazard_s"]).values()),
            })  # fmt: skip
        gain = ps.interval([r["change"] for r in mine])
        unsafe = [
            r["storm"] for r in mine if max(r["extra_unprotected_s"], r["clear_hazard_s"]) > 0
        ]
        res[str(w)] = {
            "change": gain, "storms_better": sum(r["change"] > 0 for r in mine),
            "storms_worse": sum(r["change"] < 0 for r in mine), "storms_with_more_hazard": unsafe,
            **{f"mean_{k}": round(float(np.mean([r[k] for r in mine])), 4) for k in
               ("baseline_retention", "per_pass_retention", "protected_h_baseline",
                "protected_h_per_pass")},
            "still_better": gain["ci_lo"] is not None and gain["ci_lo"] > 0 and not unsafe,
        }  # fmt: skip
        per += mine
    return per, res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    old = recorded()
    storms = sorted({r["storm"] for r in old})
    # 5 min first, so that a stopped batch leaves whole comparisons
    jobs = [(s, arm, w) for w in WARMUPS_S for s in storms for arm in ARMS]
    t0, rows, kept = time.perf_counter(), [], 0
    with (args.out / "progress.jsonl").open("w") as log:
        for _, row, reused in run_jobs(run_one, jobs, args.out, args.workers, prov):
            rows.append(row)
            kept += reused
            log.write(progress_line(row, ("storm", "arm", "warmup_s", "utility", "wall_s"), reused))
            log.flush()
    order = {j: i for i, j in enumerate(jobs)}
    rows.sort(key=lambda r: order[(r["storm"], r["arm"], r["warmup_s"])])
    per, res = summarize([*old, *rows])
    ps._write(args.out / "switching_cost_runs.csv", rows)
    ps._write(args.out / "switching_cost_summary.csv", per)
    meta = {"experiment": "A warm-up after every switch-on (DL-183)", "git_commit": git["commit"],
            "git_dirty": git["dirty"], "n_storms": len(storms), "n_runs": len(rows),
            "n_runs_kept_from_interrupted_attempts": kept, "planner": ps.B3, "by_warmup_s": res,
            "total_wall_s": round(time.perf_counter() - t0, 1)}  # fmt: skip
    (args.out / "switching_cost_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
