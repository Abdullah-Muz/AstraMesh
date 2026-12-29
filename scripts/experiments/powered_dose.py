"""How many protons does a payload meet while it is powered, with each kind of protection? (DL-226)

Every result so far counts time above a flux limit. Some parts are harmed by what builds up instead,
and some of those more when they are powered. Switching off keeps no proton out, so the two kinds of
protection differ only in how much arrives with the power on. That is measured here, with the
omnidirectional detectors of the POES and MetOp satellites above 16, 35 and 70 MeV (P6, P7, P8),
flown through each storm once with the conventional shutdown and once with per pass.

*Protection:* the supervisor's alarm for each limit, replayed as in ``shutdown_ceiling``. Per pass
adds the samples that its rule clears on the satellite's own track (``polar_cutoff_check.cleared``).

*Counts:* the rate less the cosmic background, which is the satellite's own mean by 5 deg of
invariant latitude while the flux at geostationary orbit is below 1 pfu. Counts that only electrons
can explain are left out of P6. Cosmic rays weaken after a storm, so small sums can come out below
0. The *upper value* therefore adds up only the blocks of 80 s that lie above the background; noise
alone makes it a few per cent of the cosmic background. Shares of the storm's own counts need no
detector response. Counts are not dose.

*The belt* (the box over the South Atlantic) is kept apart and given in *belt days:* the counts of
an average quiet day there. Three cases: no closed zone, the belt map's zone, and the wider zone of
DL-212 closed during an alarm.

Marks, set on the 26 large storms of even years (``--set choose``) before the others were read:

 S  Storm protons: over the 18 large storms of odd years, the upper value of what per pass adds with
    the power on is at most 1 % of the storms' counts, at each energy and each of the six limits.
 W  The same is at most 5 % on every such storm with 1e6 counts or more at that energy.
 B  The belt: with the wider zone closed during alarms, per pass adds at most a tenth of the belt
    counts that it adds without a zone, at each energy, with a fifth of the limits (10, 20, 40 pfu).

    uv run python scripts/experiments/powered_dose.py --out <dir> --set choose | large | small
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import real_field_map as rf
import shutdown_ceiling as ceiling
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BeltAtHeight,
    BeltMap,
    Field,
    coordinates_in_box,
    trapped,
    weakest_at_foot,
)
from astramesh.evaluation.manifest import git_state

CHANNELS = {"p6": 16, "p7": 35, "p8": 70}  # above this energy [MeV]
LIMITS = (10.0, 20.0, 40.0, 50.0, 100.0, 200.0)
FIFTH = LIMITS[:3]
ZONES = ("none", "map", "alarm")
QUIET_PFU, BIN_DEG, MIN_SAMPLES, MIN_BINS = 1.0, 5.0, 50, 5
BLOCK = 5  # samples of 16 s
SHARE, SHARE_STORM, STORM_COUNTS, TENTH = 0.01, 0.05, 1e6, 0.1
Array = np.ndarray


def background(rate: Array, lam: Array, quiet: Array) -> tuple[Array, bool]:
    """Mean rate of the quiet samples at the same invariant latitude; (it, measured here?)."""
    b = np.minimum((lam // BIN_DEG).astype(int), 17)
    at = [k for k in range(18) if (quiet & (b == k)).sum() >= MIN_SAMPLES]
    if len(at) < MIN_BINS:
        return polar.background(lam), False
    mean = [float(rate[quiet & (b == k)].mean()) for k in at]
    return np.asarray(np.interp(b, at, mean)), True


def upper(x: Array) -> float:
    """Sum of the blocks above 0, so that a weaker background cannot hide what others hold."""
    n = -(-len(x) // BLOCK) * BLOCK
    return float(np.maximum(np.pad(x, (0, n - len(x))).reshape(-1, BLOCK).sum(axis=1), 0).sum())


def alarms(storm: str) -> tuple[Any, dict[float, Array]]:
    """The scene, and by limit the steps on which the conventional shutdown lets a payload work."""
    sc = ceiling.scene(storm)
    out: dict[float, Array] = {}
    for d in (5, 1):
        on = rf.protections(sc, d, "baseline")[0]
        for j in range(sc.lam.shape[1]):
            out.setdefault(sc.rp.tolerance_pfu(j) / d, on[:, j])
    return sc, out


def one(job: tuple[str, str]) -> list[dict[str, Any]]:
    from astramesh.forecast.replay import StormSeries

    kind, storm = job
    files = rf.files_of(kind)[storm]
    wz.intact(files, wz.PINS if kind == "small" else polar.PINS)
    facts = (ps.storms(ps.SMALL) if kind == "small" else
             {s["name"]: s for s in polar.test_storms()})[storm]  # fmt: skip
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt, foot = BeltMap.load(mk.OUT), weakest_at_foot(field)
    sc, usual = alarms(storm)
    slots = 8 * 86400 // 300
    goes = np.array([np.nan if (f := ser.truth(int((t0 + 300 * k) * 1e9))) is None else f
                     for k in range(slots)])  # fmt: skip
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(polar.read(polar.RAW / f))
    rows = []
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        d = {k: v[np.abs(d["lat"]) <= 90] for k, v in d.items()}
        if len(d["t"]) == 0:
            continue
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        step = np.floor((d["t"] - sc.t[0] / 1e9) / sc.step_s).astype(np.int64)
        ran = (step >= 0) & (step < len(sc.t) - 1)
        step = np.clip(step, 0, len(sc.t) - 2)
        now = goes[np.clip(((d["t"] - t0) // 300).astype(int), 0, slots - 1)]
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        good = ran & polar.usable({**d, "lon": np.full(len(lam), 180.0)})
        away = good & polar.usable(d)
        box = good & ~away
        free = polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG)
        _, electrons = polar.flux(d, lam)
        grid = BeltAtHeight.build(field, mk.HEIGHT_KM[sat])
        told = grid.flux(belt, d["lat"], d["lon"])
        wide = trapped(*coordinates_in_box(grid, d["lat"], d["lon"]), foot)
        for c in CHANNELS:
            fine = away & ~(electrons if c == "p6" else np.zeros(len(lam), dtype=bool))
            level, own = background(d[c], lam, fine & (now < QUIET_PFU))
            x = (d[c] - level) * polar.SAMPLE_S
            quiet = box & (now < QUIET_PFU)
            facts_c = {"set": kind, "storm": storm, "satellite": sat, "channel": c,
                       "own_background": int(own), "storm_counts": x[fine].sum(),
                       "days": wz.seconds(good) / 86400,
                       "quiet_days": wz.seconds(good & (now < QUIET_PFU)) / 86400,
                       "belt_quiet_counts": x[quiet].sum()}  # fmt: skip
            for lim in LIMITS:
                on = usual[lim][step]
                add = free & ~on
                known = told >= lim
                shut = {"none": np.zeros(len(lam), dtype=bool), "map": wz.closed(known),
                        "alarm": wz.closed(known | wide)}  # fmt: skip
                row = {**facts_c, "limit_pfu": lim, "off_days": wz.seconds(good & ~on) / 86400,
                       "conventional": x[fine & on].sum(), "added": x[fine & add].sum(),
                       "added_upper": upper(np.where(fine & add, x, 0.0)),
                       "belt_conventional": x[box & on].sum(),
                       **{f"belt_added_{z}": x[box & add & ~shut[z]].sum()
                          for z in ZONES}}  # fmt: skip
                rows.append({k: round(float(v), 4) if isinstance(v, float) else v
                             for k, v in row.items()})  # fmt: skip
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def total(rs: list[dict[str, Any]], k: str) -> float:
        return sum(float(r[k]) for r in rs)

    res: dict[str, Any] = {"energies": {}}
    s = w = b = True
    for c, mev in CHANNELS.items():
        out: dict[str, Any] = {}
        for lim in LIMITS:
            mine = [r for r in rows if r["channel"] == c and float(r["limit_pfu"]) == lim]
            all_, n = total(mine, "storm_counts"), total(mine, "days") / 8  # satellite-storms
            day = total(mine, "belt_quiet_counts") / total(mine, "quiet_days")
            each = {}
            for name in sorted({r["storm"] for r in mine}):
                own = [r for r in mine if r["storm"] == name]
                if total(own, "storm_counts") >= STORM_COUNTS:
                    each[name] = total(own, "added_upper") / total(own, "storm_counts")
            worst = max(each, key=lambda k: each[k], default=None)
            belt = {z: total(mine, f"belt_added_{z}") for z in ZONES}
            share = total(mine, "added_upper") / all_
            out[f"{lim:g}"] = {
                "met_powered_share": round(total(mine, "conventional") / all_, 5),
                "added_share": round(total(mine, "added") / all_, 6),
                "added_share_upper": round(share, 6),
                "storms_counted": len(each), "worst_storm": worst,
                "worst_share_upper": round(each[worst], 5) if worst else None,
                "off_days_per_storm": round(total(mine, "off_days") / n, 2),
                "belt_days_per_storm": {
                    "conventional": round(total(mine, "belt_conventional") / day / n, 2),
                    **{f"added_{z}": round(v / day / n, 3) for z, v in belt.items()}},
            }  # fmt: skip
            s &= share <= SHARE
            w &= all(v <= SHARE_STORM for v in each.values())
            if lim in FIFTH:
                b &= belt["alarm"] <= TENTH * belt["none"]
        res["energies"][f"above {mev} MeV"] = {
            "storm_in_belt_days": round(all_ / day / n, 2), "limits": out}  # fmt: skip
    res["satellite_storms"] = len({(r["storm"], r["satellite"]) for r in rows})
    res["storms"] = len({r["storm"] for r in rows})
    res["marks"] = {"S": bool(s), "W": bool(w), "B": bool(b)}
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--set", choices=("choose", "large", "small"), required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(args.set, s) for s in sorted(rf.files_of(args.set))]
    rows: list[dict[str, Any]] = []
    for job, r, _ in run_jobs(one, jobs, args.out, args.workers,
                              provenance(ps.ROOT, Path(__file__))):  # fmt: skip
        rows += r
        print(*job, flush=True)
    rows.sort(key=lambda r: (r["storm"], r["satellite"], r["channel"], r["limit_pfu"]))
    git, res = git_state(ps.ROOT), summarize(rows)
    rf.write(args.out / f"powered_dose_{args.set}.csv", rows)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "result": res}
    (args.out / f"powered_dose_{args.set}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
