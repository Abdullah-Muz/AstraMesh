"""Is the region that ``supervisor.per_pass`` clears free of storm protons? (DL-180)

The access model (DL-091) says where solar protons reach the orbit, and per-pass protection
(DL-170) works where the invariant latitude stays ``margin_deg`` below the believed cutoff. Until
now both were tested only against the model itself. Here they are compared with the proton
detectors of the NOAA POES and MetOp polar satellites (SEM-2 / MEPED, about 840 km) during the past
storms (DL-174, DL-179).

    uv run python scripts/experiments/polar_cutoff_check.py --fetch      # files and their pins
    uv run python scripts/experiments/polar_cutoff_check.py --out <dir>

*Measured local flux:* the omnidirectional channel P6 (> 16 MeV) less its background, divided by
its smallest response above threshold (1.11 cm2 sr), so an upper value. More than 5 deg below the
10 MeV cutoff only protons above about 38 MeV arrive, so the flux above 16 MeV is there the flux
above 10 MeV. Nearer the pole P6 misses the protons of 10 - 16 MeV.

*Left out,* each found on quiet days and weak events outside the test windows: the South Atlantic
Anomaly (trapped protons; the simulator has none), the calibration pulses (P6, P7 and P8 equal)
and, in the main result, electron counts (P6 high, P7 not). Electrons are counted in a second one.

*Cleared samples:* the rule as flown: every sample within ``GUARD_S`` lies more than ``MARGIN_DEG``
below the cutoff for the SYM-H available then.

*Pass marks, set before any test storm was analysed.* (A) For each limit (50, 100, 200 pfu), at most
1 % of the measured time at or above it lies in cleared samples, over all storms, and at most 5 %
on any storm with at least 1 h of it. (B) The measured edge (half the polar rate) is within 3 deg of
the model in the median, and at most 5 deg nearer the equator in 95 % of the crossings.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
from astramesh.evaluation.manifest import git_state
from astramesh.forecast.access import CutoffModel
from astramesh.forecast.replay import StormSeries

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "DS-15"
PINS = ROOT / "configs" / "data" / "past_storms" / "polar_files.csv"
SELECTIONS = [ROOT / "configs/data/past_storms" / f for f in ("selection.json",
                                                              "selection_added.json")]  # fmt: skip
URL = "https://www.ncei.noaa.gov/data/poes-metop-space-environment-monitor/access/l2/v01r00/txt/"
LIMITS_PFU = (50.0, 100.0, 200.0)
MARGIN_DEG, GUARD_S = 5.0, 120.0
MARGINS = tuple(range(16))
SAMPLE_S = 16.0
RESPONSE_CM2SR = 1.11  # smallest P6 proton response between 17 MeV and 140 MeV, 2.5 MeV threshold
ALTITUDE_M = 840e3
MIN_PLATEAU_CPS = 10.0
SHARE_ALL, SHARE_STORM, MIN_STORM_H = 0.01, 0.05, 1.0
SYM_BINS = ((-50.0, np.inf), (-150.0, -50.0), (-np.inf, -150.0))
Floats = npt.NDArray[np.float64]
Bools = npt.NDArray[np.bool_]


def test_storms() -> list[dict[str, Any]]:
    return [s for f in SELECTIONS for s in json.loads(f.read_text())["test_storms"]]


# -- files ------------------------------------------------------------------------------------
def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return bytes(r.read())


def fetch() -> None:
    """Download every file of every satellite for the test windows; write the pins."""
    years: dict[int, list[str]] = {}
    want: list[tuple[str, str]] = []
    for s in test_storms():
        first = dt.date.fromisoformat(s["window_start_utc"])
        for d in (first + dt.timedelta(days=k) for k in range(8)):
            if d.year not in years:
                try:
                    page = _get(f"{URL}{d.year}/").decode("latin-1")
                except OSError:
                    page = ""
                years[d.year] = sorted(set(re.findall(r'href="((?:noaa|metop)\d\d)/"', page)))
            for sat in years[d.year]:
                want.append((s["name"], f"{d.year}/{sat}/poes_{sat[0]}{sat[-2:]}_{d:%Y%m%d}.txt"))

    def one(job: tuple[str, str]) -> dict[str, Any] | None:
        path = RAW / job[1].rsplit("/", 1)[1]
        if not path.exists():
            try:
                data = _get(URL + job[1])
            except OSError as e:
                if "404" not in str(e):
                    raise
                return None
            path.write_bytes(data)
        data = path.read_bytes()
        return {"storm": job[0], "file": job[1], "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest()}  # fmt: skip

    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        rows = [r for r in ex.map(one, want) if r is not None]
    _write(PINS, rows)
    print(len(want), "wanted;", len(rows), "found;", sum(r["bytes"] for r in rows) / 1e9, "GB")


def read(path: Path) -> dict[str, Floats]:
    """One day of one satellite: Unix time [s], position [deg] and count rates [1/s]. A few files
    of the archive are empty; they give no samples."""
    if path.stat().st_size == 0:
        return {k: np.zeros(0) for k in ("t", "lat", "lon", "p6", "p7", "p8")}
    with path.open() as f:
        names = f.readline().split()
        a = np.loadtxt(f, ndmin=2)
    c = {k: a[:, names.index(k)] for k in ("year", "mo", "dy", "hr", "mi", "second", "sslat",
                                           "sslon", "mepomp6", "mepomp7", "mepomp8")}  # fmt: skip
    ymd = zip(c["year"], c["mo"], c["dy"], strict=True)
    day = np.array([f"{int(y):04d}-{int(m):02d}-{int(d):02d}" for y, m, d in ymd],
                   dtype="datetime64[s]")  # fmt: skip
    t = day.astype(np.int64) + 3600 * c["hr"] + 60 * c["mi"] + c["second"]
    return {"t": t, "lat": c["sslat"], "lon": (c["sslon"] + 180) % 360 - 180,
            "p6": c["mepomp6"], "p7": c["mepomp7"], "p8": c["mepomp8"]}  # fmt: skip


# -- samples ----------------------------------------------------------------------------------
def invariant_lat(d: dict[str, Floats], t0_s: float) -> Floats:
    """Of the satellite, with the simulator's dipole. The files hold the point below it."""
    lat, lon = np.radians(d["lat"]), np.radians(d["lon"])
    e2 = 0.00669437999014  # WGS 84
    n = 6378137.0 / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    xy, z = (n + ALTITUDE_M) * np.cos(lat), (n * (1 - e2) + ALTITUDE_M) * np.sin(lat)
    axis = dipole_axis(decimal_year(dt.datetime.fromtimestamp(t0_s, dt.UTC)))
    return invariant_latitude_deg(np.column_stack([xy * np.cos(lon), xy * np.sin(lon), z]), axis)


def usable(d: dict[str, Floats]) -> Bools:
    """Valid counts outside the South Atlantic Anomaly and outside calibration pulses."""
    ok = (d["p6"] >= 0) & (d["p7"] >= 0) & (d["p8"] >= 0) & (np.abs(d["lat"]) <= 90)
    saa = (d["lat"] > -60) & (d["lat"] < 15) & (d["lon"] > -115) & (d["lon"] < 55)
    pulse = (d["p6"] > 50) & (np.minimum(d["p7"], d["p8"]) > 0.9 * d["p6"])
    return ok & ~saa & ~pulse


def background(lam: Floats) -> Floats:
    """Cosmic-ray counts of P6 and P7 [1/s]: 0.2 near the equator to 0.6 above 55 deg."""
    return np.asarray(np.interp(lam, [30.0, 55.0], [0.2, 0.6]))


def flux(d: dict[str, Floats], lam: Floats) -> tuple[Floats, Bools]:
    """(upper value of the local proton flux [pfu], counts that look like electrons)."""
    p6, p7 = (np.maximum(d[k] - background(lam), 0.0) for k in ("p6", "p7"))
    return p6 / RESPONSE_CM2SR, (p6 > 5.0) & (p7 < 0.1 * p6)


def cleared(t: Floats, lam: Floats, believed: Floats, margin: float) -> Bools:
    """The per-pass rule: the track within the guard time stays below believed cutoff - margin.
    A sample with a gap in the track around it is not counted as cleared."""
    out = np.zeros(len(t), dtype=bool)
    k = int(GUARD_S // SAMPLE_S) + 1
    if len(t) <= 2 * k:
        return out
    top = np.lib.stride_tricks.sliding_window_view(lam, 2 * k + 1).max(axis=1)
    whole = t[2 * k :] - t[: -2 * k] < (2 * k + 2) * SAMPLE_S
    out[k:-k] = whole & (top < believed[k:-k] - margin)
    return out


def edges(lam: Floats, cut: Floats, rate: Floats, ok: Bools, t: Floats) -> list[tuple[int, float]]:
    """(sample, measured edge - model cutoff [deg]) of every crossing of a polar pass: going out
    from the plateau, where the rate first falls to half the plateau's median."""
    out: list[tuple[int, float]] = []
    x = lam - cut
    inside = np.flatnonzero(np.diff(np.concatenate([[0], (x > 3).astype(int), [0]])))
    for a, b in inside.reshape(-1, 2):
        q = np.arange(a, b)[ok[a:b]]
        if len(q) < 10 or (half := float(np.median(rate[q])) / 2) < MIN_PLATEAU_CPS / 2:
            continue
        for step in (-1, 1):
            i = int(q[len(q) // 2])
            # the last plateau sample on this side, then outwards
            while 0 <= i + step < len(x) and abs(t[i + step] - t[i]) < 2 * SAMPLE_S:
                j = i + step
                if not ok[j]:
                    break
                if rate[j] < half and (x[j] < 3 or rate[j] < half / 2):
                    w = (rate[i] - half) / max(rate[i] - rate[j], 1e-9)
                    out.append((j, float(x[i] + np.clip(w, 0, 1) * (x[j] - x[i]))))
                    break
                i = j
                if x[i] < -25:
                    break
    return out


# -- storms -----------------------------------------------------------------------------------
def lookup(x: Floats, s: StormSeries, t: Floats, delay_s: float) -> Floats:
    i = np.floor((t - s.start_ns / 1e9 - delay_s) / (s.step_ns / 1e9)).astype(np.int64)
    return np.where((i >= 0) & (i < len(x)), x[np.clip(i, 0, len(x) - 1)], np.nan)


def cutoffs(sym: Floats) -> Floats:
    m = CutoffModel()
    return np.array([m.cutoff_deg(float(v)) for v in sym])


Rows = list[dict[str, Any]]


def study(name: str, s: StormSeries, files: list[Path]) -> tuple[dict[str, Any], Rows]:
    """Measured danger time [s] by place and limit of one storm, and its crossings."""
    t0 = s.start_ns / 1e9
    days: dict[str, list[dict[str, Floats]]] = {}
    for f in sorted(files):
        days.setdefault(f.name.split("_")[1], []).append(read(f))
    tot: dict[str, Any] = {"storm": name, "satellites": " ".join(days), "hours": 0.0}
    cross: list[dict[str, Any]] = []
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = invariant_lat(d, t0)
        sym = lookup(s.sym_h_nt, s, d["t"], 0.0)
        true = cutoffs(sym)
        believed = cutoffs(lookup(s.sym_h_nt, s, d["t"], s.latency_ns / 1e9))
        ok = usable(d)
        pfu, electrons = flux(d, lam)
        tot["hours"] += float(ok.sum()) * SAMPLE_S / 3600
        in_margin = {m: cleared(d["t"], lam, believed, float(m)) for m in MARGINS}
        for lim in LIMITS_PFU:
            hot = ok & (pfu >= lim)
            real = hot & ~electrons
            add = {"danger": real, "danger_inside": real & (lam >= true),
                   "danger_with_electrons": hot,
                   "cleared_with_electrons": hot & in_margin[int(MARGIN_DEG)],
                   **{f"cleared_m{m}": real & c for m, c in in_margin.items()}}  # fmt: skip
            for k, v in add.items():
                key = f"{k}_{lim:.0f}"
                tot[key] = tot.get(key, 0.0) + float(v.sum()) * SAMPLE_S
        for m, c in in_margin.items():
            key = f"time_cleared_m{m}"
            tot[key] = tot.get(key, 0.0) + float((ok & c).sum()) * SAMPLE_S
        rate = np.where(electrons, 0.0, pfu * RESPONSE_CM2SR)
        for j, dx in edges(lam, true, rate, ok, d["t"]):
            cross.append({"storm": name, "satellite": sat, "t_unix": round(float(d["t"][j])),
                          "sym_h_nt": round(float(sym[j]), 1), "lat": round(float(d["lat"][j]), 1),
                          "lon": round(float(d["lon"][j]), 1),
                          "edge_minus_model_deg": round(dx, 2)})  # fmt: skip
    return tot, cross


def summarize(rows: Rows, cross: Rows) -> dict[str, Any]:
    res: dict[str, Any] = {"limits": {}}
    m0 = int(MARGIN_DEG)
    for lim in LIMITS_PFU:
        k = f"_{lim:.0f}"

        def total(key: str, k: str = k) -> float:
            return float(sum(r[key + k] for r in rows))

        danger, with_e = total("danger"), total("danger_with_electrons")
        long = [r for r in rows if r["danger" + k] >= MIN_STORM_H * 3600]
        pooled = {m: total(f"cleared_m{m}") / danger if danger else 0.0 for m in MARGINS}
        worst = {m: max((r[f"cleared_m{m}{k}"] / r["danger" + k] for r in long), default=0.0)
                 for m in MARGINS}  # fmt: skip
        good = [m for m in MARGINS if pooled[m] <= SHARE_ALL and worst[m] <= SHARE_STORM]
        res["limits"][f"{lim:.0f}"] = {
            "danger_h": round(danger / 3600, 2),
            "share_inside_model_edge":
                round(total("danger_inside") / danger, 5) if danger else None,
            "cleared_s": total(f"cleared_m{m0}"), "share_cleared": round(pooled[m0], 5),
            "share_cleared_with_electrons":
                round(total("cleared_with_electrons") / with_e, 5) if with_e else None,
            "storms_with_1h": len(long),
            "storms_above_5_percent":
                [r["storm"] for r in long
                 if r[f"cleared_m{m0}{k}"] > SHARE_STORM * r["danger" + k]],
            "share_by_margin": {str(m): round(v, 5) for m, v in pooled.items()},
            "worst_storm_by_margin": {str(m): round(v, 5) for m, v in worst.items()},
            "smallest_margin_that_passes": good[0] if good else None, "passed": m0 in good,
        }  # fmt: skip

    def stats(x: Floats) -> dict[str, Any]:
        if len(x) == 0:
            return {"n": 0}
        q = np.percentile(x, [5, 50, 95])
        return {"n": len(x), "p5": round(float(q[0]), 2), "median": round(float(q[1]), 2),
                "p95": round(float(q[2]), 2)}  # fmt: skip

    dx = np.array([c["edge_minus_model_deg"] for c in cross])
    sym = np.array([c["sym_h_nt"] for c in cross])
    res["edge_minus_model_deg"] = {"all": stats(dx)}
    for lo, hi in SYM_BINS:
        res["edge_minus_model_deg"][f"sym_h {lo:g} to {hi:g}"] = stats(dx[(sym >= lo) & (sym < hi)])
    ok_b = len(dx) > 0 and abs(np.median(dx)) <= 3 and np.percentile(dx, 5) >= -5
    res["verdict"] = {
        "A_cleared_region_is_safe": all(v["passed"] for v in res["limits"].values()),
        "B_edge_matches_model": bool(ok_b),
    }
    return res


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.fetch:
        fetch()
        return
    args.out.mkdir(parents=True, exist_ok=True)
    git = git_state(ROOT)
    with PINS.open(newline="") as f:
        pins = list(csv.DictReader(f))
    files: dict[str, list[Path]] = {}
    for p in pins:
        path = RAW / p["file"].rsplit("/", 1)[1]
        if hashlib.sha256(path.read_bytes()).hexdigest() != p["sha256"]:
            raise ValueError(f"{path.name}: not the pinned file")
        files.setdefault(p["storm"], []).append(path)
    rows, cross, without = [], [], []
    for s in test_storms():
        if s["name"] not in files:
            without.append(s["name"])
            continue
        series = StormSeries.load(s["series_file"], s["series_sha256"])
        r, c = study(s["name"], series, files[s["name"]])
        r |= {"peak_pfu": s["peak_pfu"], "sym_h_min_nt": s["sym_h_min_nt"], "n_crossings": len(c)}
        rows.append(r)
        cross += c
        print(r["storm"], r["satellites"], r["danger_100"], r["cleared_m5_100"], len(c), flush=True)
    _write(args.out / "polar_check_storms.csv", rows)
    _write(args.out / "polar_check_crossings.csv", cross)
    meta = {"experiment": "The cleared region against polar satellites (DL-180)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "n_storms": len(rows), "storms_without_files": without, "n_files": len(pins),
            "margin_deg": MARGIN_DEG, "guard_s": GUARD_S, **summarize(rows, cross)}  # fmt: skip
    (args.out / "polar_check_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
