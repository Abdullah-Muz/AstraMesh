"""Does the option ``supervisor.payload_power`` do what was studied, and do its two repairs work
together? (DL-272)

The combination of DL-257 was simulated with its supervisor replaced from outside. With the option
it is part of the simulator: at most 4 switch-ons a day chosen on board, the restart after every
one of them, and the payload check of DL-270. The alarm for a missing feed (DL-264) is on, too.

*Faults:* the payload with the highest limit dead from the alarm on (``best``), or that and one more
(``two``); the feed gone for 24 h from 2 h before the alarm; and each death together with that.

*Replay:* four agents with the option (``option``) on the inputs that the simulator would give them,
beside the shells of ``feed_watch`` with the check of ``payload_check``, step by step, on all 43
storms. ``conventional``: the whole-storm shutdown with the same restart, the same faults and the
same alarm for a missing feed. ``unrepaired``: the combination without the alarm and the check.

*Full simulations* of two storms (``FULL``). ``wrapped``: as in the studies, the supervisor replaced
from outside, here with both repairs and the same luck of the checks. The reports of the option go
with the messages that the planner sends anyway, so both must make the same observations.

*Marks, fixed before any test storm was read:*

 A  The option gives power on exactly the steps of the studied rule, on all 43 storms, with and
    without the faults. It is ready on the same steps, but for those where the studied one waited
    for a second restart (``Shell``), and none of those is in danger.
 W  The simulations with the option make the same observations as the wrapped ones, one by one.
 G  With a dead payload and the feed gone together, the option keeps more than the conventional
    shutdown, on the 35 storms of ``feed_watch.test_storms``: for one and for two dead payloads the
    95 % interval lies above 0, the mean is at least 0.02 of a quiet week, and no storm is more than
    0.01 below.
 D  With any of the faults, power is on in danger on no test storm more than 60 s longer than with
    the conventional shutdown, four spacecraft together.
 N  Without a fault the repairs cost nothing: on the test storms at least 0.995 of the science of
    ``unrepaired`` is kept, and at most 0.02 of a quiet week is lost on one.
 C  In every simulation with the option nothing is observed by a payload that is off or in danger,
    the science is at most 0.02 of a quiet week below the most that its payloads could make and not
    above it, and it is more than the most that the payloads could make with the conventional
    shutdown and the same faults. (Its planner gives observations to dead payloads, too, so what it
    does make would be too easy to beat.)

    uv run python scripts/experiments/payload_power_option.py --out <dir> --replay --workers 4
    uv run python scripts/experiments/payload_power_option.py --out <dir> --full --workers 4
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from functools import partial
from itertools import product
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feed_watch as fw
import past_storms_comparison as ps
import payload_check as pc
import recent_gain as rg
import together_faults as tf
from resumable import provenance, run_jobs

from astramesh.agents.supervisor import PROTECTIVE, RECOVERY, SCIENCE_MODES

WAIT_S, EARLY_S = 60 * fw.CHOSEN[0], 20
Row = dict[str, Any]
DEATHS = {"none": (), "best": (pc.TOP,), "two": (0, pc.TOP)}
OUTAGES: dict[str, float | None] = {"none": None, "gone": -2.0}  # hours from the alarm
CASES = tuple(product(DEATHS, OUTAGES))
FULL_STORMS = ("20011102", "20240508")
FULL = tuple(
    (storm, arm, *case)
    for storm in FULL_STORMS
    for arm, cases in (
        ("option", (("none", "none"), ("best", "gone"), ("two", "gone"))),
        ("conventional", (("none", "none"), ("best", "gone"), ("two", "gone"))),
        ("wrapped", (("none", "none"), ("two", "gone"))),
    )
    for case in cases
)
USEFUL, BELOW, MORE_S, NO_COST, NO_COST_ONE, GAP = 0.02, 0.01, 60, 0.995, 0.02, 0.02


def config(s: tf.Storm, dead: str, outage: tf.Fault | None, *, watch: bool = True,
           check: bool = True, arm: str = "together") -> dict[str, Any]:  # fmt: skip
    """``arm`` "baseline": the conventional shutdown, with the same restart and faults."""
    raw: dict[str, Any] = tf.raw_config(s.name, arm, outage, s.onset_s)
    raw["scenario_id"] = f"POWER_{s.name}_{arm}_{dead}"
    if watch:
        raw["supervisor"]["missing_feed_s"] = float(WAIT_S)
        raw["environment"]["radiation_belt"] = {"wider_zone": "alarm"}
        raw["scenario_id"] += "_feed"
    if arm != "baseline":
        raw["supervisor"]["payload_power"] = {"switch_ons_per_day": tf.BUDGET}
        if check:
            raw["supervisor"]["payload_power"]["check"] = {}
            raw["scenario_id"] += "_check"
    raw["faults"] = raw.get("faults", []) + [
        {"fault_id": f"D{j}", "type": "payload_degraded", "spacecraft": [f"sc{j:02d}"],
         "start_s": float(s.onset_s), "cause": "injected (DL-272)",
         "observability": "effects_only", "consequences": "see DL-272"}
        for j in DEATHS[dead]]  # fmt: skip
    return raw


def works(s: tf.Storm, dead: str) -> np.ndarray:
    ok = np.ones((s.tr.steps + 1, len(tf.EVERY)), dtype=bool)
    ok[s.onset_s // s.sc.step_s :, list(DEATHS[dead])] = False
    return ok


def luck(s: tf.Storm) -> np.ndarray:
    """The draws of the simulator itself."""
    from astramesh.core.rng import RandomStreams

    own = RandomStreams(s.sc.cfg.random.seed).substream("sensors", "self_check")
    return own.random((s.tr.steps + 1, len(tf.EVERY)))


def outage_of(name: str) -> tf.Fault | None:
    at = OUTAGES[name]
    return None if at is None else fw.outage(at, 24)


class Shell(fw.Shell):
    """That of ``feed_watch`` with the check of ``payload_check`` and the 20 s of DL-257.

    One thing differs. Those shells ask the supervisor with the restart time and the one without
    it, and call a payload ready only where the first lets it work. At the end of an alarm the
    first waits for the restart even if the payload is on and warm already. ``strict`` keeps that
    result, ``ready`` is without the second wait, and the two are compared on every storm."""

    gate: pc.Checked | None = None

    def update(self, now_ns: int, **inputs: Any) -> None:
        b, j, c = self.board, self.j, self.choose
        k = now_ns // b.step_ns
        n = len(self.twin.history)
        self.inner.update(now_ns, **inputs)
        self.twin.update(now_ns, **inputs)
        if k >= b.tr.steps:
            return
        open_ = self.twin.mode in SCIENCE_MODES
        strict = self.inner.mode in SCIENCE_MODES
        may = (strict or open_) and not bool(b.tr.known[k, j])
        alarm = (self.twin._alarm or self.twin.mode) in (PROTECTIVE, RECOVERY)
        risks = inputs["risks"]
        if self.wait is not None and k - int(self.last_valid[k]) >= self.wait:
            alarm, risks = True, {}
            if b.tr.wide[k, j] or not b.tr.guard[k, j] < b.edge({}):
                may, self.cold = False, k
        ready = may and not bool(b.held[k, j]) and k - self.cold > b.warmup
        since = -b.warmup if k == 0 and may else c.since
        shut = self.gate is not None and self.gate.holds(j, k, since)
        c.step(k, may and not shut, alarm, b.edge(risks), lambda: b.news(j, k))
        ready = ready and c.since is not None and k - c.since >= b.warmup
        trusted = self.gate is None or self.gate.trusted(j)
        b.told[j][k] = (c.since if trusted else None, 0 if shut else c.left, alarm)
        b.told[j].pop(k - 20, None)
        b.power[k, j], b.ready[k, j], b.alarm[k, j] = c.since is not None, ready, alarm
        b.strict[k, j] = ready and strict
        was, acted = self.off, self.mode
        self.off = open_ and not ready
        self.mode = PROTECTIVE if self.off else self.twin.mode
        if not (self.off or was):
            self.history += self.twin.history[n:]
        elif self.mode != acted:
            self.history.append((now_ns, acted, self.mode, "payload_power"))


def shells(s: tf.Storm, dead: str, outage: tf.Fault | None, *, watch: bool = True,
           check: bool = True) -> Any:  # fmt: skip
    """A maker of boards whose shells have the two repairs."""
    valid, plain = fw.last_valid(s, outage), tf.board
    warmup = 60 * tf.WARMUP_MIN // s.sc.step_s
    gate = pc.Checked(works(s, dead), pc.CANDIDATES[pc.CHOSEN], warmup, s.sc.step_s, luck(s),
                      *pc.QUALITY["good"]) if check else None  # fmt: skip

    def board(storm: tf.Storm, arm: str) -> tf.Board:
        b: Any = plain(storm, arm)
        b.strict = np.zeros_like(b.ready)

        def make(settings: Any) -> Shell:
            x = Shell(b, len(b.made), settings, valid, WAIT_S // s.sc.step_s if watch else None,
                      "zone")  # fmt: skip
            x.choose.lead += EARLY_S // s.sc.step_s
            x.gate = gate
            b.made.append(x)
            return x

        b.make = make
        return b

    return board


def studied(s: tf.Storm, dead: str, outage: tf.Fault | None, *, watch: bool = True,
            check: bool = True) -> Any:  # fmt: skip
    with mock.patch.object(tf, "board", shells(s, dead, outage, watch=watch, check=check)):
        return tf.replay(s, "together", outage)


def option(s: tf.Storm, dead: str, outage: tf.Fault | None, steps: int | None = None, *,
           watch: bool = True, check: bool = True) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """The agents with the option: by step and spacecraft powered, and ready. Their reports go from
    one to the other as in ``together_faults.replay``, without the network and the planner."""
    from astramesh.agents.agent import AgentSettings, SpacecraftAgent
    from astramesh.agents.packets import Housekeeping, RiskForecast, SelfCheck, TrackOutlook
    from astramesh.core.config import parse_scenario
    from astramesh.scenarios.nominal_operations import (
        _radiation_belt,
        fault_schedule,
        power_outlook,
        power_settings,
        replay_risks,
        supervisor_settings,
    )
    from astramesh.science.tasks import catalog_from_opportunities, without_closed_slots

    cfg: Any = parse_scenario(config(s, dead, outage, watch=watch, check=check))
    faults, sc, ser, ids = fault_schedule(cfg, list(tf.EVERY)), s.sc, s.sc.ser, list(tf.EVERY)
    belt = _radiation_belt(cfg, sc.geo.r_itrs)
    assert belt is not None
    n_obs, n_ticks = int(cfg.operations.min_observation_s) // sc.step_s, len(sc.t)
    catalog = without_closed_slots(
        catalog_from_opportunities(sc.geo.opportunities), n_obs, n_ticks,
        lambda a, i, k: bool(belt.closed[i:k, ids.index(a)].any()))  # fmt: skip
    widest = sc.cut.cutoff_deg(None) - sc.pp.margin_deg
    step_ns = sc.step_s * 10**9
    settings = AgentSettings(
        30 * 10**9,
        60 * 10**9,
        forecast_max_age_ns=int(cfg.environment.replay.forecast_max_age_s * 1e9),
        supervisor=supervisor_settings(cfg),
        forecast_service=True,
        power=power_settings(cfg),
    )
    steps, n = min(steps or s.tr.steps, s.tr.steps), len(ids)
    power, ready = (np.zeros((steps, n), dtype=bool) for _ in range(2))
    got = np.random.default_rng([261, int(s.name)]).random((s.tr.steps, n, n)) >= (
        cfg.network.loss_probability)  # fmt: skip
    ok, u, errs = works(s, dead), luck(s), pc.QUALITY["good"]
    given: dict[tuple[int, int], Any] = {}
    with mock.patch.object(SpacecraftAgent, "_recovery_checks_ok", return_value=True):
        agents = [SpacecraftAgent(a, tuple(x for x in ids if x != a), settings) for a in ids]
        outlook = power_outlook(ids, list(catalog), n_obs, n_ticks, step_ns, sc.guard, belt, widest)
        for x in agents:
            x.observe(outlook)
        for k in range(steps):
            t, tu = k * step_ns, sc.t[k]
            for j, a in enumerate(ids):
                agent = agents[j]
                wide = bool(s.tr.wide[k, j])
                agent.observe(Housekeeping(t, 100.0, 100.0, 0.0, 1000.0, ()))
                agent.observe(TrackOutlook(t, bool(sc.guard[k, j] < widest) and not wide))
                agent.observe(SelfCheck(t, bool(u[k, j] >= errs[1] if ok[k, j]
                                                else u[k, j] < errs[0])))  # fmt: skip
                if not faults or faults.forecast_delivered(a, t):
                    at = ((tu - ser.start_ns - ser.latency_ns) // ser.step_ns, j)
                    if at not in given:
                        given[at] = (*replay_risks(cfg, ser, tu, j),
                                     sc.cut.cutoff_deg(ser.indices(tu)[0]))  # fmt: skip
                    rad, nav, orb, edge = given[at]
                    if rad is not None and sc.ahead[k, j] < edge:
                        rad = 0.0
                    below = edge - sc.pp.margin_deg
                    clear = bool(sc.guard[k, j] < below) and not wide
                    agent.observe(RiskForecast(t, rad, nav, orb, ser.issued_ns(tu), clear,
                                               clear_below_deg=below))  # fmt: skip
                ready[k, j] = agent._supervise(t)
                p = agent.power_state()
                power[k, j] = p is not None and p.since is not None
            for q, a in enumerate(ids):
                p = agents[q].power_state()
                assert p is not None
                told = p.report()
                for j in range(n):
                    if j != q and got[k, j, q]:
                        mine = agents[j].power_state()
                        assert mine is not None
                        mine.hear(a, t, told)
    return power, ready


def load(storm: str) -> tf.Storm:
    with rg.with_recent():
        out: tf.Storm = fw.load(storm)
    return out


# -- the replay -------------------------------------------------------------------------------
def counted(s: tf.Storm, dead: str, power: np.ndarray, ready: np.ndarray) -> Row:
    n = s.tr.steps
    can = tf.on.sb.holders(tf.on.sb.runs(ready & works(s, dead)[:n]), s.tr.slots)
    days = [(j, a // s.tr.per_day) for j, a, _ in tf.on.sb.runs(power) if a > 0]
    return {"kept": sum(s.tr.prio[i] for i in can), "quiet": sum(s.tr.prio),
            "switch_ons": len(days),
            "danger_powered_s": int((power & s.hot).sum()) * s.sc.step_s}  # fmt: skip


@rg.with_recent()  # the configurations look the storm up by its name, too
def one(storm: str) -> list[Row]:
    s, rows = load(storm), []
    for gone in OUTAGES:
        f = outage_of(gone)
        shut = fw.replay(s, "baseline", f, WAIT_S, fw.CHOSEN[1])
        plain = studied(s, "none", f, watch=False, check=False)
        for dead in DEATHS:
            b, (power, ready) = studied(s, dead, f), option(s, dead, f)
            for arm, (x, y) in {
                "option": (power, ready),
                "conventional": (tf.powered(shut), shut.ready),
                "unrepaired": (plain.power, plain.ready),
            }.items():
                mine = arm == "option"
                rows.append({
                    "storm": storm, "dead": dead, "feed": gone, "arm": arm,
                    **counted(s, dead, x, y),
                    "steps": power.size if mine else "",
                    "power_differs": int((power != b.power).sum()) if mine else "",
                    "ready_differs": int((ready != b.ready).sum()) if mine else "",
                    "second_wait": int((b.ready & ~b.strict).sum()) if mine else "",
                    "second_wait_in_danger": int((b.ready & ~b.strict & s.hot).sum())
                    if mine else "",
                })  # fmt: skip
    return rows


# -- the simulations --------------------------------------------------------------------------
@rg.with_recent()
def full(job: tuple[str, str, str, str]) -> Row:
    """One simulation. What the agents allow is written down; only ``wrapped`` replaces anything."""
    from contextlib import nullcontext

    from astramesh.agents.agent import SpacecraftAgent
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios import nominal_operations as ops

    storm, arm, dead, gone = job
    s, f = load(storm), outage_of(gone)
    raw = config(s, dead, f, arm="baseline" if arm == "conventional" else "together")
    inside: Any = nullcontext()
    if arm == "wrapped":  # the shells do all of it
        del raw["supervisor"]["payload_power"], raw["supervisor"]["missing_feed_s"]
        raw["scenario_id"] += "_wrapped"
        inside = tf.built_in(s, shells(s, dead, f)(s, "together"), None)
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    n, step_ns = s.tr.steps, s.sc.step_s * 10**9
    allowed = np.zeros((n, len(tf.EVERY)), dtype=bool)
    plain = SpacecraftAgent._supervise

    def supervise(self: Any, now_ns: int) -> bool:
        out: bool = plain(self, now_ns)
        if now_ns // step_ns < n:
            allowed[now_ns // step_ns, tf.EVERY.index(self.agent_id)] = out
        return out

    with inside, mock.patch.object(SpacecraftAgent, "_supervise", supervise):
        run = ops.run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                         keep_trace=False)  # fmt: skip
    seen = np.zeros_like(allowed)
    for g in run.segments:
        seen[g.start_tick : g.stop_tick, int(g.spacecraft[2:])] = True
    ready = allowed & ~s.tr.known[:n]
    made = [(g.spacecraft, g.task_id, g.start_tick, g.stop_tick, g.outcome) for g in run.segments]
    told = run.summary.get("payload_power", {})
    return {"storm": storm, "arm": arm, "dead": dead, "feed": gone,
            "config_hash": cfg.config_hash(),
            "utility": run.summary["operations"]["utility"],
            "possible": counted(s, dead, ready, ready)["kept"], "quiet": sum(s.tr.prio),
            "observed_off_s": int((seen & ~allowed).sum()) * s.sc.step_s,
            "observed_in_danger_s": int((seen & s.hot).sum()) * s.sc.step_s,
            "made_with_dead": sum(g.outcome == "invalid_payload" for g in run.segments),
            "duplicates": sum(g.outcome == "duplicate" for g in run.segments),
            "switch_ons": sum(told.get("switch_ons", {}).values()) if told else "",
            "powered_in_danger_s": int(sum(told["powered_in_hazard_s"].values())) if told else "",
            "found_dead": sum(map(len, told["found_dead_s"].values())) if told else "",
            "observations": len(made), "observations_sha256": hashlib.sha256(
                json.dumps(made).encode()).hexdigest()}  # fmt: skip


# -- result -----------------------------------------------------------------------------------
def judge(rows: list[Row]) -> dict[str, bool]:
    """A on all storms, G, D and N on the test storms."""
    test = set(fw.test_storms())
    at = {(r["storm"], r["dead"], r["feed"], r["arm"]): r for r in rows}
    names = sorted({r["storm"] for r in rows} & test)

    def kept(dead: str, feed: str, arm: str) -> np.ndarray:
        got = [at[x, dead, feed, arm] for x in names]
        return np.array([int(r["kept"]) / int(r["quiet"]) for r in got])

    def gains(dead: str) -> bool:
        x = kept(dead, "gone", "option") - kept(dead, "gone", "conventional")
        mean = ps.interval(x.tolist())
        return bool(mean["ci_lo"] > 0 and mean["mean"] >= USEFUL and x.min() >= -BELOW)

    own, other = kept("none", "none", "option"), kept("none", "none", "unrepaired")
    return {
        "A": all(int(r[x]) == 0 for r in rows if r["arm"] == "option"
                 for x in ("power_differs", "ready_differs", "second_wait_in_danger")),
        "G": all(gains(d) for d in ("best", "two")),
        "D": all(int(at[x, d, f, "option"]["danger_powered_s"])
                 - int(at[x, d, f, "conventional"]["danger_powered_s"]) <= MORE_S
                 for x in names for d, f in CASES),
        "N": bool(own.sum() >= NO_COST * other.sum() and (other - own).max() <= NO_COST_ONE),
    }  # fmt: skip


def judge_full(runs: list[Row]) -> dict[str, bool]:
    """W and C."""
    at = {(r["storm"], r["arm"], r["dead"], r["feed"]): r for r in runs}
    mine = {k: r for k, r in at.items() if k[1] == "option"}
    same = ("utility", "observations", "observations_sha256")
    return {
        "W": all(r[x] == at[k[0], "option", *k[2:]][x]
                 for k, r in at.items() if k[1] == "wrapped" for x in same),
        "C": all(int(r["observed_off_s"]) == int(r["observed_in_danger_s"]) == 0
                 and 0 <= int(r["possible"]) - int(r["utility"]) <= GAP * int(r["quiet"])
                 and int(r["utility"]) > int(at[k[0], "conventional", *k[2:]]["possible"])
                 for k, r in mine.items()),
    }  # fmt: skip


def table(rows: list[Row]) -> dict[str, Any]:
    """Means over the test storms, as shares of a quiet week."""
    test, out = set(fw.test_storms()), {}
    for dead, feed in CASES:
        got = {a: sorted((r for r in rows if r["storm"] in test
                          and (r["dead"], r["feed"], r["arm"]) == (dead, feed, a)),
                         key=lambda r: str(r["storm"]))
               for a in ("conventional", "unrepaired", "option")}  # fmt: skip
        kept = {a: np.array([int(r["kept"]) / int(r["quiet"]) for r in x]) for a, x in got.items()}
        gain = kept["option"] - kept["conventional"]
        danger = {a: [int(r["danger_powered_s"]) for r in x] for a, x in got.items()}
        out[f"{dead}|{feed}"] = {
            "kept": {a: round(float(x.mean()), 4) for a, x in kept.items()},
            "gain": ps.interval(gain.tolist()), "worst_gain": round(float(gain.min()), 4),
            "danger_powered_s": {a: round(float(np.mean(x))) for a, x in danger.items()},
            "most_danger_over_conventional_s": max(
                x - y for x, y in zip(danger["option"], danger["conventional"], strict=True)),
        }  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    for name in ("build", "replay", "full"):
        what.add_argument(f"--{name}", action="store_const", const=name, dest="part")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.part != "build" and git["dirty"]:
        raise SystemExit("the test storms are read from a clean commit only")
    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"experiment": f"The payload power in the simulator (DL-272), {args.part}",
            "git_commit": git["commit"], "git_dirty": git["dirty"]}  # fmt: skip
    rows: list[Row] = []
    work: Any = full if args.part == "full" else partial(one)
    todo: list[Any] = list(FULL if args.part == "full" else fw.BUILD)
    if args.part == "replay":
        todo += fw.test_storms()
        todo.reverse()  # the recent storms first
    for job, got, _ in run_jobs(work, todo, args.out / args.part, args.workers, prov):
        rows += got if isinstance(got, list) else [got]
        print(job, got if args.part == "full" else "", flush=True)
    rows.sort(key=lambda r: [str(r[x]) for x in ("storm", "dead", "feed", "arm")])
    if args.part == "full":
        meta["marks"] = judge_full(rows)
    elif args.part == "replay":
        meta |= {"marks": judge(rows), "table": table(rows), "steps_compared": sum(
            int(r["steps"]) for r in rows if r["arm"] == "option")}  # fmt: skip
    ps._write(args.out / f"payload_power_{args.part}.csv", rows)
    (args.out / f"payload_power_{args.part}_meta.json").write_text(
        json.dumps(meta, indent=2) + "\n"
    )
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
