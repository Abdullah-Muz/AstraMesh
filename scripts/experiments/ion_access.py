# /// script
# dependencies = ["cdflib==1.3.17", "numpy", "scipy", "pydantic", "pyyaml"]
# ///
"""Do solar heavy ions reach the region that ``supervisor.per_pass`` opens? (DL-242)

The rule was fitted and tested on protons above 10 to 16 MeV. Ions that get through a shield are
faster and carry less charge for their mass, so the Earth's field turns them back nearer to the
equator.

    R="uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy --with pydantic \
       --with pyyaml python scripts/experiments/ion_access.py"          (with PYTHONPATH=src)
    $R --derive --out <dir>                 # arithmetic only: energy, rigidity, latitude
    $R --fetch --data <dir>                 # SAMPEX files, about 1.5 GB
    $R --measure --data <dir> --out <dir> --workers 4

*Derived:* the energy that He, O and Fe need to get through 2 to 20 mm of aluminium. NIST's PSTAR
range at the same speed times A / Z^2 (tested against NIST's ASTAR for He and the code CATIMA for O
and Fe). With the measured charge (Caltech's table) that gives the rigidity, and with the cutoff
that Ogliore et al. (2001) measured on SAMPEX, R = 15.062 cos^4(L) - 0.363 GV, the latitude.

*Measured:* 6-s fluxes of the telescope MAST on SAMPEX (450 to 680 km, 82 deg) for ions of Z >= 6.
Its channels sort ions by depth: *thin* (oxygen of 19 to 52 MeV per nucleon) and *thick* (76 to
156, from March 2000 without an upper end). Only times with 10 pfu or more at GOES count. The rule
is flown on SAMPEX's own track, as in DL-180. MAST gave nothing for half of the time or more
below 54 deg, so counts are not summed: in each cell of 3 deg of latitude, open and closed, the mean
flux is multiplied by all the time that the satellite spent there.

*Ions that are there every day* (cosmic rays, anomalous cosmic rays): the mean flux at the same
latitude on quiet days (below 1 pfu, within 200 days, same side of the failure of a MAST detector
on 1 March 2000) is taken off. The South Atlantic is left out as in DL-180, for trapped ions.

*Marks* are in the decision log, DL-242, and in ``verdict``.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import sys
import urllib.request
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))

ROOT = Path(__file__).resolve().parents[2]
Array = np.ndarray
# -- derived
ATOMIC_MEV, PROTON_U, AL_G_CM3 = 931.494, 1.00728, 2.699
IONS = {"He": (4.0026, 2), "O": (15.995, 8), "Fe": (55.935, 26)}
DEPTHS_MM = (2.0, 5.0, 10.0, 20.0)
MARGIN_DEG, GUARD_S = 5.0, 120.0
QUIET_EDGE_DEG = 65.2
# -- measured
URL = "https://spdf.gsfc.nasa.gov/pub/data/sampex/combined_cdaweb"
KINDS = ("all_flux-6s", "orbit-attitude_6s")
STEP_S, LAST_DAY = 6.0, dt.date(2004, 6, 30)
STORM_PFU, QUIET_PFU, QUIET_DAYS, NEAR_DAYS, POOL_DAYS = 10.0, 1.0, 3, 45, 200
DETECTOR_LOST = dt.date(2000, 3, 1)
#: name -> (variable, columns, width [MeV per nucleon] of each)
CHANNELS = {
    "thin": ("zGT2_DIF_FLX", (2, 3, 4), (3.5, 8.2, 20.7)),
    "thick": ("zGT2_DIF_FLX", (6, 7), (36.8, 43.0)),
    "helium": ("He_dif_flux", (2,), (7.0,)),
    "protons": ("Prot_Dif_Flux", (1,), (8.0,)),
}
SIGMA = {"zGT2_DIF_FLX": "zGT2_FLX_SIG", "He_dif_flux": "He_flx_sigma",
         "Prot_Dif_Flux": "Prot_flx_sigma"}  # fmt: skip
CELLS = np.arange(0.0, 91.0, 3.0)
# -- marks
SHARE_ALL, SHARE_STORM, STORM_COUNTS = 0.01, 0.05, 200.0
LESKE_DEG, EDGE_TOLERANCE_DEG = 64.2, 1.5


# -- arithmetic -------------------------------------------------------------------------------
def through(ion: str, depth_mm: float) -> float:
    """Energy per nucleon [MeV] of an ion that just gets through: at the same speed its range is
    that of a proton times A / Z^2 (masses in proton masses)."""
    import shield_dose as sd

    e, _, r = sd.pstar("al")
    a, z = IONS[ion]
    need = depth_mm / 10 * AL_G_CM3 * z * z / (a / PROTON_U)
    return float(sd.loglog(np.array([need]), r, e)[0]) / PROTON_U


def rigidity_gv(ion: str, mev_per_nucleon: float | Array, charge: float) -> Array:
    a, e = IONS[ion][0], np.asarray(mev_per_nucleon)
    return np.asarray(a / charge * np.sqrt(e * (e + 2 * ATOMIC_MEV)) / 1000)


def quiet_edge_deg(gv: float | Array) -> Array:
    """Invariant latitude that ions of this rigidity reach (Ogliore et al. 2001, 0.5 to 1.7 GV
    measured, said to be useful from about 0.2 to 15 GV)."""
    c4 = np.clip((np.asarray(gv) + 0.363) / 15.062, 0, 1)
    return np.asarray(np.degrees(np.arccos(c4**0.25)))


def charges(ion: str) -> list[float]:
    """Lowest and highest measured mean charge, and the bare nucleus."""
    if ion == "He":
        return [2.0]
    with (ROOT / "configs/data/ions/charge_states.csv").open() as f:
        got = [float(r["charge"]) for r in csv.DictReader(x for x in f if x[0] != "#")
               if r["ion"] == ion]  # fmt: skip
    return [min(got), max(got), float(IONS[ion][1])]


def track(height_km: float = 525.0, inclination: float = 97.5, days: int = 5) -> Array:
    """Invariant latitude every 10 s on a circular orbit over the turning Earth."""
    from astramesh.dynamics.geomagnetic import dipole_axis, invariant_latitude_deg

    r = 6371.2 + height_km
    t, i = np.arange(0, days * 86400.0, 10.0), math.radians(inclination)
    u = t * math.sqrt(398600.4418 / r**3)
    turn = t * 2 * math.pi / 86400  # of the Earth against a sun-synchronous plane
    x, y = np.cos(u), np.sin(u) * math.cos(i)
    pos = [x * np.cos(turn) + y * np.sin(turn), y * np.cos(turn) - x * np.sin(turn),
           np.sin(u) * math.sin(i)]  # fmt: skip
    return invariant_latitude_deg(np.column_stack(pos) * r * 1000, dipole_axis(2001.0))


def cleared(lam: Array, cutoff: Array, step_s: float) -> Array:
    """The per-pass rule: every sample within the guard lies more than the margin below."""
    k = int(GUARD_S // step_s) + 1
    out = np.zeros(len(lam), dtype=bool)
    if len(lam) > 2 * k:
        top = np.lib.stride_tricks.sliding_window_view(lam, 2 * k + 1).max(axis=1)
        out[k:-k] = top < cutoff[k:-k] - MARGIN_DEG
    return out


def derive() -> list[dict[str, Any]]:
    lam = track()
    is_open = cleared(lam, np.full(len(lam), QUIET_EDGE_DEG), 10.0)
    grid = np.arange(0.0, 90.01, 0.1)
    reached = np.array([(lam >= g).mean() for g in grid])
    leaks = np.array([(is_open & (lam >= g)).mean() for g in grid])

    def part(edge: float) -> float:
        return float(np.interp(edge, grid, leaks) / np.interp(edge, grid, reached))

    rows = []
    for ion in IONS:
        for depth in DEPTHS_MM:
            least = through(ion, depth)
            for q in charges(ion):
                gv = float(rigidity_gv(ion, least, q))
                edge = float(quiet_edge_deg(gv))
                row = {"ion": ion, "depth_mm": depth, "mev_per_nucleon": round(least, 1),
                       "charge": q, "rigidity_gv": round(gv, 3), "reaches_deg": round(edge, 1),
                       "open_share_just_through": float(f"{part(edge):.3g}")}  # fmt: skip
                e = np.geomspace(least, 100 * least, 2000)
                at = quiet_edge_deg(rigidity_gv(ion, e, q))
                for gamma in (3, 5):
                    w = e ** (1.0 - gamma)
                    share = (w * np.interp(at, grid, leaks)).sum()
                    share /= (w * np.interp(at, grid, reached)).sum()
                    row[f"open_share_spectrum_{gamma}"] = float(f"{share:.3g}")
                rows.append(row)
    print(f"highest latitude of open time: {lam[is_open].max():.1f} deg;",
          f"time open {is_open.mean():.3f}; open above 50, 55 deg:",
          *(f"{(is_open & (lam > x)).mean():.4f}" for x in (50, 55)))  # fmt: skip
    return rows


# -- which days -------------------------------------------------------------------------------
def storms() -> list[dict[str, Any]]:
    import polar_cutoff_check as polar

    got = [s for s in polar.test_storms() if dt.date.fromisoformat(s["window_start_utc"])
           + dt.timedelta(days=8) <= LAST_DAY]  # fmt: skip
    return sorted(got, key=lambda s: str(s["window_start_utc"]))


def series(facts: dict[str, Any]) -> Any:
    from astramesh.forecast.replay import StormSeries

    return StormSeries.load(facts["series_file"], facts["series_sha256"])


def storm_days(facts: dict[str, Any]) -> list[dt.date]:
    """Days of the window with a GOES record of 10 pfu or more."""
    s = series(facts)
    at = s.start_ns + np.flatnonzero(np.asarray(s.truth_pfu) >= STORM_PFU) * s.step_ns
    return sorted({dt.datetime.fromtimestamp(x / 1e9, dt.UTC).date() for x in at.tolist()})


def quiet_choice(level: dict[dt.date, float], windows: list[dt.date],
                 first: dt.date) -> list[dt.date]:  # fmt: skip
    """The nearest days below 1 pfu throughout, outside every window. ``level``: highest record
    of each day that has at least 90 % of its records."""
    busy = {w + dt.timedelta(days=k) for w in windows for k in range(8)}
    ok = [d for d, x in level.items() if x < QUIET_PFU and d not in busy
          and abs((d - first).days) <= NEAR_DAYS]  # fmt: skip
    return sorted(sorted(ok, key=lambda d: (abs((d - first).days), d))[:QUIET_DAYS])


def plan() -> list[tuple[str, str, dt.date]]:
    """(storm, "storm" or "quiet", day) of every day that is needed."""
    import make_past_storms as mp

    known = [s for s in storms()]
    first = {s["name"]: dt.date.fromisoformat(s["window_start_utc"]) for s in known}
    level: dict[dt.date, float] = {}
    months = sorted(
        {
            (d.year, d.month)
            for f in first.values()
            for d in (f + dt.timedelta(days=k) for k in range(-NEAR_DAYS, NEAR_DAYS + 1))
        }
    )
    for m in months:  # NOAA's main satellite of the time first, as for the storms themselves
        names = (ROOT / "data/raw/DS-13" / mp.goes_name(sat, m) for sat in mp.order(m))
        path = next((f for f in names if f.exists()), None)
        if path is None:
            continue
        t, x = mp.read_goes(path)
        day = t.astype("datetime64[ns]").astype("datetime64[D]")
        for d in np.unique(day):
            v = x[day == d]
            if np.isfinite(v).sum() >= 0.9 * 288:
                level[d.item()] = float(np.nanmax(v))
    out: list[tuple[str, str, dt.date]] = []
    for s in known:  # in order of time; a day in two windows counts for the first storm
        taken = {d for _, kind, d in out if kind == "storm"}
        out += [(s["name"], "storm", d) for d in storm_days(s) if d not in taken]
        out += [(s["name"], "quiet", d) for d in
                quiet_choice(level, list(first.values()), first[s["name"]])]  # fmt: skip
    return out


def file_name(kind: str, day: dt.date) -> str:
    return f"sampex_{kind}_{day:%Y%m%d}_v01.cdf"


def fetch(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    want = [(k, d) for d in sorted({p[2] for p in plan()}) for k in KINDS]

    def one(job: tuple[str, dt.date]) -> dict[str, Any] | None:
        kind, day = job
        path = data / file_name(kind, day)
        if not path.exists():
            ask = urllib.request.Request(f"{URL}/{kind}/{day.year}/{path.name}",
                                         headers={"User-Agent": "table-download/1.0"})  # fmt: skip
            try:
                with urllib.request.urlopen(ask, timeout=180) as r:
                    path.write_bytes(r.read())
            except OSError as e:
                if "404" not in str(e):
                    raise
                return None
        body = path.read_bytes()
        return {"file": path.name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}

    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, want) if r]
    write(ROOT / "configs/data/ions/sampex_files.csv", rows)
    print(len(want), "wanted,", len(rows), "found,", sum(r["bytes"] for r in rows) / 1e9, "GB")


# -- one day ----------------------------------------------------------------------------------
def read(data: Path, day: dt.date) -> dict[str, Array] | None:
    """Fluxes with their errors, NaN where MAST or PET gave none, and the satellite's place."""
    import cdflib

    paths = [data / file_name(k, day) for k in KINDS]
    if not all(p.exists() for p in paths):
        return None
    c, o = (cdflib.CDF(p) for p in paths)
    if not np.array_equal(c.varget("Epoch"), o.varget("Epoch")):
        raise SystemExit(f"{day}: the two files have different times")
    geo = o.varget("GEO_Sphr_Pos")
    start = dt.datetime.combine(day, dt.time(), dt.UTC).timestamp()
    out = {"t": start + c.varget("Sec_of_day").astype(float), "r_km": geo[:, 0].astype(float),
           "lon": (geo[:, 1] + 180.0) % 360 - 180, "lat": geo[:, 2].astype(float),
           "l": o.varget("L_shell").astype(float)}  # fmt: skip
    for name, (var, cols, _) in CHANNELS.items():
        for k, v in (("flux", var), ("error", SIGMA[var])):
            x = c.varget(v)[:, list(cols)].astype(float)
            out[f"{name}_{k}"] = np.where(x > -1e30, x, np.nan)
    return out


def dipole_lat(d: dict[str, Array]) -> Array:
    """The simulator's invariant latitude at the satellite (geocentric place)."""
    from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg

    lat, lon = np.radians(d["lat"]), np.radians(d["lon"])
    pos = np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])
    axis = dipole_axis(decimal_year(dt.datetime.fromtimestamp(float(d["t"][0]), dt.UTC)))
    return invariant_latitude_deg(pos * d["r_km"][:, None] * 1000, axis)


def in_box(d: dict[str, Array]) -> Array:
    """The South Atlantic, as in ``polar_cutoff_check.usable``."""
    return np.asarray((d["lat"] > -60) & (d["lat"] < 15) & (d["lon"] > -115) & (d["lon"] < 55))


def tally(d: dict[str, Array], use: Array, is_open: Array, lam: Array) -> dict[str, Array]:
    """For each channel and [cell, open]: seconds there, samples measured, sum of flux times
    width, sum of its squared error, counts. ``use``: samples that belong to the study."""
    cell = np.clip(np.digitize(lam, CELLS) - 1, 0, len(CELLS) - 2)
    where = cell * 2 + is_open.astype(int)
    size = 2 * (len(CELLS) - 1)

    def add(mask: Array, w: Array) -> Array:
        return np.bincount(where[mask], w[mask], size).reshape(-1, 2)

    out = {"seconds": add(use, np.full(len(lam), STEP_S))}
    for name, (_, _, width) in CHANNELS.items():
        x, s = d[f"{name}_flux"], d[f"{name}_error"]
        ok = use & np.isfinite(x).all(axis=1)
        w = np.array(width)
        flux, err2 = (np.nan_to_num(x) * w).sum(axis=1), ((np.nan_to_num(s) * w) ** 2).sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            n = np.where((x > 0) & (s > 0), (x / s) ** 2, 0.0).sum(axis=1)
        for k, v in (("n", np.ones(len(lam))), ("sum", flux), ("err2", err2), ("counts", n)):
            out[f"{name}_{k}"] = add(ok, v)
    return out


def helium_edges(d: dict[str, Array], cutoff: Array, use: Array) -> list[float]:
    """Edge of helium of 8 to 15 MeV per nucleon at each crossing, in IGRF invariant latitude,
    moved to a quiet field with Leske's 1 deg per 19.11 nT."""
    import polar_cutoff_check as polar

    x, s = d["helium_flux"][:, 0], d["helium_error"][:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        counts = np.where((x > 0) & (s > 0), (x / s) ** 2, 0.0)
    lam = np.degrees(np.arccos(np.sqrt(1 / np.maximum(d["l"], 1.0))))
    got = polar.edges(lam, cutoff, counts, use & np.isfinite(x), d["t"])
    return [QUIET_EDGE_DEG + x for _, x in got]


def one(job: tuple[str, str, dt.date, Path]) -> tuple[str, str, str, Any, list[float]]:
    """Tally of one day. Quiet days: no difference between open and closed."""
    import polar_cutoff_check as polar

    name, kind, day, data = job
    d = read(data, day)
    if d is None:
        return name, kind, str(day), None, []
    lam, ok = dipole_lat(d), ~in_box(d)
    if kind == "quiet":
        return name, kind, str(day), tally(d, ok, np.zeros(len(lam), dtype=bool), lam), []
    s = series(next(x for x in storms() if x["name"] == name))
    hot = polar.lookup(np.asarray(s.truth_pfu), s, d["t"], 0.0) >= STORM_PFU
    now = polar.cutoffs(polar.lookup(s.sym_h_nt, s, d["t"], 0.0))
    believed = polar.cutoffs(polar.lookup(s.sym_h_nt, s, d["t"], s.latency_ns / 1e9))
    is_open = cleared(lam, believed, STEP_S)
    return (name, kind, str(day), tally(d, ok & hot, is_open, lam),
            helium_edges(d, now, ok & hot))  # fmt: skip


# -- shares and marks -------------------------------------------------------------------------
def merge(parts: list[dict[str, Array]]) -> dict[str, Array]:
    return {k: sum((p[k] for p in parts[1:]), parts[0][k].copy()) for k in parts[0]}


def share(storm: dict[str, Array], quiet: dict[str, Array], name: str,
          daily: float = 1.0) -> dict[str, float]:  # fmt: skip
    """Storm ions that arrive in open time, with a 95 % interval. ``daily``: how much of the quiet
    days' flux is taken off."""
    n, sec = storm[f"{name}_n"], storm["seconds"]
    with np.errstate(divide="ignore", invalid="ignore"):
        weight = np.where(n > 0, sec / n, 0.0)  # what one sample stands for [s]
        level = quiet[f"{name}_sum"].sum(axis=1) / quiet[f"{name}_n"].sum(axis=1)
        level_err = np.sqrt(quiet[f"{name}_err2"].sum(axis=1)) / quiet[f"{name}_n"].sum(axis=1)
    level = np.nan_to_num(level)[:, None] * daily
    seen, usual = storm[f"{name}_sum"] * weight, level * n * weight
    err2 = storm[f"{name}_err2"] * weight**2
    whole = float((seen - usual).sum())
    a, b, v = float(seen[:, 1].sum()), float(usual[:, 1].sum()), float(err2[:, 1].sum())
    counts = float(storm[f"{name}_counts"].sum())
    typical = float(err2.sum() / seen.sum()) if seen.sum() > 0 else 0.0
    lo, hi = poisson(a * a / v if v > 0 else 0.0)
    one_count = v / a if a > 0 else typical
    with np.errstate(divide="ignore", invalid="ignore"):
        usual_counts = float(np.nansum(np.where(storm[f"{name}_sum"] > 0, level * n
                             / storm[f"{name}_sum"] * storm[f"{name}_counts"], 0.0)))  # fmt: skip
    # the quiet level is itself counted, on few days for some storms
    quiet_err = np.nan_to_num(level_err) * daily * (n * weight)[:, 1]
    off = 1.96 * float(np.sqrt((quiet_err**2).sum()))
    res = {"open": a - b, "low": a - b - math.hypot(a - lo * one_count, off),
           "high": a - b + math.hypot(hi * one_count - a, off)}  # fmt: skip
    out = {k: x / whole if whole > 0 else math.nan for k, x in res.items()}
    return out | {
        "all": whole, "level_error": off, "storm_counts": counts - usual_counts,
        "open_counts": float(storm[f"{name}_counts"][:, 1].sum()),
        "open_seconds": float(sec[:, 1].sum()),
        "open_unmeasured": float(sec[:, 1][n[:, 1] == 0].sum()),
    }  # fmt: skip


def poisson(n: float) -> tuple[float, float]:
    from scipy.stats import chi2

    low = float(chi2.ppf(0.025, 2 * n) / 2) if n > 0 else 0.0
    return low, float(chi2.ppf(0.975, 2 * n + 2) / 2)


def decide(x: dict[str, float], allowed: float) -> str:
    """Met if the whole interval is allowed, failed if none of it is, else open."""
    if not x["all"] > 0:
        return "open"
    return "met" if x["high"] <= allowed else "failed" if x["low"] > allowed else "open"


def worst(marks: Sequence[str]) -> str:
    return "failed" if "failed" in marks else "open" if "open" in marks or not marks else "met"


def verdict(tables: dict[str, tuple[dict[str, Array], dict[str, Array]]],
            edge: list[float]) -> dict[str, Any]:  # fmt: skip
    """``tables``: storm -> (its tally, that of its quiet days)."""
    out: dict[str, Any] = {"channels": {}}
    for name in CHANNELS:
        each = {k: share(s, q, name) for k, (s, q) in tables.items()}
        # each storm keeps its own quiet level, so sum what they give and not the tallies
        whole = sum(v["all"] for v in each.values() if v["all"] > 0)
        used = [v for v in each.values() if v["all"] > 0]
        total = {"all": whole, **{k: sum(v[k] * v["all"] for v in used) / whole if whole else
                                  math.nan for k in ("open", "low", "high")}}  # fmt: skip
        # storms share quiet days, so the errors of their quiet levels add up in full
        off = sum(v["level_error"] for v in used)
        half = {k: math.hypot(math.sqrt(sum(((v[k] - v["open"]) * v["all"]) ** 2
                - v["level_error"] ** 2 for v in used)), off) / whole
                if whole else math.nan for k in ("low", "high")}  # fmt: skip
        total |= {"low": total["open"] - half["low"], "high": total["open"] + half["high"]}
        strong = {k: v for k, v in each.items() if v["storm_counts"] >= STORM_COUNTS}
        marks = [decide(v, SHARE_STORM) for v in strong.values()]
        single = worst(marks)
        out["channels"][name] = {"total": total, "all_storms": decide(total, SHARE_ALL),
                                 "single_storms": single, "storms": each,
                                 "judged": sorted(strong)}  # fmt: skip
    mid = float(np.median(edge)) if edge else math.nan
    he = out["channels"]["helium"]
    out["edge"] = {"crossings": len(edge), "median_deg": mid,
                   "met": abs(mid - LESKE_DEG) <= EDGE_TOLERANCE_DEG}  # fmt: skip
    out["method_met"] = out["edge"]["met"] and he["all_storms"] == "met"
    for name in ("thin", "thick"):
        c = out["channels"][name]
        two = (c["all_storms"], c["single_storms"])
        out[name] = worst(two) if out["method_met"] else "no verdict"
    return out


def quiet_pool(first: dt.date, days: dict[dt.date, dict[str, Array]]) -> list[dict[str, Array]]:
    return [x for d, x in sorted(days.items()) if abs((d - first).days) <= POOL_DAYS
            and (d < DETECTOR_LOST) == (first < DETECTOR_LOST)]  # fmt: skip


# -- output -----------------------------------------------------------------------------------
def write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def save_meta(out: Path, result: Any) -> None:
    from astramesh.evaluation.manifest import git_state

    git = git_state(ROOT)
    meta = {"experiment": "Heavy ions and the per-pass rule (DL-242)", "git_commit": git["commit"],
            "git_dirty": git["dirty"], "result": result}  # fmt: skip
    out.write_text(json.dumps(meta, indent=1, default=float) + "\n")


def measure(data: Path, out: Path, workers: int) -> None:
    pins = {r["file"]: r["sha256"] for r in csv.DictReader(
        (ROOT / "configs/data/ions/sampex_files.csv").open())}  # fmt: skip
    for n, want in pins.items():
        if hashlib.sha256((data / n).read_bytes()).hexdigest() != want:
            raise SystemExit(f"{n} differs from its pin")
    jobs = [(*p, data) for p in plan()]
    with ProcessPoolExecutor(workers) as ex:
        got = list(ex.map(one, jobs))
    report(got, out)


def report(got: list[tuple[str, str, str, Any, list[float]]], out: Path) -> dict[str, Any]:
    quiet = {dt.date.fromisoformat(g[2]): g[3] for g in got if g[1] == "quiet" and g[3]}
    tables, edge, cells, left_out = {}, [], [], []
    for s in storms():
        mine = [g for g in got if g[0] == s["name"] and g[1] == "storm" and g[3]]
        pool = quiet_pool(dt.date.fromisoformat(s["window_start_utc"]), quiet)
        edge += [x for g in mine for x in g[4]]
        if not (mine and pool):
            left_out.append(s["name"])
            print("left out:", s["name"], len(mine), "storm days,", len(pool), "quiet days")
            continue
        tables[s["name"]] = merge([g[3] for g in mine]), merge(pool)
        for kind, t in zip(("storm", "quiet"), tables[s["name"]], strict=True):
            for i, c in enumerate(CELLS[:-1]):
                for o in (0, 1):
                    if t["seconds"][i, o] > 0:
                        cells.append({"storm": s["name"], "kind": kind, "from_deg": c, "open": o,
                                      **{k: f"{v[i, o]:.6g}" for k, v in t.items()}})  # fmt: skip
    res = verdict(tables, edge)
    res["left_out"] = left_out
    for name, c in res["channels"].items():
        for part in (0.0, 0.7):  # nothing taken off; a quiet flux lowered by the storm itself
            each = [share(s, q, name, part) for s, q in tables.values()]
            whole = sum(v["all"] for v in each if v["all"] > 0)
            c[f"open_with_{part:g}_of_the_quiet_flux_off"] = (
                sum(v["open"] * v["all"] for v in each if v["all"] > 0) / whole if whole else None
            )
    write(out / "ion_access_cells.csv", cells)
    write(out / "ion_access_edges.csv", [{"edge_deg": round(x, 2)} for x in edge])
    save_meta(out / "ion_access_meta.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "channels"}, indent=1, default=float))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    for k in ("derive", "plan", "fetch", "measure"):
        ap.add_argument(f"--{k}", action="store_true")
    a = ap.parse_args()
    if a.derive:
        rows = derive()
        write(a.out / "ion_access_derived.csv", rows)
        save_meta(a.out / "ion_access_derived_meta.json", {"rows": len(rows)})
    if a.plan:
        p = plan()
        for kind in ("storm", "quiet"):
            print(kind, len({x[2] for x in p if x[1] == kind}), "days")
        print(len({x[0] for x in p}), "storms;", len({x[2] for x in p}), "different days")
    if a.fetch:
        fetch(a.data)
    if a.measure:
        measure(a.data, a.out, a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
