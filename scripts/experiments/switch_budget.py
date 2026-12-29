"""How many switch-ons does per-pass protection need? (DL-222)

Per-pass protection switches a payload on for every stretch of clear track during an alarm, about a
hundred times per spacecraft and storm, against a few with the baseline. That is free in the model
but wears a real payload. Two questions, with a fifth of the limits (DL-200):

*Needed* (``--full``). A payload that observes nothing in a stretch could have stayed off. The five
recorded per-pass simulations (B3 + timeout, no warm-up) are repeated and every switch-on is checked
for an observation before the next switch-off. Leaving out the others changes no science.

*Budget* (default). On the 49 past storms, the most science that sharing could reach if every
spacecraft may switch on at most 1, 2, 4 or 8 times a day (24 h from the start of the storm window),
with an instant restart and with a warm-up of 15 min. The stretches to use are chosen by an integer
program that knows the whole storm, so this is an upper bound for any rule. Also the fewest
switch-ons that keep all of the science. A payload that is on at the start of the window has not
been switched on. The baseline has no budget.

*Check before any result is read:* without a budget, the science is the recorded best assignment of
``restart_times``; the simulations have the recorded utility of ``lower_limits``.

*Marks, fixed before the runs:*

 N  In the five simulations together, at most 25 % of the switch-ons are followed by an observation.
 B  With 8 switch-ons a day and an instant restart, the mean gain over the baseline is at least 0.9
    of the gain without a budget.

*Reported without a mark:* the smallest budget with a useful gain (at least 0.02, interval above 0),
the fewest switch-ons that keep everything, and the switch-ons per storm and per year.

*Known beforehand:* DL-221 counted 9 554 possible observations in 19 482 clear stretches, over four
spacecraft that mostly see the same targets, so N is likely. *Expected:* both marks are met; 10 to
20 % of the switch-ons are needed; 4 a day keep 0.6 to 0.8 of the gain, and 2 a day are still
useful.

    uv run python scripts/experiments/switch_budget.py --out <dir>             # 49 storms
    uv run python scripts/experiments/switch_budget.py --out <dir> --full      # 5 simulations
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import past_storms_comparison as ps
import restart_times as rt
from resumable import progress_line, provenance, run_jobs
from shutdown_ceiling import fixed_slots, replay, scene

WARMUPS_MIN, BUDGETS = (0, 15), (1, 2, 4, 8)
NEEDED, KEEP, MARKED = 0.25, 0.9, 8
Run = tuple[int, int, int]  # spacecraft, first step, end (exclusive)


def runs(on: np.ndarray) -> list[Run]:
    """Every stretch with the payload on, by spacecraft."""
    out = []
    for j in range(on.shape[1]):
        e = np.flatnonzero(np.diff(np.concatenate(([0], on[:, j].astype(int), [0]))))
        out += [(j, int(a), int(b)) for a, b in zip(e[::2], e[1::2], strict=True)]
    return out


def holders(stretches: list[Run], slots: list[list[tuple[int, int, int]]]) -> dict[int, list[int]]:
    """For every task that can be observed, the stretches in which it can."""
    out: dict[int, list[int]] = {}
    for r, (j, a, b) in enumerate(stretches):
        for i, x, y in slots[j]:
            if a <= x and y <= b and r not in out.setdefault(i, []):
                out[i].append(r)
    return {i: rs for i, rs in out.items() if rs}


def choose(stretches: list[Run], where: dict[int, list[int]], prio: list[int], budget: int | None,
           per_day: int) -> tuple[int, int]:  # fmt: skip
    """(science, switch-ons). With a budget the most science; without one all of the science with
    the fewest switch-ons."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    n, tasks = len(stretches), sorted(where)
    if not tasks:
        return 0, 0
    paid = np.array([a > 0 for _, a, _ in stretches], dtype=float)
    rows, cols, vals = [], [], []
    for q, i in enumerate(tasks):  # a task needs one of its stretches
        rows += [q] * (len(where[i]) + 1)
        cols += [*where[i], n + q]
        vals += [1.0] * len(where[i]) + [-1.0]
    lo, hi = [0.0] * len(tasks), [np.inf] * len(tasks)
    if budget is not None:
        groups: dict[tuple[int, int], list[int]] = {}
        for r, (j, a, _) in enumerate(stretches):
            if paid[r]:
                groups.setdefault((j, a // per_day), []).append(r)
        for q, rs in enumerate(groups.values(), len(tasks)):
            rows += [q] * len(rs)
            cols += rs
            vals += [1.0] * len(rs)
        lo += [0.0] * len(groups)
        hi += [float(budget)] * len(groups)
    m = coo_matrix((vals, (rows, cols)), shape=(len(lo), n + len(tasks)))
    worth = np.array([prio[i] for i in tasks], dtype=float)
    cost = np.concatenate((paid, np.zeros(len(tasks)))) if budget is None else (
        np.concatenate((np.zeros(n), -worth)))  # fmt: skip
    must = np.concatenate((np.zeros(n), np.full(len(tasks), float(budget is None))))
    res = milp(cost, constraints=LinearConstraint(m.tocsr(), lo, hi), bounds=Bounds(must, 1.0),
               integrality=np.concatenate((np.ones(n), np.zeros(len(tasks)))),
               options={"mip_rel_gap": 0.0})  # fmt: skip
    if not res.success:
        raise RuntimeError(res.message)
    used = round(float(paid @ np.round(res.x[:n])))
    return (round(float(worth.sum())), used) if budget is None else (round(-res.fun), used)


def payload_on(storm: str, arm: str, warmup_min: int, sc: Any = None) -> tuple[Any, np.ndarray]:
    """The scene of a storm and the steps on which each payload may observe, a fifth of the
    limits."""
    from astramesh.scenarios.nominal_operations import replay_risks

    sc = sc or scene(storm)
    n_t, n_sc = sc.lam.shape
    steps, max_age_s = n_t - 1, sc.rp.forecast_max_age_s
    own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * warmup_min})
    cfg = sc.cfg.model_copy(update={"supervisor": own})
    on = np.ones((steps, n_sc), dtype=bool)  # no step after the final tick
    for j in range(n_sc):
        risks: list[dict[str, float | None]] = []
        for k in range(steps):
            rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
            if rad is not None:
                rad = 0.0 if sc.ahead[k, j] < sc.seen[k] else rad * ll.MAIN
            made = sc.ser.issued_ns(sc.t[k])
            old = None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9
            risks.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                         {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        clear = sc.guard[:, j] < sc.seen - sc.pp.margin_deg
        on[:, j] = replay(cfg, arm == "per_pass", risks, clear)
    return sc, on


def one(storm: str) -> list[dict[str, Any]]:
    sc, out = scene(storm), []
    tasks, slots = fixed_slots(sc)
    prio, per_day = [t.priority for t in tasks], 86400 // sc.step_s
    for w in WARMUPS_MIN:
        for arm in ll.ARMS:
            stretches = runs(payload_on(storm, arm, w, sc)[1])
            where = holders(stretches, slots)
            best, fewest = choose(stretches, where, prio, None, per_day)
            row: dict[str, Any] = {
                "storm": storm, "warmup_s": 60 * w, "arm": arm, "budget_per_day": "",
                "best": best, "switch_ons": sum(a > 0 for _, a, _ in stretches),
                "fewest_for_best": fewest,
            }  # fmt: skip
            out.append(row)
            if arm != "per_pass":
                continue
            for b in BUDGETS:
                got, used = choose(stretches, where, prio, b, per_day)
                out.append({**row, "budget_per_day": b, "best": got, "switch_ons": used,
                            "fewest_for_best": ""})  # fmt: skip
    return out


def full_one(storm: str) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(ll.config(storm, ll.MAIN, "per_pass"))
    assert isinstance(cfg, NominalOperationsScenario)
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(), keep_trace=False)
    stretches = runs(payload_on(storm, "per_pass", 0)[1])
    seen = set()
    for g in run.segments:
        j = int(g.spacecraft[2:])
        hit = [r for r, (i, a, b) in enumerate(stretches) if i == j and a <= g.start_tick < b]
        if len(hit) != 1:
            raise RuntimeError(f"{storm}: an observation outside the replay's clear stretches")
        seen.add(hit[0])
    paid = [r for r, (_, a, _) in enumerate(stretches) if a > 0]
    return {"storm": storm, "utility": run.summary["operations"]["utility"],
            "n_segments": len(run.segments), "switch_ons": len(paid),
            "with_observation": sum(r in seen for r in paid),
            "config_hash": cfg.config_hash()}  # fmt: skip


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded best assignments."""
    known = {(r["storm"], int(r["warmup_s"]), r["arm"]): int(r["best"])
             for r in rt._table("restart_times.csv") if int(r["divisor"]) == ll.MAIN}  # fmt: skip
    keys = [(r["storm"], int(r["warmup_s"]), r["arm"]) for r in rows if r["budget_per_day"] == ""]
    got = [int(r["best"]) for r in rows if r["budget_per_day"] == ""]
    return [f"{k}: {g} but recorded {known[k]}" for k, g in zip(keys, got, strict=True)
            if g != known[k]]  # fmt: skip


def full_problems(rows: list[dict[str, Any]]) -> list[str]:
    known = {r["storm"]: r for r in rt._table("lower_limits_full.csv") if r["arm"] == "per_pass"}
    return [f"{r['storm']} {k}: {r[k]} but recorded {known[r['storm']][k]}" for r in rows
            for k in ("utility", "config_hash") if str(r[k]) != known[r["storm"]][k]]  # fmt: skip


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["arm"], str(r["budget_per_day"])): r
          for r in rows}  # fmt: skip
    quiet = {r["storm"]: int(r["quiet_best"]) for r in rt._table("restart_times.csv")}
    names, res = sorted({r["storm"] for r in rows}), {}

    def mean(w: int, arm: str, b: str, what: str) -> float:
        return float(np.mean([int(at[s, w, arm, b][what]) for s in names]))

    for w in WARMUPS_MIN:
        by = {}
        for b in ("", *map(str, BUDGETS)):
            gain = ps.interval([(int(at[s, w, "per_pass", b]["best"])
                                 - int(at[s, w, "baseline", ""]["best"])) / quiet[s]
                                for s in names])  # fmt: skip
            by[b or "none"] = {
                "gain": gain, "useful": bool(gain["ci_lo"] > 0 and gain["mean"] >= rt.USEFUL),
                "switch_ons_per_spacecraft": round(mean(w, "per_pass", b, "switch_ons") / 4, 1),
            }  # fmt: skip
        for v in by.values():
            v["share_of_gain"] = round(v["gain"]["mean"] / by["none"]["gain"]["mean"], 3)
        year: dict[str, float] = {}
        for s in names:
            year[s[:4]] = year.get(s[:4], 0) + int(at[s, w, "per_pass", ""]["switch_ons"]) / 4
        res[str(w)] = {
            "by_budget": by,
            "baseline_switch_ons_per_spacecraft":
                round(mean(w, "baseline", "", "switch_ons") / 4, 1),
            "fewest_for_best_per_spacecraft":
                round(mean(w, "per_pass", "", "fewest_for_best") / 4, 1),
            "smallest_useful_budget": next((b for b in BUDGETS if by[str(b)]["useful"]), None),
            "worst_year_switch_ons": max((round(v, 1), y) for y, v in year.items()),
        }  # fmt: skip
    res["B"] = res["0"]["by_budget"][str(MARKED)]["share_of_gain"] >= KEEP
    return res


def summarize_full(rows: list[dict[str, Any]]) -> dict[str, Any]:
    share = sum(int(r["with_observation"]) for r in rows) / sum(int(r["switch_ons"]) for r in rows)
    return {"share_with_observation": round(share, 4), "N": share <= NEEDED}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="only compare with the recorded results")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows: list[dict[str, Any]] = []
    bad: list[str] = []
    if args.full:
        names = names if args.storms else names[:: ll.EVERY]
        for _, r, reused in run_jobs(full_one, names, args.out / "full", args.workers, prov):
            rows.append(r)
            bad += full_problems([r])
            print(progress_line(r, ("storm", "utility"), reused), end="", flush=True)
    else:
        for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
            rows += got
            bad += problems(got)
            print(s, problems(got) or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded results: {bad[:3]}")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r.get("warmup_s", 0), r.get("arm", ""),
                             str(r.get("budget_per_day", ""))))  # fmt: skip
    name = "switch_budget_full" if args.full else "switch_budget"
    ps._write(args.out / f"{name}.csv", rows)
    meta = {"experiment": "Switch-ons of per-pass protection (DL-222)", **head,
            "n_storms": len(names),
            **(summarize_full(rows) if args.full else summarize(rows))}  # fmt: skip
    (args.out / f"{name}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
