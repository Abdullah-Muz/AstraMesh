"""The inner radiation belt over the South Atlantic: per-pass protection with it (DL-190).

    uv run python scripts/experiments/belt_study.py --out <dir>      # about 1 h, 1 worker

Until now the simulator had storm protons near the poles only. Here every spacecraft also crosses a
belt of trapped protons, from the measured map of ``astramesh.dynamics.radiation_belt``.

*Rule.* The belt is known beforehand, so it needs no alarm: a payload is off whenever the map is at
or above its limit within ``GUARD_S`` of now. This holds for every arm alike, in storms and without.

*Science kept.* The supervisor is replayed on the 49 past storms as in ``shutdown_ceiling``
(DL-184), with the same checks against the recorded runs, and the best assignment of observations
is found with the belt closed. Two strengths: the map (an upper value) and 0.3 of it, about the
level that SAMPEX measured (``belt_sampex_check.py``).

*Marks, set before any storm was analysed.* (W) With the belt closed for both, the 95 % interval of
the science kept with per-pass protection minus the baseline's lies above 0, at both strengths.
(A) The mark of DL-180, now inside the box that it left out: of the time that the six polar
satellites measured at or above 50, 100 and 200 pfu there during the storms, at most 1 % lies where
work is allowed (map and per-pass rule together), and at most 5 % on any storm with 1 h of it.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import shutdown_ceiling as ceiling
from switching_cost import recorded

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import BeltAtHeight, BeltMap, Field, track_flux

GUARD_S = 120.0
STRENGTHS = {"none": 0.0, "map": 1.0, "map_x0.3": 0.3}
ARMS = ("quiet", "baseline", "per_pass")
Array = np.ndarray


def near(hot: Array, n: int) -> Array:
    """True where ``hot`` holds within ``n`` samples, along the first axis."""
    out = hot.copy()
    for k in range(1, n + 1):
        out[k:] |= hot[:-k]
        out[:-k] |= hot[k:]
    return out


def one(storm: str) -> dict[str, Any]:
    from astramesh.scenarios.nominal_operations import replay_risks

    s = ceiling.scene(storm)
    n_t, n_sc = s.lam.shape
    steps = n_t - 1
    limits = np.array([s.rp.tolerance_pfu(j) for j in range(n_sc)])
    field = Field.load(mk.IGRF, decimal_year(s.cfg.time.epoch_utc))
    belt = track_flux(BeltMap.load(mk.OUT), field, s.geo.r_itrs)
    danger = (np.nan_to_num(s.flux, nan=-1.0)[:, None] >= limits) & (s.lam >= s.true[:, None])
    on = {a: np.ones((n_t, n_sc), dtype=bool) for a in ARMS}
    for j in range(n_sc):
        risks: list[dict[str, float | None]] = []
        for k in range(steps):
            rad, nav, orb = replay_risks(s.cfg, s.ser, s.t[k], j)
            if rad is not None and s.ahead[k, j] < s.seen[k]:
                rad = 0.0
            made, age = s.ser.issued_ns(s.t[k]), s.rp.forecast_max_age_s
            old = None not in (age, made) and s.t[k] - made > age * 1e9
            risks.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                         {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        clear = s.guard[:, j] < s.seen - s.pp.margin_deg
        for a in ("baseline", "per_pass"):
            on[a][:steps, j] = ceiling.replay(s.cfg, a == "per_pass", risks, clear)
    tasks, slots = ceiling.fixed_slots(s)
    prio = [x.priority for x in tasks]
    rows = []
    for name, x in STRENGTHS.items():
        hot = belt * x >= limits
        off = near(hot, int(GUARD_S) // s.step_s)
        for a in ARMS:
            ok = on[a] & ~off
            rows.append({
                "storm": storm, "belt": name, "arm": a,
                "utility": ceiling.best_utility(slots, ok, prio),
                "off_h": round(float((~ok[:steps]).sum()) * s.step_s / 3600, 3),
                "belt_off_h": round(float(off[:steps].sum()) * s.step_s / 3600, 3),
                "belt_hot_h": round(float(hot[:steps].sum()) * s.step_s / 3600, 3),
            })  # fmt: skip

    def total(x: Array) -> list[int]:
        return [int(v) * s.step_s for v in x[:steps].sum(axis=0)]

    return {"storm": storm, "rows": rows, "hazard_s": total(danger),
            "protected_s": {a: total(~on[a]) for a in ARMS[1:]},
            "unprotected_s": {a: total(on[a] & danger) for a in ARMS[1:]}}  # fmt: skip


def problems(r: dict[str, Any], old: dict[tuple[str, str], dict[str, Any]]) -> list[str]:
    """Differences between the replay without the belt and the recorded runs."""
    bad, s = [], r["storm"]
    mine = {x["arm"]: x["utility"] for x in r["rows"] if x["belt"] == "none"}
    if mine["quiet"] != old[s, "quiet"]["utility"]:
        bad.append(f"{s}: quiet utility {mine['quiet']}")
    for a in ARMS[1:]:
        o = old[s, a]
        if mine[a] < o["utility"]:
            bad.append(f"{s} {a}: bound below the recorded utility")
        for key, got in (("protected_s", r["protected_s"][a]), ("hazard_s", r["hazard_s"]),
                         ("unprotected_hazard_s", r["unprotected_s"][a])):  # fmt: skip
            if [v for _, v in sorted(json.loads(o[key]).items())] != got:
                bad.append(f"{s} {a}: {key} {got} but recorded {o[key]}")
    return bad


# -- the polar satellites -------------------------------------------------------------------------
def measured(job: tuple[dict[str, Any], list[str]]) -> list[dict[str, Any]]:
    """Measured danger inside the box of the belt, and the part of it where work is allowed [s]."""
    from astramesh.forecast.replay import StormSeries

    storm, files = job
    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt = BeltMap.load(mk.OUT)
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(mk.read(polar.RAW / f))
    keys = ("danger_s", "allowed_s", "allowed_by_map_alone_s", "map_hot_s", "map_hot_cold_s")
    tot = {(lim, k): 0.0 for lim in polar.LIMITS_PFU for k in keys}
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        free = polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG)
        height = BeltAtHeight.build(field, mk.HEIGHT_KM[sat])
        told = height.flux(belt, d["lat"], d["lon"])
        ok, pfu = mk.belt_samples(d), mk.upper_flux(d)
        for lim in polar.LIMITS_PFU:
            hot = ok & (pfu >= lim)
            zone = near(told >= lim, int(GUARD_S // polar.SAMPLE_S) + 1)
            for k, v in zip(keys, (hot, hot & free & ~zone, hot & ~zone, ok & (told >= lim),
                                   ok & (told >= lim) & (pfu < lim)), strict=True):  # fmt: skip
                tot[lim, k] += float(v.sum()) * polar.SAMPLE_S
    return [{"storm": storm["name"], "limit_pfu": lim, **{k: tot[lim, k] for k in keys}}
            for lim in polar.LIMITS_PFU]  # fmt: skip


# -- result ---------------------------------------------------------------------------------------
def summarize(rows: list[dict[str, Any]], sat: list[dict[str, Any]], quiet: dict[str, int]
              ) -> dict[str, Any]:  # fmt: skip
    """Science is given as a share of the recorded utility without storm and without belt."""
    by = {(r["storm"], r["belt"], r["arm"]): r for r in rows}
    storms = sorted(quiet)
    res: dict[str, Any] = {"science": {}, "polar": {}}
    for b in STRENGTHS:
        kept = {a: [by[s, b, a]["utility"] / quiet[s] for s in storms] for a in ARMS}
        gain = ps.interval([x - y for x, y in zip(kept["per_pass"], kept["baseline"],
                                                  strict=True)])  # fmt: skip
        res["science"][b] = {
            "kept": {a: round(float(np.mean(v)), 4) for a, v in kept.items()},
            "off_h": {a: round(float(np.mean([by[s, b, a]["off_h"] for s in storms])), 2)
                      for a in ARMS},
            "belt_hot_h": round(float(np.mean([by[s, b, "quiet"]["belt_hot_h"]
                                               for s in storms])), 2),
            "per_pass_minus_baseline": gain,
            "W": gain["ci_lo"] is not None and gain["ci_lo"] > 0,
        }  # fmt: skip
    for lim in polar.LIMITS_PFU:
        mine = [r for r in sat if r["limit_pfu"] == lim]
        tot = {k: sum(r[k] for r in mine) for k in mine[0] if k.endswith("_s")} if mine else {}
        share = tot["allowed_s"] / tot["danger_s"] if tot.get("danger_s") else 0.0
        worst = max(((r["allowed_s"] / r["danger_s"], r["storm"]) for r in mine
                     if r["danger_s"] >= polar.MIN_STORM_H * 3600), default=(0.0, ""))  # fmt: skip
        res["polar"][f"{lim:.0f}"] = {
            **tot, "share_allowed": round(share, 5), "worst_storm": worst[1],
            "worst_storm_share": round(worst[0], 5),
            "A": share <= polar.SHARE_ALL and worst[0] <= polar.SHARE_STORM,
        }  # fmt: skip
    res["W"] = all(v["W"] for b, v in res["science"].items() if b != "none")
    res["A"] = all(v["A"] for v in res["polar"].values())
    return res


def resumed(ex: ProcessPoolExecutor, work: Any, jobs: dict[str, Any], folder: Path, commit: str
            ) -> Iterator[Any]:  # fmt: skip
    """Results by name; each is saved when done, and reused if this commit made it."""
    folder.mkdir(parents=True, exist_ok=True)
    todo = {}
    for name, job in jobs.items():
        f = folder / f"{work.__name__}_{name}.json"
        saved = json.loads(f.read_text()) if f.exists() else {}
        if saved.get("commit") == commit:
            yield saved["result"]
        else:
            todo[ex.submit(work, job)] = f
    for done in as_completed(todo):
        r = json.loads(json.dumps(done.result()))
        tmp = todo[done].with_suffix(".tmp")
        tmp.write_text(json.dumps({"commit": commit, "result": r}))
        tmp.replace(todo[done])
        yield r


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="agreement only; print no result")
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    old = {(r["storm"], r["arm"]): r for r in recorded()}
    names = args.storms or sorted({s for s, _ in old})
    files: dict[str, list[str]] = {}
    with polar.PINS.open(newline="") as f:
        for p in csv.DictReader(f):
            files.setdefault(p["storm"], []).append(p["file"].rsplit("/", 1)[1])
    jobs = {s["name"]: (s, files[s["name"]]) for s in polar.test_storms()
            if s["name"] in files and s["name"] in names}  # fmt: skip
    saved = (args.out / "partial", git["commit"] + ("-dirty" if git["dirty"] else ""))
    rows, sat, bad = [], [], []
    with ProcessPoolExecutor(args.workers) as ex:
        for r in resumed(ex, one, {s: s for s in names}, *saved):
            new = problems(r, old)
            bad += new
            rows += r["rows"]
            print(r["storm"], new or "agrees", flush=True)
        if bad:
            raise SystemExit(f"{len(bad)} differences from the recorded runs")
        for part in resumed(ex, measured, jobs, *saved):
            sat += part
    rows.sort(key=lambda r: r["storm"])  # stable: the order within a storm stays
    sat.sort(key=lambda r: r["storm"])
    if args.check:
        print(len(rows), "rows;", len(sat), "polar rows; no result shown")
        return
    res = summarize(rows, sat, {s: old[s, "quiet"]["utility"] for s in names})
    args.out.mkdir(parents=True, exist_ok=True)
    ps._write(args.out / "belt_study.csv", rows)
    ps._write(args.out / "belt_study_polar.csv", sat)
    meta = {"experiment": "The inner radiation belt over the South Atlantic (DL-190)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "n_storms_measured": len(jobs), "guard_s": GUARD_S, **res}  # fmt: skip
    (args.out / "belt_study_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
