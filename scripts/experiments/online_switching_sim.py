"""Does the planner use the payload that the rule has powered? (after DL-235, building storms only)

``online_switching`` counts an observation if any payload that is powered passes over the target. In
the simulator the four spacecraft share out the observations themselves (B3 + timeout), and nothing
tells them which payload the rule will power. Two cases, on two building storms, with ``due_best``,
4 switch-ons a day and a fifth of the limits:

* ``not told``: the recorded per-pass simulation as it is. Of the observations it makes, those
  count whose spacecraft the rule had powered.
* ``told``: a payload that the rule keeps off is reported like one that is off for protection, so
  that its spacecraft gives up its observations and makes no bids. The simulator has no such option.
  Here its supervisor is wrapped from outside for this check; nothing in ``src/`` changes.

The rule's choice is that of the replay. This is a check of one assumption, without a mark.

    uv run python scripts/experiments/online_switching_sim.py --out <dir> --workers 2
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
import online_switching as on
import past_storms_comparison as ps
from resumable import provenance, run_jobs

STORMS = ("20041105", "20120121")
RULE, BUDGET = "due_best", 4
Job = tuple[str, str, int]  # storm, case, restart [min]
JOBS: tuple[Job, ...] = (
    *((s, "not told", 0) for s in STORMS),
    *((s, "told", w) for s in STORMS for w in on.WARMUPS_MIN),
)


def powered_supervisor(ready: np.ndarray, step_ns: int) -> Any:
    """A maker of supervisors for sc00, sc01, ... that also keep a payload off while the rule does:
    the mode acted on is then PROTECTIVE, with the alarm itself running on unchanged."""
    from astramesh.agents.supervisor import PROTECTIVE, SCIENCE_MODES, STORM_CLEAR, Supervisor

    made: list[Any] = []

    class Powered(Supervisor):
        held = False  # off at this step for the rule alone

        def update(self, now_ns: int, **inputs: Any) -> None:
            acted, n, j = self.mode, len(self.history), made.index(self)
            super().update(now_ns, **inputs)
            k = min(now_ns // step_ns, len(ready) - 1)
            held, self.held = self.held, self.mode in SCIENCE_MODES and not ready[k, j]
            if not (held or self.held):
                return
            if self.held:
                if self.mode != STORM_CLEAR:
                    self._alarm = self.mode  # restored before the next step
                self.mode = PROTECTIVE
            why = self.history[-1][3] if len(self.history) > n else "payload_power"
            del self.history[n:]
            if self.mode != acted:
                self.history.append((now_ns, acted, self.mode, why))

        def __eq__(self, other: object) -> bool:
            return self is other

        __hash__ = None  # type: ignore[assignment]

    def make(settings: Any) -> Any:
        made.append(Powered(settings))
        return made[-1]

    return make


def one(job: Job) -> dict[str, Any]:
    import astramesh.agents.agent as agent_module
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    storm, case, warmup = job
    if on.is_test(storm):
        raise PermissionError(f"{storm} is a test storm")
    sc = on.scene(storm)
    may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1] for a in ll.ARMS for w in {0, warmup}}
    v = on.view(sc, may, warmup)
    heard = on.silence(*v.allowed.shape, on.LOSS, int(storm))
    _, ready, count = on.fly(v, on.RULES[RULE], BUDGET, 60 * warmup // sc.step_s, heard)
    cfg = parse_scenario(ll.config(storm, ll.MAIN, "per_pass"))
    assert isinstance(cfg, NominalOperationsScenario)
    original = agent_module.Supervisor
    if case == "told":
        agent_module.Supervisor = powered_supervisor(ready, cfg.time.clock_spec().step_ns)
    try:
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(),
                                     keep_trace=False)  # fmt: skip
    finally:
        agent_module.Supervisor = original
    tasks, slots = on.fixed_slots(sc)
    prio = {t.task_id: t.priority for t in tasks}
    can = {tasks[i].task_id for i in on.sb.holders(on.sb.runs(ready), slots)}
    good = [g for g in run.segments if g.outcome == "completed"]
    mine = [g for g in good if ready[g.start_tick : g.stop_tick, int(g.spacecraft[2:])].all()]
    both = {g.task_id for g in good} & can
    return {
        "storm": storm, "case": case, "warmup_s": 60 * warmup, "switch_ons": count,
        "rule_science": sum(prio[t] for t in can), "utility":
        run.summary["operations"]["utility"],
        "made_by_powered_payload": sum(prio[g.task_id] for g in mine),
        "n_covered_by_rule": len(can), "n_made": len(good), "n_covered_and_made": len(both),
        "n_made_by_powered_payload": len(mine),
        "n_duplicates": sum(g.outcome == "duplicate" for g in run.segments),
        "n_other": sum(g.outcome not in ("completed", "duplicate") for g in run.segments),
        "config_hash": cfg.config_hash(),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    known = {(r["storm"], r["arm"]): r for r in on.rt._table("lower_limits_full.csv")}
    rows = []
    for _, r, _ in run_jobs(one, JOBS, args.out, args.workers, prov):
        rows.append(r)
        print(json.dumps(r), flush=True)
        old = known.get((r["storm"], "per_pass"))
        if r["case"] == "not told" and old and (str(r["utility"]), r["config_hash"]) != (
                old["utility"], old["config_hash"]):  # fmt: skip
            raise SystemExit(f"{r['storm']}: not the recorded simulation")
    rows.sort(key=lambda r: (r["storm"], r["case"], r["warmup_s"]))
    ps._write(args.out / "online_switching_sim.csv", rows)
    meta = {"experiment": "The rule's powered payload in the simulator (after DL-235)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "rule": RULE,
            "budget_per_day": BUDGET, "n_runs": len(rows)}  # fmt: skip
    (args.out / "online_switching_sim_meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
