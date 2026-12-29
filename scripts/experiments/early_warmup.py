"""Can a payload that restarts slowly gain more if its warm-up starts earlier? (DL-220)

Per-pass protection switches a payload on once the track is clear, and only then does its warm-up
begin. At a warm-up of 15 min half of the gain is gone and at 25 min all of it (DL-203). The time
of every dangerous pass is known ahead, so the warm-up can begin before the pass is over. Two
versions (``supervisor.per_pass.early_warmup``), both used on a clear track only:

``edge``  warms up only outside the estimated region that protons can reach, so within the margin
          and guard around it (5 deg and 2 min).
``zone``  also warms up inside that region. It suits only a payload that may be powered there
          while it is not in use, for example one whose cooler keeps running.

A warm-up starts if the predicted track is clear for one observation (60 s) from the moment the
payload would be ready, so none starts for a gap that is too short. The rule has no number of its
own to tune: it uses the warm-up, the length of an observation, and the margin and guard as before.

*Replay:* that of ``restart_times`` on the 49 past storms, with a fifth of the limits and the
original ones, and warm-ups of 5 to 180 min. *Full simulations* (``--full``): B3 + timeout, a fifth
of the limits and 15 min, on every twelfth storm by date, both versions: 10 runs.

*Check before any result is read:* the baseline and the present rule give the recorded rows of
``restart_times``.

*Marks, fixed before the runs, for a fifth of the limits:*

 E  ``edge`` is better than the present rule at 10, 15 and 20 min: the 95 % interval over the storms
    of its best assignment minus the present rule's lies above 0, no spacecraft on any storm has
    more unprotected hazard than with the baseline, and at most 1 % of all time in danger is spent
    warming up.
 Z  ``zone`` is as good as an instant restart at 10, 15 and 20 min: its best assignment is on
    average at most 0.01 of the quiet value lower, and no spacecraft on any storm has more
    unprotected hazard than with the baseline.
 C  In each of the 10 full simulations the science, with duplicates charged, is at most 0.02 of the
    quiet value below the best assignment, no payload runs in a protected mode, and the time off,
    in danger, unprotected, warming up and warming up in danger equals the replay's.

*Reported without a mark:* the longest useful warm-up (DL-202) of each version, the time in danger
that ``zone`` spends warming up, and how many warm-ups are begun.

*Expected:* all marks are met. ``edge`` saves 3 to 4 min of each warm-up and moves the longest
useful warm-up from 20 to 25 min. ``zone`` keeps almost the whole gain up to 20 min and remains
useful to 30 or 45 min, but from 15 min on it warms up during most of each dangerous pass.

    uv run python scripts/experiments/early_warmup.py --out <dir>             # replay, 49 storms
    uv run python scripts/experiments/early_warmup.py --out <dir> --full      # 10 simulations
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
import restart_times as rt
from resumable import progress_line, provenance, run_jobs

EARLY = ("edge", "zone")
ARMS = (*ll.ARMS, *EARLY)
WARMUPS_MIN, MARKED_MIN = rt.WARMUPS_MIN, (10, 15, 20)
MAX_SHARE, NEAR_INSTANT = 0.01, 0.01
SAME = ("protected_s", "hazard_s", "unprotected_hazard_s", "warming_s", "warming_in_hazard_s")


def config(storm: str, how: str) -> dict[str, Any]:
    raw = rt.config(storm, "per_pass")
    raw["scenario_id"] += f"_{how}"
    raw["supervisor"]["per_pass"]["early_warmup"] = how
    return raw


def one(storm: str) -> list[dict[str, Any]]:
    warmups = tuple(60 * m for m in WARMUPS_MIN)
    rows: list[dict[str, Any]] = ll.one(storm, rt.DIVISORS, warmups, arms=ARMS)
    return rows


def full_one(job: tuple[str, str]) -> dict[str, Any]:
    storm, how = job
    return {"storm": storm, "divisor": ll.MAIN, "warmup_s": rt.FULL_MIN * 60, "arm": how,
            **ps.run_config(config(storm, how), keep_trace=False)}  # fmt: skip


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences of the baseline and the present rule from the recorded restart times."""
    with (rt.RESULTS / "restart_times.csv").open(newline="") as f:
        known = {(r["storm"], r["divisor"], r["warmup_s"], r["arm"]): r for r in csv.DictReader(f)}
    bad = []
    for r in rows:
        if r["arm"] in EARLY:
            continue
        key = (r["storm"], str(r["divisor"]), str(r["warmup_s"]), r["arm"])
        bad += [f"{key} {k}: {r[k]} but recorded {v}" for k, v in known[key].items()
                if str(r[k]) != v]  # fmt: skip
    return bad


def _sums(rows: list[dict[str, Any]], what: str) -> float:
    return sum(sum(json.loads(r[what]).values()) for r in rows)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for d in rt.DIVISORS:

        def kept(m: int, arm: str, d: int = d) -> np.ndarray:
            rs = [at[s, d, m, arm] for s in names]
            return np.array([int(r["best"]) / int(r["quiet_best"]) for r in rs])

        instant, by = kept(0, "per_pass"), {}
        for m in WARMUPS_MIN[1:]:
            base = [at[s, d, m, "baseline"] for s in names]
            left = [json.loads(r["unprotected_hazard_s"]) for r in base]
            arms = {}
            for arm in ARMS:
                rs = [at[s, d, m, arm] for s in names]
                gain = ps.interval((kept(m, arm) - kept(m, "baseline")).tolist())
                extra = ps.interval((kept(m, arm) - kept(m, "per_pass")).tolist())
                more = [f"{s} {k}" for s, r, x in zip(names, rs, left, strict=True)
                        for k, v in json.loads(r["unprotected_hazard_s"]).items()
                        if v > x[k]]  # fmt: skip
                mean = float(np.mean(kept(m, arm)))
                arms[arm] = {
                    "kept": round(mean, 4), "gain": gain, "over_present_rule": extra,
                    "below_instant": round(float(np.mean(instant)) - mean, 4),
                    "more_unprotected": more,
                    "off_h_per_storm": round(_sums(rs, "protected_s") / 3600 / len(names), 1),
                    "warming_share_of_danger":
                        round(_sums(rs, "warming_in_hazard_s") / _sums(rs, "hazard_s"), 4),
                    "warmups_per_spacecraft": round(_sums(rs, "warmups") / 4 / len(names), 1),
                    "useful": bool(gain["ci_lo"] > 0 and not more
                                   and np.mean(kept(m, arm) - kept(m, "baseline")) >= rt.USEFUL),
                }  # fmt: skip
            by[str(m)] = arms
        longest: dict[str, int | None] = {}
        for arm in ARMS[1:]:
            ok = [by[str(m)][arm]["useful"] for m in WARMUPS_MIN[1:]]
            n = ok.index(False) if False in ok else len(ok)
            longest[arm] = WARMUPS_MIN[n] if n else None
        e, z = ([by[str(m)][how] for m in MARKED_MIN] for how in EARLY)
        res[str(d)] = {
            "kept_instant": round(float(np.mean(instant)), 4), "by_warmup_min": by,
            "longest_useful_warmup_min": longest,
            "E": all(x["over_present_rule"]["ci_lo"] > 0 and not x["more_unprotected"]
                     and x["warming_share_of_danger"] <= MAX_SHARE for x in e),
            "Z": all(x["below_instant"] <= NEAR_INSTANT and not x["more_unprotected"] for x in z),
        }  # fmt: skip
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
        todo = [(s, a) for s in names[:: 1 if args.storms else ll.EVERY] for a in EARLY]
        for _, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["storm"], r["arm"]))
        ps._write(args.out / "early_warmup_full.csv", rows)
        meta = {"experiment": "Full simulations with an early warm-up (DL-220)", **head,
                "n_runs": len(rows)}  # fmt: skip
        (args.out / "early_warmup_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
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
    ps._write(args.out / "early_warmup.csv", rows)
    meta = {"experiment": "Warm-up ahead of a clear track (DL-220)", **head,
            "n_storms": len(names), "by_divisor": summarize(rows)}  # fmt: skip
    (args.out / "early_warmup_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
