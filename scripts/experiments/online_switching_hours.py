"""Where the rules of ``online_switching`` lose time (after the result of DL-235)

Describes the registered run: it changes no rule and no mark. For ``naive`` and the two chosen
rules, on all 49 storms, the hours in which

* ``lost``: the baseline has a payload on and the rule does not,
* ``lost_none_left``: of these, those in which every payload that today's rule would allow has used
  its switch-ons of the day,
* ``won``: the rule has a payload on and the baseline does not,

once for the team (at least one of the four on) and once as the mean of the four payloads. Also the
hours from the end of the last alarm of the window to its end, and the switch-ons of each day.

    uv run python scripts/experiments/online_switching_hours.py --out <dir> --workers 2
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
from resumable import provenance, run_jobs

CASES = (("naive", 2), ("naive", 4), ("naive", 8), ("due_best", 2), ("due_best", 4),
         ("turns_keep", 4), ("turns_keep", 8))  # fmt: skip


def spent(power: np.ndarray, per_day: int, budget: int) -> np.ndarray:
    """By step and spacecraft: the switch-ons of the day are used up."""
    starts = power.copy()
    starts[1:] &= ~power[:-1]
    starts[0] = False  # on at the start of the window is free
    out = np.zeros_like(power)
    for a in range(0, len(power), per_day):
        out[a : a + per_day] = np.cumsum(starts[a : a + per_day], axis=0) >= budget
    return out


def one(storm: str) -> list[dict[str, Any]]:
    sc = on.scene(storm)
    may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1] for a in ll.ARMS for w in on.WARMUPS_MIN}
    hours, rows = sc.step_s / 3600, []
    for w in on.WARMUPS_MIN:
        v = on.view(sc, may, w)
        base = may["baseline", w]
        heard = on.silence(*v.allowed.shape, on.LOSS, int(storm))
        alarm = np.flatnonzero(v.alarm.all(axis=1))
        for name, b in CASES:
            power, ready, _ = on.fly(v, on.RULES[name], b, 60 * w // sc.step_s, heard)
            gone = spent(power, v.per_day, b)
            stuck = v.allowed.any(axis=1) & (gone | ~v.allowed).all(axis=1)
            lost, won = base.any(axis=1) & ~ready.any(axis=1), ready.any(axis=1) & ~base.any(axis=1)
            mine, extra = base & ~ready, ready & ~base
            starts = [a // v.per_day for _, a, _ in on.sb.runs(power) if a > 0]
            rows.append({
                "storm": storm, "set": "test" if on.is_test(storm) else "build",
                "warmup_s": 60 * w, "rule": name, "budget_per_day": b,
                "team_lost_h": round(lost.sum() * hours, 2),
                "team_lost_none_left_h": round((lost & stuck).sum() * hours, 2),
                "team_won_h": round(won.sum() * hours, 2),
                "each_lost_h": round(mine.sum() * hours / 4, 2),
                "each_lost_none_left_h": round((mine & gone).sum() * hours / 4, 2),
                "each_won_h": round(extra.sum() * hours / 4, 2),
                "all_in_alarm_until_h": round((alarm[-1] + 1) * hours, 2) if len(alarm) else 0,
                "switch_ons_by_day": json.dumps([starts.count(d) for d in range(
                    -(-len(power) // v.per_day))]),
            })  # fmt: skip
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    names = sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows: list[dict[str, Any]] = []
    for s, got, _ in run_jobs(one, names, args.out, args.workers, prov):
        rows += got
        print(s, flush=True)
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["rule"], r["budget_per_day"]))
    ps._write(args.out / "online_switching_hours.csv", rows)
    means = {}
    for kind in ("test", "build"):
        for w in on.WARMUPS_MIN:
            for name, b in CASES:
                mine = [r for r in rows if (r["set"], r["warmup_s"], r["rule"], r["budget_per_day"])
                        == (kind, 60 * w, name, b)]  # fmt: skip
                means[f"{kind}|{w}|{name}|{b}"] = {
                    k: round(float(np.mean([r[k] for r in mine])), 1)
                    for k in mine[0] if k.endswith("_h") and "until" not in k}  # fmt: skip
    meta = {"experiment": "Hours lost and won by the rules (after DL-235)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "mean_hours_per_storm": means}  # fmt: skip
    (args.out / "online_switching_hours_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
