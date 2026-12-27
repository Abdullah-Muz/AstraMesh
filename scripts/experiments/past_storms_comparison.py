"""Twenty years of storms: does sharing work still win, and is per-pass protection better? (DL-174)

*Storms:* every qualifying window of ``scripts/data/make_past_storms.py``, 1997 - 2017. No method,
setting or forecast of this project was made or chosen with them. Setup as in the held-out study
(``heldout_comparison``: 20 km formation, limits 100 / 100 / 50 / 200 pfu, position-based access,
P-B median), one seed. Nothing is tuned here.

*Runs:* B3 + timeout and B0, each in QUIET, with the baseline protection and with
``supervisor.per_pass`` at its defaults (DL-170).

*Questions and rules, fixed before any run.* Retention is utility / the same planner's utility in
QUIET, as in the earlier studies. Intervals are 95 % t-intervals over storms.

 Q1 Sharing work (replication). It holds if the interval of retention(B3 + timeout) -
    retention(B0), both with the baseline protection, lies above 0.
 Q2 Per-pass protection. Better than the baseline only if, under B3 + timeout, (R1) the interval of
    the retention change lies above 0 and (R2) no spacecraft on any storm has more unprotected
    hazard than in the baseline, neither with the modelled cutoff nor, while cleared by the new
    rule, with a true one 3 deg nearer the equator. This is the DL-170 rule, unchanged.

*Stated beforehand, no verdict:* (E1) the gain of per-pass protection is larger on storms with a
peak of at least 1 000 pfu than on the others; (E2) alarm time equals the baseline's protected
time; (E3) no payload step in a protected mode. The 13 storms studied before are not pooled in.

    uv run python scripts/experiments/past_storms_comparison.py --out <dir>
    uv run python scripts/experiments/past_storms_comparison.py --out <dir> --added   # DL-179

``--added`` runs the storms of April 2001, which NOAA's list misses, with the same setup, and
applies the same rules to them and the recorded 47 together.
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
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_comparison import interval, raw_config  # noqa: E402
from pass_protection_comparison import STRESS_DEG, cleared  # noqa: E402
from protection_tuning import extra_unprotected_s, storm_metrics  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402

from astramesh.evaluation.manifest import git_state  # noqa: E402

SELECTION = ROOT / "configs" / "data" / "past_storms" / "selection.json"
ADDED = SELECTION.with_name("selection_added.json")
SMALL = SELECTION.parents[1] / "small_storms" / "selection.json"  # below 100 pfu (DL-207)
RECORDED = ROOT / "docs" / "results" / "past_storms_runs.csv"
B3, B0 = "cbba_b3_timeout", "static_b0"
PLANNERS = (B3, B0)
ARMS = ("per_pass", "baseline", "quiet")
SEVERE_PFU = 1000.0
Job = tuple[str, str, str]  # (storm, planner, arm)


def storms(path: Path = SELECTION) -> dict[str, dict[str, Any]]:
    return {s["name"]: s for s in json.loads(path.read_text())["test_storms"]}


def config(job: Job) -> dict[str, Any]:
    storm, planner, arm = job
    if arm not in ARMS or planner not in PLANNERS:
        raise ValueError(f"unknown job {job!r}")
    s = {**storms(), **storms(ADDED), **storms(SMALL)}[storm]
    raw = raw_config(ROOT / s["series_file"], s["epoch_utc"], planner,
                     "quiet" if arm == "quiet" else "baseline", 1)  # fmt: skip
    raw["scenario_id"] = f"PAST_{storm}_{arm}"
    if arm == "per_pass":
        raw.setdefault("supervisor", {})["per_pass"] = {}
    return raw


def run_one(job: Job) -> dict[str, Any]:
    storm, planner, arm = job
    return {"storm": storm, "planner": planner, "arm": arm, **run_config(config(job))}


def run_config(raw: dict[str, Any], keep_trace: bool = True) -> dict[str, Any]:
    """One simulation: storm metrics and, with a storm, the time cleared."""
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    t0 = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                 keep_trace=keep_trace)  # fmt: skip
    extra = {k: "{}" for k in ("clear_s", "clear_hazard_s", "clear_stress_s")}
    if cfg.environment is not None:
        extra = {k: json.dumps(v, sort_keys=True) for k, v in cleared(run, cfg).items()}
    return {
        "seed": 1, **storm_metrics(run), **extra,
        "bytes_sent": run.summary["network"]["bytes_sent"], "config_hash": cfg.config_hash(),
        "wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip


def _d(js: str) -> dict[str, float]:
    out: dict[str, float] = json.loads(js)
    return out


def summarize(
    rows: list[dict[str, Any]], facts: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by = {(r["storm"], r["planner"], r["arm"]): r for r in rows}
    per: list[dict[str, Any]] = []
    for st, s in facts.items():
        for pl in PLANNERS:
            p, b, q = (by[(st, pl, arm)] for arm in ARMS)
            alarm = {k: v + _d(p["clear_s"])[k] for k, v in _d(p["protected_s"]).items()}
            per.append({
                "storm": st, "planner": pl, "peak_pfu": s["peak_pfu"],
                "sym_h_min_nt": s["sym_h_min_nt"], "quiet": q["utility"],
                "baseline": b["utility"], "per_pass": p["utility"],
                "baseline_retention": round(b["utility"] / q["utility"], 6),
                "per_pass_retention": round(p["utility"] / q["utility"], 6),
                "change": round((p["utility"] - b["utility"]) / q["utility"], 6),
                "duplicates_baseline": b["n_duplicates"], "duplicates_per_pass": p["n_duplicates"],
                "protected_h_baseline": round(sum(_d(b["protected_s"]).values()) / 3600, 2),
                "protected_h_per_pass": round(sum(_d(p["protected_s"]).values()) / 3600, 2),
                "unprotected_s_baseline": sum(_d(b["unprotected_hazard_s"]).values()),
                "extra_unprotected_s": extra_unprotected_s(p, b),
                "clear_hazard_s": max(_d(p["clear_hazard_s"]).values()),
                "clear_stress_s": max(_d(p["clear_stress_s"]).values()),
                "max_entries_per_pass": max(_d(p["protective_entries"]).values()),
                "alarm_time_equal": all(abs(alarm[k] - v) < 0.05
                                        for k, v in _d(b["protected_s"]).items()),
                "protected_payload_steps": p["payload_steps_in_protected_modes"],
            })  # fmt: skip
    at = {(r["storm"], r["planner"]): r for r in per}
    share = [at[(s, B3)]["baseline_retention"] - at[(s, B0)]["baseline_retention"] for s in facts]
    mine = [at[(s, B3)] for s in facts]
    severe = [r["change"] for r in mine if r["peak_pfu"] >= SEVERE_PFU]
    other = [r["change"] for r in mine if r["peak_pfu"] < SEVERE_PFU]
    gain = {pl: interval([at[(s, pl)]["change"] for s in facts]) for pl in PLANNERS}
    q1 = interval(share)
    risks = ("extra_unprotected_s", "clear_hazard_s", "clear_stress_s")
    unsafe = [r["storm"] for r in mine if max(r[k] for k in risks) > 0]
    r1 = gain[B3]["ci_lo"] is not None and gain[B3]["ci_lo"] > 0
    res = {
        "sharing_minus_fixed": q1,
        "per_pass_change": gain,
        "per_pass_change_severe": interval(severe),
        "per_pass_change_other": interval(other),
        "welch_p_severe_vs_other": (
            round(float(stats.ttest_ind(severe, other, equal_var=False).pvalue), 6)
            if min(len(severe), len(other)) > 1 else None),
        "mean_retention": {f"{pl}/{arm}": round(float(np.mean(
            [at[(s, pl)][f"{arm}_retention"] for s in facts])), 6)
            for pl in PLANNERS for arm in ("baseline", "per_pass")},
        "storms_failing_R2": unsafe,
        "verdict": {
            "Q1_sharing_work_holds": q1["ci_lo"] is not None and q1["ci_lo"] > 0,
            "Q2_R1_interval_above_0": r1,
            "Q2_R2_no_extra_unprotected_hazard": not unsafe,
            "Q2_per_pass_better_than_baseline": r1 and not unsafe,
            "E1_larger_gain_in_severe_storms": bool(np.mean(severe) > np.mean(other)),
            "E2_alarm_time_equal": all(r["alarm_time_equal"] for r in per),
            "E3_no_protected_payload_steps": all(r["protected_payload_steps"] == 0 for r in per),
        },
    }  # fmt: skip
    return per, res


def recorded_rows() -> list[dict[str, Any]]:
    """The 282 recorded runs, with the counts that ``summarize`` needs as numbers."""
    with RECORDED.open(newline="") as f:
        rows: list[dict[str, Any]] = list(csv.DictReader(f))
    for r in rows:
        for k in ("utility", "n_duplicates", "payload_steps_in_protected_modes"):
            r[k] = int(r[k])
    return rows


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--added", action="store_true", help="April 2001, pooled with the recorded")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov, facts = git_state(ROOT), provenance(ROOT, Path(__file__)), storms()
    if args.added:
        facts = storms(ADDED)
    todo: list[Job] = [(s, pl, arm) for pl in PLANNERS for arm in ARMS for s in facts]
    rows, reused_n, t0 = [], 0, time.perf_counter()
    with (args.out / "progress.jsonl").open("w") as f:
        for _, row, reused in run_jobs(run_one, todo, args.out, args.workers, prov):
            rows.append(row)
            reused_n += reused
            # no utility here: progress must not show results before all runs are done
            f.write(progress_line(row, ("storm", "planner", "arm", "wall_s"), reused))
            f.flush()
    rows.sort(key=lambda r: (r["storm"], r["planner"], r["arm"]))
    n_runs, tag = len(rows), "past_storms"
    if args.added:
        tag = "past_storms_all"
        _write(args.out / "past_storms_added_runs.csv", rows)
        rows, facts = recorded_rows() + rows, dict(sorted({**storms(), **facts}.items()))
    per, res = summarize(rows, facts)
    if not args.added:
        _write(args.out / f"{tag}_runs.csv", rows)
    _write(args.out / f"{tag}_summary.csv", per)
    meta = {
        "experiment": "Twenty years of storms, 1997 - 2017 (DL-179, with April 2001)"
        if args.added else "Twenty years of storms, 1997 - 2017 (DL-174)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "selection_sha256": hashlib.sha256(SELECTION.read_bytes()).hexdigest(),
        "per_pass": {"margin_deg": 5.0, "guard_s": 120.0}, "stress_deg": STRESS_DEG,
        "severe_pfu": SEVERE_PFU, "n_storms": len(facts), "n_runs": n_runs,
        "n_runs_kept_from_interrupted_attempts": reused_n, **res,
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (args.out / f"{tag}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
