"""The South Atlantic belt and the polar edge with radiation limits like a real one's (DL-209).

With a fifth of the limits (20 / 20 / 10 / 40 pfu, DL-200) per-pass protection keeps 0.13 more of
the science. Two things were not known at these limits: what the radiation belt over the Atlantic
does to that, and whether the region where work is allowed is free of radiation. The checks against
polar satellites stopped at 50 pfu (DL-180), and near the belt one failed (DL-191).

*Science.* The supervisor is replayed on the 49 storms as in ``restart_times``. A payload is also
off whenever the belt map reaches its limit within 120 s, as in ``belt_study``, in every arm and in
the quiet week. With a warm-up it is off for that long after each crossing too. Two strengths: the
map (an upper value) and 0.3 of it.

*Safety.* The six polar satellites during 44 of the storms, at 10, 20 and 40 pfu: near the belt as
in ``belt_study``, everywhere else as in ``polar_cutoff_check``. Rule, margin, guard and map are
unchanged.

*Check before any result is read:* without the belt the replay gives the rows of ``restart_times``,
and at 50 pfu the satellites give the rows of the three recorded files.

*Marks, fixed before the runs:*

 W  With the belt closed for both, per pass keeps more science: the 95 % interval of its gain lies
    above 0 at both strengths, without a warm-up and with 15 min.
 A  Near the belt: of the time measured at or above each limit, at most 1 % lies where work is
    allowed, and at most 5 % on any storm with 1 h of it. Every count is taken as radiation,
    electrons too.
 E  Everywhere else: the same two shares, with DL-180's treatment (counts that only electrons can
    explain are left out; the shares with them are reported).
 C  (``--full``) In each of ten full simulations with the belt and no warm-up, no observation lies
    over the limit, the closed time is the replay's, and the science is at most 0.02 of the quiet
    value below the best assignment.

*Reported without a mark:* A without the electron counts; whether the gain is at least 0.02; and,
for the hours in which the simulator ran, how much danger near the belt each kind of protection
would have met. The conventional one is off while the alarm holds and on again after it, also where
electrons remain; per pass adds the cleared part of the orbit during the alarm.

*Expected:* W, E and C are met, with a gain near 0.12 without a warm-up and 0.05 at 15 min. **A is
expected to fail,** at least at 10 and 20 pfu: it failed at 50 pfu because of trapped electrons that
the map does not have, and a lower limit counts more of them. No rule for them is proposed here,
because that would be tuning on the test data.

    uv run python scripts/experiments/low_limit_belt.py --out <dir>             # 49 storms
    uv run python scripts/experiments/low_limit_belt.py --out <dir> --full      # 10 simulations
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_electrons as el
import belt_full_runs as bf
import belt_study as bs
import lower_limits as ll
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import restart_times as rt
import shutdown_ceiling as ceiling
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import BeltAtHeight, BeltMap, Field, track_flux, widened

STRENGTHS = {"none": 0.0, "map": 1.0, "map_x0.3": 0.3}
WARMUPS_MIN, MARKED_MIN = (0, 5, 15), (0, 15)
LIMITS_PFU, KNOWN_PFU = (10.0, 20.0, 40.0), 50.0
OF_LIMIT = {10.0: 2, 20.0: 0, 40.0: 3}  # a spacecraft with that limit
LARGEST_GAP = 0.02
Array = np.ndarray


def held(off: Array, n: int) -> Array:
    """True where ``off`` holds now or did within the last ``n`` samples, along the first axis."""
    out = off.copy()
    for k in range(1, n + 1):
        out[k:] |= off[:-k]
    return out


def science(sc: Any) -> tuple[list[dict[str, Any]], Array]:
    """Rows by belt, warm-up and arm, and the steps at which the conventional shutdown works."""
    from astramesh.scenarios.nominal_operations import replay_risks

    n_t, n_sc = sc.lam.shape
    steps, ids = n_t - 1, [f"sc{j:02d}" for j in range(n_sc)]
    limits = np.array([sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(n_sc)])
    field = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    belt = track_flux(BeltMap.load(mk.OUT), field, sc.geo.r_itrs)
    danger = (np.nan_to_num(sc.flux, nan=-1.0)[:, None] >= limits) & (sc.lam >= sc.true[:, None])
    risks: list[list[dict[str, float | None]]] = [[] for _ in ids]
    for j, k in product(range(n_sc), range(steps)):
        rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
        rad = None if rad is None else 0.0 if sc.ahead[k, j] < sc.seen[k] else rad * ll.MAIN
        made, age = sc.ser.issued_ns(sc.t[k]), sc.rp.forecast_max_age_s
        old = None not in (age, made) and sc.t[k] - made > age * 1e9
        risks[j].append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                        {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
    clear = sc.guard < (sc.seen - sc.pp.margin_deg)[:, None]
    tasks, slots = ceiling.fixed_slots(sc)
    prio = [x.priority for x in tasks]
    quiet = ceiling.best_utility(slots, np.ones((n_t, n_sc), dtype=bool), prio)

    def by_sc(x: Array) -> str:
        s = x[:steps].sum(axis=0) * float(sc.step_s)
        return json.dumps(dict(zip(ids, s.tolist(), strict=True)))

    rows, works = [], np.zeros((n_t, n_sc), dtype=bool)
    for m in WARMUPS_MIN:
        own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * m})
        cfg = sc.cfg.model_copy(update={"supervisor": own}) if m else sc.cfg
        on = {"quiet": np.ones((n_t, n_sc), dtype=bool)}
        for a in ll.ARMS:
            on[a] = np.ones((n_t, n_sc), dtype=bool)
            for j in range(n_sc):
                on[a][:steps, j] = ceiling.replay(cfg, a == "per_pass", risks[j], clear[:, j])
        if m == 0:
            works = on["baseline"]
        for name, x in STRENGTHS.items():
            zone = widened(belt * x >= limits, int(bs.GUARD_S) // sc.step_s)
            shut = held(zone, 60 * m // sc.step_s)
            for a, free in on.items():
                ok = free & ~shut
                rows.append({
                    "belt": name, "warmup_s": 60 * m, "arm": a, "quiet_best": quiet,
                    "best": ceiling.best_utility(slots, ok, prio), "protected_s": by_sc(~ok),
                    "hazard_s": by_sc(danger), "unprotected_hazard_s": by_sc(ok & danger),
                    "belt_closed_s": by_sc(zone),
                })  # fmt: skip
    return rows, works


def satellites(storm: dict[str, Any], files: list[str], sc: Any, works: Array
               ) -> list[dict[str, Any]]:  # fmt: skip
    """Measured danger [s] near the belt and elsewhere, and its parts where work is allowed."""
    from astramesh.forecast.replay import StormSeries

    limits = (*LIMITS_PFU, KNOWN_PFU)
    polar.LIMITS_PFU = limits  # read by the two functions called here; restored below
    try:
        ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
        edge, _ = polar.study(storm["name"], ser, [polar.RAW / f for f in files])
        near = {r["limit_pfu"]: r for r in el.one((storm, files))}
    finally:
        polar.LIMITS_PFU = (50.0, 100.0, 200.0)
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt = BeltMap.load(mk.OUT)
    met = {(lim, k): 0.0 for lim in LIMITS_PFU for k in ("danger", "conventional", "per_pass")}
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(mk.read(polar.RAW / f))
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        free = polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG)
        told = BeltAtHeight.build(field, mk.HEIGHT_KM[sat]).flux(belt, d["lat"], d["lon"])
        i = np.floor((d["t"] - sc.t[0] / 1e9) / sc.step_s).astype(np.int64)
        ran = (i >= 0) & (i < len(sc.t) - 1)
        i = np.clip(i, 0, len(sc.t) - 2)
        box, pfu = mk.belt_samples(d) & ran, mk.upper_flux(d)
        for lim in LIMITS_PFU:
            zone = widened(told >= lim, int(bs.GUARD_S // polar.SAMPLE_S) + 1)
            hot, usual = box & (pfu >= lim), works[i, OF_LIMIT[lim]]
            for k, v in (("danger", hot), ("conventional", hot & usual & ~zone),
                         ("per_pass", hot & (usual | free) & ~zone)):  # fmt: skip
                met[lim, k] += float(v.sum()) * polar.SAMPLE_S
    out = []
    for lim in limits:
        k = f"_{lim:.0f}"
        out.append({
            "storm": storm["name"], "limit_pfu": lim,
            "belt_danger_s": near[lim]["danger_s_none"],
            "belt_allowed_s": near[lim]["allowed_s_none"],
            "belt_danger_no_electrons_s": near[lim]["danger_s_dl180"],
            "belt_allowed_no_electrons_s": near[lim]["allowed_s_dl180"],
            "edge_danger_s": edge["danger" + k], "edge_allowed_s": edge["cleared_m5" + k],
            "edge_danger_with_electrons_s": edge["danger_with_electrons" + k],
            "edge_allowed_with_electrons_s": edge["cleared_with_electrons" + k],
            **{f"met_{x}_s": met.get((lim, x), "") for x in ("danger", "conventional",
                                                             "per_pass")},
        })  # fmt: skip
    return out


def one(storm: str) -> dict[str, Any]:
    sc = ceiling.scene(storm)
    rows, works = science(sc)
    files = pinned_files().get(storm, [])
    facts = {s["name"]: s for s in polar.test_storms()}
    sat = satellites(facts[storm], files, sc, works) if files else []
    return {"rows": [{"storm": storm, **r} for r in rows], "polar": sat}


def pinned_files() -> dict[str, list[str]]:
    files: dict[str, list[str]] = {}
    with polar.PINS.open(newline="") as f:
        for p in csv.DictReader(f):
            files.setdefault(p["storm"], []).append(p["file"].rsplit("/", 1)[1])
    return files


def problems(rows: list[dict[str, Any]], sat: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded files: the replay without the belt, and 50 pfu."""
    known = {(r["storm"], r["warmup_s"], r["arm"]): r for r in rt._table("restart_times.csv")
             if int(r["divisor"]) == ll.MAIN}  # fmt: skip
    bad = []
    for r in rows:
        if r["belt"] == "none" and r["arm"] != "quiet":
            k = known[r["storm"], str(r["warmup_s"]), r["arm"]]
            bad += [f"{r['storm']} {r['warmup_s']} {r['arm']} {x}: {r[x]} but recorded {k[x]}"
                    for x in ("quiet_best", "best", *rt.SECONDS) if str(r[x]) != k[x]]  # fmt: skip
    edge = {r["storm"]: r for r in rt._table("polar_check_storms.csv")}
    near, bare = ({r["storm"]: r for r in rt._table(f) if float(r["limit_pfu"]) == KNOWN_PFU}
                  for f in ("belt_electrons.csv", "belt_study_polar.csv"))  # fmt: skip
    for r in sat:
        if r["limit_pfu"] == KNOWN_PFU:
            s = r["storm"]
            old = {"belt_danger_s": bare[s]["danger_s"], "belt_allowed_s": bare[s]["allowed_s"],
                   "belt_allowed_no_electrons_s": near[s]["allowed_s_dl180"],
                   "edge_danger_s": edge[s]["danger_50"],
                   "edge_allowed_s": edge[s]["cleared_m5_50"]}  # fmt: skip
            bad += [f"{s} {k}: {r[k]} but recorded {v}" for k, v in old.items()
                    if float(v) != float(r[k])]  # fmt: skip
    return bad


def shares(sat: list[dict[str, Any]], danger: str, allowed: str) -> dict[str, Any]:
    """The two shares of mark A or E, by limit."""
    res: dict[str, Any] = {}
    for lim in LIMITS_PFU:
        mine = [r for r in sat if float(r["limit_pfu"]) == lim]
        d, a = (sum(float(r[k]) for r in mine) for k in (danger, allowed))
        long = {r["storm"]: float(r[allowed]) / float(r[danger]) for r in mine
                if float(r[danger]) >= polar.MIN_STORM_H * 3600}  # fmt: skip
        over = sorted(s for s, v in long.items() if v > polar.SHARE_STORM)
        worst = max(long, key=lambda s: long[s]) if long else ""
        res[f"{lim:.0f}"] = {
            "danger_h": round(d / 3600, 1), "allowed_s": a, "share": round(a / d, 5) if d else 0.0,
            "storms_with_1h": len(long), "worst_storm": worst,
            "worst_share": round(long.get(worst, 0.0), 5), "storms_above_5_percent": over,
            "passed": bool(d == 0 or (a / d <= polar.SHARE_ALL and not over)),
        }  # fmt: skip
    return res


def summarize(rows: list[dict[str, Any]], sat: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], r["belt"], int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for b, m in product(STRENGTHS, WARMUPS_MIN):
        kept = {a: [int(at[s, b, m, a]["best"]) / int(at[s, b, m, a]["quiet_best"]) for s in names]
                for a in ("quiet", *ll.ARMS)}  # fmt: skip
        diff = [y - x for x, y in zip(kept["baseline"], kept["per_pass"], strict=True)]
        gain = ps.interval(diff)
        closed = [sum(json.loads(at[s, b, m, "quiet"]["belt_closed_s"]).values()) for s in names]
        res[f"{b}|{m}"] = {
            **{f"kept_{a}": round(float(np.mean(v)), 4) for a, v in kept.items()}, "gain": gain,
            "storms_better": sum(x > 0 for x in diff), "storms_worse": sum(x < 0 for x in diff),
            "belt_closed_h_per_storm": round(float(np.mean(closed)) / 3600, 2),
            "better": bool(gain["ci_lo"] > 0),
            "useful": bool(gain["ci_lo"] > 0 and np.mean(diff) >= rt.USEFUL),
        }  # fmt: skip
    near = shares(sat, "belt_danger_s", "belt_allowed_s")
    edge = shares(sat, "edge_danger_s", "edge_allowed_s")
    met = {}
    for lim in LIMITS_PFU:
        mine = [r for r in sat if float(r["limit_pfu"]) == lim]
        met[f"{lim:.0f}"] = {f"{k}_s": sum(float(r[f"met_{k}_s"]) for r in mine)
                             for k in ("danger", "conventional", "per_pass")}  # fmt: skip
    marks = {"W": all(res[f"{b}|{m}"]["better"] for b in list(STRENGTHS)[1:] for m in MARKED_MIN),
             "A": all(v["passed"] for v in near.values()),
             "E": all(v["passed"] for v in edge.values())}  # fmt: skip
    return {
        "marks": marks, "science": res, "near_the_belt": near, "elsewhere": edge,
        "near_the_belt_no_electrons": shares(sat, "belt_danger_no_electrons_s",
                                             "belt_allowed_no_electrons_s"),
        "elsewhere_with_electrons": shares(sat, "edge_danger_with_electrons_s",
                                           "edge_allowed_with_electrons_s"),
        "met_near_the_belt": met,
    }  # fmt: skip


def full_jobs() -> list[tuple[str, str]]:
    return [(s, a) for s in sorted(bs.ps.storms() | bs.ps.storms(ps.ADDED))[:: ll.EVERY]
            for a in ll.ARMS]  # fmt: skip


def full_config(storm: str, arm: str) -> dict[str, Any]:
    raw = ll.config(storm, ll.MAIN, arm)
    raw["scenario_id"] += "_belt"
    raw["environment"]["radiation_belt"] = {}
    return raw


def full_one(job: tuple[str, str]) -> dict[str, Any]:
    return bf.one(job, full_config(*job))


def compared(rows: list[dict[str, Any]], table: list[dict[str, str]]) -> list[dict[str, Any]]:
    """The full runs beside the replay, and mark C for each."""
    at = {(r["storm"], r["arm"]): r for r in table if r["belt"] == "map" and r["warmup_s"] == "0"}
    out = []
    for r in rows:
        k = at[r["storm"], r["arm"]]
        gap = (int(k["best"]) - int(r["utility"])) / int(k["quiet_best"])
        closed = sum(json.loads(k["belt_closed_s"]).values()) / 3600
        good = (float(r["observed_over_limit_s"]) == 0 and 0 <= gap <= LARGEST_GAP
                and abs(float(r["belt_off_h"]) - closed) < 0.002)  # fmt: skip
        out.append({**r, "best": int(k["best"]), "quiet_best": int(k["quiet_best"]),
                    "gap": round(gap, 5), "as_expected": good})  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--check", nargs="+", metavar="STORM", help="agreement only; show no result")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    if args.full:
        runs = []
        for job, r, _ in run_jobs(full_one, full_jobs(), args.out / "full", args.workers, prov):
            runs.append(r)
            print(*job, flush=True)
        runs.sort(key=lambda r: (r["storm"], r["arm"]))
        with (args.out / "low_limit_belt.csv").open(newline="") as f:
            runs = compared(runs, list(csv.DictReader(f)))
        ps._write(args.out / "low_limit_belt_full.csv", runs)
        meta = {"experiment": "Full simulations with the belt and lower limits (DL-209)", **head,
                "n_runs": len(runs),
                "marks": {"C": all(r["as_expected"] for r in runs)}}  # fmt: skip
        (args.out / "low_limit_belt_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(json.dumps(meta["marks"]))
        return
    names = args.check or sorted(ps.storms() | ps.storms(ps.ADDED))
    rows: list[dict[str, Any]] = []
    sat: list[dict[str, Any]] = []
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        if bad := problems(got["rows"], got["polar"]):
            raise SystemExit("\n".join(bad[:8]) + f"\n{len(bad)} differences")
        rows += got["rows"]
        sat += got["polar"]
        print(s, "agrees", "(kept)" if reused else "", flush=True)
    if args.check:
        return
    rows.sort(key=lambda r: r["storm"])  # stable: the order within a storm stays
    sat.sort(key=lambda r: (r["storm"], r["limit_pfu"]))
    ps._write(args.out / "low_limit_belt.csv", rows)
    ps._write(args.out / "low_limit_belt_polar.csv", sat)
    meta = {"experiment": "The belt and the polar edge with lower limits (DL-209)", **head,
            "n_storms": len(names), "n_storms_measured": len({r["storm"] for r in sat}),
            **summarize(rows, sat)}  # fmt: skip
    (args.out / "low_limit_belt_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"]))


if __name__ == "__main__":
    main()
