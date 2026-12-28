"""Is it worth shutting down around dangerous passes only? A rule for any low orbit (DL-213).

A satellite in low orbit meets storm protons only poleward of a geomagnetic edge. An instrument can
be off for the whole storm, or only around each dangerous pass. The second saves the clear stretches
between passes, less the restart time W at the end of each off period. So the share of the storm
time that it saves is a matter of the orbit's geometry alone.

*The line*, for orbits of 80 to 100 deg inclination and period P [min]:

    clear stretch  G = P * E / 180 - 2 g        share saved = (G - W) / (P / 2),  at least 0

with E the edge, less the margin, and g the guard time on each side of a pass. With the mean edge
of the past storms (63.1 deg), the margin of 5 deg and the guard of 2 min of DL-170, G is 26.7 min
at 525 km. No restart longer than G can pay off.

*The calculator*, for any inclination: a circular orbit over five days in a tilted dipole; a pass
counts if the orbit reaches the edge within the next hour, as in DL-111; averaged over ten equally
likely edges of the past storms. Neither has a fitted number.

*Days.* The saved share times the days a year at or above the instrument's flux limit
(``storm_days``, GOES 1997 - 2017).

*How it was found.* On recorded results only: the eight orbits of DL-205, and the satellites on the
44 large storms of DL-174.

*Test 1, simulator.* Sixteen orbits drawn at random (``orbits``), eight of 80 - 100 deg and eight of
45 - 80 deg, 350 - 1200 km, any node; for each seven large and seven small storms drawn at random;
limits of 8, 15, 30 and 60 pfu; restarts of 0 to 40 min. The project's supervisor decides when the
instrument is on. The alternative is a shutdown for the whole storm: the same supervisor without
the position. (The baseline of the earlier studies is less simple: it knows the orbit an hour
ahead, so at low inclination it is on for much of a storm.)

*Test 2, real satellites.* The stretches between dangerous passes as six polar satellites measured
them on the 58 storms below 100 pfu of DL-211. Their files have been read for the South Atlantic
only, not for this.

*Marks, fixed before the runs:*

 C  Test 1: over all orbits and restarts, the calculator's share is off by at most 0.02 on average
    and by at most 0.05 in 90 % of the cases.
 L  Test 1: on the eight near-polar orbits the line is off by at most 0.03 at every restart up to
    25 min.
 K  Test 1: call it worthwhile if at least a tenth of the storm time is saved. The calculator makes
    the same call as the simulator in at least 95 % of the cases.
 R  Test 2: at 10, 20 and 40 pfu the median clear stretch that was measured lies within 3 min of
    the line's, taken without margin and guard, because a satellite needs neither.

*Reported without a mark:* the share that a perfect shutdown would have saved on the real
satellites; how much longer a shutdown lasts than the flux is above the limit; C by inclination.

*Expected:* all four are met. The largest errors lie below 65 deg, where few passes reach the edge
and a few storms with unusual edges decide the result.

*Outcome (DL-214):* C, K and R are met, L failed (0.041). The line ignores the height of the orbit
in placing the edge (``edge_at_height``); the calculator does not. docs/results/WORTH_RULE.md

    uv run python scripts/experiments/worth_rule.py --mission 525 97.5 --limit 20 --restart 15
    uv run python scripts/experiments/worth_rule.py --out <dir>          # both tests
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import polar_cutoff_check as polar
import shutdown_ceiling as ceiling
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import dipole_axis, invariant_latitude_deg
from astramesh.forecast.access import CutoffModel, forward_window_max
from astramesh.forecast.replay import StormSeries

MU, RE_KM, SPIN = 398600.4418, 6378.137, 7.2921159e-5
J2 = 1.08263e-3
# edges [deg] of the 49 large storms at or above 20 pfu: 5 %, 15 %, ... 95 % points, and the mean
EDGES = (57.80, 61.28, 62.47, 63.23, 63.73, 64.13, 64.44, 64.73, 65.06, 65.20)
MEAN_EDGE = 63.1
MARGIN_DEG, GUARD_MIN = polar.MARGIN_DEG, polar.GUARD_S / 60
AHEAD_S, HOLD_S = 3600.0, 2100.0  # the supervisor's look-ahead, and its wait after an alarm
STEP_S = 10.0
RESTARTS = tuple(range(0, 45, 5))
LIMITS = (8.0, 15.0, 30.0, 60.0)  # sc00 to sc03; none used before
WORTH, SEED = 0.1, 20261228
SAT_LIMITS = (10.0, 20.0, 40.0)
ACTIVE = (1998, 2000, 2001, 2002, 2003, 2005, 2012)  # DL-196
MIN_GAP_S, MIN_ALARM_S = 300.0, 6400.0
Array = np.ndarray


# -- the rule ---------------------------------------------------------------------------------
def period_min(height_km: float) -> float:
    return float(2 * np.pi * np.sqrt((RE_KM + height_km) ** 3 / MU) / 60)


def clear_stretch(height_km: float, margin: float = MARGIN_DEG, guard: float = GUARD_MIN) -> float:
    """[min] between two dangerous passes of a near-polar orbit."""
    return period_min(height_km) * (MEAN_EDGE - margin) / 180 - 2 * guard


def line(height_km: float, restart_min: float) -> float:
    """Share of the storm time that a near-polar orbit saves."""
    return max(0.0, (clear_stretch(height_km) - restart_min) / (period_min(height_km) / 2))


def edge_at_height(height_km: float, edge: float = MEAN_EDGE - MARGIN_DEG) -> float:
    """Magnetic latitude [deg] at which an orbit meets an edge given as invariant latitude.

    Explains why the line failed its mark; found afterwards and not tested (DL-214).
    """
    r = (RE_KM + height_km) / 6371.2
    return float(np.degrees(np.arccos(np.sqrt(r) * np.cos(np.radians(edge)))))


def latitudes(height_km: float, inclination_deg: float, days: float = 5.0) -> Array:
    """Invariant latitude [deg] along a circular orbit."""
    a, i = RE_KM + height_km, np.radians(inclination_deg)
    n = np.sqrt(MU / a**3)
    t = np.arange(0, days * 86400, STEP_S)
    node = (-1.5 * J2 * (RE_KM / a) ** 2 * n * np.cos(i) - SPIN) * t
    x, y = np.cos(n * t), np.sin(n * t) * np.cos(i)
    r = np.stack([x * np.cos(node) - y * np.sin(node), x * np.sin(node) + y * np.cos(node),
                  np.sin(n * t) * np.sin(i)], axis=1) * a * 1e3  # fmt: skip
    return np.asarray(invariant_latitude_deg(r[:, None, :], dipole_axis(2007.0))[:, 0])


def _ahead(x: Array, seconds: float) -> Array:
    n = int(seconds / STEP_S) + 1
    return np.asarray(forward_window_max(x[:, None].astype(float), n)[:, 0])


def runs(x: Array) -> Array:
    """(first, end) of every stretch where ``x`` holds."""
    return np.flatnonzero(np.diff(np.concatenate(([0], x.astype(int), [0])))).reshape(-1, 2)


def calculator(height_km: float, inclination_deg: float,
               restarts_min: tuple[float, ...] = RESTARTS) -> list[float]:  # fmt: skip
    """Share of the storm time saved, by restart time."""
    lam = latitudes(height_km, inclination_deg)
    near = np.maximum(_ahead(lam, 60 * GUARD_MIN), _ahead(lam[::-1], 60 * GUARD_MIN)[::-1])
    soon, out = _ahead(lam, AHEAD_S), np.zeros(len(restarts_min))
    for edge in EDGES:
        alarm = _ahead((soon >= edge)[::-1], HOLD_S)[::-1] > 0
        on = ~(alarm & (near >= edge - MARGIN_DEG))
        if on.all():  # never off, so never restarted
            out += 1.0
            continue
        s = runs(on) @ np.array([-1, 1]) * STEP_S
        out += [np.maximum(s - 60 * w, 0).sum() / (len(on) * STEP_S) for w in restarts_min]
    return [float(x) for x in out / len(EDGES)]


def series() -> dict[str, dict[str, Any]]:
    return ps.storms() | ps.storms(ps.ADDED) | ps.storms(ps.SMALL)


def load(facts: dict[str, Any]) -> StormSeries:
    return StormSeries.load(facts["series_file"], facts["series_sha256"])


def storm_edges() -> Array:
    """Every 10 min of the large storms at or above 20 pfu: the edge [deg]."""
    model, out = CutoffModel(), []
    for facts in (ps.storms() | ps.storms(ps.ADDED)).values():
        s = load(facts)
        for t in range(s.start_ns, s.start_ns + 8 * 86400 * 10**9, 600 * 10**9):
            if (x := s.truth(t)) is not None and x >= 20:
                out.append(model.cutoff_deg(s.sym_h_truth(t)))
    return np.array(out)


def storm_days(limit_pfu: float) -> dict[int, float]:
    """Days at or above the limit in the storm windows, by year; a moment counts once."""
    step, seen = 300, set()
    for facts in series().values():
        s = load(facts)
        for t in range(s.start_ns // 10**9 // step * step, s.start_ns // 10**9 + 8 * 86400, step):
            if (x := s.truth(t * 10**9)) is not None and x >= limit_pfu:
                seen.add(t)
    year = np.array(sorted(seen), dtype="datetime64[s]").astype("datetime64[Y]").astype(int) + 1970
    return {y: round(float((year == y).sum()) * step / 86400, 2) for y in range(1997, 2018)}


# -- test 1: the simulator --------------------------------------------------------------------
def orbits() -> dict[str, dict[str, float]]:
    rng, out = np.random.default_rng(SEED), {}
    for k in range(16):
        lo, hi = (80, 100) if k < 8 else (45, 80)
        h, i, node = rng.uniform(350, 1200), rng.uniform(lo, hi), rng.uniform(0, 360)
        out[f"o{k:02d}"] = {"mean_altitude_km": round(h, 1), "mean_inclination_deg": round(i, 2),
                            "raan_deg": round(node, 1)}  # fmt: skip
    return out


def jobs() -> list[tuple[str, str]]:
    rng = np.random.default_rng(SEED + 1)
    large, small = sorted(ps.storms() | ps.storms(ps.ADDED)), sorted(ps.storms(ps.SMALL))
    return [(o, str(s)) for o in orbits() for group in (large, small)
            for s in sorted(rng.choice(group, 7, replace=False))]  # fmt: skip


def simulate(orbit: dict[str, float], storm: str) -> list[dict[str, Any]]:
    """Time off [s] by limit and restart, for the whole storm and around passes."""
    from astramesh.scenarios.nominal_operations import replay_risks

    raw = ps.config((storm, ps.B3, "per_pass"))
    raw["reference_orbit"].update(orbit)
    raw["environment"]["replay"]["radiation_tolerance_pfu"] = list(LIMITS)
    sc = ceiling.scene(storm, raw)
    steps, max_age_s = len(sc.t) - 1, sc.rp.forecast_max_age_s
    out = []
    for j, limit in enumerate(LIMITS):
        whole, placed = [], []
        for k in range(steps):
            r = dict(zip(("radiation", "navcomms", "orbital"),
                         replay_risks(sc.cfg, sc.ser, sc.t[k], j), strict=True))  # fmt: skip
            made = sc.ser.issued_ns(sc.t[k])
            if None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9:
                r = dict.fromkeys(r)
            whole.append(r)
            away = r["radiation"] is not None and sc.ahead[k, j] < sc.seen[k]
            placed.append({**r, "radiation": 0.0} if away else r)
        clear = sc.guard[:, j] < sc.seen - sc.pp.margin_deg
        above = float((np.nan_to_num(sc.flux[:steps], nan=-1.0) >= limit).sum()) * sc.step_s
        storm_off = float((~ceiling.replay(sc.cfg, False, whole, clear)).sum()) * sc.step_s
        for w in RESTARTS:
            own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * w})
            cfg = sc.cfg.model_copy(update={"supervisor": own})
            off = float((~ceiling.replay(cfg, True, placed, clear)).sum()) * sc.step_s
            out.append({"limit_pfu": limit, "restart_min": w, "above_limit_s": above,
                        "off_whole_storm_s": storm_off, "off_per_pass_s": off})  # fmt: skip
    return out


# -- test 2: the satellites -------------------------------------------------------------------
def measured(s: StormSeries, files: list[str]) -> list[dict[str, Any]]:
    """Clear stretches [s] between dangerous passes while GOES is at or above the limit."""
    days: dict[str, list[dict[str, Array]]] = defaultdict(list)
    for f in sorted(files):
        days[f.split("_")[1]].append(polar.read(polar.RAW / f))
    out = {lim: {"limit_pfu": lim, "alarm_s": 0.0, "danger_s": 0.0, "clear_s": [],
                 **{f"saved_{w}": 0.0 for w in RESTARTS}} for lim in SAT_LIMITS}  # fmt: skip
    for parts in days.values():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        if len(d["t"]) == 0:
            continue
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, s.start_ns / 1e9)
        pfu, electrons = polar.flux(d, lam)
        goes = np.array([-1.0 if (x := s.truth(int(t * 1e9))) is None else x for t in d["t"]])
        joined = np.concatenate(([False], np.diff(d["t"]) <= 2 * polar.SAMPLE_S))
        for lim, row in out.items():
            hot = polar.usable(d) & (pfu >= lim) & ~electrons
            hot[1:-1] |= hot[:-2] & hot[2:]  # one missing sample does not end a pass
            for a, b in runs((goes >= lim) & joined):
                if (b - a) * polar.SAMPLE_S < MIN_ALARM_S:
                    continue
                free = runs(~hot[a:b])
                s_ = (free[:, 1] - free[:, 0]) * polar.SAMPLE_S
                inner = (free[:, 0] > 0) & (free[:, 1] < b - a) & (s_ >= MIN_GAP_S)
                row["clear_s"] += s_[inner].tolist()
                row["alarm_s"] += (b - a) * polar.SAMPLE_S
                row["danger_s"] += float(hot[a:b].sum()) * polar.SAMPLE_S
                for w in RESTARTS:
                    row[f"saved_{w}"] += float(np.maximum(s_ - 60 * w, 0).sum())
    return list(out.values())


# -- both -------------------------------------------------------------------------------------
def one(job: tuple[str, str]) -> list[dict[str, Any]]:
    where, storm = job
    if where != "satellites":
        return [{"orbit": where, "storm": storm, **r} for r in simulate(orbits()[where], storm)]
    files = wz.test_files()[storm]
    wz.intact(files, wz.PINS)
    rows = measured(load(ps.storms(ps.SMALL)[storm]), files)
    return [{"storm": storm, **r, "clear_s": json.dumps(r["clear_s"])} for r in rows]


def compared(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Share saved by orbit and restart: simulator, calculator and, near the poles, the line."""
    out = []
    for o, v in orbits().items():
        h, i = v["mean_altitude_km"], v["mean_inclination_deg"]
        for w, guess in zip(RESTARTS, calculator(h, i), strict=True):
            mine = [r for r in rows if r["orbit"] == o and int(r["restart_min"]) == w]
            whole, off = (sum(float(r[f"off_{k}_s"]) for r in mine)
                          for k in ("whole_storm", "per_pass"))  # fmt: skip
            out.append({"orbit": o, "height_km": h, "inclination_deg": i, "restart_min": w,
                        "simulator": round(1 - off / whole, 4), "calculator": round(guess, 4),
                        "line": round(line(h, w), 4) if i >= 80 else ""})  # fmt: skip
    return out


def summarize(cells: list[dict[str, Any]], rows: list[dict[str, Any]],
              sat: list[dict[str, Any]]) -> dict[str, Any]:  # fmt: skip
    err = np.array([abs(float(c["calculator"]) - float(c["simulator"])) for c in cells])
    polar_ = [c for c in cells if c["line"] != "" and int(c["restart_min"]) <= 25]
    worst = max(abs(float(c["line"]) - float(c["simulator"])) for c in polar_)
    same = [(float(c["calculator"]) >= WORTH) == (float(c["simulator"]) >= WORTH) for c in cells]
    real: dict[str, Any] = {}
    due = clear_stretch(polar.ALTITUDE_M / 1e3, 0.0, 0.0)
    for lim in SAT_LIMITS:
        mine = [r for r in sat if float(r["limit_pfu"]) == lim]
        gaps = np.array([x for r in mine for x in json.loads(r["clear_s"])]) / 60
        time = sum(float(r["alarm_s"]) for r in mine)
        real[f"{lim:.0f}"] = {
            "n_stretches": len(gaps), "median_min": round(float(np.median(gaps)), 1),
            "p10_p90_min": [round(float(x), 1) for x in np.percentile(gaps, [10, 90])],
            "alarm_h": round(time / 3600, 1),
            "danger_share": round(sum(float(r["danger_s"]) for r in mine) / time, 3),
            "saved_by_a_perfect_shutdown": {
                str(w): round(sum(float(r[f"saved_{w}"]) for r in mine) / time, 3)
                for w in RESTARTS},
        }  # fmt: skip
    first = [r for r in rows if int(r["restart_min"]) == 0]
    low = np.array([float(c["inclination_deg"]) < 80 for c in cells])
    return {
        "marks": {"C": bool(err.mean() <= 0.02 and np.mean(err <= 0.05) >= 0.9),
                  "L": bool(worst <= 0.03), "K": bool(np.mean(same) >= 0.95),
                  "R": all(abs(v["median_min"] - due) <= 3 for v in real.values())},
        "calculator_error": {"mean": round(float(err.mean()), 4), "max": round(float(err.max()), 4),
                             "within_0.05": round(float(np.mean(err <= 0.05)), 4),
                             "mean_80_to_100_deg": round(float(err[~low].mean()), 4),
                             "mean_45_to_80_deg": round(float(err[low].mean()), 4)},
        "line_largest_error": round(worst, 4), "same_call": round(float(np.mean(same)), 4),
        "satellites": {"line_min": round(due, 1), "by_limit": real},
        "shutdown_over_time_above_limit": round(
            sum(float(r["off_whole_storm_s"]) for r in first)
            / sum(float(r["above_limit_s"]) for r in first), 3),
    }  # fmt: skip


def advice(height_km: float, inclination_deg: float, limit_pfu: float, restart_min: float) -> str:
    share = calculator(height_km, inclination_deg, (restart_min,))[0]
    days = storm_days(limit_pfu)
    active, mean = float(np.median([days[y] for y in ACTIVE])), float(np.mean(list(days.values())))
    out = [f"{height_km:.0f} km, {inclination_deg:.1f} deg, limit {limit_pfu:.0f} pfu, "
           f"restart {restart_min:.0f} min",
           f"  saves {share:.0%} of a whole-storm shutdown",
           f"  storm days a year: {active:.1f} active, {mean:.1f} mean; "
           f"saved: {active * share:.1f} and {mean * share:.1f}"]  # fmt: skip
    if inclination_deg >= 80:
        out.append(f"  no restart longer than about {clear_stretch(height_km):.0f} min pays off")
    out.append("  worthwhile" if share >= WORTH else "  not worthwhile (less than a tenth)")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--mission", nargs=2, type=float, metavar=("KM", "DEG"))
    ap.add_argument("--limit", type=float, default=10.0, help="flux limit [pfu], at least 10")
    ap.add_argument("--restart", type=float, default=0.0, help="[min]")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    if args.mission:
        if args.limit < 10:
            ap.error("the storm record starts at 10 pfu")
        print(advice(*args.mission, args.limit, args.restart))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    todo = [*product(("satellites",), sorted(wz.test_files())), *jobs()]
    rows: list[dict[str, Any]] = []
    sat: list[dict[str, Any]] = []
    for job, got, reused in run_jobs(one, todo, args.out, args.workers, prov):
        (sat if job[0] == "satellites" else rows).extend(got)
        print(*job, "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["orbit"], r["storm"], r["limit_pfu"], r["restart_min"]))
    sat.sort(key=lambda r: (r["storm"], r["limit_pfu"]))
    cells = compared(rows)
    ps._write(args.out / "worth_rule.csv", cells)
    ps._write(args.out / "worth_rule_runs.csv", rows)
    ps._write(args.out / "worth_rule_satellites.csv", sat)
    meta = {"experiment": "Is it worth shutting down around passes only? (DL-213)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "orbits": orbits(),
            "storm_days": {f"{x:.0f}": storm_days(x) for x in (10, 20, 50, 100, 200)},
            **summarize(cells, rows, sat)}  # fmt: skip
    (args.out / "worth_rule_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"]))


if __name__ == "__main__":
    main()
