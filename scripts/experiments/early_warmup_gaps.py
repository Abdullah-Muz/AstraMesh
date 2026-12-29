"""Why the gain of an early warm-up is uneven in the length of the warm-up (DL-221).

Written after the results of ``early_warmup`` were known, to explain them. It decides no mark.

On the 49 past storms with a fifth of the limits it looks at the stretches of clear track during
alarms: how long they last, when the observations in them begin, and how much of them each rule
leaves the payload ready for.

    uv run python scripts/experiments/early_warmup_gaps.py --out <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import early_warmup as ew
import lower_limits as ll
import past_storms_comparison as ps
from resumable import provenance, run_jobs
from shutdown_ceiling import fixed_slots, replay, scene

CASES = ((15, "per_pass"), (15, "edge"), (15, "zone"), (30, "zone"), (45, "zone"), (60, "zone"))


def runs(x: np.ndarray) -> list[tuple[int, int]]:
    """Start and end (exclusive) of every stretch of true values."""
    e = np.flatnonzero(np.diff(np.concatenate(([0], x.astype(int), [0]))))
    return [(int(a), int(b)) for a, b in zip(e[::2], e[1::2], strict=True)]


def one(storm: str) -> dict[str, Any]:
    from astramesh.scenarios.nominal_operations import early_warmup, replay_risks

    sc = scene(storm)
    cfg, n_t, n_sc = sc.cfg, *sc.lam.shape
    steps, per_min, max_age_s = n_t - 1, 60 / sc.step_s, sc.rp.forecast_max_age_s
    slots = fixed_slots(sc)[1]
    out: dict[str, Any] = {"storm": storm, "clear_min": [], "closed_min": [], "start_min": [],
                           "ready_min": {f"{m} {arm}": [] for m, arm in CASES}}  # fmt: skip
    for j in range(n_sc):
        risks: list[dict[str, float | None]] = []
        for k in range(steps):
            rad, nav, orb = replay_risks(cfg, sc.ser, sc.t[k], j)
            if rad is not None:
                rad = 0.0 if sc.ahead[k, j] < sc.seen[k] else rad * ll.MAIN
            made = sc.ser.issued_ns(sc.t[k])
            old = None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9
            risks.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                         {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        clear = (sc.guard[:, j] < sc.seen - sc.pp.margin_deg)[:steps]
        alarm = ~replay(cfg, False, risks, clear)
        stretches = runs(clear & alarm)
        out["clear_min"] += [(b - a) / per_min for a, b in stretches]
        out["closed_min"] += [(b - a) / per_min for a, b in runs(~clear & alarm)]
        out["start_min"] += [(x - a) / per_min for a, b in stretches
                             for _, x, y in slots[j] if a <= x and y <= b]  # fmt: skip
        for m, arm in CASES:
            new: dict[str, Any] = {"payload_warmup_s": 60.0 * m}
            if arm in ew.EARLY:
                new["per_pass"] = sc.pp.model_copy(update={"early_warmup": arm})
            own = cfg.model_copy(update={"supervisor": cfg.supervisor.model_copy(update=new)})
            ahead = early_warmup(own, sc.lam, sc.guard)
            early = None if ahead is None else [
                ahead.at(k, j, sc.seen[k], sc.pp.margin_deg) for k in range(steps)]  # fmt: skip
            on = replay(own, True, risks, clear, early)
            out["ready_min"][f"{m} {arm}"] += [int(on[a:b].sum()) / per_min for a, b in stretches]
    return out


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def join(xs: Iterable[list[float]]) -> np.ndarray:
        return np.array([x for part in xs for x in part])

    length = join(r["clear_min"] for r in rows)
    starts = join(r["start_min"] for r in rows)
    quart = {k: np.percentile(join(r[k] for r in rows), [10, 50, 90]).round(1).tolist()
             for k in ("clear_min", "closed_min")}  # fmt: skip
    use = {}
    for case in rows[0]["ready_min"]:
        ready = join(r["ready_min"][case] for r in rows)
        use[case] = {
            "stretches_used": round(float((ready > 0).mean()), 3),
            "median_min_when_used": round(float(np.median(ready[ready > 0])), 1),
            "share_of_clear_time": round(float(ready.sum() / length.sum()), 3),
        }
    counts = np.histogram(starts, np.arange(0, int(length.max()) + 2))[0]
    return {"n_stretches": len(length), "p10_p50_p90_min": quart, "n_starts": len(starts),
            "starts_by_minute": counts.tolist(), "use": use}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    names = sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows = [r for _, r, _ in run_jobs(one, names, args.out / "gaps", args.workers, prov)]
    meta = {"experiment": "Clear stretches and early warm-ups (DL-221)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(rows),
            **summarize(rows)}  # fmt: skip
    (args.out / "early_warmup_gaps.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
