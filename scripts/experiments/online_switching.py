"""How much do few switch-ons keep if a satellite must choose them as it flies? (DL-235)

Per-pass protection switches a payload on about 99 times per storm with a fifth of the limits. Two
results say that far fewer would do, and both choose with the whole storm known: DL-223 (at most 4 a
day keep all science of a payload with 16 targets) and DL-231 (four satellites in turns, at most 8 a
day each, keep 99.8 % of the gain in team coverage). Here the choice is made step by step, by rules
that a satellite could run on board.

*What a rule knows at a step* (``View`` and the reports of the peers):

* its own and its peers' predicted tracks and observation times, which orbit prediction gives;
* the present edge of the danger zone, from the newest magnetic reading (5 to 10 min old), assumed
  to stay as it is, and whether its own storm alarm is up, which follows from the flux forecast
  with the same delay;
* from each peer's newest report: powered or not and since when, its alarm, and its switch-ons left
  today. Every spacecraft reports at every step (10 s). A report is used from the next step on, 1 %
  are lost as in the simulator, and one older than 60 s no longer counts (DL-040).

*What a rule may do:* power an unpowered payload where today's per-pass rule would power it. Once
powered, the payload stays so until that rule takes the power away. So a rule can only keep a
payload off longer, and safety cannot get worse. The script stops if it does. A switch-on counts
when the power comes on, also if the warm-up is then broken off, which is stricter than in
``switch_budget``. As there, a payload that is on at the start is free and a day is 24 h from there.

*Rules.* ``naive``, for both kinds of payload: every chance is taken until the day's are gone.

Few targets, science as in ``switch_budget``:

* ``due``: only for an observation, as late as the warm-up allows, if the track is predicted clear
  until its end.
* ``due_shared``: the same, but not for an observation that a powered peer will make. The one with
  the most switch-ons left goes first; each next one waits 30 s more.
* ``due_best`` (**chosen**): also only if the more valuable stretches predicted for the rest of the
  day are fewer than the switch-ons that the team has left.

Always observing, time with at least one of the four on (``team``):

* ``turns``: only if no peer is powered, in the same order, and for at least 5 min of observing.
* ``turns_keep`` (**chosen**): also, the spacecraft with the highest limit, whose alarm ends first,
  keeps its last switch-on of the day until the alarm is over or no clear stretch is left that day.
* ``turns_best``: also only if the longer stretches predicted for the rest of the day are fewer than
  the switch-ons that the team has left.

Always observing, every payload for itself (``monitor``), reported only: ``own_keep`` keeps the last
one back in every payload, ``own_best`` also waits for the longest stretches.

*Ceiling:* the recorded choices of ``switch_budget`` and ``always_on``, which know the whole storm.
"Hindsight" below is their gain over the baseline.

*Storms:* rules were made and chosen on the 28 large storms of even years (``--build``), the split
of ``real_field_map`` (DL-224). The 21 of odd years are the test (``--test``). The script refuses
them without that flag, and from a tree with changes. All 49 have been used before.

*Check before any result is read:* the baseline and today's rule keep what the published tables
say, and ``naive`` without a budget is today's rule at every step.

*Marks, on the test storms, for* ``due_best`` *with 4 switch-ons a day and* ``turns_keep`` *with 8,
the budgets of DL-223 and DL-231. Each must hold for both, instant and with 15 min:*

 H  The rule keeps at least 0.95 of the hindsight gain.
 E  On every storm it keeps at most 0.01 of the quiet week less than hindsight.
 L  With half the budget it still keeps at least 0.9 of the hindsight gain with that budget, and on
    no storm less than the baseline.
 R  With 30 % of the reports lost it keeps at least 0.95 of the hindsight gain.

    uv run python scripts/experiments/online_switching.py --out <dir> --build --workers 3
    uv run python scripts/experiments/online_switching.py --out <dir> --test --workers 3
"""

from __future__ import annotations

import argparse
import json
import sys
from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from typing import Any, Protocol

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import always_on as ao
import lower_limits as ll
import past_storms_comparison as ps
import restart_times as rt
import switch_budget as sb
from resumable import provenance, run_jobs
from shutdown_ceiling import Slot, fixed_slots, scene

WARMUPS_MIN, BUDGETS = (0, 15), (1, 2, 4, 8, 16)
TURN_WAIT_S, LEAST_USE_S, EXPIRY_S = 30, 300, 60


@dataclass(frozen=True)
class Rule:
    due: bool = False  # only for an observation that is due
    shared: bool = False  # not if a peer does it
    keep: bool = False  # the last one of the day is for the end of the alarm
    best: bool = False  # only if few better stretches are still to come today
    # added for ``switch_repair`` (DL-246), not used by the rules below:
    reserve: int = 1  # how many ``keep`` holds back
    ends: bool = False  # always on when no alarm is up, if need be with a switch-on of tomorrow
    # added for ``all_together`` (DL-257), where the belt switches payloads off without an alarm:
    owed: bool = False  # without an alarm any due observation counts, if need be the same way
    early_s: int = 0  # ready this much before an observation, to have time to claim it


RULES = {
    "naive": Rule(),
    "due": Rule(due=True),
    "due_shared": Rule(due=True, shared=True),
    "due_best": Rule(due=True, shared=True, best=True),
    "own_keep": Rule(keep=True),
    "own_best": Rule(keep=True, best=True),
    "turns": Rule(shared=True),
    "turns_keep": Rule(shared=True, keep=True),
    "turns_best": Rule(shared=True, keep=True, best=True),
}
CHOSEN = {"science": "due_best", "team": "turns_keep"}
MARKED = {"science": 4, "team": 8}  # switch-ons a day, as in DL-223 and DL-231
LOSS, STRESS = 0.01, 0.3  # of the reports between spacecraft: the simulator's, and a poor link
LOSSES = (LOSS, STRESS, 1.0)
KEEP, STORM_LOSS, KEEP_HALF = 0.95, 0.01, 0.9
# what each rule is for: science of few targets, time on, time with at least one on
USES = {
    "science": ("naive", "due", "due_shared", "due_best"),
    "monitor": ("naive", "own_keep", "own_best"),
    "team": ("naive", "turns", "turns_keep", "turns_best"),
}


@dataclass
class View:
    """What a rule may look at. Rows of ``allowed``, ``use``, ``alarm`` and ``edge`` after the
    present step are the future and are never read; ``guard`` and ``slots`` follow from the
    predicted track."""

    allowed: np.ndarray  # today's per-pass rule: may be powered, by step and spacecraft
    use: np.ndarray  # today's per-pass rule with this warm-up: may observe
    alarm: np.ndarray  # the storm alarm is up
    edge: np.ndarray  # the track is clear below this invariant latitude, from the newest reading
    guard: np.ndarray  # highest invariant latitude of the track within the guard time
    slots: list[list[Slot]]  # (task, first step, end) by spacecraft
    prio: list[int]
    per_day: int
    step_s: int
    keeper: int  # the spacecraft with the highest limit, whose alarm ends first
    _clear: dict[tuple[int, float], tuple[list[int], list[int]]] = field(default_factory=dict)

    def clear_runs(self, j: int, edge: float) -> tuple[list[int], list[int]]:
        """Starts and ends of all stretches of the track that are clear with this edge."""
        if (j, edge) not in self._clear:
            ok = self.guard[: len(self.allowed), j] < edge
            e = np.flatnonzero(np.diff(np.concatenate(([0], ok.astype(int), [0]))))
            self._clear[j, edge] = (e[::2].tolist(), e[1::2].tolist())
        return self._clear[j, edge]

    def clear_until(self, k: int, j: int, alarm: bool, edge: float) -> int:
        """Predicted end of the present stretch. Without an alarm none is in sight."""
        if not alarm:
            return len(self.allowed)
        starts, ends = self.clear_runs(j, edge)
        r = bisect_left(ends, k + 1)
        return ends[r] if r < len(ends) and starts[r] <= k else k

    def later_today(self, k: int, j: int, edge: float) -> list[tuple[int, int]]:
        """Predicted clear stretches that begin after ``k`` and before the day ends."""
        starts, ends = self.clear_runs(j, edge)
        a = bisect_left(starts, k + 1)
        b = bisect_left(starts, (k // self.per_day + 1) * self.per_day)
        return list(zip(starts[a:b], ends[a:b], strict=True))


def silence(steps: int, n: int, loss: float, seed: int) -> np.ndarray:
    """By step, receiver and sender: the newest step whose report has arrived, or -1. Every
    spacecraft reports at every step and each report is lost with this probability."""
    got = np.random.default_rng([235, seed]).random((steps, n, n)) >= loss
    at = np.where(got, np.arange(steps, dtype=np.int32)[:, None, None], np.int32(-1))
    out: np.ndarray = np.maximum.accumulate(at, axis=0)
    return out


class Gate(Protocol):
    """A spacecraft's own check of its payload (``payload_check``, DL-270)."""

    def holds(self, j: int, k: int, since: int | None) -> bool:
        """``j`` keeps its payload off at step ``k``, whatever the rule says."""

    def trusted(self, j: int) -> bool:
        """``j`` tells the others when its payload is on. Else it reports it as off."""


def fly(v: View, rule: Rule, budget: int | None, warmup: int, heard: np.ndarray | None = None,
        gate: Gate | None = None) -> tuple[np.ndarray, np.ndarray, int]:  # fmt: skip
    """Steps with the payload powered and with it ready to observe, and the switch-ons, from
    decisions made in order. ``warmup`` in steps, ``heard`` from ``silence`` (default: every
    report arrives)."""
    steps, n = v.allowed.shape
    wait, least = TURN_WAIT_S // v.step_s, LEAST_USE_S // v.step_s
    expiry = EXPIRY_S // v.step_s
    lead = (wait * (n - 1) if rule.shared else 0) + rule.early_s // v.step_s
    first = [[a for _, a, _ in own] for own in v.slots]
    where: dict[int, dict[int, Slot]] = {}
    for j, own in enumerate(v.slots):
        for x in own:
            where.setdefault(x[0], {})[j] = x
    may = v.allowed.tolist()
    left = [steps + 1 if budget is None else budget] * n
    since: list[int | None] = [-warmup if may[0][j] else None for j in range(n)]
    free: list[int | None] = [None] * n  # it could go since then, but for the order
    reports: list[tuple[list[int | None], list[int]]] = []  # powered since, switch-ons left
    power, count = np.zeros((steps, n), dtype=bool), 0

    def told(j: int, q: int, k: int) -> tuple[int | None, int, bool]:
        """What ``j`` knows of ``q``: powered since, switch-ons left, alarm. Old news expires."""
        h = k - 1 if heard is None or k == 0 else int(heard[k - 1, j, q])
        if h < 0 or k - h > expiry:
            return None, 0, False
        return reports[h][0][q], reports[h][1][q], bool(v.alarm[h, q])

    def open_tasks(j: int, k: int, end: int, peers: list[tuple[int, int, int]]) -> list[Slot]:
        """Observations of ``j`` that begin once it is ready, fit before ``end``, and that no
        powered peer (spacecraft, ready from, predicted end) will make."""
        out = []
        for x in v.slots[j][bisect_left(first[j], k + warmup) :]:
            if x[1] >= end:
                break
            theirs = where[x[0]]
            if x[2] <= end and not any(q in theirs and a <= theirs[q][1] and theirs[q][2] <= b
                                       for q, a, b in peers):  # fmt: skip
                out.append(x)
        return out

    def turn(j: int, k: int) -> int | None:
        """How many peers go first if ``j`` should switch on now; None if it should not."""
        edge, alarm = float(v.edge[k]), bool(v.alarm[k, j])
        if rule.due:
            at = bisect_left(first[j], k + warmup)
            if at == len(first[j]) or first[j][at] - warmup - lead > k:
                return None
        end = v.clear_until(k, j, alarm, edge)
        news = {q: told(j, q, k) for q in range(n) if q != j} if rule.shared else {}
        peers = [(q, s + warmup, v.clear_until(k, q, a, edge)) for q, (s, _, a) in news.items()
                 if s is not None]  # fmt: skip
        tasks: list[Slot] = []
        if rule.due:
            tasks = open_tasks(j, k, end, peers)
            if not tasks or tasks[0][1] - warmup - lead > k:
                return None
        elif rule.shared and (peers or end - k - warmup < least):
            return None
        held = rule.keep and alarm and (not rule.shared or j == v.keeper)
        best = rule.best and (alarm or not rule.owed)
        later = v.later_today(k, j, edge) if held or best else []
        if held and left[j] <= rule.reserve and later:
            return None
        if best:
            pool = left[j] + sum(max(x, 0) for _, x, _ in news.values()) - rule.keep * rule.reserve
            if rule.due:
                worth = sum(v.prio[i] for i, _, _ in tasks)
                others = [sum(v.prio[i] for i, _, _ in open_tasks(j, a, b, peers))
                          for a, b in later]  # fmt: skip
            else:
                worth, others = end - k - warmup, [b - a - warmup for a, b in later]
            if sum(x > worth for x in others) >= max(pool, 1):
                return None
        return sum(x > left[j] or (x == left[j] and q < j)
                   for q, (_, x, _) in news.items() if x > 0)  # fmt: skip

    shut = [False] * n  # by the gate
    for k in range(steps):
        if k and k % v.per_day == 0 and budget is not None:
            left = [budget + min(x, 0) for x in left]  # less what was borrowed
        for j in range(n):
            if gate is not None:
                shut[j] = gate.holds(j, k, since[j])
            if not may[k][j] or shut[j]:
                since[j] = free[j] = None
            elif rule.ends and since[j] is None and not v.alarm[k, j]:
                since[j], free[j] = k, None
                left[j] -= 1
                count += 1
            elif since[j] is None and (left[j] > 0 or (rule.owed and not v.alarm[k, j])):
                ahead = 0 if rule == RULES["naive"] else turn(j, k)
                if ahead is None:
                    free[j] = None
                    continue
                start = free[j]
                if start is None:
                    start = free[j] = k
                if k >= start + wait * ahead:
                    since[j], free[j] = k, None
                    left[j] -= 1
                    count += 1
        power[k] = [s is not None for s in since]
        if gate is None:
            reports.append((list(since), list(left)))
        else:
            reports.append(([x if gate.trusted(j) else None for j, x in enumerate(since)],
                            [0 if shut[j] else x for j, x in enumerate(left)]))  # fmt: skip
    ready = power.copy()
    for j, a, b in sb.runs(power):
        if a > 0:
            ready[a : min(b, a + warmup), j] = False
    return power, ready & v.use, count


# -- jobs -------------------------------------------------------------------------------------
def is_test(storm: str) -> bool:
    """The large storms of odd years (the split of ``real_field_map``, DL-224)."""
    return int(storm[:4]) % 2 == 1


def view(sc: Any, may: dict[tuple[str, int], np.ndarray], warmup_min: int) -> View:
    """The power is allowed where today's rule has the payload on with this warm-up, or with none:
    the difference is the warm-up on a clear track or at the end of an alarm."""
    tasks, slots = fixed_slots(sc)
    use = may["per_pass", warmup_min]
    allowed = may["per_pass", 0] | use
    edge = sc.seen[: len(allowed)] - sc.pp.margin_deg
    return View(allowed, use, ~may["baseline", 0], edge, sc.guard, slots,
                [t.priority for t in tasks], 86400 // sc.step_s, sc.step_s,
                int(np.argmax([sc.rp.tolerance_pfu(j) for j in range(use.shape[1])])))  # fmt: skip


def science(ready: np.ndarray, v: View) -> int:
    return sum(v.prio[i] for i in sb.holders(sb.runs(ready), v.slots))


def one(job: tuple[str, bool]) -> list[dict[str, Any]]:
    storm, allow_test = job
    if is_test(storm) and not allow_test:
        raise PermissionError(f"{storm} is a test storm: only with --test")
    sc = scene(storm)
    may = {(arm, w): sb.payload_on(storm, arm, w, sc)[1]
           for arm in ll.ARMS for w in WARMUPS_MIN}  # fmt: skip
    views = {w: view(sc, may, w) for w in WARMUPS_MIN}
    steps, n = may["per_pass", 0].shape
    r = sc.geo.r_itrs[:steps]
    lat = np.degrees(np.arcsin(r[..., 2] / np.linalg.norm(r, axis=-1)))
    where = ao.cells(lat, np.degrees(np.arctan2(r[..., 1], r[..., 0])),
                     (np.arange(steps) * sc.step_s // 86400)[:, None])  # fmt: skip
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / ll.MAIN) & (sc.lam[:, j] >= sc.true)
                       for j in range(n)], axis=1)[:steps]  # fmt: skip
    heard = {x: silence(steps, n, x, int(storm)) for x in LOSSES}
    rows = []

    def add(w: int, rule: str, budget: str, loss: str, ready: np.ndarray, count: int) -> None:
        got = ao.measure(ready, where, lat)
        rows.append({"storm": storm, "warmup_s": 60 * w, "rule": rule, "budget_per_day": budget,
                     "report_loss": loss,
                     "science": science(ready, views[w]), **{m: got[m] for m in ao.MEASURES},
                     "switch_ons": count, "unprotected_hazard_s":
                     int((ready & danger).sum()) * sc.step_s})  # fmt: skip

    for w in WARMUPS_MIN:
        for arm in ll.ARMS:
            add(w, arm, "", "", may[arm, w], sum(a > 0 for _, a, _ in sb.runs(may[arm, w])))
        for (name, rule), b, x in product(RULES.items(), (*BUDGETS, None), LOSSES):
            if x != LOSS and (name not in CHOSEN.values() or b is None):
                continue
            power, ready, count = fly(views[w], rule, b, 60 * w // sc.step_s, heard[x])
            if (power & ~views[w].allowed).any() or (ready & ~may["per_pass", w]).any():
                raise RuntimeError(f"{storm} {name}: on where today's rule is off")
            if name == "naive" and b is None and (ready != may["per_pass", w]).any():
                raise RuntimeError(f"{storm} {w} min: without a budget not today's rule")
            add(w, name, "none" if b is None else str(b), str(x), ready, count)
    return rows


def recorded() -> tuple[dict[Any, dict[str, int]], dict[Any, dict[str, int]]]:
    """From the published tables, by storm, warm-up and case: what the two kinds of protection
    keep, with the quiet week, and by budget the most that a choice with hindsight keeps."""
    arms: dict[Any, dict[str, int]] = {}
    most: dict[Any, dict[str, int]] = {}
    for r in rt._table("restart_times.csv"):
        arms.setdefault((r["storm"], "quiet"), {})["science"] = int(r["quiet_best"])
    for r in rt._table("switch_budget.csv"):
        s, w = r["storm"], int(r["warmup_s"])
        if r["budget_per_day"]:
            most.setdefault((s, w, r["budget_per_day"]), {})["science"] = int(r["best"])
        else:
            arms.setdefault((s, w, r["arm"]), {})["science"] = int(r["best"])
    for r in rt._table("always_on.csv"):
        s, w = r["storm"], int(r["warmup_s"])
        got = {m: int(r[m]) for m in ao.MEASURES}
        if r["arm"] == "quiet":
            arms[s, "quiet"].update(got)
        elif r["divisor"] == str(ll.MAIN) and w in {60 * x for x in WARMUPS_MIN}:
            if r["choice"]:
                what = {"own": "monitor", "turns": "team"}[r["choice"]]
                most.setdefault((s, w, r["budget_per_day"]), {})[what] = got[what]
            elif r["arm"] in ll.ARMS:
                arms[s, w, r["arm"]].update(got)
    return arms, most


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the published tables, and any storm on which a rule is less safe."""
    arms, _ = recorded()
    bad = []
    limit = {(r["storm"], int(r["warmup_s"])): int(r["unprotected_hazard_s"])
             for r in rows if r["rule"] == "per_pass"}  # fmt: skip
    for r in rows:
        key = (r["storm"], int(r["warmup_s"]), r["rule"])
        if r["rule"] in ll.ARMS:
            bad += [f"{key} {m}: {r[m]} but recorded {x}" for m, x in arms[key].items()
                    if int(r[m]) != x]  # fmt: skip
        elif int(r["unprotected_hazard_s"]) > limit[key[:2]]:
            bad.append(f"{key} {r['budget_per_day']}: more unprotected hazard")
    return bad


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    arms, most = recorded()
    names = sorted({r["storm"] for r in rows})
    at = {(r["storm"], int(r["warmup_s"]), r["rule"], r["budget_per_day"], r["report_loss"]): r
          for r in rows}  # fmt: skip
    res: dict[str, Any] = {}
    for m, w, b in product(USES, WARMUPS_MIN, (*map(str, BUDGETS), "none")):
        quiet = np.array([arms[s, "quiet"][m] for s in names], dtype=float)
        base, full = (np.array([arms[s, 60 * w, a][m] for s in names]) / quiet for a in ll.ARMS)
        known = [most.get((s, 60 * w, b), {}).get(m) for s in names]
        top = None if None in known else np.array(known, dtype=float) / quiet
        case: dict[str, Any] = {}
        if top is not None:
            case["hindsight"] = {"share_of_gain": round(_ratio(top - base, full - base), 3)}
        for name, x in product(USES[m], LOSSES):
            if (names[0], 60 * w, name, b, str(x)) not in at or (x != LOSS and CHOSEN.get(m)
                                                                 != name):  # fmt: skip
                continue
            mine = [at[s, 60 * w, name, b, str(x)] for s in names]
            kept = np.array([int(r[m]) for r in mine]) / quiet
            got = {"gain": ps.interval((kept - base).tolist()),
                   "share_of_gain": round(_ratio(kept - base, full - base), 3),
                   "storms_below_baseline": int((kept < base).sum()),
                   "switch_ons_per_spacecraft": round(
                       float(np.mean([int(r["switch_ons"]) for r in mine])) / 4, 1)}  # fmt: skip
            if top is not None:
                got["share_of_hindsight"] = round(_ratio(kept - base, top - base), 3)
                got["worst_storm_below_hindsight"] = round(float((top - kept).max()), 4)
            case[name if x == LOSS else f"{name}, {x:.0%} lost"] = got
        res[f"{m}|{w}|{b}"] = case
    return {"cases": res, "marks": marks(res)}


def _ratio(x: np.ndarray, y: np.ndarray) -> float:
    return float(x.mean() / y.mean())


def marks(res: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for m, name in CHOSEN.items():
        for w in WARMUPS_MIN:
            at, half = (res[f"{m}|{w}|{b}"] for b in (MARKED[m], MARKED[m] // 2))
            x, y, z = at[name], half[name], at[f"{name}, {STRESS:.0%} lost"]
            out[f"{m}|{w}"] = {
                "H": x["share_of_hindsight"] >= KEEP,
                "E": x["worst_storm_below_hindsight"] <= STORM_LOSS,
                "L": y["share_of_hindsight"] >= KEEP_HALF and not y["storms_below_baseline"],
                "R": z["share_of_hindsight"] >= KEEP,
            }  # fmt: skip
    return {**{k: all(v[k] for v in out.values()) for k in "HELR"}, "by_case": out}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--build", action="store_true", help="the 28 storms of even years")
    what.add_argument("--test", action="store_true", help="the 21 of odd years: once, at the end")
    ap.add_argument("--storms", nargs="*")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the test storms are read from a clean commit only")
    names = [s for s in sorted([*ps.storms(), *ps.storms(ps.ADDED)]) if is_test(s) == args.test]
    if args.storms:
        if not set(args.storms) <= set(names):
            raise SystemExit("a storm of the other set")
        names = args.storms
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    bad: list[str] = []
    jobs = [(s, args.test) for s in names]
    for (s, _), got, reused in run_jobs(one, jobs, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} problems: {bad[:3]}")
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["rule"], len(r["budget_per_day"]),
                             r["budget_per_day"], r["report_loss"]))  # fmt: skip
    kind = "test" if args.test else "build"
    ps._write(args.out / f"online_switching_{kind}.csv", rows)
    meta = {"experiment": f"Switch-ons chosen on board, {kind} storms (DL-235)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            **summarize(rows)}  # fmt: skip
    (args.out / f"online_switching_{kind}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for key, case in meta["cases"].items():
        print(key)
        for name, x in case.items():
            print(f"    {name:24}", {k: v["mean"] if k == "gain" else v for k, v in x.items()})
    print(json.dumps(meta["marks"], indent=2))


if __name__ == "__main__":
    main()
