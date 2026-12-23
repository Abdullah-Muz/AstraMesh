"""B4 fix: a status report on every mode change across the tasking modes (DL-146 item 8).

``agents.status_on_mode_change`` (B4 only, off by default): an agent sends a STATUS at
once when its mode enters or leaves the tasking modes, besides the 30 s reports. It
targets the N1 mechanism (``NEGATIVE_RESULTS.md``): hand-ons decided from a view of the
successor's mode up to one status interval old.

Four variants per job, nothing else differing: B4 as recorded, B4 + status on mode
change, B4 + re-sync (DL-122), and both. Jobs as the re-sync comparison
(``resync_comparison.py``): the development storms (seed 1; the Phase 5 and held-out
storms, arms as recorded, and the spread runs) and the two reserved test storms (seeds
1 - 3). No untouched storm exists (DL-146), so every storm here has been seen: the
results show whether the fix removes the split where it occurs, not how it does on
unseen storms. The held-out test is pre-registered for the first qualifying storm after
2026-11-01 (DL-146).

Expectations, stated before the runs (DL-146): (F1) with the status fix, fewer split
tasks at the end than B4 in total over the development jobs, and fewer lost while
available that are split; (F2) utility not below B4 in any storm pair; (F3) protection
identical in every pair; (F4) QUIET utility unchanged; (F5) no added duplicates; (F6)
bytes at most 5 % above B4 in every pair. The B4 and B4 + re-sync runs must reproduce the
recorded ``resync_runs.csv`` (configuration hash, utility and bytes; the rerun rows where
the current code gives other values, ``current_results.py``). Writes
``b4_status_runs.csv``, ``b4_status_pairs.csv``, ``b4_status_meta.json`` and
``progress.jsonl`` to ``--out``.

    uv run python scripts/experiments/b4_status_fix.py --out /tmp/b4_status
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import current_results  # noqa: E402
from negative_results import AVAILABLE, classify, mode_mask  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402
from resync_comparison import _protection_digest, _write, reserved_storms  # noqa: E402
from resync_comparison import config as resync_config  # noqa: E402
from resync_comparison import jobs as resync_jobs  # noqa: E402

RECORDED = ROOT / "docs" / "results" / "resync_runs.csv"
VARIANTS = {  # variant: (re-sync variant, status on mode change)
    "b4": ("b4", False),
    "b4_status": ("b4", True),
    "b4_resync": ("b4_resync", False),
    "b4_status_resync": ("b4_resync", True),
}
BYTES_LIMIT = 1.05  # F6
Job = tuple[str, str, str, str, int]  # (group, storm, arm, variant, seed)


def jobs() -> list[Job]:
    base = sorted({(g, s, a, seed) for g, s, a, v, seed in resync_jobs() if v != "b3"})
    return [(g, s, a, v, seed) for g, s, a, seed in base for v in VARIANTS]


def config(job: Job) -> dict[str, Any]:
    group, storm, arm, variant, seed = job
    base, status = VARIANTS[variant]
    raw = copy.deepcopy(resync_config((group, storm, arm, base, seed)))
    if status:
        raw["agents"]["status_on_mode_change"] = True
    return raw


def run_one(job: Job) -> dict[str, Any]:
    """As ``resync_comparison.run_one``, for any variant."""
    from astramesh.agents.supervisor import TASKING_MODES
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    t0 = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
    wall = time.perf_counter() - t0
    ids = sorted(run.agents)
    t_s = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64) / 1e9
    tr = run.summary["protection"]["transitions"]
    tasking = {a: mode_mask(tr[a], t_s, tuple(TASKING_MODES)) for a in ids}
    done = {g.task_id for g in run.segments if g.outcome == "completed"}
    available = sorted(t.task_id for t in run.catalog if t.task_id not in done
                       and classify([(w.spacecraft, w.first_tick, w.last_tick)
                                     for w in t.windows], tasking) == AVAILABLE[0])  # fmt: skip
    split = [tid for tid in sorted(run.agents[ids[0]]._public)
             if len({run.agents[a]._public[tid].owner for a in ids}) > 1]  # fmt: skip
    ops = run.summary["operations"]
    g, s, a, v, seed = job
    return {"group": g, "storm": s, "arm": a, "variant": v, "seed": seed,
            "config_hash": cfg.config_hash(), "utility": ops["utility"],
            "n_completed": ops["n_completed"], "n_duplicates": ops["n_duplicates"],
            "bytes_sent": run.summary["network"]["bytes_sent"],
            "messages_sent": run.summary["network"]["sent"],
            "protection_digest": _protection_digest(run),
            "completed": sorted(done), "not_done_available": available, "split": split,
            "wall_s": round(wall, 1)}  # fmt: skip


def check_recorded(rows: list[dict[str, Any]]) -> list[str]:
    rec = {(r["group"], r["storm"], r["arm"], r["variant"], int(r["seed"])): r
           for r in current_results.rows(RECORDED.name, RECORDED.parent)}  # fmt: skip
    bad = []
    for r in rows:
        x = rec.get((r["group"], r["storm"], r["arm"], r["variant"], r["seed"]))
        recorded = None if x is None else (x["config_hash"], int(x["utility"]),
                                           int(x["bytes_sent"]))  # fmt: skip
        if r["variant"] in ("b4", "b4_resync") and recorded != (
                r["config_hash"], r["utility"], r["bytes_sent"]):  # fmt: skip
            bad.append(f"{r['group']}/{r['storm']}/{r['arm']}/{r['variant']}/{r['seed']}")
    return bad


def pairs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each variant against B4 per (group, storm, arm, seed); lost-while-available
    against that storm and seed's B4 QUIET."""
    by = {(r["group"], r["storm"], r["arm"], r["variant"], r["seed"]): r for r in rows}
    out = []
    for (g, s, a, v, seed), x in sorted(by.items()):
        if v == "b4":
            continue
        b = by[(g, s, a, "b4", seed)]
        q = set(by[(g, s, "quiet", "b4", seed)]["completed"])
        row: dict[str, Any] = {"group": g, "storm": s, "arm": a, "seed": seed, "variant": v}
        for tag, y in (("b4", b), ("var", x)):
            lost = [t for t in y["not_done_available"] if t in q]
            row.update(
                {
                    f"{tag}_utility": y["utility"],
                    f"{tag}_split": len(y["split"]),
                    f"{tag}_lost_available": len(lost),
                    f"{tag}_lost_available_split": len(set(lost) & set(y["split"])),
                    f"{tag}_duplicates": y["n_duplicates"],
                    f"{tag}_bytes": y["bytes_sent"],
                }
            )
        quiet_u = by[(g, s, "quiet", "b4", seed)]["utility"]
        row["retention_change"] = round((x["utility"] - b["utility"]) / quiet_u, 6)
        row["protection_identical"] = x["protection_digest"] == b["protection_digest"]
        row["bytes_ratio"] = round(x["bytes_sent"] / b["bytes_sent"], 4)
        out.append(row)
    return out


def expectations(prs: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for variant in ("b4_status", "b4_status_resync"):
        for scope in ("test", "development"):
            sel = [p for p in prs if p["variant"] == variant
                   and (p["group"] == "test") == (scope == "test")]  # fmt: skip
            storm = [p for p in sel if p["arm"] != "quiet"]
            quiet = [p for p in sel if p["arm"] == "quiet"]
            tot = {k: sum(p[k] for p in sel) for k in
                   ("b4_split", "var_split", "b4_lost_available_split",
                    "var_lost_available_split")}  # fmt: skip
            fails = {
                "F2_utility_not_below_b4": [p for p in storm if p["var_utility"] < p["b4_utility"]],
                "F3_protection_identical": [p for p in sel if not p["protection_identical"]],
                "F4_quiet_unchanged": [p for p in quiet if p["var_utility"] != p["b4_utility"]],
                "F5_no_added_duplicates":
                    [p for p in sel if p["var_duplicates"] > p["b4_duplicates"]],
                "F6_bytes_at_most_5_percent_more":
                    [p for p in sel if p["bytes_ratio"] > BYTES_LIMIT],
            }  # fmt: skip
            res: dict[str, Any] = {
                "totals": tot,
                "F1_fewer_split": tot["var_split"] < tot["b4_split"],
                "F1_fewer_lost_available_split":
                    tot["var_lost_available_split"] < tot["b4_lost_available_split"]
                    or tot["b4_lost_available_split"] == 0,
            }  # fmt: skip
            res.update(
                {
                    k: {
                        "held": not v,
                        "failures": [f"{p['storm']}/{p['arm']}/seed{p['seed']}" for p in v],
                    }
                    for k, v in fails.items()
                }
            )
            out[f"{variant}/{scope}"] = res
    return out


def main() -> None:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=12)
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
            keys = ("group", "storm", "arm", "variant", "seed", "utility", "wall_s")
            pf.write(progress_line(r, keys, reused))
            pf.flush()
    order = {j: i for i, j in enumerate(todo)}
    rows.sort(key=lambda r: order[(r["group"], r["storm"], r["arm"], r["variant"], r["seed"])])
    bad = check_recorded(rows)
    if bad:
        raise RuntimeError(f"B4 / re-sync runs differ from the recorded ones: {bad}")
    prs = pairs(rows)
    exp = expectations(prs)
    flat = [{k: (json.dumps(v) if isinstance(v, list) else v) for k, v in r.items()
             if k not in ("completed", "not_done_available")} for r in rows]  # fmt: skip
    _write(args.out / "b4_status_runs.csv", flat)
    _write(args.out / "b4_status_pairs.csv", prs)
    git = git_state(ROOT)
    meta = {
        "experiment": "B4 status on mode change (DL-146 item 8)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "reserved_storms": sorted(reserved_storms()), "variants": VARIANTS,
        "n_runs": len(rows),
        "n_runs_kept_from_interrupted_attempts": n_reused,
        "reproduces_recorded_resync_runs": True, "expectations": exp,
        "config_hashes": {"/".join(map(str, (r["group"], r["storm"], r["arm"], r["variant"],
                                             f"seed{r['seed']}"))): r["config_hash"]
                          for r in rows},
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (args.out / "b4_status_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(exp))
    print(json.dumps({"runs": len(rows), "git_dirty": git["dirty"]}))


if __name__ == "__main__":
    main()
