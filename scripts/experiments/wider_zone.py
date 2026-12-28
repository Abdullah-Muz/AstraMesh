"""A wider closed zone over the South Atlantic, drawn from the field instead of the counts (DL-211).

Near the belt the map of ``belt_study`` leaves trapped radiation open, on three storms more than
the marks allow (DL-191, DL-210). Here the zone is drawn from where particles *can* be trapped. A
particle that drifts around the Earth on a shell L stays trapped only if it turns back above the
atmosphere at every longitude. So it is never seen where the local field is stronger than the
weakest field of that shell at 100 km. The zone is

    L <= 3.0  and  B <= smallest B at 100 km on that shell, over all longitudes,

next to the map, widened by the same 120 s. B and L are those of the map (IGRF-14).

*How it was chosen.* The idea came from the three storms that failed, all on 2 <= L < 3.2. The size
was fixed on the other 41 of the 44 past storms with satellite files: of four outer shells (2.0,
2.5, 3.0, 3.2) and four margins on B (0, 5, 10, 20 %), the smallest zone that leaves nothing at or
above 10, 20 and 40 pfu where work is allowed. That is 3.0 without a margin. ``--candidates``
repeats that table; there the three failed storms are listed apart.

*Test.* The storms of 1998 - 2014 that peak from 10 to below 100 pfu (DL-207): 58 of the 62 have
satellite files. Files of days that earlier work has read are left out. No satellite file of these
storms was read before the marks were published, only downloaded.

*Two ways to use it.* ``always``: closed for every kind of protection, storm or not, like the map.
``alarm``: closed only while the conventional shutdown is off, so it holds back only what per pass
adds; outside the alarm both work as before.

*Checks before a result is read:* with the map alone the science gives the rows of
``low_limit_belt`` and, on the three failed storms, the satellites do too.

*Marks, fixed before the runs:*

 S  On the test storms at 10, 20 and 40 pfu, near the belt, with map and zone: at most 1 % of the
    measured danger lies where work is allowed, and at most 5 % on any storm with 1 h of it, every
    count taken as radiation; and at most a tenth of what the map alone leaves.
 D  With ``alarm``, per pass adds at most a tenth of the exposure over the conventional shutdown
    that it adds with the map alone, at each limit on the test storms.
 G  ``always``: the 95 % interval of the gain of per pass on the 49 large storms lies above 0,
    without a warm-up and with 15 min.
 H  ``alarm``: the same, over the baseline with the map alone.

A limit at which the map leaves (S) or adds (D) less than 600 s cannot decide the part on a tenth;
it is then reported as undecided, not as met.

*Reported without a mark:* the cost in a quiet week, whether each gain is at least 0.02, and S
without the electron counts.

*Expected:* S, G and H are met. The map alone passes the two shares on these smaller storms too, so
the tenth is the real test. D may be undecided, because alarms are short in small storms. ``always``
costs 0.06 to 0.08 of the science in a quiet week more than the map and leaves a gain near 0.10
without a warm-up and 0.04 with 15 min. ``alarm`` costs nothing in a quiet week.

    uv run python scripts/experiments/wider_zone.py --fetch                    # files and pins
    uv run python scripts/experiments/wider_zone.py --out <dir>                # both parts
    uv run python scripts/experiments/wider_zone.py --out <dir> --candidates   # how it was chosen
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from itertools import pairwise, product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_electrons as el
import belt_study as bs
import low_limit_belt as st
import lower_limits as ll
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import restart_times as rt
import shutdown_ceiling as ceiling
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BOX_LAT,
    BOX_LON,
    BeltAtHeight,
    BeltMap,
    Field,
    geodetic,
    position_km,
    track_flux,
    widened,
)

PINS = ps.ROOT / "configs" / "data" / "small_storms" / "polar_files.csv"
USED = (polar.PINS, mk.PINS)  # files that earlier work has read
FAILED = ("20031031", "20040911", "20050114")
OUTER, MARGIN = 3.0, 0.0
CAPS, MARGINS = (2.0, 2.5, 3.0, 3.2), (0.0, 0.05, 0.1, 0.2)
FOOT_KM = 100.0
TENTH, DECIDES_S = 0.1, 600.0
LIMITS, WARMUPS = st.LIMITS_PFU, (0, 15)
USES = ("map", "always", "alarm")
Array = np.ndarray


# -- the zone ---------------------------------------------------------------------------------
def weakest_at_foot(field: Field) -> tuple[Array, Array]:
    """(L, smallest field [nT] at 100 km over all longitudes), in steps of 0.1 L."""
    lat, lon = np.arange(-75, 75.1, 1.0), np.arange(-180, 180, 5.0)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    b, ell = field.b_and_l(position_km(la.ravel(), lo.ravel(), FOOT_KM))
    e = np.arange(1.0, 3.31, 0.1)
    least = [b[(ell >= x) & (ell < y)].min() for x, y in pairwise(e)]
    return (e[:-1] + e[1:]) / 2, np.array(least)


def trapped(b: Array, ell: Array, foot: tuple[Array, Array], outer: float = OUTER,
            margin: float = MARGIN) -> Array:  # fmt: skip
    return np.asarray((ell <= outer) & (b <= np.interp(ell, *foot) * (1 + margin)))


def coordinates(grid: BeltAtHeight, lat: Array, lon: Array) -> tuple[Array, Array]:
    """B and L in the box of the belt; far too large outside it."""
    box = (lat >= BOX_LAT[0]) & (lat <= BOX_LAT[1]) & (lon >= BOX_LON[0]) & (lon <= BOX_LON[1])
    b, ell = np.full(lat.shape, 9e9), np.full(lat.shape, 99.0)
    b[box], ell[box] = grid.coordinates(lat[box], lon[box])
    return b, ell


# -- the satellites ---------------------------------------------------------------------------
def tracks(storm: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    """Each satellite's samples with what the rule and the map say there."""
    from astramesh.forecast.replay import StormSeries

    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt, foot = BeltMap.load(mk.OUT), weakest_at_foot(field)
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(mk.read(polar.RAW / f))
    out = []
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        if len(d["t"]) == 0:
            continue
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        grid = BeltAtHeight.build(field, mk.HEIGHT_KM[sat])
        b, ell = coordinates(grid, d["lat"], d["lon"])
        out.append({
            "t": d["t"], "free": polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG),
            "told": grid.flux(belt, d["lat"], d["lon"]), "b": b, "ell": ell, "foot": foot,
            "box": mk.belt_samples(d), "pfu": mk.upper_flux(d),
            "electrons": el.electrons(d, lam, el.RATIOS["dl180"]),
        })  # fmt: skip
    return out


def seconds(x: Array) -> float:
    return float(x.sum()) * polar.SAMPLE_S


def closed(x: Array) -> Array:
    return widened(x, int(bs.GUARD_S // polar.SAMPLE_S) + 1)


def left_open(tr: list[dict[str, Any]], zones: dict[str, tuple[float, float] | None]
              ) -> list[dict[str, Any]]:  # fmt: skip
    """Danger measured near the belt, and its part where work is allowed, by limit and zone."""
    rows = []
    for lim, (name, z) in product(LIMITS, zones.items()):
        r = dict.fromkeys(("danger_s", "allowed_s", "danger_no_electrons_s",
                           "allowed_no_electrons_s", "open_s"), 0.0)  # fmt: skip
        for x in tr:
            shut = x["told"] >= lim
            if z is not None:
                shut = shut | trapped(x["b"], x["ell"], x["foot"], *z)
            work, hot = x["free"] & ~closed(shut), x["box"] & (x["pfu"] >= lim)
            for k, v in (("danger_s", hot), ("allowed_s", hot & work),
                         ("danger_no_electrons_s", hot & ~x["electrons"]),
                         ("allowed_no_electrons_s", hot & work & ~x["electrons"]),
                         ("open_s", x["box"] & work)):  # fmt: skip
                r[k] += seconds(v)
        rows.append({"limit_pfu": lim, "zone": name, **r})
    return rows


def met(tr: list[dict[str, Any]], sc: Any, works: Array) -> dict[float, dict[str, float]]:
    """Danger near the belt that each kind of protection works through while the simulator runs."""
    out = {lim: dict.fromkeys(("conventional_s", *(f"per_pass_{u}_s" for u in USES)), 0.0)
           for lim in LIMITS}  # fmt: skip
    for x, lim in product(tr, LIMITS):
        i = np.floor((x["t"] - sc.t[0] / 1e9) / sc.step_s).astype(np.int64)
        ran = (i >= 0) & (i < len(sc.t) - 1)
        usual = works[np.clip(i, 0, len(sc.t) - 2), st.OF_LIMIT[lim]]
        hot = x["box"] & ran & (x["pfu"] >= lim)
        known = x["told"] >= lim
        wide = closed(known | trapped(x["b"], x["ell"], x["foot"]))
        zone = closed(known)
        for k, v in (("conventional_s", usual & ~zone),
                     ("per_pass_map_s", (usual | x["free"]) & ~zone),
                     ("per_pass_always_s", (usual | x["free"]) & ~wide),
                     ("per_pass_alarm_s", np.where(usual, ~zone, x["free"] & ~wide))):  # fmt: skip
            out[lim][k] += seconds(hot & v)
    return out


# -- the science ------------------------------------------------------------------------------
def protections(sc: Any, minutes: tuple[int, ...]) -> dict[tuple[int, str], Array]:
    """When each kind of protection lets a payload work, by warm-up [min] and arm (n_t, n_sc)."""
    from astramesh.scenarios.nominal_operations import replay_risks

    n_t, n_sc = sc.lam.shape
    risks: list[list[dict[str, float | None]]] = [[] for _ in range(n_sc)]
    for j, k in product(range(n_sc), range(n_t - 1)):
        rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
        rad = None if rad is None else 0.0 if sc.ahead[k, j] < sc.seen[k] else rad * ll.MAIN
        made, age = sc.ser.issued_ns(sc.t[k]), sc.rp.forecast_max_age_s
        old = None not in (age, made) and sc.t[k] - made > age * 1e9
        risks[j].append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                        {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
    clear = sc.guard < (sc.seen - sc.pp.margin_deg)[:, None]
    on = {}
    for m, a in product(minutes, ll.ARMS):
        own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * m})
        cfg = sc.cfg.model_copy(update={"supervisor": own}) if m else sc.cfg
        x = np.ones((n_t, n_sc), dtype=bool)
        for j in range(n_sc):
            x[:-1, j] = ceiling.replay(cfg, a == "per_pass", risks[j], clear[:, j])
        on[m, a] = x
    return on


def science(storm: str) -> list[dict[str, Any]]:
    sc = ceiling.scene(storm)
    on = protections(sc, WARMUPS)
    limits = np.array([sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(sc.lam.shape[1])])
    field = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    lat, lon, height = geodetic(sc.geo.r_itrs / 1e3)
    grid = BeltAtHeight.build(field, float(height.mean()))
    wide = trapped(*coordinates(grid, lat, lon), weakest_at_foot(field))
    known = track_flux(BeltMap.load(mk.OUT), field, sc.geo.r_itrs) >= limits
    n = int(bs.GUARD_S) // sc.step_s
    tasks, slots = ceiling.fixed_slots(sc)
    prio = [x.priority for x in tasks]
    quiet = ceiling.best_utility(slots, np.ones(known.shape, dtype=bool), prio)
    alarm = ~on[0, "baseline"]
    shut = {"map": widened(known, n), "always": widened(known | wide, n)}
    shut["alarm"] = shut["map"] | (shut["always"] & alarm)
    rows = []
    for use, m in product(USES, WARMUPS):
        off = st.held(shut[use], 60 * m // sc.step_s)
        arms = {"quiet": np.ones(known.shape, dtype=bool), **{a: on[m, a] for a in ll.ARMS}}
        if use == "alarm":  # it changes per pass alone
            del arms["quiet"], arms["baseline"]
        for a, free in arms.items():
            rows.append({"storm": storm, "zone": use, "warmup_s": 60 * m, "arm": a,
                         "quiet_best": quiet,
                         "best": ceiling.best_utility(slots, free & ~off, prio),
                         "closed_h": round(float(shut[use][:-1].sum()) * sc.step_s / 3600, 3)
                         })  # fmt: skip
    return rows


# -- jobs -------------------------------------------------------------------------------------
def pins(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def test_files() -> dict[str, list[str]]:
    """By storm, without the files that earlier work has read."""
    old = {p["file"].rsplit("/", 1)[1] for q in USED for p in pins(q)}
    out: dict[str, list[str]] = {}
    for p in pins(PINS):
        if (name := p["file"].rsplit("/", 1)[1]) not in old:
            out.setdefault(p["storm"], []).append(name)
    return out


def intact(files: list[str], source: Path) -> None:
    sha = {p["file"].rsplit("/", 1)[1]: p["sha256"] for p in pins(source)}
    for f in files:
        if hashlib.sha256((polar.RAW / f).read_bytes()).hexdigest() != sha[f]:
            raise SystemExit(f"{f} differs from its pin")


def one(job: tuple[str, str]) -> list[dict[str, Any]]:
    kind, storm = job
    if kind == "science":
        return science(storm)
    if kind == "candidates":
        files = st.pinned_files()[storm]
        zones = {"map": None, **{f"{c}|{m}": (c, m) for c, m in product(CAPS, MARGINS)}}
        facts = {s["name"]: s for s in polar.test_storms()}[storm]
        return [{"storm": storm, **r} for r in left_open(tracks(facts, files), zones)]
    if kind == "failed":
        files, facts = st.pinned_files()[storm], {s["name"]: s for s in polar.test_storms()}[storm]
    else:
        files, facts = test_files()[storm], ps.storms(ps.SMALL)[storm]
        intact(files, PINS)
    tr, sc = tracks(facts, files), ceiling.scene(storm)
    both = met(tr, sc, protections(sc, (0,))[0, "baseline"])
    zones = {"map": None, "wider": (OUTER, MARGIN)}
    return [{"storm": storm, **r, **(both[r["limit_pfu"]] if r["zone"] == "wider" else {})}
            for r in left_open(tr, zones)]  # fmt: skip


def problems(kind: str, rows: list[dict[str, Any]]) -> list[str]:
    """Differences of the map alone from the recorded files of DL-210."""
    bad = []
    if kind == "science":
        known = {(r["storm"], r["warmup_s"], r["arm"]): r
                 for r in rt._table("low_limit_belt.csv") if r["belt"] == "map"}  # fmt: skip
        for r in rows:
            k = known[r["storm"], str(r["warmup_s"]), r["arm"]]
            if r["zone"] == "map" and any(str(r[x]) != k[x] for x in ("best", "quiet_best")):
                bad.append(f"{r} but recorded {k}")
    if kind in ("failed", "candidates"):
        sat = {
            (r["storm"], float(r["limit_pfu"])): r for r in rt._table("low_limit_belt_polar.csv")
        }
        for r in rows:
            k = sat[r["storm"], r["limit_pfu"]]
            pairs = [("danger_s", "belt_danger_s")]
            pairs += [("allowed_s", "belt_allowed_s")] if r["zone"] == "map" else []
            if "conventional_s" in r:
                pairs += [("conventional_s", "met_conventional_s"),
                          ("per_pass_map_s", "met_per_pass_s")]  # fmt: skip
            bad += [f"{r['storm']} {r['limit_pfu']} {x}: {r[x]} but recorded {k[y]}"
                    for x, y in pairs if float(r[x]) != float(k[y])]  # fmt: skip
    return bad


def shares(rows: list[dict[str, Any]], what: str = "") -> dict[str, Any]:
    """The two shares of mark S for one limit and zone."""
    d, a = (sum(float(r[f"{k}{what}_s"]) for r in rows) for k in ("danger", "allowed"))
    each = {r["storm"]: float(r[f"allowed{what}_s"]) / float(r[f"danger{what}_s"]) for r in rows
            if float(r[f"danger{what}_s"]) >= polar.MIN_STORM_H * 3600}  # fmt: skip
    over = sorted(s for s, v in each.items() if v > polar.SHARE_STORM)
    share = a / d if d else 0.0
    return {"danger_h": round(d / 3600, 1), "allowed_s": a, "share": round(share, 6),
            "storms_with_1h": len(each), "worst_share": round(max(each.values(), default=0.0), 5),
            "storms_above_5_percent": over,
            "within": bool(share <= polar.SHARE_ALL and not over)}  # fmt: skip


def verdict(parts: list[bool | None]) -> str:
    return "failed" if False in parts else "undecided" if None in parts else "met"


def tenth(new: float, old: float) -> bool | None:
    return None if old < DECIDES_S else bool(new <= TENTH * old)


def safety(rows: list[dict[str, Any]]) -> dict[str, Any]:
    res: dict[str, Any] = {"S": {}, "D": {}}
    s_parts: list[bool | None] = []
    d_parts: list[bool | None] = []
    for lim in LIMITS:
        by = {z: [r for r in rows if float(r["limit_pfu"]) == lim and r["zone"] == z]
              for z in ("map", "wider")}  # fmt: skip
        got = {z: shares(x) for z, x in by.items()}
        down = tenth(got["wider"]["allowed_s"], got["map"]["allowed_s"])
        s_parts += [got["wider"]["within"], down]
        res["S"][f"{lim:.0f}"] = {**got, "at_most_a_tenth": down,
                                  "wider_no_electrons": shares(by["wider"], "_no_electrons")
                                  }  # fmt: skip
        total = {k: sum(float(r[k]) for r in by["wider"])
                 for k in ("conventional_s", *(f"per_pass_{u}_s" for u in USES))}  # fmt: skip
        more = {u: total[f"per_pass_{u}_s"] - total["conventional_s"] for u in USES}
        less = tenth(more["alarm"], more["map"])
        d_parts.append(less)
        res["D"][f"{lim:.0f}"] = {**total, "added_s": more, "at_most_a_tenth": less}
    return {"marks": {"S": verdict(s_parts), "D": verdict(d_parts)}, **res}


def gains(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], r["zone"], int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}

    def kept(z: str, m: int, a: str) -> list[float]:
        return [int(at[s, z, m, a]["best"]) / int(at[s, z, m, a]["quiet_best"]) for s in names]

    for use, m in product(USES, WARMUPS):
        usual = "map" if use == "alarm" else use  # outside the alarm nothing changes
        base, pp = kept(usual, m, "baseline"), kept(use, m, "per_pass")
        diff = [y - x for x, y in zip(base, pp, strict=True)]
        gain = ps.interval(diff)
        res[f"{use}|{m}"] = {
            "kept_quiet": round(float(np.mean(kept(usual, m, "quiet"))), 4),
            "kept_baseline": round(float(np.mean(base)), 4),
            "kept_per_pass": round(float(np.mean(pp)), 4), "gain": gain,
            "storms_worse": sum(x < 0 for x in diff), "better": bool(gain["ci_lo"] > 0),
            "useful": bool(gain["ci_lo"] > 0 and np.mean(diff) >= rt.USEFUL),
        }  # fmt: skip
    ok = {u: all(res[f"{u}|{m}"]["better"] for m in WARMUPS) for u in USES}
    return {"marks": {"G": "met" if ok["always"] else "failed",
                      "H": "met" if ok["alarm"] else "failed"}, "science": res}  # fmt: skip


def chosen(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What each candidate leaves open [s] on the storms that chose it, and on the failed ones."""
    out: dict[str, Any] = {}
    for r in rows:
        group = "failed_storms" if r["storm"] in FAILED else "development_storms"
        x = out.setdefault(r["zone"], {}).setdefault(group, {})
        for k in ("allowed_s", "open_s"):
            y = x.setdefault(k, {})
            y[f"{r['limit_pfu']:.0f}"] = y.get(f"{r['limit_pfu']:.0f}", 0.0) + r[k]
    return out


def fetch() -> None:
    """As ``polar.fetch``, for the storms below 100 pfu."""
    small = ps.storms(ps.SMALL)
    polar.PINS, polar.test_storms = PINS, lambda: [small[s] for s in sorted(small)]
    polar.fetch()


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    ps._write(path, [{k: r.get(k, "") for k in keys} for r in rows])


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--candidates", action="store_true")
    ap.add_argument("--check", nargs="+", metavar="STORM", help="agreement only; show no result")
    args = ap.parse_args()
    if args.fetch:
        fetch()
        return
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    large = sorted(ps.storms() | ps.storms(ps.ADDED))
    if args.check:
        jobs = [("science", s) for s in args.check] + [("failed", FAILED[0])]
    elif args.candidates:
        jobs = [("candidates", s) for s in large if s in st.pinned_files()]
    else:
        jobs = [("science", s) for s in large] + [("failed", s) for s in FAILED]
        jobs += [("test", s) for s in sorted(test_files())]
    got: dict[str, list[dict[str, Any]]] = {}
    part = args.out / ("candidates" if args.candidates else "parts")
    for (kind, storm), rows, reused in run_jobs(one, jobs, part, args.workers, prov):
        if bad := problems(kind, rows):
            raise SystemExit("\n".join(bad[:8]) + f"\n{len(bad)} differences")
        got.setdefault(kind, []).extend(rows)
        print(kind, storm, "(kept)" if reused else "", flush=True)
    if args.check:
        return
    for rows in got.values():
        rows.sort(key=lambda r: r["storm"])  # stable
    if args.candidates:
        write(args.out / "wider_zone_candidates.csv", got["candidates"])
        meta = {"experiment": "How the wider zone was chosen (DL-211)", **head,
                "zones": chosen(got["candidates"])}  # fmt: skip
        (args.out / "wider_zone_candidates_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    write(args.out / "wider_zone.csv", got["science"])
    write(args.out / "wider_zone_polar.csv",
          [{"set": k, **r} for k in ("test", "failed") for r in got[k]])  # fmt: skip
    test, gain = safety(got["test"]), gains(got["science"])
    seen = safety(got["failed"])
    meta = {"experiment": "A wider closed zone over the South Atlantic (DL-211)", **head,
            "outer_shell": OUTER, "margin": MARGIN, "n_storms_tested": len(test_files()),
            "n_storms_science": len(large), "marks": {**test["marks"], **gain["marks"]},
            "test_storms": {k: test[k] for k in "SD"}, "science": gain["science"],
            "failed_storms_no_marks": {k: seen[k] for k in "SD"}}  # fmt: skip
    (args.out / "wider_zone_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"]))


if __name__ == "__main__":
    main()
