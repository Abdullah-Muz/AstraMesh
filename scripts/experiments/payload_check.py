"""Does a payload check on board repair the combination when a payload dies unnoticed? (DL-270)

DL-262: with few switch-ons the spacecraft leave an observation to a peer whose payload is on. If
that payload is dead and nobody knows, the combination keeps less than the conventional shutdown.

*The check:* when a restart is over, and every ``every_min`` while the payload is on, the spacecraft
looks whether its payload works. After ``need`` bad results in a row, a minute apart, it switches
the payload off for ``retry_h`` and reports it as off, with no switch-on left. After that the rule
may switch it on again, but it stays off for the others until it has passed a check.

*The check errs* (``QUALITY``): it misses a dead payload, or calls a sound one dead, each time with
the same probability and independently.

*Together* and the *conventional shutdown* are those of ``all_together`` (DL-257), 15 min restart, a
fifth of the limits, 4 switch-ons a day. *Replay:* the science of all observations that a ready and
working payload could make. ``known`` is the bound: dead payloads are known to all at once.

*Chosen* among 18 on the eight building storms: every 5 min, two bad results in a row, again after
24 h (``CHOSEN``). The test is run once, on the 35 storms of ``feed_watch.test_storms``.

*Marks, fixed before the test, for a good and for a poor check* (``judge``):

 G  With each of the six deaths the combination with the check keeps more than the conventional
    shutdown with the same death: the 95 % interval lies above 0, the mean is at least 0.02 of a
    quiet week, and no storm is more than 0.01 below.
 K  With each death it is on the mean at most 0.01 of a quiet week below ``known``.
 N  Without a death it keeps at least 0.995 of its own science, and loses at most 0.02 on a storm.
 D  The power is on in danger, for the four spacecraft together: on no storm more than 60 s longer
    than with the conventional shutdown, and with each death on the mean at most 60 s longer than
    without the check. (A peer that takes over restarts at another time, which can fall into the
    rise of a storm, so a single storm may have more than without the check.)
 C  In full simulations of two storms, with a good check: nothing is observed by a payload that is
    off, the science is at most 0.02 of a quiet week below the replay and not above it, and it is
    more than without the check and more than with the conventional shutdown.

    uv run python scripts/experiments/payload_check.py --out <dir> --build --workers 8
    uv run python scripts/experiments/payload_check.py --out <dir> --test --workers 8
    uv run python scripts/experiments/payload_check.py --out <dir> --full --workers 8
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import all_together as al
import feed_watch as fw
import online_switching as on
import online_switching_sim as sim
import past_storms_comparison as ps
import recent_gain as rg
import shutdown_ceiling as ceiling
import wider_zone_full as wf
from resumable import provenance, run_jobs

HOUR, MINUTES = 3600, al.MARKED
NEVER = 10**9
Row = dict[str, Any]


@dataclass(frozen=True)
class Check:
    every_min: int | None  # None: only when a restart is over
    need: int
    retry_h: float | None  # None: never again


@dataclass(frozen=True)
class Death:
    """Payloads that give no valid data, from and to in hours after the first alarm."""

    spacecraft: tuple[int, ...]
    start_h: float | None = 0.0  # None: from the beginning
    end_h: float | None = None


TOP, LOW = 3, 2  # the highest and the lowest radiation limit
DEATHS: dict[str, Death | None] = {
    "none": None,
    "best, at the alarm": Death((TOP,)),
    "best, all week": Death((TOP,), None),
    "best, a day later": Death((TOP,), 24.0),
    "best, for one day": Death((TOP,), 0.0, 24.0),
    "weakest, at the alarm": Death((LOW,)),
    "two, at the alarm": Death((0, TOP)),
}
QUALITY = {"perfect": (0.0, 0.0), "good": (0.02, 0.001), "poor": (0.1, 0.01),
           "very poor": (0.3, 0.05)}  # missed, false; the last without a mark  # fmt: skip
BUILT_WITH = ("perfect", "good", "poor")
CANDIDATES = {
    f"{'start' if e is None else e}/{n}/{'never' if r is None else r}": Check(e, n, r)
    for e in (None, 5, 30) for n in (1, 2) for r in (6, 24, None)
}  # fmt: skip


CHOSEN, MARKED = "5/2/24", ("good", "poor")
USEFUL, BELOW, NEAR, NO_COST, NO_COST_ONE, MORE_S, GAP = 0.02, 0.01, 0.01, 0.995, 0.02, 60, 0.02
FULL = [(s, d, c) for s in ("20011102", "20240508")
        for d in ("best, at the alarm", "two, at the alarm")
        for c in ("baseline", "together", CHOSEN)]  # fmt: skip


@dataclass
class Checked:
    """The check of all spacecraft, step by step (``online_switching.Gate``)."""

    works: np.ndarray  # by step and spacecraft; read only when a check is made
    check: Check
    warmup: int
    step_s: int
    draws: np.ndarray
    missed: float = 0.0
    false: float = 0.0
    found: list[tuple[int, int]] = field(default_factory=list)  # spacecraft, step

    def __post_init__(self) -> None:
        n = self.works.shape[1]
        self.until, self.bad, self.due = [0] * n, [0] * n, [0] * n
        self.of: list[int | None] = [None] * n  # the switch-on that ``due`` and ``bad`` belong to
        self.trust = [True] * n

    def trusted(self, j: int) -> bool:
        return self.trust[j]

    def holds(self, j: int, k: int, since: int | None) -> bool:
        if k < self.until[j]:
            return True
        if since != self.of[j]:
            self.of[j], self.bad[j] = since, 0
            self.due[j] = 0 if since is None else since + self.warmup
        if since is None or k < self.due[j]:
            return False
        u = self.draws[k, j]
        failed = u < self.false if self.works[k, j] else u >= self.missed
        if not failed:
            self.bad[j], self.trust[j] = 0, True
            every = self.check.every_min
            self.due[j] = NEVER if every is None else k + 60 * every // self.step_s
            return False
        self.bad[j] += 1
        self.due[j] = k + 60 // self.step_s
        if self.bad[j] < self.check.need:
            return False
        retry = self.check.retry_h
        self.until[j] = NEVER if retry is None else k + round(HOUR * retry) // self.step_s
        self.trust[j], self.of[j] = False, None
        self.found.append((j, k))
        return True


@dataclass
class Known:
    """The bound: everybody knows at once which payloads work."""

    works: np.ndarray

    def trusted(self, j: int) -> bool:
        return True

    def holds(self, j: int, k: int, since: int | None) -> bool:
        return not self.works[k, j]


@dataclass
class Scene:
    name: str
    case: al.Case
    heard: np.ndarray
    danger: np.ndarray
    onset: int
    quiet: int
    draws: np.ndarray


def load(storm: str) -> Scene:
    with rg.with_recent():
        sc = ceiling.scene(storm)
    each, heard = al.cases(sc, storm)
    c = each[MINUTES]
    danger = al.in_danger(sc, len(c.view.allowed))
    draws = np.random.default_rng([270, int(storm)]).random(danger.shape)
    return Scene(storm, c, heard, danger, int(np.argmax(c.view.alarm.any(axis=1))),
                 on.science(np.ones_like(danger), c.view), draws)  # fmt: skip


def working(s: Scene, d: Death | None) -> np.ndarray:
    ok = np.ones_like(s.danger)
    if d is not None:
        per_h = HOUR // s.case.view.step_s
        a = 0 if d.start_h is None else s.onset + round(d.start_h * per_h)
        b = len(ok) if d.end_h is None else s.onset + round(d.end_h * per_h)
        ok[a:b, list(d.spacecraft)] = False
    return ok


def together(s: Scene, gate: on.Gate | None) -> tuple[np.ndarray, np.ndarray]:
    v = s.case.view
    power, ready, _ = on.fly(v, al.CANDIDATES[al.CHOSEN], al.BUDGET, 60 * MINUTES // v.step_s,
                             s.heard, gate)  # fmt: skip
    mine = s.case
    if (power & ~mine.power["per_pass"]).any() or (ready & ~mine.ready["per_pass"]).any():
        raise RuntimeError(f"{s.name}: on where per pass is off")
    return power, ready


def checked(s: Scene, ok: np.ndarray, check: Check, quality: str) -> Checked:
    v = s.case.view
    return Checked(ok, check, 60 * MINUTES // v.step_s, v.step_s, s.draws, *QUALITY[quality])


def counted(s: Scene, ok: np.ndarray, power: np.ndarray, ready: np.ndarray) -> Row:
    v = s.case.view
    days = al.switched(power, v.per_day)
    return {"kept": on.science(ready & ok, v), "quiet": s.quiet, "switch_ons": len(days),
            "most_a_day": max((days.count(x) for x in days), default=0),
            "danger_powered_s": int((power & s.danger).sum()) * v.step_s}  # fmt: skip


def one(checks: tuple[str, ...], qualities: tuple[str, ...], storm: str) -> list[Row]:
    s, rows = load(storm), []
    plain = together(s, None)
    for death, d in DEATHS.items():
        ok = working(s, d)

        def add(case: str, quality: str, on_: tuple[np.ndarray, np.ndarray], found: int | str = "",
                ok: np.ndarray = ok, death: str = death) -> None:  # fmt: skip
            rows.append({"storm": storm, "death": death, "case": case, "quality": quality,
                         **counted(s, ok, *on_), "found": found})  # fmt: skip

        for arm in ("baseline", "per_pass"):
            add(arm, "", (s.case.power[arm], s.case.ready[arm]))
        add("together", "", plain)
        add("known", "", plain if d is None else together(s, Known(ok)))
        for name in checks:
            for q in qualities:
                g = checked(s, ok, CANDIDATES[name], q)
                add(name, q, together(s, g), len(g.found))
    return rows


def full(job: tuple[str, str, str]) -> Row:
    """One simulation: does a peer take over in the plan, too? The simulator does not know the
    check: a payload found dead is reported like one that is off for protection (DL-257)."""
    import astramesh.agents.agent as agent_module
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    storm, death, case = job
    s, d = load(storm), DEATHS[death]
    ok, step_s = working(s, d), s.case.view.step_s
    if case == "baseline":
        power, ready = s.case.power[case], s.case.ready[case]
    else:
        g = None if case == "together" else checked(s, ok, CANDIDATES[case], "good")
        power, ready = together(s, g)
    zone = "map" if case == "baseline" else "alarm"
    with rg.with_recent():
        raw = wf.config(storm, zone, "baseline" if case == "baseline" else "per_pass")
    raw["faults"] = [] if d is None else [
        {"fault_id": f"F{j}", "type": "payload_degraded", "spacecraft": [f"sc{j:02d}"],
         "start_s": float(np.argmin(ok[:, j]) * step_s), "cause": "injected (DL-270)",
         "observability": "effects_only", "consequences": "see DL-270"}
        for j in d.spacecraft]  # fmt: skip
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    original = agent_module.Supervisor
    agent_module.Supervisor = sim.powered_supervisor(  # type: ignore[misc]
        ready, cfg.time.clock_spec().step_ns)  # fmt: skip
    try:
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                     keep_trace=False)  # fmt: skip
    finally:
        agent_module.Supervisor = original  # type: ignore[misc]
    seen = np.zeros_like(ready)
    for x in run.segments:
        seen[x.start_tick : x.stop_tick, int(x.spacecraft[2:])] = True
    outcome = [x.outcome for x in run.segments]
    return {"storm": storm, "death": death, "case": case, "config_hash": cfg.config_hash(),
            **counted(s, ok, power, ready), "utility": run.summary["operations"]["utility"],
            "made_with_dead": outcome.count("invalid_payload"),
            "duplicates": outcome.count("duplicate"),
            "observed_off_s": int((seen & ~ready).sum()) * step_s,
            "observed_in_danger_s": int((seen & s.danger).sum()) * step_s}  # fmt: skip


def table(rows: list[Row]) -> dict[str, dict[str, Any]]:
    """By death, case and quality: means over the storms, as shares of a quiet week."""
    at = {(r["storm"], r["death"], r["case"], r["quality"]): r for r in rows}
    names = sorted({r["storm"] for r in rows})

    def get(death: str, case: str, q: str, what: str = "kept") -> np.ndarray:
        got = [at[s, death, case, q] for s in names]
        scale = [int(r["quiet"]) if what == "kept" else 1 for r in got]
        return np.array([float(r[what]) for r in got]) / scale

    out: dict[str, dict[str, Any]] = {}
    for death, case, q in dict.fromkeys(k[1:] for k in at):
        x, base = get(death, case, q), get(death, "baseline", "")
        out[f"{death}|{case}|{q}"] = {
            "kept": round(float(x.mean()), 4), "gain": ps.interval((x - base).tolist()),
            "worst_gain": round(float((x - base).min()), 4),
            "below_known": round(float((get(death, "known", "") - x).mean()), 4),
            "switch_ons": round(float(get(death, case, q, "switch_ons").mean()) / 4, 1),
            "danger_powered_s": round(float(get(death, case, q, "danger_powered_s").mean())),
        }  # fmt: skip
    return out


def judge(rows: list[Row]) -> dict[str, Any]:
    """G, K, N and D, by quality of the check."""
    t = table(rows)
    deaths = [d for d in DEATHS if d != "none"]
    at = {(r["storm"], r["death"], r["case"], r["quality"]): r for r in rows}
    out: dict[str, Any] = {}
    for q in MARKED:
        by = {d: t[f"{d}|{CHOSEN}|{q}"] for d in deaths}
        own = [(int(at[s, "none", "together", ""]["kept"]), int(r["kept"]), int(r["quiet"]))
               for (s, d, c, x), r in at.items() if (d, c, x) == ("none", CHOSEN, q)]  # fmt: skip
        over = max(int(r["danger_powered_s"]) - int(at[s, d, "baseline", ""]["danger_powered_s"])
                   for (s, d, c, x), r in at.items() if (c, x) == (CHOSEN, q))  # fmt: skip
        more = max(t[f"{d}|{CHOSEN}|{q}"]["danger_powered_s"]
                   - t[f"{d}|together|"]["danger_powered_s"] for d in DEATHS)  # fmt: skip
        share = sum(b / n for _, b, n in own) / sum(a / n for a, _, n in own)
        lost = max((a - b) / n for a, b, n in own)
        out[q] = {
            "G": all(x["gain"]["ci_lo"] > 0 and x["gain"]["mean"] >= USEFUL
                     and x["worst_gain"] >= -BELOW for x in by.values()),
            "K": all(x["below_known"] <= NEAR for x in by.values()),
            "N": share >= NO_COST and lost <= NO_COST_ONE,
            "D": over <= MORE_S and more <= MORE_S,
            "kept_of_own_without_death": round(share, 5), "most_lost_without_death": round(lost, 5),
            "danger_over_conventional_s": over,
            "danger_over_unchecked_mean_s": more,
        }  # fmt: skip
    return {**{m: all(out[q][m] for q in MARKED) for m in "GKND"}, "by_quality": out}


def judge_full(runs: list[Row]) -> bool:
    """C."""
    at = {(r["storm"], r["death"], r["case"]): r for r in runs}
    return all(
        int(r["observed_off_s"]) == 0
        and 0 <= int(r["kept"]) - int(r["utility"]) <= GAP * int(r["quiet"])
        and all(int(r["utility"]) > int(at[s, d, x]["utility"]) for x in ("baseline", "together"))
        for (s, d, c), r in at.items() if c == CHOSEN
    )  # fmt: skip


def differences(rows: list[Row]) -> list[str]:
    """From what DL-257 published for the 14 recent storms, without a death."""
    known = {(x["storm"], x["case"], x["budget_per_day"]): (x["kept"], x["quiet"], x["switch_ons"])
             for x in rg.table(ps.ROOT / "docs" / "results" / "all_together_test.csv")
             if x["warmup_s"] == str(60 * MINUTES)}  # fmt: skip
    names = {"baseline": ("baseline", ""), "per_pass": ("per_pass", ""),
             "together": (al.CHOSEN, str(al.BUDGET))}  # fmt: skip
    bad = []
    for r in rows:
        key = (r["storm"], *names.get(r["case"], ("", "")))
        mine = tuple(str(r[x]) for x in ("kept", "quiet", "switch_ons"))
        if r["death"] == "none" and key in known and known[key] != mine:
            bad.append(f"{key}: {mine} but recorded {known[key]}")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    for name in ("build", "test", "full"):
        what.add_argument(f"--{name}", action="store_const", const=name, dest="part")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.part != "build" and git["dirty"]:
        raise SystemExit("the test storms are read from a clean commit only")
    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"experiment": f"A payload check on board (DL-270), {args.part}",
            "git_commit": git["commit"], "git_dirty": git["dirty"]}  # fmt: skip
    rows: list[Row] = []
    if args.part == "full":
        for job, row, _ in run_jobs(full, FULL, args.out / "full", args.workers, prov):
            rows.append(row)
            print(*job, row["kept"], row["utility"], flush=True)
        rows.sort(key=lambda r: FULL.index((r["storm"], r["death"], r["case"])))
        meta["marks"] = {"C": judge_full(rows)}
    else:
        test = args.part == "test"
        work = (partial(one, (CHOSEN,), tuple(QUALITY)) if test
                else partial(one, tuple(CANDIDATES), BUILT_WITH))  # fmt: skip
        storms = fw.test_storms() if test else list(fw.BUILD)
        for s, got, _ in run_jobs(work, storms, args.out / args.part, args.workers, prov):
            rows += got
            print(s, flush=True)
        if bad := differences(rows):
            raise SystemExit(f"{len(bad)} differences: {bad[:3]}")
        rows.sort(key=lambda r: (r["storm"], list(DEATHS).index(r["death"])))
        meta |= {"marks": judge(rows)} if test else {}
        meta["table"] = table(rows)
    ps._write(args.out / f"payload_check_{args.part}.csv", rows)
    (args.out / f"payload_check_{args.part}_meta.json").write_text(
        json.dumps(meta, indent=2) + "\n"
    )
    print(json.dumps({k: v for k, v in meta.items() if k != "table"}, indent=1))


if __name__ == "__main__":
    main()
