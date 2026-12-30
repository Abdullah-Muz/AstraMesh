"""Per-pass protection for a payload that observes all the time (DL-230)

Every science result so far counts observations of 60 s over 16 regions. Many payloads do not work
like that: a monitor or a mapper observes whenever it is on. Here the 49 past storms are counted
again for such a payload. What a payload may do does not change: the supervisor is replayed on its
recorded inputs as in ``restart_times`` (DL-202). Only what counts as science does.

*Three measures,* each as a share of what the four payloads would give with no storm:

* ``monitor``: time on, summed over the payloads. Every payload measures something of its own.
* ``team``: time with at least one payload on. The four fly 20 km apart and see the same ground, so
  one is enough. Its lead over ``monitor`` is what sharing gives over fixed equal turns.
* ``map``: cells of about 220 km below a payload that is on, each counted once a day (24 h from the
  start of the window). The poles are passed on every orbit, so this measure gives them less weight.

*Cases:* no protection but in danger (``danger_only``, no rule can keep more), the baseline and per
pass; the limits used so far and a fifth of them (20 / 20 / 10 / 40 pfu, the main case); warm-ups
of 0 to 30 min.

*Budget* (main case, instant and 15 min): the most that per pass can keep if every payload may
switch on at most 1, 2, 4, 8 or 16 times a day, counted as in ``switch_budget`` (DL-222). ``own``:
most ``monitor`` time, every payload for itself, exactly its longest stretches of each day.
``turns``: most ``team`` time, chosen for the four together by an integer program. Both know the
whole storm, so they are upper bounds for any rule.

*Checks before any result is read:* the time off of every spacecraft equals the recorded one of
``restart_times`` in every case; and a payload that is never off keeps its battery above the
reserve and fits its storage, or the question makes no sense for this spacecraft.

*Marks, fixed before the runs, for a fifth of the limits:*

 P  Per pass is worth having for ``team`` and for ``map``, with an instant restart and with 15 min:
    the 95 % interval over the storms of its gain over the baseline lies above 0 and the mean is at
    least 0.02.
 F  The result of DL-223 carries over: with 4 switch-ons a day for each payload (``own``, instant)
    at least 0.9 of the ``monitor`` gain is kept.
 C  Taking turns saves switching: with 8 switch-ons a day for each payload (``turns``, instant) at
    least 0.9 of the ``team`` gain is kept.

*Known beforehand:* the time off per storm was recorded in DL-203, so the ``monitor`` gain is
known: (313 - 137) / 768 h = +0.229 at once, +0.102 at 15 min, +0.017 at 25 min. It has no mark.
*Expected:* P is met. F fails: there are about 30 clear stretches a day and 4 of them are few. C is
met, because four payloads with 8 each have 32. The poles lose nearly everything during an alarm
with either protection.

    uv run python scripts/experiments/always_on.py --out <dir> [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import past_storms_comparison as ps
import restart_times as rt
from resumable import provenance, run_jobs
from shutdown_ceiling import replay, scene
from switch_budget import Run, runs

DIVISORS, WARMUPS_MIN = (1, ll.MAIN), (0, 5, 10, 15, 20, 25, 30)
BUDGETS, BUDGET_WARMUPS_MIN = (1, 2, 4, 8, 16), (0, 15)
MEASURES, KEEP, MARK_OWN, MARK_TURNS = ("monitor", "team", "map"), 0.9, 4, 8
CELL_DEG = 2.0
BANDS = (("0_30", 0.0, 30.0), ("30_60", 30.0, 60.0), ("60_90", 60.0, 90.0))


def cells(lat: np.ndarray, lon: np.ndarray, day: np.ndarray) -> np.ndarray:
    """A number for the cell of nearly equal area below each point, different on every day."""
    rows = round(180 / CELL_DEG)
    row = np.minimum(((lat + 90.0) / CELL_DEG).astype(int), rows - 1)
    mid = np.radians((row + 0.5) * CELL_DEG - 90.0)
    n = np.maximum(1, np.round(360.0 / CELL_DEG * np.cos(mid))).astype(int)
    col = np.minimum(((lon % 360.0) / 360.0 * n).astype(int), n - 1)
    out: np.ndarray = (day * rows + row) * round(360 / CELL_DEG) + col
    return out


def measure(on: np.ndarray, where: np.ndarray, lat: np.ndarray) -> dict[str, int]:
    """Steps and cells, for ``on``, ``where`` (cell numbers) and ``lat`` by step and payload."""
    team = on.any(axis=1)
    out = {"monitor": int(on.sum()), "team": int(team.sum()), "map": len(np.unique(where[on]))}
    for name, lo, hi in BANDS:
        inside = (np.abs(lat[:, 0]) >= lo) & (np.abs(lat[:, 0]) < hi + (hi == 90.0))
        out[f"team_{name}"] = int((team & inside).sum())
    return out


def own_choice(stretches: list[Run], budget: int, per_day: int) -> list[Run]:
    """The longest stretches of each payload and day. One that is on at the start is free."""
    out = [r for r in stretches if r[1] == 0]
    days: dict[tuple[int, int], list[Run]] = {}
    for r in stretches:
        if r[1] > 0:
            days.setdefault((r[0], r[1] // per_day), []).append(r)
    for rs in days.values():
        out += sorted(rs, key=lambda r: (r[1] - r[2], r[1]))[:budget]
    return out


def turns_choice(stretches: list[Run], budget: int, per_day: int) -> list[Run]:
    """The stretches with the most time with at least one payload on, for all payloads together."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    if not stretches:
        return []
    cuts = sorted({x for _, a, b in stretches for x in (a, b)})
    n, m = len(stretches), len(cuts) - 1  # between two cuts nothing changes
    index = {x: e for e, x in enumerate(cuts)}
    rows, cols, vals = list(range(m)), [n + e for e in range(m)], [1.0] * m
    for r, (_, a, b) in enumerate(stretches):
        span = range(index[a], index[b])
        rows += span
        cols += [r] * len(span)
        vals += [-1.0] * len(span)
    groups: dict[tuple[int, int], list[int]] = {}
    for r, (j, a, _) in enumerate(stretches):
        if a > 0:
            groups.setdefault((j, a // per_day), []).append(r)
    for q, rs in enumerate(groups.values(), m):
        rows += [q] * len(rs)
        cols += rs
        vals += [1.0] * len(rs)
    mat = coo_matrix((vals, (rows, cols)), shape=(m + len(groups), n + m)).tocsr()
    hi = [0.0] * m + [float(budget)] * len(groups)
    cost = np.concatenate((np.zeros(n), -np.diff(cuts).astype(float)))
    res = milp(cost, constraints=LinearConstraint(mat, ub=hi), bounds=Bounds(0, 1),
               integrality=np.concatenate((np.ones(n), np.zeros(m))),
               options={"mip_rel_gap": 1e-4})  # fmt: skip
    if not res.success:
        raise RuntimeError(res.message)
    return [r for r, x in zip(stretches, res.x[:n], strict=True) if x > 0.5]


def mask(stretches: list[Run], shape: tuple[int, int]) -> np.ndarray:
    on = np.zeros(shape, dtype=bool)
    for j, a, b in stretches:
        on[a:b, j] = True
    return on


def power(sc: Any) -> dict[str, float]:
    """Battery and storage of payloads that are never off."""
    from astramesh.resources.ledgers import data_volume_mb, simulate_energy

    s, n = sc.cfg.spacecraft, len(sc.t)
    low = []
    for j in range(sc.lam.shape[1]):
        e = simulate_energy(
            sunlit=sc.geo.sunlit[:, j], payload_on=np.ones(n, dtype=bool), step_s=float(sc.step_s),
            generation_w=s.solar_generation_w, bus_w=s.bus_power_w, payload_w=s.payload_power_w,
            capacity_wh=s.battery_capacity_wh, initial_fraction=s.battery_initial_fraction,
            charge_efficiency=s.charge_efficiency_fraction,
        )  # fmt: skip
        low.append(e.min_wh / s.battery_capacity_wh)
    data = data_volume_mb(n - 1, float(sc.step_s), s.payload_data_rate_kbps)
    return {"battery_min": round(min(low), 4), "battery_reserve":
            sc.cfg.operations.battery_reserve_fraction,
            "storage_used": round(data / s.storage_capacity_mb, 4)}  # fmt: skip


def one(storm: str) -> dict[str, Any]:
    from astramesh.scenarios.nominal_operations import replay_risks

    sc = scene(storm)
    n_t, n_sc = sc.lam.shape
    steps, max_age_s, per_day = n_t - 1, sc.rp.forecast_max_age_s, 86400 // sc.step_s
    r = sc.geo.r_itrs[:steps]
    lat = np.degrees(np.arcsin(r[..., 2] / np.linalg.norm(r, axis=-1)))
    lon = np.degrees(np.arctan2(r[..., 1], r[..., 0]))
    where = cells(lat, lon, (np.arange(steps) // per_day)[:, None])
    base: list[list[dict[str, float | None]]] = [[] for _ in range(n_sc)]
    for j in range(n_sc):
        for k in range(steps):
            rad, nav, orb = replay_risks(sc.cfg, sc.ser, sc.t[k], j)
            if rad is not None and sc.ahead[k, j] < sc.seen[k]:
                rad = 0.0
            made = sc.ser.issued_ns(sc.t[k])
            old = None not in (max_age_s, made) and sc.t[k] - made > max_age_s * 1e9
            base[j].append(dict.fromkeys(("radiation", "navcomms", "orbital")) if old else
                           {"radiation": rad, "navcomms": nav, "orbital": orb})  # fmt: skip
    clear = sc.guard < (sc.seen - sc.pp.margin_deg)[:, None]
    flux, rows, off = np.nan_to_num(sc.flux, nan=-1.0), [], {}

    def add(d: int, w: int, arm: str, budget: str, choice: str, on: np.ndarray) -> None:
        rows.append({"storm": storm, "divisor": d, "warmup_s": 60 * w, "arm": arm,
                     "choice": choice, "budget_per_day": budget, **measure(on, where, lat),
                     "switch_ons": sum(a > 0 for _, a, _ in runs(on))})  # fmt: skip

    add(1, 0, "quiet", "", "", np.ones((steps, n_sc), dtype=bool))
    for d in DIVISORS:
        danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / d) & (sc.lam[:, j] >= sc.true)
                           for j in range(n_sc)], axis=1)[:steps]  # fmt: skip
        add(d, 0, "danger_only", "", "", ~danger)
        for w in WARMUPS_MIN:
            own = sc.cfg.supervisor.model_copy(update={"payload_warmup_s": 60.0 * w})
            cfg = sc.cfg.model_copy(update={"supervisor": own}) if w else sc.cfg
            for arm in ll.ARMS:
                on = np.stack([replay(cfg, arm == "per_pass", [
                    {**x, "radiation": None if x["radiation"] is None else x["radiation"] * d}
                    for x in base[j]], clear[:, j]) for j in range(n_sc)], axis=1)  # fmt: skip
                off[f"{d} {60 * w} {arm}"] = [float(x) * sc.step_s for x in (~on).sum(axis=0)]
                add(d, w, arm, "", "", on)
                if arm != "per_pass" or d != ll.MAIN or w not in BUDGET_WARMUPS_MIN:
                    continue
                for b in BUDGETS:
                    for name, choose in (("own", own_choice), ("turns", turns_choice)):
                        got = mask(choose(runs(on), b, per_day), on.shape)
                        add(d, w, arm, str(b), name, got)
    return {"rows": rows, "off_s": off, "power": power(sc)}


def problems(storm: str, got: dict[str, Any]) -> list[str]:
    """Differences from the recorded time off, and payloads that could not be on all the time."""
    bad = []
    for r in rt._table("restart_times.csv"):
        key = f"{r['divisor']} {r['warmup_s']} {r['arm']}"
        if r["storm"] == storm and key in got["off_s"]:
            want = list(json.loads(r["protected_s"]).values())
            if want != got["off_s"][key]:
                bad.append(f"{storm} {key}: off {got['off_s'][key]} but recorded {want}")
    p = got["power"]
    if p["battery_min"] < p["battery_reserve"] or p["storage_used"] > 1:
        bad.append(f"{storm}: a payload cannot be on all the time: {p}")
    return bad


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"], r["choice"],
           str(r["budget_per_day"])): r for r in rows}  # fmt: skip
    names = sorted({r["storm"] for r in rows})
    quiet = {s: at[s, 1, 0, "quiet", "", ""] for s in names}

    def kept(what: str, *case: Any) -> list[float]:
        return [int(at[s, *case][what]) / int(quiet[s][what]) for s in names]

    def gain(what: str, new: tuple[Any, ...], old: tuple[Any, ...]) -> dict[str, Any]:
        diff = [x - y for x, y in zip(kept(what, *new), kept(what, *old), strict=True)]
        g = ps.interval(diff)
        return {**g, "worse": sum(x < 0 for x in diff),
                "useful": bool(g["ci_lo"] > 0 and np.mean(diff) >= rt.USEFUL)}  # fmt: skip

    def mean(what: str, *case: Any) -> float:
        return round(float(np.mean(kept(what, *case))), 4)

    res: dict[str, Any] = {}
    for d in DIVISORS:
        by: dict[str, Any] = {}
        for w in WARMUPS_MIN:
            b, p = (d, w, "baseline", "", ""), (d, w, "per_pass", "", "")
            by[str(w)] = {m: {"baseline": mean(m, *b), "per_pass": mean(m, *p),
                              "gain": gain(m, p, b)} for m in MEASURES}  # fmt: skip
            by[str(w)]["switch_ons_per_spacecraft"] = {
                a: round(float(np.mean([int(at[s, d, w, a, "", ""]["switch_ons"])
                                        for s in names])) / 4, 1) for a in ll.ARMS}  # fmt: skip
        lat = {n: {a: mean(f"team_{n}", d, 0, a, "", "") for a in ("danger_only", *ll.ARMS)}
               for n, _, _ in BANDS}  # fmt: skip
        longest: dict[str, int | None] = {}
        for m in MEASURES:
            longest[m] = None
            for w in WARMUPS_MIN:  # up to the first that is not worth having
                if not by[str(w)][m]["gain"]["useful"]:
                    break
                longest[m] = w
        lead = [x - y for x, y in zip(kept("team", d, 0, "baseline", "", ""),
                                      kept("monitor", d, 0, "baseline", "", ""),
                                      strict=True)]  # fmt: skip
        res[str(d)] = {
            "danger_only": {m: mean(m, d, 0, "danger_only", "", "") for m in MEASURES},
            "by_warmup_min": by, "longest_useful_warmup_min": longest, "team_by_latitude": lat,
            "lead_of_sharing_baseline": ps.interval(lead),
        }  # fmt: skip
    budget: dict[str, Any] = {}
    for w in BUDGET_WARMUPS_MIN:
        for name, m in (("own", "monitor"), ("turns", "team")):
            old = (ll.MAIN, w, "baseline", "", "")
            full = gain(m, (ll.MAIN, w, "per_pass", "", ""), old)["mean"]
            case: dict[str, Any] = {}
            for most in BUDGETS:
                g = gain(m, (ll.MAIN, w, "per_pass", name, str(most)), old)
                case[str(most)] = {"gain": g, "share_of_gain": round(g["mean"] / full, 3)}
            budget[f"{name}_{w}"] = case
    main_case = res[str(ll.MAIN)]["by_warmup_min"]
    return {
        "by_divisor": res, "budget": budget,
        "P": all(main_case[w][m]["gain"]["useful"] for w in ("0", "15") for m in ("team", "map")),
        "F": budget["own_0"][str(MARK_OWN)]["share_of_gain"] >= KEEP,
        "C": budget["turns_0"][str(MARK_TURNS)]["share_of_gain"] >= KEEP,
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="only compare with the recorded results")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    rows: list[dict[str, Any]] = []
    bad: list[str] = []
    supply = []
    for s, got, reused in run_jobs(one, names, args.out / "replay", args.workers, prov):
        rows += got["rows"]
        supply.append(got["power"])
        new = problems(s, got)
        bad += new
        print(s, new or "agrees", got["power"], "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} problems: {bad[:3]}")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["divisor"], r["warmup_s"], r["arm"], r["choice"],
                             int(r["budget_per_day"] or 0)))  # fmt: skip
    ps._write(args.out / "always_on.csv", rows)
    meta = {"experiment": "A payload that observes all the time (DL-230)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "battery_min": min(p["battery_min"] for p in supply),
            "storage_used_max": max(p["storage_used"] for p in supply),
            **summarize(rows)}  # fmt: skip
    (args.out / "always_on_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
