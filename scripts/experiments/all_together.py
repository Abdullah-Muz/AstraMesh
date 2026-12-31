"""Do the improvements still pay when they all act together? (DL-257)

Per-pass protection, the belt map with the wider zone over the South Atlantic, a restart of 15 min
and few switch-ons a day were each tested without one of the others. Two of them can get in each
other's way: the belt switches a payload off about seven times a day also without a storm, and each
time it needs a switch-on and a restart.

*Together* means here, with a fifth of the limits (20 / 20 / 10 / 40 pfu):

* today's per-pass rule, with the belt map closed at all times and the wider zone during an alarm;
* the restart after every switch-off, also after a crossing of the belt;
* at most 4 switch-ons a day, chosen on board by ``due_best`` (DL-235) as below.

*Compared with* the conventional shutdown (``baseline``) with the belt map and the same restart, and
with ``per_pass``: the same as *together* without a limit on switching.

*The rule.* The predicted end of a clear stretch now also comes from the belt map, and during an
alarm from the zone; both follow from the predicted track. The repair of DL-246 (``ends``: without
an alarm a payload is always on) does not fit the belt: it spends the day's switch-ons on crossings.
``owed`` replaces it: without an alarm a payload is switched on for any observation that is due and
that no powered peer will make, if need be with a switch-on of the next day.
*Chosen* among the first three ``CANDIDATES`` on the 28 building storms (large, even years, 1998 -
2014) by the share of the gain of ``per_pass`` that is kept with 4 and with 2 a day, over both
restart times. *Early:* in the first simulations of two building storms most of what was lost
began at the very step at which its payload was ready, too late for the agent to claim it. So the
rule now switches on 20 s earlier (60 s brought no more). It does not refuse what is still tight.

*Replay* (``--build``, ``--test``): the science of all observations that a ready payload could make.

*Full simulations* (``--full``): B3 + timeout, the four agents share out the observations. The
simulator has no restart after the belt and no limit on switching. Its supervisor is wrapped from
outside, as in ``online_switching_sim``: a payload that is off or restarting is reported like one
that is off for protection. This is done for both kinds of protection. The rule decides from the
same inputs as the simulator's agents, in order, without looking ahead (a test covers this).

*Test storms:* the 14 since July 2023. With 15 min all of them are simulated, with an instant
restart the four of DL-251.

*Check before any result is read:* ``baseline`` and ``per_pass`` keep in the replay what
``wider_zone.csv`` and ``recent_belt.csv`` say.

*Marks, fixed before any of this was run on a test storm. In the simulations, 15 min:*

 G  Together minus baseline: the 95 % interval over the 14 storms lies above 0, the mean is at least
    0.02 of a quiet week, and on no storm together keeps less.
 K  This mean is at least 0.9 of the gain of ``per_pass`` in the replay, without a limit.
 N  At most half the switch-ons of the baseline over the 14 storms, and at most 4 a day on average
    for each spacecraft on each storm.
 S  In every simulation, also with an instant restart: nothing is observed by a payload that is off
    or restarting, in what the belt map closes or, in an alarm, in the zone; and none of the science
    is made in more danger than ``per_pass`` allows in the replay.
 C  Every simulation is at most 0.02 of the quiet week below what its payloads could make in the
    replay, and not above it. With an instant restart together keeps more than the baseline on each
    of the four storms.

    uv run python scripts/experiments/all_together.py --out <dir> --build --workers 5 [--full]
    uv run python scripts/experiments/all_together.py --out <dir> --test --workers 5 [--full]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_study as bs
import low_limit_belt as st
import lower_limits as ll
import make_belt_map as mk
import online_switching as on
import online_switching_sim as sim
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import shutdown_ceiling as ceiling
import switch_repair as sr
import wider_zone as wz
import wider_zone_full as wf
from online_switching import Rule
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BeltAtHeight,
    BeltMap,
    Field,
    geodetic,
    track_flux,
    trapped,
    weakest_at_foot,
    widened,
)
from astramesh.dynamics.radiation_belt import coordinates_in_box as coordinates

CANDIDATES = {
    "due_best": Rule(due=True, shared=True, best=True),
    "due_best, ends": Rule(due=True, shared=True, best=True, ends=True),
    "due_best, owed": Rule(due=True, shared=True, best=True, owed=True),
    "due_best, owed, 20 s early": Rule(due=True, shared=True, best=True, owed=True, early_s=20),
    "due_best, owed, 60 s early": Rule(due=True, shared=True, best=True, owed=True, early_s=60),
}
CHOSEN, BUDGET, BUDGETS = "due_best, owed, 20 s early", 4, (2, 4, 8)
RESTARTS_MIN, MARKED = (0, 15), 15
SHARE, FEWER, LARGEST_GAP = 0.9, 0.5, st.LARGEST_GAP
SIMULATED_BUILD = ("20041105", "20120121")
ALWAYS = float("inf")  # stands for "no storm": only the belt map ends a clear stretch
Array = np.ndarray
Row = dict[str, Any]


@dataclass
class BeltView(on.View):
    """What the rule may look at, with the belt. Both areas follow from the predicted track."""

    known: Array = field(default_factory=lambda: np.zeros(0))  # closed by the map, always
    wide: Array = field(default_factory=lambda: np.zeros(0))  # and by the zone, in an alarm

    def clear_runs(self, j: int, edge: float) -> tuple[list[int], list[int]]:
        if (j, edge) not in self._clear:
            n = len(self.allowed)
            shut = self.known if edge == ALWAYS else self.wide
            ok = (self.guard[:n, j] < edge) & ~shut[:n, j]
            e = np.flatnonzero(np.diff(np.concatenate(([0], ok.astype(int), [0]))))
            self._clear[j, edge] = (e[::2].tolist(), e[1::2].tolist())
        return self._clear[j, edge]

    def clear_until(self, k: int, j: int, alarm: bool, edge: float) -> int:
        return super().clear_until(k, j, True, edge if alarm else ALWAYS)

    def later_today(self, k: int, j: int, edge: float) -> list[tuple[int, int]]:
        return super().later_today(k, j, edge if self.alarm[k, j] else ALWAYS)


@dataclass
class Case:
    """One storm with one restart time: when each payload is powered and ready."""

    view: BeltView
    power: dict[str, Array]
    ready: dict[str, Array]


def areas(sc: Any) -> tuple[Array, Array]:
    """What the belt map closes and what map and zone close, with the guard time (n_t, n_sc)."""
    limits = np.array([sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(sc.lam.shape[1])])
    igrf = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    lat, lon, height = geodetic(sc.geo.r_itrs / 1e3)
    grid = BeltAtHeight.build(igrf, float(height.mean()))
    zone = trapped(*coordinates(grid, lat, lon), weakest_at_foot(igrf))
    known = track_flux(BeltMap.load(mk.OUT), igrf, sc.geo.r_itrs) >= limits
    n = int(bs.GUARD_S) // sc.step_s
    return widened(known, n), widened(known | zone, n)


def cases(sc: Any, storm: str) -> tuple[dict[int, Case], Any]:
    """By restart time, without a rule yet, and the reports between the spacecraft."""
    prot = wz.protections(sc, RESTARTS_MIN)
    known, wide = areas(sc)
    alarm = ~prot[0, "baseline"]
    shut = {"baseline": known, "per_pass": known | (wide & alarm)}
    tasks, slots = on.fixed_slots(sc)
    prio = [t.priority for t in tasks]
    keeper = int(np.argmax([sc.rp.tolerance_pfu(j) for j in range(sc.lam.shape[1])]))
    out = {}
    for m in RESTARTS_MIN:
        n = 60 * m // sc.step_s
        power = {a: ((prot[0, a] | prot[m, a]) & ~shut[a])[:-1] for a in ll.ARMS}
        ready = {a: (prot[m, a] & ~st.held(shut[a], n))[:-1] for a in ll.ARMS}
        view = BeltView(power["per_pass"], ready["per_pass"], alarm[:-1],
                        sc.seen[:-1] - sc.pp.margin_deg, sc.guard, slots, prio,
                        86400 // sc.step_s, sc.step_s, keeper, known=known, wide=wide)  # fmt: skip
        out[m] = Case(view, power, ready)
    return out, on.silence(*alarm[:-1].shape, on.LOSS, int(storm))


def decide(c: Case, m: int, name: str, budget: int, heard: Any) -> None:
    v = c.view
    power, ready, _ = on.fly(v, CANDIDATES[name], budget, 60 * m // v.step_s, heard)
    if (power & ~c.power["per_pass"]).any() or (ready & ~c.ready["per_pass"]).any():
        raise RuntimeError(f"{name}: on where per pass is off")
    c.power[f"{name}|{budget}"], c.ready[f"{name}|{budget}"] = power, ready


def in_danger(sc: Any, n: int) -> Array:
    """Protons above the limit reach the spacecraft (the truth, not known on board)."""
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    return np.stack([(flux >= sc.rp.tolerance_pfu(j) / ll.MAIN) & (sc.lam[:, j] >= sc.true)
                     for j in range(sc.lam.shape[1])], axis=1)[:n]  # fmt: skip


def switched(power: Array, per_day: int) -> list[tuple[int, int]]:
    """Spacecraft and day of every switch-on. A payload that is on at the start is free."""
    return [(j, a // per_day) for j, a, _ in on.sb.runs(power) if a > 0]


def guarded(storm: str, test: bool) -> None:
    kind = "test" if storm in rs.storms() else sr.group(storm)
    if kind != ("test" if test else "build"):
        raise PermissionError(f"{storm} belongs to the {kind} storms")


# -- the replay -------------------------------------------------------------------------------
def one(job: tuple[str, bool]) -> list[Row]:
    storm, test = job
    guarded(storm, test)
    with rg.with_recent():
        sc = ceiling.scene(storm)
    each, heard = cases(sc, storm)
    danger, rows = in_danger(sc, len(sc.t) - 1), []
    for m, c in each.items():
        for name in [CHOSEN] if test else CANDIDATES:
            for b in BUDGETS:
                decide(c, m, name, b, heard)
        quiet = on.science(np.ones_like(danger), c.view)
        for name, ready in c.ready.items():
            days = switched(c.power[name], c.view.per_day)
            rule, _, budget = name.partition("|")
            rows.append({
                "storm": storm, "warmup_s": 60 * m, "case": rule, "budget_per_day": budget,
                "quiet": quiet, "kept": on.science(ready, c.view), "switch_ons": len(days),
                "most_a_day": max((days.count(x) for x in days), default=0),
                "unprotected_hazard_s": int((ready & danger).sum()) * sc.step_s,
            })  # fmt: skip
    return rows


def problems(rows: list[Row]) -> list[str]:
    """Differences from the published replays with the belt."""
    known = {(r["storm"], r["warmup_s"], r["arm"]): r
             for name in ("wider_zone", "recent_belt") for r in rt._table(f"{name}.csv")
             if (r["zone"], r["arm"]) in (("map", "baseline"), ("alarm", "per_pass"))}  # fmt: skip
    bad = []
    for r in rows:
        if r["case"] in ll.ARMS:
            k = known[r["storm"], str(r["warmup_s"]), r["case"]]
            if (str(r["kept"]), str(r["quiet"])) != (k["best"], k["quiet_best"]):
                bad.append(f"{r} but recorded {k}")
    return bad


def summary(rows: list[Row]) -> dict[str, Any]:
    names = sorted({r["storm"] for r in rows})
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["case"], str(r["budget_per_day"])): r
          for r in rows}  # fmt: skip
    kinds = list(dict.fromkeys((r["case"], str(r["budget_per_day"])) for r in rows))
    res: dict[str, Any] = {}
    for m in RESTARTS_MIN:

        def kept(case: str, b: str, m: int = m) -> Array:
            got = [at[s, m, case, b] for s in names]
            return np.array([int(r["kept"]) / int(r["quiet"]) for r in got])

        base, full = kept("baseline", ""), kept("per_pass", "")
        for case, b in kinds:
            x, mine = kept(case, b), [at[s, m, case, b] for s in names]
            res[f"{m}|{case}|{b}"] = {
                "kept": round(float(x.mean()), 4),
                "gain": ps.interval((x - base).tolist()),
                "share_of_gain": round(on._ratio(x - base, full - base), 4),
                "storms_below_baseline": int((x < base).sum()),
                "switch_ons_per_spacecraft": round(
                    float(np.mean([int(r["switch_ons"]) for r in mine])) / 4, 1),
                "most_a_day": max(int(r["most_a_day"]) for r in mine),
            }  # fmt: skip
    return res


def chosen(res: dict[str, Any]) -> str:
    """Of the three that differ in how they treat the time without an alarm."""
    return max((c for c in CANDIDATES if "early" not in c), key=lambda c: sum(
        res[f"{m}|{c}|{b}"]["share_of_gain"] for m in RESTARTS_MIN for b in (BUDGET // 2, BUDGET)
    ))  # fmt: skip


# -- the simulations --------------------------------------------------------------------------
def full_jobs(test: bool) -> list[tuple[str, str, int, bool]]:
    if not test:
        return [(s, a, m, False) for s in SIMULATED_BUILD for m in RESTARTS_MIN
                for a in ("baseline", "together")]  # fmt: skip
    names = sorted(rs.storms())
    todo = [(s, m) for s in names for m in (MARKED,)] + [(s, 0) for s in names[:: rg.EVERY]]
    return [(s, a, m, True) for s, m in todo for a in ("baseline", "together")]


def full_one(job: tuple[str, str, int, bool]) -> Row:
    import astramesh.agents.agent as agent_module
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    storm, arm, m, test = job
    guarded(storm, test)
    zone, name = ("map", arm) if arm == "baseline" else ("alarm", f"{CHOSEN}|{BUDGET}")
    with rg.with_recent():
        sc = ceiling.scene(storm)
        raw = wf.config(storm, zone, "baseline" if arm == "baseline" else "per_pass")
        cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    each, heard = cases(sc, storm)
    c = each[m]
    if arm != "baseline":
        decide(c, m, CHOSEN, BUDGET, heard)
    ready, power = c.ready[name], c.power[name]
    original = agent_module.Supervisor
    made = sim.powered_supervisor(ready, cfg.time.clock_spec().step_ns)
    agent_module.Supervisor = made
    try:
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                     keep_trace=False)  # fmt: skip
    finally:
        agent_module.Supervisor = original
    seen = np.zeros_like(ready)
    for g in run.segments:
        seen[g.start_tick : g.stop_tick, int(g.spacecraft[2:])] = True
    danger, belt = in_danger(sc, len(ready)), run.summary["radiation_belt"]
    days = switched(power, c.view.per_day)
    allowed = c.ready["baseline" if arm == "baseline" else "per_pass"]
    ops = run.summary["operations"]
    return {
        "storm": storm, "arm": arm, "warmup_s": 60 * m, "config_hash": cfg.config_hash(),
        "quiet": on.science(np.ones_like(ready), c.view), "possible": on.science(ready, c.view),
        "utility": ops["utility"], "duplicates": ops["n_duplicates"],
        "switch_ons": len(days),
        "most_by_one": max(sum(j == q for q, _ in days) for j in range(ready.shape[1])),
        "days": round(len(ready) / c.view.per_day, 3),
        "observed_off_s": int((seen & ~ready).sum()) * sc.step_s,
        "observed_over_limit_s": sum(belt["observed_over_limit_s"].values()),
        "observed_in_alarm_zone_s":
            sum(belt["observed_in_alarm_zone_s"].values()) if zone == "alarm" else 0.0,
        "observed_in_danger_s": int((seen & danger).sum()) * sc.step_s,
        "allowed_in_danger_s": int((allowed & danger).sum()) * sc.step_s,
        "n_completed": ops["n_completed"], "n_aborted": ops["n_aborted"],
    }  # fmt: skip


def judged(full: list[Row], replay: dict[str, Any]) -> dict[str, Any]:
    at = {(r["storm"], r["arm"], int(r["warmup_s"]) // 60): r for r in full}
    names = sorted({r["storm"] for r in full if int(r["warmup_s"]) == 60 * MARKED})

    def gains(m: int, names: list[str]) -> list[float]:
        return [(int(at[s, "together", m]["utility"]) - int(at[s, "baseline", m]["utility"]))
                / int(at[s, "baseline", m]["quiet"]) for s in names]  # fmt: skip

    slow = gains(MARKED, names)
    fast = gains(0, sorted({r["storm"] for r in full if int(r["warmup_s"]) == 0}))
    gain, free = ps.interval(slow), replay[f"{MARKED}|per_pass|"]["gain"]["mean"]
    ons = {a: sum(int(at[s, a, MARKED]["switch_ons"]) for s in names)
           for a in ("baseline", "together")}  # fmt: skip
    rate = max(int(r["most_by_one"]) / float(r["days"]) for r in full if r["arm"] == "together")
    gaps = [(int(r["possible"]) - int(r["utility"])) / int(r["quiet"]) for r in full]
    clean = ("observed_off_s", "observed_over_limit_s", "observed_in_alarm_zone_s")
    return {
        "marks": {
            "G": bool(gain["ci_lo"] > 0 and gain["mean"] >= rt.USEFUL and min(slow) >= 0),
            "K": bool(gain["mean"] >= SHARE * free),
            "N": bool(ons["together"] <= FEWER * ons["baseline"] and rate <= BUDGET),
            "S": all(float(r[k]) == 0 for r in full for k in clean)
            and all(int(r["observed_in_danger_s"]) <= int(r["allowed_in_danger_s"]) for r in full),
            "C": bool(min(gaps) >= 0 and max(gaps) <= LARGEST_GAP and min(fast) > 0),
        },
        "gain": gain, "gain_by_storm": dict(zip(names, np.round(slow, 4).tolist(), strict=True)),
        "share_of_unlimited": round(gain["mean"] / free, 4),
        "gain_instant": ps.interval(fast), "switch_ons": ons,
        "most_a_day_by_one_on_average": round(rate, 2), "largest_gap": round(max(gaps), 5),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--build", action="store_true", help="the building storms")
    what.add_argument("--test", action="store_true", help="the 14 recent storms, once")
    ap.add_argument("--full", action="store_true", help="the simulations, after the replay")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the test storms are read from a clean commit only")
    kind = "test" if args.test else "build"
    args.out.mkdir(parents=True, exist_ok=True)
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    table = args.out / f"all_together_{kind}.csv"
    rows: list[Row] = []
    if args.full:
        res = summary(rg.table(table))
        for job, r, reused in run_jobs(full_one, full_jobs(args.test), args.out / "full",
                                       args.workers, prov):  # fmt: skip
            rows.append(r)
            print(*job, r["possible"], r["utility"], "(kept)" if reused else "", flush=True)
        rows.sort(key=lambda r: (r["warmup_s"], r["storm"], r["arm"]))
        ps._write(args.out / f"all_together_{kind}_full.csv", rows)
        meta = {"experiment": f"All improvements together, simulations, {kind} storms (DL-257)",
                **head, "n_runs": len(rows), **judged(rows, res)}  # fmt: skip
        (args.out / f"all_together_{kind}_full_meta.json").write_text(
            json.dumps(meta, indent=2) + "\n")  # fmt: skip
        print(json.dumps(meta, indent=2))
        return
    names = sorted(rs.storms()) if args.test else sorted(
        s for s in (*ps.storms(), *ps.storms(ps.ADDED)) if not on.is_test(s))  # fmt: skip
    bad: list[str] = []
    for (s, _), got, _ in run_jobs(one, [(s, args.test) for s in names], args.out / "replay",
                                   args.workers, prov):  # fmt: skip
        new = problems(got)
        rows, bad = rows + got, bad + new
        print(s, new[:2] or "agrees", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences: {bad[:3]}")
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["case"], str(r["budget_per_day"])))
    ps._write(table, rows)
    res = summary(rows)
    meta = {"experiment": f"All improvements together, replay, {kind} storms (DL-257)", **head,
            "n_storms": len(names), **({} if args.test else {"chosen": chosen(res)}),
            "cases": res}  # fmt: skip
    (args.out / f"all_together_{kind}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for k, x in res.items():
        print(f"{k:24}", x["kept"], x["gain"], *list(x.values())[2:])


if __name__ == "__main__":
    main()
