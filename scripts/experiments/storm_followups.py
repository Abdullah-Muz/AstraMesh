"""B1 and B2 on the held-out storms, and H4 without the supervisor (DL-146 items 6 and 7).

Setup as the held-out comparison (``heldout_comparison``, DL-113): the six test storms,
per-spacecraft risk, tolerances 100 / 100 / 50 / 200 pfu, 20 km formation, P-B median,
seeds 1 - 3. Nothing is tuned.

* **Item 6, B1 and B2:** baseline and QUIET under B1 (centralized MILP reference, with
  privileged information) and B2 (one-shot auction). They are compared with the recorded
  B0, B3 + timeout and B4 rows of ``docs/results/heldout_runs.csv``, which are not rerun.
  Each recorded row's configuration is rebuilt here and its hash checked against the
  recorded one, so the comparison is between matched configurations.
* **Item 7, H4:** the baseline with ``supervisor.enabled: false`` under B3 + timeout and
  B4. The supervisor runs in shadow: payload, tasking and hand-ons see NOMINAL. Measured:
  payload steps executed while the shadow mode is outside the science modes, by mode and
  by the reason of the shadow's latest transition, against the recorded baseline (0 by
  the Gate P3 property), with utility and unprotected hazard.

Expectations, stated before the runs (DL-146): (E6) B1's QUIET utility is at least every
decentralized planner's QUIET utility on every storm and seed (it is a reference bound);
B2's storm retention is reported, with no direction expected. (E7) Without the supervisor,
every storm run executes more than 0 unsafe payload steps and has no protected time; with
it, 0 (recorded). Writes ``storm_followups_runs.csv``, ``storm_followups_summary.csv``,
``storm_followups_meta.json`` and ``progress.jsonl`` to ``--out``.

    uv run python scripts/experiments/storm_followups.py --out /tmp/storm_followups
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_comparison import SEEDS, held_out_storms, interval  # noqa: E402
from heldout_comparison import config as heldout_config  # noqa: E402
from protection_tuning import storm_metrics  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402

RECORDED = ROOT / "docs" / "results" / "heldout_runs.csv"
NEW_PLANNERS = ("centralized_b1", "auction_b2")
H4_PLANNERS = ("cbba_b3_timeout", "rule_b4")
RECORDED_PLANNERS = ("static_b0", "cbba_b3_timeout", "rule_b4")
Job = tuple[str, str, str, int]  # (storm, planner, arm, seed); arm: baseline, quiet, no_sup


def jobs(storms: list[str]) -> list[Job]:
    """H4 B3 runs first (slowest), then H4 B4, then B1 and B2."""
    out: list[Job] = [(st, "cbba_b3_timeout", "no_supervisor", s) for st in storms for s in SEEDS]
    out += [(st, "rule_b4", "no_supervisor", s) for st in storms for s in SEEDS]
    out += [(st, pl, arm, s) for pl in NEW_PLANNERS for st in storms
            for arm in ("baseline", "quiet") for s in SEEDS]  # fmt: skip
    return out


def config(job: Job) -> dict[str, Any]:
    storm, planner, arm, seed = job
    if arm == "no_supervisor":
        if planner not in H4_PLANNERS:
            raise ValueError(f"H4 runs B3 + timeout and B4 only: {job!r}")
        raw = heldout_config(storm, planner, "baseline", seed)
        raw["scenario_id"] = f"HELDOUT_{storm}_no_supervisor"
        raw.setdefault("supervisor", {})["enabled"] = False
        return raw
    if arm not in ("baseline", "quiet"):
        raise ValueError(f"unknown arm {arm!r}")
    if planner not in (*NEW_PLANNERS, *RECORDED_PLANNERS):
        raise ValueError(f"unknown planner {planner!r}")
    return heldout_config(storm, planner, arm, seed)


def run_one(job: Job) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    t0 = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
    storm, planner, arm, seed = job
    sh = run.summary.get("supervisor_shadow", {})
    return {
        "storm": storm, "planner": planner, "arm": arm, "seed": seed, **storm_metrics(run),
        "privileged_information": run.summary["operations"]["privileged_information"],
        "unsafe_payload_steps": sum(sh.get("unsafe_payload_steps", {}).values()),
        "unsafe_by_mode": json.dumps(_merge(sh.get("unsafe_payload_steps_by_mode", {})),
                                     sort_keys=True),
        "unsafe_by_reason": json.dumps(_merge(sh.get("unsafe_payload_steps_by_reason", {})),
                                       sort_keys=True),
        "shadow_protected_s": json.dumps(
            {a: round(m.get("PROTECTIVE", 0.0) + m.get("RECOVERY", 0.0), 1)
             for a, m in sorted(sh.get("shadow_time_in_mode_s", {}).items())}),
        "config_hash": cfg.config_hash(), "wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip


def _merge(per_sc: dict[str, dict[str, int]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for d in per_sc.values():
        for k, v in d.items():
            out[k] = out.get(k, 0) + v
    return out


def recorded_rows(storms: list[str]) -> list[dict[str, Any]]:
    """The recorded baseline and QUIET rows of B0, B3 + timeout and B4, with each
    configuration rebuilt and its hash checked (no rerun)."""
    from astramesh.core.config import parse_scenario

    with RECORDED.open() as f:
        rows = [r for r in csv.DictReader(f) if r["arm"] in ("baseline", "quiet")
                and r["storm"] in storms]  # fmt: skip
    for r in rows:
        r["seed"] = int(r["seed"])
        h = parse_scenario(config((r["storm"], r["planner"], r["arm"], r["seed"]))).config_hash()
        if h != r["config_hash"]:
            raise RuntimeError(f"rebuilt config differs from the recorded one: {r['storm']}/"
                               f"{r['planner']}/{r['arm']}/seed{r['seed']}")  # fmt: skip
        r["source"] = "recorded (heldout_runs.csv)"
    return rows


def _sum(js: str) -> float:
    return float(sum(json.loads(js).values()))


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per planner: retention (baseline / own QUIET) pooled over storms (seed means first);
    H4: unsafe steps and the changes against the recorded baseline."""
    by = {(r["storm"], r["planner"], r["arm"], int(r["seed"])): r for r in rows}
    storms = sorted({r["storm"] for r in rows})
    out: list[dict[str, Any]] = []
    for pl in (*RECORDED_PLANNERS, *NEW_PLANNERS):
        ret, quiet = [], []
        for st in storms:
            rs = [float(by[(st, pl, "baseline", s)]["utility"])
                  / float(by[(st, pl, "quiet", s)]["utility"]) for s in SEEDS]  # fmt: skip
            ret.append(sum(rs) / len(rs))
            quiet.append(sum(float(by[(st, pl, "quiet", s)]["utility"]) for s in SEEDS) / 3)
        out.append({"measure": "retention", "planner": pl, **interval(ret),
                    "per_storm": json.dumps(dict(zip(storms, [round(x, 4) for x in ret],
                                                     strict=True))),
                    "quiet_utility_per_storm": json.dumps(dict(zip(
                        storms, [round(x, 1) for x in quiet], strict=True)))})  # fmt: skip
    for pl in H4_PLANNERS:
        d_util, d_haz, unsafe = [], [], []
        for st in storms:
            du, dh, us = [], [], []
            for s in SEEDS:
                n, b = by[(st, pl, "no_supervisor", s)], by[(st, pl, "baseline", s)]
                q = float(by[(st, pl, "quiet", s)]["utility"])
                du.append((float(n["utility"]) - float(b["utility"])) / q)
                dh.append(_sum(n["unprotected_hazard_s"]) - _sum(b["unprotected_hazard_s"]))
                us.append(float(n["unsafe_payload_steps"]))
            d_util.append(sum(du) / 3)
            d_haz.append(sum(dh) / 3)
            unsafe.append(sum(us) / 3)
        for name, vals in (("h4_retention_change", d_util),
                           ("h4_extra_unprotected_hazard_s", d_haz),
                           ("h4_unsafe_payload_steps", unsafe)):  # fmt: skip
            out.append({"measure": name, "planner": pl, **interval(vals),
                        "per_storm": json.dumps(dict(zip(storms, [round(x, 4) for x in vals],
                                                         strict=True)))})  # fmt: skip
    return out


def expectations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by = {(r["storm"], r["planner"], r["arm"], int(r["seed"])): r for r in rows}
    storms = sorted({r["storm"] for r in rows})
    e6 = [f"{st}/seed{s}/{pl}" for st in storms for s in SEEDS
          for pl in ("auction_b2", *RECORDED_PLANNERS)
          if float(by[(st, pl, "quiet", s)]["utility"])
          > float(by[(st, "centralized_b1", "quiet", s)]["utility"])]  # fmt: skip
    nosup = [r for r in rows if r["arm"] == "no_supervisor"]
    e7a = [f"{r['storm']}/{r['planner']}/seed{r['seed']}" for r in nosup
           if float(r["unsafe_payload_steps"]) <= 0 or _sum(r["protected_s"]) > 0]  # fmt: skip
    e7b = [f"{r['storm']}/{r['planner']}/seed{r['seed']}" for r in rows
           if r["arm"] == "baseline" and r["planner"] in H4_PLANNERS
           and int(float(r["payload_steps_in_protected_modes"])) != 0]  # fmt: skip
    return {
        "E6_b1_quiet_at_least_every_other_planner": {"held": not e6, "failures": e6},
        "E7_without_supervisor_unsafe_steps_and_no_protection": {"held": not e7a,
                                                                 "failures": e7a},
        "E7_with_supervisor_zero_protected_payload_steps": {"held": not e7b, "failures": e7b},
    }  # fmt: skip


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    keys: list[str] = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--storms", nargs="*", default=None, help="default: all six test storms")
    args = ap.parse_args()
    storms = sorted(args.storms or held_out_storms())
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    rec = recorded_rows(storms)
    todo = jobs(storms)
    new: list[dict[str, Any]] = []
    n_reused = 0
    prov = provenance(ROOT, Path(__file__))
    with (args.out / "progress.jsonl").open("w") as pf:
        for _, r, reused in run_jobs(run_one, todo, args.out, args.workers, prov):
            n_reused += reused
            r["source"] = "this run"
            new.append(r)
            keys = ("storm", "planner", "arm", "seed", "utility", "wall_s")
            pf.write(progress_line(r, keys, reused))
            pf.flush()
    order = {j: i for i, j in enumerate(todo)}
    new.sort(key=lambda r: order[(r["storm"], r["planner"], r["arm"], r["seed"])])
    rows = new + rec
    _write(args.out / "storm_followups_runs.csv", new)
    _write(args.out / "storm_followups_summary.csv", summarize(rows))
    exp = expectations(rows)
    git = git_state(ROOT)
    meta = {
        "experiment": "B1 and B2 on the held-out storms; H4 without the supervisor (DL-146)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "recorded_rows": str(RECORDED.relative_to(ROOT)),
        "recorded_rows_sha256": hashlib.sha256(RECORDED.read_bytes()).hexdigest(),
        "storms": storms, "seeds": list(SEEDS), "n_new_runs": len(new),
        "n_runs_kept_from_interrupted_attempts": n_reused,
        "n_recorded_rows_used": len(rec), "expectations": exp,
        "config_hashes": {f"{r['storm']}/{r['planner']}/{r['arm']}/seed{r['seed']}":
                          r["config_hash"] for r in new},
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (args.out / "storm_followups_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(exp))
    print(json.dumps({"runs": len(new), "git_dirty": git["dirty"]}))


if __name__ == "__main__":
    main()
