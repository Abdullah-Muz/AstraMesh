"""What if the magnetic reading is late, frozen, missing or wrong? (DL-187)

Per-pass protection (DL-170) clears a pass from the edge that it estimates from SYM-H. In every
run so far that reading is 10 to 15 min old and right. Here only the reading fails; the proton
flux and AE still arrive.

*Cases.* ``late_X``: X min later than usual. ``hourly``: the mean of each hour once the hour is
over, as the live storm watch gets it (DL-173); ``hourly_late_60``: one hour later still.
``missing``: none at all. ``weak_X``: X nT too high, so the storm looks weaker; ``half``: half the
true value; ``strong_50``: 50 nT too low. ``frozen`` and ``gap``: for 6 h the last value is
repeated, or nothing arrives, starting at every 10 min of the 8 days.

*Corrected after the first run:* it placed the outages in the first day only, before the storms,
so they showed nothing. The other cases, the marks and the expectations did not change. An outage
is not replayed: the reading never changes when the alarm is up, only which passes are cleared
(checked for every other case), so its danger time follows directly. Its science is not computed.

*Responses.* As recorded, a reading is trusted however old it is, and a missing one counts as the
largest shift of the edge. ``+widen`` is the proposed repair: the margin grows with the age of the
reading by ``MOTION_DEG``, and after 3 h it counts as missing. ``MOTION_DEG`` is the largest move
of the modelled edge within that time on the 14 storms studied before these 49. Up to 15 min
nothing changes.

*Method.* No planner is run. The supervisor is replayed as in ``shutdown_ceiling`` (DL-184), whose
checks against the recorded runs are repeated here. Science kept is the best assignment for the
shutdowns; with recorded inputs the planner came within 0.003 of it.

*Marks, set before the run, for each case under per-pass protection.*
 (S) Safe in the model: no spacecraft on any storm has more unprotected danger than with the right
     reading.
 (M) Safe against the polar satellites (DL-180, mark A): for 50, 100 and 200 pfu at most 1 % of the
     measured danger time lies in cleared samples, and at most 5 % on a storm with 1 h of it.
 (W) Still worth it: the 95 % interval over storms of the science kept, less that of the baseline
     with the right reading, lies above 0.

*Expected:* ``missing``, ``strong_50``, ``weak_25`` and every ``+widen`` pass S; ``late_60`` and
more, ``hourly``, ``weak_100``, ``weak_150``, ``half`` and ``frozen`` fail it; ``missing`` passes W.

    uv run python scripts/experiments/magnetic_reading.py --out <dir>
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import polar_cutoff_check as polar
import shutdown_ceiling as ceiling
from switching_cost import recorded

MIN, HOUR = 60.0, 3600.0
MARGIN_DEG = 5.0
# age of the reading, from the start of its record [min]: largest move of the modelled edge [deg]
# on the fold, tuning, held-out and May 2024 series; a running maximum
MOTION_DEG = {15: 5.0, 20: 6.2, 30: 8.3, 45: 9.2, 60: 10.6, 90: 11.6, 120: 11.9, 180: 12.3}
OUTAGE_S = 6 * HOUR
START_EVERY_S = 600.0
Array = np.ndarray


@dataclass(frozen=True)
class Case:
    name: str
    late_s: float = 0.0
    hourly: bool = False
    add_nt: float = 0.0
    scale: float = 1.0
    missing: bool = False
    outage: str = ""  # "frozen" or "gap", for OUTAGE_S
    widen: bool = False


def cases() -> list[Case]:
    slow = [*(Case(f"late_{m}", late_s=m * MIN) for m in (15, 30, 60, 120)),
            Case("hourly", hourly=True),
            Case("hourly_late_60", hourly=True, late_s=HOUR)]  # fmt: skip
    out = [Case("right"), *slow, Case("missing", missing=True),
           *(Case(f"weak_{x}", add_nt=float(x)) for x in (25, 50, 75, 100, 150)),
           Case("half", scale=0.5), Case("strong_50", add_nt=-50.0)]  # fmt: skip
    return out + [Case(**{**c.__dict__, "name": c.name + "+widen", "widen": True}) for c in slow]


OUTAGES = (Case("frozen", outage="frozen"), Case("gap", outage="gap"),
           Case("frozen+widen", outage="frozen", widen=True))  # fmt: skip


def extra_margin(age_s: Array) -> Array:
    """Degrees on top of the margin for a reading of this age; NaN when it is too old to use."""
    ages = np.array([60.0 * k for k in MOTION_DEG])
    extra = np.array([*(v - MARGIN_DEG for v in MOTION_DEG.values()), np.nan])
    return np.asarray(extra[np.searchsorted(ages, age_s, side="left")])


def reading(ser: Any, t_s: Array, c: Case, outage_from_s: float | None = None
            ) -> tuple[Array, Array]:  # fmt: skip
    """(SYM-H as received, extra margin [deg]) at the Unix times ``t_s``; NaN = no reading."""
    start, step = ser.start_ns / 1e9, ser.step_ns / 1e9
    x, at = ser.sym_h_nt, t_s
    off = np.zeros(len(t_s), dtype=bool)
    if outage_from_s is not None:
        off = (t_s >= outage_from_s) & (t_s < outage_from_s + OUTAGE_S)
        at = np.where(off, outage_from_s, t_s)
    if c.hourly:
        n = int(HOUR / step)
        x, step = x[: len(x) // n * n].reshape(-1, n).mean(axis=1), HOUR
        ready = HOUR  # the hour must be over
    else:
        ready = ser.latency_ns / 1e9
    i = np.floor((at - start - ready - c.late_s) / step).astype(np.int64)
    sym = np.where((i >= 0) & (i < len(x)), x[np.clip(i, 0, len(x) - 1)], np.nan)
    sym = sym * c.scale + c.add_nt
    if c.missing:
        sym = np.full(len(t_s), np.nan)
    if c.outage == "gap":
        sym[off] = np.nan
    extra = np.zeros(len(t_s))
    if c.widen:
        extra = extra_margin(t_s - (start + i * step))
        sym = np.where(np.isnan(extra), np.nan, sym)
        extra = np.where(np.isnan(sym), 0.0, extra)
    return sym, extra


def edge(cut: Any, sym: Array, extra: Array) -> Array:
    """Estimated cutoff [deg]: never nearer the equator than for a missing reading."""
    seen = np.full(len(sym), cut.cutoff_deg(None))
    for v in np.unique(sym[np.isfinite(sym)]):
        seen[sym == v] = cut.cutoff_deg(float(v))
    return np.maximum(seen - extra, cut.cutoff_deg(None))


# -- the model ----------------------------------------------------------------------------------
def one(storm: str) -> dict[str, Any]:
    from astramesh.scenarios.nominal_operations import _ratio, replay_risks

    s = ceiling.scene(storm)
    n_t, n_sc = s.lam.shape
    steps = n_t - 1
    t_s = np.array([x // 10**9 for x in s.t], dtype=float)
    tasks, slots = ceiling.fixed_slots(s)
    prio = [x.priority for x in tasks]
    limits = [s.rp.tolerance_pfu(j) for j in range(n_sc)]
    danger = np.array([(np.nan_to_num(s.flux, nan=-1.0) >= limits[j]) & (s.lam[:, j] >= s.true)
                       for j in range(n_sc)]).T[:steps]  # fmt: skip
    base = [[replay_risks(s.cfg, s.ser, x, j)[:2] for x in s.t[:steps]] for j in range(n_sc)]
    issued = [s.ser.issued_ns(x) for x in s.t[:steps]]
    old = [None not in (s.rp.forecast_max_age_s, made)
           and x - made > s.rp.forecast_max_age_s * 1e9
           for x, made in zip(s.t[:steps], issued, strict=True)]  # fmt: skip

    def run(c: Case, per_pass: bool) -> tuple[dict[str, Any], Array]:
        sym, extra = reading(s.ser, t_s, c)
        seen = edge(s.cut, sym, extra)
        orb = [_ratio(None if np.isnan(v) else -float(v), s.rp.orbital_tolerance_nt)
               for v in sym[:steps]]  # fmt: skip
        ok = np.ones((n_t, n_sc), dtype=bool)
        for j in range(n_sc):
            risks: list[dict[str, float | None]] = []
            for k in range(steps):
                rad, nav = base[j][k]
                if rad is not None and s.ahead[k, j] < seen[k]:
                    rad = 0.0
                risks.append({"radiation": None, "navcomms": None, "orbital": None} if old[k] else
                             {"radiation": rad, "navcomms": nav, "orbital": orb[k]})  # fmt: skip
            clear = s.guard[:, j] < seen - s.pp.margin_deg
            ok[:steps, j] = ceiling.replay(s.cfg, per_pass, risks, clear)
        on = ok[:steps]
        return {"utility": ceiling.best_utility(slots, ok, prio),
                "protected_s": [int((~on[:, j]).sum()) * s.step_s for j in range(n_sc)],
                "unprotected_s": [int((on & danger)[:, j].sum()) * s.step_s
                                  for j in range(n_sc)]}, on  # fmt: skip

    def cleared(c: Case, a: int, b: int, outage_from_s: float | None = None) -> Array:
        seen = edge(s.cut, *reading(s.ser, t_s[a:b], c, outage_from_s))
        return np.asarray(s.guard[a:b] < (seen - s.pp.margin_deg)[:, None])

    rows, on = [], {}
    for c in cases():
        for arm in ("baseline", "per_pass"):
            r, on[c.name, arm] = run(c, arm == "per_pass")
            rows.append({"storm": storm, "case": c.name, "arm": arm, **r})
    no_alarm, right = on["right", "baseline"], on["right", "per_pass"]
    direct = all((on[c.name, "baseline"] == no_alarm).all()
                 and (on[c.name, "per_pass"] == (no_alarm | cleared(c, 0, steps))).all()
                 for c in cases())  # fmt: skip
    outages = []
    length, every = int(OUTAGE_S) // s.step_s, int(START_EVERY_S) // s.step_s
    for c in OUTAGES:
        more, touched = [], 0
        for a in range(0, steps - length + 1, every):
            b = a + length
            if not danger[a:b].any():
                continue
            touched += 1
            new = no_alarm[a:b] | cleared(c, a, b, float(t_s[a]))
            diff = (new & danger[a:b]).sum(axis=0) - (right[a:b] & danger[a:b]).sum(axis=0)
            more.append(int(diff.max()) * s.step_s)
        outages.append({"storm": storm, "case": c.name, "outages_with_danger": touched,
                        "with_more_danger": sum(x > 0 for x in more),
                        "worst_extra_unprotected_s": max(0, *more, 0)})  # fmt: skip
    return {"storm": storm, "hazard_s": [int(danger[:, j].sum()) * s.step_s for j in range(n_sc)],
            "direct": direct, "rows": rows, "outages": outages}  # fmt: skip


def problems(r: dict[str, Any], old: dict[tuple[str, str], dict[str, Any]]) -> list[str]:
    """Differences between the replay with the right reading and the recorded runs."""
    bad = [] if r["direct"] else [f"{r['storm']}: the reading changed the alarm"]
    for arm in ("per_pass", "baseline"):
        o = old[(r["storm"], arm)]
        mine = next(x for x in r["rows"] if (x["case"], x["arm"]) == ("right", arm))
        if mine["utility"] < o["utility"]:
            bad.append(f"{r['storm']} {arm}: bound below the recorded utility")
        for key, got in (("protected_s", mine["protected_s"]), ("hazard_s", r["hazard_s"]),
                         ("unprotected_hazard_s", mine["unprotected_s"])):  # fmt: skip
            want = [v for _, v in sorted(json.loads(o[key]).items())]
            if want != got:
                bad.append(f"{r['storm']} {arm}: {key} {got} but recorded {want}")
    return bad


# -- the polar satellites -------------------------------------------------------------------------
def measured(job: tuple[dict[str, Any], list[str]]) -> list[dict[str, Any]]:
    """Measured danger time and the part of it in cleared samples [s], for every case."""
    from astramesh.forecast.access import CutoffModel
    from astramesh.forecast.replay import StormSeries

    storm, names = job
    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(names):
        days.setdefault(f.split("_")[1], []).append(polar.read(polar.RAW / f))
    todo = cases()
    danger = dict.fromkeys(polar.LIMITS_PFU, 0.0)
    clear_s = {(c.name, lim): 0.0 for c in todo for lim in polar.LIMITS_PFU}
    for parts in days.values():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, ser.start_ns / 1e9)
        pfu, electrons = polar.flux(d, lam)
        good = polar.usable(d) & ~electrons
        for lim in polar.LIMITS_PFU:
            danger[lim] += float((good & (pfu >= lim)).sum()) * polar.SAMPLE_S
        for c in todo:
            seen = edge(CutoffModel(), *reading(ser, d["t"], c))
            free = polar.cleared(d["t"], lam, seen, MARGIN_DEG)
            for lim in polar.LIMITS_PFU:
                hot = good & (pfu >= lim) & free
                clear_s[c.name, lim] += float(hot.sum()) * polar.SAMPLE_S
    return [{"storm": storm["name"], "case": c.name, "limit_pfu": lim, "danger_s": danger[lim],
             "cleared_s": clear_s[c.name, lim]}
            for c in todo for lim in polar.LIMITS_PFU]  # fmt: skip


def mark_m(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mark M for the rows of one case."""
    share, worst, cleared_s = {}, {}, {}
    for lim in polar.LIMITS_PFU:
        mine = [r for r in rows if r["limit_pfu"] == lim]
        total = sum(r["danger_s"] for r in mine)
        long = [r for r in mine if r["danger_s"] >= polar.MIN_STORM_H * HOUR]
        cleared_s[f"{lim:.0f}"] = sum(r["cleared_s"] for r in mine)
        share[f"{lim:.0f}"] = round(cleared_s[f"{lim:.0f}"] / total, 5) if total else 0.0
        worst[f"{lim:.0f}"] = round(max((r["cleared_s"] / r["danger_s"] for r in long),
                                        default=0.0), 5)  # fmt: skip
    return {"measured_cleared_s": cleared_s, "measured_share": share, "measured_worst_storm": worst,
            "M": max(share.values()) <= polar.SHARE_ALL
            and max(worst.values()) <= polar.SHARE_STORM}  # fmt: skip


# -- result -------------------------------------------------------------------------------------
def summarize(rows: list[dict[str, Any]], sat: list[dict[str, Any]], quiet: dict[str, int]
              ) -> tuple[list[dict[str, Any]], dict[str, Any]]:  # fmt: skip
    storms = sorted({r["storm"] for r in rows})
    by = {(r["storm"], r["case"], r["arm"]): r for r in rows}
    per: list[dict[str, Any]] = []
    res: dict[str, Any] = {}
    for c in cases():
        for arm in ("per_pass", "baseline"):
            mine = []
            for s in storms:
                r, right, ref = (by[(s, c.name, arm)], by[(s, "right", arm)],
                                 by[(s, "right", "baseline")])  # fmt: skip
                q = quiet[s]
                more = [a - b for a, b in zip(r["unprotected_s"], right["unprotected_s"],
                                              strict=True)]  # fmt: skip
                mine.append({
                    "storm": s, "case": c.name, "arm": arm, "kept": round(r["utility"] / q, 6),
                    "minus_right": round((r["utility"] - right["utility"]) / q, 6),
                    "minus_baseline": round((r["utility"] - ref["utility"]) / q, 6),
                    "extra_unprotected_s": max(0, *more),  # the worst spacecraft
                    "protected_h": round(sum(r["protected_s"]) / 3600, 2),
                })  # fmt: skip
            per += mine
            bad = [r["storm"] for r in mine if r["extra_unprotected_s"] > 0]
            gain = ps.interval([r["minus_baseline"] for r in mine])
            res[f"{c.name}/{arm}"] = {
                **{k: round(float(np.mean([r[k] for r in mine])), 4)
                   for k in ("kept", "minus_right", "protected_h")},
                "minus_baseline": gain, "storms_with_more_danger": bad,
                "worst_extra_unprotected_s": max(r["extra_unprotected_s"] for r in mine),
                "S": not bad, "W": gain["ci_lo"] is not None and gain["ci_lo"] > 0,
                **(mark_m([r for r in sat if r["case"] == c.name]) if arm == "per_pass" else {}),
            }  # fmt: skip
    return per, res


def summarize_outages(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for c in OUTAGES:
        mine = [r for r in rows if r["case"] == c.name]
        bad = [r["storm"] for r in mine if r["with_more_danger"]]
        out[c.name] = {
            "outages_with_danger": sum(r["outages_with_danger"] for r in mine),
            "with_more_danger": sum(r["with_more_danger"] for r in mine),
            "worst_extra_unprotected_s": max(r["worst_extra_unprotected_s"] for r in mine),
            "storms_with_more_danger": bad, "S": not bad,
        }  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--storms", nargs="*")
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    old = {(r["storm"], r["arm"]): r for r in recorded()}
    names = args.storms or sorted({s for s, _ in old})
    with polar.PINS.open(newline="") as f:
        files: dict[str, list[str]] = {}
        for p in csv.DictReader(f):
            files.setdefault(p["storm"], []).append(p["file"].rsplit("/", 1)[1])
    jobs = [(s, files[s["name"]]) for s in polar.test_storms()
            if s["name"] in files and s["name"] in names]  # fmt: skip
    rows, sat, bad, outages = [], [], [], []
    with ProcessPoolExecutor(args.workers) as ex:
        for r in ex.map(one, names):
            new = problems(r, old)
            bad += new
            rows += r["rows"]
            outages += r["outages"]
            print(r["storm"], new or "agrees", flush=True)  # no result before all are done
        if bad:
            raise SystemExit(f"{len(bad)} differences from the recorded runs")
        for part in ex.map(measured, jobs):
            sat += part
    per, res = summarize(rows, sat, {s: old[(s, "quiet")]["utility"] for s in names})
    args.out.mkdir(parents=True, exist_ok=True)
    ps._write(args.out / "magnetic_reading.csv", per)
    ps._write(args.out / "magnetic_reading_outages.csv", outages)
    ps._write(args.out / "magnetic_reading_measured.csv", sat)
    meta = {"experiment": "The magnetic reading late, frozen, missing or wrong (DL-187)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "n_storms_measured": len(jobs), "margin_deg": MARGIN_DEG, "motion_deg": MOTION_DEG,
            "outage_h": OUTAGE_S / HOUR, "cases": res,
            "outages": summarize_outages(outages)}  # fmt: skip
    (args.out / "magnetic_reading_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
