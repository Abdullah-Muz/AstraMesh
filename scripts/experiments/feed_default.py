"""Does the alarm for a missing feed hold as a default, with the other planners? (DL-268)

Full simulations under ``schema_version`` 2, where it is on unless the configuration says null:
one storm with the conventional shutdown and one per pass, each with four planners, without an
outage and with the feed gone for 24 h from 2 h before the alarm.

    uv run python scripts/experiments/feed_default.py --out <dir> --workers 6
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import partial
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feed_watch_option as fo
import past_storms_comparison as ps
import recent_gain as rg
import together_faults as tf
from resumable import provenance, run_jobs

CASES = (("20011102", "baseline"), ("20240508", "per_pass"))
PLANNERS = ("static_b0", "centralized_b1", "auction_b2", "cbba_b3")
LARGEST_COST = 0.02  # of a quiet week, without an outage
Row = dict[str, Any]


def config(planner: str, storm: str, arm: str, fault: tf.Fault | None, onset_s: int,
           on: bool) -> dict[str, Any]:  # fmt: skip
    """Nothing is said about the feed when it is on: the default has to do it."""
    raw: dict[str, Any] = tf.raw_config(storm, arm, fault, onset_s)
    raw["schema_version"] = 2
    raw["operations"]["algorithm"] = planner
    raw["scenario_id"] += f"_{planner}_v2"
    if on:
        raw["environment"]["radiation_belt"] = {"wider_zone": "alarm"}
    else:
        raw["supervisor"]["missing_feed_s"] = None
    return raw


def one(job: tuple[str, str, str, str, bool]) -> Row:
    storm, arm, planner, kind, on = job
    with rg.with_recent():
        row = fo.full((storm, arm, kind, on), partial(config, planner))
    return {"planner": planner, **row}


def judge(runs: list[Row]) -> dict[str, bool]:
    """The marks of DL-268."""

    def key(r: Row) -> tuple[str, str]:
        return r["storm"], r["planner"]

    on = [r for r in runs if str(r["option"]) == "True"]
    plain = {key(r): r for r in runs if r["outage"] == "none" and str(r["option"]) == "False"}
    return {
        "P": all(int(r["on_but_should_be_off"]) == 0
                 and int(r["off_but_could_be_on"]) <= 0.001 * int(r["steps"]) for r in on),
        "D": all(int(r["danger_observed_s"]) <= int(plain[key(r)]["danger_observed_s"])
                 and int(r["observed_while_off_s"]) == 0 for r in on),
        "N": all(int(plain[key(r)]["utility"]) - int(r["utility"])
                 <= LARGEST_COST * int(r["quiet"]) for r in on if r["outage"] == "none"),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(s, a, p, k, o) for p in PLANNERS for s, a in CASES for k in ("outage", "none")
            for o in (True, False)]  # fmt: skip
    runs: list[Row] = []
    for _, got, _ in run_jobs(one, jobs, args.out / "full", args.workers, prov):
        runs.append(got)
        print(got, flush=True)
    runs.sort(key=lambda r: (r["storm"], r["planner"], r["outage"], r["option"]))
    ps._write(args.out / "feed_default.csv", runs)
    meta = {
        "experiment": "The alarm for a missing feed as the default (DL-268)",
        "git_commit": git["commit"],
        "git_dirty": git["dirty"],
        "marks": judge(runs),
    }
    (args.out / "feed_default_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
