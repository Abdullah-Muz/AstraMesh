"""Live trial of the per-pass rule: predictions saved before a storm, scored after (DL-234).

    uv run python scripts/live/live_trial.py --log <dir>  # one run of the log
    uv run python scripts/live/live_trial.py --log <dir> --storms  # storms logged so far
    uv run python scripts/live/live_trial.py --log <dir> --score <out>  # after a storm
    uv run python scripts/live/live_trial.py --rehearse <out> --workers 4  # on 14 known storms

``.github/workflows/live-trial.yml`` runs the first command and commits the result to the branch
``live-trial``, so GitHub's record shows when each line was known. The log only grows:

* ``protons-<month>.csv``, ``dst-<month>.csv``: what NOAA's two live feeds said, and when this log
  first saw it. ``dst`` is the storm index of NOAA's Geospace model, every 5 min. The model runs
  about 20 min ahead; a value counts only 5 min after its own time. If NOAA changes a value later,
  a new line is added and the old one stays. The measured Dst of Kyoto, which the storm watch page
  shows, is not used: its terms ask for permission before it is published.
* ``rule-<month>.csv``: the prediction of every run. Until ``valid_until`` a payload may work where
  the invariant latitude stays below ``open_below_deg`` for the guard time on both sides; after
  that, only below ``EXPIRED_DEG``, the limit of the rule without any reading. ``alarm_<q>`` says
  whether a payload that tolerates q pfu has a reason to protect itself at all.

Two versions of today's rule (margin 5 deg, guard 120 s) are scored against the proton detectors of
MetOp-01 and MetOp-03, as in DL-229:

* ``live``: the rule as a satellite with the live feed would apply it: at every moment the newest
  Dst value, in the version that this log saw first.
* ``committed``: only the lines of ``rule-*.csv``, each from ``PUSH_S`` after its run. This is the
  prediction in the strict sense. GitHub often runs late, so many lines expire before the next.

Counts within 64 s of the bias voltage of the other MetOp are left out (``recent_storms.read_own``).
That filter was written after the failure of DL-229; here it is fixed before the storms.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
import storm_watch as sw

from astramesh.agents.supervisor import PROTECTIVE, RECOVERY, Supervisor, SupervisorSettings
from astramesh.forecast.access import CutoffModel

ROOT = Path(__file__).resolve().parents[2]
S = sw.S
DST = "json/geospace/geospace_dst_7_day.json"  # NOAA's Geospace model, 1 min
DST_LATENCY, DST_EVERY_S = 300 * S, 300
MARGIN_DEG, GUARD_S = 5.0, 120
LIMITS = (10.0, 20.0, 50.0, 100.0, 200.0)
EXPIRED_DEG = CutoffModel().cutoff_deg(None) - MARGIN_DEG
PUSH_S = 300  # a line counts from this long after its run
STORM_PFU, QUIET_H, MAX_DAYS = 10.0, 24, 10
LOOSE_H, STRICT_H = 1.0, 10.0  # danger needed to read a mark: one sample is 16 s
ALARM_STEP_S = 300
DAY_END_S = 600  # a finished file reaches this close to the end of its day
PINS = ROOT / "configs/data/live_trial/polar_files.csv"
FIELDS = {
    "protons": ["time_utc", "flux_pfu", "seen_utc"],
    "dst": ["time_utc", "dst_nt", "seen_utc"],
    "rule": ["run_utc", "flux_time_utc", "flux_pfu", "dst_time_utc", "dst_nt", "open_below_deg",
             "valid_until", *(f"alarm_{q:g}" for q in LIMITS), "commit"],
}  # fmt: skip
Rows = list[dict[str, Any]]
Array = np.ndarray


# -- the log ----------------------------------------------------------------------------------
def read(log: Path, kind: str) -> Rows:
    out: Rows = []
    for p in sorted(log.glob(f"{kind}-*.csv")):
        with p.open(newline="") as f:
            out += csv.DictReader(f)
    return out


def append(log: Path, kind: str, rows: Rows) -> None:
    """Add lines to the file of their month; nothing already there is changed."""
    for r in rows:
        path = log / f"{kind}-{r[FIELDS[kind][0]][:7]}.csv"
        new = not path.exists()
        with path.open("a", newline="") as f:
            w = csv.DictWriter(f, FIELDS[kind], lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(r)


def parse_dst(records: Any) -> sw.Feed:
    """Every fifth minute of the model's Dst, to 0.1 nT. Bad values become missing."""
    rows = {}
    for r in records:
        x, t = r["dst"], sw.unix_ns(r["time_tag"])
        if t % (DST_EVERY_S * S) == 0:
            good = isinstance(x, int | float) and -2000 < x < 1000
            rows[t] = round(float(x), 1) if good else math.nan
    if not rows:
        raise ValueError("empty Dst feed")
    t_ns = np.array(sorted(rows), dtype=np.int64)
    return sw.Feed(t_ns + DST_LATENCY, np.array([rows[int(k)] for k in t_ns]), sw.MAX_AGE["dst"])


def news(old: Rows, feed: sw.Feed, name: str, latency_ns: int, now_ns: int) -> Rows:
    """Complete records that the log does not hold yet, or holds with another value."""
    known = {r["time_utc"]: r[name] for r in old}
    out = []
    for a, x in zip(feed.available_ns, feed.value, strict=True):
        tag, text = sw.iso(int(a) - latency_ns), "" if math.isnan(x) else f"{x:.6g}"
        if a <= now_ns and known.get(tag) != text and (text or tag not in known):
            out.append({"time_utc": tag, name: text, "seen_utc": sw.iso(now_ns)})
    return out


def first_seen(rows: Rows, name: str, latency_ns: int, max_age_ns: int) -> sw.Feed:
    """The feed as the rule would have used it: the first version of every record."""
    first: dict[int, float] = {}
    for r in rows:
        if r[name]:
            first.setdefault(sw.unix_ns(r["time_utc"]), float(r[name]))
    t = np.array(sorted(first), dtype=np.int64)
    return sw.Feed(t + latency_ns, np.array([first[int(k)] for k in t]), max_age_ns)


def flux_feed(rows: Rows) -> sw.Feed:
    return first_seen(rows, "flux_pfu", sw.FLUX_LATENCY, sw.MAX_AGE["flux"])


def dst_feed(rows: Rows) -> sw.Feed:
    return first_seen(rows, "dst_nt", DST_LATENCY, sw.MAX_AGE["dst"])


def alarms(flux: sw.Feed, start_ns: int, end_ns: int) -> tuple[Array, dict[float, Array]]:
    """Times and, by limit, whether the recorded supervisor holds its storm alarm. Only the flux
    counts here: no position, battery, fault or magnetic reading."""
    t = np.arange(start_ns, end_ns + 1, ALARM_STEP_S * S, dtype=np.int64)
    x = flux.at(t)
    out = {}
    for q in LIMITS:
        sup, on = Supervisor(SupervisorSettings()), np.zeros(len(t), dtype=bool)
        for i, (now, v) in enumerate(zip(t, x, strict=True)):
            risks = {"radiation": None if math.isnan(v) else float(v) / q,
                     "navcomms": 0.0, "orbital": 0.0}  # fmt: skip
            sup.update(int(now), battery_fraction=0.9, critical_flags=(), forecast_enabled=True,
                       risks=risks)  # fmt: skip
            on[i] = sup.mode in (PROTECTIVE, RECOVERY)
        out[q] = on
    return t, out


def predict(protons: Rows, dst: Rows, now_ns: int, commit: str) -> dict[str, Any]:
    """The line of one run, from what the log holds."""
    flux, index = flux_feed(protons), dst_feed(dst)
    out: dict[str, Any] = {"run_utc": sw.iso(now_ns), "commit": commit}
    for feed, name, field, latency in ((flux, "flux", "flux_pfu", sw.FLUX_LATENCY),
                                       (index, "dst", "dst_nt", DST_LATENCY)):  # fmt: skip
        x = float(feed.at(np.array([now_ns]))[0])
        i = int(np.searchsorted(feed.available_ns, now_ns, "right")) - 1
        fresh = not math.isnan(x)
        out[f"{name}_time_utc"] = sw.iso(int(feed.available_ns[i]) - latency) if fresh else ""
        out[field] = f"{x:.6g}" if fresh else ""
        if name == "dst":
            edge = CutoffModel().cutoff_deg(x if fresh else None)
            until = int(feed.available_ns[i]) + sw.MAX_AGE["dst"] if fresh else now_ns
            out |= {"open_below_deg": f"{edge - MARGIN_DEG:.3f}", "valid_until": sw.iso(until)}
    _, on = alarms(flux, now_ns - 7 * 86_400 * S, now_ns)
    return out | {f"alarm_{q:g}": int(on[q][-1]) for q in LIMITS}


def log_once(log: Path, protons: Any, dst: Any, now_ns: int, commit: str) -> dict[str, Any]:
    """One run: new records of both feeds, then the prediction."""
    flux, _ = sw.parse_protons(protons)
    index = parse_dst(dst)
    log.mkdir(parents=True, exist_ok=True)
    append(log, "protons",
           news(read(log, "protons"), flux, "flux_pfu", sw.FLUX_LATENCY, now_ns))  # fmt: skip
    append(log, "dst", news(read(log, "dst"), index, "dst_nt", DST_LATENCY, now_ns))
    line = predict(read(log, "protons"), read(log, "dst"), now_ns, commit)
    append(log, "rule", [line])
    return line


# -- the storms -------------------------------------------------------------------------------
def storms(log: Path) -> Rows:
    """Storms of 10 pfu or more that began after the first line of the log. Two are one if less
    than 24 h below 10 pfu lie between them. ``closed``: the log shows those 24 h."""
    rule = read(log, "rule")
    if not rule:
        return []
    begin = sw.unix_ns(rule[0]["run_utc"])
    feed = flux_feed(read(log, "protons"))
    t, x = feed.available_ns - sw.FLUX_LATENCY, feed.value
    gap = QUIET_H * 3600 * S
    out: Rows = []
    for a, v in zip(t[x >= STORM_PFU], x[x >= STORM_PFU], strict=True):
        if out and a - out[-1]["last_ns"] < gap:
            out[-1]["last_ns"], out[-1]["peak_pfu"] = int(a), max(out[-1]["peak_pfu"], float(v))
        else:
            out.append({"first_ns": int(a), "last_ns": int(a), "peak_pfu": float(v)})
    for s in out:
        s["storm"] = f"{sw.utc(s['first_ns']):%Y%m%d}"
        s["closed"] = bool(t[-1] - s["last_ns"] >= gap)
    return [s for s in out if s["first_ns"] >= begin]


def days(storm: dict[str, Any]) -> list[dt.date]:
    first, last = (sw.utc(storm[k]).date() for k in ("first_ns", "last_ns"))
    return [first + dt.timedelta(days=k) for k in range(min((last - first).days + 1, MAX_DAYS))]


# -- the score --------------------------------------------------------------------------------
def edge_live(dst: Rows, t_s: Array) -> Array:
    """The edge that the live version believes in at each time [deg]."""
    x = dst_feed(dst).at(np.asarray(t_s * S, dtype=np.int64))
    m = CutoffModel()
    value = {v: m.cutoff_deg(float(v)) for v in np.unique(x[np.isfinite(x)])}
    return np.array([value[v] if np.isfinite(v) else m.cutoff_deg(None) for v in x])


def edge_committed(rule: Rows, t_s: Array) -> Array:
    """The same from the committed lines alone, taken as they stand in the log."""
    run = np.array([sw.unix_ns(r["run_utc"]) / S + PUSH_S for r in rule])
    until = np.array([sw.unix_ns(r["valid_until"]) / S for r in rule])
    limit = np.array([float(r["open_below_deg"]) for r in rule])
    i = np.searchsorted(run, t_s, "right") - 1
    j = np.maximum(i, 0)
    good = (i >= 0) & (t_s <= until[j])
    return np.asarray(np.where(good, limit[j], EXPIRED_DEG) + MARGIN_DEG)


def series(protons: Rows, start_ns: int, n_days: int, path: Path) -> dict[str, str]:
    """Measured flux in the form that the scoring of DL-229 reads. It carries no SYM-H: the edges
    come from the log."""
    import hashlib

    from astramesh.forecast.replay import FORECASTS

    last = {sw.unix_ns(r["time_utc"]): float(r["flux_pfu"]) for r in protons if r["flux_pfu"]}
    flux = [last.get(start_ns + i * 300 * S) for i in range(n_days * 288)]
    none = [None] * len(flux)
    d = {"record_start_utc": sw.iso(start_ns), "step_s": 300, "latency_s": 600,
         "truth_flux_pfu": flux, "forecast_flux_pfu": dict.fromkeys(FORECASTS, none),
         "sym_h_nt": none, "ae_nt": none}  # fmt: skip
    path.write_text(json.dumps(d))
    return {
        "series_file": str(path),
        "series_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def score(name: str, start_ns: int, n_days: int, log: Path, files: dict[str, list[str]],
          runs: dict[str, Rows] | None = None) -> Rows:  # fmt: skip
    """Danger measured and left open, by satellite, version of the rule and limit."""
    import polar_cutoff_check as polar
    import real_field_map as rf
    import recent_storms as rs
    import wider_zone as wz

    protons, dst = read(log, "protons"), read(log, "dst")
    versions = {"committed": read(log, "rule")} if runs is None else runs
    at, on = alarms(flux_feed(protons), start_ns - 86_400 * S, start_ns + n_days * 86_400 * S)
    out: Rows = []
    build, kept = rf.FieldLatitude.build, []

    def once(*args: Any) -> Any:  # the grid depends on the date alone and takes half a minute
        if not kept:
            kept.append(build(*args))
        return kept[0]

    with (
        tempfile.TemporaryDirectory() as tmp,
        mock.patch.object(polar, "read", rs.read_own),
        mock.patch.object(polar, "RAW", rs.DATA),
        mock.patch.object(rf.FieldLatitude, "build", once),
    ):
        facts = series(protons, start_ns, n_days, Path(tmp) / "series.json")
        for sat, names in files.items():
            tr = rf.tracks(facts, names)
            for v in ("live", *versions):
                own = [x | {"seen": edge_live(dst, x["t"]) if v == "live"
                            else edge_committed(versions[v], x["t"])} for x in tr]  # fmt: skip
                rule: rf.Rule = ("dipole", MARGIN_DEG, GUARD_S)
                for r in rf.left_open(own, {v: rule}, LIMITS):
                    late = 0.0  # danger before the alarm: met with the power on by any rule
                    for x in own:
                        i = np.searchsorted(at, np.asarray(x["t"] * S, dtype=np.int64), "right") - 1
                        hot = x["use"] & ~x["electrons"] & (x["pfu"] >= r["limit_pfu"])
                        late += wz.seconds(hot & ~on[r["limit_pfu"]][np.maximum(i, 0)])
                    out.append({"storm": name, "satellite": sat, **r, "before_alarm_s": late})
    return out


def judge(rows: Rows) -> dict[str, Any]:
    """The marks of DL-234, and what they are read from."""
    import real_field_map as rf
    import recent_storms as rs

    res: dict[str, Any] = {}
    for v in dict.fromkeys(r["rule"] for r in rows):
        res[v] = {}
        for q in LIMITS:
            own = [r for r in rows if r["rule"] == v and float(r["limit_pfu"]) == q]
            res[v][f"{q:g}"] = rf.share(rs.merged(own)) | {
                "before_alarm_s": sum(float(r["before_alarm_s"]) for r in own)}  # fmt: skip

    def met(version: str, standard: tuple[float, float], least_h: float) -> bool | None:
        """At every limit with enough danger measured; None if there is no such limit."""
        own = [s for s in res[version].values() if s["danger_h"] >= least_h]
        return all(rs.within(s, standard) for s in own) if own else None

    marks = {"A": met("live", rs.LOOSE, LOOSE_H), "S": met("live", rs.STRICT, STRICT_H)}
    marks |= {f"C ({v})": met(v, rs.LOOSE, LOOSE_H) for v in res if v != "live"}
    return res | {"marks": marks}


# -- the rehearsal ----------------------------------------------------------------------------
CADENCE_H = {"hourly": 1, "three a day": 8}


def rehearse(storm: str) -> Rows:
    """The whole path on one storm of DL-229: its flux and its SYM-H play the feeds."""
    import recent_storms as rs

    from astramesh.forecast.replay import StormSeries

    metops = {k: v for k, v in rs.files(storm).items() if k in rs.BIAS_V}
    facts = rs.storms()[storm]
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    n, t0 = len(ser.truth_pfu), ser.start_ns
    protons = [{"time_tag": sw.iso(t0 + i * 300 * S), "satellite": 18, "energy": ">=10 MeV",
                "flux": None if math.isnan(x) else float(x)}
               for i, x in enumerate(ser.truth_pfu)]  # fmt: skip
    dst = [{"time_tag": sw.iso(t0 + i * 300 * S), "dst": None if math.isnan(x) else float(x)}
           for i, x in enumerate(ser.sym_h_nt)]  # fmt: skip
    runs: dict[str, Rows] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, every in CADENCE_H.items():
            log = Path(tmp) / name
            for h in range(2, n // 12 + 1, every):
                now = t0 + (h * 3600 + 25 * 60) * S  # 25 min past the hour
                log_once(log, protons[: h * 12 + 6], dst[: h * 12 + 6], now, "rehearsal")
            runs[name] = read(log, "rule")
        return score(storm, t0, n // 288, Path(tmp) / "hourly", metops, runs)


# -- files and output -------------------------------------------------------------------------
def ends_early(path: Path) -> bool:
    """Whether a day's file stops before its day does: the archive fills it as the day goes on."""
    import h5py

    with h5py.File(path) as f:
        last = float(f["time"][-1]) / 1e3
    return last % 86400 < 86400 - DAY_END_S


def fetch(storm: dict[str, Any], partial: bool = False) -> dict[str, list[str]]:
    """The satellite files of a storm, pinned the first time they are read.

    Nothing is pinned while a file is missing or ends early, unless ``partial`` says that the
    archive will not add to it."""
    import urllib.error
    import urllib.request

    import polar_later_storms as later
    import recent_storms as rs
    import wider_zone as wz

    pins = wz.pins(PINS) if PINS.exists() else []
    if not any(p["storm"] == storm["storm"] for p in pins):
        rs.DATA.mkdir(parents=True, exist_ok=True)
        short = []
        for d in days(storm):
            for sat in ("metop01", "metop03"):
                file = f"{d:%Y}/{sat}/poes_{sat[0]}{sat[-2:]}_{d:%Y%m%d}_raw.nc"
                path = rs.DATA / file.rsplit("/", 1)[1]
                try:
                    with urllib.request.urlopen(later.URL + file, timeout=120) as r:
                        path.write_bytes(r.read())
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        short.append(f"not in the archive: {file}")
                        continue
                    raise
                if ends_early(path):
                    short.append(f"ends early: {file}")
                size, digest = str(path.stat().st_size), rs.sha256(path)
                pins.append({"storm": storm["storm"], "file": file, "bytes": size,
                             "sha256": digest})  # fmt: skip
        for line in short:
            print(line)
        if short and not partial:
            raise SystemExit("nothing is pinned or scored: try again later, or --partial")
        PINS.parent.mkdir(parents=True, exist_ok=True)
        wz.write(PINS, pins)
    with mock.patch.object(rs, "PINS", PINS):
        return rs.files(storm["storm"])


def save(out: Path, name: str, rows: Rows) -> None:
    import wider_zone as wz

    from astramesh.evaluation.manifest import git_state

    git, res = git_state(ROOT), judge(rows)
    out.mkdir(parents=True, exist_ok=True)
    wz.write(out / f"{name}.csv", rows)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "result": res}
    (out / f"{name}_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--log", type=Path)
    ap.add_argument("--storms", action="store_true")
    ap.add_argument("--score", type=Path)
    ap.add_argument("--partial", action="store_true", help="score files that will not be completed")
    ap.add_argument("--rehearse", type=Path)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    if args.rehearse:
        import recent_storms as rs
        from resumable import provenance, run_jobs

        rows: Rows = []
        for job, r, _ in run_jobs(rehearse, list(rs.storms()), args.rehearse, args.workers,
                                  provenance(ROOT, Path(__file__))):  # fmt: skip
            rows += r
            print(job, flush=True)
        rows.sort(key=lambda r: tuple(str(x) for x in list(r.values())[:4]))
        save(args.rehearse, "live_trial_rehearsal", rows)
        return 0
    if args.log is None:
        ap.error("--log or --rehearse is needed")
    if args.storms:
        for s in storms(args.log):
            print(s["storm"], f"{s['peak_pfu']:.0f} pfu", "ended" if s["closed"] else "going on")
        return 0
    if args.score:
        rows = []
        for s in storms(args.log):
            if s["closed"]:
                own = days(s)
                start = sw.unix_ns(f"{own[0]}T00:00:00Z")
                rows += score(s["storm"], start, len(own), args.log, fetch(s, args.partial))
        if not rows:
            print("no storm to score yet")
            return 0
        save(args.score, "live_trial", rows)
        return 0
    try:
        feeds = sw.fetch(sw.PROTONS), sw.fetch(DST)
    except sw.FeedError as e:
        print(f"NOAA data not available: {e!r}", file=sys.stderr)
        return sw.NO_DATA
    # A feed that arrives but cannot be read must fail the job: a changed format would otherwise
    # stop the log without anyone noticing, and NOAA keeps 7 days.
    now = int(dt.datetime.now(dt.UTC).timestamp()) * S
    line = log_once(args.log, *feeds, now, os.environ.get("GITHUB_SHA", "local")[:12])
    print(json.dumps(line))
    if line["alarm_10"]:
        print("::warning::storm: the measured flux has reached 10 pfu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
