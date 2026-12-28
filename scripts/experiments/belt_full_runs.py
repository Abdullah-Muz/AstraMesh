"""Full simulations with the radiation belt, to check the replay of ``belt_study`` (DL-191).

    uv run python scripts/experiments/belt_full_runs.py --out <dir>      # 10 runs

Every twelfth of the 49 past storms by date, B3 + timeout, baseline and per-pass protection, with
``environment.radiation_belt`` at its defaults. Expected: no observation while the belt is over the
limit, the closed time of the replay, no utility above the replay's bound, and at most 0.02 of the
quiet utility below it (without the belt the largest gap of one storm is reported beside it).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from switching_cost import recorded

STUDY = ps.ROOT / "docs" / "results" / "belt_study.csv"
EVERY, LARGEST_GAP = 12, 0.02


def config(storm: str, arm: str) -> dict[str, Any]:
    raw = ps.config((storm, ps.B3, arm))
    raw["scenario_id"] += "_belt"
    raw["environment"]["radiation_belt"] = {}
    return raw


def one(job: tuple[str, str], raw: dict[str, Any] | None = None) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(raw or config(*job))
    assert isinstance(cfg, NominalOperationsScenario)
    s = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog()).summary
    belt = s["radiation_belt"]
    return {"storm": job[0], "arm": job[1], "config_hash": cfg.config_hash(),
            "utility": s["operations"]["utility"],
            "duplicates": s["operations"]["n_duplicates"],
            "belt_off_h": round(sum(belt["closed_s"].values()) / 3600, 3),
            "observed_over_limit_s": sum(belt["observed_over_limit_s"].values())}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    old = {(r["storm"], r["arm"]): r for r in recorded()}
    with STUDY.open(newline="") as f:
        bound = {(r["storm"], r["belt"], r["arm"]): r for r in csv.DictReader(f)}
    names = sorted({s for s, _ in old})[::EVERY]
    rows = []
    with ProcessPoolExecutor(args.workers) as ex:
        for r in ex.map(one, [(s, a) for s in names for a in ("baseline", "per_pass")]):
            s, a = r["storm"], r["arm"]
            quiet, b = old[s, "quiet"]["utility"], bound[s, "map", a]
            rows.append({
                **r, "bound": int(b["utility"]),
                "gap": round((int(b["utility"]) - r["utility"]) / quiet, 5),
                "gap_without_belt":
                    round((int(bound[s, "none", a]["utility"]) - old[s, a]["utility"]) / quiet, 5),
                "closed_as_replayed": abs(r["belt_off_h"] - float(b["belt_off_h"])) < 0.002,
            })  # fmt: skip
            print(rows[-1], flush=True)
    good = [r["observed_over_limit_s"] == 0 and r["closed_as_replayed"]
            and 0 <= r["gap"] <= LARGEST_GAP for r in rows]  # fmt: skip
    ps._write(args.out / "belt_full_runs.csv", rows)
    meta = {"experiment": "Full simulations with the radiation belt (DL-191)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_runs": len(rows),
            "all_as_expected": all(good)}  # fmt: skip
    (args.out / "belt_full_runs_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
