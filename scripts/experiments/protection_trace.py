"""Modes of the two storm protections on one storm, for the side-by-side animation (DL-217).

Re-runs the 23 Mar 2024 storm of ``pass_protection_comparison.py`` (B3 + timeout, seed 1) with the
baseline protection and with per-pass protection. Config hash, utility, completions, hazard and
protected time must equal the recorded rows of ``docs/results/pass_protection_runs.csv``, and the
orbit and the baseline's modes those of ``docs/results/demo_trace_current.json``; any difference
stops the script. It writes the mode of every spacecraft at that trace's frame times. Orbit, flux
and access region are read from that trace, so they are not stored twice.

``scripts/figures/make_protection_globe.py`` draws the animation from the two files.

    uv run python scripts/experiments/protection_trace.py --out <dir>    # about 15 min
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pass_protection_comparison as pp  # noqa: E402
from demo_trace import geocentric_lat_lon  # noqa: E402
from negative_results import mode_at  # noqa: E402

STORM, PLANNER = "mar23_2024", "cbba_b3_timeout"
ARMS = ("baseline", "per_pass")
RUNS = ROOT / "docs/results/pass_protection_runs.csv"
ORBIT_TRACE = ROOT / "docs/results/demo_trace_current.json"
TRACE_FILE = "protection_trace.json"


def recorded(arm: str) -> dict[str, str]:
    with RUNS.open(newline="") as f:
        return next(r for r in csv.DictReader(f)
                    if (r["storm"], r["planner"], r["arm"]) == (STORM, PLANNER, arm))  # fmt: skip


def run_arm(arm: str, orbit: dict[str, Any]) -> dict[str, Any]:
    """The run's modes at the frame times, after the checks against what is recorded."""
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.mission_geometry import geometry_products
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(pp.config((STORM, PLANNER, arm)))
    assert isinstance(cfg, NominalOperationsScenario)
    want = recorded(arm)
    if cfg.config_hash() != want["config_hash"]:
        raise SystemExit(f"{arm}: config hash {cfg.config_hash()}, recorded {want['config_hash']}")
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(), keep_trace=False)
    metrics = pp.storm_metrics(run)
    got = {k: metrics[k] for k in ("utility", "n_completed", "hazard_s", "protected_s",
                                   "protective_entries")}  # fmt: skip
    bad = [f"{k}: {v}, recorded {want[k]}" for k, v in got.items() if str(v) != want[k]]
    if bad:
        raise SystemExit(f"{arm}: {bad}")
    ids, times = sorted(run.agents), orbit["frames"]["t_s"]
    t_s = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64) / 1e9
    k = np.searchsorted(t_s, times)
    lat, lon = geocentric_lat_lon(geometry_products(cfg, run.formation).r_itrs[k])
    for name, x in (("lat_deg", lat), ("lon_deg", lon)):
        if np.abs(np.round(x, 3).T - np.asarray(orbit["frames"][name])).max() > 0.0011:
            raise SystemExit(f"{arm}: {name} differs from {ORBIT_TRACE.name}")
    tr = run.summary["protection"]["transitions"]
    modes = [[mode_at(tr[a], float(t)) for t in times] for a in ids]
    if arm == "baseline" and modes != orbit["frames"]["mode"]:
        raise SystemExit(f"the baseline's modes differ from {ORBIT_TRACE.name}")
    return {"config_hash": want["config_hash"], "utility": metrics["utility"], "mode": modes}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    orbit = json.loads(ORBIT_TRACE.read_text())
    git = pp.git_state(ROOT)
    trace = {
        "description": ("Mode of each simulated spacecraft at the frame times of "
                        f"{ORBIT_TRACE.name}, with the baseline and with per-pass protection."),
        "generated_by": "scripts/experiments/protection_trace.py",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "orbit_trace": ORBIT_TRACE.name, "storm": STORM, "planner": PLANNER,
        "quiet_utility": int(recorded("quiet")["utility"]),
        "arms": {a: run_arm(a, orbit) for a in ARMS},
    }  # fmt: skip
    (args.out / TRACE_FILE).write_text(json.dumps(trace, separators=(",", ":")) + "\n")
    print({a: v["utility"] for a, v in trace["arms"].items()})


if __name__ == "__main__":
    main()
