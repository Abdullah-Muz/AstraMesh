"""How much of the science could any shutdown rule keep on the 49 storms? (DL-184)

No planner is run. Each spacecraft's track, observation slots and danger times are computed as the
simulator does, and the supervisor is replayed on its recorded inputs. For each case below, the best
assignment of observations to the four spacecraft is then found exactly (integer program: one
spacecraft per task, no two observations of a spacecraft at the same time). Energy, storage and
messages are left out, so each value is an upper bound.

* ``same_baseline``, ``same``: the payload is off exactly when it was in the recorded runs, with the
  baseline and with per-pass protection. The distance to the recorded result is the planner's.
* ``warned``: as per pass (same margin and guard), but the alarm is up exactly while the flux is
  over the spacecraft's limit. The distance to ``same`` is the forecast's and the dwell times'.
* ``ceiling``: off only in danger (flux over the limit and the spacecraft poleward of the modelled
  edge). No rule that never leaves a payload unprotected in danger can keep more. The distance to
  ``warned`` is the margin's.
* ``guard_only``: as ``warned`` with no margin, so that only the guard is left. Added after the
  first run, to split its largest step; not part of the reading below.
* ``ceiling_free``: as ``ceiling``, with the observation at any time in the window instead of its
  fixed slot, and without the no-overlap condition. A change of schedule, not of shutdown.

*Checks before the bounds are read* (``--check`` stops after them): with no storm the best
assignment equals the recorded quiet utility; the replayed supervisors have the recorded protected
and unprotected time for every spacecraft; no recorded utility exceeds its bound.

*Reading, set before the run:* the room left is the mean over storms of ``ceiling`` minus the
recorded per-pass retention. Below 0.02, further shutdown rules are not worth pursuing in this
model. Otherwise the largest of the three steps says where the room is.

    uv run python scripts/experiments/shutdown_ceiling.py --out <dir> [--check]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from switching_cost import recorded

BOUNDS = ("same_baseline", "same", "warned", "guard_only", "ceiling", "ceiling_free")
STEPS = {"planner": ("same", "achieved"), "warning": ("warned", "same"),
         "margin": ("ceiling", "warned")}  # fmt: skip
Slot = tuple[int, int, int]  # (task, first tick, stop tick)


def best_utility(slots: list[list[Slot]], on: np.ndarray, priority: list[int]) -> int:
    """Largest total priority. ``slots[j]``: slots of spacecraft j, ``on[:, j]``: its payload."""
    x = [(i, j, a, b) for j, own in enumerate(slots) for i, a, b in own if on[a:b, j].all()]
    if not x:
        return 0
    rows, cols, n = [], [], 0
    for i in {v[0] for v in x}:  # a task counts once
        mine = [c for c, v in enumerate(x) if v[0] == i]
        rows += [n] * len(mine)
        cols += mine
        n += 1
    for j in range(len(slots)):  # slots that share a tick: enough to look at each first tick
        for t in {a for _, k, a, _ in x if k == j}:
            mine = [c for c, (_, k, a, b) in enumerate(x) if k == j and a <= t < b]
            if len(mine) > 1:
                rows += [n] * len(mine)
                cols += mine
                n += 1
    m = csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, len(x)))
    w = np.array([priority[v[0]] for v in x], dtype=float)
    r = milp(-w, constraints=LinearConstraint(m, ub=1.0), integrality=np.ones(len(x)),
             bounds=Bounds(0, 1), options={"mip_rel_gap": 0.0})  # fmt: skip
    if not r.success:
        raise RuntimeError(r.message)
    return round(-r.fun)


def replay(cfg: Any, per_pass: bool, risks: list[dict[str, float | None]],
           clear: np.ndarray, early: list[tuple[bool, bool]] | None = None,
           warming: np.ndarray | None = None) -> np.ndarray:  # fmt: skip
    """Steps with the payload allowed, from the project's own supervisor on recorded inputs.
    ``early``: (start, hold) of an early warm-up (DL-220). ``warming`` is filled with the steps on
    which the payload warms up."""
    from dataclasses import replace

    from astramesh.agents.supervisor import Supervisor
    from astramesh.scenarios.nominal_operations import supervisor_settings

    settings = supervisor_settings(cfg)
    assert settings is not None
    sup = Supervisor(replace(settings, per_pass=per_pass))
    step = cfg.time.clock_spec().step_ns
    out = np.zeros(len(risks), dtype=bool)
    for k, r in enumerate(risks):
        sup.update(k * step, battery_fraction=1.0, critical_flags=(), risks=r,
                   forecast_enabled=True, track_clear=bool(clear[k]),
                   warmup_start=early is not None and early[k][0],
                   warmup_hold=early is not None and early[k][1])  # fmt: skip
        out[k] = sup.allows_payload()
        if warming is not None:
            warming[k] = sup.warming()
    return out


@dataclass(frozen=True)
class Scene:
    """What the simulator computes for one storm before any agent acts, on its time grid."""

    cfg: Any
    rp: Any
    pp: Any
    geo: Any
    ser: Any
    cut: Any
    t: list[int]  # Unix ns
    lam: np.ndarray  # invariant latitude [deg], by spacecraft
    ahead: np.ndarray  # its maximum over the horizon of the risk input
    guard: np.ndarray  # its maximum within the guard time
    seen: np.ndarray  # cutoff from the reading available then
    true: np.ndarray  # cutoff from the reading of that time
    flux: np.ndarray
    step_s: int


def scene(storm: str, raw: dict[str, Any] | None = None) -> Scene:
    """``raw``: another configuration of this storm (default: the recorded per-pass run)."""
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
    from astramesh.forecast.access import CutoffModel, forward_window_max
    from astramesh.forecast.replay import StormSeries
    from astramesh.scenarios.formation_dynamics import run_formation_dynamics
    from astramesh.scenarios.mission_geometry import geometry_products

    cfg = parse_scenario(raw or ps.config((storm, ps.B3, "per_pass")))
    assert isinstance(cfg, NominalOperationsScenario)
    assert cfg.environment is not None
    rp, pp = cfg.environment.replay, cfg.supervisor.per_pass
    assert rp is not None
    assert rp.access is not None
    assert pp is not None
    run = run_formation_dynamics(cfg, EventLog(), end_event=False)
    geo = geometry_products(cfg, run)
    ser = StormSeries.load(rp.series_file, rp.series_sha256)
    acc, step_s = rp.access, int(cfg.time.time_step_s)
    cut = CutoffModel(acc.quiet_cutoff_deg, acc.storm_slope_deg_per_nt, acc.max_shift_deg)
    t0 = int(cfg.time.epoch_utc.timestamp()) * 10**9
    t = [t0 + int(x) for x in run.trajectory.t_ns]
    lam = invariant_latitude_deg(geo.r_itrs, dipole_axis(decimal_year(cfg.time.epoch_utc)))
    seen = np.array([cut.cutoff_deg(ser.indices(x)[0]) for x in t])
    true = np.array([cut.cutoff_deg(ser.sym_h_truth(x)) for x in t])
    flux = np.array([np.nan if (f := ser.truth(x)) is None else f for x in t])
    ahead = forward_window_max(lam, int(acc.horizon_s) // step_s + 1)
    g = int(pp.guard_s) // step_s
    guard = np.array([lam[max(0, k - g) : k + g + 1].max(axis=0) for k in range(len(t))])
    return Scene(cfg, rp, pp, geo, ser, cut, t, lam, ahead, guard, seen, true, flux, step_s)


def fixed_slots(sc: Scene) -> tuple[list[Any], list[list[Slot]]]:
    """The tasks and, by spacecraft, the slot of each of its windows."""
    from astramesh.science.tasks import catalog_from_opportunities, observation_slot

    n_obs = int(sc.cfg.operations.min_observation_s) // sc.step_s
    tasks = catalog_from_opportunities(sc.geo.opportunities)
    slots: list[list[Slot]] = [[] for _ in range(sc.lam.shape[1])]
    for i, task in enumerate(tasks):
        for w in task.windows:
            if (sl := observation_slot(w, n_obs, len(sc.t))) is not None:
                slots[int(w.spacecraft[2:])].append((i, *sl))
    return tasks, slots


def one(storm: str) -> dict[str, Any]:
    from astramesh.scenarios.nominal_operations import replay_risks
    from astramesh.science.tasks import observation_slot

    sc_ = scene(storm)
    cfg, rp, pp, ser, t, step_s = sc_.cfg, sc_.rp, sc_.pp, sc_.ser, sc_.t, sc_.step_s
    lam, ahead, guard, seen, true, flux = (
        sc_.lam, sc_.ahead, sc_.guard, sc_.seen, sc_.true, sc_.flux)  # fmt: skip
    n_t, n_sc = lam.shape
    steps = n_t - 1  # no step after the final tick
    max_age_s = rp.forecast_max_age_s
    masks: dict[str, np.ndarray] = {b: np.ones((n_t, n_sc), dtype=bool) for b in BOUNDS}
    protected: dict[str, dict[str, float]] = {"same_baseline": {}, "same": {}}
    unprotected: dict[str, dict[str, float]] = {"same_baseline": {}, "same": {}}
    hazard_s = {}
    issued = [ser.issued_ns(x) for x in t]
    for j in range(n_sc):
        sc, limit = f"sc{j:02d}", rp.tolerance_pfu(j)
        risks: list[dict[str, float | None]] = []
        for k in range(steps):
            rad, nav, orb = replay_risks(cfg, ser, t[k], j)
            if rad is not None and ahead[k, j] < seen[k]:
                rad = 0.0
            made = issued[k]
            old = None not in (max_age_s, made) and t[k] - made > max_age_s * 1e9
            risks.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                         {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        clear = guard[:, j] < seen - pp.margin_deg
        hot = np.nan_to_num(flux, nan=-1.0) >= limit
        danger = hot & (lam[:, j] >= true)
        hazard_s[sc] = float(danger[:steps].sum()) * step_s
        for name, new in (("same_baseline", False), ("same", True)):
            ok = replay(cfg, new, risks, clear)
            masks[name][:steps, j] = ok
            protected[name][sc] = float((~ok).sum()) * step_s
            unprotected[name][sc] = float((ok & danger[:steps]).sum()) * step_s
        masks["warned"][:, j] = ~hot | clear
        masks["guard_only"][:, j] = ~hot | (guard[:, j] < seen)
        masks["ceiling"][:, j] = ~danger
    for name in ("warned", "guard_only"):
        masks[name] &= masks["ceiling"]
    n_obs = int(cfg.operations.min_observation_s) // step_s
    tasks, slots = fixed_slots(sc_)
    prio = [x.priority for x in tasks]
    free = set()
    for i, task in enumerate(tasks):
        for w in task.windows:
            if observation_slot(w, n_obs, n_t) is None:
                continue
            last = min(w.last_tick, n_t - 2) - n_obs + 1
            ok = masks["ceiling"][:, int(w.spacecraft[2:])]
            if any(ok[a : a + n_obs].all() for a in range(w.first_tick, last + 1)):
                free.add(i)
    out = {b: best_utility(slots, masks[b], prio) for b in BOUNDS[:-1]}
    return {"storm": storm, "none": best_utility(slots, np.ones((n_t, n_sc), dtype=bool), prio),
            **out, "ceiling_free": sum(prio[i] for i in free), "n_tasks": len(tasks),
            "no_truth_h": round(float(np.isnan(flux[:steps]).sum()) * step_s / 3600, 2),
            "hazard_s": hazard_s, "protected_s": protected,
            "unprotected_hazard_s": unprotected}  # fmt: skip


def problems(r: dict[str, Any], old: dict[tuple[str, str], dict[str, Any]]) -> list[str]:
    """Differences between the replay and the recorded runs of this storm."""
    s, bad = r["storm"], []
    if r["none"] != old[(s, "quiet")]["utility"]:
        bad.append(f"{s}: quiet {r['none']} but recorded {old[(s, 'quiet')]['utility']}")
    for name, arm in (("same_baseline", "baseline"), ("same", "per_pass")):
        o = old[(s, arm)]
        if r[name] < o["utility"]:
            bad.append(f"{s} {arm}: bound below the recorded utility")
        for key, mine in (("protected_s", r["protected_s"][name]), ("hazard_s", r["hazard_s"]),
                          ("unprotected_hazard_s", r["unprotected_hazard_s"][name])):  # fmt: skip
            if json.loads(o[key]) != mine:
                bad.append(f"{s} {arm}: {key} {mine} but recorded {o[key]}")
    return bad


def summarize(
    rows: list[dict[str, Any]], old: dict[tuple[str, str], dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    per = []
    for r in rows:
        q = old[(r["storm"], "quiet")]["utility"]
        a = old[(r["storm"], "per_pass")]["utility"]
        per.append({"storm": r["storm"], "quiet": q, "achieved": round(a / q, 6),
                    **{b: round(r[b] / q, 6) for b in BOUNDS},
                    "no_truth_h": r["no_truth_h"]})  # fmt: skip
    res: dict[str, Any] = {
        "mean_retention": {b: round(float(np.mean([p[b] for p in per])), 4)
                           for b in ("achieved", *BOUNDS)},
        "room": ps.interval([p["ceiling"] - p["achieved"] for p in per]),
        "steps": {k: ps.interval([p[hi] - p[lo] for p in per]) for k, (hi, lo) in STEPS.items()},
    }  # fmt: skip
    res["worth_pursuing"] = res["room"]["mean"] >= 0.02
    res["largest_step"] = max(STEPS, key=lambda k: res["steps"][k]["mean"])
    return per, res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--check", action="store_true", help="only compare with the recorded runs")
    ap.add_argument("--storms", nargs="*")
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    old = {(r["storm"], r["arm"]): r for r in recorded()}
    names = args.storms or sorted({s for s, _ in old})
    rows, bad = [], []
    with ProcessPoolExecutor(args.workers) as ex:
        for r in ex.map(one, names):
            rows.append(r)
            new = problems(r, old)
            bad += new
            print(r["storm"], new or "agrees", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded runs")
    if args.check:
        return
    per, res = summarize(rows, old)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "shutdown_ceiling.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, list(per[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(per)
    meta = {"experiment": "The most science that a shutdown rule could keep (DL-184)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "n_storms": len(per), **res}  # fmt: skip
    (args.out / "shutdown_ceiling_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
