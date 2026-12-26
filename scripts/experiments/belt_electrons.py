"""What was measured where the belt study allows work? Added after mark A had failed (DL-191).

    uv run python scripts/experiments/belt_electrons.py --out <dir>      # about 15 min, 1 worker

``belt_study`` (DL-190) counts every P6 count as a proton. The check that its mark comes from
(DL-180) left out counts that only electrons can explain: P6 more than 5 counts/s above background
and P7 below 10 % of it. Here that filter is applied inside the box too, also at 20 %. The failed
mark stays the recorded one; this explains it.

*Second test, without the filter:* storm protons arrive from outside and reach a shell at every
longitude. Trapped particles come down to the satellites only over the South Atlantic. So the time
at or above each limit on the shells 2 <= L < 3.2 is compared between the longitudes of the box and
all others, where the per-pass rule allows work.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_study as study
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BOX_LAT,
    BOX_LON,
    BeltAtHeight,
    BeltMap,
    Field,
    widened,
)

RATIOS = {"none": 0.0, "dl180": 0.1, "twice": 0.2}
SHELLS = (2.0, 3.2)
Array = np.ndarray


def electrons(d: dict[str, Array], lam: Array, ratio: float) -> Array:
    p6, p7 = (np.maximum(d[k] - polar.background(lam), 0.0) for k in ("p6", "p7"))
    return np.asarray((p6 > 5.0) & (p7 < ratio * p6))


def one(job: tuple[dict[str, Any], list[str]]) -> list[dict[str, Any]]:
    from astramesh.forecast.replay import StormSeries

    storm, files = job
    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt = BeltMap.load(mk.OUT)
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(mk.read(polar.RAW / f))
    tot: dict[tuple[float, str], float] = {}

    def add(lim: float, key: str, x: Array) -> None:
        tot[lim, key] = tot.get((lim, key), 0.0) + float(x.sum()) * polar.SAMPLE_S

    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        free = polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG)
        told = BeltAtHeight.build(field, mk.HEIGHT_KM[sat]).flux(belt, d["lat"], d["lon"])
        box, pfu = mk.belt_samples(d), mk.upper_flux(d)
        shell = 1 / np.cos(np.radians(lam)) ** 2  # of the dipole, the same for all longitudes
        south = d["lat"] < 0
        ring = (shell >= SHELLS[0]) & (shell < SHELLS[1]) & free & south
        valid = np.min([d[k] for k in ("p6", "p7", "p8", "p9")], axis=0) >= 0
        valid &= ~((d["p6"] > 50) & (d["p9"] > 0.95 * d["p6"]))
        near = (d["lon"] > BOX_LON[0]) & (d["lon"] < BOX_LON[1]) & (d["lat"] > BOX_LAT[0])
        for lim in polar.LIMITS_PFU:
            work = free & ~widened(told >= lim, int(study.GUARD_S // polar.SAMPLE_S) + 1)
            for name, ratio in RATIOS.items():
                hot = box & (pfu >= lim) & ~electrons(d, lam, ratio)
                add(lim, f"danger_s_{name}", hot)
                add(lim, f"allowed_s_{name}", hot & work)
            for where, m in (("box", near), ("elsewhere", ~near)):
                add(lim, f"ring_{where}_s", ring & valid & m & work)
                add(lim, f"ring_{where}_hot_s", ring & valid & m & work & (pfu >= lim))
    keys = list(dict.fromkeys(k for _, k in tot))
    return [{"storm": storm["name"], "limit_pfu": lim, **{k: tot[lim, k] for k in keys}}
            for lim in polar.LIMITS_PFU]  # fmt: skip


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    res: dict[str, Any] = {}
    for lim in polar.LIMITS_PFU:
        mine = [r for r in rows if r["limit_pfu"] == lim]
        out: dict[str, Any] = {}
        for name in RATIOS:
            d, a = f"danger_s_{name}", f"allowed_s_{name}"
            total = sum(r[d] for r in mine)
            long = {r["storm"]: r[a] / r[d] for r in mine if r[d] >= polar.MIN_STORM_H * 3600}
            share = sum(r[a] for r in mine) / total if total else 0.0
            over = sorted(s for s, v in long.items() if v > polar.SHARE_STORM)
            out[f"filter_{name}"] = {
                "danger_s": total, "allowed_s": sum(r[a] for r in mine),
                "share_allowed": round(share, 5),
                "worst_storm_share": round(max(long.values(), default=0.0), 5),
                "storms_above_5_percent": over,
                "mark_A": share <= polar.SHARE_ALL and not over,
            }  # fmt: skip
        for where in ("box", "elsewhere"):
            seen, hot = (sum(r[f"ring_{where}_{k}"] for r in mine) for k in ("s", "hot_s"))
            out[f"ring_{where}"] = {"seen_h": round(seen / 3600, 1), "hot_s": hot,
                                    "share": round(hot / seen, 6) if seen else None}  # fmt: skip
        res[f"{lim:.0f}"] = out
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git = ps.git_state(ps.ROOT)
    files: dict[str, list[str]] = {}
    with polar.PINS.open(newline="") as f:
        for p in csv.DictReader(f):
            files.setdefault(p["storm"], []).append(p["file"].rsplit("/", 1)[1])
    jobs = {s["name"]: (s, files[s["name"]]) for s in polar.test_storms() if s["name"] in files}
    saved = (args.out / "partial", git["commit"] + ("-dirty" if git["dirty"] else ""))
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(args.workers) as ex:
        for part in study.resumed(ex, one, jobs, *saved):
            rows += part
    rows.sort(key=lambda r: r["storm"])
    ps._write(args.out / "belt_electrons.csv", rows)
    meta = {"experiment": "Electrons where the belt study allows work (DL-191)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms_measured": len(jobs),
            "added_after_the_result_of": "DL-190", "limits": summarize(rows)}  # fmt: skip
    (args.out / "belt_electrons_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
