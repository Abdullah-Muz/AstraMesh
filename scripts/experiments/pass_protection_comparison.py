"""Per-pass protection against the recorded protection, in full simulations (DL-170).

*Candidate:* ``supervisor.per_pass`` at its defaults (margin 5 deg, guard 120 s), chosen in
``pass_protection_check.py`` before any result was seen. Nothing is tuned here. The storm alarm is
the baseline's; during it the payload is off only near the region protons can reach.

*Setup:* the held-out setup (``heldout_comparison``: 20 km formation, limits 100 / 100 / 50 / 200
pfu, position-based access, P-B median), under B3 + timeout and B0, one seed (seeds changed no
utility in the earlier storm studies). Arms: QUIET, baseline, per_pass.

*Storms:* ``new``: seven the candidate has not been tried on (the four Phase 5 evaluation storms,
May 2024 and the two reserved windows). They were used in other studies. ``seen``: the six
held-out storms on which the quick check was made.

*Rule, fixed before the runs.* Per-pass protection is better than the baseline if, under B3 +
timeout:
 R1 on the seven ``new`` storms, the 95 % t-interval of the retention change (difference of
    utility / the utility in QUIET) lies above 0; and
 R2 on all 13 storms, no spacecraft has more unprotected hazard than in the baseline, neither with
    the modelled cutoff nor, while cleared by the new rule, with a true one 3 deg nearer the
    equator than the spacecraft believe.
Expected besides: (E1) the alarm time (PROTECTIVE + RECOVERY + STORM_CLEAR) equals the baseline's
protected time on every spacecraft; (E2) 0 payload steps in protected modes; (E3) B0 also gains.

    uv run python scripts/experiments/pass_protection_comparison.py --out <dir>
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_comparison import held_out_storms, interval, raw_config  # noqa: E402
from multi_storm_comparison import STORMS as FOLDS  # noqa: E402
from multi_storm_comparison import series as fold_series  # noqa: E402
from protection_tuning import extra_unprotected_s, storm_metrics  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402
from resync_comparison import reserved_storms  # noqa: E402

from astramesh.evaluation.manifest import git_state  # noqa: E402

PLANNERS = ("cbba_b3_timeout", "static_b0")
ARMS = ("per_pass", "baseline", "quiet")
STRESS_DEG = 3.0
MAY = ("may_2024", ROOT / "configs/data/s11_storm_series.json", "2024-05-08T00:10:00Z")
Job = tuple[str, str, str]  # (storm, planner, arm)


def storms() -> dict[str, tuple[str, Path, str]]:
    """name -> (set, series file, epoch)."""
    out = {n: ("new", fold_series(n), e) for n, e in FOLDS.items()}
    out[MAY[0]] = ("new", MAY[1], MAY[2])
    for kind, sel in (("new", reserved_storms()), ("seen", held_out_storms())):
        out |= {n: (kind, ROOT / s["series_file"], s["epoch_utc"]) for n, s in sel.items()}
    return out


def config(job: Job) -> dict[str, Any]:
    storm, planner, arm = job
    if arm not in ARMS or planner not in PLANNERS:
        raise ValueError(f"unknown job {job!r}")
    _, path, epoch = storms()[storm]
    raw = raw_config(path, epoch, planner, "quiet" if arm == "quiet" else "baseline", 1)
    raw["scenario_id"] = f"PERPASS_{storm}_{arm}"
    if arm == "per_pass":
        raw.setdefault("supervisor", {})["per_pass"] = {}
    return raw


def cleared(run: Any, cfg: Any) -> dict[str, dict[str, float]]:
    """Per spacecraft: time in STORM_CLEAR, and the part of it in hazard with the modelled
    cutoff and with one ``STRESS_DEG`` nearer the equator [s]."""
    from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
    from astramesh.forecast.access import CutoffModel
    from astramesh.forecast.replay import StormSeries
    from astramesh.scenarios.mission_geometry import geometry_products

    rp = cfg.environment.replay
    ser = StormSeries.load(rp.series_file, rp.series_sha256)
    a = rp.access
    cut = CutoffModel(a.quiet_cutoff_deg, a.storm_slope_deg_per_nt, a.max_shift_deg)
    t0 = int(cfg.time.epoch_utc.timestamp()) * 10**9
    t_ns = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64)
    lam = invariant_latitude_deg(geometry_products(cfg, run.formation).r_itrs,
                                 dipole_axis(decimal_year(cfg.time.epoch_utc)))  # fmt: skip
    edge = np.array([cut.cutoff_deg(ser.sym_h_truth(t0 + int(t))) for t in t_ns])
    flux = np.array([np.nan if (f := ser.truth(t0 + int(t))) is None else f for t in t_ns])
    step = cfg.time.time_step_s
    out: dict[str, dict[str, float]] = {"clear_s": {}, "clear_hazard_s": {}, "clear_stress_s": {}}
    for j, sc in enumerate(sorted(run.agents)):
        mode = np.zeros(len(t_ns), dtype=bool)
        for tr in run.summary["protection"]["transitions"][sc]:
            mode[t_ns / 1e9 >= tr["t_s"]] = tr["to"] == "STORM_CLEAR"
        mode[-1] = False  # no step after the final tick
        hot = np.nan_to_num(flux, nan=-1.0) >= rp.tolerance_pfu(j)
        out["clear_s"][sc] = float(mode.sum()) * step
        for key, shift in (("clear_hazard_s", 0.0), ("clear_stress_s", STRESS_DEG)):
            out[key][sc] = float((mode & hot & (lam[:, j] >= edge - shift)).sum()) * step
    return out


def run_one(job: Job) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    t0 = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
    storm, planner, arm = job
    extra = {k: "{}" for k in ("clear_s", "clear_hazard_s", "clear_stress_s")}
    if arm != "quiet":
        extra = {k: json.dumps(v, sort_keys=True) for k, v in cleared(run, cfg).items()}
    return {
        "set": storms()[storm][0], "storm": storm, "planner": planner, "arm": arm, "seed": 1,
        **storm_metrics(run), **extra, "bytes_sent": run.summary["network"]["bytes_sent"],
        "config_hash": cfg.config_hash(), "wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip


def _sum(js: str) -> float:
    return float(sum(json.loads(js).values()))


def _max(js: str) -> float:
    return float(max(json.loads(js).values(), default=0.0))


def summarize(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by = {(r["storm"], r["planner"], r["arm"]): r for r in rows}
    per: list[dict[str, Any]] = []
    for pl in PLANNERS:
        for st, (kind, _, _) in storms().items():
            p, b, q = (by[(st, pl, arm)] for arm in ARMS)
            alarm = {k: v + json.loads(p["clear_s"])[k]
                     for k, v in json.loads(p["protected_s"]).items()}  # fmt: skip
            per.append({
                "set": kind, "storm": st, "planner": pl, "quiet": q["utility"],
                "baseline": b["utility"], "per_pass": p["utility"],
                "baseline_retention": round(b["utility"] / q["utility"], 6),
                "per_pass_retention": round(p["utility"] / q["utility"], 6),
                "change": round((p["utility"] - b["utility"]) / q["utility"], 6),
                "change_dup_charged": round(
                    (p["utility_dup_charged"] - b["utility_dup_charged"]) / q["utility"], 6),
                "duplicates_baseline": b["n_duplicates"], "duplicates_per_pass": p["n_duplicates"],
                "protected_h_baseline": round(_sum(b["protected_s"]) / 3600, 2),
                "protected_h_per_pass": round(_sum(p["protected_s"]) / 3600, 2),
                "unprotected_s_baseline": _sum(b["unprotected_hazard_s"]),
                "extra_unprotected_s": extra_unprotected_s(p, b),
                "clear_hazard_s": _max(p["clear_hazard_s"]),
                "clear_stress_s": _max(p["clear_stress_s"]),
                "max_entries_per_pass": _max(p["protective_entries"]),
                "alarm_time_equal": all(abs(alarm[k] - v) < 0.05 for k, v in
                                        json.loads(b["protected_s"]).items()),
                "protected_payload_steps": p["payload_steps_in_protected_modes"],
            })  # fmt: skip
    pooled = {f"{pl}/{name}": {
        "change": interval([r["change"] for r in per if r["planner"] == pl and r["set"] in sets]),
        "change_dup_charged": interval([r["change_dup_charged"] for r in per
                                        if r["planner"] == pl and r["set"] in sets]),
    } for pl in PLANNERS for name, sets in (("new", ("new",)), ("seen", ("seen",)),
                                            ("all", ("new", "seen")))}  # fmt: skip
    main_ = [r for r in per if r["planner"] == PLANNERS[0]]
    lo = pooled[f"{PLANNERS[0]}/new"]["change"]["ci_lo"]
    r2 = all(max(r["extra_unprotected_s"], r["clear_hazard_s"], r["clear_stress_s"]) <= 0
             for r in main_)  # fmt: skip
    verdict = {
        "R1_interval_above_0_on_new_storms": lo is not None and lo > 0,
        "R2_no_extra_unprotected_hazard": r2,
        "E1_alarm_time_equal": all(r["alarm_time_equal"] for r in per),
        "E2_no_protected_payload_steps": all(r["protected_payload_steps"] == 0 for r in per),
        "E3_b0_gains_on_new_storms": pooled["static_b0/new"]["change"]["mean"] > 0,
    }
    verdict["better_than_baseline"] = (
        verdict["R1_interval_above_0_on_new_storms"] and verdict["R2_no_extra_unprotected_hazard"]
    )
    return per, {"pooled": pooled, "verdict": verdict}


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git = git_state(ROOT)
    prov = provenance(ROOT, Path(__file__))
    todo: list[Job] = [(s, pl, arm) for pl in PLANNERS for arm in ARMS for s in storms()]
    rows, reused_n, t0 = [], 0, time.perf_counter()
    with (args.out / "progress.jsonl").open("w") as f:
        for _, row, reused in run_jobs(run_one, todo, args.out, args.workers, prov):
            rows.append(row)
            reused_n += reused
            keys = ("storm", "planner", "arm", "utility", "wall_s")
            f.write(progress_line(row, keys, reused))
            f.flush()
    rows.sort(key=lambda r: (r["set"], r["storm"], r["planner"], r["arm"]))
    per, res = summarize(rows)
    _write(args.out / "pass_protection_runs.csv", rows)
    _write(args.out / "pass_protection_summary.csv", per)
    meta = {
        "experiment": "Per-pass protection against the recorded protection (DL-170)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "per_pass": {"margin_deg": 5.0, "guard_s": 120.0}, "stress_deg": STRESS_DEG,
        "storms": {k: v[0] for k, v in storms().items()}, "n_runs": len(rows),
        "n_runs_kept_from_interrupted_attempts": reused_n, **res,
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (args.out / "pass_protection_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
