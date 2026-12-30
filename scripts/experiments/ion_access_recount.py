# /// script
# dependencies = ["cdflib==1.3.17", "numpy", "scipy"]
# ///
"""Recount of the marks of DL-242 from the CDF files, without ``ion_access.py``.

    uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy python \
        scripts/experiments/ion_access_recount.py --data <dir> --out <dir>

Nothing of the project is imported. The files are read here, the dipole is written out, the rule is
flown by a plain loop over the samples, and the sums are kept per storm as real counts: a count in
open time stands for (time in its cell) / (time measured in its cell). The days are those pinned,
told apart by GOES. The interval of a sum of weighted counts is that of Fay and Feuer (1997), so it
differs a little from the script's. The three storms with the most ions, and the total."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

import cdflib
import numpy as np
from scipy.stats import chi2

ROOT = Path(__file__).resolve().parents[2]
GROUPS = {"thin": ([2, 3, 4], [3.5, 8.2, 20.7]), "thick": ([6, 7], [36.8, 43.0])}
# IGRF-14: g10, g11, h11 [nT] in 1995, 2000, 2005
IGRF = np.array([[1995, -29692, -1784, 5306], [2000, -29619.4, -1728.2, 5186.1],
                 [2005, -29554.63, -1669.05, 5077.99]])  # fmt: skip


def load(data: Path, day: dt.date) -> dict[str, np.ndarray]:
    a = cdflib.CDF(data / f"sampex_all_flux-6s_{day:%Y%m%d}_v01.cdf")
    b = cdflib.CDF(data / f"sampex_orbit-attitude_6s_{day:%Y%m%d}_v01.cdf")
    r, lon, lat = np.asarray(b.varget("GEO_Sphr_Pos"), float).T
    lon = np.where(lon > 180, lon - 360, lon)
    year = day.year + (day.timetuple().tm_yday - 0.5) / 365.25
    g10, g11, h11 = (np.interp(year, IGRF[:, 0], IGRF[:, k]) for k in (1, 2, 3))
    p, q = np.radians(lat), np.radians(lon)
    along = -(g10 * np.sin(p) + np.cos(p) * (g11 * np.cos(q) + h11 * np.sin(q)))
    sin2 = (along / math.sqrt(g10**2 + g11**2 + h11**2)) ** 2
    lam = np.degrees(np.arccos(np.sqrt(np.minimum((1 - sin2) / (r / 6371.2), 1))))
    flux, sigma = (np.asarray(a.varget(k), float) for k in ("zGT2_DIF_FLX", "zGT2_FLX_SIG"))
    start = dt.datetime(day.year, day.month, day.day, tzinfo=dt.UTC).timestamp()
    return {"t": start + np.asarray(a.varget("Sec_of_day"), float), "lam": lam, "flux": flux,
            "sigma": sigma, "saa": (lat > -60) & (lat < 15) & (lon > -115) & (lon < 55)}  # fmt: skip # noqa: E501


def storm_index(path: Path) -> dict[str, Any]:
    d = json.loads(path.read_text())
    begin = dt.datetime.fromisoformat(d["record_start_utc"].replace("Z", "+00:00")).timestamp()
    return {"begin": begin, "step": d["step_s"], "late": d["latency_s"],
            "goes": d["truth_flux_pfu"], "symh": d["sym_h_nt"]}  # fmt: skip


def value(s: dict[str, Any], what: str, t: float, late: float = 0.0) -> float:
    i = math.floor((t - s["begin"] - late) / s["step"])
    x = s[what][i] if 0 <= i < len(s[what]) else None
    return math.nan if x is None else float(x)


def open_time(d: dict[str, np.ndarray], s: dict[str, Any]) -> np.ndarray:
    """A sample is open if no sample from 21 before to 21 after lies above the limit."""
    out = np.zeros(len(d["lam"]), dtype=bool)
    lam = d["lam"].tolist()
    for i in range(21, len(lam) - 21):
        x = value(s, "symh", d["t"][i], s["late"])
        shift = 15.0 if math.isnan(x) else min(max(-x, 0.0) / 19.11, 15.0)
        limit = 65.2 - shift - 5.0
        out[i] = lam[i] < limit and max(lam[i - 21 : i + 22]) < limit
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    with (ROOT / "configs/data/ions/sampex_files.csv").open() as f:
        names = {r["file"][-16:-8] for r in csv.DictReader(f)}
    pinned = sorted(dt.datetime.strptime(x, "%Y%m%d").replace(tzinfo=dt.UTC).date() for x in names)
    series: dict[str, dict[str, Any]] = {}
    for p in sorted((ROOT / "configs/data/past_storms").glob("*_series.json")):
        if "19971101" <= p.name[:8] <= "20040622":
            series[p.name[:8]] = storm_index(p)
    of_day: dict[dt.date, str] = {}
    quiet_days = []
    for day in pinned:
        noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.UTC).timestamp()
        inside = [
            k for k, s in series.items() if 0 <= noon - s["begin"] < len(s["goes"]) * s["step"]
        ]
        if inside:
            of_day[day] = min(inside)
        else:
            quiet_days.append(day)
    print(len(series), "storms,", len(of_day), "storm days,", len(quiet_days), "quiet days")

    quiet = {}
    for day in quiet_days:
        d = load(a.data, day)
        for g, (cols, width) in GROUPS.items():
            x = d["flux"][:, cols]
            ok = (x > -1e30).all(axis=1) & ~d["saa"]
            cell = (d["lam"] // 3).astype(int)
            y = np.where(ok, (np.maximum(x, 0) * width).sum(axis=1), 0.0)
            quiet[day, g] = (np.bincount(cell, y, 31), np.bincount(cell[ok], minlength=31))

    parts: dict[tuple[str, str], list[np.ndarray]] = {}
    for day, name in of_day.items():
        d, s = load(a.data, day), series[name]
        hot = np.array([value(s, "goes", t) >= 10 for t in d["t"]]) & ~d["saa"]
        shown = open_time(d, s)
        cell = (d["lam"] // 3).astype(int) + 31 * shown
        for g, (cols, width) in GROUPS.items():
            x, e = np.maximum(d["flux"][:, cols], 0), d["sigma"][:, cols]
            ok = hot & (d["flux"][:, cols] > -1e30).all(axis=1)
            y = np.where(ok, (x * width).sum(axis=1), 0.0)
            v = np.where(ok, ((np.where(x > 0, e, 0) * width) ** 2).sum(axis=1), 0.0)
            n = np.where((x > 0) & (e > 0), (x / np.where(e > 0, e, 1)) ** 2, 0).sum(axis=1)
            row = np.array([np.bincount(cell[hot], minlength=62),
                            np.bincount(cell[ok], minlength=62),
                            np.bincount(cell, y, 62), np.bincount(cell, v, 62),
                            np.bincount(cell, np.where(ok, n, 0), 62)])  # fmt: skip
            parts.setdefault((name, g), []).append(row)

    rows = []
    for g in GROUPS:
        total = np.zeros(4)  # all, open above the quiet level, statistical variance, quiet error
        for name in series:
            begin = dt.datetime.fromtimestamp(series[name]["begin"], dt.UTC).date()
            pool = [d for d in quiet_days if abs((d - begin).days) <= 200
                    and (d >= dt.date(2000, 3, 1)) == (begin >= dt.date(2000, 3, 1))]  # fmt: skip
            q = sum(quiet[d, g][0] for d in pool) / np.maximum(sum(quiet[d, g][1] for d in pool), 1)
            there, seen, y, v, n = np.sum(parts[name, g], axis=0)
            w = np.divide(there, seen, out=np.zeros(62), where=seen > 0) * 6
            back = np.tile(q, 2) * seen
            every = float((w * (y - back)).sum())
            opened = float((w * (y - back))[31:].sum())
            var = float((w * w * v)[31:].sum())
            above = float(n.sum() - (n * np.divide(back, y, out=np.zeros(62), where=y > 0)).sum())
            top = float((w * y)[31:].sum())
            if var > 0:  # Fay and Feuer: gamma intervals of a weighted sum
                one = float((w * np.divide(v, y, out=np.zeros(62), where=y > 0))[31:].max())
                low = var / (2 * top) * chi2.ppf(0.025, 2 * top**2 / var)
                high = (var + one**2) / (2 * (top + one)) * chi2.ppf(
                    0.975, 2 * (top + one) ** 2 / (var + one**2))  # fmt: skip
            else:
                low = high = top
            rows.append({"channel": g, "storm": name, "counts_above_quiet": round(above, 1),
                         "all": every, "open_share": opened / every if every else math.nan,
                         "low": (opened - (top - low)) / every,
                         "high": (opened + high - top) / every,
                         })  # fmt: skip
            if every > 0:
                total += [every, opened, max(high - top, top - low) ** 2, 0]
        half = math.sqrt(total[2])
        rows.append({"channel": g, "storm": "total", "counts_above_quiet": round(sum(
            r["counts_above_quiet"] for r in rows if r["channel"] == g), 1), "all": total[0],
            "open_share": total[1] / total[0], "low": (total[1] - half) / total[0],
            "high": (total[1] + half) / total[0]})  # fmt: skip
        mine = [r for r in rows if r["channel"] == g]
        for r in sorted(mine, key=lambda r: -r["all"])[:4]:
            print(g, r["storm"], f"counts {r['counts_above_quiet']:.0f}, all {r['all']:.6g}, open",
                  f"{100 * r['open_share']:.5f} [{100 * r['low']:.4f}, {100 * r['high']:.4f}] %")  # fmt: skip # noqa: E501
        print(g, "storms with 200 counts:", sum(r["counts_above_quiet"] >= 200 for r in mine[:-1]),
              "; of these with an upper end above 5 %:", [r["storm"] for r in mine[:-1] if
              r["counts_above_quiet"] >= 200 and r["high"] > 0.05])  # fmt: skip
    with (a.out / "ion_access_recount.csv").open("w", newline="") as f:
        w2 = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w2.writeheader()
        w2.writerows(
            {k: f"{v:.6g}" if isinstance(v, float) else v for k, v in r.items()} for r in rows
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
