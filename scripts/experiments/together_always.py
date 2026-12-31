"""An always-observing payload with belt, zone, restart and few switch-ons together (DL-259).

Per-pass protection pays for a payload that observes all the time (DL-231), also with switch-ons
chosen on board (DL-247), and near the South Atlantic it needs a wider closed zone (DL-212). Each
was tested without the others. Here all act together, on the replay of ``wider_zone``:

* the belt map is closed at any time, the wider zone while the storm alarm is up (``alarm``);
* a payload needs 0 or 15 min to restart after every switch-off, crossings of the belt included;
* it has 8 switch-ons a day, or 4, and must choose them as it flies.

Limits are a fifth of the original ones (20 / 20 / 10 / 40 pfu). What counts is ``team``, the time
with at least one of the four payloads on; ``monitor``, the time on of all four, is reported.

*What is new inside it:* the belt switches a payload off 5 to 7 times a day without any storm. The
repaired rule of DL-246 (``turns_keep, ends``) switches every payload on again each time, although
one is enough for the team. It spends most of the day's switch-ons on that.

*What a rule knows* is as in ``online_switching``: tracks, belt map and zone ahead of time, the
newest magnetic reading, its own alarm, and the last reports of its peers (1 % are lost). It may
only power a payload where today's per-pass rule with map and zone would; the script stops if not.

*The chosen rule* (``NEW``):

* **Without an alarm** a payload switches on only if no peer that is also without an alarm is
  powered; the one with the highest limit goes first. If need be it borrows a switch-on from the
  next day, as in DL-246. It does not switch on if the belt comes before it is ready.
* **In an alarm** only if no peer is powered at all, the most switch-ons left first, for at least
  1 min of observing, and only if fewer stretches that are at least a tenth longer are still
  predicted for the day than the team has switch-ons left. None is kept back for the end of the
  alarm, because that one may be borrowed.

*Chosen* on the 28 building storms (even years, 1998 - 2014) among ``PLANS``, by the sum of the
shares of the unlimited per-pass gain with 8 and 4 a day over both restart times.

*Checked before a result is read,* on every storm: without the belt the team's time of both kinds of
protection, of hindsight and of the repaired rule, with its switch-ons, is that of
``switch_repair``; with it the science of both kinds is that of ``wider_zone`` or ``recent_belt``.

*Test, once* (``--test``): the 14 storms of July 2023 to January 2026. The 21 large storms of odd
years are not used.

*Marks, fixed before the test, each for an instant restart and for 15 min:*

 G  With 8 a day the 95 % interval over the storms of the rule's gain over the conventional
    shutdown lies above 0 and the mean is at least 0.02 of the window.
 K  With 8 a day it keeps at least 0.95 of the gain of per pass without a budget.
 H  With 4 a day it keeps at least 0.9 of the gain with hindsight and the same budget.
 B  With 8 and with 4 a day no storm keeps less than with the conventional shutdown.
 N  With 8 a day a payload switches on at most 4 times a day on the mean of the storms, and no
    payload more than 10 times on any day.
 R  With 8 a day and 30 % of the reports lost it keeps at least 0.95 of the gain in K.

*Reported without a mark:* the repaired rule of DL-246, no contact at all, ``monitor``, and the
switch-ons that the conventional shutdown needs if one payload is enough.

    uv run python scripts/experiments/together_always.py --out <dir> --build --workers 4
    uv run python scripts/experiments/together_always.py --out <dir> --test --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import always_on as ao
import belt_study as bs
import low_limit_belt as st
import lower_limits as ll
import make_belt_map as mk
import online_switching as on
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import shutdown_ceiling as ceiling
import switch_budget as sb
import switch_repair as sr
import wider_zone as wz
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

Array = np.ndarray
Row = dict[str, Any]
WARMUPS_MIN, FULL, HALF = wz.WARMUPS, 8, 4  # switch-ons a day
KEEP, KEEP_HALF, MEAN_A_DAY, MOST_A_DAY = 0.95, 0.9, 4, 10


@dataclass(frozen=True)
class Plan:
    """How a rule spends switch-ons. During an own alarm none switches on while a peer is powered,
    and the one with the most switch-ons left goes first, as in ``turns_keep`` (DL-235)."""

    one_on: bool  # without an alarm one powered payload is enough; else every one switches on
    keep: bool  # in an alarm the payload with the highest limit keeps its last one of the day
    longest: bool = False  # in an alarm only if few longer stretches are still to come today
    least_s: int = on.LEAST_USE_S  # shortest observing time that is worth a switch-on in an alarm


PLANS = {
    "turns_keep, ends": Plan(one_on=False, keep=True),  # the repaired rule of DL-246
    "one_on": Plan(one_on=True, keep=True),
    "one_on, short too": Plan(one_on=True, keep=True, least_s=60),
    "one_on, longest, none kept": Plan(one_on=True, keep=False, longest=True),
    "one_on, longest, short too": Plan(one_on=True, keep=False, longest=True, least_s=60),
}
OLD, NEW = "turns_keep, ends", "one_on, longest, short too"
SHARED = "baseline, one_on"
LONGER = 1.1  # a later stretch counts as longer from here on: predicted ends move with the edge


@dataclass
class BeltView(on.View):
    """What a rule may look at, with the South Atlantic. ``known`` and ``wide`` follow from the
    predicted track, so a rule may read them ahead; the alarm may not be read ahead."""

    known: Array = field(default_factory=lambda: np.zeros(0))  # the belt map, closed at any time
    wide: Array = field(default_factory=lambda: np.zeros(0))  # map and zone, closed in an alarm
    rank: tuple[int, ...] = ()  # 0 for the highest limit

    def clear_runs(self, j: int, edge: float) -> tuple[list[int], list[int]]:
        """Clear stretches in an alarm with this edge; without an alarm the edge is infinite."""
        if (j, edge) not in self._clear:
            n = len(self.allowed)
            ok = (~self.known[:n, j] if edge == np.inf else
                  (self.guard[:n, j] < edge) & ~self.wide[:n, j])  # fmt: skip
            e = np.flatnonzero(np.diff(np.concatenate(([0], ok.astype(int), [0]))))
            self._clear[j, edge] = (e[::2].tolist(), e[1::2].tolist())
        return self._clear[j, edge]

    def clear_until(self, k: int, j: int, alarm: bool, edge: float) -> int:
        """Without an alarm the next entry into the belt map is in sight."""
        return super().clear_until(k, j, True, edge if alarm else np.inf)


def fly(v: BeltView, plan: Plan, budget: int, warmup: int, heard: Array | None = None,
        free_calm: bool = False
        ) -> tuple[Array, Array, list[int]]:  # fmt: skip
    """Steps with the payload powered and with it ready to observe, and the switch-ons left at the
    end (below 0: owed). As ``online_switching.fly``, but a payload without an alarm may look for a
    peer that is on, and it leaves out a stretch that ends before it is ready. ``free_calm``,
    added after the test for ``together_always_after``: those without an alarm do not count."""
    steps, n = v.allowed.shape
    wait, least = on.TURN_WAIT_S // v.step_s, plan.least_s // v.step_s
    expiry = on.EXPIRY_S // v.step_s
    may, alarm, known = v.allowed.tolist(), v.alarm.tolist(), v.known.tolist()
    left = [budget] * n
    since: list[int | None] = [-warmup if may[0][j] else None for j in range(n)]
    free: list[int | None] = [None] * n
    reports: list[tuple[list[int | None], list[int]]] = []
    news_at = None if heard is None else heard.tolist()

    def peers(j: int, k: int) -> dict[int, tuple[bool, int, bool]]:
        """From the newest report of each peer: powered, switch-ons left, alarm."""
        out = {}
        for q in range(n):
            h = k - 1 if news_at is None or k == 0 else news_at[k - 1][j][q]
            if q != j and h >= 0 and k - h <= expiry:
                out[q] = (reports[h][0][q] is not None, reports[h][1][q], alarm[h][q])
        return out

    def calm(j: int, k: int) -> int | None:
        """How many peers go first if ``j``, without an alarm, should switch on; None if not."""
        news = {}
        if plan.one_on:  # a peer in an alarm may go off soon and does not count
            news = {q: x for q, x in peers(j, k).items() if not x[2]}
            if any(powered for powered, _, _ in news.values()):
                return None
        end = v.clear_until(k, j, False, np.inf)
        if end < steps and end - k <= warmup:  # the belt comes before it is ready
            return None
        return sum(v.rank[q] < v.rank[j] and not known[k][q] for q in news)

    def in_alarm(j: int, k: int) -> int | None:
        """The same in an alarm. With ``longest`` the wait for a turn does not make a stretch
        worse, or a payload that waits would give it up for the next one."""
        news = peers(j, k) if left[j] > 0 else {}
        if left[j] <= 0 or any(x[0] for x in news.values()):
            return None
        edge, begin = float(v.edge[k]), free[j] if plan.longest else None
        worth = v.clear_until(k, j, True, edge) - (k if begin is None else begin) - warmup
        if worth < least:
            return None
        held = plan.keep and j == v.keeper
        later = v.later_today(k, j, edge) if held or plan.longest else []
        if held and left[j] <= 1 and later:
            return None
        if plan.longest:
            pool = left[j] + sum(max(x[1], 0) for x in news.values()) - plan.keep
            if sum(b - a - warmup > LONGER * worth for a, b in later) >= max(pool, 1):
                return None
        return sum(x > left[j] or (x == left[j] and q < j)
                   for q, (_, x, _) in news.items() if x > 0)  # fmt: skip

    for k in range(steps):
        if k and k % v.per_day == 0:
            left = [budget + min(x, 0) for x in left]  # less what was borrowed
        for j in range(n):
            if not may[k][j]:
                since[j] = free[j] = None
            elif since[j] is None:
                ahead = in_alarm(j, k) if alarm[k][j] else calm(j, k)
                if ahead is None:
                    free[j] = None
                    continue
                start = free[j]
                if start is None:
                    start = free[j] = k
                if k >= start + wait * ahead:
                    since[j], free[j] = k, None
                    left[j] -= not free_calm or alarm[k][j]
        reports.append((list(since), list(left)))
    power = np.array([[s is not None for s in x] for x, _ in reports], dtype=bool)
    ready = power.copy()
    for j, a, b in sb.runs(power):
        if a > 0:
            ready[a : min(b, a + warmup), j] = False
    return power, ready & v.use, left


# -- jobs -------------------------------------------------------------------------------------
def closed(sc: Any) -> tuple[Array, Array]:
    """By step and payload: the belt map, and map and zone together, each with the guard time."""
    limits = np.array([sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(sc.lam.shape[1])])
    earth = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    lat, lon, height = geodetic(sc.geo.r_itrs / 1e3)
    grid = BeltAtHeight.build(earth, float(height.mean()))
    zone = trapped(*coordinates(grid, lat, lon), weakest_at_foot(earth))
    known = track_flux(BeltMap.load(mk.OUT), earth, sc.geo.r_itrs) >= limits
    n = int(bs.GUARD_S) // sc.step_s
    return widened(known, n), widened(known | zone, n)


@dataclass(frozen=True)
class Setting:
    view: BeltView
    baseline: Array  # the conventional shutdown: may observe
    baseline_power: Array
    calm: Array  # no storm, only the map


def setting(sc: Any, may: dict[tuple[int, str], Array], minutes: int, known: Array, wide: Array
            ) -> Setting:  # fmt: skip
    """The masks of ``wider_zone.science``: the map is closed at any time, the zone (use ``alarm``)
    only while the conventional shutdown is off, and each crossing costs a restart."""
    steps, warmup = len(sc.t) - 1, 60 * minutes // sc.step_s
    alarm = ~may[0, "baseline"]
    shut = known | (wide & alarm)
    free = {a: may[0, a] | may[minutes, a] for a in ll.ARMS}
    limits = [sc.rp.tolerance_pfu(j) for j in range(known.shape[1])]
    order = sorted(range(len(limits)), key=lambda j: (-limits[j], j))
    tasks, slots = on.fixed_slots(sc)
    view = BeltView(
        (free["per_pass"] & ~shut)[:steps],
        (may[minutes, "per_pass"] & ~st.held(shut, warmup))[:steps], alarm[:steps],
        sc.seen[:steps] - sc.pp.margin_deg, sc.guard, slots, [t.priority for t in tasks],
        86400 // sc.step_s, sc.step_s, order[0], known=known[:steps], wide=wide[:steps],
        rank=tuple(order.index(j) for j in range(len(limits))),
    )  # fmt: skip
    quiet = ~st.held(known, warmup)
    return Setting(view, (may[minutes, "baseline"] & quiet)[:steps],
                   (free["baseline"] & ~known)[:steps], quiet[:steps])  # fmt: skip


def spent(power: Array, budget: int | None, per_day: int) -> dict[str, int]:
    """Switch-ons of all payloads, of the busiest one, the most on one day, days over the budget."""
    paid = Counter((j, a // per_day) for j, a, _ in sb.runs(power) if a > 0)
    each = [sum(x for (q, _), x in paid.items() if q == j) for j in range(power.shape[1])]
    return {"switch_ons": sum(each), "busiest": max(each),
            "most_a_day": max(paid.values(), default=0),
            "days_over": 0 if budget is None else sum(x > budget for x in paid.values())
            }  # fmt: skip


def one(job: tuple[str, bool]) -> list[Row]:
    storm, test = job
    kind = sr.group(storm)
    if kind != ("recent" if test else "build"):
        raise PermissionError(f"{storm} is not a {'test' if test else 'building'} storm")
    with rg.with_recent():
        sc = ceiling.scene(storm)
    may = wz.protections(sc, WARMUPS_MIN)
    known, wide = closed(sc)
    steps, n = len(sc.t) - 1, sc.lam.shape[1]
    flux = np.nan_to_num(sc.flux, nan=-1.0)
    danger = np.stack([(flux >= sc.rp.tolerance_pfu(j) / ll.MAIN) & (sc.lam[:, j] >= sc.true)
                       for j in range(n)], axis=1)[:steps]  # fmt: skip
    heard = {x: on.silence(steps, n, x, int(storm)) for x in on.LOSSES}
    rows: list[Row] = []

    def add(m: int, belt: str, case: str, budget: int | None, loss: float | str, ready: Array,
            power: Array, owed: int, v: BeltView) -> None:  # fmt: skip
        rows.append({
            "storm": storm, "warmup_s": 60 * m, "belt": belt, "case": case,
            "budget_per_day": "" if budget is None else budget, "report_loss": loss,
            "team": int(ready.any(axis=1).sum()), "monitor": int(ready.sum()),
            "science": on.science(ready, v) if budget is None else "",
            **spent(power, budget, v.per_day), "owed": owed,
            "unprotected_hazard_s": int((ready & danger).sum()) * sc.step_s,
        })  # fmt: skip

    nothing = np.zeros_like(known)
    for m, (belt, k, w) in product(WARMUPS_MIN, (("none", nothing, nothing),
                                                 ("map and zone", known, wide))):  # fmt: skip
        x = setting(sc, may, m, k, w)
        v = x.view
        add(m, belt, "quiet", None, "", x.calm, ~v.known, 0, v)
        add(m, belt, "baseline", None, "", x.baseline, x.baseline_power, 0, v)
        add(m, belt, "per_pass", None, "", v.use, v.allowed, 0, v)
        if belt != "none":  # what the conventional shutdown needs if one payload is enough
            usual = replace(v, allowed=x.baseline_power, use=x.baseline, _clear={})
            power, ready, _ = fly(usual, PLANS[NEW], steps, 60 * m // sc.step_s, heard[on.LOSS])
            add(m, belt, SHARED, None, "", ready, power, 0, v)
        for b in (HALF, FULL):
            top = ao.mask(ao.turns_choice(sb.runs(v.use), b, v.per_day), v.use.shape)
            add(m, belt, "hindsight", b, "", top, top, 0, v)
            for (name, plan), loss in product(PLANS.items(), on.LOSSES):
                if name != NEW and (loss != on.LOSS or (test and name != OLD)):
                    continue
                if belt == "none" and (name != OLD or loss != on.LOSS):
                    continue
                power, ready, left = fly(v, plan, b, 60 * m // sc.step_s, heard[loss])
                if (power & ~v.allowed).any() or (ready & ~v.use).any():
                    raise RuntimeError(f"{storm} {name}: on where today's rule is off")
                add(m, belt, name, b, loss, ready, power, -sum(min(y, 0) for y in left), v)
    return rows


def problems(rows: list[Row]) -> list[str]:
    """Differences from what is published: without the belt the team's time and the switch-ons of
    ``switch_repair``, with it the science of ``wider_zone`` and ``recent_belt``."""
    want: dict[Any, dict[str, str]] = {}
    for name in ("switch_repair_build.csv", "switch_repair_test.csv"):
        for r in rt._table(name):
            if r["measure"] == "team" and r["case"] in ("quiet", "baseline", "per_pass",
                                                        "hindsight", OLD):  # fmt: skip
                want[r["storm"], r["warmup_s"], "none", r["case"], r["budget_per_day"]] = {
                    "team": r["kept"], **({"switch_ons": r["switch_ons"]} if r["case"] == OLD
                                          else {})}  # fmt: skip
    for name in ("wider_zone.csv", "recent_belt.csv"):
        for r in rt._table(name):
            if (r["zone"], r["arm"]) in (("map", "quiet"), ("map", "baseline"),
                                         ("alarm", "per_pass")):  # fmt: skip
                want[r["storm"], r["warmup_s"], "map and zone", r["arm"], ""] = {
                    "science": r["best"]}  # fmt: skip
    safe = {(r["storm"], r["warmup_s"], r["belt"]): int(r["unprotected_hazard_s"]) for r in rows
            if r["case"] == "per_pass"}  # fmt: skip
    bad = []
    for r in rows:
        key = (r["storm"], str(r["warmup_s"]), r["belt"], r["case"], str(r["budget_per_day"]))
        if (
            key not in want
            and r["case"] != SHARED
            and (r["belt"] == "none" or r["budget_per_day"] == "")
        ):
            bad.append(f"{key}: nothing recorded")
        bad += [f"{key} {k}: {r[k]} but recorded {x}" for k, x in want.get(key, {}).items()
                if str(r[k]) != x]  # fmt: skip
        if r["case"] not in ("quiet", "baseline", "hindsight", SHARED) and (
            int(r["unprotected_hazard_s"]) > safe[r["storm"], r["warmup_s"], r["belt"]]
        ):
            bad.append(f"{key}: more unprotected hazard")
    return bad


# -- the result -------------------------------------------------------------------------------
def shares(rows: list[Row]) -> dict[str, Any]:
    """With belt and zone, by restart time [min]. Time on as a share of the whole window."""
    at = {(r["storm"], int(r["warmup_s"]) // 60, r["belt"], r["case"], str(r["budget_per_day"]),
           str(r["report_loss"])): r for r in rows}  # fmt: skip
    names, res = sorted({r["storm"] for r in rows}), {}
    whole = {s: int(at[s, 0, "none", "quiet", "", ""]["team"]) for s in names}
    days = {s: whole[s] / 8640 for s in names}  # steps of 10 s

    for m in WARMUPS_MIN:

        def get(what: str, case: str, b: str = "", loss: str = "", m: int = m) -> Array:
            by = whole if what in ("team", "monitor") else dict.fromkeys(names, 1)
            size = 4 if what == "monitor" else 1
            return np.array([int(at[s, m, "map and zone", case, b, loss][what]) / by[s] / size
                             for s in names])  # fmt: skip

        base, full = get("team", "baseline"), get("team", "per_pass")
        length = np.array([days[s] for s in names])
        out: dict[str, Any] = {
            **{f"kept_{c}": round(float(get("team", c).mean()), 4)
               for c in ("quiet", "baseline", "per_pass")},
            **{f"monitor_{c}": round(float(get("monitor", c).mean()), 4)
               for c in ("quiet", "baseline", "per_pass")},
            "gain": ps.interval((full - base).tolist()),
            "switch_ons_a_day": {c: round(float((get("switch_ons", c) / 4 / length).mean()), 2)
                                 for c in ("baseline", SHARED, "per_pass")},
        }  # fmt: skip
        for b in (str(HALF), str(FULL)):
            top = get("team", "hindsight", b)
            case: dict[str, Any] = {
                "hindsight_share_of_gain": round(on._ratio(top - base, full - base), 4)
            }
            for c, loss in product(PLANS, map(str, on.LOSSES)):
                if (names[0], m, "map and zone", c, b, loss) not in at:
                    continue
                x = get("team", c, b, loss)
                case[c if loss == str(on.LOSS) else f"{c}, {float(loss):.0%} lost"] = {
                    "gain": ps.interval((x - base).tolist()),
                    "share_of_gain": round(on._ratio(x - base, full - base), 4),
                    "share_of_hindsight": round(on._ratio(x - base, top - base), 4),
                    "storms_below_baseline": int((x < base).sum()),
                    "least_gain": round(float((x - base).min()), 4),
                    "worst_storm_below_per_pass": round(float((full - x).max()), 4),
                    "monitor_gain": round(float((get("monitor", c, b, loss)
                                                 - get("monitor", "baseline")).mean()), 4),
                    "switch_ons_a_day": round(
                        float((get("switch_ons", c, b, loss) / 4 / length).mean()), 2),
                    "busiest_a_day": round(float((get("busiest", c, b, loss) / length).max()), 2),
                    "most_a_day": int(get("most_a_day", c, b, loss).max()),
                    "days_over": int(get("days_over", c, b, loss).sum()),
                    "owed": int(get("owed", c, b, loss).sum()),
                    "by_storm": {s: round(float(y), 4)
                                 for s, y in zip(names, x - base, strict=True)},
                }  # fmt: skip
            out[b] = case
        res[str(m)] = out
    return res


def marks(res: dict[str, Any]) -> dict[str, Any]:
    """Each mark for each restart time, and for both together."""
    out: dict[str, Any] = {}
    for m, x in res.items():
        full, half = x[str(FULL)], x[str(HALF)]
        new, poor = full[NEW], full[f"{NEW}, {on.STRESS:.0%} lost"]
        out[m] = {
            "G": bool(new["gain"]["ci_lo"] > 0 and new["gain"]["mean"] >= rt.USEFUL),
            "K": new["share_of_gain"] >= KEEP,
            "H": half[NEW]["share_of_hindsight"] >= KEEP_HALF,
            "B": not new["storms_below_baseline"] and not half[NEW]["storms_below_baseline"],
            "N": new["switch_ons_a_day"] <= MEAN_A_DAY and new["most_a_day"] <= MOST_A_DAY,
            "R": poor["share_of_gain"] >= KEEP,
        }
    return {**{k: all(v[k] for v in out.values()) for k in "GKHBNR"}, "by_restart_min": out}


def best(res: dict[str, Any]) -> str:
    """The plan with the largest sum of the shares of the gain."""
    total = {c: sum(x[str(b)][c]["share_of_gain"] for x in res.values() for b in (HALF, FULL))
             for c in PLANS if c in res["0"][str(FULL)]}  # fmt: skip
    return max(total, key=lambda c: total[c])


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--build", action="store_true", help="the 28 building storms")
    what.add_argument("--test", action="store_true", help="the 14 recent ones: once, at the end")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the test storms are read from a clean commit only")
    names = sorted(rs.storms() if args.test else [
        s for s in (*ps.storms(), *ps.storms(ps.ADDED)) if not on.is_test(s)])  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []
    bad: list[str] = []
    jobs = [(s, args.test) for s in names]
    for (s, _), got, reused in run_jobs(one, jobs, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new[:3] or "agrees", "(kept)" if reused else "", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} problems: {bad[:3]}")
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["belt"], r["case"],
                             str(r["budget_per_day"]), str(r["report_loss"])))  # fmt: skip
    kind = "test" if args.test else "build"
    ps._write(args.out / f"together_always_{kind}.csv", rows)
    res = shares(rows)
    meta = {"experiment": f"All improvements together, always observing, {kind} storms (DL-259)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "chosen": best(res), "marks": marks(res), "cases": res}  # fmt: skip
    (args.out / f"together_always_{kind}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
