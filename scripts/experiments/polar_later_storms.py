"""The polar satellite check for the two past storms that its text files do not reach.

``polar_cutoff_check.py`` used 16-s text files, which end in 2014, so the windows from 20 June 2015
and 3 September 2017 were left out. The same archive has 2-s files from 2012 on. This script turns
them into the same 16-s samples, checks that against days that exist in both forms, and then applies
the functions and constants of ``polar_cutoff_check`` to the two storms, unchanged.

    uv run python scripts/experiments/polar_later_storms.py --data <dir> --fetch     # about 220 MB
    uv run python scripts/experiments/polar_later_storms.py --data <dir> --out <dir>

*Files:* level 1a (``*_raw.nc``) holds the counts per second of the omnidirectional channels P6, P7
and P8 (> 16, > 35 and > 70 MeV). Level 1b (``*_proc.nc``) holds only fluxes from a fitted spectrum
and cannot replace them. P8 is read out every second time; -1 means that a channel was not read.

*Samples:* a text sample is the mean of eight 2-s values, minor frames 0 - 140 or 160 - 300 of the
instrument's 32-s frame. Its time and place are those of the fifth value. This was found by
comparing the two forms, not from a document. While the calibration flag ``mep_IFC_on`` is 1 (it is
read once per frame), the text files hold no counts, and neither do the samples made here.

*Known difference:* now and then the end of a 2-s record is lost and reads as zero. The text files
leave such a value out; this reader does not. On the validation files, 499 of 452 661 samples
differ in P6; the 60 of them above 30 counts/s are 12 % too low in the median, 18 % at most.

*Validation, before either storm is read.* On three days, at least 99 % of the samples of every
satellite must be found, and at least 99 % must agree in each channel within 0.02 counts/s and in
position within 0.05 deg. The storms of May 2013 and January 2014 must also give the recorded
danger and cleared time within 1 %. If not, the script stops. The first version ignored the
calibration flag and failed on May 2013 (48 s of danger in the cleared region instead of 0). The
flag was added then; January 2014 was run only afterwards, as a check that is not part of the fix.

MetOp-01 has no text files, so its reading cannot be validated. It is reported separately.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest import mock

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import polar_cutoff_check as pc  # noqa: E402

from astramesh.evaluation.manifest import git_state  # noqa: E402
from astramesh.forecast.replay import StormSeries  # noqa: E402

URL = "https://www.ncei.noaa.gov/data/poes-metop-space-environment-monitor/access/l1a/v01r00/"
PINS = ROOT / "configs" / "data" / "past_storms" / "polar_files_later.csv"
RECORDED = ROOT / "docs" / "results" / "polar_check_storms.csv"
LATER = ("20150620", "20170903")
KNOWN = ("20130520", "20140105")  # storms with a recorded result, for the whole chain
DAYS = ("20130523", "20140108", "20140912")
UNVALIDATED = "m01"
CPS_TOLERANCE, DEG_TOLERANCE, SHARE = 0.02, 0.05, 0.99
FRAME_S, HALF = 32.0, 160  # one instrument frame [s]; minor frames in one 16-s sample
MIN_VALUES = 4  # of 8, otherwise no sample
FILL = -999.0  # no value, as in the text files


# -- reading ----------------------------------------------------------------------------------
def to_16s(
    t: pc.Floats,
    minor: pc.Floats,
    lat: pc.Floats,
    lon: pc.Floats,
    calibration: pc.Floats,
    cps: dict[str, pc.Floats],
) -> dict[str, pc.Floats]:
    """16-s samples as in the text files, from 2-s values (time in s, longitude 0 - 360)."""
    start = np.round((t - minor / 10.0) / FRAME_S * 16).astype(np.int64)  # frame, to 2 s
    pulsed = np.isin(start, start[calibration == 1])
    key = 2 * start + (minor >= HALF)
    _, group = np.unique(key, return_inverse=True)
    n = int(group.max()) + 1 if len(group) else 0
    place = np.full(n, -1)
    fifth = minor % HALF == HALF // 2
    place[group[fifth]] = np.flatnonzero(fifth)
    keep = (place >= 0) & (np.bincount(group, minlength=n) >= MIN_VALUES)
    at = place[keep]
    out = {"t": t[at], "lat": lat[at], "lon": (lon[at] + 180) % 360 - 180}
    for k, v in cps.items():
        read = (v >= 0) & ~pulsed
        total = np.bincount(group, np.where(read, v, 0.0), n)
        count = np.bincount(group, read, n)
        out[k] = np.where(count > 0, total / np.maximum(count, 1), FILL)[keep]
    return out


def read_raw(path: Path) -> dict[str, pc.Floats]:
    """One day of one satellite, in the form of ``polar_cutoff_check.read``."""
    with h5py.File(path) as f:

        def column(name: str) -> pc.Floats:
            return np.asarray(f[name][:], dtype=np.float64)

        return to_16s(
            column("time") / 1e3,  # milliseconds, although the file says seconds
            column("minor_frame"), column("lat"), column("lon"), column("mep_IFC_on"),
            {k: column(f"mep_omni_cps_{k}") for k in ("p6", "p7", "p8")},
        )  # fmt: skip


# -- validation -------------------------------------------------------------------------------
def agreement(text: dict[str, pc.Floats], raw: dict[str, pc.Floats]) -> dict[str, Any]:
    """How far the samples of the two forms agree, matched by time."""
    if len(raw["t"]) == 0:
        return {"text_samples": len(text["t"]), "found": 0.0, "agree": False}
    i = np.clip(np.searchsorted(raw["t"], text["t"] - 1.0), 0, len(raw["t"]) - 1)
    hit = np.abs(raw["t"][i] - text["t"]) < 1.0
    a, b = ({k: v[j] for k, v in d.items()} for d, j in ((text, hit), (raw, i[hit])))
    dlat = np.abs(a["lat"] - b["lat"])
    dlon = np.abs((a["lon"] - b["lon"] + 180) % 360 - 180) * np.cos(np.radians(a["lat"]))
    res: dict[str, Any] = {"text_samples": len(hit), "found": float(hit.mean()),
                           "position": float((np.maximum(dlat, dlon) < DEG_TOLERANCE).mean()),
                           "position_max_deg": float(np.maximum(dlat, dlon).max())}  # fmt: skip
    for k in ("p6", "p7", "p8"):
        d = np.abs(a[k] - b[k])
        res[k] = float((d < CPS_TOLERANCE).mean())
        res[f"{k}_max_cps"] = float(d.max())
    res["agree"] = all(res[k] >= SHARE for k in ("found", "position", "p6", "p7", "p8"))
    return res


def validate(files: dict[str, list[Path]]) -> dict[str, Any]:
    days = {}
    for f in files["validation"]:
        text = pc.RAW / f.name.replace("_raw.nc", ".txt")
        days[f.stem.removesuffix("_raw")] = agreement(pc.read(text), read_raw(f))
    with RECORDED.open(newline="") as fh:
        recorded = {r["storm"]: r for r in csv.DictReader(fh)}
    storms, same = {}, True
    for name in KNOWN:
        rows, cross = run_storm(name, files[name])
        keys = [f"{k}_{x:.0f}" for x in pc.LIMITS_PFU for k in ("danger", "cleared_m5")]
        pairs = {k: [sum(r[k] for r in rows), float(recorded[name][k])] for k in keys}
        pairs["crossings"] = [len(cross), float(recorded[name]["n_crossings"])]
        same &= all(abs(a - b) <= 0.01 * b for a, b in pairs.values())
        storms[name] = {k: {"from_2s": a, "recorded": b} for k, (a, b) in pairs.items()}
    ok = bool(days) and all(d["agree"] for d in days.values()) and same
    return {"days": days, "storms": storms, "storms_agree": same, "passed": ok}


# -- storms -----------------------------------------------------------------------------------
def run_storm(name: str, files: list[Path]) -> tuple[pc.Rows, pc.Rows]:
    """``polar_cutoff_check.study`` for each satellite, with the 2-s files behind it."""
    s = next(x for x in pc.test_storms() if x["name"] == name)
    series = StormSeries.load(s["series_file"], s["series_sha256"])
    rows, cross = [], []
    with mock.patch.object(pc, "read", read_raw):
        for sat in sorted({f.name.split("_")[1] for f in files}):
            r, c = pc.study(name, series, [f for f in files if f.name.split("_")[1] == sat])
            rows.append(r | {"n_crossings": len(c)})
            cross += c
    return rows, cross


def report(rows: pc.Rows, cross: pc.Rows) -> dict[str, Any]:
    """Times [h, s] and edge percentiles, without the verdicts, which belong to the 44 storms."""
    res = pc.summarize(rows, cross)
    out: dict[str, Any] = {
        "satellites": [r["satellites"] for r in rows],
        "satellite_hours": round(sum(r["hours"] for r in rows), 1),
        "hours_cleared": round(sum(r["time_cleared_m5"] for r in rows) / 3600, 1),
        "edge_minus_model_deg": res["edge_minus_model_deg"],
        "limits": {},
    }
    for x in pc.LIMITS_PFU:
        r = res["limits"][f"{x:.0f}"]
        with_e = sum(q[f"cleared_with_electrons_{x:.0f}"] for q in rows)
        out["limits"][f"{x:.0f}"] = {
            k: r[k] for k in ("danger_h", "share_inside_model_edge", "cleared_s", "share_cleared")
        } | {"cleared_with_electrons_s": with_e}
    return out


# -- files ------------------------------------------------------------------------------------
def wanted() -> list[tuple[str, str, str]]:
    """(group, year, day) of every file to get."""
    out = [("validation", d[:4], d) for d in DAYS]
    for s in pc.test_storms():
        if s["name"] in (*KNOWN, *LATER):
            first = dt.date.fromisoformat(s["window_start_utc"])
            days = [first + dt.timedelta(days=k) for k in range(8)]
            out += [(s["name"], f"{d:%Y}", f"{d:%Y%m%d}") for d in days]
    return out


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return bytes(r.read())


def fetch(data: Path) -> None:
    """Download the files and write their pins. Known days: only satellites with text files."""
    with pc.PINS.open(newline="") as fh:
        text = {r["file"].rsplit("/", 1)[1].removesuffix(".txt") for r in csv.DictReader(fh)}
    jobs = []
    listing: dict[str, list[str]] = {}
    for group, year, day in wanted():
        if year not in listing:
            page = _get(f"{URL}{year}/").decode("latin-1")
            listing[year] = sorted(set(re.findall(r'href="((?:noaa|metop)\d\d)/"', page)))
        for sat in listing[year]:
            stem = f"poes_{sat[0]}{sat[-2:]}_{day}"
            if group in LATER or stem in text:
                jobs.append((group, f"{year}/{sat}/{stem}_raw.nc"))
    data.mkdir(parents=True, exist_ok=True)

    def one(job: tuple[str, str]) -> dict[str, Any] | None:
        path = data / job[1].rsplit("/", 1)[1]
        if not path.exists():
            try:
                path.write_bytes(_get(URL + job[1]))
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                print("not in the archive:", job[1])
                return None
        raw = path.read_bytes()
        return {"storm": job[0], "file": job[1], "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest()}  # fmt: skip

    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, jobs) if r is not None]
    pc._write(PINS, rows)
    print(len(jobs), "wanted;", len(rows), "found;", sum(r["bytes"] for r in rows) / 1e6, "MB")


def pinned(data: Path) -> dict[str, list[Path]]:
    files: dict[str, list[Path]] = {}
    with PINS.open(newline="") as fh:
        for p in csv.DictReader(fh):
            path = data / p["file"].rsplit("/", 1)[1]
            if hashlib.sha256(path.read_bytes()).hexdigest() != p["sha256"]:
                raise ValueError(f"{path.name}: not the pinned file")
            files.setdefault(p["storm"], []).append(path)
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--data", type=Path, required=True, help="folder of the 2-s files")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.fetch:
        fetch(a.data)
        return 0
    if a.out is None:
        ap.error("--out is needed")
    a.out.mkdir(parents=True, exist_ok=True)
    files, git = pinned(a.data), git_state(ROOT)
    meta: dict[str, Any] = {"experiment": "The cleared region against polar satellites, two later "
                            "storms", "git_commit": git["commit"], "git_dirty": git["dirty"],
                            "validation": validate(files)}  # fmt: skip
    ok = meta["validation"]["passed"]
    if ok and not a.validate_only:
        all_rows: pc.Rows = []
        all_cross: pc.Rows = []
        for name in LATER:
            rows, cross = run_storm(name, files[name])
            all_rows += rows
            all_cross += cross
            old = [r for r in rows if r["satellites"] != UNVALIDATED]
            meta[name] = {
                "validated_satellites": report(
                    old, [c for c in cross if c["satellite"] != UNVALIDATED]
                ),
                "all_satellites": report(rows, cross),
            }
        pc._write(a.out / "polar_later_storms.csv", all_rows)
        pc._write(a.out / "polar_later_crossings.csv", all_cross)
    (a.out / "polar_later_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta, indent=1))
    if not ok:
        print("The two forms do not agree: the storms were not read.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
