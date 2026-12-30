"""What does a larger margin around the danger zone cost, and is per pass still worth it? (DL-244)

By arithmetic, solar iron that gets through 10 mm of aluminium arrives where today's per-pass rule
(margin 5 deg, guard 120 s) lets a payload work (DL-243). A user whose payload is switched off
because of heavy ions therefore cannot use that rule. This study asks what a larger margin costs.
**It tests the cost, not the safety:** no data in low orbit tell iron apart, so what a margin keeps
out stays arithmetic for a quiet field.

*Settings,* from ``ion_access_keep_out.csv`` (DL-243), for iron with the lowest charge measured:

* ``m10``: margin 10.5 deg. None of the iron that just gets through 10 mm on the circular orbit of
  that table; 0.2 % on the simulator's own track (``--arithmetic``). **The main setting.**
* ``m12``: margin 12.5 deg. At most 1 % of all of it, for a spectrum of E^-5.
* ``m15``: margin 15.5 deg, which is ``m10`` plus 5.0 deg, the largest move of the modelled edge
  within 15 min on 14 earlier storms (DL-187). ``m10`` ends where the iron begins, so it has no
  reserve if the edge moves after the last magnetic reading. This one has.
* ``m24``: margin 24 deg. At most 1 % of all of it for E^-3. The far end, without a mark.
* ``g230``, ``g260``, ``g460``: today's margin with a longer guard to the same ends. No marks.

The margin is the main form. It is a latitude and means the same on every orbit and pass. A guard
is a time: what it is worth depends on how steeply the track crosses the edge, and on a pass that
only touches the zone it is worth little.

*Replay* of the 49 past storms as in ``restart_times`` (DL-202), with the limits used so far and a
fifth of them. The payload's times on are counted for two kinds of payload: ``targets``, science of
the best assignment of 16 regions (DL-200), and ``monitor``, time on (DL-230); also ``team`` and
``map`` of DL-230. *Full simulations* (``--full``): ``m10``, a fifth of the limits, every twelfth
storm by date, instant and with 15 min.

*Check before any result is read* (``--check`` does nothing else): the baseline and today's rule
give the recorded rows of ``restart_times.csv`` and ``always_on.csv`` exactly.

*Marks, fixed before the runs, for* ``m10``, ``m12`` *and* ``m15`` *apart:*

 F  A fifth of the limits: per pass is worth having for ``targets`` and for ``monitor``, instant and
    with 15 min. As in DL-202: the 95 % interval over the storms of its gain over the normal
    shutdown lies above 0, the mean is at least 0.02, and no spacecraft on any storm has more
    unprotected proton danger.
 N  The same with the limits used so far.
 C  (``m10`` only) every full simulation comes within 0.02 of the quiet value of the best
    assignment, no payload runs in a protected mode, and time off and danger equal the replay's.

    uv run python scripts/experiments/larger_margin.py --arithmetic --out <dir>
    uv run python scripts/experiments/larger_margin.py --out <dir> --check
    uv run python scripts/experiments/larger_margin.py --out <dir>             # replay, 49 storms
    uv run python scripts/experiments/larger_margin.py --out <dir> --full      # 10 simulations
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import always_on as ao
import lower_limits as ll
import past_storms_comparison as ps
import restart_times as rt
from resumable import progress_line, provenance, run_jobs
from shutdown_ceiling import fixed_slots, replay, scene
from switch_budget import runs

#: name -> (margin [deg], guard [s])
SETTINGS = {"m10": (10.5, 120.0), "m12": (12.5, 120.0), "m15": (15.5, 120.0), "m24": (24.0, 120.0),
            "g230": (5.0, 230.0), "g260": (5.0, 260.0), "g460": (5.0, 460.0)}  # fmt: skip
TODAY = (5.0, 120.0)
MAIN, MARKED = "m10", ("m10", "m12", "m15")
DIVISORS, WARMUPS_MIN, MARKED_MIN = (1, ll.MAIN), (0, 5, 10, 15, 20, 25), (0, 15)
MEASURES, MARKED_MEASURES = ("targets", "monitor", "team", "map"), ("targets", "monitor")
SHIFTS_DEG = (0.0, 5.0, 10.0, 15.0)
MOVE_DEG = 5.0  # largest move of the modelled edge within 15 min (DL-187)


def guard_max(lam: np.ndarray, guard_s: float, step_s: int) -> np.ndarray:
    """Highest latitude within the guard, by spacecraft, as in ``shutdown_ceiling.scene``."""
    g = int(guard_s) // step_s
    pad = np.pad(lam, ((g, g), (0, 0)), constant_values=-np.inf)
    out: np.ndarray = np.lib.stride_tricks.sliding_window_view(pad, 2 * g + 1, axis=0).max(axis=-1)
    return out


# -- one storm --------------------------------------------------------------------------------
def one(job: tuple[str, bool]) -> list[dict[str, Any]]:
    """``job``: storm, and whether to stop at today's rule (the check)."""
    from astramesh.scenarios.nominal_operations import replay_risks

    storm, only_check = job
    sc = scene(storm)
    n_t, n_sc = sc.lam.shape
    steps, ids = n_t - 1, [f"sc{j:02d}" for j in range(n_sc)]
    tasks, slots = fixed_slots(sc)
    prio = np.array([t.priority for t in tasks])
    r = sc.geo.r_itrs[:steps]
    lat = np.degrees(np.arcsin(r[..., 2] / np.linalg.norm(r, axis=-1)))
    lon = np.degrees(np.arctan2(r[..., 1], r[..., 0]))
    where = ao.cells(lat, lon, (np.arange(steps) // (86400 // sc.step_s))[:, None])
    base: list[list[dict[str, float | None]]] = [[] for _ in ids]
    for j in range(n_sc):
        for k in range(steps):
            rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
            if rad is not None and sc.ahead[k, j] < sc.seen[k]:
                rad = 0.0
            made, most = sc.ser.issued_ns(sc.t[k]), sc.rp.forecast_max_age_s
            old = most is not None and made is not None and sc.t[k] - made > most * 1e9
            base[j].append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                           {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip

    def count(on: np.ndarray) -> dict[str, int]:
        done = np.zeros(len(tasks), dtype=bool)
        for j, own in enumerate(slots):
            for i, a, b in own:
                done[i] |= b <= steps and bool(on[a:b, j].all())
        got = ao.measure(on, where, lat)
        return {"targets": int(prio @ done), **{m: got[m] for m in ("monitor", "team", "map")}}

    quiet = {f"quiet_{k}": v for k, v in count(np.ones((steps, n_sc), dtype=bool)).items()}
    flux, out = np.nan_to_num(sc.flux, nan=-1.0), []
    arms: dict[str, tuple[float, float] | None] = {"baseline": None, "today": TODAY}
    if not only_check:
        arms |= SETTINGS
    clear = {a: guard_max(sc.lam, x[1], sc.step_s) < (sc.seen - x[0])[:, None]
             for a, x in arms.items() if x}  # fmt: skip
    if not np.array_equal(guard_max(sc.lam, TODAY[1], sc.step_s), sc.guard):
        raise RuntimeError("the guard differs from the recorded one")
    for d in DIVISORS:
        danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / d) & (sc.lam[:, j] >= sc.true)
                           for j in range(n_sc)], axis=1)[:steps]  # fmt: skip
        risks = [[{**x, "radiation": None if x["radiation"] is None else x["radiation"] * d}
                  for x in base[j]] for j in range(n_sc)]  # fmt: skip
        for w in WARMUPS_MIN:
            own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * w})
            cfg = sc.cfg.model_copy(update={"supervisor": own}) if w else sc.cfg
            for arm in arms:
                on = np.stack([replay(cfg, arm != "baseline", risks[j],
                                      clear[arm if arm in clear else "today"][:, j])
                               for j in range(n_sc)], axis=1)  # fmt: skip

                def by_sc(x: np.ndarray) -> str:
                    s = x.sum(axis=0) * float(sc.step_s)
                    return json.dumps(dict(zip(ids, s.tolist(), strict=True)))

                out.append({"storm": storm, "divisor": d, "warmup_s": 60 * w, "arm": arm, **quiet,
                            **count(on), "switch_ons": sum(a > 0 for _, a, _ in runs(on)),
                            "protected_s": by_sc(~on), "hazard_s": by_sc(danger),
                            "unprotected_hazard_s": by_sc(on & danger)})  # fmt: skip
    return out


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences of the baseline and today's rule from the recorded rows."""
    name = {"baseline": "baseline", "per_pass": "today"}
    science = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]), name[r["arm"]]): r
               for r in rt._table("restart_times.csv")}  # fmt: skip
    always = {
        (r["storm"], int(r["divisor"]), int(r["warmup_s"]), name[r["arm"]]): r
        for r in rt._table("always_on.csv")
        if r["arm"] in name and not r["choice"]
    }
    bad = []
    for r in rows:
        if r["arm"] in SETTINGS:
            continue
        key = (r["storm"], r["divisor"], r["warmup_s"], r["arm"])
        a, b = science[key], always[key]
        pairs = [("quiet_targets", a["quiet_best"]), ("targets", a["best"]),
                 *((k, a[k]) for k in rt.SECONDS),
                 *((k, b[k]) for k in ("monitor", "team", "map", "switch_ons"))]  # fmt: skip
        bad += [f"{key} {k}: {r[k]} but recorded {v}" for k, v in pairs if str(r[k]) != v]
    return bad


# -- marks ------------------------------------------------------------------------------------
def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, arms = sorted({r["storm"] for r in rows}), ("today", *SETTINGS)
    res: dict[str, Any] = {}
    for d in DIVISORS:
        res[str(d)] = {}
        for w in WARMUPS_MIN:

            def kept(arm: str, what: str, d: int = d, w: int = w) -> np.ndarray:
                mine = [at[s, d, w, arm] for s in names]
                return np.array([int(r[what]) / int(r[f"quiet_{what}"]) for r in mine])

            def left(arm: str, d: int = d, w: int = w) -> list[dict[str, float]]:
                return [json.loads(at[s, d, w, arm]["unprotected_hazard_s"]) for s in names]

            by: dict[str, Any] = {"kept_baseline": {
                m: round(float(kept("baseline", m).mean()), 4) for m in MEASURES}}  # fmt: skip
            for arm in arms:
                more = [f"{s} {k}" for s, x, y in zip(names, left("baseline"), left(arm),
                        strict=True) for k, v in y.items() if v > x[k]]  # fmt: skip
                one_arm: dict[str, Any] = {"more_unprotected": more}
                for m in MEASURES:
                    gain = kept(arm, m) - kept("baseline", m)
                    now = kept("today", m) - kept("baseline", m)
                    g = ps.interval(gain.tolist())
                    one_arm[m] = {
                        "kept": round(float(kept(arm, m).mean()), 4), "gain": g,
                        "storms_worse": int((gain < 0).sum()),
                        "less_than_today": ps.interval((now - gain).tolist()),
                        "share_of_todays_gain": round(float(gain.mean() / now.mean()), 3)
                        if now.mean() else None,
                        "useful": bool(g["ci_lo"] > 0 and gain.mean() >= rt.USEFUL and not more),
                    }  # fmt: skip
                one_arm["switch_ons_per_spacecraft"] = round(float(np.mean(
                    [int(at[s, d, w, arm]["switch_ons"]) for s in names])) / 4, 1)  # fmt: skip
                by[arm] = one_arm
            res[str(d)][str(w)] = by
    marks = {}
    for arm in MARKED:
        for mark, d in (("F", ll.MAIN), ("N", 1)):
            cells = {f"{m} {w} min": res[str(d)][str(w)][arm][m]["useful"]
                     for m in MARKED_MEASURES for w in MARKED_MIN}  # fmt: skip
            marks[f"{mark} {arm}"] = {"cells": cells, "met": all(cells.values())}
    return {"by_divisor": res, "marks": marks, "longest_useful_warmup_min": {
        str(d): {a: {m: longest(res[str(d)], a, m) for m in MEASURES} for a in arms}
        for d in DIVISORS}}  # fmt: skip


def longest(by: dict[str, Any], arm: str, what: str) -> int | None:
    out = None
    for w in WARMUPS_MIN:
        if not by[str(w)][arm][what]["useful"]:
            break
        out = w
    return out


# -- full simulations -------------------------------------------------------------------------
def config(storm: str, warmup_min: int) -> dict[str, Any]:
    raw = ll.config(storm, ll.MAIN, "per_pass")
    raw["scenario_id"] += f"_W{warmup_min}_{MAIN}"
    margin, guard = SETTINGS[MAIN]
    raw["supervisor"]["per_pass"] = {"margin_deg": margin, "guard_s": guard}
    if warmup_min:
        raw["supervisor"]["payload_warmup_s"] = warmup_min * 60.0
    return raw


def full_one(job: tuple[str, int]) -> dict[str, Any]:
    storm, w = job
    return {"storm": storm, "divisor": ll.MAIN, "warmup_s": w * 60, "arm": MAIN,
            **ps.run_config(config(storm, w), keep_trace=False)}  # fmt: skip


def judge_full(full: list[dict[str, Any]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]), r["arm"]): r for r in rows}
    short, bad = [], []
    for f in full:
        key = (f["storm"], int(f["divisor"]), int(f["warmup_s"]), f["arm"])
        r = at[key]
        short.append((int(r["targets"]) - int(f["utility_dup_charged"])) / int(r["quiet_targets"]))
        if int(f["payload_steps_in_protected_modes"]):
            bad.append(f"{key}: payload on in a protected mode")
        bad += [f"{key} {k}" for k in rt.SECONDS if json.loads(f[k]) != json.loads(r[k])]
    return {"largest_shortfall": round(max(short), 6), "equal": sum(x == 0 for x in short),
            "n": len(full), "problems": bad, "C": max(short) <= rt.USEFUL and not bad}  # fmt: skip


# -- arithmetic: no storm ---------------------------------------------------------------------
def arithmetic() -> list[dict[str, Any]]:
    """What each setting leaves open while an alarm is up, for a quiet field and for edges moved
    towards the equator, on the track and with the targets of the first storm's window. Only its
    dates are used, not its flux or magnetic reading."""
    import ion_access as ia

    sc = scene(sorted(ps.storms())[0])
    tasks, slots = fixed_slots(sc)
    prio = np.array([t.priority for t in tasks])
    lam, quiet = sc.lam, float(sc.rp.access.quiet_cutoff_deg)
    least = ia.through("Fe", 10.0)
    rows = []
    for name, (margin, guard) in {"today": TODAY, **SETTINGS}.items():
        top = guard_max(lam, guard, sc.step_s)
        for shift in SHIFTS_DEG:
            on = top < quiet - shift - margin
            done = np.zeros(len(tasks), dtype=bool)
            for j, own in enumerate(slots):
                for i, a, b in own:
                    done[i] |= bool(on[a:b, j].all())
            row = {"setting": name, "margin_deg": margin, "guard_s": guard, "edge_moved_deg": shift,
                   "highest_open_deg": round(float(lam[on].max()), 1),
                   "open_time": round(float(on.mean()), 4)}  # fmt: skip
            lengths = np.array([(b - a) * sc.step_s for _, a, b in runs(on)])
            row["median_clear_stretch_min"] = round(float(np.median(lengths)) / 60, 1)
            ready = np.maximum(lengths - 900, 0).sum() / (on.size * sc.step_s)
            row["open_time_after_15_min"] = round(float(ready), 4)
            row["targets_open"] = round(float(prio @ done / prio.sum()), 4)
            for q in (13.7, 20.7):
                edge = float(ia.quiet_edge_deg(ia.rigidity_gv("Fe", least, q))) - shift
                row[f"iron_q{q}_reaches_deg"] = round(edge, 1)
                row[f"iron_q{q}_in_open_time"] = float(
                    f"{(on & (lam >= edge)).sum() / (lam >= edge).sum():.3g}"
                )
                late = lam >= edge - MOVE_DEG  # the edge has moved, the rule does not know it yet
                row[f"iron_q{q}_if_edge_moves_on"] = float(f"{(on & late).sum() / late.sum():.3g}")
            rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--storms", nargs="*")
    for k in ("arithmetic", "check", "full"):
        ap.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}

    def save(name: str, rows: list[dict[str, Any]], what: str, **more: Any) -> None:
        ps._write(args.out / f"{name}.csv", rows)
        meta = {"experiment": f"{what} (DL-244)", **head, **more}
        (args.out / f"{name}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")

    if args.arithmetic:
        save("larger_margin_arithmetic", arithmetic(), "What each margin leaves open, no storm")
        return
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows: list[dict[str, Any]] = []
    if args.full:
        replayed = args.out / "larger_margin.csv"
        if not replayed.exists():
            raise SystemExit("run the replay first: mark C compares with it")
        todo = [(s, w) for s in names[:: 1 if args.storms else ll.EVERY] for w in MARKED_MIN]
        for _, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("storm", "warmup_s", "wall_s"), reused), end="", flush=True)
        rows.sort(key=lambda r: (r["storm"], r["warmup_s"]))
        with replayed.open(newline="") as f:
            table = list(csv.DictReader(f))
        save("larger_margin_full", rows, "Full simulations with a margin of 10.5 deg",
             n_runs=len(rows), **judge_full(rows, table))  # fmt: skip
        return
    bad = []
    for (s, _), got, reused in run_jobs(one, [(s, args.check) for s in names],
                                        args.out / "replay", args.workers, prov):  # fmt: skip
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences from the recorded results: {bad[:3]}")
    if args.check:
        print(len(names), "storms,", len(rows), "rows agree with the recorded ones")
        return
    rows.sort(key=lambda r: (r["storm"], r["divisor"], r["warmup_s"], r["arm"]))
    res = summarize(rows)
    save(
        "larger_margin", rows, "A larger margin around the danger zone", n_storms=len(names), **res
    )
    print(json.dumps(res["marks"], indent=2))


if __name__ == "__main__":
    main()
