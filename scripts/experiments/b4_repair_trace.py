"""Trace of the May 2024 loss of B4 and of its optional repair, for one figure (DL-162).

Runs two jobs of ``b4_provisional.py`` again: the May 2024 replay with one tolerance for all
spacecraft (P-B, 100 pfu, seed 1), under B4 and under B4 with ``agents.provisional_hand_on``.
The digest of each run's events, messages, summary and observations must equal the recorded one in
``docs/results/b4_provisional_runs.csv``; any difference stops the script.

It writes ``b4_repair_trace.json`` in the format of ``scripts/figures/make_b4_repair.py``: the
measured flux during the run, every mode transition, and when each task was completed.
Everything in the file is simulated except the flux.

    uv run python scripts/experiments/b4_repair_trace.py --out /tmp/b4_repair
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import b4_provisional as bp  # noqa: E402
from build_rerun_page import read_csv  # noqa: E402

JOBS: tuple[bp.Job, ...] = tuple((bp.MAY, bp.MAY, "P-B", v, 1) for v in (bp.B4, bp.NEW))
RECORDED_RUNS = bp.RESULTS / "b4_provisional_runs.csv"
TRACE_FILE = "b4_repair_trace.json"
KEY = ("group", "storm", "arm", "variant", "seed")


def recorded(job: bp.Job, path: Path = RECORDED_RUNS) -> dict[str, str]:
    """The row of ``job`` in the recorded batch."""
    rows = [r for r in read_csv(path) if tuple(r[k] for k in KEY) == tuple(map(str, job))]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} recorded rows for {job}")
    return dict(rows[0])


def differences(got: dict[str, Any], want: dict[str, str]) -> list[str]:
    """The compared columns in which a run differs from its recorded row."""
    return [f"{k}: {v} != recorded {want[k]}" for k, v in got.items() if str(v) != want[k]]


def flux_records(epoch_ns: int, end_ns: int, path: Path | None = None) -> dict[str, list[Any]]:
    """Measured records from ``epoch_ns`` to ``end_ns``, in seconds after the epoch."""
    from datetime import datetime

    series = json.loads((path or bp.sr.SERIES).read_text(encoding="utf-8"))
    start = int(datetime.fromisoformat(series["record_start_utc"]).timestamp()) * 10**9
    step = int(series["step_s"]) * 10**9
    out: dict[str, list[Any]] = {"t_s": [], "pfu": []}
    for i, x in enumerate(series["truth_flux_pfu"]):
        t = start + i * step - epoch_ns
        if 0 <= t <= end_ns - epoch_ns:
            out["t_s"].append(t / 1e9)
            out["pfu"].append(x)
    return out


def run_job(job: bp.Job) -> tuple[Any, dict[str, Any]]:
    """The configuration of ``job`` and its part of the trace, checked against the record."""
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(bp.config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    want = recorded(job)
    if bad := differences({"config_hash": cfg.config_hash()}, want):
        raise ValueError(f"{job}: {bad}")
    log = EventLog()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), log)
    ops = run.summary["operations"]
    bad = differences({"utility": ops["utility"], "n_completed": ops["n_completed"],
                       "n_duplicates": ops["n_duplicates"],
                       "outputs_sha256": bp.outputs_digest(run, log)}, want)  # fmt: skip
    if bad:
        raise ValueError(f"{job}: the run differs from the recorded one: {bad}")
    t_ns = run.formation.trajectory.t_ns
    priority = {t.task_id: t.priority for t in run.catalog}
    done = sorted((float(t_ns[min(g.stop_tick, len(t_ns) - 1)]) / 1e9, g.task_id)
                  for g in run.segments if g.outcome == "completed")  # fmt: skip
    tr = run.summary["protection"]["transitions"]
    return cfg, {"utility": ops["utility"], "config_hash": cfg.config_hash(),
                 "outputs_sha256": want["outputs_sha256"],
                 "transitions": {a: tr[a] for a in sorted(run.agents)},
                 "completed": [{"t_s": t, "priority": priority[i]} for t, i in done],
                 "end_s": float(t_ns[-1]) / 1e9}  # fmt: skip


def build() -> dict[str, Any]:
    from astramesh.evaluation.manifest import git_state

    runs: dict[str, Any] = {}
    for job in JOBS:
        cfg, runs[job[3]] = run_job(job)
    ends = {r.pop("end_s") for r in runs.values()}
    ids = sorted(runs[bp.B4]["transitions"])
    assert cfg.environment is not None
    assert cfg.environment.replay is not None
    tolerance = {cfg.environment.replay.tolerance_pfu(j) for j in range(len(ids))}
    if len(ends) != 1 or len(tolerance) != 1:
        raise ValueError("the runs must have one duration, and the spacecraft one tolerance")
    end_s, epoch_ns = ends.pop(), int(cfg.time.epoch_utc.timestamp()) * 10**9
    git = git_state(ROOT)
    return {
        "description": ("Simulated four-spacecraft formation (May 2024 replay, P-B, 100 pfu, "
                        "20 km, seed 1) under B4 and under B4 with agents.provisional_hand_on, "
                        "driven by the measured GOES-18 >= 10 MeV flux. Everything except the "
                        "flux is simulated."),
        "generated_by": "scripts/experiments/b4_repair_trace.py",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "epoch_utc": cfg.time.epoch_utc.isoformat(), "duration_s": end_s,
        "spacecraft": ids, "tolerance_pfu": tolerance.pop(),
        "flux": flux_records(epoch_ns, epoch_ns + int(end_s * 1e9)), "runs": runs,
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True, metavar="FOLDER")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    trace = build()
    (args.out / TRACE_FILE).write_text(json.dumps(trace, separators=(",", ":")) + "\n")
    print(json.dumps({"utility": {k: r["utility"] for k, r in trace["runs"].items()},
                      "flux_records": len(trace["flux"]["t_s"]),
                      "git_dirty": trace["git_dirty"]}))  # fmt: skip


if __name__ == "__main__":
    main()
