"""Satellite samples with what a spacecraft would know at the time, for the learned edge (DL-255).

One file per storm with every usable 16-s sample of the polar satellites as ``real_field_map``
counts them (place, invariant latitude with the dipole and the real field, flux, electron-like
counts), and beside it the inputs known then: SYM-H, AE and the flux at geostationary orbit with the
series' own delay of 10 min, their recent course, and the magnetic local time.

*Check:* for every storm today's rule must give the recorded time, cleared time, danger and open
danger of ``recent_storms_choice.csv``.

    uv run python scripts/experiments/edge_samples.py --out <dir> --workers 4      # 102 old storms
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import os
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
import recent_storms as rs
import restart_times as rt
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.field_latitude import FieldLatitude
from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis
from astramesh.dynamics.radiation_belt import Field
from astramesh.forecast.replay import StormSeries

Array = np.ndarray
HOUR = 12  # records of 5 min
KNOWN = ("sym", "sym_1h", "sym_3h", "sym_min_6h", "sym_min_24h", "ae_1h", "ae_6h", "log_flux",
         "log_flux_3h", "log_flux_max_12h")  # fmt: skip


# -- what is known at the time ----------------------------------------------------------------
def trailing(x: Array, n: int, f: Any) -> Array:
    """``f`` over the last ``n`` records, fewer at the start of the series; gaps are left out."""
    padded = np.concatenate([np.full(n - 1, np.nan), x])
    with np.errstate(all="ignore"):
        return np.asarray(f(np.lib.stride_tricks.sliding_window_view(padded, n), axis=1))


def known(ser: StormSeries, t: Array) -> dict[str, Array]:
    """The inputs at Unix times ``t`` [s], from records that had arrived by then."""
    sym, ae = ser.sym_h_nt, ser.ae_nt
    flux = np.log10(np.maximum(ser.truth_pfu, 0.1))
    last = trailing(flux, HOUR, lambda w, axis: np.nanmax(np.where(np.isnan(w), -1.0, w), axis))
    flux = np.where(np.isnan(flux), last, flux)

    def back(x: Array, n: int) -> Array:
        return x - np.concatenate([np.full(n, x[0]), x[:-n]])

    series = {
        "sym": sym, "sym_1h": back(sym, HOUR), "sym_3h": back(sym, 3 * HOUR),
        "sym_min_6h": trailing(sym, 6 * HOUR, np.nanmin),
        "sym_min_24h": trailing(sym, 24 * HOUR, np.nanmin),
        "ae_1h": trailing(ae, HOUR, np.nanmean), "ae_6h": trailing(ae, 6 * HOUR, np.nanmean),
        "log_flux": flux, "log_flux_3h": back(flux, 3 * HOUR),
        "log_flux_max_12h": trailing(flux, 12 * HOUR, np.nanmax),
    }  # fmt: skip
    at = np.floor((t - (ser.start_ns + ser.latency_ns) / 1e9) / (ser.step_ns / 1e9)).astype(int)
    good = (at >= 0) & (at < len(sym))
    return {k: np.where(good, v[np.clip(at, 0, len(sym) - 1)], np.nan) for k, v in series.items()}


def local_time(t: Array, lat: Array, lon: Array) -> Array:
    """Magnetic local time [h], in the centred dipole."""
    year = decimal_year(dt.datetime.fromtimestamp(float(t[0]), dt.UTC))
    z = dipole_axis(year)
    y = np.cross(z, [0.0, 0.0, 1.0])
    y /= np.linalg.norm(y)
    x = np.cross(y, z)

    def angle(la: Array, lo: Array) -> Array:
        v = np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
        return np.asarray(np.arctan2(v @ y, v @ x))

    day = t / 86400.0
    season = 2 * np.pi * (day - 10957.0 - 79.8) / 365.2422  # from the equinox of 2000
    sun_lat = np.radians(23.44) * np.sin(season)
    sun_lon = np.radians(180.0 - 360.0 * (day % 1.0))
    here = angle(np.radians(lat), np.radians(lon))
    return np.asarray((12.0 + np.degrees(here - angle(sun_lat, sun_lon)) / 15.0) % 24.0)


# -- samples ----------------------------------------------------------------------------------
@functools.cache
def grid(year: float) -> FieldLatitude:
    return FieldLatitude.build(Field.load(mk.IGRF, year), polar.ALTITUDE_M / 1e3)


def release(path: Path) -> None:
    """Drop a file that has been read from the system's cache."""
    fd = os.open(path, os.O_RDONLY)
    os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    os.close(fd)


def samples(storm: dict[str, Any], files: list[Path], read: Any = polar.read) -> dict[str, Array]:
    """All satellites of one storm, one after another; the usable flag as ``real_field_map``."""
    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = grid(decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    far = np.degrees(np.arccos(np.sqrt(1 / rf.TRAPPED_L)))
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.name.split("_")[1], []).append(read(f))
        release(f)
    out: list[dict[str, Array]] = []
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in ("t", "lat", "lon", "p6", "p7",
                                                                "p8")}  # fmt: skip
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        if len(d["t"]) == 0:
            continue
        lam, own = polar.invariant_lat(d, t0), field.at(d["lat"], d["lon"])
        at = np.floor((d["t"] - t0) / (ser.step_ns / 1e9)).astype(int)
        goes = np.where((at >= 0) & (at < len(ser.truth_pfu)),
                        ser.truth_pfu[np.clip(at, 0, len(ser.truth_pfu) - 1)], np.nan)  # fmt: skip
        no_box = polar.usable({**d, "lon": np.full(len(d["t"]), 180.0)})
        pfu, electrons = polar.flux(d, lam)
        out.append({
            "satellite": np.full(len(d["t"]), sat), "t": d["t"], "lat": d["lat"], "lon": d["lon"],
            "dipole": lam, "field": own, "pfu": pfu, "electrons": electrons, "goes": goes,
            "use": polar.usable(d) | (no_box & (own > far) & (goes >= rf.STORM_PFU)),
            "seen": polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9)),
            "mlt": local_time(d["t"], d["lat"], d["lon"]), **known(ser, d["t"]),
        })  # fmt: skip
    return {k: np.concatenate([x[k] for x in out]) for k in out[0]}


def tracks(d: dict[str, Array]) -> list[dict[str, Any]]:
    """In the form of ``real_field_map.tracks``."""
    out = []
    for sat in dict.fromkeys(d["satellite"].tolist()):
        x = {k: v[d["satellite"] == sat] for k, v in d.items()}
        out.append({**x, "lam": {m: x[m] for m in rf.MAPS}})
    return out


def old_storms() -> dict[str, tuple[str, dict[str, Any], list[str]]]:
    """Name: (set, facts, files) of the 102."""
    large = {s["name"]: s for s in polar.test_storms()}
    small = ps.storms(ps.SMALL)
    return {s: (k, (small if k == "small" else large)[s], f)
            for k in rs.OLD for s, f in rf.files_of(k).items()}  # fmt: skip


def problems(storm: str, d: dict[str, Array]) -> list[str]:
    """Today's rule against the record."""
    name = f"{rf.TODAY[0]}|{rf.TODAY[1]:g}|{rf.TODAY[2]}"
    old = {float(r["limit_pfu"]): r for r in rt._table("recent_storms_choice.csv")
           if (r["storm"], r["rule"]) == (storm, name)}  # fmt: skip
    bad = []
    for r in rf.left_open(tracks(d), {name: rf.TODAY}, rs.LIMITS):
        k = old[r["limit_pfu"]]
        bad += [f"{storm} {r['limit_pfu']} {x}: {r[x]} but recorded {k[x]}"
                for x in r if x.endswith("_s") and float(k[x]) != r[x]]  # fmt: skip
    return bad


def path_of(folder: Path, storm: str) -> Path:
    return folder / f"{storm}.npz"


def one(job: tuple[str, str]) -> list[str]:
    storm, folder = job
    kind, facts, files = old_storms()[storm]
    wz.intact(files, wz.PINS if kind == "small" else polar.PINS)
    d = samples(facts, [polar.RAW / f for f in files])
    bad = problems(storm, d)
    if not bad:
        slim = {k: v.astype(np.float32) if v.dtype == np.float64 and k != "t" else v
                for k, v in d.items()}  # fmt: skip
        np.savez_compressed(path_of(Path(folder), storm), **slim)  # type: ignore[arg-type]
    return bad


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--storms", nargs="*", help="only these, as a trial")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    todo = [(s, str(args.out)) for s in args.storms or sorted(old_storms())
            if not path_of(args.out, s).exists()]  # fmt: skip
    bad: list[str] = []
    prov = provenance(ps.ROOT, Path(__file__))
    for (s, _), got, _ in run_jobs(one, todo, args.out, args.workers, prov):
        bad += got
        print(s, got[:2] or "agrees", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences")


if __name__ == "__main__":
    main()
