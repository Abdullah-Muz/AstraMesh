"""Does the per-pass rule leave as little open when danger is measured at 10 MeV? (DL-240)

The payload limits are for protons above 10 MeV. The checks against polar satellites (DL-181,
DL-210, DL-212, DL-229) counted those above 16 MeV, so "10 pfu measured" meant more than 10 pfu.
Here the danger is put to 10 MeV and today's rule (margin 5 deg, guard 120 s) is scored again.

*Two estimates of the local flux above 10 MeV,* with opposite weaknesses:

 T  *interpolated:* a power law between the telescope that looks away from the Earth (channel P6,
    > 6.9 MeV, 0.01 cm2 sr) and the omnidirectional channel P6 (> 16 MeV). It is local, but the
    telescope also counts electrons above about 0.8 MeV, of which the outer belt is full.
 B  *upper value:* the omnidirectional channel times J(>10) / J(>16) over the polar caps, taken from
    both telescopes in the cap pass before and the one after, whichever is larger. Below the edge
    slow protons are missing first, so the true ratio there is not larger. The telescopes are read
    only where there are few electrons.

*Counts that look like electrons,* fixed on quiet days:

 T  the telescope that looks sideways, where trapped particles are, counts at least 1/s and more
    than three times the one that looks up, where they are lost to the air; or P6 is counted without
    P7 (below a tenth) and the telescope does not confirm it.
 B  P6 without P7, unless both telescopes confirm soft protons.
 Both: more than five times the largest flux at GOES within an hour. Storm protons are not.

*What the telescopes count besides* is taken off: cosmic rays, at the level of the quiet samples
over the caps in the same track, and fast protons through the walls, 0.02 of the net count of P7.
The flux above 16 MeV is always the least that T and B can say.

Each result is given with these samples left out and with every count taken for a proton.

*Validation* (``--validate``), before any storm is scored; the marks were set before it was run:

 V1  58 published storm spectra (DS-19), whole and cut off at 10 to 40 MeV, through the response of
     the detectors (DS-18). At each cutoff T lies within a factor 1.5 of the true flux for at least
     90 % of the spectra, and B is at least 0.8 of it for at least 95 %.
 V2  the same for hourly spectra of GOES-18 in the 14 storms of 2023 - 2026, at 10 pfu or more.
 V3  over the caps in four weak events (January, March and August 2022, February 2023), which lie
     outside every storm studied, against the flux above 10 MeV of GOES-16. A satellite whose median
     ratio lies outside 1/1.5 to 1.5 is left out. If fewer than 80 % of the passes of the others lie
     within a factor of 2, no storm is scored.
 V4  there the electron rule of T drops at most 5 % of the samples.

 *The first form failed V1, V2 and V3* (commit 4a87de0): over the caps on four days of October 2021
 and April 2022 it said about twice GOES-16 for all six satellites. It took off 0.30/s for cosmic
 rays, where 0.45 to 0.54 are counted, and nothing for the walls. Those days served to repair it, so
 V3 moved to the four events above, chosen by GOES alone. They are still run (``V3_old_days``), but
 are no test. V1 and V2 do not depend on the repair and still fail: T is up to 45 % low where the
 field lets in protons from just 10 MeV, and too high beyond 40 MeV. B is never too low there. So T
 alone can never show that little is left open; both estimates must. *On the four events V3 and V4
 were met.* But B is no strict upper value: in 20 % of those passes it is below 0.8 of GOES-16.

*Quality in the storms:* a satellite is left out of a storm if its median ratio T / GOES over the
caps, at GOES >= 10 pfu, lies outside 1/2 to 2, or if there are fewer than five such passes.

*Marks* (``--test``), for each of the three sets of storms (44 large, 58 small, 14 recent), at 10,
20, 50, 100 and 200 pfu (small: 10, 20 and 40), where at least 1 h of danger is measured:

 A  at most 1 % of the danger lies where the rule works, and at most 5 % on any storm with 1 h.
 S  at most 0.05 %, and at most 1 % on any such storm.

A mark is met by a set if both estimates meet it. *Not decidable:* electrons on quiet days that pass
the rule would, over the time cleared in the storms, make up more than the mark by themselves. This
is worked out from the quiet days and the time cleared, never from what was found open.

    uv run python scripts/experiments/ten_mev_check.py --fetch
    uv run python scripts/experiments/ten_mev_check.py --out <dir> --validate
    uv run python scripts/experiments/ten_mev_check.py --out <dir> --test --workers 4
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import polar_later_storms as later
import real_field_map as rf
import recent_storms as rs
import shield_dose as sd
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.datasets import goes
from astramesh.evaluation.manifest import git_state

TEL_MEV, OMNI_MEV, LIMIT_MEV = 6.9, 16.0, 10.0
TEL_CM2SR = 0.01
WEIGHT = math.log(LIMIT_MEV / TEL_MEV) / math.log(OMNI_MEV / TEL_MEV)  # of the omnidirectional one
QUIET_PFU = 1.0
FLOOR_PFU, CAP_FLOOR_PFU = 0.1, 0.5  # noise of the > 16 MeV flux: one sample, one cap pass
TEL_QUIET_CPS, MIN_QUIET = 0.47, 50  # over the caps: the quiet days of DL-190
WALLS = 0.02  # of P7: 0.03 to 0.04 in October 2021 (hard spectrum), 0.01 in April 2022
SIDE_CPS, SIDE_RATIO, HARD = 1.0, 3.0, 0.1
GOES_TIMES, GOES_WITHIN_S, GOES_FLOOR = 5.0, 3600.0, 0.2
CAP_DEG, PASS_S, MIN_PASS = 72.0, 600.0, 6
NEXT_CAP_S = 7200.0
CUTOFFS_MEV = (0.0, 10.0, 13.0, 16.0, 25.0, 40.0)
T_FACTOR, T_SHARE, B_LEAST, B_SHARE = 1.5, 0.90, 0.8, 0.95
CHECK_PFU, NEAR_FACTOR, NEAR_SHARE, DROP = 5.0, 2.0, 0.80, 0.05
QUALITY, MIN_CAPS = 2.0, 5
SETS = {"large": rs.LIMITS, "small": (10.0, 20.0, 40.0), "recent": rs.LIMITS}
ESTIMATES = ("T", "B")
GRID = np.geomspace(5.0, 1000.0, 2401)  # MeV
GOES16 = ps.ROOT / "data" / "raw" / "DS-15" / "goes16"
CHECK2S = ps.ROOT / "data" / "raw" / "DS-15" / "2s_check"
CONFIG = ps.ROOT / "configs" / "data" / "recent_storms"
GOES16_PINS, CHECK_PINS = CONFIG / "goes16_files.csv", CONFIG / "polar_files_10_mev.csv"
OLD_DAYS = rs.CHECK_DAYS
EVENTS = (("20220119", "20220120", "20220121"), ("20220327", "20220328", "20220329"),
          ("20220826", "20220827", "20220828"), ("20230224", "20230225", "20230226"))  # fmt: skip
GOES16_URL = ("https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes16/"
              "l2/data/sgps-l2-avg5m/")  # fmt: skip
PLAIN_READ = polar.read  # ``one`` puts ``read_text`` in its place
Array = np.ndarray
Rows = list[dict[str, Any]]


# -- reading ------------------------------------------------------------------------------------
def read_text(path: Path) -> dict[str, Array]:
    """``polar.read`` with the telescopes that look up (``up``) and sideways (``side``)."""
    d = PLAIN_READ(path)
    if len(d["t"]) == 0:
        return {**d, "up": np.zeros(0), "side": np.zeros(0)}
    with path.open() as f:
        names = f.readline().split()
        a = np.loadtxt(f, ndmin=2, usecols=[names.index(k) for k in ("mep0p6", "mep90p6")])
    return {**d, "up": a[:, 0], "side": a[:, 1]}


def read_2s(path: Path, own: bool = True) -> dict[str, Array]:
    """The same from a 2-s file, without what belongs to the other MetOp (``rs.read_own``)."""
    names = {**{k: f"mep_omni_cps_{k}" for k in ("p6", "p7", "p8")},
             "up": "mep_pro_tel0_cps_p6", "side": "mep_pro_tel90_cps_p6"}  # fmt: skip
    with h5py.File(path) as f:
        c = {
            k: np.asarray(f[k][:], dtype=float)
            for k in ("time", "minor_frame", "lat", "lon", "mep_IFC_on", "mep_omni_biase_V")
        }
        cps = {k: np.asarray(f[v][:], dtype=float) for k, v in names.items()}
    d = later.to_16s(c["time"] / 1e3, c["minor_frame"], c["lat"], c["lon"], c["mep_IFC_on"], cps)
    if not own:
        return d
    keep = ~rs.foreign(d["t"], c["time"] / 1e3, c["mep_omni_biase_V"], path.name.split("_")[1])
    return {k: v[keep] for k, v in d.items()}


# -- the flux above 10 MeV ----------------------------------------------------------------------
def between(tel: Array, omni: Array) -> Array:
    """The flux above 10 MeV on a power law through those above 6.9 and 16 MeV."""
    omni = np.maximum(omni, 1e-9)
    tel = np.maximum(tel, omni)
    return np.asarray(np.exp((1 - WEIGHT) * np.log(tel) + WEIGHT * np.log(omni)))


def net(d: dict[str, Array], lam: Array, quiet: Array) -> dict[str, Array]:
    """Count rates less cosmic rays, which grow towards the poles, and what comes through the walls.
    Only the level over the caps is measured in the track: farther out there are electrons."""
    out = {k: np.maximum(d[k] - polar.background(lam), 0.0) for k in ("p6", "p7")}
    shape = np.interp(lam, [30.0, 55.0, CAP_DEG], [0.26, 0.64, 1.0])
    at = quiet & (lam >= CAP_DEG)
    for k in ("up", "side"):
        level = float(d[k][at].mean()) if at.sum() >= MIN_QUIET else TEL_QUIET_CPS
        out[k] = np.maximum(d[k] - level * shape - WALLS * out["p7"], 0.0)
    return out


def passes(t: Array, cap: Array) -> list[Array]:
    """Samples of each stretch of 10 min over a cap with at least ``MIN_PASS`` of them."""
    i = np.flatnonzero(cap)
    if len(i) == 0:
        return []
    k = np.floor(t[i] / PASS_S)
    parts = np.split(i, np.flatnonzero(np.diff(k)) + 1)
    return [p for p in parts if len(p) >= MIN_PASS]


def softness(t: Array, n: dict[str, Array], cap: Array) -> Array:
    """J(>10) / J(>16) for each sample: the larger of the cap passes before and after it. Without
    one within ``NEXT_CAP_S`` the largest of the whole track."""
    own = passes(t, cap)
    if not own:
        return np.full(len(t), np.nan)
    at = np.array([t[p].mean() for p in own])
    omni = np.array([max(float(n["p6"][p].mean()) / polar.RESPONSE_CM2SR, CAP_FLOOR_PFU)
                     for p in own])  # fmt: skip
    tel = np.array([float((n["up"][p] + n["side"][p]).mean()) / 2 / TEL_CM2SR for p in own])
    ratio = between(tel, omni) / omni
    j = np.searchsorted(at, t)
    before, after = np.maximum(j - 1, 0), np.minimum(j, len(at) - 1)
    near = [np.where(np.abs(t - at[x]) <= NEXT_CAP_S, ratio[x], 0.0) for x in (before, after)]
    best = np.maximum(*near)
    return np.where(best > 0, best, ratio.max())


def estimates(
    d: dict[str, Array], lam: Array, usable: Array, goes_max: Array, quiet: Array
) -> dict[str, tuple[Array, Array]]:
    """{estimate: (flux above 10 MeV [pfu], counts that look like electrons)}."""
    n = net(d, lam, quiet)
    omni, up = n["p6"] / polar.RESPONSE_CM2SR, n["up"] / TEL_CM2SR
    trapped = (n["side"] >= SIDE_CPS) & (n["side"] > SIDE_RATIO * n["up"])
    no_p7 = (n["p6"] > 1.0) & (n["p7"] < HARD * n["p6"])
    confirmed = ~trapped & (up >= omni)
    t = between(up, np.maximum(omni, FLOOR_PFU))
    b = omni * softness(d["t"], n, usable & (lam >= CAP_DEG))
    most = GOES_TIMES * np.maximum(np.nan_to_num(goes_max, nan=np.inf), GOES_FLOOR)
    return {"T": (t, trapped | (no_p7 & (up < omni)) | (t > most)),
            "B": (b, (no_p7 & ~confirmed) | (b > most))}  # fmt: skip


def largest_near(ser: Any, t: Array) -> Array:
    """The largest flux at GOES within an hour of each time; NaN without any reading."""
    step = ser.step_ns / 1e9
    x = np.array([np.nan if v is None else float(v) for v in ser.truth_pfu], dtype=float)
    k = int(GOES_WITHIN_S // step)
    wide = np.concatenate([np.full(k, -np.inf), np.where(np.isfinite(x), x, -np.inf),
                           np.full(k, -np.inf)])  # fmt: skip
    top = np.lib.stride_tricks.sliding_window_view(wide, 2 * k + 1).max(axis=1)
    i = np.floor((t - ser.start_ns / 1e9) / step).astype(int)
    out = np.where((i >= 0) & (i < len(top)), top[np.clip(i, 0, len(top) - 1)], np.nan)
    return np.where(np.isfinite(out), out, np.nan)


# -- storms -------------------------------------------------------------------------------------
def recent_files(storm: str) -> dict[str, list[str]]:
    """Pinned files by satellite, checked, without the one that failed its check in DL-229."""
    return {k: v for k, v in rs.files(storm).items() if k != sd.LEFT_OUT}


def files_of(kind: str) -> dict[str, dict[str, list[str]]]:
    """{storm: {satellite: files}} of the storms up to 2014."""
    if kind == "small":
        every = wz.test_files()
    else:
        every = {**rf.files_of("choose"), **rf.files_of("large")}
    out: dict[str, dict[str, list[str]]] = {}
    for storm, names in every.items():
        for n in names:
            out.setdefault(storm, {}).setdefault(n.split("_")[1], []).append(n)
    return out


def facts_of(kind: str, storm: str) -> dict[str, Any]:
    if kind == "recent":
        return dict(rs.storms()[storm])
    if kind == "small":
        return dict(ps.storms(ps.SMALL)[storm])
    return dict(next(s for s in polar.test_storms() if s["name"] == storm))


def quality(ratio: list[float]) -> dict[str, Any]:
    mid = float(np.median(ratio)) if ratio else math.nan
    good = len(ratio) >= MIN_CAPS and 1 / QUALITY <= mid <= QUALITY
    return {"cap_passes": len(ratio), "cap_ratio": round(mid, 3), "used": bool(good)}


def one(job: tuple[str, str]) -> Rows:
    """Danger measured above 10 MeV and left open, by satellite, estimate and limit."""
    from astramesh.forecast.replay import StormSeries

    kind, storm = job
    facts = facts_of(kind, storm)
    sats = recent_files(storm) if kind == "recent" else files_of(kind)[storm]
    if kind != "recent":
        wz.intact([n for v in sats.values() for n in v],
                  wz.PINS if kind == "small" else polar.PINS)  # fmt: skip
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    build, kept, flux = rf.FieldLatitude.build, [], polar.flux
    seen: list[tuple[dict[str, Array], Array]] = []

    def once(*args: Any) -> Any:  # the grid depends on the date alone and takes half a minute
        if not kept:
            kept.append(build(*args))
        return kept[0]

    def keep(d: dict[str, Array], lam: Array) -> tuple[Array, Array]:
        seen.append((d, lam))
        out: tuple[Array, Array] = flux(d, lam)
        return out

    rows: Rows = []
    with (
        mock.patch.object(polar, "read", read_2s if kind == "recent" else read_text),
        mock.patch.object(polar, "RAW", rs.DATA if kind == "recent" else polar.RAW),
        mock.patch.object(rf.FieldLatitude, "build", once),
        mock.patch.object(polar, "flux", keep),
    ):
        for sat, names in sats.items():
            seen.clear()
            tr = rf.tracks(facts, names)
            if not tr:
                continue
            (x,), ((d, lam),) = tr, seen
            use = x["use"] & (d["up"] >= 0) & (d["side"] >= 0)
            most = largest_near(ser, d["t"])
            est = estimates(d, lam, use, most, use & (x["goes"] < QUIET_PFU))
            own = passes(d["t"], use & (lam >= CAP_DEG) & (x["goes"] >= rf.STORM_PFU))
            q = quality([float(est["T"][0][p].mean() / x["goes"][p].mean()) for p in own])
            free = rf.works(x | {"use": use}, rf.TODAY)
            for e, (pfu, electrons) in est.items():
                part = [x | {"use": use, "pfu": pfu, "electrons": electrons}]
                for r in rf.left_open(part, {"today": rf.TODAY}, SETS[kind]):
                    could = free & (GOES_TIMES * np.maximum(np.nan_to_num(most), GOES_FLOOR)
                                    >= r["limit_pfu"])  # fmt: skip
                    rows.append({"set": kind, "storm": storm, "satellite": sat, "estimate": e, **q,
                                 **r, "exposed_to_electrons_s": wz.seconds(could)})  # fmt: skip
    return rows


# -- quiet days ---------------------------------------------------------------------------------
def quiet_days() -> dict[str, dict[str, float]]:
    """Share of the cleared time on the 54 quiet days of the belt map (DL-190) in which counts pass
    for 10 pfu and more: every count, and what the electron rule leaves. SYM-H is taken as 0, which
    opens the most. GOES is not used, so its part of the rule is not either."""
    total, got = 0.0, {(e, q, k): 0.0 for e in ESTIMATES for q in (*rs.LIMITS, 40.0)
                       for k in ("all", "left")}  # fmt: skip
    for p in wz.pins(mk.PINS):
        d = read_text(polar.RAW / p["file"].rsplit("/", 1)[1])
        if len(d["t"]) == 0:
            continue
        lam = polar.invariant_lat(d, float(d["t"][0]))
        use = polar.usable(d) & (d["up"] >= 0) & (d["side"] >= 0)
        believed = np.full(len(lam), polar.cutoffs(np.zeros(1))[0])
        free = use & polar.cleared(d["t"], lam, believed, polar.MARGIN_DEG)
        total += float(free.sum())
        for e, (pfu, electrons) in estimates(d, lam, use, np.full(len(lam), np.nan), use).items():
            for q in {k[1] for k in got}:
                got[e, q, "all"] += float((free & (pfu >= q)).sum())
                got[e, q, "left"] += float((free & (pfu >= q) & ~electrons).sum())
    return {e: {f"{q:g}_{k}": got[e, q, k] / total for (x, q, k) in sorted(got) if x == e}
            for e in ESTIMATES}  # fmt: skip


# -- validation ---------------------------------------------------------------------------------
def response() -> Array:
    """Omnidirectional P6 on ``GRID`` [cm2 sr], as in ``shield_dose``."""
    with mock.patch.object(sd, "ENERGY", GRID):
        return sd.response("p6")


def folded(spectra: Array, cut_mev: float, resp: Array) -> dict[str, Array]:
    """What T and B would say of differential spectra (n, GRID), cut off below ``cut_mev``, against
    the true flux above 10 MeV. B takes its ratio from the whole spectrum, as over the caps."""

    def total(y: Array) -> Array:
        return np.asarray(np.trapezoid(y * GRID, np.log(GRID), axis=-1))

    def seen(s: Array) -> tuple[Array, Array]:
        return total(s * (GRID >= TEL_MEV)), total(s * resp) / polar.RESPONSE_CM2SR

    here = spectra * (cut_mev <= GRID)
    true = total(here * (GRID >= LIMIT_MEV))
    tel, omni = seen(here)
    tel0, omni0 = seen(spectra)
    return {"T": between(tel, omni) / true, "B": omni * between(tel0, omni0) / omni0 / true}


def judge_spectra(spectra: Array) -> dict[str, Any]:
    out: dict[str, Any] = {}
    resp = response()
    for cut in CUTOFFS_MEV:
        r = folded(spectra, cut, resp)
        t = float(((r["T"] >= 1 / T_FACTOR) & (r["T"] <= T_FACTOR)).mean())
        b = float((r["B"] >= B_LEAST).mean())
        out[f"{cut:g}"] = {
            **{f"{e}_p5_50_95": [round(float(v), 3) for v in np.percentile(r[e], [5, 50, 95])]
               for e in ESTIMATES},
            "T_within": round(t, 4), "B_high_enough": round(b, 4),
            "met": t >= T_SHARE and b >= B_SHARE,
        }  # fmt: skip
    return {"n": len(spectra), "cutoffs_mev": out, "met": all(x["met"] for x in out.values())}


def published() -> Array:
    out = []
    for p in sd.table(sd.SPECTRA):
        out.append(np.maximum(-np.gradient(sd.event_fluence(GRID, p), GRID), 0.0))
    return np.array(out)


def line(lo: Array, hi: Array, j: Array) -> Array:
    """A spectrum on ``GRID`` through band fluxes, straight between the bands' middles on a log
    scale and carried on beyond the last."""
    ok = j > 0
    x, y = np.log(np.sqrt(lo * hi)[ok]), np.log(j[ok])
    e = np.log(GRID)
    s = np.interp(e, x, y)
    s = np.where(e > x[-1], y[-1] + (e - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2]), s)
    return np.asarray(np.exp(s))


def goes_spectra() -> Array:
    """Hourly GOES-18 spectra of the 14 storms at 10 pfu or more, sensor by sensor."""
    out = []
    for storm in rs.storms():
        first = dt.datetime.strptime(storm, "%Y%m%d").date()
        for k in range(8):
            g = sd.goes_day(first + dt.timedelta(days=k))
            if g is None:
                continue
            level = goes._flux(g).flux_by_unit
            for i in range(0, len(g.t_ns), 12):
                for u in range(2):
                    j = g.diff[i, u] * 1e3
                    if level[i, u] >= rf.STORM_PFU and (np.isfinite(j) & (j > 0)).sum() >= 10:
                        out.append(line(g.e_lo[u] / 1e3, g.e_hi[u] / 1e3, np.nan_to_num(j)))
    return np.array(out)


def goes16(path: Path) -> tuple[Array, Array]:
    """(time [s], flux above 10 MeV [pfu]) of a file, integrated as DL-068 does."""
    if "_v3-" in path.name:
        s = goes.read_file(path)
        return s.t_ns / 1e9, np.fmax(*s.flux_by_unit.T)
    with h5py.File(path) as h:
        sec = goes._var(h, "L2_SciData_TimeStamp")
        raw = [
            goes._var(h, k)
            for k in (
                "AvgDiffProtonFlux",
                "DiffValidL1bSamplesInAvg",
                "L1bRecordsInAvg",
                "AvgIntProtonFlux",
                "DiffProtonLowerEnergy",
                "DiffProtonUpperEnergy",
            )
        ]
    s = goes._flux(goes._Raw(goes.TIME_EPOCH_NS + np.round(sec).astype(np.int64) * 10**9, *raw))
    return s.t_ns / 1e9, np.fmax(*s.flux_by_unit.T)


def new_files(folder: Path) -> dict[str, list[Path]]:
    """Pinned files of the four events, by satellite."""
    out: dict[str, list[Path]] = {}
    for p in wz.pins(CHECK_PINS):
        path = folder / p["file"].rsplit("/", 1)[1]
        if rs.sha256(path) != p["sha256"]:
            raise SystemExit(f"{path.name} differs from its pin")
        out.setdefault(path.name.split("_")[1], []).append(path)
    return out


def check_days(folder: Path, sats: dict[str, list[Path]], groups: Any) -> Rows:
    """Cap passes of every satellite on groups of days, against GOES-16."""
    rows: Rows = []
    level = {}
    for p in wz.pins(GOES16_PINS):
        name = p["file"].rsplit("/", 1)[1]
        if rs.sha256(folder / name) != p["sha256"]:
            raise SystemExit(f"{name} differs from its pin")
        level[name.split("_d")[1][:8]] = goes16(folder / name)
    for sat, paths in sats.items():
        for days in groups:
            parts = [read_2s(p) for p in sorted(paths) if p.name.split("_")[2] in days]
            if not parts or not sum(len(p["t"]) for p in parts):
                continue
            d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
            day = days[0]
            at, pfu = (np.concatenate([level[x][k] for x in days]) for k in (0, 1))
            lam = polar.invariant_lat(d, float(d["t"][0]))
            i = np.clip(np.searchsorted(at, d["t"], "right") - 1, 0, len(at) - 1)
            now = np.where(np.abs(d["t"] - at[i]) < 300, pfu[i], np.nan)
            use = polar.usable(d) & (d["up"] >= 0) & (d["side"] >= 0)
            est = estimates(d, lam, use, np.full(len(lam), np.nan), use & (now < QUIET_PFU))
            for q in passes(d["t"], use & (lam >= CAP_DEG) & (now >= CHECK_PFU)):
                g = float(now[q].mean())
                rows.append({"satellite": sat, "day": day, "t_unix": round(float(d["t"][q].mean())),
                             "samples": len(q), "goes_pfu": round(g, 3),
                             "T_ratio": round(float(est["T"][0][q].mean()) / g, 4),
                             "B_ratio": round(float(est["B"][0][q].mean()) / g, 4),
                             "T_dropped": int(est["T"][1][q].sum())})  # fmt: skip
    return rows


def judge_days(rows: Rows) -> dict[str, Any]:
    each = {}
    for s in sorted({r["satellite"] for r in rows}):
        x = [float(r["T_ratio"]) for r in rows if r["satellite"] == s]
        each[s] = {"passes": len(x), "median": round(float(np.median(x)), 3)}
    good = [s for s, v in each.items() if 1 / T_FACTOR <= v["median"] <= T_FACTOR]
    mine = [r for r in rows if r["satellite"] in good]
    x = np.array([float(r["T_ratio"]) for r in mine])
    near = float(((x >= 1 / NEAR_FACTOR) & (x <= NEAR_FACTOR)).mean()) if len(x) else 0.0
    n = sum(int(r["samples"]) for r in mine)
    drop = sum(int(r["T_dropped"]) for r in mine) / n if n else 1.0
    return {"satellites": each, "used": good, "passes": len(x),
            "within_factor_2": round(near, 4), "V3": bool(good) and near >= NEAR_SHARE,
            "T_dropped_share": round(drop, 5), "V4": drop <= DROP}  # fmt: skip


def same_reading() -> dict[str, float]:
    """Largest share of samples whose telescope counts differ between the text and the 2-s form."""
    worst = dict.fromkeys(("up", "side"), 0.0)
    for p in wz.pins(later.PINS):
        name = p["file"].rsplit("/", 1)[1]
        text, raw = polar.RAW / name.replace("_raw.nc", ".txt"), rs.DATA / name
        if p["storm"] != "validation" or not text.exists() or not raw.exists():
            continue
        a, b = read_text(text), read_2s(raw, own=False)
        i = np.clip(np.searchsorted(b["t"], a["t"] - 1.0), 0, len(b["t"]) - 1)
        hit = np.abs(b["t"][i] - a["t"]) < 1.0
        for k in worst:
            off = np.abs(a[k][hit] - b[k][i[hit]]) >= later.CPS_TOLERANCE
            worst[k] = max(worst[k], float(off.mean()))
    return worst


# -- reading the test ---------------------------------------------------------------------------
def judge(rows: Rows, quiet: dict[str, dict[str, float]]) -> dict[str, Any]:
    """The marks, by set. ``quiet``: from ``quiet_days``."""
    res: dict[str, Any] = {}
    for kind, limits in SETS.items():
        own = [r for r in rows if r["set"] == kind and str(r["used"]) == "True"]
        if not own:
            continue
        res[kind] = {
            "left_out": sorted(
                {
                    f"{r['storm']} {r['satellite']}"
                    for r in rows
                    if r["set"] == kind and str(r["used"]) != "True"
                }
            )
        }
        verdict: dict[str, dict[str, set[str]]] = {"A": {}, "S": {}}
        for e in ESTIMATES:
            for q in limits:
                mine = [r for r in own if r["estimate"] == e and float(r["limit_pfu"]) == q]
                if not mine:
                    continue
                s = rf.share(rs.merged(mine))
                every = [r | {"danger_s": r["danger_all_s"], "open_s": r["open_all_s"]}
                         for r in mine]  # fmt: skip
                s["every_count"] = {k: v for k, v in rf.share(rs.merged(every)).items()
                                    if k in ("danger_h", "open_s", "share", "worst_storm",
                                             "worst_share")}  # fmt: skip
                alone = quiet[e][f"{q:g}_left"] * sum(float(r["exposed_to_electrons_s"])
                                                      for r in mine)  # fmt: skip
                s["electrons_expected_s"] = round(alone, 1)
                danger = 3600 * s["danger_h"]
                for mark, standard in (("A", rs.LOOSE), ("S", rs.STRICT)):
                    if danger < 3600 * polar.MIN_STORM_H:
                        continue
                    said = "met" if rs.within(s, standard) else "failed"
                    if said == "failed" and alone > standard[0] * danger:
                        said = "not decidable"
                    s[mark] = said
                    verdict[mark].setdefault(said, set()).add(f"{e} {q:g}")
                res[kind][f"{e} {q:g}"] = s
        for mark, found in verdict.items():
            worst = next((k for k in ("failed", "not decidable", "met") if k in found), None)
            res[kind][mark] = {"verdict": worst, **{k: sorted(v) for k, v in found.items()}}
    return res


# -- files and output ---------------------------------------------------------------------------
def fetch(folder: Path, polar_folder: Path) -> None:
    days = [*OLD_DAYS, *(d for g in EVENTS for d in g)]
    sgps = [f"{d[:4]}/{d[4:6]}/sci_sgps-l2-avg5m_g16_d{d}_v{3 if d > '202208' else 2}-0-0.nc"
            for d in days]  # fmt: skip
    sem = [f"{d[:4]}/{s}/poes_{s[0]}{s[-2:]}_{d}_raw.nc"
           for g in EVENTS for d in g for s in rs.SATELLITES]  # fmt: skip
    for pins, url, where, names in ((GOES16_PINS, GOES16_URL, folder, sgps),
                                    (CHECK_PINS, later.URL, polar_folder, sem)):  # fmt: skip
        where.mkdir(parents=True, exist_ok=True)
        rows = []
        for file in [p["file"] for p in wz.pins(pins)] if pins.exists() else names:
            path = where / file.rsplit("/", 1)[1]
            if not path.exists():
                try:
                    with urllib.request.urlopen(url + file, timeout=120) as r:
                        path.write_bytes(r.read())
                except urllib.error.HTTPError as e:
                    if e.code != 404 or pins.exists():
                        raise
                    continue
            rows.append({"file": file, "bytes": path.stat().st_size, "sha256": rs.sha256(path)})
        if not pins.exists():
            rf.write(pins, rows)
        elif [str(r["sha256"]) for r in rows] != [p["sha256"] for p in wz.pins(pins)]:
            raise SystemExit("a file differs from its pin")


def save(out: Path, name: str, rows: Rows, res: dict[str, Any]) -> None:
    git = git_state(ps.ROOT)
    rf.write(out / f"{name}.csv", rows)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "result": res}
    (out / f"{name}_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--goes", type=Path, default=GOES16, help="folder of the GOES-16 files")
    ap.add_argument("--polar", type=Path, default=CHECK2S, help="folder of the new 2-s files")
    ap.add_argument("--workers", type=int, default=4)
    what = ap.add_mutually_exclusive_group(required=True)
    for k in ("fetch", "validate", "test"):
        what.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        fetch(args.goes, args.polar)
        return 0
    if args.out is None:
        ap.error("--out is needed")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.validate:
        rows = check_days(args.goes, new_files(args.polar), EVENTS)
        old = {s: [rs.DATA / n for n in v] for s, v in rs.files("check").items()}
        seen = check_days(args.goes, old, [(d,) for d in OLD_DAYS])
        res = {"V1": judge_spectra(published()), "V2": judge_spectra(goes_spectra()),
               "V3_V4": judge_days(rows),
               "V3_old_days": judge_days(seen), "same_reading": same_reading(),
               "quiet_days": quiet_days()}  # fmt: skip
        save(args.out, "ten_mev_validation", rows, res)
        return 0
    valid = json.loads((args.out / "ten_mev_validation_meta.json").read_text())["result"]
    if not valid["V3_V4"]["V3"]:
        raise SystemExit("V3 failed: no storm is scored at 10 MeV")
    jobs = [(k, s) for k in SETS for s in sorted(rs.storms() if k == "recent" else files_of(k))]
    rows = []
    for job, r, _ in run_jobs(one, jobs, args.out, args.workers,
                              provenance(ps.ROOT, Path(__file__))):  # fmt: skip
        rows += r
        print(*job, flush=True)
    left = [s for s, v in valid["V3_V4"]["satellites"].items()
            if s not in valid["V3_V4"]["used"]]  # fmt: skip
    for r in rows:
        r["used"] = r["used"] and not (r["set"] == "recent" and r["satellite"] in left)
    rows.sort(key=lambda r: (*map(str, list(r.values())[:4]), r["limit_pfu"]))
    save(args.out, "ten_mev_check", rows, judge(rows, valid["quiet_days"]))
    return 0


def recorded(path: Path) -> Rows:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    sys.exit(main())
