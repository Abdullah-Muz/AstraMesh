"""Screen GOES-R proton data for storms that meet the DL-113 rule (DL-146 item 8).

    uv run --locked python scripts/data/screen_storms.py --satellite 18 \\
        --start 2026-11-01 --dir <dir> [--end 2026-12-21] [--no-download] [--report r.json]

Looks up the daily SEISS/SGPS L2 5-min files of one satellite in the NOAA NCEI archive,
downloads the ones not yet in ``--dir`` (highest processing version per day) and applies
the DL-113 rule with the functions of ``make_heldout_series.py`` and the DL-068 flux of
``astramesh.datasets.goes``: episodes of records >= 100 pfu merged below 48 h, and an
8-day window from 00:00 UT two days before each episode's first record. ``--end`` is the
last day screened; without it, the last day in the archive.

A window **qualifies** only if it lies inside the screened period and both sources give a
contiguous grid over it: every 5-min GOES record is present (a record without a valid flux
is present) and the OMNI 1-min files cover it. OMNI files are fetched only for windows that
pass the GOES part. A window that runs past the last screened day, or whose OMNI month is
not published, is **pending**. A missing day is never read as quiet: it is listed, and the
exit status is 1 while any day of the period is missing or unreadable.

GOES-16 and GOES-17 files before v3-0-0 (v1-0-1, v2-0-0) are read here only; the
simulation's loader refuses them. They differ in the name of the time variable
(``L2_SciData_TimeStamp`` instead of ``time``); the other variables this flux needs have
the same names, shapes, units and fill values. v1-0-1 has no sensor-temperature correction.
Two satellites are two instruments: a storm found on another satellite is not
interchangeable with a GOES-18 one, and this script does not choose a held-out storm.

Files are not pinned: sha256 values are printed to the report, to be pinned through
``configs/data/sources.yaml`` if a storm is adopted. Nothing is written outside ``--dir``
and ``--report``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from astramesh.datasets import goes, omni
from astramesh.datasets.goes import STEP_NS, ProtonSeries
from astramesh.datasets.sources import RAW

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_heldout_series as rule

GOES_URL = (
    "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/"
    "goes{sat}/l2/data/sgps-l2-avg5m/{year}/{month}/"
)
OMNI_URL = "https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/"
USER_AGENT = "research-data-fetch/1.0"
NAME = re.compile(r"sci_sgps-l2-avg5m_g(\d\d)_d(\d{8})_v(\d+)-(\d+)-(\d+)\.nc")
OLD_TIME = "L2_SciData_TimeStamp"  # time variable before v3-0-0
DAY_NS = rule.DAY_NS
PER_DAY = DAY_NS // STEP_NS
FloatArray = npt.NDArray[np.float64]


# -- files ---------------------------------------------------------------------------------
def day_str(t_ns: int) -> str:
    return rule.utc(t_ns, "D")


def newest(names: list[str], satellite: int) -> dict[str, str]:
    """{yyyymmdd: file name} with the highest processing version per day."""
    best: dict[str, tuple[tuple[int, ...], str]] = {}
    for n in names:
        m = NAME.fullmatch(n)
        if m is None or int(m[1]) != satellite:
            continue
        key = (int(m[3]), int(m[4]), int(m[5]))
        if m[2] not in best or key > best[m[2]][0]:
            best[m[2]] = (key, n)
    return {d: n for d, (_, n) in best.items()}


def _open(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=120)


def list_month(satellite: int, year: str, month: str) -> list[str]:
    """File names in the archive's month folder ([] if the folder does not exist)."""
    try:
        with _open(GOES_URL.format(sat=satellite, year=year, month=month)) as r:
            html = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise
    return sorted({m.group(0) for m in NAME.finditer(html)})


def download(url: str, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    try:
        with _open(url) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)


# -- reading -------------------------------------------------------------------------------
def read_day(path: Path) -> ProtonSeries:
    """The DL-068 flux of one daily file, current or old format."""
    import h5py  # data group only

    with h5py.File(path, "r") as h:
        if "time" in h:
            current = True
        elif OLD_TIME in h:
            current = False
            units = h[OLD_TIME].attrs["units"]
            units = units.decode() if isinstance(units, bytes) else str(units)
            if units not in goes.TIME_UNITS:
                raise ValueError(f"{path.name}: unexpected time units {units!r}")
            sec = goes._var(h, OLD_TIME)
            rest = [goes._var(h, k) for k in (
                "AvgDiffProtonFlux", "DiffValidL1bSamplesInAvg", "L1bRecordsInAvg",
                "AvgIntProtonFlux", "DiffProtonLowerEnergy", "DiffProtonUpperEnergy")]  # fmt: skip
        else:
            raise ValueError(f"{path.name}: no time variable ('time' or '{OLD_TIME}')")
    if current:
        return goes.read_file(path)
    if np.isnan(sec).any() or np.any(sec != np.round(sec)):
        raise ValueError(f"{path.name}: missing or fractional time stamps")
    t = goes.TIME_EPOCH_NS + sec.astype(np.int64) * 10**9
    return goes._flux(goes._Raw(t, *rest))


@dataclass
class Series:
    """The screened period on its 5-min grid; ``have`` marks records present in a file."""

    t_ns: npt.NDArray[np.int64]
    flux: FloatArray  # pfu, NaN = no valid flux or no record
    have: npt.NDArray[np.bool_]
    n_units: npt.NDArray[np.int64]  # valid sensor units per record (0 - 2)
    files: list[dict[str, Any]] = field(default_factory=list)
    missing: dict[str, str] = field(default_factory=dict)  # day: reason


def assemble(files: dict[str, Path], lo_ns: int, hi_ns: int, reasons: dict[str, str],
             read: Callable[[Path], ProtonSeries] = read_day) -> Series:  # fmt: skip
    """Read one file per day (``files``: yyyymmdd -> path) onto the grid of [lo, hi).
    ``reasons`` gives why a day has no file."""
    n = (hi_ns - lo_ns) // STEP_NS
    s = Series(lo_ns + np.arange(n, dtype=np.int64) * STEP_NS, np.full(n, np.nan),
               np.zeros(n, dtype=bool), np.zeros(n, dtype=np.int64))  # fmt: skip
    for d in range(lo_ns, hi_ns, DAY_NS):
        day = day_str(d)
        path = files.get(day.replace("-", ""))
        if path is None:
            s.missing[day] = reasons.get(day, "no file")
            continue
        try:
            p = read(path)
            k = (p.t_ns - lo_ns) // STEP_NS
            off = np.any((p.t_ns < d) | (p.t_ns >= d + DAY_NS) | ((p.t_ns - d) % STEP_NS != 0))
            if off or np.any(np.diff(p.t_ns) <= 0):
                raise ValueError("time stamps are not this day's 5-min grid")
        except (OSError, KeyError, ValueError) as e:
            s.missing[day] = f"unreadable: {path.name}: {e}"
            continue
        s.flux[k], s.have[k] = p.flux_ge10, True
        s.n_units[k] = np.isfinite(p.flux_by_unit).sum(axis=1)
        s.files.append({"day": day, "name": path.name, "records": len(k),
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})  # fmt: skip
        if len(k) < PER_DAY:
            s.missing[day] = f"incomplete: {len(k)} of {PER_DAY} records"
    return s


# -- the rule ------------------------------------------------------------------------------
def screen(s: Series, omni_reason: Callable[[int, int], str | None]) -> dict[str, Any]:
    """Episodes and windows by the DL-113 rule. ``omni_reason(start, end)`` returns None if
    OMNI covers the window, else why not (called only for windows that pass the GOES part)."""
    lo, hi = int(s.t_ns[0]), int(s.t_ns[-1]) + STEP_NS
    eps: list[dict[str, Any]] = []
    for a, b in rule.episodes(s.t_ns, s.flux):
        f = s.flux[a : b + 1]
        top = a + int(np.nanargmax(f))
        eps.append({"first_ge100_utc": rule.utc(int(s.t_ns[a])),
                    "last_ge100_utc": rule.utc(int(s.t_ns[b])),
                    "peak_pfu": round(float(s.flux[top]), 1),
                    "peak_utc": rule.utc(int(s.t_ns[top])),
                    "hours_ge100": round(float((f >= rule.THRESHOLD_PFU).sum())
                                         * STEP_NS / 3.6e12, 2),
                    "first_ns": int(s.t_ns[a])})  # fmt: skip
    windows: list[dict[str, Any]] = []
    last_ok: dict[str, Any] | None = None
    for e in eps:
        t = int(e.pop("first_ns"))
        if last_ok is not None and t < last_ok["end_ns"]:  # absorbed (DL-113)
            last_ok["episodes_utc"].append(e["first_ge100_utc"])
            continue
        w = rule.windows([t], lo, hi)[0]
        status = "qualifies"
        reason: str | None = None
        inside = s.have[(s.t_ns >= w["start_ns"]) & (s.t_ns < w["end_ns"])]
        if w["start_ns"] < lo:
            status, reason = "does not qualify", "window starts before the period"
        elif not inside.all():
            status, reason = "does not qualify", "GOES records missing inside the window"
        elif w["end_ns"] > hi:
            status, reason = "pending", "window runs past the last screened day"
        elif (reason := omni_reason(w["start_ns"], w["end_ns"])) is not None:
            status = "pending"
        rec = {"window_start_utc": day_str(w["start_ns"]), "status": status, "reason": reason,
               "episodes_utc": [e["first_ge100_utc"]], "end_ns": w["end_ns"]}  # fmt: skip
        windows.append(rec)
        if status == "qualifies":
            last_ok = rec
    for w in windows:
        del w["end_ns"]
    valid = np.isfinite(s.flux)
    peak = int(np.nanargmax(s.flux)) if valid.any() else None
    ge10 = np.nan_to_num(s.flux, nan=0.0) >= rule.QUIET_PFU
    return {
        "period_utc": [day_str(lo), day_str(hi - 1)],
        "rule": {k: rule.RULE[k] for k in ("threshold_pfu", "merge_h", "lead_days",
                                           "window_days")},
        "days_in_period": (hi - lo) // DAY_NS,
        "days_missing_or_incomplete": s.missing,
        "records_without_valid_flux": int((s.have & ~valid).sum()),
        "records_from_one_sensor_unit": int((s.have & (s.n_units == 1)).sum()),
        "records": int(s.have.sum()),
        "peak_pfu": None if peak is None else round(float(s.flux[peak]), 2),
        "peak_utc": None if peak is None else rule.utc(int(s.t_ns[peak])),
        "daily_peaks_ge10_pfu": {
            day_str(d): round(float(np.nanmax(s.flux[m])), 1)
            for d in range(lo, hi, DAY_NS)
            if (m := (s.t_ns >= d) & (s.t_ns < d + DAY_NS) & ge10).any()
        },
        "episodes": eps,
        "windows": windows,
    }  # fmt: skip


def omni_checker(folder: Path, fetch: bool) -> Callable[[int, int], str | None]:
    """OMNI half of the rule: the 1-min files of the window's months exist and cover it."""

    def reason(start_ns: int, end_ns: int) -> str | None:
        months = sorted({day_str(d)[:7].replace("-", "") for d in range(start_ns, end_ns, DAY_NS)})
        covered = 0
        for m in months:
            path = folder / f"omni_min{m}.asc"
            if not path.exists() and fetch:
                try:
                    download(OMNI_URL + path.name, path)
                except OSError as e:
                    return f"OMNI {path.name} not available ({e})"
            if not path.exists():
                return f"OMNI {path.name} not available"
            t = omni.read_file(path).t_ns  # raises unless the minutes are consecutive
            covered += int(((t >= start_ns) & (t < end_ns)).sum())
        want = (end_ns - start_ns) // omni.MINUTE_NS
        return None if covered == want else f"OMNI covers {covered} of {want} minutes"

    return reason


def gather(satellite: int, lo_ns: int, end_day: str | None, folder: Path, fetch: bool
           ) -> tuple[dict[str, Path], dict[str, str], int]:  # fmt: skip
    """Files per day (downloading if ``fetch``), reasons for days without one, and the end
    (ns, exclusive) of the period."""
    last = rule.ns(end_day) if end_day else int(np.datetime64("today", "D").astype("M8[ns]")
                                                .astype(np.int64))  # fmt: skip
    days = [day_str(d) for d in range(lo_ns, last + DAY_NS, DAY_NS)]
    names = [p.name for p in folder.glob("*.nc")]
    reasons: dict[str, str] = {}
    urls: dict[str, str] = {}
    if fetch:
        for year, month in sorted({(d[:4], d[5:7]) for d in days}):
            try:
                found = list_month(satellite, year, month)
            except OSError as e:
                reasons.update({d: f"archive listing failed: {e}" for d in days
                                if d.startswith(f"{year}-{month}")})  # fmt: skip
                continue
            base = GOES_URL.format(sat=satellite, year=year, month=month)
            urls.update({n: base + n for n in found})
            names += found
    best = newest(names, satellite)
    files: dict[str, Path] = {}
    for d in days:
        name = best.get(d.replace("-", ""))
        if name is None:
            reasons.setdefault(d, "no file in the archive" if fetch else "no local file")
            continue
        path = folder / name
        if not path.exists():
            try:
                download(urls[name], path)
            except OSError as e:
                reasons[d] = f"download failed: {e}"
                continue
        files[d.replace("-", "")] = path
    if end_day is None:  # stop at the last day found; later days are not published yet
        if not best:
            raise SystemExit(f"no GOES-{satellite} file found from {days[0]}")
        in_period = [d for d in days if d.replace("-", "") in best]
        if not in_period:
            raise SystemExit(f"no GOES-{satellite} file found from {days[0]}")
        last = rule.ns(in_period[-1])
    return files, reasons, last + DAY_NS


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--satellite", type=int, required=True, help="GOES number: 16, 17, 18 or 19")
    ap.add_argument("--start", required=True, help="first day, yyyy-mm-dd")
    ap.add_argument("--end", help="last day, yyyy-mm-dd (default: the last one in the archive)")
    ap.add_argument("--dir", type=Path, required=True, help="folder for the data files")
    ap.add_argument("--no-download", action="store_true", help="use only files in --dir")
    ap.add_argument("--report", type=Path, help="write the full result as JSON")
    a = ap.parse_args(argv)
    fetch = not a.no_download
    if fetch and a.dir.resolve().is_relative_to(RAW.resolve()):
        ap.error(f"{a.dir} holds pinned data; choose another folder or use --no-download")
    if fetch:
        a.dir.mkdir(parents=True, exist_ok=True)
    lo = rule.ns(a.start)
    files, reasons, hi = gather(a.satellite, lo, a.end, a.dir, fetch)
    if hi <= lo:
        ap.error("--end is before --start")
    s = assemble(files, lo, hi, reasons)
    out = {"satellite": f"GOES-{a.satellite}", **screen(s, omni_checker(a.dir, fetch))}
    versions: dict[str, int] = {}
    for f in s.files:
        v = f["name"].rsplit("_", 1)[1].removesuffix(".nc")
        versions[v] = versions.get(v, 0) + 1
    out["files_by_version"] = versions
    print(json.dumps(out, indent=1))
    if a.report is not None:
        a.report.write_text(json.dumps({**out, "files": s.files}, indent=1) + "\n",
                            encoding="ascii")  # fmt: skip
    n_ok = sum(w["status"] == "qualifies" for w in out["windows"])
    print(f"{out['satellite']} {' to '.join(out['period_utc'])}: {len(out['episodes'])} "
          f"episode(s) >= {rule.THRESHOLD_PFU:g} pfu, {n_ok} qualifying window(s), "
          f"{len(s.missing)} day(s) missing, unreadable or incomplete")  # fmt: skip
    return 1 if s.missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
