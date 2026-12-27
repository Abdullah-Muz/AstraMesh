"""Build the storms of 1997 - 2017 that peak below 100 pfu (DL-207).

    uv run python scripts/data/make_small_storms.py --list <dir> [<dir>]   # events.json
    uv run python scripts/data/make_small_storms.py --fetch                # download, print pins
    uv run python scripts/data/make_small_storms.py                        # series, selection.json

``--list`` reads the 5-min GOES files of all 252 months from these folders (DS-13 and the months
that ``make_past_storms.py --scan`` fetched). It only looks at the flux.

*Rule:* the DL-113 rule with 10 pfu instead of 100, which is NOAA's threshold for a solar proton
event and the lowest limit of the DL-200 main case. An episode is the set of records >= 10 pfu with
crossings less than 48 h apart merged. An episode with any record inside one of the 49 recorded
windows belongs to that storm. Every other episode opens a window of 8 days from 00:00 UT two days
before its first record, unless that record lies in the window before it. A window that holds a
record >= 100 pfu is no small storm and is listed as left out; so is one with less than 95 % valid
flux or SYM-H. Everything else is kept.

Flux, forecasts and file format are those of ``make_past_storms.py``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from astramesh.datasets import goes, omni
from astramesh.datasets.goes import STEP_NS, ProtonSeries
from astramesh.datasets.sources import fetch, load_sources, require_pinned
from astramesh.forecast.features import build_grid, features, target
from astramesh.forecast.models import PB

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_heldout_series as rule
import make_past_storms as past

SMALL_PFU, LARGE_PFU = 10.0, 100.0
OUT = past.OUT.with_name("small_storms")
DAY_NS, WINDOW_NS = rule.DAY_NS, rule.WINDOW_DAYS * rule.DAY_NS


def recorded_starts() -> list[int]:
    """Starts of the 49 recorded windows."""
    docs = [json.loads((past.OUT / f"selection{x}.json").read_text()) for x in ("", "_added")]
    return sorted(rule.ns(s["window_start_utc"][:10]) for d in docs for s in d["test_storms"])


def pick(t: past.npt.NDArray[np.int64], flux: past.FloatArray, known: list[int]
         ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:  # fmt: skip
    """(windows, windows left out, episodes that belong to a recorded storm)."""
    keep: list[dict[str, Any]] = []
    left: list[dict[str, Any]] = []
    ours, end = 0, 0
    x = np.nan_to_num(flux, nan=-np.inf)
    for a, b in rule.episodes(t, flux, SMALL_PFU):
        hot = t[a : b + 1][x[a : b + 1] >= SMALL_PFU]
        if any(((hot >= s) & (hot < s + WINDOW_NS)).any() for s in known):
            ours += 1
            continue
        if t[a] < end:
            continue
        start = int((t[a] // DAY_NS - rule.LEAD_DAYS) * DAY_NS)
        i = (t >= start) & (t < start + WINDOW_NS)
        peak = float(x[i].max())
        w = {"window_start_utc": rule.utc(start, "D"), "first_record_utc": rule.utc(int(t[a])),
             "peak_pfu": round(peak, 1)}  # fmt: skip
        why = None
        if i.sum() * STEP_NS != WINDOW_NS:
            why = "window extends outside the period"
        elif peak >= LARGE_PFU:
            why = "a record of at least 100 pfu in the window"
        elif np.isfinite(flux[i]).mean() < past.MIN_VALID:
            why = "too few valid flux records"
        if why:
            left.append({**w, "reason": why})
            continue
        end = start + WINDOW_NS
        keep.append(w)
    return keep, left, ours


def all_flux(folders: list[Path]) -> tuple[past.npt.NDArray[np.int64], past.FloatArray,
                                           dict[past.Month, int], list[str]]:  # fmt: skip
    """5-min flux of every month of ``past.YEARS``, the satellite used, and the months without
    enough records (NaN)."""
    parts, used, bad = [], {}, []
    for y in range(past.YEARS[0], past.YEARS[1] + 1):
        for k in range(1, 13):
            m = (y, k)
            lo, hi = rule.ns(f"{y}-{k:02d}-01"), rule.ns(f"{y + k // 12}-{k % 12 + 1:02d}-01")
            grid = np.arange(lo, hi, STEP_NS, dtype=np.int64)
            for sat in past.order(m):
                path = next(
                    (p for d in folders if (p := d / past.goes_name(sat, m)).exists()), None
                )
                if path is None:
                    continue
                t, x = past.read_goes(path)
                j, rest = np.divmod(t - lo, STEP_NS)
                ok = (rest == 0) & (j >= 0) & (j < len(grid))
                flux = np.full(len(grid), np.nan)
                flux[j[ok]] = x[ok]
                if np.isfinite(flux).mean() >= past.MIN_VALID:
                    used[m] = sat
                    break
            else:
                bad.append(f"{y}-{k:02d}")
                flux = np.full(len(grid), np.nan)
            parts.append((grid, flux))
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]), used, bad


def months(events: list[dict[str, Any]]) -> list[past.Month]:
    """Months that hold any day from 3 days before to 11 days after a first record."""
    out: set[past.Month] = set()
    for e in events:
        d = dt.date.fromisoformat(e["first_record_utc"][:10])
        days = [d + k * past.DAY for k in range(-3, 12)]
        out |= {(x.year, x.month) for x in days if past.YEARS[0] <= x.year <= past.YEARS[1]}
    return sorted(out)


def build(doc: dict[str, Any]) -> None:
    """The series of every listed window and ``selection.json``, from pinned files only."""
    src = load_sources()
    gf, of = ({f.name: f for f in src[k].files} for k in ("DS-13", "DS-14"))
    train = build_grid(goes.load("DS-08"), omni.load("DS-09"))
    Xtr, ytr = features(train), target(train, rule.HORIZON_S)
    pb = {tag: PB(q).fit(Xtr, ytr) for q, tag in ((0.5, "q50"), (0.9, "q90"))}
    storms, dropped = [], []
    for part in past.runs(months(doc["events"])):
        got = [past.month_flux(m, gf) for m in part]
        if None in got:
            raise SystemExit(f"no flux in {part}")
        ok = [x for x in got if x is not None]
        for m, x in zip(part, ok, strict=True):
            if x[0] != doc["satellites"][f"{m[0]}-{m[1]:02d}"]:
                raise SystemExit(f"{m}: another satellite than in the list")
        t, flux = (np.concatenate([x[k] for x in ok]) for k in (1, 2))
        sat = np.concatenate([np.full(len(x[1]), x[0]) for x in ok])
        om = [omni.read_file(require_pinned(of[past.omni_file(m).name])) for m in part]
        o = omni.OmniSeries(
            np.concatenate([x.t_ns for x in om]),
            {k: np.concatenate([x.values[k] for x in om]) for k in om[0].values},
        )
        blank = np.full(len(t), np.nan)
        g = build_grid(ProtonSeries(t, flux, np.column_stack([flux, blank]), blank), o)
        for e in doc["events"]:
            start = rule.ns(e["window_start_utc"][:10])
            if not t[0] <= rule.ns(e["first_record_utc"][:10]) <= t[-1]:
                continue
            if start < t[0] or start + WINDOW_NS > t[-1] + STEP_NS:
                raise SystemExit(f"{e['window_start_utc']}: window not covered")
            i = (t >= start) & (t < start + WINDOW_NS)
            if np.isfinite(g.omni["sym_h_nt"][i]).mean() < past.MIN_VALID:
                dropped.append({**e, "reason": "too few valid SYM-H records"})
                continue
            w = {"start_ns": start, "end_ns": start + WINDOW_NS}
            fact = past.series(w, g, flux, pb, sorted({int(x) for x in sat[i]}), OUT, "DL-207",
                               "make_small_storms.py")  # fmt: skip
            if fact["peak_pfu"] != e["peak_pfu"]:
                raise SystemExit(f"{fact['name']}: peak {fact['peak_pfu']}, listed {e['peak_pfu']}")
            hours = float((np.nan_to_num(flux[i], nan=-1.0) >= SMALL_PFU).sum()) / 12
            storms.append({**fact, "hours_ge10": round(hours, 2)})
    storms.sort(key=lambda x: str(x["name"]))
    sel = {"decision": "DL-207", "generated_by": "scripts/data/make_small_storms.py",
           "years": list(past.YEARS), "threshold_pfu": SMALL_PFU, "below_pfu": LARGE_PFU,
           "min_valid_fraction": past.MIN_VALID, "not_qualifying": [*doc["left_out"], *dropped],
           "n_storms": len(storms), "test_storms": storms}  # fmt: skip
    (OUT / "selection.json").write_text(json.dumps(sel, indent=1) + "\n", encoding="ascii")
    print(len(storms), "storms;", len(dropped), "dropped for SYM-H")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--list", type=Path, nargs="+", metavar="FOLDER")
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    events = OUT / "events.json"
    if args.list:
        t, flux, used, bad = all_flux(args.list)
        keep, left, ours = pick(t, flux, recorded_starts())
        inside = np.zeros(len(t), dtype=bool)
        for a in [*recorded_starts(), *(rule.ns(e["window_start_utc"][:10]) for e in keep)]:
            inside |= (t >= a) & (t < a + WINDOW_NS)
        x = np.nan_to_num(flux, nan=-1.0)
        hours = {f"ge{v}": [round(float(((x >= v) & k).sum()) / 12, 1) for k in (inside, ~inside)]
                 for v in (10, 20, 40)}  # fmt: skip
        OUT.mkdir(parents=True, exist_ok=True)
        doc = {
            "note": "Episodes of at least 10 pfu outside the 49 recorded storms (DL-207)",
            "months_without_flux": bad, "episodes_in_recorded_storms": ours, "left_out": left,
            "hours_in_and_outside_all_windows": hours,
            "satellites": {f"{m[0]}-{m[1]:02d}": used[m] for m in months(keep)}, "events": keep,
        }  # fmt: skip
        events.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii")
        print(len(keep), "windows;", len(left), "left out;", ours, "episodes in recorded storms;",
              "months without flux:", bad)  # fmt: skip
        return
    doc = json.loads(events.read_text())
    if args.fetch:
        for m in months(doc["events"]):
            sat = doc["satellites"][f"{m[0]}-{m[1]:02d}"]
            for f in (past.goes_file(sat, m), past.omni_file(m)):
                r = fetch(f)
                print(f.dataset, f.name, r.bytes, r.sha256, f.url, flush=True)
        return
    build(doc)


if __name__ == "__main__":
    main()
