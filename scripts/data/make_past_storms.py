"""Build the 1997 - 2017 test storms (DL-174).

    uv run python scripts/data/make_past_storms.py --fetch    # download, print the pins
    uv run python scripts/data/make_past_storms.py            # windows and series
    uv run python scripts/data/make_past_storms.py --scan <dir>   # months the list misses (1 GB)
    uv run python scripts/data/make_past_storms.py --added    # the storms found that way (DL-179)

*Which months:* NOAA's list of solar proton events names those with a peak of at least 100 pfu
(``configs/data/past_storms/events.json``). Only the months around them are downloaded, so a
storm that the list puts below 100 pfu is not looked for. *(DL-179: the list as served misses
April 2001. ``--scan`` opens every other month; ``--added`` builds the windows it found.)*

*Flux:* the >= 10 MeV integral flux, corrected by the provider, in the 5-min averages of GOES-8
to -12 (EPS, ``p3_flux_ic``) and GOES-13 to -15 (EPEAD, ``ZPGT10E`` / ``ZPGT10W``: the larger
valid unit, as in DL-068). It is the provider's product, not the DL-068 integral of GOES-18: the
instruments differ. For each month the first satellite in ``ORDER`` with at least 95 % valid
records is used.

*Windows:* the DL-113 rule with the functions of ``make_heldout_series.py``: episodes of records
>= 100 pfu merged below 48 h, and 8 days from 00:00 UT two days before the first one. A window
qualifies if at least 95 % of its flux and SYM-H records are valid. **All qualifying windows are
test storms; none is held back and none is left out for its result.**

*Forecasts:* P-A, and P-B fitted on DS-08 / DS-09 (2023 - April 2024) and frozen, as for every
other storm. P-C needs a channel these files do not have and is left missing; no run uses it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from astramesh.datasets import goes, omni
from astramesh.datasets.goes import STEP_NS, ProtonSeries
from astramesh.datasets.sources import RAW, SourceFile, fetch, load_sources, require_pinned
from astramesh.forecast.features import LATENCY_NS, build_grid, features, target
from astramesh.forecast.models import PB, pa_predict

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_heldout_series as rule

FloatArray = npt.NDArray[np.float64]
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "configs" / "data" / "past_storms"
GOES_URL = "https://www.ncei.noaa.gov/data/goes-space-environment-monitor/access/avg/"
OMNI_URL = "https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/"
YEARS = (1997, 2017)
MIN_VALID = 0.95
DAY = dt.timedelta(days=1)
Month = tuple[int, int]


def order(m: Month) -> tuple[int, ...]:
    """Satellites to try, NOAA's primary proton satellite of the time first."""
    if m <= (2003, 5):
        return (8, 10, 9)
    return (11, 10, 12) if m <= (2010, 12) else (13, 15)


def months(events: str = "events.json") -> list[Month]:
    """Months that hold any day from 3 days before to 11 days after a listed event."""
    out: set[Month] = set()
    for e in json.loads((OUT / events).read_text())["events"]:
        d = dt.date.fromisoformat(e["begin"])
        if e["peak_pfu"] >= rule.THRESHOLD_PFU and YEARS[0] <= d.year <= YEARS[1]:
            out |= {((d + k * DAY).year, (d + k * DAY).month) for k in range(-3, 12)}
    return sorted(out)


def goes_name(sat: int, m: Month) -> str:
    last = (dt.date(m[0] + m[1] // 12, m[1] % 12 + 1, 1) - DAY).day
    kind = "epead_cpflux" if sat >= 13 else "eps"
    ym = f"{m[0]}{m[1]:02d}"
    return f"g{sat:02d}_{kind}_5m_{ym}01_{ym}{last}.csv"


def goes_file(sat: int, m: Month) -> SourceFile:
    name = goes_name(sat, m)
    url = f"{GOES_URL}{m[0]}/{m[1]:02d}/goes{sat:02d}/csv/{name}"
    return SourceFile("DS-13", name, url, None, None, None)


def omni_file(m: Month) -> SourceFile:
    name = f"omni_min{m[0]}{m[1]:02d}.asc"
    return SourceFile("DS-14", name, OMNI_URL + name, None, None, None)


def download(ms: list[Month]) -> None:
    """Fetch what is missing; print one ``name bytes sha256 url`` line per file."""
    for m in ms:
        for f in [*(goes_file(s, m) for s in order(m)), omni_file(m)]:
            try:
                r = fetch(f)
            except OSError as e:
                print("missing", f.dataset, f.name, e, file=sys.stderr, flush=True)
                continue
            print(f.dataset, f.name, r.bytes, r.sha256, f.url, flush=True)


def read_goes(path: Path) -> tuple[npt.NDArray[np.int64], FloatArray]:
    """(record starts, >= 10 MeV flux) of one monthly file; invalid values are NaN."""
    text = path.read_text(encoding="ascii", errors="replace")
    head, _, body = text.partition("\ndata:")
    lines = [x for x in body.splitlines()[1:] if x.strip()]
    names = lines[0].split(",")
    rows = [x.split(",") for x in lines[1:]]
    t = np.array([r[0].strip().replace(" ", "T") for r in rows], dtype="datetime64[ns]")

    def col(name: str) -> FloatArray:
        k = names.index(name)
        x = np.array([float(r[k]) for r in rows])
        return np.where(x >= 0, x, np.nan)  # fill values are negative

    if "ZPGT10E" in names:
        units = [np.where(col(f"{c}_QUAL_FLAG") == 0, col(c), np.nan)
                 for c in ("ZPGT10E", "ZPGT10W")]  # fmt: skip
        flux = np.fmax(units[0], units[1])
    else:
        about = re.search(r'p3_flux_ic:(?:description|long_label) = "([^"]*)"', head)
        if about is None or "10" not in about.group(1):
            raise ValueError(f"{path.name}: p3_flux_ic is not described as > 10 MeV")
        flux = col("p3_flux_ic")
    return t.astype(np.int64), flux


def month_flux(m: Month, files: dict[str, SourceFile]) -> tuple[int, npt.NDArray[np.int64],
                                                                FloatArray] | None:  # fmt: skip
    """(satellite, grid, flux) of the first satellite with enough valid records."""
    lo = rule.ns(f"{m[0]}-{m[1]:02d}-01")
    hi = rule.ns(f"{m[0] + m[1] // 12}-{m[1] % 12 + 1:02d}-01")
    grid = np.arange(lo, hi, STEP_NS, dtype=np.int64)
    for sat in order(m):
        f = files.get(goes_name(sat, m))
        if f is None:
            continue
        t, x = read_goes(require_pinned(f))
        k, rest = np.divmod(t - lo, STEP_NS)
        ok = (rest == 0) & (k >= 0) & (k < len(grid))
        flux = np.full(len(grid), np.nan)
        flux[k[ok]] = x[ok]
        if np.isfinite(flux).mean() >= MIN_VALID:
            return sat, grid, flux
    return None


def runs(ms: list[Month]) -> list[list[Month]]:
    """Consecutive months grouped together."""
    out: list[list[Month]] = []
    for m in ms:
        if out and out[-1][-1][0] * 12 + out[-1][-1][1] + 1 == m[0] * 12 + m[1]:
            out[-1].append(m)
        else:
            out.append([m])
    return out


def scan(raw: Path) -> None:
    """Print every month outside ``months()`` with a record of at least 100 pfu, and why a month
    could not be read. The files are not pinned: this only says where to look."""
    listed = set(months())
    for m in ((y, k) for y in range(YEARS[0], YEARS[1] + 1) for k in range(1, 13)):
        if m in listed:
            continue
        for sat in order(m):
            try:
                t, x = read_goes(fetch(goes_file(sat, m), raw).path)
            except OSError as e:
                print(m, sat, e, file=sys.stderr, flush=True)
                continue
            for a, b in rule.episodes(t, x):
                print(m, sat, rule.utc(int(t[a])), round(float(np.nanmax(x[a : b + 1])), 1))
            if np.isfinite(x).sum() >= MIN_VALID * 28 * 288:
                break
        else:
            print(m, "not enough valid records", flush=True)


def series(w: dict[str, Any], g: Any, flux: FloatArray, pb: dict[str, PB], sats: list[int],
           out: Path = OUT, decision: str = "DL-174", script: str = "make_past_storms.py",
           ) -> dict[str, Any]:  # fmt: skip
    """Write one window's series and return its facts."""
    i = np.flatnonzero((g.t_ns >= w["start_ns"]) & (g.t_ns < w["end_ns"]))
    X = features(g)
    logs = {"P-A": pa_predict(X), **{f"P-B/{k}": m.predict(X) for k, m in pb.items()}}
    day = rule.utc(w["start_ns"], "D")
    name = day.replace("-", "")[:8]
    f = flux[i]
    none: list[float | None] = [None] * len(i)
    doc = {
        "description": f"Test storm {name} ({decision}): >= 10 MeV flux of GOES-"
        f"{'/'.join(map(str, sats))} (provider's corrected integral), 1 h forecasts P-A and P-B, "
        f"OMNI SYM-H and AE, 8 days from {day[:10]}; P-B fitted on Jan 2023 - Apr 2024 only. "
        "P-C is not available.",
        "generated_by": f"scripts/data/{script}",
        "sources": ["DS-08", "DS-09", "DS-13", "DS-14"],
        "record_start_utc": rule.utc(int(g.t_ns[i[0]])),
        "step_s": STEP_NS // 10**9,
        "latency_s": LATENCY_NS // 10**9,
        "horizon_s": rule.HORIZON_S,
        "truth_flux_pfu": rule._round(f),
        "forecast_flux_pfu": {k: rule._round(10.0 ** logs[k][i]) if k in logs else none
                              for k in rule.FORECASTS},
        "sym_h_nt": rule._round(g.omni["sym_h_nt"][i]),
        "ae_nt": rule._round(g.omni["ae_nt"][i]),
    }  # fmt: skip
    text = json.dumps(doc, indent=0, separators=(",", ":")) + "\n"
    path = out / f"{name}_series.json"
    path.write_text(text, encoding="ascii")
    ge = np.nan_to_num(f, nan=-np.inf) >= rule.THRESHOLD_PFU
    return {
        "name": name, "window_start_utc": day,
        "epoch_utc": rule.utc(w["start_ns"] + 600 * 10**9),
        "series_file": str(path.relative_to(ROOT)),
        "series_sha256": hashlib.sha256(text.encode("ascii")).hexdigest(),
        "satellites": sats, "peak_pfu": round(float(np.nanmax(f)), 1),
        "hours_ge100": round(float(ge.sum()) * STEP_NS / 3.6e12, 2),
        "sym_h_min_nt": round(float(np.nanmin(g.omni["sym_h_nt"][i])), 1),
        "truth_invalid_fraction": round(float(np.isnan(f).mean()), 4),
        "ae_missing_fraction": round(float(np.isnan(g.omni["ae_nt"][i]).mean()), 4),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--scan", type=Path, metavar="FOLDER")
    ap.add_argument("--added", action="store_true", help="the storms NOAA's list misses (DL-179)")
    args = ap.parse_args()
    ms = months("events_added.json" if args.added else "events.json")
    if args.scan:
        scan(args.scan)
        return
    if args.fetch:
        download(ms)
        return
    src = load_sources()
    gf, of = ({f.name: f for f in src[k].files} for k in ("DS-13", "DS-14"))
    train = build_grid(goes.load("DS-08"), omni.load("DS-09"))
    Xtr, ytr = features(train), target(train, rule.HORIZON_S)
    pb = {tag: PB(q).fit(Xtr, ytr) for q, tag in ((0.5, "q50"), (0.9, "q90"))}

    storms, dropped, no_flux = [], [], []
    for run in runs(ms):
        got = {m: month_flux(m, gf) for m in run}
        no_flux += [f"{m[0]}-{m[1]:02d}" for m, x in got.items() if x is None]
        for part in runs([m for m in run if got[m] is not None]):
            parts = [x for m in part if (x := got[m]) is not None]
            t = np.concatenate([p[1] for p in parts])
            flux = np.concatenate([p[2] for p in parts])
            sat = np.concatenate([np.full(len(p[1]), p[0]) for p in parts])
            om = [omni.read_file(require_pinned(of[omni_file(m).name])) for m in part]
            o = omni.OmniSeries(
                np.concatenate([x.t_ns for x in om]),
                {k: np.concatenate([x.values[k] for x in om]) for k in om[0].values},
            )
            blank = np.full(len(t), np.nan)
            g = build_grid(ProtonSeries(t, flux, np.column_stack([flux, blank]), blank), o)
            first = [int(t[a]) for a, _ in rule.episodes(t, flux)]
            for w in rule.windows(first, int(t[0]), int(t[-1]) + STEP_NS):
                i = (t >= w["start_ns"]) & (t < w["end_ns"])
                day = rule.utc(w["start_ns"], "D")
                why = w.get("reason")
                if why is None and np.isfinite(flux[i]).mean() < MIN_VALID:
                    why = "too few valid flux records"
                if why is None and np.isfinite(g.omni["sym_h_nt"][i]).mean() < MIN_VALID:
                    why = "too few valid SYM-H records"
                if why is not None:
                    dropped.append({"window_start_utc": day, "reason": why})
                    continue
                storms.append(series(w, g, flux, pb, sorted({int(s) for s in sat[i]})))
                print(json.dumps(storms[-1]), flush=True)
    sel = {
        "decision": "DL-179" if args.added else "DL-174",
        "generated_by": "scripts/data/make_past_storms.py",
        "years": list(YEARS), "rule": {k: rule.RULE[k] for k in rule.RULE if k != "reserve"},
        "min_valid_fraction": MIN_VALID, "months_without_flux": no_flux,
        "not_qualifying": dropped, "n_storms": len(storms), "test_storms": storms,
    }  # fmt: skip
    out = OUT / ("selection_added.json" if args.added else "selection.json")
    out.write_text(json.dumps(sel, indent=1) + "\n", encoding="ascii")
    print(len(storms), "storms;", len(dropped), "dropped;", "no flux:", no_flux, "raw:", RAW)


if __name__ == "__main__":
    main()
