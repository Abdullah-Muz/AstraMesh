"""Do the storm results hold with radiation limits like those of a real satellite? (DL-200)

The limits used so far, 100 / 100 / 50 / 200 pfu, are synthetic. CALIPSO's payload was typically
switched off near 21 pfu (median of 27 events, DL-198). Here all four limits are multiplied by 1/2,
1/5 and 1/10; everything else is as in ``past_storms_comparison`` (49 storms, one seed). One fifth
(20 / 20 / 10 / 40 pfu) is the *main case*, because its middle limit is CALIPSO's.

*Replay* (default): the supervisor of every spacecraft is replayed as in ``shutdown_ceiling``. Each
case gives the best assignment that sharing could reach and the static schedule's science (B0,
exactly) with the baseline and with per-pass protection, the best assignment with the payloads off
only in danger, and every spacecraft's time off and unprotected hazard.

*Full simulations* (``--full``): B3 + timeout with the main case on every twelfth storm by date,
with both kinds of protection. They show whether the spacecraft reach the best assignment.

*Check before any result is read:* with the limits used so far, the replay gives the recorded
science of ``fleet_size`` and the recorded protected, hazard and unprotected time.

*Marks, fixed before the runs. For each of the three cases:*

 P  Per-pass protection is still better: the 95 % interval over the storms of its best assignment
    minus the baseline's lies above 0, and no spacecraft on any storm has more unprotected hazard.
 S  Sharing still wins: the interval of best assignment minus static schedule (baseline) lies
    above 0.

*For the main case also:*

 C  Coordination: in each of the 10 full simulations the science, with duplicates charged, is at
    most 0.02 of the quiet value below the best assignment, and no payload runs in a protected mode.

*Expected:* P and S are met in every case. Lower limits cost more science with either protection,
and per pass gains more than the +0.062 it has now. The advantage of sharing changes little,
because the limits keep their ratios. C is met.

    uv run python scripts/experiments/lower_limits.py --out <dir>             # replay, 49 storms
    uv run python scripts/experiments/lower_limits.py --out <dir> --full      # 10 simulations
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from itertools import pairwise, product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from fleet_size import PATTERN
from resumable import progress_line, provenance, run_jobs
from shutdown_ceiling import fixed_slots, replay, scene
from switching_cost import recorded

DIVISORS, MAIN, EVERY = (1, 2, 5, 10), 5, 12
ARMS = ("baseline", "per_pass")
EDGE_DEG = 3.0
KNOWN = ps.RECORDED.with_name("fleet_size.csv")


def config(storm: str, divisor: int, arm: str) -> dict[str, Any]:
    raw = ps.config((storm, ps.B3, arm))
    raw["scenario_id"] += f"_L{divisor}"
    if arm != "quiet":
        rp = raw["environment"]["replay"]
        if list(rp["radiation_tolerance_pfu"]) != list(PATTERN):
            raise ValueError("the recorded limits have changed")
        rp["radiation_tolerance_pfu"] = [x / divisor for x in PATTERN]
    return raw


def typical_gap(clear: np.ndarray) -> int:
    """Length of the stretch of clear track that half of all clear time lies in or below [steps]."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], clear.astype(int), [0]))))
    runs = np.sort(edges[1::2] - edges[::2])
    if not len(runs):
        return 0
    return int(runs[np.searchsorted(np.cumsum(runs), runs.sum() / 2)])


def one(storm: str, divisors: tuple[int, ...] = DIVISORS,
        warmups_s: tuple[int, ...] | None = None,
        orbit: dict[str, float] | None = None,
        arms: tuple[str, ...] = ARMS) -> list[dict[str, Any]]:  # fmt: skip
    """``warmups_s``: also repeat every case with these warm-ups (``restart_times``, DL-202).
    ``orbit``: changes to the reference orbit (``other_orbits``, DL-204); adds what is left with an
    edge ``EDGE_DEG`` nearer the equator than the model's, and the time between dangerous passes.
    ``arms``: also ``edge`` and ``zone``, per pass with an early warm-up (``early_warmup``, DL-220);
    adds the time spent warming up, in danger and in all, and how many warm-ups began."""
    from astramesh.planning.static_b0 import plan_static
    from astramesh.resources.ledgers import data_volume_mb
    from astramesh.scenarios.nominal_operations import early_warmup, replay_risks

    raw = None
    if orbit is not None:
        raw = ps.config((storm, ps.B3, "per_pass"))
        raw["reference_orbit"].update(orbit)
    sc = scene(storm, raw)
    cfg, n_t, n_sc = sc.cfg, *sc.lam.shape
    steps, ids = n_t - 1, [f"sc{j:02d}" for j in range(n_sc)]
    tasks, slots = fixed_slots(sc)
    for own in slots:  # no two slots of a spacecraft overlap: then any set of tasks fits
        at = sorted((a, b) for _, a, b in own)
        if any(y[0] < x[1] for x, y in pairwise(at)):
            raise RuntimeError(f"{storm}: observations overlap")
    prio = np.array([t.priority for t in tasks])
    fixed = plan_static(
        tasks, ids, n_steps=int(cfg.operations.min_observation_s) // sc.step_s, n_ticks=n_t,
        data_mb_per_step=data_volume_mb(1, float(sc.step_s), cfg.spacecraft.payload_data_rate_kbps),
        storage_capacity_mb=cfg.spacecraft.storage_capacity_mb,
    )  # fmt: skip
    planned = {(x.task_id, x.spacecraft) for x in fixed.assignments}

    def science(on: np.ndarray) -> tuple[int, int]:
        best, static = np.zeros(len(tasks), dtype=bool), np.zeros(len(tasks), dtype=bool)
        for j, own in enumerate(slots):
            for i, a, b in own:
                if on[a:b, j].all():
                    best[i] = True
                    static[i] |= (tasks[i].task_id, ids[j]) in planned
        return int(prio @ best), int(prio @ static)

    quiet = science(np.ones((n_t, n_sc), dtype=bool))
    issued = [sc.ser.issued_ns(x) for x in sc.t]
    max_age_s = sc.rp.forecast_max_age_s
    base: list[list[dict[str, float | None]]] = [[] for _ in ids]
    for j in range(n_sc):
        for k in range(steps):
            rad, nav, orb = replay_risks(cfg, sc.ser, sc.t[k], j)
            if rad is not None and sc.ahead[k, j] < sc.seen[k]:
                rad = 0.0
            made = issued[k]
            old = None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9
            base[j].append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                           {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
    flux, out = np.nan_to_num(sc.flux, nan=-1.0), []
    gap_s = typical_gap(sc.guard[:, 0] < sc.seen - sc.pp.margin_deg) * sc.step_s
    for d in divisors:
        danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / d) & (sc.lam[:, j] >= sc.true)
                           for j in range(n_sc)], axis=1)  # fmt: skip
        ceiling = science(~danger)[0]
        for w, arm in product(warmups_s or (0,), arms):
            own_cfg = cfg
            if arm not in ARMS and not w:
                continue  # nothing to start early
            if w:
                changes: dict[str, Any] = {"payload_warmup_s": float(w)}
                if arm not in ARMS:
                    changes["per_pass"] = sc.pp.model_copy(update={"early_warmup": arm})
                own = cfg.supervisor.model_copy(update=changes)
                own_cfg = cfg.model_copy(update={"supervisor": own})
            on, warming = np.ones((n_t, n_sc), dtype=bool), np.zeros((n_t, n_sc), dtype=bool)
            ahead = early_warmup(own_cfg, sc.lam, sc.guard)
            for j in range(n_sc):
                risks = [{**r, "radiation": None if r["radiation"] is None else r["radiation"] * d}
                         for r in base[j]]  # fmt: skip
                clear = sc.guard[:, j] < sc.seen - sc.pp.margin_deg
                early = None if ahead is None else [
                    ahead.at(k, j, sc.seen[k], sc.pp.margin_deg) for k in range(steps)]  # fmt: skip
                on[:steps, j] = replay(own_cfg, arm != "baseline", risks, clear, early,
                                       warming[:steps, j])  # fmt: skip
            best, static = science(on)

            def by_sc(x: np.ndarray) -> str:
                s = x[:steps].sum(axis=0) * float(sc.step_s)
                return json.dumps(dict(zip(ids, s.tolist(), strict=True)))

            extra: dict[str, Any] = {}
            if orbit is not None:
                wide = np.stack([(flux >= sc.rp.tolerance_pfu(j) / d)
                                 & (sc.lam[:, j] >= sc.true - EDGE_DEG)
                                 for j in range(n_sc)], axis=1)  # fmt: skip
                extra = {"unprotected_edge_s": by_sc(on & wide), "gap_s": gap_s}
            if arms != ARMS:
                began = (warming[1:steps] & ~warming[: steps - 1]).sum(axis=0)
                extra |= {"warming_s": by_sc(warming),
                          "warming_in_hazard_s": by_sc(warming & danger),
                          "warmups": json.dumps(dict(zip(ids, began.tolist(),
                                                         strict=True)))}  # fmt: skip
            out.append({"storm": storm, "divisor": d,
                        **({} if warmups_s is None else {"warmup_s": w}), "arm": arm,
                        "quiet_best": quiet[0], "quiet_static": quiet[1],
                        "best": best, "static": static,
                        "ceiling": ceiling, "protected_s": by_sc(~on), "hazard_s": by_sc(danger),
                        "unprotected_hazard_s": by_sc(on & danger), **extra})  # fmt: skip
    return out


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded results with the limits used so far."""
    with KNOWN.open(newline="") as f:
        known = {(r["storm"], r["arm"]): r for r in csv.DictReader(f)
                 if r["n"] == "4" and r["fleet"] == "pattern"}  # fmt: skip
    old = {(r["storm"], r["arm"]): r for r in recorded()}
    bad = []
    for r in rows:
        if r["divisor"] != 1:
            continue
        key = (r["storm"], r["arm"])
        for k in ("quiet_best", "quiet_static", "best", "static"):
            if float(known[key][k]) != r[k]:
                bad.append(f"{key} {k}: {r[k]} but recorded {known[key][k]}")
        for k in ("protected_s", "hazard_s", "unprotected_hazard_s"):
            if json.loads(old[key][k]) != json.loads(r[k]):
                bad.append(f"{key} {k}: {r[k]} but recorded {old[key][k]}")
    return bad


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for d in DIVISORS:
        b, p = ([at[s, d, a] for s in names] for a in ARMS)

        def kept(rs: list[dict[str, Any]], what: str, quiet: str = "quiet_best") -> list[float]:
            return [float(r[what]) / float(r[quiet]) for r in rs]

        def hours(rs: list[dict[str, Any]], what: str) -> float:
            return round(sum(sum(json.loads(r[what]).values()) for r in rs) / 3600 / len(rs), 1)

        gain = ps.interval([y - x for x, y in zip(kept(b, "best"), kept(p, "best"), strict=True)])
        more = [
            f"{x['storm']} {k}"
            for x, y in zip(b, p, strict=True)
            for k, v in json.loads(y["unprotected_hazard_s"]).items()
            if v > json.loads(x["unprotected_hazard_s"])[k]
        ]
        share = {a: ps.interval([x - y for x, y in zip(
            kept(rs, "best"), kept(rs, "static", "quiet_static"), strict=True)])
            for a, rs in zip(ARMS, (b, p), strict=True)}  # fmt: skip
        res[str(d)] = {
            "limits_pfu": [x / d for x in PATTERN],
            "kept": {"baseline": round(float(np.mean(kept(b, "best"))), 4),
                     "per_pass": round(float(np.mean(kept(p, "best"))), 4),
                     "off_only_in_danger": round(float(np.mean(kept(b, "ceiling"))), 4),
                     "static_baseline": round(float(np.mean(
                         kept(b, "static", "quiet_static"))), 4)},
            "hours_per_storm": {"danger": hours(b, "hazard_s"),
                                **{f"{w}_{a}": hours(rs, f"{k}_s")
                                   for w, k in (("off", "protected"),
                                                ("unprotected", "unprotected_hazard"))
                                   for a, rs in zip(ARMS, (b, p), strict=True)}},
            "per_pass_gain": gain, "more_unprotected": more, "sharing": share,
            "P": bool(gain["ci_lo"] > 0 and not more),
            "S": bool(share["baseline"]["ci_lo"] > 0),
        }  # fmt: skip
    return res


def full_one(job: tuple[str, str]) -> dict[str, Any]:
    storm, arm = job
    return {"storm": storm, "divisor": MAIN, "arm": arm,
            **ps.run_config(config(storm, MAIN, arm), keep_trace=False)}  # fmt: skip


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
    if args.full:
        todo = [(s, a) for s in names[:: 1 if args.storms else EVERY] for a in ARMS]
        for _, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["storm"], r["arm"]))
        ps._write(args.out / "lower_limits_full.csv", rows)
        meta = {"experiment": "Full simulations with a fifth of the limits (DL-200)", **head,
                "n_runs": len(rows)}  # fmt: skip
        (args.out / "lower_limits_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    bad = []
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded results")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["divisor"], r["arm"]))
    ps._write(args.out / "lower_limits.csv", rows)
    meta = {"experiment": "The 49 past storms with lower radiation limits (DL-200)", **head,
            "n_storms": len(names), "by_divisor": summarize(rows)}  # fmt: skip
    (args.out / "lower_limits_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
