"""Does the per-pass rule hold on the storms of 2023 - 2026, against polar satellites? (DL-228)

The rule of per-pass protection was checked against the proton detectors of polar satellites on
storms up to 2014 (DL-181, DL-210) and one of 2017 (DL-186). Here it meets the 14 storms of
100 pfu or more that the project has prepared since: July 2023 to January 2026, with May 2024
(SYM-H -497 nT). Their flux and SYM-H were used before, for planners and forecasts. No polar
satellite file of them was opened before the marks were set.

*The old storms become building data.* All 102 with satellite files (44 large, 58 small) have been
used, so one more rule may be chosen on them (``--choose``) and tested once on the new ones: of the
maps, margins and guards of DL-224, the one that clears the most satellite time while it leaves, at
each of the five limits, no larger share of the danger open than today's rule does on the same
storms, and at most 1 % on any storm with 1 h of danger.

*The detectors* (``--check``). The files are the 2-s ones of ``polar_later_storms``, whose reader
was validated on satellites that also have text files. MetOp-01 and MetOp-03 have none, and they are
the only ones left from June 2025 on. So all satellites are compared first, in two weaker events
outside the 14 windows: on each day the mean count rate over the polar caps must lie within a
factor 0.75 to 1/0.75 of the median satellite, in each of P6, P7 and P8. One that fails on any day
is left out of the test.

*What is counted:* as in ``real_field_map``, with the South Atlantic beyond L = 3 during storms.

Marks, set before any satellite file of the 14 storms was opened:

 A  Today's rule is safe by the standard of DL-180: at each limit (10, 20, 50, 100, 200 pfu) at most
    1 % of the measured danger lies where it works, and at most 5 % on any storm with 1 h of it.
 S  Today's rule also meets the stricter standard of DL-224: 0.05 %, and 1 % on any such storm.
 D  In strong disturbance (SYM-H of -150 nT or less at that moment) at most 1 % of the danger
    measured then lies where today's rule works, at each limit with 1 h of it.
 N  The rule chosen on the old storms meets the standard of S, and clears more time than today's.

*After the result* (``--own``). The test failed A and S on counts that the archive filed under the
wrong satellite: for up to 1 h 43 min the file of one MetOp holds the counts of the other, with its
own place. The bias voltage of the omnidirectional detectors tells the two apart (``BIAS_V``).
``--own`` repeats the test without the samples within ``NEAR_S`` of a reading of the other's
voltage. It looks at no count. It was added with the result known and replaces no mark.

    uv run python scripts/experiments/recent_storms.py --fetch                       # 0.6 GB
    uv run python scripts/experiments/recent_storms.py --out <dir> --check
    (and --choose, --test, --own)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from typing import Any
from unittest import mock

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import polar_cutoff_check as polar
import polar_later_storms as later
import real_field_map as rf
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.evaluation.manifest import git_state

CONFIGS = ps.ROOT / "configs" / "data"
PINS = CONFIGS / "recent_storms" / "polar_files.csv"
DATA = polar.RAW / "2s"
TRIALS = 20
SATELLITES = ("metop01", "metop02", "metop03", "noaa15", "noaa18", "noaa19")
#: storms prepared before there was a selection file: window start, series
EARLIER = {
    "20230716": "fold_jul18_2023_series.json", "20230727": "fold_jul29_2023_series.json",
    "20240127": "fold_jan29_2024_series.json", "20240208": "tuning_feb2024_series.json",
    "20240321": "fold_mar23_2024_series.json", "20240508": "s11_storm_series.json",
}  # fmt: skip
CHECK_DAYS = ("20211029", "20211030", "20220402", "20220403")  # peaks below 40 pfu
CAP_DEG, FACTOR, MIN_CAP_SAMPLES = 72.0, 0.75, 100
LIMITS = rf.CHOICE_PFU
OLD = ("choose", "large", "small")
STRONG_NT = -150.0
LOOSE, STRICT = (0.01, 0.05), (rf.SHARE_ALL, rf.SHARE_STORM)  # share of all, of one storm
#: chosen by ``--choose``. None: on the old storms no rule clears more time than today's without
#: leaving more danger open, so there is no new rule to test and mark N has no candidate.
NEXT: rf.Rule | None = None
BIAS_V = {"m01": 645.21, "m03": 649.23}  # of the omnidirectional detectors
NEAR_S = 64.0  # two frames of the instrument
Array = np.ndarray
Rows = list[dict[str, Any]]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def storms() -> dict[str, dict[str, Any]]:
    """The 14 storms: name, first day, series and its hash."""
    out = {}
    for name, file in EARLIER.items():
        path = CONFIGS / file
        out[name] = {"series_file": str(path.relative_to(ps.ROOT)), "series_sha256": sha256(path)}
    for f in ("heldout_selection.json", "reserved_selection.json"):
        for s in json.loads((CONFIGS / f).read_text())["test_storms"]:
            out[s["name"]] = {k: s[k] for k in ("series_file", "series_sha256")}
    return dict(sorted(out.items()))


# -- files ------------------------------------------------------------------------------------
def wanted() -> list[tuple[str, str]]:
    """(group, file) of every satellite and day that may exist."""
    days = [("check", dt.datetime.strptime(d, "%Y%m%d").date()) for d in CHECK_DAYS]
    for s in storms():
        first = dt.datetime.strptime(s, "%Y%m%d").date()
        days += [(s, first + dt.timedelta(days=k)) for k in range(8)]
    return [(g, f"{d:%Y}/{sat}/poes_{sat[0]}{sat[-2:]}_{d:%Y%m%d}_raw.nc")
            for (g, d), sat in product(days, SATELLITES)]  # fmt: skip


def fetch() -> None:
    DATA.mkdir(parents=True, exist_ok=True)

    def one(job: tuple[str, str]) -> dict[str, Any] | None:
        path = DATA / job[1].rsplit("/", 1)[1]
        for trial in range(TRIALS):  # the archive is often busy (503)
            if path.exists():
                break
            try:
                with urllib.request.urlopen(later.URL + job[1], timeout=120) as r:
                    data = r.read()
                part = path.with_suffix(".part")
                part.write_bytes(data)
                part.replace(path)
            except OSError as e:
                if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                    return None
                if trial == TRIALS - 1:
                    raise
                time.sleep(min(10 * (trial + 1), 60))
        return {"storm": job[0], "file": job[1], "bytes": path.stat().st_size,
                "sha256": sha256(path)}  # fmt: skip

    jobs = wanted()
    with ThreadPoolExecutor(3) as ex:
        rows = [r for r in ex.map(one, jobs) if r is not None]
    PINS.parent.mkdir(parents=True, exist_ok=True)
    rf.write(PINS, rows)
    print(len(jobs), "wanted;", len(rows), "found;", sum(r["bytes"] for r in rows) / 1e6, "MB")


def files(group: str) -> dict[str, list[str]]:
    """Pinned files of a storm or of the check, by satellite."""
    out: dict[str, list[str]] = {}
    for p in wz.pins(PINS):
        if p["storm"] == group:
            name = p["file"].rsplit("/", 1)[1]
            if sha256(DATA / name) != p["sha256"]:
                raise SystemExit(f"{name} differs from its pin")
            out.setdefault(name.split("_")[1], []).append(name)
    return out


def foreign(t: Array, read_t: Array, volts: Array, satellite: str) -> Array:
    """Samples near a voltage reading that is closer to the other MetOp's than to its own."""
    if satellite not in BIAS_V:
        return np.zeros(len(t), dtype=bool)
    own = BIAS_V[satellite]
    other = next(v for s, v in BIAS_V.items() if s != satellite)
    at = np.sort(read_t[(volts > 0) & (np.abs(volts - other) < np.abs(volts - own))])
    near = np.searchsorted(at, t + NEAR_S, "right") - np.searchsorted(at, t - NEAR_S, "left")
    return np.asarray(near > 0)


def read_own(path: Path) -> dict[str, Array]:
    """``polar_later_storms.read_raw`` without what belongs to the other MetOp."""
    d = later.read_raw(path)
    with h5py.File(path) as f:
        read_t, volts = (np.asarray(f[k][:], dtype=float) for k in ("time", "mep_omni_biase_V"))
    keep = ~foreign(d["t"], read_t / 1e3, volts, path.name.split("_")[1])
    return {k: v[keep] for k, v in d.items()}


def swapped() -> Rows:
    """Time dropped by ``read_own``, by file."""
    out = []
    for p in wz.pins(PINS):
        name = p["file"].rsplit("/", 1)[1]
        if name.split("_")[1] not in BIAS_V:
            continue
        d, own = later.read_raw(DATA / name)["t"], read_own(DATA / name)["t"]
        gone = np.setdiff1d(d, own)
        if len(gone):
            first, last = (
                f"{dt.datetime.fromtimestamp(x, dt.UTC):%H:%M:%S}" for x in gone[[0, -1]]
            )
            out.append({"group": p["storm"], "file": name, "first_utc": first, "last_utc": last,
                        "seconds": len(gone) * polar.SAMPLE_S})  # fmt: skip
    return out


# -- the detectors ----------------------------------------------------------------------------
def cap_rates(name: str) -> dict[str, float] | None:
    """Mean count rates over the polar caps on one day; None if there are too few samples."""
    d = later.read_raw(DATA / name)
    ok = polar.usable(d) & (polar.invariant_lat(d, float(d["t"][0])) >= CAP_DEG)
    if ok.sum() < MIN_CAP_SAMPLES:
        return None
    return {c: float(d[c][ok].mean()) for c in ("p6", "p7", "p8")}


def compare(rates: dict[str, dict[str, dict[str, float]]]) -> dict[str, Any]:
    """{day: {satellite: rates}} to the satellites that agree with the median one every day."""
    ratio: dict[str, dict[str, dict[str, float]]] = {}
    for day, sats in rates.items():
        mid = {c: float(np.median([r[c] for r in sats.values()])) for c in ("p6", "p7", "p8")}
        for s, r in sats.items():
            ratio.setdefault(s, {})[day] = {c: round(r[c] / mid[c], 3) for c in mid}
    each = {s: [x for r in days.values() for x in r.values()] for s, days in ratio.items()}
    good = [s for s, own in each.items() if all(FACTOR <= x <= 1 / FACTOR for x in own)]
    return {"ratio_to_median": ratio, "used": sorted(good),
            "left_out": sorted(set(ratio) - set(good))}  # fmt: skip


def check() -> dict[str, Any]:
    rates: dict[str, dict[str, dict[str, float]]] = {d: {} for d in CHECK_DAYS}
    for sat, names in files("check").items():
        for n in names:
            if (r := cap_rates(n)) is not None:
                rates[n.split("_")[2]][sat] = {k: round(v, 3) for k, v in r.items()}
    return {"mean_rate_over_caps": rates, **compare(rates)}


# -- storms -----------------------------------------------------------------------------------
def grid() -> dict[str, rf.Rule]:
    rules = product(rf.MAPS, rf.MARGINS, rf.GUARDS_S)
    return {f"{m}|{x:g}|{g}": (m, x, g) for m, x, g in rules}


def old_storm(kind: str, storm: str) -> Rows:
    names = rf.files_of(kind)[storm]
    wz.intact(names, wz.PINS if kind == "small" else polar.PINS)
    facts = ps.storms(ps.SMALL) if kind == "small" else {s["name"]: s for s in polar.test_storms()}
    tr = rf.tracks(facts[storm], names)
    return [{"set": kind, "storm": storm, **r} for r in rf.left_open(tr, grid(), LIMITS)]


def new_storm(storm: str, read: Any = later.read_raw) -> dict[str, Rows]:
    """By satellite: danger measured and left open, always and in strong disturbance."""
    from astramesh.forecast.replay import StormSeries

    facts = storms()[storm]
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    rules = {"today": rf.TODAY} | ({} if NEXT is None else {"next": NEXT})
    out: dict[str, Rows] = {"rows": [], "crossings": []}
    build, kept = rf.FieldLatitude.build, []

    def once(*args: Any) -> Any:  # the grid depends on the date alone and takes half a minute
        if not kept:
            kept.append(build(*args))
        return kept[0]

    with (
        mock.patch.object(polar, "read", read),
        mock.patch.object(polar, "RAW", DATA),
        mock.patch.object(rf.FieldLatitude, "build", once),
    ):
        for sat, names in files(storm).items():
            tr = rf.tracks(facts, names)
            for when in ("all", "strong"):
                part = tr
                if when == "strong":
                    part = [x | {"use": x["use"] & strong(ser, x["t"])} for x in tr]
                out["rows"] += [{"storm": storm, "satellite": sat, "when": when, **r}
                                for r in rf.left_open(part, rules, LIMITS)]  # fmt: skip
            out["crossings"] += polar.study(storm, ser, [DATA / n for n in names])[1]
    return out


def strong(ser: Any, t: Array) -> Array:
    return np.asarray(polar.lookup(ser.sym_h_nt, ser, t, 0.0) <= STRONG_NT)


def one(job: tuple[str, str]) -> dict[str, Rows]:
    kind, storm = job
    if kind in ("new", "own"):
        return new_storm(storm, read_own if kind == "own" else later.read_raw)
    return {"rows": old_storm(kind, storm)}


# -- reading ----------------------------------------------------------------------------------
def merged(rows: Rows) -> Rows:
    """One row per storm, summed over its satellites."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        own = out.setdefault(r["storm"], {"storm": r["storm"]})
        for k, v in r.items():
            if k.endswith("_s"):
                own[k] = own.get(k, 0.0) + float(v)
    return list(out.values())


def within(s: dict[str, Any], standard: tuple[float, float]) -> bool:
    return bool(s["share"] <= standard[0] and s["worst_share"] <= standard[1])


def choose(rows: Rows) -> dict[str, Any]:
    at: dict[tuple[str, float], Rows] = {}
    for r in rows:
        at.setdefault((r["rule"], float(r["limit_pfu"])), []).append(r)
    found = {n: [rf.share(merged(at[n, q])) for q in LIMITS] for n in grid()}
    today = f"{rf.TODAY[0]}|{rf.TODAY[1]:g}|{rf.TODAY[2]}"
    good = [n for n, s in found.items()
            if all(x["share"] <= y["share"] and x["worst_share"] <= rf.SHARE_STORM
                   for x, y in zip(s, found[today], strict=True))]  # fmt: skip
    best = sorted(good, key=lambda n: -found[n][0]["cleared"])[:4]
    return {n: {"cleared": found[n][0]["cleared"], "open_s": [s["open_s"] for s in found[n]],
                "worst_share": [round(s["worst_share"], 5) for s in found[n]]}
            for n in dict.fromkeys([*best, today])}  # fmt: skip


def read_test(rows: Rows, cross: Rows, used: list[str]) -> dict[str, Any]:
    mine = [r for r in rows if r["satellite"] in used]

    def table(when: str, rule: str, of: Rows = mine) -> dict[str, dict[str, Any]]:
        out = {}
        for q in LIMITS:
            own = [r for r in of if (r["when"], r["rule"]) == (when, rule)
                   and float(r["limit_pfu"]) == q]  # fmt: skip
            out[f"{q:g}"] = rf.share(merged(own))
        return out

    rules = sorted({r["rule"] for r in rows}, reverse=True)
    res: dict[str, Any] = {r: table("all", r) for r in rules}
    res["strong_disturbance"] = {r: table("strong", r) for r in rules}
    today, bad = res["today"].values(), res["strong_disturbance"]["today"].values()
    marks: dict[str, bool | None] = {
        "A": all(within(s, LOOSE) for s in today), "S": all(within(s, STRICT) for s in today),
        "D": all(s["share"] <= LOOSE[0] for s in bad if s["danger_h"] >= polar.MIN_STORM_H),
        "N": None,
    }  # fmt: skip
    if "next" in res:
        more = res["next"]["10"]["cleared"] > res["today"]["10"]["cleared"]
        marks["N"] = more and all(within(s, STRICT) for s in res["next"].values())
    res["edge_minus_model_deg"] = edge([c for c in cross if c["satellite"] in used])
    return {"satellites": used, **res, "marks": marks}


def edge(cross: Rows) -> dict[str, Any]:
    """As in ``polar_cutoff_check``; reported, no mark."""
    x, sym = (np.array([float(c[k]) for c in cross]) for k in ("edge_minus_model_deg", "sym_h_nt"))
    out = {}
    for name, own in (("all", np.ones(len(x), dtype=bool)), ("strong", sym <= STRONG_NT)):
        q = np.percentile(x[own], [5, 50, 95]) if own.any() else np.full(3, np.nan)
        out[name] = {"n": int(own.sum()), "p5_50_95": [round(float(v), 2) for v in q]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=8)
    what = ap.add_mutually_exclusive_group(required=True)
    for k in ("fetch", "check", "choose", "test", "own"):
        what.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        fetch()
        return 0
    if args.out is None:
        ap.error("--out is needed")
    args.out.mkdir(parents=True, exist_ok=True)
    git, tables = git_state(ps.ROOT), {}
    if args.check:
        name, res = "recent_storms_check", check()
    else:
        jobs = ([("own" if args.own else "new", s) for s in storms()] if args.test or args.own else
                [(k, s) for k in OLD for s in sorted(rf.files_of(k))])  # fmt: skip
        got: dict[str, Rows] = {"rows": [], "crossings": []}
        for job, r, _ in run_jobs(one, jobs, args.out, args.workers,
                                  provenance(ps.ROOT, Path(__file__))):  # fmt: skip
            for k, v in r.items():
                got[k] += v
            print(*job, flush=True)
        for v in got.values():
            v.sort(key=lambda r: tuple(str(x) for x in list(r.values())[:5]))
        if args.choose:
            name, res = "recent_storms_choice", choose(got["rows"])
            tables[name] = [r for r in got["rows"] if r["rule"] in res]
        else:
            name = "recent_storms_own" if args.own else "recent_storms"
            res = read_test(got["rows"], got["crossings"], check()["used"])
            tables = {name: got["rows"], f"{name}_crossings": got["crossings"]}
            if args.own:
                tables["recent_storms_swapped"] = swapped()
    for k, v in tables.items():
        rf.write(args.out / f"{k}.csv", v)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "next": NEXT, "result": res}
    (args.out / f"{name}_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
