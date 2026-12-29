"""Does a danger zone drawn with the real magnetic field let per pass work more, safely? (DL-224)

Per-pass protection works where the spacecraft's invariant latitude stays ``margin`` below the edge
of the storm protons, with a guard time either side. Until now the latitude came from a tilted
dipole, although the paper behind the edge's constants (R08) used the full field. Here it comes
from IGRF-14 (``astramesh.dynamics.field_latitude``); the constants stay as they are.

*Choice, on the 26 large storms of even years only* (``--choose``): for each map, of all margins
from 0 to 7 deg and guards of 60, 90 and 120 s, the one that clears the most satellite time while at
most 0.01 % of the measured danger lies in it, at each of the limits ``CHOICE_PFU``. Shorter guards
are left out because the detectors' 16-s samples hardly resolve them. The dipole is chosen in the
same way, so that the map's own part of a gain can be told from that of a less cautious rule.

*Test* (``--test``), on satellite files that had no part in the choice: the large storms of odd
years, and the smaller storms of DL-207. *Science* (``--science``): the best assignment that sharing
could reach on the 49 large storms, as in ``lower_limits``, with the limits used so far and with a
fifth of them.

*What is counted:* as in ``polar_cutoff_check``, and also the South Atlantic, which it left out and
where the new map opens places: every sample there beyond the shells that hold trapped protons (L
above 3 in the real field) while the flux at geostationary orbit is 10 pfu or more. With less, what
is measured there is the belt's outer rim (found in November 2004 while choosing), which the wider
zone of DL-212 closes. Counts that only electrons can explain are kept apart.

Marks, set before the test files were read with this map:

 A  Safe: in each of the two sets and at each of its limits, at most 0.05 % of the measured danger
    lies where the new rule works, and at most 1 % on any storm with 1 h of it.
 E  The electron counts where it works are the everyday belt: in each set their share of the open
    time poleward of 50 deg is no higher while the flux at geostationary orbit is 10 pfu or more
    than while it is below 1 pfu.
 T  In each set the new rule clears at least 3 points more of the satellites' time than today's.
 G  The 95 % interval over the storms of the science kept, new rule minus today's, lies above 0,
    with the limits used so far and with a fifth of them.
 M  The same for the new rule minus the dipole's own best choice, with a fifth of the limits: the
    map itself helps.

    uv run python scripts/experiments/real_field_map.py --out <dir> --choose | --test | --science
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
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import restart_times as rt
import shutdown_ceiling as ceiling
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.field_latitude import FieldLatitude, track_latitude
from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import Field
from astramesh.evaluation.manifest import git_state

MAPS = ("dipole", "field")
MARGINS = tuple(x / 2 for x in range(15))
GUARDS_S = (60, 90, 120)
CHOICE_PFU = (10.0, 20.0, 50.0, 100.0, 200.0)
TEST_PFU = {"large": CHOICE_PFU, "small": (10.0, 20.0, 40.0)}
BUDGET, SHARE_ALL, SHARE_STORM, MORE_TIME = 1e-4, 5e-4, 0.01, 0.03
TRAPPED_L = 3.0
QUIET_PFU, STORM_PFU, NEAR_DEG = 1.0, 10.0, 50.0
DIVISORS, WARMUPS = (1, 5), (0, 15)
SCIENCE = tuple(s["name"] for s in polar.test_storms())  # the 49 large storms
Array = np.ndarray
Rule = tuple[str, float, int]  # map, margin [deg], guard [s]
TODAY: Rule = ("dipole", 5.0, 120)
#: chosen by ``--choose`` (DL-224)
RETUNED: Rule = ("dipole", 5.0, 90)
NEW: Rule = ("field", 5.0, 60)
RULES = {"today": TODAY, "retuned": RETUNED, "new": NEW}


# -- the satellites ---------------------------------------------------------------------------
def tracks(storm: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    from astramesh.forecast.replay import StormSeries

    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    grid = FieldLatitude.build(field, polar.ALTITUDE_M / 1e3)
    far = np.degrees(np.arccos(np.sqrt(1 / TRAPPED_L)))
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(polar.read(polar.RAW / f))
    out = []
    for parts in days.values():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        if len(d["t"]) == 0:
            continue
        lam = {"dipole": polar.invariant_lat(d, t0), "field": grid.at(d["lat"], d["lon"])}
        truth = [ser.truth(int(t * 1e9)) for t in d["t"]]
        goes = np.array([np.nan if x is None else x for x in truth])
        no_box = polar.usable({**d, "lon": np.full(len(d["t"]), 180.0)})  # the other tests alone
        use = polar.usable(d) | (no_box & (lam["field"] > far) & (goes >= STORM_PFU))
        pfu, electrons = polar.flux(d, lam["dipole"])
        out.append({
            "t": d["t"], "lam": lam, "use": use, "pfu": pfu, "electrons": electrons,
            "seen": polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9)),
            "goes": goes,
        })  # fmt: skip
    return out


def works(x: dict[str, Any], rule: Rule) -> Array:
    """Usable samples where the rule lets a payload work."""
    name, margin, guard = rule
    return np.asarray(x["use"] & cleared(x["t"], x["lam"][name], x["seen"], margin, guard))


def cleared(t: Array, lam: Array, believed: Array, margin: float, guard_s: float) -> Array:
    """``polar.cleared`` with any guard time."""
    out = np.zeros(len(t), dtype=bool)
    k = int(guard_s // polar.SAMPLE_S) + 1
    if len(t) <= 2 * k:
        return out
    top = np.lib.stride_tricks.sliding_window_view(lam, 2 * k + 1).max(axis=1)
    whole = t[2 * k :] - t[: -2 * k] < (2 * k + 2) * polar.SAMPLE_S
    out[k:-k] = whole & (top < believed[k:-k] - margin)
    return out


def left_open(tr: list[dict[str, Any]], rules: dict[str, Rule], limits: tuple[float, ...]
              ) -> list[dict[str, Any]]:  # fmt: skip
    rows = []
    free = {n: [works(x, r) for x in tr] for n, r in rules.items()}
    for name, lim in product(rules, limits):
        r = dict.fromkeys(("time_s", "cleared_s", "danger_s", "open_s", "danger_all_s",
                           "open_all_s"), 0.0)  # fmt: skip
        for x, w in zip(tr, free[name], strict=True):
            hot = x["use"] & (x["pfu"] >= lim)
            for k, v in (("time_s", x["use"]), ("cleared_s", w),
                         ("danger_s", hot & ~x["electrons"]),
                         ("open_s", hot & ~x["electrons"] & w),
                         ("danger_all_s", hot), ("open_all_s", hot & w)):  # fmt: skip
                r[k] += wz.seconds(v)
        rows.append({"rule": name, "limit_pfu": lim, **r})
    return rows


def electrons_met(tr: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Time open poleward of 50 deg, and electron counts of 10 pfu or more in it, by GOES flux."""
    rows = []
    for name, when in product(RULES, ("quiet", "storm")):
        near_s = met_s = 0.0
        for x in tr:
            now = x["goes"] < QUIET_PFU if when == "quiet" else x["goes"] >= STORM_PFU
            near = works(x, RULES[name]) & now & (x["lam"]["field"] > NEAR_DEG)
            near_s += wz.seconds(near)
            met_s += wz.seconds(near & x["electrons"] & (x["pfu"] >= STORM_PFU))
        rows.append({"rule": name, "when": when, "near_s": near_s, "electrons_s": met_s})
    return rows


# -- the science ------------------------------------------------------------------------------
def science(storm: str) -> list[dict[str, Any]]:
    """Best assignment and exposure by rule, limits and warm-up; danger is drawn with the field."""
    from dataclasses import replace

    from astramesh.forecast.access import forward_window_max

    sc = ceiling.scene(storm)
    n_t, n_sc = sc.lam.shape
    field = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    lam = {"dipole": sc.lam, "field": track_latitude(field, sc.geo.r_itrs)}
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    tasks, slots = ceiling.fixed_slots(sc)
    prio = [x.priority for x in tasks]
    quiet = ceiling.best_utility(slots, np.ones((n_t, n_sc), dtype=bool), prio)
    limits = np.array([sc.rp.tolerance_pfu(j) for j in range(n_sc)])
    rows = []
    cases = [("baseline", ("dipole", 0.0, 0)), ("baseline_field", ("field", 0.0, 0)),
             *RULES.items()]  # fmt: skip
    for name, (where, margin, guard_s) in cases:
        own, g = lam[where], guard_s // sc.step_s
        guard = np.array([own[max(0, k - g) : k + g + 1].max(axis=0) for k in range(n_t)])
        ahead = forward_window_max(own, int(sc.rp.access.horizon_s) // sc.step_s + 1)
        pp = sc.pp.model_copy(update={"margin_deg": margin})
        view = replace(sc, lam=own, guard=guard, ahead=ahead, pp=pp)
        arm = "baseline" if name.startswith("baseline") else "per_pass"
        for d in DIVISORS:
            on = protections(view, d, arm)
            danger = (flux[:, None] >= limits / d) & (lam["field"] >= sc.true[:, None])
            for m in WARMUPS:
                rows.append({
                    "storm": storm, "rule": name, "divisor": d, "warmup_s": 60 * m,
                    "quiet_best": quiet, "best": ceiling.best_utility(slots, on[m], prio),
                    "off_h": round(float((~on[m][:-1]).sum()) * sc.step_s / 3600, 3),
                    "exposed_s": float((on[m] & danger)[:-1].sum()) * sc.step_s,
                })  # fmt: skip
    return rows


def protections(sc: Any, divisor: int, arm: str) -> dict[int, Array]:
    """When a payload may work, by warm-up [min]."""
    from astramesh.scenarios.nominal_operations import replay_risks

    n_t, n_sc = sc.lam.shape
    clear = sc.guard < (sc.seen - sc.pp.margin_deg)[:, None]
    on = {m: np.ones((n_t, n_sc), dtype=bool) for m in WARMUPS}
    age = sc.rp.forecast_max_age_s
    for j in range(n_sc):
        risks: list[dict[str, float | None]] = []
        for k in range(n_t - 1):
            rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
            rad = None if rad is None else 0.0 if sc.ahead[k, j] < sc.seen[k] else rad * divisor
            made = sc.ser.issued_ns(sc.t[k])
            old = None not in (age, made) and sc.t[k] - made > age * 1e9
            risks.append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                         {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
        for m in WARMUPS:
            own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * m})
            cfg = sc.cfg.model_copy(update={"supervisor": own}) if m else sc.cfg
            on[m][:-1, j] = ceiling.replay(cfg, arm == "per_pass", risks, clear[:, j])
    return on


# -- jobs -------------------------------------------------------------------------------------
def files_of(kind: str) -> dict[str, list[str]]:
    """Satellite files by storm: ``choose`` even years, ``large`` odd years, ``small`` DL-207."""
    if kind == "small":
        return wz.test_files()
    out: dict[str, list[str]] = {}
    for p in wz.pins(polar.PINS):
        if (int(p["storm"][:4]) % 2 == 0) == (kind == "choose"):
            out.setdefault(p["storm"], []).append(p["file"].rsplit("/", 1)[1])
    return out


def one(job: tuple[str, str]) -> dict[str, Any]:
    kind, storm = job
    if kind == "science":
        return {"rows": science(storm)}
    files = files_of(kind)[storm]
    wz.intact(files, wz.PINS if kind == "small" else polar.PINS)
    facts = (ps.storms(ps.SMALL) if kind == "small" else
             {s["name"]: s for s in polar.test_storms()})[storm]  # fmt: skip
    tr = tracks(facts, files)
    if kind == "choose":
        rules = {f"{m}|{x:g}|{g}": (m, x, g) for m, x, g in product(MAPS, MARGINS, GUARDS_S)}
        return {"rows": [{"set": kind, "storm": storm, **r}
                         for r in left_open(tr, rules, CHOICE_PFU)]}  # fmt: skip
    rows = left_open(tr, RULES, TEST_PFU[kind])
    who = {"set": kind, "storm": storm}
    return {"rows": [who | r for r in rows], "electrons": [who | r for r in electrons_met(tr)]}


# -- reading ----------------------------------------------------------------------------------
def share(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """One rule, one limit, one set of storms."""
    t, c, d, o, da, oa = (sum(float(r[k]) for r in rows) for k in (
        "time_s", "cleared_s", "danger_s", "open_s", "danger_all_s", "open_all_s"))  # fmt: skip
    each = {r["storm"]: float(r["open_s"]) / float(r["danger_s"]) for r in rows
            if float(r["danger_s"]) >= polar.MIN_STORM_H * 3600}  # fmt: skip
    worst = max(each, key=lambda s: each[s], default=None)
    return {"cleared": round(c / t, 4), "danger_h": round(d / 3600, 1), "open_s": o,
            "share": o / d if d else 0.0, "storms_with_1h": len(each), "worst_storm": worst,
            "worst_share": each[worst] if worst else 0.0,
            "with_electrons": {"danger_h": round(da / 3600, 1), "open_s": oa}}  # fmt: skip


def choose(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at: dict[tuple[str, float], list[dict[str, Any]]] = {}
    for r in rows:
        at.setdefault((r["rule"], float(r["limit_pfu"])), []).append(r)
    out: dict[str, Any] = {}
    for m in MAPS:
        names = [f"{m}|{x:g}|{g}" for x, g in product(MARGINS, GUARDS_S)]
        found = {n: [share(at[n, q]) for q in CHOICE_PFU] for n in names}
        good = [n for n in names if all(s["share"] <= BUDGET for s in found[n])]
        best = sorted(good, key=lambda n: -found[n][0]["cleared"])[:4]
        out[m] = [{"rule": n, "cleared": found[n][0]["cleared"],
                   "open_s": [s["open_s"] for s in found[n]]} for n in best]  # fmt: skip
    return out


def read_test(rows: list[dict[str, Any]], electrons: list[dict[str, Any]]) -> dict[str, Any]:
    res: dict[str, Any] = {"sets": {}, "marks": {}}
    a = e = t = True
    for s, limits in TEST_PFU.items():
        own = {n: {f"{q:g}": share([r for r in rows if r["set"] == s and r["rule"] == n
                                    and float(r["limit_pfu"]) == q]) for q in limits}
               for n in RULES}  # fmt: skip
        rate = {}
        for n, w in product(RULES, ("quiet", "storm")):
            mine = [r for r in electrons if (r["set"], r["rule"], r["when"]) == (s, n, w)]
            near, met = (sum(float(r[k]) for r in mine) for k in ("near_s", "electrons_s"))
            rate[f"{n}_{w}"] = round(met / near, 6) if near else 0.0
        res["sets"][s] = {"rules": own, "electron_share": rate}
        a &= all(x["share"] <= SHARE_ALL and x["worst_share"] <= SHARE_STORM
                 for x in own["new"].values())  # fmt: skip
        e &= rate["new_storm"] <= rate["new_quiet"]
        q = f"{limits[0]:g}"
        t &= own["new"][q]["cleared"] - own["today"][q]["cleared"] >= MORE_TIME
    res["marks"] = {"A": bool(a), "E": bool(e), "T": bool(t)}
    return res


def read_science(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], r["rule"], int(r["divisor"]), int(r["warmup_s"])): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for d, m in product(DIVISORS, WARMUPS):

        def kept(rule: str, d: int = d, w: int = 60 * m) -> list[float]:
            own = [at[s, rule, d, w] for s in names]
            return [float(r["best"]) / float(r["quiet_best"]) for r in own]

        def less(x: str, y: str, kept: Any = kept) -> dict[str, Any]:
            return ps.interval([p - q for p, q in zip(kept(x), kept(y), strict=True)])

        cases = ("baseline", "baseline_field", *RULES)
        res[f"limits/{d}, {m} min"] = {
            "kept": {c: round(float(np.mean(kept(c))), 4) for c in cases},
            "exposed_h": {c: round(sum(float(at[s, c, d, 60 * m]["exposed_s"])
                                       for s in names) / 3600, 2) for c in cases},
            "new_minus_today": less("new", "today"),
            "new_minus_retuned": less("new", "retuned"),
            "new_minus_baseline": less("new", "baseline"),
        }  # fmt: skip
    g = all(res[f"limits/{d}, 0 min"]["new_minus_today"]["ci_lo"] > 0 for d in DIVISORS)
    own = res[f"limits/{DIVISORS[-1]}, 0 min"]["new_minus_retuned"]
    return {"cases": res, "marks": {"G": bool(g), "M": bool(own["ci_lo"] > 0)}}


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Today's rule and the baseline must repeat the recorded results of ``restart_times``."""
    old = {(r["storm"], r["arm"], r["divisor"], r["warmup_s"]): r
           for r in rt._table("restart_times.csv")}  # fmt: skip
    bad, seen = [], 0
    for r in rows:
        arm = {"baseline": "baseline", "today": "per_pass"}.get(r["rule"])
        k = old.get((r["storm"], arm, str(r["divisor"]), str(r["warmup_s"])))
        if k is None:
            continue
        seen += 1
        if any(float(k[x]) != r[x] for x in ("best", "quiet_best")):
            bad.append(f"{r} but recorded {k['best']} of {k['quiet_best']}")
    return bad if seen else ["no recorded case found to compare with"]


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--storms", nargs="*", help="only these, as a trial")
    what = ap.add_mutually_exclusive_group(required=True)
    for k in ("choose", "test", "science"):
        what.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    prov = provenance(ps.ROOT, Path(__file__))
    kinds = ["choose"] if args.choose else ["science"] if args.science else list(TEST_PFU)
    jobs = [(k, s) for k in kinds
            for s in (sorted(SCIENCE) if k == "science" else sorted(files_of(k)))
            if not args.storms or s in args.storms]  # fmt: skip
    rows: list[dict[str, Any]] = []
    electrons: list[dict[str, Any]] = []
    for job, r, _ in run_jobs(one, jobs, args.out, args.workers, prov):
        if args.science and (bad := problems(r["rows"])):
            raise SystemExit("\n".join(bad))
        rows += r["rows"]
        electrons += r.get("electrons", [])
        print(*job, flush=True)
    rows.sort(key=lambda r: tuple(str(v) for v in list(r.values())[:4]))
    name = "real_field_map" + ("_choice" if args.choose else "_science" if args.science else "")
    res = (choose(rows) if args.choose else read_science(rows) if args.science
           else read_test(rows, electrons))  # fmt: skip
    if args.choose:  # by rule and limit is enough
        rows = [r for r in rows if r["rule"] in {x["rule"] for v in res.values() for x in v}]
    write(args.out / f"{name}.csv", rows)
    git = git_state(ps.ROOT)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "rules": RULES, "result": res}
    (args.out / f"{name}_meta.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")
    print(json.dumps(res, indent=1))
    return 0


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    sys.exit(main())
