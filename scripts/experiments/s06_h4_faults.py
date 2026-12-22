"""S06 stale / conflicting health reports, and H4 without the supervisor on fault
scenarios (DL-146 items 10 and 7).

Built on the fault comparison (``fault_comparison.py``, DL-058): ``nominal_ops_b0_24h.yaml``,
24 h, seeds 1 - 10, the same per-seed draws (affected spacecraft ``a``, start ``t0`` on the
10 s grid in 4 - 10 h), methods B0 - B4 and B3 + timeout.

Scenarios:

====  ==============================================================================
S00   no faults (retention reference; equals the recorded DL-060 runs)
S06   critical fault on ``a`` for 6 h from t0, **and** ``a``'s status reports stale over
      the same 6 h: they keep the mode and self-health of its last report before t0
S06R  the same critical fault without the stale reports (paired reference)
S07   ``a`` radiation risk 1.2 x tolerance for 6 h (as DL-058), supervisor on and off
S08   ``a`` radiation risk 1.1 x tolerance for 10 min (as DL-058), supervisor on and off
S10   S07 + critical fault on ``a`` from t0 + 1 h for 2 h (as DL-058), supervisor on and off
====  ==============================================================================

With the supervisor on, S00, S07, S08 and S10 have the configurations of the recorded
fault comparison; their configuration hashes are checked against
``docs/results/fault_comparison.csv``. Off (``supervisor.enabled: false``), the
supervisor runs in shadow and the run counts the payload steps executed while the
shadow mode is outside the science modes (H4's payload-command analogue).

Expectations, stated before the runs (DL-146): (X1) S06's retention is at most S06R's
under B4, which acts on reported modes; for the other methods no direction is expected.
(X2) In S06, peers' stored mode of ``a`` differs from its true mode for most of the 6 h;
in S06R only for about a status interval at each change. (X3) Supervisor off: more than 0
unsafe payload steps in every S07 and S10 run of a method that has a task for ``a``
inside the hazard, and 0 protected payload steps in every supervisor-on run.

    uv run python scripts/experiments/s06_h4_faults.py --out /tmp/s06_h4
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fault_comparison import BASE, METHODS, H, _fault, draws, scenario_config  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402

RECORDED = ROOT / "docs" / "results" / "fault_comparison.csv"
SCENARIOS = ("S00", "S06", "S06R", "S07", "S08", "S10")
H4_SCENARIOS = ("S07", "S08", "S10")
SEEDS = tuple(range(1, 11))
STALE_H = 6
Job = tuple[str, str, int, bool]  # (scenario, method, seed, supervisor_enabled)
METRICS = ("utility", "retention", "n_completed", "n_duplicates", "protected_payload_steps",
           "unsafe_payload_steps", "a_mode_mismatch_s", "messages_sent", "bytes_sent")  # fmt: skip


def jobs() -> list[Job]:
    out: list[Job] = [(s, m, seed, True) for s in SCENARIOS for seed in SEEDS for m in METHODS]
    out += [(s, m, seed, False) for s in H4_SCENARIOS for seed in SEEDS for m in METHODS]
    out.sort(key=lambda j: j[1] not in ("cbba_b3", "cbba_b3_timeout"))  # long ones first
    return out


def config(job: Job) -> dict[str, Any]:
    scenario, method, seed, enabled = job
    if scenario in ("S06", "S06R"):
        if not enabled:
            raise ValueError("S06 runs with the supervisor on")
        cfg = scenario_config("S00", method, seed, 24.0)
        cfg["scenario_id"] = f"{scenario}_{method.upper()}"
        d = draws(seed)
        a, t0 = d["a"], d["t0_s"]
        cfg["faults"] = [_fault("F1", "critical_fault", t0, t0 + STALE_H * H, spacecraft=[a])]
        if scenario == "S06":
            stale = _fault("F2", "stale_status", t0, t0 + STALE_H * H, spacecraft=[a])
            stale["cause"] = "Synthetic stale_status (S06, DL-146)"
            stale["consequences"] = "status keeps the pre-fault mode and health (DL-146)"
            cfg["faults"].append(stale)
        return cfg
    cfg = scenario_config(scenario, method, seed, 24.0)
    if not enabled:
        if scenario not in H4_SCENARIOS:
            raise ValueError(f"H4 runs {H4_SCENARIOS} only")
        cfg["scenario_id"] += "_NO_SUPERVISOR"
        cfg.setdefault("supervisor", {})["enabled"] = False
    return cfg


def run_one(job: Job) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    t_start = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
    o, n, p = run.summary["operations"], run.summary["network"], run.summary["protection"]
    sh = run.summary.get("supervisor_shadow", {})
    mm = run.summary.get("stale_status", {}).get("mode_mismatch_s")
    scenario, method, seed, enabled = job
    d = draws(seed)
    if mm is None:  # S06R and the others: same metric from nothing stale (0 by design)
        mm = {}
    a_mm = [v for k, v in mm.items() if k.endswith(f"->{d['a']}")]
    return {
        "scenario": scenario, "method": method, "seed": seed, "supervisor": enabled,
        "affected": d["a"], "t0_s": d["t0_s"], "utility": o["utility"],
        "n_completed": o["n_completed"], "n_duplicates": o["n_duplicates"],
        "protected_payload_steps": sum(p["payload_steps_in_protected_modes"].values()),
        "unsafe_payload_steps": sum(sh.get("unsafe_payload_steps", {}).values()),
        "unsafe_by_reason": json.dumps(
            {k: v for a in sorted(sh.get("unsafe_payload_steps_by_reason", {}))
             for k, v in sh["unsafe_payload_steps_by_reason"][a].items()}, sort_keys=True),
        "a_mode_mismatch_s": round(sum(a_mm) / len(a_mm), 1) if a_mm else 0.0,
        "messages_sent": n["sent"], "bytes_sent": n["bytes_sent"],
        "config_hash": cfg.config_hash(), "wall_s": round(time.perf_counter() - t_start, 2),
    }  # fmt: skip


def add_retention(rows: list[dict[str, Any]]) -> None:
    healthy = {(r["method"], r["seed"]): r["utility"] for r in rows if r["scenario"] == "S00"}
    for r in rows:
        ref = healthy.get((r["method"], r["seed"]))
        r["retention"] = round(r["utility"] / ref, 6) if ref else ""


def check_recorded(rows: list[dict[str, Any]]) -> list[str]:
    """Supervisor-on S00/S07/S08/S10 rows must reproduce the recorded DL-060 runs."""
    with RECORDED.open() as f:
        rec = {(r["scenario"], r["method"], int(r["seed"])): r for r in csv.DictReader(f)}
    bad = []
    for r in rows:
        k = (r["scenario"], r["method"], r["seed"])
        if r["supervisor"] and k in rec:
            x = rec[k]
            if (x["config_hash"] != r["config_hash"] or int(x["utility"]) != r["utility"]
                    or int(x["bytes_sent"]) != r["bytes_sent"]):  # fmt: skip
                bad.append("/".join(map(str, k)))
    return bad


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per supervisor setting, scenario and method: mean, sd and 95 % t-interval."""
    out = []
    for enabled in (True, False):
        for scenario in SCENARIOS:
            for method in METHODS:
                sel = [r for r in rows if r["supervisor"] is enabled
                       and r["scenario"] == scenario and r["method"] == method]  # fmt: skip
                if not sel:
                    continue
                rec: dict[str, Any] = {"supervisor": enabled, "scenario": scenario,
                                       "method": method, "n_runs": len(sel)}  # fmt: skip
                for m in METRICS:
                    xs = [float(r[m]) for r in sel if r.get(m, "") != ""]
                    n = len(xs)
                    mean = sum(xs) / n if n else float("nan")
                    sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
                    half = float(stats.t.ppf(0.975, n - 1)) * sd / math.sqrt(n) if n > 1 else 0.0
                    rec.update({f"{m}_mean": round(mean, 6), f"{m}_sd": round(sd, 6),
                                f"{m}_ci95_lo": round(mean - half, 6),
                                f"{m}_ci95_hi": round(mean + half, 6)})  # fmt: skip
                out.append(rec)
    return out


def expectations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by = {(r["scenario"], r["method"], r["seed"], r["supervisor"]): r for r in rows}
    x1 = [f"seed{s}" for s in SEEDS
          if by[("S06", "rule_b4", s, True)]["utility"]
          > by[("S06R", "rule_b4", s, True)]["utility"]]  # fmt: skip
    s06 = [r["a_mode_mismatch_s"] for r in rows if r["scenario"] == "S06"]
    s06r = [r["a_mode_mismatch_s"] for r in rows if r["scenario"] == "S06R"]
    x3a = [f"{r['scenario']}/{r['method']}/seed{r['seed']}" for r in rows
           if r["supervisor"] and r["protected_payload_steps"] != 0]  # fmt: skip
    return {
        "X1_s06_b4_utility_at_most_s06r": {"held": not x1, "failures": x1},
        "X2_mismatch_s06_mean_s": round(sum(s06) / len(s06), 1) if s06 else None,
        "X2_mismatch_s06r_mean_s": round(sum(s06r) / len(s06r), 1) if s06r else None,
        "X2_held": bool(s06) and sum(s06) / len(s06) > 0.5 * STALE_H * H,
        "X3_supervisor_on_zero_protected_payload_steps": {"held": not x3a, "failures": x3a},
        "X3_supervisor_off_runs_with_unsafe_steps": {
            s: sum(1 for r in rows if r["scenario"] == s and not r["supervisor"]
                   and r["unsafe_payload_steps"] > 0) for s in H4_SCENARIOS},
    }  # fmt: skip


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    todo = jobs()
    rows: list[dict[str, Any]] = []
    n_reused = 0
    prov = provenance(ROOT, Path(__file__))
    with (args.out / "progress.jsonl").open("w") as pf:
        for _, r, reused in run_jobs(run_one, todo, args.out, args.workers, prov):
            n_reused += reused
            rows.append(r)
            keys = ("scenario", "method", "seed", "supervisor", "utility", "wall_s")
            pf.write(progress_line(r, keys, reused))
            pf.flush()
    order = {j: i for i, j in enumerate(sorted(todo, key=lambda j: (
        SCENARIOS.index(j[0]), not j[3], j[2], METHODS.index(j[1]))))}  # fmt: skip
    rows.sort(key=lambda r: order[(r["scenario"], r["method"], r["seed"], r["supervisor"])])
    add_retention(rows)
    mismatched = check_recorded(rows)
    if mismatched:
        raise RuntimeError(f"supervisor-on runs differ from the recorded ones: {mismatched}")
    _write(args.out / "s06_h4_runs.csv", rows)
    _write(args.out / "s06_h4_summary.csv", summarize(rows))
    exp = expectations(rows)
    git = git_state(ROOT)
    meta = {
        "experiment": "S06 stale status reports; H4 without the supervisor (DL-146)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "base_config": str(BASE.relative_to(ROOT)),
        "base_config_sha256": hashlib.sha256(BASE.read_bytes()).hexdigest(),
        "methods": list(METHODS), "scenarios": list(SCENARIOS), "seeds": list(SEEDS),
        "stale_hours": STALE_H, "n_runs": len(rows),
        "n_runs_kept_from_interrupted_attempts": n_reused,
        "draws": {seed: draws(seed) for seed in SEEDS}, "expectations": exp,
        "reproduces_recorded_dl060_runs": True,
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (args.out / "s06_h4_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(exp))
    print(json.dumps({"runs": len(rows), "git_dirty": git["dirty"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
