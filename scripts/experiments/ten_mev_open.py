"""Where the danger lies that DL-241 found open at 10 MeV. Done with the result known: no marks.

Runs the storms of ``ten_mev_check.py`` again with its own functions and keeps what the scoring adds
up: every sample that counts as danger, by either estimate, where the rule lets a payload work
(``ten_mev_open.csv``), and by storm, satellite, estimate and limit (``ten_mev_after.csv``):

 low      danger measured and open if the estimate were a fifth too low (its value / 0.8),
 west     the part in the strip just west of the box that leaves out the South Atlantic. On quiet
          days 81 of the 84 samples that look like 10 pfu lie there (``ten_mev_quiet.csv``): it
          is the inner radiation belt,
 trapped, no_p7, goes: open samples that only the electron rule sets aside, by the first reason that
          holds, and ``near`` those of them within 15 deg of the believed edge. Margin and guard
          together leave nothing open closer than about 11.

The sums of the danger left open must equal the recorded table, or it stops.

    uv run python scripts/experiments/ten_mev_open.py --out <dir of ten_mev_check.csv> --workers 4
    uv run python scripts/experiments/ten_mev_open.py --out <dir> --zone        # then, 1 worker
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ten_mev_check as tm

from astramesh.dynamics import field_latitude as fl
from astramesh.dynamics import radiation_belt as rb

NEAR_DEG, LOW = 15.0, 0.8
WEST_LAT, WEST_LON = (-25.0, 5.0), (-145.0, -115.0)
BOX_LAT, BOX_LON = 61.0, (-116.0, 56.0)
Array = np.ndarray
Rows = list[dict[str, Any]]


def box_grid(field: Any, height_km: float) -> fl.FieldLatitude:
    """The grid of ``FieldLatitude.build`` where the check reads it: south of 20 deg S in the box of
    the South Atlantic. Elsewhere NaN, which counts as not beyond L = 3."""
    lat = np.arange(fl.LAT0_DEG, 90.0 + fl.DLAT_DEG / 2, fl.DLAT_DEG)
    lon = np.arange(-180.0, 180.0 + fl.DLON_DEG / 2, fl.DLON_DEG)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    inside = (la <= BOX_LAT) & (lo >= BOX_LON[0]) & (lo <= BOX_LON[1])
    south = np.full(la.shape, np.nan)
    at = fl.position_km(-la[inside], lo[inside], height_km)
    south[inside] = fl.latitude(field.b_and_l(at, fl.STEP_KM, fl.FAR_L)[1])
    return fl.FieldLatitude(np.full(la.shape, np.nan), south)


def west(lat: Array, lon: Array) -> Array:
    return np.asarray((lat >= WEST_LAT[0]) & (lat <= WEST_LAT[1])
                      & (lon >= WEST_LON[0]) & (lon <= WEST_LON[1]))  # fmt: skip


def quiet() -> Rows:
    """The samples behind ``tm.quiet_days`` at 10 pfu, one by one."""
    out: Rows = []
    for p in tm.wz.pins(tm.mk.PINS):
        name = p["file"].rsplit("/", 1)[1]
        d = tm.read_text(tm.polar.RAW / name)
        if len(d["t"]) == 0:
            continue
        lam = tm.polar.invariant_lat(d, float(d["t"][0]))
        use = tm.polar.usable(d) & (d["up"] >= 0) & (d["side"] >= 0)
        believed = np.full(len(lam), tm.polar.cutoffs(np.zeros(1))[0])
        free = use & tm.polar.cleared(d["t"], lam, believed, tm.polar.MARGIN_DEG)
        n = tm.net(d, lam, use)
        found = tm.estimates(d, lam, use, np.full(len(lam), np.nan), use)
        for e, (pfu, electrons) in found.items():
            for j in np.flatnonzero(free & (pfu >= tm.SETS["small"][0]) & ~electrons):
                out.append({
                    "satellite": name.split("_")[1], "estimate": e,
                    "t_unix": round(float(d["t"][j])), "lat": round(float(d["lat"][j]), 2),
                    "lon": round(float(d["lon"][j]), 2), "invariant_lat": round(float(lam[j]), 2),
                    "pfu": round(float(pfu[j]), 2),
                    **{f"{c}_net_cps": round(float(n[c][j]), 3)
                       for c in ("up", "side", "p6", "p7")},
                    "west": bool(west(d["lat"][j], d["lon"][j])),
                })  # fmt: skip
    return out


def reasons(n: dict[str, Array], pfu: Array, most: Array, estimate: str) -> dict[str, Array]:
    """The parts of the electron rule, each without the samples of those before it."""
    trapped = (n["side"] >= tm.SIDE_CPS) & (n["side"] > tm.SIDE_RATIO * n["up"])
    goes = pfu > tm.GOES_TIMES * np.maximum(np.nan_to_num(most, nan=np.inf), tm.GOES_FLOOR)
    if estimate == "B":  # there the telescopes only confirm
        trapped = np.zeros(len(pfu), dtype=bool)
    return {"trapped": trapped, "no_p7": ~trapped & ~goes, "goes": ~trapped & goes}


def one(job: tuple[str, str]) -> tuple[Rows, Rows]:
    kept: list[dict[str, Any]] = []
    estimates, left_open = tm.estimates, tm.rf.left_open

    def see(d: Any, lam: Array, use: Array, most: Array, quiet: Array) -> Any:
        out = estimates(d, lam, use, most, quiet)
        kept.append({"d": d, "lam": lam, "most": most, "net": tm.net(d, lam, quiet), "parts": []})
        return out

    def score(part: Any, rules: Any, limits: Any) -> Any:
        kept[-1]["parts"].append(part[0])
        return left_open(part, rules, limits)

    with (
        mock.patch.object(tm.rf.FieldLatitude, "build", box_grid),
        mock.patch.object(tm, "estimates", see),
        mock.patch.object(tm.rf, "left_open", score),
    ):
        rows = tm.one(job)
    samples: Rows = []
    limits = tm.SETS[job[0]]
    for i, r in enumerate(rows):
        k = kept[i // (2 * len(limits))]
        e = tm.ESTIMATES.index(r["estimate"])
        x, q = k["parts"][e], float(r["limit_pfu"])
        free = tm.rf.works(x, tm.rf.TODAY)
        below = x["seen"] - k["lam"]
        low = x["use"] & (x["pfu"] >= LOW * q) & ~x["electrons"]
        r["danger_low_s"], r["open_low_s"] = tm.wz.seconds(low), tm.wz.seconds(low & free)
        strip = west(k["d"]["lat"], k["d"]["lon"])
        hot = x["use"] & (x["pfu"] >= q) & ~x["electrons"]
        r["danger_west_s"], r["open_west_s"] = (tm.wz.seconds(v & strip) for v in (hot, hot & free))
        r["danger_low_west_s"] = tm.wz.seconds(low & strip)
        r["open_low_west_s"] = tm.wz.seconds(low & free & strip)
        aside = x["use"] & (x["pfu"] >= q) & x["electrons"] & free
        r["aside_west_s"] = tm.wz.seconds(aside & strip)
        for name, why in reasons(k["net"], x["pfu"], k["most"], r["estimate"]).items():
            r[f"{name}_s"] = tm.wz.seconds(aside & why)
            r[f"{name}_near_s"] = tm.wz.seconds(aside & why & (below <= NEAR_DEG))
        if q > min(limits):
            continue
        for j in np.flatnonzero(x["use"] & (x["pfu"] >= q) & ~x["electrons"] & free):
            other = k["parts"][1 - e]
            samples.append({
                "set": job[0], "storm": job[1], "satellite": r["satellite"], "used": r["used"],
                "estimate": r["estimate"], "t_unix": round(float(k["d"]["t"][j])),
                "lat": round(float(k["d"]["lat"][j]), 2), "lon": round(float(k["d"]["lon"][j]), 2),
                "invariant_lat": round(float(k["lam"][j]), 2),
                "below_edge_deg": round(float(below[j]), 2),
                "pfu": round(float(x["pfu"][j]), 2), "other_pfu": round(float(other["pfu"][j]), 2),
                "other_electrons": bool(other["electrons"][j]),
                "goes_pfu": round(float(x["goes"][j]), 2),
                "goes_hour_pfu": round(float(k["most"][j]), 2),
                **{f"{c}_net_cps": round(float(k["net"][c][j]), 3)
                   for c in ("up", "side", "p6", "p7")},
            })  # fmt: skip
    return rows, samples


def in_zone(samples: Rows, heights: tuple[float, ...] = (840.0, 525.0)) -> dict[str, Any]:
    """How many of the open samples nearer the equator than 30 deg lie in the wider closed zone of
    DL-212: by its definition anywhere on Earth, and as coded, which ends at 120 deg W."""
    by: dict[int, list[tuple[float, float]]] = {}
    for r in samples:
        if str(r["used"]) == "True" and float(r["invariant_lat"]) < 30:
            year = dt.datetime.fromtimestamp(int(r["t_unix"]), dt.UTC).year
            by.setdefault(year, []).append((float(r["lat"]), float(r["lon"])))
    out = {f"{h:g}_km": {"samples": 0, "in_zone": 0, "in_zone_as_coded": 0} for h in heights}
    for year, places in sorted(by.items()):
        lat, lon = np.array(places).T
        field = rb.Field.load(tm.mk.IGRF, year + 0.5)
        foot = rb.weakest_at_foot(field)
        box = ((lat >= rb.BOX_LAT[0]) & (lat <= rb.BOX_LAT[1])
               & (lon >= rb.BOX_LON[0]) & (lon <= rb.BOX_LON[1]))  # fmt: skip
        for h in heights:
            hit = rb.trapped(
                *field.b_and_l(fl.position_km(lat, lon, h), fl.STEP_KM, fl.FAR_L), foot
            )
            own = out[f"{h:g}_km"]
            for k, v in (("samples", len(lat)), ("in_zone", hit.sum()),
                         ("in_zone_as_coded", (hit & box).sum())):  # fmt: skip
                own[k] += int(v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--zone", action="store_true", help="only place the open samples in the zone")
    args = ap.parse_args()
    if args.zone:
        git = tm.git_state(tm.ps.ROOT)
        found = in_zone(tm.recorded(args.out / "ten_mev_open.csv"))
        meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "after_the_result": True,
                "result": found}  # fmt: skip
        (args.out / "ten_mev_zone_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
        print(json.dumps(found, indent=1))
        return 0
    key = ("set", "storm", "satellite", "estimate", "limit_pfu")
    told = {tuple(str(r[k]) for k in key): r for r in tm.recorded(args.out / "ten_mev_check.csv")}
    jobs = [(k, s) for k in tm.SETS
            for s in sorted(tm.rs.storms() if k == "recent" else tm.files_of(k))]  # fmt: skip
    rows: Rows = []
    samples: Rows = []
    with ProcessPoolExecutor(args.workers) as ex:
        for a, b in ex.map(one, jobs):
            rows += a
            samples += b
    for r in rows:
        t = told.pop(tuple(str(r[k]) for k in key))
        for c in ("time_s", "cleared_s", "danger_s", "open_s", "danger_all_s", "open_all_s"):
            if float(t[c]) != float(r[c]):
                raise SystemExit(f"{[r[k] for k in key]}: {c} is {r[c]}, recorded {t[c]}")
    if told:
        raise SystemExit(f"{len(told)} recorded rows are missing")
    keep = [*key, "used", *[c for c in rows[0] if c.endswith(("_low_s", "_west_s"))],
            *[c for c in rows[0] if c.split("_")[0] in ("trapped", "no", "goes")]]  # fmt: skip
    tm.save(args.out, "ten_mev_after", [{k: r[k] for k in keep} for r in rows],
            {"after_the_result": True, "rows_equal_to_the_recorded": len(rows)})  # fmt: skip
    tm.save(args.out, "ten_mev_open", samples, {"after_the_result": True, "samples": len(samples)})
    calm = quiet()
    told_west = {
        "after_the_result": True,
        "samples": len(calm),
        "west": sum(r["west"] for r in calm),
    }
    tm.save(args.out, "ten_mev_quiet", calm, told_west)
    return 0


if __name__ == "__main__":
    sys.exit(main())
