"""Why mark D of DL-261 failed: the restarts that are broken off. After the result, no mark.

``together_faults`` counts every step with the power on for the combination and for per pass, but
for the conventional shutdown only restarts that end with a payload that is ready. An alarm that
comes back during a restart breaks it off there too. Here it is counted in the same way for all: the power
is on where the supervisor, with or without the restart time, lets the payload work. Only storms on
which the mark failed are run: this count can only be larger, so the others stay as they are.

    uv run python scripts/experiments/together_faults_after.py --out <dir> --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import together_faults as tf


def one(storm: str) -> list[dict[str, Any]]:
    s = tf.load(storm)
    step, rows, sound = s.sc.step_s, [], None
    for name, f in tf.FAULTS.items():
        same = f is None or f.kind in tf.SAME
        b = sound if same and sound is not None else tf.replay(s, "baseline", f)
        sound = sound or b
        rows.append({
            "storm": storm, "fault": name,
            "as_judged_s": int((tf.powered(b) & s.hot).sum()) * step,
            "with_broken_off_s": int((b.power & s.hot).sum()) * step,
        })  # fmt: skip
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    from restart_times import _table

    known = {(r["storm"], r["fault"], r["arm"]): r for r in _table("together_faults.csv")}
    hot = {k: int(r["danger_powered_s"]) for k, r in known.items()}
    failed = sorted({s for s, f, a in hot if a == "together"
                     and hot[s, f, a] - hot[s, f, "baseline"] > tf.MORE_S})  # fmt: skip
    with ProcessPoolExecutor(args.workers) as ex:
        rows = [r for x in ex.map(one, failed) for r in x]
    for r in rows:
        old = int(known[r["storm"], r["fault"], "baseline"]["danger_powered_s"])
        if r["as_judged_s"] != old:
            raise SystemExit(f"{r}: recorded was {old}")
        if r["with_broken_off_s"] < old:
            raise SystemExit(f"{r}: this count should only be larger")
        r["together_s"] = int(known[r["storm"], r["fault"], "together"]["danger_powered_s"])
    ps._write(args.out / "together_faults_after.csv", rows)
    more = {f: max(r["together_s"] - r["with_broken_off_s"] for r in rows if r["fault"] == f)
            for f in tf.FAULTS}  # fmt: skip
    meta = {"experiment": "Power in broken-off restarts, all arms counted alike (after DL-261)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "storms_on_which_mark_d_failed": failed,
            "worst_storm_more_danger_than_baseline_s": more}  # fmt: skip
    (args.out / "together_faults_after_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
