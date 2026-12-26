"""Does sharing work still beat a static schedule with 8 and 12 spacecraft? (DL-194)

All results so far use four spacecraft, 20 km apart in one plane. Here the train is made longer;
everything else is as in ``past_storms_comparison`` (49 storms, one seed).

*What can change.* All spacecraft pass the same targets within half a minute, and one spacecraft can
observe them all. More of them therefore add no science in a quiet week. In a storm a task is lost
only if every spacecraft is off, so the number matters through the limits: the more spacecraft, the
likelier that one tolerates the flux. Coordination gets harder: the crosslink reaches 100 km, so in
a train of 8 (140 km) or 12 (220 km) the ends never hear each other and take each other for lost.

*Replay* (default): the supervisor of every spacecraft is replayed as in ``shutdown_ceiling``. For
each fleet it gives the static schedule's science (B0, exactly: its plan is fixed beforehand) and
the best assignment that sharing could reach. Three kinds of fleet:

* ``pattern``: the limits used so far, 100 / 100 / 50 / 200 pfu, repeated. The marks use this one.
* ``equal``: 100 pfu for all. ``drawn``: each limit 50, 100 or 200 pfu at random, mean over 200
  fleets that are the same for every storm and size. No mark; they show what the result rests on.

*Full simulations* (``--full``): B3 + timeout with 8 and 12 spacecraft (``pattern``) on every
twelfth storm by date, in quiet, with the baseline and with per-pass protection. They show whether
the spacecraft coordinate well enough to reach the best assignment.

*Check before any result is read:* with four spacecraft the replay gives the recorded utility of B0
in every run and of B3 + timeout in quiet, and at least that of B3 + timeout in the storms.

*Marks, fixed before the runs, for 8 and for 12 spacecraft:*

 C  Coordination: in each of the 15 full simulations the utility, with duplicates charged, is at
    most 0.02 of the quiet utility below the best assignment, and no payload runs in a protected
    mode.
 S  Sharing still wins: the 95 % interval over the 49 storms of (best assignment - static
    schedule), baseline protection, less the largest shortfall seen under C, lies above 0.

Sharing holds at a size only if both hold. *Expected:* S holds at both sizes with the advantage of
four spacecraft (+0.075) unchanged within 0.01; C holds at 8 and is open at 12; the advantage is
near 0 for equal limits and grows with the number of spacecraft for drawn ones.

    uv run python scripts/experiments/fleet_size.py --out <dir>             # replay, 49 storms
    uv run python scripts/experiments/fleet_size.py --out <dir> --full      # 30 simulations
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from resumable import progress_line, provenance, run_jobs
from shutdown_ceiling import replay, scene

SIZES, LIMITS, PATTERN = (4, 8, 12), (50.0, 100.0, 200.0), (100.0, 100.0, 50.0, 200.0)
ARMS = ("baseline", "per_pass")
N_DRAWN, DRAW_SEED, EVERY, LARGEST_GAP = 200, 194, 12, 0.02
RECORDED = (ps.RECORDED, ps.RECORDED.with_name("past_storms_added_runs.csv"))


def config(storm: str, n: int, arm: str) -> dict[str, Any]:
    raw = ps.config((storm, ps.B3, arm))
    raw["scenario_id"] += f"_N{n}"
    raw["formation"]["n_spacecraft"] = n
    if arm != "quiet":
        raw["environment"]["replay"]["radiation_tolerance_pfu"] = [
            PATTERN[k % len(PATTERN)] for k in range(n)]  # fmt: skip
    return raw


def fleets(n: int) -> dict[str, np.ndarray]:
    """Index into ``LIMITS`` for every spacecraft; ``drawn`` has one row per fleet."""
    at = np.array([LIMITS.index(PATTERN[k % len(PATTERN)]) for k in range(n)])
    rng = np.random.default_rng(DRAW_SEED)
    drawn = rng.integers(len(LIMITS), size=(N_DRAWN, max(SIZES)))[:, :n]
    return {"pattern": at[None], "equal": np.full((1, n), LIMITS.index(100.0)), "drawn": drawn}


def science(done: np.ndarray, plan: np.ndarray, priority: np.ndarray, fleet: np.ndarray
            ) -> tuple[float, float]:  # fmt: skip
    """Mean science of (best assignment, static plan) over the rows of ``fleet``.

    ``done[i, j, m]``: spacecraft j with limit m can make observation i. ``plan[i]``: the
    spacecraft that the static plan gives task i, or -1.
    """
    j = np.arange(fleet.shape[1])
    ok = done[:, j, fleet]  # task, fleet, spacecraft
    best = priority @ ok.any(axis=2)
    has = np.flatnonzero(plan >= 0)
    static = priority[has] @ ok[has, :, plan[has]]
    return float(best.mean()), float(static.mean())


def one(storm: str) -> list[dict[str, Any]]:
    from astramesh.planning.static_b0 import plan_static
    from astramesh.resources.ledgers import data_volume_mb
    from astramesh.scenarios.nominal_operations import replay_risks
    from astramesh.science.tasks import Task, catalog_from_opportunities, observation_slot

    top = max(SIZES)
    sc = scene(storm, config(storm, top, "per_pass"))
    cfg, n_t, steps = sc.cfg, len(sc.t), len(sc.t) - 1
    issued = [sc.ser.issued_ns(x) for x in sc.t]
    max_age_s = sc.rp.forecast_max_age_s
    allowed = np.zeros((len(ARMS), n_t, top, len(LIMITS)), dtype=bool)
    for m, limit in enumerate(LIMITS):
        like = PATTERN.index(limit)  # the risk of an input depends on the limit only
        base: list[dict[str, float | None]] = []
        for k in range(steps):
            rad, nav, orb = replay_risks(cfg, sc.ser, sc.t[k], like)
            made = issued[k]
            old = None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9
            base.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                        {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        for j in range(top):
            clear = sc.guard[:, j] < sc.seen - sc.pp.margin_deg
            risks = [{**r, "radiation": 0.0}
                     if r["radiation"] is not None and sc.ahead[k, j] < sc.seen[k] else r
                     for k, r in enumerate(base)]  # fmt: skip
            for a, arm in enumerate(ARMS):
                allowed[a, :steps, j, m] = replay(cfg, arm == "per_pass", risks, clear)
    n_obs = int(cfg.operations.min_observation_s) // sc.step_s
    every = catalog_from_opportunities(sc.geo.opportunities)
    mb = data_volume_mb(1, float(sc.step_s), cfg.spacecraft.payload_data_rate_kbps)
    out = []
    for n in SIZES:
        ids = [f"sc{k:02d}" for k in range(n)]
        tasks = tuple(Task(t.task_id, t.region_id, t.priority, w) for t in every
                      if (w := tuple(x for x in t.windows if x.spacecraft in ids)))  # fmt: skip
        slot = np.full((len(tasks), n, 2), -1)
        for i, t in enumerate(tasks):
            for w in t.windows:
                if (s := observation_slot(w, n_obs, n_t)) is not None:
                    slot[i, int(w.spacecraft[2:])] = s
        for j in range(n):  # no two slots of a spacecraft overlap: then any set of tasks fits
            s = sorted(map(tuple, slot[slot[:, j, 0] >= 0, j]))
            if any(b[0] < a[1] for a, b in pairwise(s)):
                raise RuntimeError(f"{storm}: observations of sc{j:02d} overlap")
        prio = np.array([t.priority for t in tasks])
        fixed = plan_static(tasks, ids, n_steps=n_obs, n_ticks=n_t, data_mb_per_step=mb,
                            storage_capacity_mb=cfg.spacecraft.storage_capacity_mb)  # fmt: skip
        plan, row = np.full(len(tasks), -1), {t.task_id: i for i, t in enumerate(tasks)}
        for x in fixed.assignments:
            plan[row[x.task_id]] = int(x.spacecraft[2:])
        quiet = np.repeat((slot[:, :, 0] >= 0)[:, :, None], len(LIMITS), axis=2)
        q = science(quiet, plan, prio, fleets(n)["pattern"])
        for a, arm in enumerate(ARMS):
            done = np.zeros((len(tasks), n, len(LIMITS)), dtype=bool)
            for i, j in np.argwhere(slot[:, :, 0] >= 0):
                done[i, j] = allowed[a, slot[i, j, 0] : slot[i, j, 1], j].all(axis=0)
            for kind, fleet in fleets(n).items():
                best, static = science(done, plan, prio, fleet)
                out.append({"storm": storm, "n": n, "fleet": kind, "arm": arm,
                            "quiet_best": int(q[0]), "quiet_static": int(q[1]),
                            "best": round(best, 3), "static": round(static, 3),
                            "n_tasks": len(tasks)})  # fmt: skip
    return out


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded runs with four spacecraft."""
    old = {}
    for path in RECORDED:
        with path.open(newline="") as f:
            old.update({(r["storm"], r["planner"], r["arm"]): int(r["utility"])
                        for r in csv.DictReader(f)})  # fmt: skip
    bad = []
    for r in rows:
        if r["n"] != 4 or r["fleet"] != "pattern":
            continue
        s, a = r["storm"], r["arm"]
        for what, mine, want in (("quiet", r["quiet_best"], old[s, ps.B3, "quiet"]),
                                 ("B0 quiet", r["quiet_static"], old[s, ps.B0, "quiet"]),
                                 (f"B0 {a}", r["static"], old[s, ps.B0, a])):  # fmt: skip
            if mine != want:
                bad.append(f"{s} {what}: {mine} but recorded {want}")
        if r["best"] < old[s, ps.B3, a]:
            bad.append(f"{s} {a}: best assignment below the recorded {old[s, ps.B3, a]}")
    return bad


def advantage(rows: list[dict[str, Any]]) -> list[float]:
    return [r["best"] / r["quiet_best"] - r["static"] / r["quiet_static"] for r in rows]


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    res: dict[str, Any] = {}
    for kind in ("pattern", "equal", "drawn"):
        for arm in ARMS:
            for n in SIZES:
                mine = [r for r in rows if (r["fleet"], r["arm"], r["n"]) == (kind, arm, n)]
                res.setdefault(kind, {}).setdefault(arm, {})[str(n)] = {
                    "best": round(float(np.mean([r["best"] / r["quiet_best"] for r in mine])), 4),
                    "static": round(float(np.mean(
                        [r["static"] / r["quiet_static"] for r in mine])), 4),
                    "advantage": ps.interval(advantage(mine)),
                }  # fmt: skip
    return res


def full_one(job: tuple[str, int, str]) -> dict[str, Any]:
    storm, n, arm = job
    run = ps.run_config(config(storm, n, arm), keep_trace=False)
    return {"storm": storm, "n": n, "arm": arm, **run}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="only compare four spacecraft")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    if args.full:
        todo = [(s, n, a) for s in names[:: 1 if args.storms else EVERY]
                for n in SIZES[1:] for a in ("quiet", *ARMS)]  # fmt: skip
        rows = []
        for _, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "n", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["storm"], r["n"], r["arm"]))
        ps._write(args.out / "fleet_size_full.csv", rows)
        meta = {
            "experiment": "Full simulations with 8 and 12 spacecraft (DL-194)",
            "git_commit": git["commit"],
            "git_dirty": git["dirty"],
            "n_runs": len(rows),
        }
        (args.out / "fleet_size_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    rows, bad = [], []
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded runs")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["n"], r["fleet"], r["arm"]))
    ps._write(args.out / "fleet_size.csv", rows)
    meta = {"experiment": "Sharing work with 4, 8 and 12 spacecraft (DL-194)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            **summarize(rows)}  # fmt: skip
    (args.out / "fleet_size_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
