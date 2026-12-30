"""Do repaired switching rules, and turns fixed in advance, hold on new storms? (DL-246, part B)

``online_switching`` (DL-238) failed one mark: with half the switch-ons and a restart of 15 min.
On the storms that caused it an alarm ended, came back and ended again on the same day, and no
switch-on was left for the last end. The rules also need contact between the satellites; turns fixed
in advance (``online_switching_fallback``) did well without it, on building storms only.

*The repair,* one change to both rules (``Rule.ends``): when no alarm is up, a payload is always
switched on, if need be with a switch-on of the next day. That day then has one less, and a debt is
carried on until it is paid. So a single day may have more switch-ons than the budget, and what is
owed when the storm is over is never paid back; both are reported. The conventional shutdown makes
this switch-on too, and it is the one that is worth most.
**By construction no storm can then fall below the baseline;** this is checked, but it is no mark.

*Chosen* on the 28 building storms (even years, 1998 - 2014) among five repairs: ``CANDIDATES``. The
measure was that of DL-235: the sum of the shares of the gain at the full budget and at half of it,
over both restart times.

*Tested once* (``--test``) on 76 storms on which no switching rule has run: the 14 of 2023 - 2026
(``recent``) and the 62 below 100 pfu of ``small_storms`` (``small``), all with a fifth of the
limits. The 21 test storms of DL-235 suggested the repair, so they cannot test it: refused.

*Compared with* the choice with hindsight of ``switch_budget`` and ``always_on``, which keeps to the
budget on every day and does not borrow.

*Marks, fixed before any switching rule ran on these storms. Full budget: 4 a day for few targets, 8
each for four in turns; half: 2 and 4. Each must hold for both rules, instant and with 15 min. L and
T must hold on all 76 storms together and on the 14 recent ones alone.*

 L  With half the budget the repaired rule keeps at least 0.9 of the hindsight gain.
 P  With half the budget it keeps, on the mean of the 76 storms, no less than the rule of DL-235.
 H  With the full budget it keeps at least 0.95 of the hindsight gain, and on every storm at most
    0.01 of the quiet week less than hindsight.
 T  Fixed turns, without any contact and with the full budget: at least 0.95 of the hindsight gain.

    uv run python scripts/experiments/switch_repair.py --out <dir> --build --workers 4
    uv run python scripts/experiments/switch_repair.py --out <dir> --test --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import always_on as ao
import lower_limits as ll
import online_switching as on
import online_switching_fallback as fb
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import switch_budget as sb
from online_switching import Rule
from resumable import provenance, run_jobs

SCIENCE, TEAM = on.RULES["due_best"], on.RULES["turns_keep"]
CANDIDATES: dict[str, dict[str, Rule]] = {
    "science": {
        "due_best": SCIENCE,
        "due_best, 1 kept": Rule(due=True, shared=True, best=True, keep=True),
        "due_best, ends": Rule(due=True, shared=True, best=True, ends=True),
    },
    "team": {
        "turns_keep": TEAM,
        "turns_keep, 2 kept": Rule(shared=True, keep=True, reserve=2),
        "turns, ends": Rule(shared=True, ends=True),
        "turns_keep, ends": Rule(shared=True, keep=True, ends=True),
        "turns_best, ends": Rule(shared=True, best=True, ends=True),
    },
}
REPAIRED = {"science": "due_best, ends", "team": "turns_keep, ends"}
KEEP_HALF, KEEP, STORM_LOSS = 0.9, 0.95, 0.01
Row = dict[str, Any]


def group(storm: str) -> str:
    if storm in rs.storms():
        return "recent"
    if storm in ps.storms(ps.SMALL):
        return "small"
    if on.is_test(storm):
        raise PermissionError(f"{storm} suggested the repair and cannot test it")
    return "build"


def one(job: tuple[str, bool]) -> list[Row]:
    storm, test = job
    kind = group(storm)
    if (kind != "build") != test:
        raise PermissionError(f"{storm} is a {'building' if test else 'test'} storm")
    with rg.with_recent():
        sc = on.scene(storm)
        may = {(a, w): sb.payload_on(storm, a, w, sc)[1]
               for a in ll.ARMS for w in on.WARMUPS_MIN}  # fmt: skip
    steps, n = may["per_pass", 0].shape
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / ll.MAIN) & (sc.lam[:, j] >= sc.true)
                       for j in range(n)], axis=1)[:steps]  # fmt: skip
    heard = on.silence(steps, n, on.LOSS, int(storm))
    rows: list[Row] = []

    def add(w: int, m: str, case: str, budget: int | str, ready: np.ndarray, power: np.ndarray,
            ) -> None:  # fmt: skip
        paid = [(j, a // v.per_day) for j, a, _ in sb.runs(power) if a > 0]
        rows.append({
            "storm": storm, "set": kind, "warmup_s": 60 * w, "measure": m, "case": case,
            "budget_per_day": budget,
            "kept": on.science(ready, v) if m == "science" else int(ready.any(axis=1).sum()),
            "switch_ons": len(paid), "most_a_day": max((paid.count(x) for x in paid), default=0),
            "unprotected_hazard_s": int((ready & danger).sum()) * sc.step_s,
        })  # fmt: skip

    for w in on.WARMUPS_MIN:
        v, use = on.view(sc, may, w), may["per_pass", w]
        base = may["baseline", w]
        stretches = sb.runs(use)
        where = sb.holders(stretches, v.slots)
        turns = fb.fixed_turns(v)
        for m, rules in CANDIDATES.items():
            every = np.ones((steps, n), dtype=bool)
            for case, x in (("quiet", every), ("baseline", base), ("per_pass", use)):
                add(w, m, case, "", x, x)
            for b in (on.MARKED[m] // 2, on.MARKED[m]):
                if m == "science":
                    kept, count = sb.choose(stretches, where, v.prio, b, v.per_day)
                    rows.append({**rows[-1], "case": "hindsight", "budget_per_day": b, "kept": kept,
                                 "switch_ons": count, "most_a_day": "",
                                 "unprotected_hazard_s": ""})  # fmt: skip
                else:
                    best = ao.mask(ao.turns_choice(stretches, b, v.per_day), use.shape)
                    add(w, m, "hindsight", b, best, best)
                for name, rule in rules.items():
                    if test and name not in (REPAIRED[m], on.CHOSEN[m]):
                        continue
                    power, ready, _ = on.fly(v, rule, b, 60 * w // sc.step_s, heard)
                    if (power & ~v.allowed).any() or (ready & ~use).any():
                        raise RuntimeError(f"{storm} {name}: on where today's rule is off")
                    if rule.ends and (base & ~ready).any():
                        raise RuntimeError(f"{storm} {name}: off where the baseline is on")
                    add(w, m, name, b, ready, power)
                power, ready, _ = on.fly(turns, on.RULES[fb.CASES[m]], b, 60 * w // sc.step_s)
                if (power & ~v.allowed).any() or (ready & ~use).any():
                    raise RuntimeError(f"{storm}: fixed turns on where today's rule is off")
                add(w, m, "fixed turns", b, ready, power)
    return rows


def problems(rows: list[Row]) -> list[str]:
    """Differences from the published tables, and storms on which a rule is less safe."""
    want: dict[Any, int] = {}
    for r in rt._table("online_switching_build.csv"):
        for m, name in on.CHOSEN.items():
            if r["rule"] in (*ll.ARMS, name) and r["report_loss"] in ("", str(on.LOSS)):
                want[r["storm"], r["warmup_s"], m, r["rule"], r["budget_per_day"]] = int(r[m])
    for r in rt._table("online_switching_fallback.csv"):
        want[r["storm"], r["warmup_s"], r["measure"], "fixed turns",
             r["budget_per_day"]] = int(r["kept"])  # fmt: skip
    arms, most = on.recorded()
    for (s, w, b), kept in most.items():
        for m in kept:
            want[s, str(w), m, "hindsight", b] = kept[m]
    for r in rt._table("small_storms.csv"):
        for case, x in ((r["arm"], r["best"]), ("quiet", r["quiet_best"])):
            want[r["storm"], r["warmup_s"], "science", case, ""] = int(x)
    limit = {(r["storm"], r["warmup_s"]): r["unprotected_hazard_s"] for r in rows
             if r["case"] == "per_pass"}  # fmt: skip
    bad = []
    for r in rows:
        key = (r["storm"], str(r["warmup_s"]), r["measure"], r["case"], str(r["budget_per_day"]))
        if r["case"] == "quiet":
            known = arms.get((r["storm"], "quiet"), {}).get(r["measure"], want.get(key))
        else:
            known = want.get(key)
        if known is not None and known != r["kept"]:
            bad.append(f"{key}: {r['kept']} but recorded {known}")
        if r["case"] not in ("quiet", "baseline", "hindsight") and (
                r["unprotected_hazard_s"] > limit[r["storm"], r["warmup_s"]]):  # fmt: skip
            bad.append(f"{key}: more unprotected hazard")
    return bad


def shares(rows: list[Row]) -> dict[str, Any]:
    """By measure, restart time and budget, for the storms in ``rows``."""
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["measure"], r["case"], str(r["budget_per_day"])):
          r for r in rows}  # fmt: skip
    names, res = sorted({r["storm"] for r in rows}), {}
    draws = np.random.default_rng(246).integers(0, len(names), (10_000, len(names)))
    for m in CANDIDATES:
        for w in on.WARMUPS_MIN:

            def kept(case: str, b: str = "", m: str = m, w: int = w) -> np.ndarray:
                x = [int(at[s, w, m, case, b]["kept"]) / int(at[s, w, m, "quiet", ""]["kept"])
                     for s in names]  # fmt: skip
                return np.array(x)

            base, full = kept("baseline"), kept("per_pass")
            for b in (on.MARKED[m] // 2, on.MARKED[m]):
                top, case = kept("hindsight", str(b)), {}
                here = [c for c in (*CANDIDATES[m], "fixed turns")
                        if (names[0], w, m, c, str(b)) in at]  # fmt: skip
                old = kept(on.CHOSEN[m], str(b))
                for c in here:
                    x, mine = kept(c, str(b)), [at[s, w, m, c, str(b)] for s in names]
                    with np.errstate(invalid="ignore", divide="ignore"):
                        boot = (x - base)[draws].sum(axis=1) / (top - base)[draws].sum(axis=1)
                    lo, hi = np.nanpercentile(boot, (2.5, 97.5))
                    case[c] = {
                        "share_of_hindsight": round(on._ratio(x - base, top - base), 4),
                        "share_95": [round(float(lo), 3), round(float(hi), 3)],
                        "share_of_gain": round(on._ratio(x - base, full - base), 4),
                        "worst_storm_below_hindsight": round(float((top - x).max()), 4),
                        "storms_below_baseline": int((x < base).sum()),
                        "minus_dl235": ps.interval((x - old).tolist()),
                        "switch_ons_per_spacecraft": round(
                            float(np.mean([int(r["switch_ons"]) for r in mine])) / 4, 1),
                        "most_a_day": max(int(r["most_a_day"]) for r in mine),
                    }  # fmt: skip
                res[f"{m}|{w}|{b}"] = {
                    "gain": ps.interval((full - base).tolist()),
                    "hindsight_share_of_gain": round(on._ratio(top - base, full - base), 4),
                    **case,
                }
    return res


def marks(every: dict[str, Any], recent: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for m, name in REPAIRED.items():
        for w in on.WARMUPS_MIN:
            half, full = (f"{m}|{w}|{b}" for b in (on.MARKED[m] // 2, on.MARKED[m]))
            x = every[full][name]
            out[f"{m}|{w}"] = {
                "L": all(g[half][name]["share_of_hindsight"] >= KEEP_HALF for g in (every, recent)),
                "P": every[half][name]["minus_dl235"]["mean"] >= 0,
                "H": x["share_of_hindsight"] >= KEEP
                and x["worst_storm_below_hindsight"] <= STORM_LOSS,
                "T": all(g[full]["fixed turns"]["share_of_hindsight"] >= KEEP
                         for g in (every, recent)),
            }  # fmt: skip
    return {**{k: all(v[k] for v in out.values()) for k in "LPHT"}, "by_case": out}


def best(cases: dict[str, Any]) -> dict[str, str]:
    """The candidate with the largest sum of the shares of the gain, for each kind of payload."""
    total = {m: {c: sum(v[c]["share_of_gain"] for k, v in cases.items() if k.startswith(m))
                 for c in rules} for m, rules in CANDIDATES.items()}  # fmt: skip
    return {m: max(x, key=lambda c: x[c]) for m, x in total.items()}


def summarize(rows: list[Row]) -> dict[str, Any]:
    every = shares(rows)
    if {r["set"] for r in rows} == {"build"}:
        return {"chosen": best(every), "build": every}
    recent, small = (shares([r for r in rows if r["set"] == g]) for g in ("recent", "small"))
    return {"marks": marks(every, recent), "all": every, "recent": recent, "small": small}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--build", action="store_true", help="the 28 building storms")
    what.add_argument("--test", action="store_true", help="the 76 new ones: once, at the end")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the test storms are read from a clean commit only")
    names = sorted([*rs.storms(), *ps.storms(ps.SMALL)] if args.test else [
        s for s in (*ps.storms(), *ps.storms(ps.ADDED)) if not on.is_test(s)])  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []
    bad: list[str] = []
    jobs = [(s, args.test) for s in names]
    for (s, _), got, reused in run_jobs(one, jobs, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} problems: {bad[:3]}")
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["measure"], r["case"],
                             str(r["budget_per_day"])))  # fmt: skip
    kind = "test" if args.test else "build"
    ps._write(args.out / f"switch_repair_{kind}.csv", rows)
    meta = {"experiment": f"A repair of the switching rules, and fixed turns, {kind} (DL-246)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            **summarize(rows)}  # fmt: skip
    (args.out / f"switch_repair_{kind}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
