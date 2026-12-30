# /// script
# dependencies = ["cdflib==1.3.17", "numpy", "scipy", "pydantic", "pyyaml"]
# ///
"""The per-pass rule and the closed zone at 450 to 680 km, against protons seen by SAMPEX (DL-248).

Every check of the rule against real satellites was made at about 840 km. SAMPEX flew near the
simulated height of 525 km. Its telescope PET sorts protons by energy loss into 15 bands from 19 to
500 MeV, 6 s at a time. Two questions, on the 26 storms and 68 quiet days of DL-242:

 B  (primary) Near the South Atlantic: does the wider closed zone of DL-212 close the protons of the
    belt at this height?
 A  Elsewhere, in the storms: how much of the measured danger lies where the rule lets a payload
    work?

*Scale.* The limits are on GOES's scale and PET reads lower, so it is multiplied by 1.40: over the
polar caps of the 26 storms (2 081 passes) it reads 0.71 of GOES above 19 MeV. A first factor, 1.85
from two weak events on the development days, failed the validation (DL-248). The second factor is
tested on other events: all 44 days outside the storms on which GOES was at 10 pfu or more for 6 h.

*Flux above 10 MeV.* PET starts at 19 MeV. Three readings of the same counts:

 N  protons of 19 to 500 MeV, nothing added (belt only)
 S  N, carried down to 10 MeV with the power law between PET's bands 19 - 27 and 27 - 65 MeV over
    30 s, exponent held between 0 and 5
 G  N times GOES's ratio of the flux above 10 to that above 19 MeV at the time (storm protons only)

B is judged with N and S, A with S and G, and a mark counts as met only if both readings meet it.

*Direction.* PET looks one way, near the South Atlantic mostly across the field, where trapped
protons are most. Only samples 60 to 120 deg from the field count for B; so the reading is an upper
value of the mean over all directions.

*Gaps.* PET gives no value for a quarter of the time. In each cell (A: 3 deg of invariant latitude,
B: 10 by 20 deg of latitude and longitude), open and closed, the measured share of danger is taken
for all the time spent there. Open time in cells without a measurement is reported.

    P="uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy --with pydantic \
       --with pyyaml python scripts/experiments/low_height_check.py"         (with PYTHONPATH=src)
    $P --fetch --pet <dir> --orbit <dir>                     # 0.5 GB from Caltech
    $P --pet <dir> --orbit <dir> --out <dir> --dev           # the 16 days that DL-190 had read
    $P --pet <dir> --orbit <dir> --out <dir> --validate      # polar caps against GOES, other events
    $P --pet <dir> --orbit <dir> --out <dir> --test          # the marks

``--orbit``: the orbit files of ``ion_access.py --fetch`` (DS-22). Marks and what follows from each:
decision log, DL-248, and ``judge``.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache, partial
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import ion_access as ia
import make_belt_map as mk
import make_past_storms as mp
import polar_cutoff_check as polar

from astramesh.dynamics import radiation_belt as rb
from astramesh.dynamics.geomagnetic import decimal_year

ROOT = Path(__file__).resolve().parents[2]
PINS = ROOT / "configs" / "data" / "low_height" / "pet_files.csv"
PLACE_PINS = PINS.with_name("place_files.csv")
URL = "https://izw1.caltech.edu/sampex/DataCenter/DATA/PETProtonsAlphas/Protons"
Array = np.ndarray
#: days that DL-190 read; they are used to develop this script and are no part of the test
DEV = [*range(20000404, 20000409), *range(20020316, 20020322), *range(20031208, 20031213)]
#: width of each band [MeV]: 19 - 27.4, 27.4 - 65.2, 65.2 - 85.1, 85.1 - 500
WIDTHS = np.array(
    [2.1, 2.1, 2.0, 2.2, 10.0, 8.4, 7.2, 12.2, 5.3, 5.6, 9.0, 34.9, 80.0, 100.0, 200.0]
)
LOW, NEXT = slice(0, 4), slice(4, 8)
AT_LOW, AT_NEXT = (19.0 * 27.4) ** 0.5, (27.4 * 65.2) ** 0.5
STEEPEST, SMOOTH = 5.0, 5
STEP_S, GUARD = 6.0, int(polar.GUARD_S // 6.0) + 1
HEIGHTS = np.arange(450.0, 701.0, 50.0)
ACROSS_DEG, ATTITUDE_OK = (60.0, 120.0), (0, 1, 100, 101)
CAP_DEG = 72.0
LIMITS = {"B": (10.0, 20.0, 40.0), "A": (10.0, 20.0, 50.0, 100.0, 200.0)}
READINGS = {"B": ("N", "S"), "A": ("S", "G")}
TWICE = "N2"  # N doubled: B with a reading that may be half of the truth
SCALE = 1.40  # PET to GOES above 19 MeV, over the polar caps in the 26 storms (1.85 / 1.3206)
#: events outside the storms, by GOES alone (6 h at 10 pfu or more), for the second validation
CHECK = """1999-04-25 1999-06-02 1999-06-03 1999-06-04 1999-06-05 2000-06-07 2000-06-08 2000-06-11
2000-07-22 2000-10-16 2000-10-26 2001-01-29 2001-03-29 2001-03-30 2001-03-31 2001-04-16 2001-04-17
2001-04-18 2001-04-19 2001-04-20 2001-05-08 2001-06-15 2001-06-16 2001-11-19 2001-11-20 2002-01-01
2002-01-02 2002-01-03 2002-01-04 2002-01-11 2002-01-12 2002-01-13 2002-01-15 2002-01-16 2002-04-17
2002-07-07 2002-07-23 2002-07-24 2002-07-25 2002-07-26 2003-05-29 2003-05-31 2003-12-03
2004-04-11"""
PLACES = "https://izw1.caltech.edu/sampex/DataCenter/DATA/PSSet/Text"
# -- marks
SHARE, WORST, STORM_H = 0.01, 0.05, 1.0
STRICT = (0.0005, 0.01)
TENTH, DECIDES_S = 0.1, 600.0
LEAST_DANGER_H, LEAST_SEEN = 20.0, 0.5
RATIO, WITHIN_2 = (0.67, 1.5), 0.8
LEVELS = ((10.0, 100.0), (100.0, 1000.0), (1000.0, np.inf))
CAPS_MIN, LEVEL_MIN, FALSE_ALARMS = 5, 20, 1e-4


# -- files ------------------------------------------------------------------------------------
def tag(day: dt.date) -> str:
    return f"{day.year}{day.timetuple().tm_yday:03d}"


def dev_days() -> list[dt.date]:
    return [dt.date(n // 10000, n // 100 % 100, n % 100) for n in DEV]


def fetch(pet: Path) -> None:
    pet.mkdir(parents=True, exist_ok=True)
    rows = []
    every = {d for _, _, d in ia.plan()} | set(dev_days()) | set(check_days())
    for day in sorted(every):
        for k in "1234":
            f = pet / f"pp0{k}{tag(day)}.zip"
            if not f.exists():
                subprocess.run(["curl", "-sf", "--retry", "3", "-A", "table-download/1.0", "-o",
                                str(f), f"{URL}/{day.year}/{f.name}"], check=False)  # fmt: skip
            if f.exists():
                body = f.read_bytes()
                rows.append({"file": f.name, "bytes": len(body),
                             "sha256": hashlib.sha256(body).hexdigest()})  # fmt: skip
    ia.write(PINS, rows)
    print(len(rows), "files,", sum(r["bytes"] for r in rows) / 1e6, "MB")


def check_days() -> list[dt.date]:
    return [dt.date.fromisoformat(x) for x in CHECK.split()]


def events() -> list[tuple[str, str, list[dt.date]]]:
    """The days of ``CHECK`` as events: days at most two apart belong together."""
    out: list[list[dt.date]] = []
    for d in check_days():
        if out and (d - out[-1][-1]).days <= 2:
            out[-1].append(d)
        else:
            out.append([d])
    return [(f"event {x[0]}", "check", x) for x in out]


def fetch_places(orbit: Path) -> None:
    """Place and pointing on the days of ``CHECK``: Caltech's files hold 27 days, so only the part
    around each day is asked for. Kept: second, radius, longitude, latitude, pitch, flag."""

    def curl(*a: str) -> bytes:
        return subprocess.run(["curl", "-sf", "--retry", "3", "-A", "table-download/1.0", *a],
                              capture_output=True, check=True).stdout  # fmt: skip

    orbit.mkdir(parents=True, exist_ok=True)
    index = curl(f"{PLACES}/").decode()
    files = {m[1]: (m[0], m[2]) for m in
             re.findall(r'href="(PSSet_6sec_(\d{7})_(\d{7})\.txt(?:\.zip)?)"', index)}  # fmt: skip

    def one(day: dt.date) -> dict[str, Any]:
        first = max(k for k in files if k <= tag(day))
        name, last = files[first]
        n = [dt.date(int(x[:4]), 1, 1) + dt.timedelta(int(x[4:]) - 1) for x in (first, last)]
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(curl(f"{PLACES}/{name}"))) as z:
                text = z.read(z.namelist()[0]).decode()
        else:
            head = curl("-I", f"{PLACES}/{name}").decode()
            size = int(re.findall(r"(?i)content-length: (\d+)", head)[-1])
            part = size / ((n[1] - n[0]).days + 1)
            a = max(0, int(((day - n[0]).days - 0.5) * part))
            text = curl(
                "-r", f"{a}-{min(size, int(a + 2 * part)) - 1}", f"{PLACES}/{name}"
            ).decode()
        want = [f"{day.year}", f"{day.timetuple().tm_yday:03d}"]
        got = [w for w in map(str.split, text.splitlines()) if len(w) == 72 and w[:2] == want]
        body = "".join(",".join(w[k] for k in (2, 6, 7, 8, 68, 71)) + "\n" for w in got)
        (orbit / f"places_{tag(day)}.csv").write_text(body)
        return {"file": f"places_{tag(day)}.csv", "bytes": len(body),
                "sha256": hashlib.sha256(body.encode()).hexdigest()}  # fmt: skip

    with ThreadPoolExecutor(4) as ex:
        ia.write(PLACE_PINS, list(ex.map(one, check_days())))


def places(orbit: Path, day: dt.date) -> dict[str, Array] | None:
    """Second of day, place [km, deg], pitch angle and attitude flag of one day."""
    import cdflib

    path, own = orbit / ia.file_name("orbit-attitude_6s", day), orbit / f"places_{tag(day)}.csv"
    names = ("s", "r_km", "lon", "lat", "pitch", "attitude")
    if path.exists():
        o = cdflib.CDF(path)
        geo = o.varget("GEO_Sphr_Pos")
        parts = [o.varget("Sec_of_day"), geo[:, 0], geo[:, 1], geo[:, 2], o.varget("Pitch"),
                 o.varget("Att_Flag")]  # fmt: skip
        return {k: v.astype(float) for k, v in zip(names, parts, strict=True)}
    if not own.exists():
        return None
    x = np.array([y.split(",") for y in checked(own, pinned(PLACE_PINS)).decode().split()], float)
    return dict(zip(names, x.T, strict=True))


def pinned(path: Path) -> dict[str, str]:
    with path.open(newline="") as f:
        return {r["file"]: r["sha256"] for r in csv.DictReader(f)}


def checked(path: Path, pins: dict[str, str]) -> bytes:
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != pins[path.name]:
        raise SystemExit(f"{path.name} differs from its pin")
    return body


# -- one day ----------------------------------------------------------------------------------
def bands(texts: Iterable[str]) -> tuple[Array, Array, Array]:
    """(second of day, flag, intensity by band with NaN where PET gave none) of the four files."""
    parts = []
    for text in texts:
        head, _, body = text.partition("\n")
        parts.append(np.array(body.split(), float).reshape(-1, len(head.split())))
    if not all(np.array_equal(p[:, 0], parts[0][:, 0]) for p in parts):
        raise SystemExit("PET files with different times")
    j = np.concatenate([p[:, 2::2] for p in parts], axis=1)
    flag = np.max([p[:, 1] for p in parts], axis=0).astype(int)
    return parts[0][:, 0], flag, np.where(j > -9, j, np.nan)


def read(pet: Path, orbit: Path, day: dt.date) -> dict[str, Array] | None:
    zips = [pet / f"pp0{k}{tag(day)}.zip" for k in "1234"]
    o = places(orbit, day)
    if o is None or not all(z.exists() for z in zips):
        return None
    texts = []
    for z in zips:
        with zipfile.ZipFile(io.BytesIO(checked(z, pinned(PINS)))) as a:
            texts.append(a.read(a.namelist()[0]).decode("ascii"))
    s, flag, j = bands(texts)
    i = np.clip(np.searchsorted(o["s"], s), 1, len(o["s"]) - 1)
    i = i - (s - o["s"][i - 1] < o["s"][i] - s)
    near = np.abs(o["s"][i] - s) <= STEP_S
    start = dt.datetime.combine(day, dt.time(), dt.UTC).timestamp()
    d = {"t": start + s, "r_km": o["r_km"][i], "lon": (o["lon"][i] + 180) % 360 - 180,
         "lat": o["lat"][i], "pitch": o["pitch"][i], "flag": flag, "j": j,
         "turned": ~np.isin(o["attitude"][i], ATTITUDE_OK)}  # fmt: skip
    return {k: v[near] for k, v in d.items()}


def join(days: list[dict[str, Array] | None]) -> dict[str, Array]:
    got = [d for d in days if d is not None]
    return {k: np.concatenate([d[k] for d in got]) for k in got[0]}


# -- flux -------------------------------------------------------------------------------------
def smooth(x: Array) -> Array:
    """Mean of the measured values among ``SMOOTH`` samples."""
    w, ok = np.ones(SMOOTH), np.isfinite(x)
    n = np.convolve(ok, w, "same")
    return np.where(n > 0, np.convolve(np.where(ok, x, 0.0), w, "same") / np.maximum(n, 1), np.nan)


def carried_down(low: Array, following: Array) -> Array:
    """Width [MeV] by which the intensity of the lowest band group is multiplied for 10 - 19 MeV."""
    with np.errstate(divide="ignore", invalid="ignore"):
        g = np.log(low / following) / np.log(AT_NEXT / AT_LOW)
    g = np.clip(np.where(np.isfinite(g), g, np.where(low > 0, STEEPEST, 0.0)), 0.0, STEEPEST)
    p = np.where(np.abs(1 - g) < 1e-6, 1 + 1e-6, g)
    return np.asarray(AT_LOW**p * (19.0 ** (1 - p) - 10.0 ** (1 - p)) / (1 - p))


def readings(j: Array) -> dict[str, Array]:
    """Protons above 19 MeV (N), twice that, and above 10 MeV (S) [pfu], on GOES's scale."""
    n = SCALE * j @ WIDTHS
    low, following = (SCALE * j[:, s] @ WIDTHS[s] / WIDTHS[s].sum() for s in (LOW, NEXT))
    return {"N": n, TWICE: 2 * n, "S": n + low * carried_down(smooth(low), smooth(following))}


@lru_cache(maxsize=4)
def goes(month: tuple[int, int]) -> tuple[Array, Array, Array]:
    """(start [s], flux above 10, above 30 MeV) of NOAA's main proton satellite."""
    path = next(f for s in mp.order(month)
                if (f := ROOT / "data/raw/DS-13" / mp.goes_name(s, month)).exists())  # fmt: skip
    body = path.read_text(encoding="ascii", errors="replace").partition("\ndata:")[2]
    lines = [x for x in body.splitlines()[1:] if x.strip()]
    names, rows = lines[0].split(","), [x.split(",") for x in lines[1:]]
    t = np.array([r[0].strip().replace(" ", "T") for r in rows], dtype="datetime64[s]")
    a, b = (
        np.array([float(r[names.index(c)]) for r in rows]) for c in ("p3_flux_ic", "p4_flux_ic")
    )
    return t.astype(np.int64).astype(float), *(np.where(x > 0, x, np.nan) for x in (a, b))


def goes_at(t: Array) -> tuple[Array, Array]:
    """GOES's fluxes above 10 and 30 MeV [pfu] at each time, mean of 30 min."""
    months = sorted({(d.year, d.month) for x in np.unique(t // 86400)
                     for d in [dt.datetime.fromtimestamp(x * 86400, dt.UTC)]})  # fmt: skip
    at = np.concatenate([goes(m)[0] for m in months])
    out = []
    for k in (1, 2):
        x = np.concatenate([goes(m)[k] for m in months])
        i = np.searchsorted(at, t, side="right") - 1
        near = np.stack([x[np.clip(i + q, 0, len(x) - 1)] for q in range(-3, 4)])
        ok = np.isfinite(near)
        mean = np.where(ok, near, 0).sum(0) / np.maximum(ok.sum(0), 1)
        out.append(
            np.where(ok.any(0) & (np.abs(at[np.clip(i, 0, None)] - t) <= 1800), mean, np.nan)
        )
    return out[0], out[1]


def exponent(above10: Array, above30: Array) -> Array:
    return np.clip(np.log(above10 / above30) / np.log(3.0), 0.0, 6.0)


# -- place ------------------------------------------------------------------------------------
class Zone:
    """Field, belt map and wider zone at each sample's own height, for one date."""

    def __init__(self, t0: float) -> None:
        self.field = rb.Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
        self.foot = rb.weakest_at_foot(self.field)
        self.belt = rb.BeltMap.load(mk.OUT)
        self.grids = [rb.BeltAtHeight.build(self.field, float(h)) for h in HEIGHTS]

    def at(self, d: dict[str, Array]) -> dict[str, Array]:
        a, b = np.radians(d["lat"]), np.radians(d["lon"])
        pos = np.column_stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)])
        lat, lon, h = rb.geodetic(pos * d["r_km"][:, None])
        box = ((lat > rb.BOX_LAT[0]) & (lat < rb.BOX_LAT[1])
               & (lon > rb.BOX_LON[0]) & (lon < rb.BOX_LON[1]))  # fmt: skip
        every = np.array([rb.coordinates_in_box(g, lat, lon) for g in self.grids])
        step = HEIGHTS[1] - HEIGHTS[0]
        i = np.clip(((h - HEIGHTS[0]) // step).astype(int), 0, len(HEIGHTS) - 2)
        w, n = (h - HEIGHTS[i]) / step, np.arange(len(h))
        field, shell = ((1 - w) * every[i, k, n] + w * every[i + 1, k, n] for k in (0, 1))
        return {"box": box, "b": field, "ell": shell, "height": h, "geodetic_lat": lat,
                "told": np.where(box, self.belt.at(field, shell), 0.0),
                "zone": rb.trapped(field, shell, self.foot),
                "weakest": np.interp(shell, *self.foot)}  # fmt: skip


def whole(t: Array) -> Array:
    """Samples whose track within the guard has no gap: only there are open and closed known."""
    out = np.zeros(len(t), dtype=bool)
    if len(t) > 2 * GUARD:
        out[GUARD:-GUARD] = t[2 * GUARD :] - t[: -2 * GUARD] < (2 * GUARD + 4) * STEP_S
    return out


# -- time in danger ---------------------------------------------------------------------------
def weighed(cell: Array, use: Array, seen: Array, hot: Array) -> tuple[float, float, float]:
    """(danger [s], time [s], time in cells without a measurement [s]) of the samples ``use``: in
    each cell the share of danger among the samples seen stands for all the time spent there."""
    n = np.bincount(cell[use])
    m = np.bincount(cell[use & seen], minlength=len(n))
    h = np.bincount(cell[use & seen & hot], minlength=len(n))
    share = np.divide(h, m, out=np.zeros(len(n)), where=m > 0)
    return (float((share * n).sum()) * STEP_S, float(n.sum()) * STEP_S,
            float(n[m == 0].sum()) * STEP_S)  # fmt: skip


def row(part: str, group: str, reading: str, limit: float, arm: str, cell: Array, use: Array,
        seen: Array, hot: Array, work: Array, flagged: Array) -> dict[str, Any]:  # fmt: skip
    """Danger in all time and in open time. Doubtful is what PET flags, and what has no value within
    two samples of danger."""
    inside = weighed(cell, use & ~work, seen, hot)
    out = weighed(cell, use & work, seen, hot)
    doubtful = flagged | (~seen & rb.widened(seen & hot, 2))
    raw = use & seen & hot
    return {
        "part": part, "group": group, "reading": reading, "limit_pfu": limit, "zone": arm,
        "danger_s": inside[0] + out[0], "open_s": out[0], "open_time_s": out[1],
        "open_unseen_s": out[2], "raw_danger_s": float(raw.sum()) * STEP_S,
        "raw_open_s": float((raw & work).sum()) * STEP_S,
        "doubtful_open_s": float((use & work & doubtful).sum()) * STEP_S,
    }  # fmt: skip


def place(d: dict[str, Array], z: dict[str, Array], lam: Array) -> dict[str, Array]:
    """Cells of B and A."""
    b = ((z["geodetic_lat"] + 90) // 10 * 18 + (d["lon"] + 180) // 20).astype(int)
    return {"B": b, "A": (lam // 3).astype(int)}


def score(job: tuple[str, str, list[dt.date]], pet: Path, orbit: Path,
          leave_out: tuple[tuple[float, float], ...] = ()) -> list[dict[str, Any]]:  # fmt: skip
    """All rows of one group: the days of one storm, or quiet days. ``leave_out``: levels at GOES
    at which PET failed the validation; that time counts for nothing in the marks. The rows with
    ``time`` "all" keep it and are only reported."""
    group, kind, days = job
    d = join([read(pet, orbit, x) for x in days])
    z = Zone(float(d["t"][0])).at(d)
    lam, sound = ia.dipole_lat(d), whole(d["t"])
    est, sure = readings(d["j"]), np.ones(len(lam), dtype=bool)
    free = np.ones(len(lam), dtype=bool)
    if kind == "storm":
        above10, above30 = goes_at(d["t"])
        est["G"] = est["N"] * 1.9 ** exponent(above10, above30)
        for a, b in leave_out:
            sure &= ~((above10 >= a) & (above10 < b))
        s = ia.series(next(x for x in ia.storms() if x["name"] == group))
        told = polar.cutoffs(polar.lookup(s.sym_h_nt, s, d["t"], s.latency_ns / 1e9))
        free = ia.cleared(lam, told, STEP_S)
    cells = place(d, z, lam)
    across = (d["pitch"] >= ACROSS_DEG[0]) & (d["pitch"] <= ACROSS_DEG[1]) & ~d["turned"]
    rim = z["box"] & (z["ell"] <= rb.ZONE_OUTER_L) & ~z["zone"] & (z["b"] <= 1.1 * z["weakest"])
    out = []
    for time, part in product(("marks", "all"), ("B", "A") if kind == "storm" else ("B",)):
        use = (
            sound
            & (sure if time == "marks" else True)
            & (z["box"] if part == "B" else ~ia.in_box(d))
        )
        for r in (*READINGS[part], *((TWICE,) if part == "B" else ())):
            value = np.isfinite(est[r]) & (across if part == "B" else True)
            seen = value & (d["flag"] == 0)
            for lim in LIMITS[part]:
                hot = np.nan_to_num(est[r]) >= lim
                arms = {"none": np.zeros(len(lam), dtype=bool)}
                if part == "B":
                    arms = {"map": z["told"] >= lim, "zone": (z["told"] >= lim) | z["zone"]}
                for arm, shut in arms.items():
                    work = free & ~rb.widened(shut, GUARD)
                    x = row(part, group, r, lim, arm, cells[part], use, seen, hot, work,
                            d["flag"] > 0)  # fmt: skip
                    edge = (rim if part == "B" else lam >= 48) & use & work
                    x["edge_time_s"] = float(edge.sum()) * STEP_S
                    x["edge_seen_s"] = float((edge & seen).sum()) * STEP_S
                    out.append({"time": time, **x})
    return out


# -- validation -------------------------------------------------------------------------------
def caps(job: tuple[str, str, list[dt.date]], pet: Path, orbit: Path) -> list[dict[str, Any]]:
    """Each pass over a polar cap with 10 pfu or more at GOES: PET's means beside GOES's."""
    group, _, days = job
    d = join([read(pet, orbit, x) for x in days])
    lam, est = ia.dipole_lat(d), readings(d["j"])
    above10, above30 = goes_at(d["t"])
    est["G"] = est["N"] * 1.9 ** exponent(above10, above30)
    est["N30"] = SCALE * (d["j"][:, 5:] @ WIDTHS[5:] + 7.4 * d["j"][:, 4])
    ok = (
        (lam >= CAP_DEG) & (d["flag"] == 0) & np.isfinite(est["N"]) & np.isfinite(above10 * above30)
    )
    i = np.flatnonzero(ok)
    out = []
    for q in np.split(i, np.flatnonzero(np.diff(d["t"][i]) > 300) + 1):
        if len(q) < 20 or (level := float(above10[q].mean())) < LEVELS[0][0]:
            continue
        other = {
            "S": level,
            "G": level,
            "N30": float(above30[q].mean()),
            "N": float((above10[q] / 1.9 ** exponent(above10[q], above30[q])).mean()),
        }
        out.append({"group": group, "start_unix": int(d["t"][q[0]]), "samples": len(q),
                    "goes_pfu": round(level, 2)}
                   | {f"{k}_ratio": round(float(est[k][q].mean()) / v, 4)
                      for k, v in other.items()})  # fmt: skip
    return out


def alarms(job: tuple[str, str, list[dt.date]], pet: Path, orbit: Path) -> dict[str, Any]:
    """Quiet days, below 50 deg and outside the box of the belt: samples that read as danger."""
    group, _, days = job
    d = join([read(pet, orbit, x) for x in days])
    lam, est = ia.dipole_lat(d), readings(d["j"])
    out = (lam < 50) & ~((d["lat"] > rb.BOX_LAT[0]) & (d["lat"] < rb.BOX_LAT[1])
                         & (d["lon"] > rb.BOX_LON[0]) & (d["lon"] < rb.BOX_LON[1]))  # fmt: skip
    use = out & np.isfinite(est["N"]) & (d["flag"] == 0)
    return {"group": group, "samples": int(use.sum())} | {
        f"{k}_{lim:g}": int((est[k][use] >= lim).sum()) for k in ("N", "S") for lim in LIMITS["B"]
    }


def weigh_validation(rows: list[dict[str, Any]], quiet: list[dict[str, Any]],
                     storms: list[dict[str, Any]]) -> dict[str, Any]:  # fmt: skip
    """V1 and V2 from ``rows``, the passes in other events; V3 from quiet days; from ``storms``, the
    passes in the test storms, only which of them can be used."""
    level = np.array([float(r["goes_pfu"]) for r in rows])
    x = {k: np.array([float(r[f"{k}_ratio"]) for r in rows]) for k in ("S", "G", "N", "N30")}

    def fits(v: Array) -> bool:
        return bool(len(v)) and RATIO[0] <= float(np.median(v)) <= RATIO[1]

    v1: dict[str, Any] = {}
    for a, b in LEVELS:
        m = (level >= a) & (level < b)
        for k in ("S", "G"):
            v = x[k][m]
            in2 = float(((v >= 0.5) & (v <= 2)).mean()) if len(v) else 0.0
            v1[f"{k} {a:g}"] = {
                "passes": len(v),
                "median": float(np.median(v)) if len(v) else None,
                "within_2": in2,
                "met": len(v) >= LEVEL_MIN and fits(v) and in2 >= WITHIN_2,
            }
    v2 = {k: {"median": float(np.median(x[k])), "met": fits(x[k])} for k in ("N", "N30")}
    n = sum(int(q["samples"]) for q in quiet)
    v3 = {k: sum(int(q[f"{k}_10"]) for q in quiet) / max(n, 1) for k in ("N", "S")}
    used = {}
    for g in sorted({r["group"] for r in storms}):
        own = [float(r["S_ratio"]) for r in storms if r["group"] == g]
        used[g] = {"passes": len(own), "median": float(np.median(own)),
                   "used": len(own) >= CAPS_MIN and 0.5 <= float(np.median(own)) <= 2}  # fmt: skip
    lost = [
        [a, min(b, 1e99)] for a, b in LEVELS if not all(v1[f"{k} {a:g}"]["met"] for k in ("S", "G"))
    ]
    false = {"samples": n, "share": v3, "met": max(v3.values()) <= FALSE_ALARMS}
    return {"V1": v1, "levels_left_out": lost, "V2": v2, "V3": false, "storms": used}


# -- marks ------------------------------------------------------------------------------------
def verdict(own: list[dict[str, Any]], share: float, worst: float) -> dict[str, Any]:
    """Of one reading and limit: ``own`` are the rows of all groups."""

    def add(k: str) -> float:
        return sum(float(r[k]) for r in own)

    danger, left = add("danger_s"), add("open_s")
    each = {r["group"]: float(r["open_s"]) / float(r["danger_s"]) for r in own
            if float(r["danger_s"]) >= STORM_H * 3600}  # fmt: skip
    top = max(each, key=lambda k: each[k], default="")
    seen = add("edge_seen_s") / add("edge_time_s") if add("edge_time_s") else 0.0
    got = {"danger_h": danger / 3600, "open_s": left, "share": left / danger if danger else None,
           "worst_share": each.get(top), "worst_group": top, "judged_groups": len(each),
           "edge_seen": seen, "doubtful_open_s": add("doubtful_open_s"),
           "open_unseen_h": add("open_unseen_s") / 3600}  # fmt: skip
    enough = danger >= LEAST_DANGER_H * 3600 and seen >= LEAST_SEEN
    if left > share * danger or each.get(top, 0.0) > worst:
        said = "failed" if enough else "not decidable"
    else:
        said = "met" if enough and left + got["doubtful_open_s"] <= share * danger \
            else "not decidable"  # fmt: skip
    return got | {"verdict": said}


def worst_of(said: list[str]) -> str:
    return next((x for x in ("failed", "not decidable") if x in said), "met")


def judge(rows: list[dict[str, Any]], before: dict[str, Any]) -> dict[str, Any]:
    """The marks of DL-248 from the table and the result of the validation, ``before``."""
    used = {g for g, v in before["storms"].items() if v["used"]}
    rows = [r for r in rows if r["time"] == "marks"]
    res: dict[str, Any] = {}
    for part, arm in (("B", "zone"), ("A", "none")):
        for r in (*READINGS[part], *((TWICE,) if part == "B" else ())):
            for lim in LIMITS[part]:
                own = [
                    x
                    for x in rows
                    if (x["part"], x["reading"], float(x["limit_pfu"])) == (part, r, lim)
                    and (x["group"] in used or x["group"].startswith("quiet"))
                ]
                last = [x for x in own if x["zone"] == arm]
                j = verdict(last, SHARE, WORST)
                if part == "A":
                    j["strict"] = verdict(last, *STRICT)["verdict"]
                else:
                    with_map = sum(float(x["open_s"]) for x in own if x["zone"] == "map")
                    j["map_open_s"] = with_map
                    j["tenth"] = (
                        "not decidable"
                        if with_map < DECIDES_S
                        else "met"
                        if j["open_s"] <= TENTH * with_map
                        else "failed"
                    )
                res[f"{part} {r} {lim:g}"] = j
    marks = {"B1": ("B", "verdict"), "B2": ("B", "tenth"), "A": ("A", "verdict"),
             "A strict": ("A", "strict")}  # fmt: skip
    said = {}
    for m, (p, k) in marks.items():
        said[m] = worst_of([v[k] for n, v in res.items() if n[0] == p and f" {TWICE} " not in n])
        # what a failed validation mark costs (DL-248)
        doubled = [v[k] for n, v in res.items() if n[0] == p and f" {TWICE} " in n]
        off_scale = not all(v["met"] for v in before["V2"].values())
        low_level_lost = any(a == LEVELS[0][0] for a, _ in before["levels_left_out"])
        if said[m] == "met" and ((p == "B" and off_scale and worst_of(doubled) != "met")
                                 or (p == "B" and not before["V3"]["met"])
                                 or (p == "A" and low_level_lost)):  # fmt: skip
            said[m] = "not decidable"
    res["marks"] = said
    return res


# -- runs -------------------------------------------------------------------------------------
def groups() -> list[tuple[str, str, list[dt.date]]]:
    """Each storm's days, and the quiet days by year."""
    got: dict[tuple[str, str], list[dt.date]] = defaultdict(list)
    for name, kind, day in ia.plan():
        key = (name, kind) if kind == "storm" else (f"quiet {day.year}", kind)
        if day not in got[key]:
            got[key].append(day)
    return [(n, k, sorted(v)) for (n, k), v in sorted(got.items())]


def save(out: Path, name: str, result: Any) -> None:
    def git(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()  # fmt: skip

    meta = {"experiment": "The per-pass rule and the closed zone at 450 - 680 km (DL-248)",
            "git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
            "result": result}  # fmt: skip
    (out / f"{name}_meta.json").write_text(json.dumps(meta, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    for k in ("--pet", "--orbit", "--out"):
        ap.add_argument(k, type=Path)
    for k in ("--fetch", "--dev", "--validate", "--test"):
        ap.add_argument(k, action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.fetch:
        fetch(a.pet)
        fetch_places(a.orbit)
        return
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = groups()
    if a.dev:
        jobs = [(f"quiet {y}", "quiet", [d for d in dev_days() if d.year == y])
                for y in (2000, 2002, 2003)]  # fmt: skip
    with ProcessPoolExecutor(a.workers) as ex:
        if a.dev or a.validate:
            storms = [j for j in jobs if j[1] == "storm"]
            look = partial(caps, pet=a.pet, orbit=a.orbit)
            seen = [r for x in ex.map(look, jobs if a.dev else events()) for r in x]
            of_test = [r for x in ex.map(look, storms) for r in x]
            quiet = list(ex.map(partial(alarms, pet=a.pet, orbit=a.orbit),
                                [j for j in jobs if j[1] == "quiet"]))  # fmt: skip
            name = "low_height_dev" if a.dev else "low_height_validation"
            ia.write(a.out / f"{name}.csv", seen + of_test)
            res = weigh_validation(seen, quiet, of_test) | {"quiet": quiet}
            save(a.out, name, res)
            print(json.dumps({k: res[k] for k in ("V1", "V2", "V3", "storms")}, indent=1))
        if a.dev or a.test:
            if a.test:
                before = json.loads((a.out / "low_height_validation_meta.json").read_text())
                res = before["result"]
            out = tuple((lo, hi) for lo, hi in res["levels_left_out"]) if a.test else ()
            do = partial(score, pet=a.pet, orbit=a.orbit, leave_out=out)
            rows = [r for x in ex.map(do, jobs) for r in x]
            if a.dev:
                print(json.dumps({k: v for k, v in judge(rows, res).items() if k[0] in "Bm"},
                                 indent=1))  # fmt: skip
                return
            ia.write(a.out / "low_height_check.csv", rows)
            res = judge(rows, res)
            save(a.out, "low_height_check", res)
            print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
