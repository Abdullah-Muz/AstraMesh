"""Does the supervisor's option ``missing_feed_s`` do what was tested in DL-264? (DL-266)

*Replay:* the agent with the option on the inputs that the simulator would give it, beside the rule
of ``feed_watch``, step by step, on all 43 storms of that study.

*Full simulations* of two storms with the conventional shutdown and per pass, each without an
outage and with the feed gone for 24 h from 2 h before the alarm, with and without the option.

    uv run python scripts/experiments/feed_watch_option.py --out <dir> --workers 3
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feed_watch as fw
import past_storms_comparison as ps
import recent_gain as rg
import together_faults as tf
from resumable import provenance, run_jobs

from astramesh.agents.supervisor import SCIENCE_MODES

WAIT_S = 60 * fw.CHOSEN[0]
ARMS = ("baseline", "per_pass")
OUTAGES = (("none", 0.0), ("storm", -2.0), ("storm", 0.0), ("storm", 6.0), ("calm", 6.0))
FULL_STORMS = ("20000712", "20120305")
LARGEST_GAP = 0.02  # of a quiet week, simulation and replay
Row = dict[str, Any]


def config(storm: str, arm: str, fault: tf.Fault | None, onset_s: int, on: bool) -> dict[str, Any]:
    raw: dict[str, Any] = tf.raw_config(storm, arm, fault, onset_s)
    if on:
        raw["supervisor"]["missing_feed_s"] = float(WAIT_S)
        raw["environment"]["radiation_belt"] = {"wider_zone": "alarm"}
        raw["scenario_id"] += "_feed"
    return raw


def fault_of(s: tf.Storm, outage: tuple[str, float]) -> tf.Fault | None:
    kind, x = outage
    if kind == "none":
        return None
    onset_h = s.onset_s / fw.HOUR
    out: tf.Fault = (fw.outage(x, 24) if kind == "storm"
                     else fw.outage(fw.CALM_START_H - onset_h, x))  # fmt: skip
    return out


def option(s: tf.Storm, arm: str, fault: tf.Fault | None, steps: int) -> np.ndarray:
    """By step and spacecraft: the agent with the option allows science. No other agents."""
    from astramesh.agents.agent import AgentSettings, SpacecraftAgent
    from astramesh.agents.packets import Housekeeping, RiskForecast, TrackOutlook
    from astramesh.core.config import parse_scenario
    from astramesh.scenarios.nominal_operations import (
        fault_schedule,
        replay_risks,
        supervisor_settings,
    )

    cfg: Any = parse_scenario(config(s.name, arm, fault, s.onset_s, True))
    faults, sc, ser = fault_schedule(cfg, list(tf.EVERY)), s.sc, s.sc.ser
    age = int(cfg.environment.replay.forecast_max_age_s * 1e9)
    settings = AgentSettings(
        30 * 10**9,
        60 * 10**9,
        forecast_max_age_ns=age,
        supervisor=supervisor_settings(cfg),
        forecast_service=True,
    )
    n = len(tf.EVERY)
    out = np.zeros((steps, n), dtype=bool)
    widest = sc.cut.cutoff_deg(None) - sc.pp.margin_deg
    given: dict[tuple[int, int], Any] = {}
    with mock.patch.object(SpacecraftAgent, "_recovery_checks_ok", return_value=True):
        agents = [SpacecraftAgent(a, (), settings) for a in tf.EVERY]
        for k in range(steps):
            t, tu = k * sc.step_s * 10**9, sc.t[k]
            for j, a in enumerate(tf.EVERY):
                agent = agents[j]
                agent.observe(Housekeeping(t, 100.0, 100.0, 0.0, 1000.0, ()))
                wide = bool(s.tr.wide[k, j])
                agent.observe(TrackOutlook(t, bool(sc.guard[k, j] < widest) and not wide))
                if not faults or faults.forecast_delivered(a, t):
                    at = ((tu - ser.start_ns - ser.latency_ns) // ser.step_ns, j)
                    if at not in given:
                        given[at] = (*replay_risks(cfg, ser, tu, j),
                                     sc.cut.cutoff_deg(ser.indices(tu)[0]))  # fmt: skip
                    rad, nav, orb, edge = given[at]
                    if rad is not None and sc.ahead[k, j] < edge:
                        rad = 0.0
                    clear = arm != "baseline" and sc.guard[k, j] < edge - sc.pp.margin_deg
                    agent.observe(RiskForecast(t, rad, nav, orb, ser.issued_ns(tu),
                                               bool(clear) and not wide))  # fmt: skip
                out[k, j] = agent._supervise(t)
    return out


def compared(s: tf.Storm, b: tf.Board, on: np.ndarray, steps: int) -> Row:
    """Outside what the belt map closes, which is not the supervisor's to open."""
    mine = ~(b.held[:steps] | s.tr.known[:steps])
    ready = b.ready[:steps]
    return {"steps": int(mine.sum()),
            "on_but_should_be_off": int((on & ~ready & mine).sum()),
            "off_but_could_be_on": int((~on & ready & mine).sum())}  # fmt: skip


def possible(s: tf.Storm, on: np.ndarray) -> int:
    """The most science with this permission. The simulator closes the belt map in the plan and asks
    for no restart after it, unlike ``tf.counted``."""
    n = len(on)
    got = tf.on.sb.holders(tf.on.sb.runs(on & ~s.tr.known[:n]), s.tr.slots)
    return sum(s.tr.prio[i] for i in got)


def load(storm: str) -> tf.Storm:
    out: tf.Storm = fw.load(storm)
    return out


def agree(s: tf.Storm, arm: str, outage: tuple[str, float], steps: int | None = None) -> Row:
    n = min(steps or s.tr.steps, s.tr.steps)
    f = fault_of(s, outage)
    b = fw.replay(s, arm, f, WAIT_S, fw.CHOSEN[1])
    return {"storm": s.name, "arm": arm, "outage": outage[0], "at": outage[1],
            **compared(s, b, option(s, arm, f, n), n)}  # fmt: skip


def agreement(storm: str, arm: str, outage: tuple[str, float], steps: int | None = None) -> Row:
    with rg.with_recent():
        return agree(load(storm), arm, outage, steps)


def replayed(storm: str) -> list[Row]:
    with rg.with_recent():
        s = load(storm)
        calm = s.onset_s / fw.HOUR >= fw.CALM_START_H + 6 + 2
        return [agree(s, arm, o) for arm in ARMS for o in OUTAGES if o[0] != "calm" or calm]


def full(job: tuple[str, str, str, bool], make: Callable[..., dict[str, Any]] = config) -> Row:
    """One simulation. What the supervisors allow is written down, nothing is replaced."""
    from astramesh.agents.supervisor import Supervisor
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    storm, arm, kind, on = job
    s = load(storm)
    f = fault_of(s, ("none", 0.0) if kind == "none" else ("storm", -2.0))
    cfg = parse_scenario(make(storm, arm, f, s.onset_s, on))
    assert isinstance(cfg, NominalOperationsScenario)
    n, step_ns = s.tr.steps, s.sc.step_s * 10**9
    allowed = np.zeros((n, len(tf.EVERY)), dtype=bool)
    plain, order = Supervisor.update, {}

    def update(self: Any, now_ns: int, **kw: Any) -> None:
        plain(self, now_ns, **kw)
        j = order.setdefault(id(self), len(order))
        if now_ns // step_ns < n:
            allowed[now_ns // step_ns, j] = self.mode in SCIENCE_MODES

    with mock.patch.object(Supervisor, "update", update):
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                     keep_trace=False)  # fmt: skip
    b = fw.replay(s, arm, f, WAIT_S if on else None, fw.CHOSEN[1])
    seen = np.zeros_like(allowed)
    for g in run.segments:
        seen[g.start_tick : g.stop_tick, int(g.spacecraft[2:])] = True
    return {"storm": storm, "arm": arm, "outage": kind, "option": on,
            "config_hash": cfg.config_hash(), **compared(s, b, allowed, n),
            "danger_observed_s": int((seen & s.hot).sum()) * s.sc.step_s,
            "observed_while_off_s": int((seen & ~allowed).sum()) * s.sc.step_s,
            "utility": run.summary["operations"]["utility"],
            "possible": possible(s, allowed), "quiet": sum(s.tr.prio)}  # fmt: skip


def judge(rows: list[Row], runs: list[Row]) -> dict[str, bool]:
    """The marks of DL-266."""
    on = [r for r in runs if str(r["option"]) == "True"]
    base = {(r["storm"], r["arm"]): int(r["danger_observed_s"]) for r in runs
            if r["outage"] == "none" and str(r["option"]) == "False"}  # fmt: skip
    return {
        "A": all(int(r["on_but_should_be_off"]) == int(r["off_but_could_be_on"]) == 0
                 for r in rows),
        "B": all(int(r["on_but_should_be_off"]) == 0
                 and int(r["off_but_could_be_on"]) <= 0.001 * int(r["steps"]) for r in on),
        "D": all(int(r["danger_observed_s"]) <= base[r["storm"], r["arm"]]
                 and int(r["observed_while_off_s"]) == 0 for r in on),
        "U": all(0 <= int(r["possible"]) - int(r["utility"]) <= LARGEST_GAP * int(r["quiet"])
                 for r in on),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(s, a, k, o) for s in FULL_STORMS for a in ARMS for k in ("none", "outage")
            for o in (True, False)]  # fmt: skip
    runs: list[Row] = []
    for _, got, _ in run_jobs(full, jobs, args.out / "full", args.workers, prov):
        runs.append(got)
        print(got, flush=True)
    rows: list[Row] = []
    storms = [*fw.BUILD, *fw.test_storms()]
    for name, more, _ in run_jobs(partial(replayed), storms, args.out / "replay", args.workers,
                                  prov):  # fmt: skip
        rows += more
        print(name, flush=True)
    rows.sort(key=lambda r: (r["storm"], r["arm"], r["outage"], r["at"]))
    runs.sort(key=lambda r: (r["storm"], r["arm"], r["outage"], r["option"]))
    ps._write(args.out / "feed_watch_option.csv", rows)
    ps._write(args.out / "feed_watch_option_full.csv", runs)
    meta = {"experiment": "The supervisor's alarm for a missing feed (DL-266)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "marks": judge(rows, runs),
            "steps_compared": sum(int(r["steps"]) for r in rows)}  # fmt: skip
    (args.out / "feed_watch_option_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
