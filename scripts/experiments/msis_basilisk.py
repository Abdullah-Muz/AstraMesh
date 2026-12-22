"""Storm-time density: NRLMSIS 2.0 against Basilisk's NRLMSISE-00 (DL-146 item 9).

Three steps, the middle one in the separate ``tools/basilisk`` environment:

    S=scripts/experiments/msis_basilisk.py
    uv run --locked --group atmosphere python $S points --out <dir>
    uv run --locked --project tools/basilisk python tools/basilisk/msis.py <dir>
    uv run --locked --group atmosphere python $S compare --out <dir>

**Points.** Every 60 s along a circular track at the formation's mean altitude (525 km
above the WGS 84 equatorial radius) and inclination (97.5 deg), over each recorded storm
window whose MSIS drivers (DS-10 OMNI2 hourly, with the 81-day F10.7 average and 57 h of
ap history) lie inside 2023 - 2024: the five Phase 5 windows, the May 2024 (S11) window
and three held-out windows (9 x 8 days). Density depends only on place, time and drivers,
so the track sets the sampling, not a dynamics result. The Earth-fixed frame turns at the
sidereal rate from the window start (no precession or nutation: it places the samples).

**Same inputs.** Basilisk's ``msisAtmosphere`` takes spherical latitude and altitude
(|r| - equatorial radius); an unrecorded probe (40 points, 2026-12-22) showed agreement
with pymsis's NRLMSISE-00 only for that convention. So every model here is evaluated at
the spherical latitude, longitude and altitude, with the drivers AstraMesh uses
(``MsisDrivers``: previous day's F10.7, centred 81-day mean, the 7-value ap array; in
Basilisk's 23 inputs the 3-hour ap means are repeated over their 8 slots).

**Measures.** (I) implementation: Basilisk against pymsis NRLMSISE-00; tolerance fixed
before the run (DL-146): median and 95th-percentile |rel. difference| <= 1 %. (M) model:
NRLMSIS 2.0 / NRLMSISE-00, per window and by daily Ap (< 15, 15 - 50, >= 50), reported
only. (G) convention, reported only: AstraMesh's production evaluation (NRLMSIS 2.0 on
geodetic WGS 84 height) against NRLMSIS 2.0 on the spherical altitude. Writes
``msis_basilisk.csv`` (per window and Ap class), ``msis_basilisk_meta.json``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from astramesh.dynamics.constants import R_EARTH_EQ_M
from astramesh.dynamics.msis_density import MsisDrivers, itrs_to_geodetic

ROOT = Path(__file__).resolve().parents[2]
OMNI2 = [ROOT / "data" / "raw" / "DS-10" / f"omni2_{y}.dat" for y in (2023, 2024)]
WINDOWS = {  # name: start (the series' record_start_utc), 8 days each
    "jul18_2023": "2023-07-16", "jul29_2023": "2023-07-27", "jan29_2024": "2024-01-27",
    "feb2024_tuning": "2024-02-08", "mar23_2024": "2024-03-21", "may2024_s11": "2024-05-08",
    "heldout_20240606": "2024-06-06", "heldout_20241007": "2024-10-07",
    "heldout_20241025": "2024-10-25",
}  # fmt: skip
DAYS = 8
STEP_S = 60.0
ALT_M = 525e3
INC_DEG = 97.5
OMEGA_SIDEREAL = 7.2921150e-5  # rad/s
GM = 3.986004418e14
AP_CLASSES = (("Ap<15", 0.0, 15.0), ("15<=Ap<50", 15.0, 50.0), ("Ap>=50", 50.0, math.inf))
TOL = 0.01


def track(n: int) -> np.ndarray:
    """Earth-fixed positions (n, 3) every STEP_S on the circular track."""
    a = R_EARTH_EQ_M + ALT_M
    n_mot = math.sqrt(GM / a**3)
    t = np.arange(n) * STEP_S
    u, inc = n_mot * t, math.radians(INC_DEG)
    x, y, z = a * np.cos(u), a * np.sin(u) * math.cos(inc), a * np.sin(u) * math.sin(inc)
    th = OMEGA_SIDEREAL * t
    return np.stack((np.cos(th) * x + np.sin(th) * y, -np.sin(th) * x + np.cos(th) * y, z), 1)


def spherical(r: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = np.linalg.norm(r, axis=1)
    return (np.degrees(np.arcsin(r[:, 2] / n)), np.degrees(np.arctan2(r[:, 1], r[:, 0])),
            n - R_EARTH_EQ_M)  # fmt: skip


def basilisk_sw(f107: np.ndarray, f107a: np.ndarray, ap: np.ndarray) -> np.ndarray:
    """Basilisk's 23 inputs from the MSIS 7-value ap array and F10.7 (means repeated)."""
    sw = np.empty((len(f107), 23))
    sw[:, 0:5] = ap[:, 0:5]
    sw[:, 5:13] = ap[:, 5:6]
    sw[:, 13:21] = ap[:, 6:7]
    sw[:, 21], sw[:, 22] = f107a, f107
    return sw


def points(out: Path) -> None:
    drivers = MsisDrivers.from_omni2(OMNI2)
    n = int(DAYS * 86400 / STEP_S)
    r = track(n)
    win, ts, rs, sws, epochs = [], [], [], [], []
    for w, (name, start) in enumerate(WINDOWS.items()):
        t0 = datetime.fromisoformat(start).replace(tzinfo=UTC)
        times = [t0 + timedelta(seconds=float(k * STEP_S)) for k in range(n)]
        f107, f107a, ap = drivers.inputs(times)
        win.append(np.full(n, w))
        ts.append(np.arange(n) * STEP_S)
        rs.append(r)
        sws.append(basilisk_sw(f107, f107a, ap))
        epochs.append([t0.year, t0.month, t0.day, 0, 0, 0.0])
        print(name, start)
    np.savez(out / "msis_points.npz", window=np.concatenate(win), t_s=np.concatenate(ts),
             r_m=np.concatenate(rs), sw=np.concatenate(sws), epoch=np.array(epochs),
             planet_radius_m=R_EARTH_EQ_M)  # fmt: skip


def _stats(x: np.ndarray) -> dict[str, float]:
    return {
        "median": float(np.median(x)),
        "p05": float(np.percentile(x, 5)),
        "p95": float(np.percentile(x, 95)),
        "min": float(x.min()),
        "max": float(x.max()),
    }


def compare(out: Path) -> dict[str, Any]:
    import pymsis

    p = np.load(out / "msis_points.npz")
    rho_b = np.load(out / "basilisk_msis.npz")["rho"]
    names = list(WINDOWS)
    starts = [datetime.fromisoformat(WINDOWS[k]).replace(tzinfo=UTC) for k in names]
    when = np.array(
        [
            np.datetime64((starts[w] + timedelta(seconds=float(t))).replace(tzinfo=None), "ms")
            for w, t in zip(p["window"], p["t_s"], strict=True)
        ]
    )
    sw = p["sw"]
    ap7 = np.column_stack((sw[:, 0:5], sw[:, 5], sw[:, 13]))
    lat, lon, alt = spherical(p["r_m"])
    kw = {"f107s": sw[:, 22], "f107as": sw[:, 21], "aps": ap7}
    rho0 = pymsis.calculate(when, lon, lat, alt / 1e3, version=0, **kw)[:, 0]
    rho2 = pymsis.calculate(when, lon, lat, alt / 1e3, version=2.0, **kw)[:, 0]
    glat, glon, galt = itrs_to_geodetic(p["r_m"])
    rho2g = pymsis.calculate(when, glon, glat, galt / 1e3, version=2.0, **kw)[:, 0]
    impl = np.abs(rho_b / rho0 - 1.0)
    rows: list[dict[str, Any]] = []
    for w, name in enumerate([*names, "all"]):
        sel_w = np.ones(len(rho0), bool) if name == "all" else p["window"] == w
        for cls, lo, hi in (("all", -1.0, math.inf), *AP_CLASSES):
            sel = sel_w & (sw[:, 0] >= lo) & (sw[:, 0] < hi)
            if not sel.any():
                continue
            rows.append({"window": name, "ap_class": cls, "n_points": int(sel.sum()),
                         **{f"impl_absrel_{k}": round(v, 8) for k, v in _stats(impl[sel]).items()},
                         **{f"model_ratio_{k}": round(v, 5)
                            for k, v in _stats(rho2[sel] / rho0[sel]).items()},
                         **{f"geodetic_ratio_{k}": round(v, 5)
                            for k, v in _stats(rho2g[sel] / rho2[sel]).items()},
                         "max_daily_ap": float(sw[sel, 0].max())})  # fmt: skip
    with (out / "msis_basilisk.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    held = bool(np.median(impl) <= TOL and np.percentile(impl, 95) <= TOL)
    return {"implementation_tolerance": {"median_and_p95_abs_rel_at_most": TOL, "held": held,
                                         "median": float(np.median(impl)),
                                         "p95": float(np.percentile(impl, 95)),
                                         "max": float(impl.max())},
            "n_points": len(rho0)}  # fmt: skip


def main() -> int:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("step", choices=("points", "compare"))
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.step == "points":
        points(args.out)
        return 0
    res = compare(args.out)
    import pymsis

    git = git_state(ROOT)
    meta = {
        "experiment": "Storm-time density: NRLMSIS 2.0 vs Basilisk NRLMSISE-00 (DL-146)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "basilisk_lockfile_sha256": hashlib.sha256(
            (ROOT / "tools" / "basilisk" / "uv.lock").read_bytes()).hexdigest(),
        "pymsis_version": getattr(pymsis, "__version__", "unknown"),
        "omni2_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in OMNI2},
        "windows": WINDOWS, "days": DAYS, "step_s": STEP_S, "altitude_m": ALT_M,
        "inclination_deg": INC_DEG, **res,
    }  # fmt: skip
    (args.out / "msis_basilisk_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
