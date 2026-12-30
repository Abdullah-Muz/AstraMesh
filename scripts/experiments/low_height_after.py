# /// script
# dependencies = ["cdflib==1.3.17", "numpy", "scipy", "pydantic", "pyyaml"]
# ///
"""A closer look at 450 to 680 km, with the result of DL-248 known (DL-249). No mark depends on it.

 open    every sample in danger where work is allowed: when, where, how far below the edge; near the
         belt also those that the map alone would leave
 height  danger and open time by height, 450 - 525, 525 - 600 and 600 - 690 km
 belt    the belt's protons that PET sees across the field on quiet days, by day and height, beside
         the map of DL-190 at the same places. The map comes from 840 km. If the ratio is equal at
         every height, the map carries the belt down rightly. And the mean over a near-polar orbit
         at 475 to 675 km, from PET alone and from the map.

    $P --pet <dir> --orbit <dir> --out <dir>         (as in low_height_check.py, after --test)

    $P --pet <dir> --orbit <dir> --out <dir> --again              (seconds, from the tables above)

It stops if its sums differ from the recorded table. With --again it adds what the first look asked:
the change with height within single days, how many open readings are one proton count, and which
bands counted in the lone high ones, with the readings before and after.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_sampex_check as old
import ion_access as ia
import low_height_check as lh

from astramesh.dynamics import radiation_belt as rb

Array = np.ndarray
BANDS = ((450.0, 525.0), (525.0, 600.0), (600.0, 690.0))
FINE = np.arange(450.0, 701.0, 50.0)
ORBITS = (475.0, 525.0, 575.0, 625.0, 675.0)
TOLD_PFU, FAST = 10.0, 9  # map level that counts as belt; first band above 70 MeV
DRAWS, SEED = 2000, 249


def one(job: tuple[str, str, list[dt.date]], pet: Path, orbit: Path) -> dict[str, Any]:
    group, kind, days = job
    d = lh.join([lh.read(pet, orbit, x) for x in days])
    z = lh.Zone(float(d["t"][0])).at(d)
    lam, sound, n = ia.dipole_lat(d), lh.whole(d["t"]), len(d["t"])
    est, free = lh.readings(d["j"]), np.ones(n, dtype=bool)
    level, sym, told = (np.full(n, np.nan) for _ in range(3))
    if kind == "storm":
        level, above30 = lh.goes_at(d["t"])
        est["G"] = est["N"] * 1.9 ** lh.exponent(level, above30)
        s = ia.series(next(x for x in ia.storms() if x["name"] == group))
        sym = lh.polar.lookup(s.sym_h_nt, s, d["t"], 0.0)
        told = lh.polar.cutoffs(lh.polar.lookup(s.sym_h_nt, s, d["t"], s.latency_ns / 1e9))
        free = ia.cleared(lam, told, lh.STEP_S)
    counted = ~(level >= 1000.0)
    across = (d["pitch"] >= lh.ACROSS_DEG[0]) & (d["pitch"] <= lh.ACROSS_DEG[1]) & ~d["turned"]
    cells = lh.place(d, z, lam)
    samples, heights, sums = [], [], {}
    for part in ("B", "A") if kind == "storm" else ("B",):
        use = sound & (z["box"] if part == "B" else ~ia.in_box(d))
        for r in lh.READINGS[part]:
            seen = np.isfinite(est[r]) & (across if part == "B" else True) & (d["flag"] == 0)
            for lim in lh.LIMITS[part]:
                hot = np.nan_to_num(est[r]) >= lim
                arms = {"none": np.zeros(n, dtype=bool)}
                if part == "B":
                    arms = {"map": z["told"] >= lim, "zone": (z["told"] >= lim) | z["zone"]}
                work = {a: free & ~rb.widened(x, lh.GUARD) for a, x in arms.items()}
                for a, w in work.items():
                    sums[part, r, lim, a] = (
                        float((use & counted & seen & hot & w).sum()) * lh.STEP_S
                    )
                    for lo, hi in BANDS:
                        m = use & counted & (z["height"] >= lo) & (z["height"] < hi)
                        x = lh.row(part, group, r, lim, a, cells[part], m, seen, hot, w,
                                   d["flag"] > 0) if m.any() else None  # fmt: skip
                        if x:
                            heights.append({"height_km": f"{lo:g}-{hi:g}"} | {k: x[k] for k in (
                                "part", "group", "reading", "limit_pfu", "zone", "danger_s",
                                "open_s", "open_time_s", "raw_open_s")})  # fmt: skip
                if lim != lh.LIMITS[part][0]:
                    continue
                for i in np.flatnonzero(use & seen & hot & np.any(list(work.values()), axis=0)):
                    last = "zone" if part == "B" else "none"
                    samples.append({
                        "part": part, "group": group, "reading": r, "t_unix": int(d["t"][i]),
                        "lat": round(float(d["lat"][i]), 2), "lon": round(float(d["lon"][i]), 2),
                        "height_km": round(float(z["height"][i]), 1),
                        "invariant_lat": round(float(lam[i]), 2),
                        "below_edge_deg": round(float(told[i] - lam[i]), 2),
                        "l": round(float(z["ell"][i]), 3), "pfu": round(float(est[r][i]), 2),
                        "above_19_mev": round(float(est["N"][i]), 2),
                        "goes_pfu": round(float(level[i]), 1), "sym_h_nt": float(sym[i]),
                        "in_marks": bool(counted[i]), "open": bool(work[last][i]),
                    })  # fmt: skip
    belt = []
    good = sound & across & np.isfinite(est["N"]) & (d["flag"] == 0) & (z["told"] >= TOLD_PFU)
    if kind == "quiet":
        fast = lh.SCALE * d["j"][:, FAST:] @ lh.WIDTHS[FAST:]
        for day in np.unique(d["t"] // 86400):
            for lo, hi in pairwise(FINE):
                m = good & (d["t"] // 86400 == day) & (z["height"] >= lo) & (z["height"] < hi)
                if m.sum() >= 10:
                    belt.append({"day": str(dt.date(1970, 1, 1) + dt.timedelta(int(day))),
                                 "height_km": round(float(z["height"][m].mean()), 1),
                                 "samples": int(m.sum()), "pet": float(est["N"][m].sum()),
                                 "pet_above_70": float(fast[m].sum()),
                                 "map": float(z["told"][m].sum())})  # fmt: skip
    s2 = np.sin(np.radians(d["pitch"])) ** 2
    m = (sound & z["box"] & (z["ell"] < 3) & (s2 > 0.05) & ~d["turned"] & (d["flag"] == 0)
         & np.isfinite(est["N"]) & (kind == "quiet"))  # fmt: skip
    mirror = {"l": z["ell"][m], "bm": z["b"][m] / s2[m], "j": est["N"][m]}
    seconds = {
        "above_1000": float((sound & (level >= 1000)).sum()) * lh.STEP_S,
        "above_1000_open": float((sound & (level >= 1000) & free).sum()) * lh.STEP_S,
    }
    return {"samples": samples, "heights": heights, "sums": sums, "belt": belt, "mirror": mirror,
            "group": group, "seconds": seconds}  # fmt: skip


def slope(rows: list[dict[str, Any]], key: str) -> tuple[float, float]:
    """ln(PET / map) against height, weighted by the map's sum: (value at 525 km, slope per km)."""
    h, p, m = (np.array([float(r[k]) for r in rows]) for k in ("height_km", key, "map"))
    ok = p > 0
    a, b = np.polyfit(h[ok] - 525.0, np.log(p[ok] / m[ok]), 1, w=np.sqrt(m[ok]))
    return float(b), float(a)


def strength(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """PET over map at 525 km, and how it would change up to 840 km, with days drawn anew."""
    days = sorted({r["day"] for r in rows})
    by = {d: [r for r in rows if r["day"] == d] for d in days}
    rng, got = np.random.default_rng(SEED), []
    for _ in range(DRAWS):
        got.append(slope([r for d in rng.choice(days, len(days)) for r in by[d]], key))
    b, a = slope(rows, key)
    x = np.array(got)
    down = np.exp(-x[:, 1] * 315.0)  # (PET / map at 525) over (PET / map at 840)
    return {"days": len(days), "pet_over_map_525": math.exp(b),
            "pet_over_map_525_95": np.exp(np.percentile(x[:, 0], [2.5, 97.5])).tolist(),
            "change_525_to_675": math.exp(a * 150), "factor_on_525_over_840": math.exp(-a * 315),
            "factor_95": np.percentile(down, [2.5, 97.5]).tolist()}  # fmt: skip


def orbits(parts: list[dict[str, Array]]) -> dict[str, Any]:
    """Mean over a near-polar orbit by height, all directions: PET alone and the map [pfu]."""
    d = {k: np.concatenate([p[k] for p in parts]) for k in ("l", "bm", "j")}
    field = rb.Field.load(lh.mk.IGRF, 2001.0)
    belt = rb.BeltMap.load(lh.mk.OUT)
    u = np.arcsin(np.sin(math.radians(98.5)) * np.sin(np.radians(np.arange(0, 360, 2.0))))
    lat, lon = (x.ravel() for x in np.meshgrid(np.degrees(u), np.arange(-119, 60, 2.0),
                                               indexing="ij"))  # fmt: skip
    out: dict[str, Any] = {}
    for h in (*ORBITS, 840.0):
        grid = rb.BeltAtHeight.build(field, h)
        b, ell = rb.coordinates_in_box(grid, lat, lon)
        told = np.where(b < 1e9, belt.at(b, ell), 0.0)
        x = {"map": float(told.sum())}
        if h in ORBITS:
            seen = old.average(d, b, ell)
            x |= {"pet": float(np.nansum(seen)),
                  "map_not_seen": float(told[~np.isfinite(seen)].sum() / told.sum())}  # fmt: skip
        out[f"{h:g}"] = x
    whole = 180 * 180  # places on the orbit, all longitudes
    return {
        h: {k: v if k == "map_not_seen" else v / whole for k, v in x.items()}
        for h, x in out.items()
    }


def within_days(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """As in strength(), but only from heights compared on the same day."""
    by: dict[str, list[tuple[float, float, float]]] = {}
    for r in rows:
        if float(r[key]) > 0:
            by.setdefault(r["day"], []).append(
                (float(r["height_km"]), math.log(float(r[key]) / float(r["map"])), float(r["map"]))
            )
    parts = []
    for v in by.values():
        h, y, w = np.array(v).T
        h, y = h - np.average(h, weights=w), y - np.average(y, weights=w)
        parts.append((float((w * h * y).sum()), float((w * h * h).sum())))
    x, rng = np.array(parts), np.random.default_rng(SEED)
    got = [np.divide(*x[rng.integers(0, len(x), len(x))].sum(0)) for _ in range(DRAWS)]
    a = float(np.divide(*x.sum(0)))
    down = np.exp(-315.0 * np.array(got))
    return {"days": len(x), "factor_on_525_over_840": math.exp(-315.0 * a),
            "factor_95": np.percentile(down, [2.5, 97.5]).tolist()}  # fmt: skip


def again(a: argparse.Namespace) -> None:
    with (a.out / "low_height_belt.csv").open(newline="") as f:
        belt = list(csv.DictReader(f))
    with (a.out / "low_height_open.csv").open(newline="") as f:
        left = [r for r in csv.DictReader(f) if r["open"] == "True"]
    res: dict[str, Any] = {
        "within_days": {k: within_days(belt, k) for k in ("pet", "pet_above_70")}
    }
    g = [r for r in left if r["reading"] == "G" and r["in_marks"] == "True"]
    n = np.array([float(r["above_19_mev"]) for r in g])
    res["G"] = {"samples": len(n), "below_1_pfu": int((n < 1).sum()),
                "below_2_pfu": int((n < 2).sum())}  # fmt: skip
    lone = {}
    for r in left:
        if r["reading"] == "S" and float(r["pfu"]) > 5:
            t = int(r["t_unix"])
            d = lh.read(a.pet, a.orbit, dt.datetime.fromtimestamp(t, dt.UTC).date())
            i = int(np.argmin(np.abs(d["t"] - t)))
            near = lh.SCALE * d["j"][i - 5 : i + 6] @ lh.WIDTHS
            lone[f"{dt.datetime.fromtimestamp(t, dt.UTC):%Y-%m-%d %H:%M:%S}"] = {
                "part": r["part"], "goes_pfu": r["goes_pfu"], "bands_that_counted":
                np.flatnonzero(d["j"][i] > 0).tolist(), "above_19_mev_around": np.round(
                    near, 1).tolist()}  # fmt: skip
    res["lone"] = lone
    lh.save(a.out, "low_height_again", res)
    print(res)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    for k in ("--pet", "--orbit", "--out"):
        ap.add_argument(k, type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--again", action="store_true")
    a = ap.parse_args()
    if a.again:
        return again(a)
    with ProcessPoolExecutor(a.workers) as ex:
        got = list(ex.map(partial(one, pet=a.pet, orbit=a.orbit), lh.groups()))
    with (a.out / "low_height_check.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            key = r["part"], r["reading"], float(r["limit_pfu"]), r["zone"]
            mine = next(g for g in got if g["group"] == r["group"])["sums"].get(key)
            if r["time"] == "marks" and mine is not None and mine != float(r["raw_open_s"]):
                raise SystemExit(f"{r['group']} {key}: {mine} s, recorded {r['raw_open_s']} s")
    belt = [r for g in got for r in g["belt"]]
    for name, key in (("open", "samples"), ("height", "heights")):
        ia.write(a.out / f"low_height_{name}.csv", [r for g in got for r in g[key]])
    ia.write(a.out / "low_height_belt.csv", belt)
    res = {"above_1000": {k: sum(g["seconds"][k] for g in got) / 3600 for k in got[0]["seconds"]},
           "strength": {k: strength(belt, k) for k in ("pet", "pet_above_70")},
           "orbit_mean_pfu": orbits([g["mirror"] for g in got])}  # fmt: skip
    lh.save(a.out, "low_height_after", res)
    print(res)


if __name__ == "__main__":
    main()
