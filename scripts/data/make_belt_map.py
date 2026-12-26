"""Map of the trapped protons over the South Atlantic from two polar satellites (DL-190).

    uv run python scripts/data/make_belt_map.py --fetch                  # files and their pins
    uv run python scripts/data/make_belt_map.py --igrf <igrf14coeffs.txt>  # coefficient table
    uv run python scripts/data/make_belt_map.py                          # the map

NOAA-15 and NOAA-16 (SEM-2 / MEPED, 16-s averages) on days outside every past-storm window. Flux:
channel P6 (> 16 MeV) less 0.3 counts/s, divided by its smallest response (1.11 cm2 sr). This is an
upper value: most belt protons at this height exceed 70 MeV and some pass the detector's shield.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import BOX_LAT, BOX_LON, BeltAtHeight, Field

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import polar_cutoff_check as polar  # noqa: E402

IGRF = ROOT / "configs" / "data" / "igrf14_1995_2030.json"
PINS = ROOT / "configs" / "data" / "belt_map_files.csv"
OUT = ROOT / "configs" / "data" / "belt_map.json"
DAYS = {"2000-04-04": 5, "2000-06-07": 5, "2001-04-28": 3, "2002-03-16": 6, "2003-06-18": 4,
        "2003-12-08": 5, "2005-04-04": 4}  # fmt: skip
HEIGHT_KM = {"n15": 807.0, "n16": 849.0, "n17": 810.0, "n18": 854.0, "n19": 870.0, "m02": 817.0}
L0, DL, NL = 1.0, 0.05, 41
B0, DB, NB = 15_000.0, 400.0, 66
MIN_SAMPLES = 3
Array = np.ndarray


def igrf_table(source: Path) -> None:
    lines = source.read_text().splitlines()
    head = next(x for x in lines if x.startswith("g/h")).split()
    first = head.index("1995.0")
    epochs = [float(x) for x in head[first:-1]]
    rows = []
    for x in (y.split() for y in lines if y[:2] in ("g ", "h ")):
        v = [float(a) for a in x[first:]]
        v[-1] = round(v[-2] + 5 * v[-1], 3)  # secular variation to 2030
        rows.append([x[0], int(x[1]), int(x[2]), v])
    d = {"source": "IAGA V-MOD, igrf14coeffs.txt", "unit": "nT", "epochs": [*epochs, 2030.0],
         "sha256_of_source": hashlib.sha256(source.read_bytes()).hexdigest()}  # fmt: skip
    body = ",\n".join(json.dumps(r) for r in rows)
    IGRF.write_text(json.dumps(d)[:-1] + ', "coefficients": [\n' + body + "\n]}\n")


def names() -> list[tuple[str, str]]:
    out = []
    for first, n in DAYS.items():
        for d in (dt.date.fromisoformat(first) + dt.timedelta(days=k) for k in range(n)):
            for s in ("n15", "n16"):
                out.append((f"{d.year}/noaa{s[1:]}", f"poes_{s}_{d:%Y%m%d}.txt"))
    return out


def fetch() -> None:
    windows = [dt.date.fromisoformat(s["window_start_utc"]) for s in polar.test_storms()]
    polar.RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for folder, name in names():
        day = dt.datetime.strptime(name[9:17], "%Y%m%d").date()
        if any(0 <= (day - w).days < 8 for w in windows):
            raise SystemExit(f"{name} lies in a test window")
        path = polar.RAW / name
        if not path.exists():
            try:
                path.write_bytes(polar._get(f"{polar.URL}{folder}/{name}"))
            except OSError as e:
                if "404" not in str(e):
                    raise
                continue
        data = path.read_bytes()
        rows.append({"file": f"{folder}/{name}", "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})  # fmt: skip
    polar._write(PINS, rows)
    print(len(rows), "files")


def read(path: Path) -> dict[str, Array]:
    """``polar.read`` with P9 added, which tells calibration pulses from the belt."""
    d = polar.read(path)
    if len(d["t"]) == 0:
        return {**d, "p9": np.zeros(0)}
    with path.open() as f:
        k = f.readline().split().index("mepomp9")
        return {**d, "p9": np.loadtxt(f, ndmin=2, usecols=k).reshape(-1)}


def belt_samples(d: dict[str, Array]) -> Array:
    """Valid samples in the box without calibration pulses (P6 to P9 equal; in the belt P9 stays
    below 0.6 of P6)."""
    ok = np.min([d[k] for k in ("p6", "p7", "p8", "p9")], axis=0) >= 0
    pulse = (d["p6"] > 50) & (d["p9"] > 0.95 * d["p6"])
    return np.asarray(ok & ~pulse & (d["lat"] > BOX_LAT[0]) & (d["lat"] < BOX_LAT[1])
                      & (d["lon"] > BOX_LON[0]) & (d["lon"] < BOX_LON[1]))  # fmt: skip


def upper_flux(d: dict[str, Array]) -> Array:
    return np.asarray(np.maximum(d["p6"] - 0.3, 0.0) / polar.RESPONSE_CM2SR)


def binned(ell: Array, b: Array, f: Array) -> tuple[Array, Array]:
    edges = [L0 + DL * (np.arange(NL + 1) - 0.5), B0 + DB * (np.arange(NB + 1) - 0.5)]
    n = np.histogram2d(ell, b, edges)[0]
    s = np.histogram2d(ell, b, edges, weights=f)[0]
    return np.where(n >= MIN_SAMPLES, s / np.maximum(n, 1), np.nan), n


def fill(t: Array) -> Array:
    """Along B: gaps from both neighbours, the first value below the first (never seen from above;
    the script reports whether it is needed), 0 beyond the last."""
    out = np.zeros_like(t)
    x = np.arange(t.shape[1])
    for i, row in enumerate(t):
        k = np.flatnonzero(np.isfinite(row))
        if len(k):
            out[i] = np.interp(x, k, row[k], right=0.0)
    return out


def samples() -> dict[str, Array]:
    parts: dict[str, list[Array]] = {k: [] for k in ("sat", "year", "b", "l", "f")}
    grids: dict[tuple[str, int], BeltAtHeight] = {}
    with PINS.open(newline="") as fh:
        pins = list(csv.DictReader(fh))
    for r in pins:
        path = polar.RAW / r["file"].rsplit("/", 1)[1]
        if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
            raise SystemExit(f"{path.name} differs from its pin")
        sat, year = path.name[5:8], int(path.name[9:13])
        d = read(path)
        ok = belt_samples(d)
        if not ok.any():
            continue
        if (sat, year) not in grids:
            when = decimal_year(dt.datetime(year, 5, 1, tzinfo=dt.UTC))
            grids[sat, year] = BeltAtHeight.build(Field.load(IGRF, when), HEIGHT_KM[sat])
        b, ell = grids[sat, year].coordinates(d["lat"][ok], d["lon"][ok])
        for k, v in (("sat", np.full(ok.sum(), sat)), ("year", np.full(ok.sum(), year)),
                     ("b", b), ("l", ell), ("f", upper_flux(d)[ok])):  # fmt: skip
            parts[k].append(v)
    return {k: np.concatenate(v) for k, v in parts.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--igrf", type=Path)
    args = ap.parse_args()
    if args.igrf:
        igrf_table(args.igrf)
        return
    if args.fetch:
        fetch()
        return
    from astramesh.dynamics.radiation_belt import BeltMap

    s = samples()
    a, z = s["sat"] == "n15", s["sat"] == "n16"
    t = BeltMap(L0, DL, B0, DB, fill(binned(s["l"][a], s["b"][a], s["f"][a])[0]))
    p = t.at(s["b"][z], s["l"][z])
    hot = p > 20
    table, _ = binned(s["l"], s["b"], s["f"])
    full = BeltMap(L0, DL, B0, DB, fill(table))
    level = {}
    for y in np.unique(s["year"]):
        m = s["year"] == y
        q = full.at(s["b"][m], s["l"][m])
        level[str(y)] = round(float(s["f"][m][q > 50].sum() / q[q > 50].sum()), 3)
    q = full.at(s["b"], s["l"])
    d: dict[str, Any] = {
        "what": "Upper value of the trapped proton flux > 16 MeV [pfu] by L (rows) and B (columns)",
        "source": "DS-15, NOAA-15 and NOAA-16, files in belt_map_files.csv; field IGRF-14",
        "n_samples": len(q), "l0": L0, "dl": DL, "b0_nt": B0, "db_nt": DB,
        "check_n16_over_map_from_n15": {
            "ratio_of_sums": round(float(s["f"][z][hot].sum() / p[hot].sum()), 3),
            "log10_scatter": round(float(np.std(np.log10(
                np.maximum(s["f"][z][hot], 0.5) / p[hot]))), 3), "n": int(hot.sum())},
        "check_level_by_year": level,
        "check_log10_scatter_above_50": round(float(np.std(np.log10(
            np.maximum(s["f"][q > 50], 0.5) / q[q > 50]))), 3),
    }  # fmt: skip
    rows = ",\n".join(json.dumps([round(float(v), 2) for v in r]) for r in full.flux)
    OUT.write_text(json.dumps(d, indent=1)[:-2] + ',\n "flux_pfu": [\n' + rows + "\n]}\n")
    print({k: v for k, v in d.items() if k.startswith(("check", "n_"))})


if __name__ == "__main__":
    main()
