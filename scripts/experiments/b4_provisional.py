"""B4 with a provisional hand-on against B4 (DL-162).

``agents.provisional_hand_on`` (B4 only, off by default): a task that a spacecraft hands on
when it leaves the tasking modes belongs to the new owner only once that one confirms it, by a
status report in a tasking mode with a new plan. If nobody confirms it and no candidate is
left, it goes back to the spacecraft it came from. It targets the loss of DL-155: when all
spacecraft enter protection in the same step, B4 drops every remaining task.

**Runs.** Every run of the variant is paired with B4 at the same commit and seed; nothing else
differs. No recorded B4 row is reused: the recorded tables do not say which tasks were
completed or split, and they were recorded at another commit.

* **Development storms** (seed 1): the B4 jobs of ``resync_comparison.py`` but the 11 without
  hysteresis, 58 of 69. Without dwell times a protected mode can end before the exit is
  reported, so the configuration refuses the option there (DL-162).
* **May 2024 replay** (seeds 1 - 3): the 11 storm variants of ``storm_replay_comparison.py``,
  one tolerance for all four spacecraft, and QUIET as the reference for lost tasks. With B0
  on the storm variants (G1), and B4 + re-sync (DL-122) on them at seed 1 (G9).
* **Fault scenarios** (24 h, seeds 1 - 10): S00 - S05 and S07 - S10 of ``fault_comparison.py``.

S06 (stale status reports) is left out: the option acts on what the status reports say, so it
should not help there.

All storms were seen before; none is a held-out test. A good result shows that the variant
repairs known failures of B4, not that it helps on new storms.

**Expectations, stated before any recorded run.** Unrecorded runs had already shown the
direction of some; each entry says so.

* **G1** May 2024: the variant keeps at least the utility of B0 in every storm variant and
  seed. *Not blind* for P-B at 100 pfu, seed 1.
* **G2** Utility is not below B4 in any storm pair. *Not blind:* three of these pairs seen.
* **G3** In the 20 km storm pairs no run has more duplicates than B4. *Not blind:* three pairs
  seen. At 2 000 km the change is reported, with no pass mark (109 against 108 in a run with
  shorter protection, which is not in this batch).
* **G4** Protection is identical to B4 in every pair (transitions, hazard and unprotected
  intervals), and no run has a payload step in a protected mode. *Not blind:* two pairs seen.
* **G5** Where the option has nothing to act on, the outputs are byte-identical to B4 (events,
  messages, summary, observations): QUIET, S00 - S05, and the 5 000 km runs, in which no task is
  shared. Blind for S00 - S05 and 5 000 km, not for QUIET.
* **G6** At 20 km no task lost while a spacecraft was available is split between owner views,
  and there are fewer lost while available than under B4 in total. *Not blind:* no split view
  in three runs.
* **G7** The variant sends as many messages as B4 in every pair, and at most 0.5 % more bytes.
  *Not blind:* as many messages and 0.06 % more bytes seen.
* **G8** S07 - S10: utility not below B4 and duplicates not above it, on every seed. Blind.
* **G9** May 2024, seed 1: the variant keeps at least the utility of B4 + re-sync in every
  storm variant, and sends fewer bytes. *Not blind* for P-B at 100 pfu (utility).

G1 - G3, G6 and G9 can fail by chance: messages are lost with probability 0.01, and one lost
report at the wrong moment can still cost or double the tasks of one entry (DL-162). With every
message delivered, tasks can still be doubled when an exit or a return is not yet reported while
another spacecraft's report arrives. A replay of the supervisor finds such orders in 5 storm
pairs of this batch, all without look-ahead.

When a radio goes silent during an entry, the option can double tasks where B4 loses them. No
run here has that, but S09 has a partition from the time of an entry (G8).

A failure counts as a failure, whatever its cause. If G2, G3, G4 or G8 fails, the variant stays
an experiment. If only others fail it stays an option, off by default, and every description of
it names the failure. If all hold it stays an option, off by default, until a new storm tests it.

**Rules.** A recorded run needs a clean tree and the committed rows of the DL-159 rerun
(``current_results.py``). First the B4, B0 and re-sync runs are compared with the recorded run
of the same configuration (utility and completions; also duplicates and bytes except in the
fault scenarios, whose recorded B4 rows predate DL-095; ``storm_replay.csv`` holds no bytes).
Every B4 run needs a recorded one, which is checked before any run; B0 and re-sync runs without
one are listed in the meta file. Rows are written before the comparison; a difference stops the
script before anything is judged. A value that a run does not have is left empty, never 0; every
expectation states how many cases were measured and how many were not, and with none measured,
or with some missing and no failure, it is "not measured", not held.

Writes ``b4_provisional_runs.csv``, ``b4_provisional_pairs.csv``, ``b4_provisional_meta.json``
and ``progress.jsonl`` to ``--out``.

    uv run python scripts/experiments/b4_provisional.py --list
    uv run python scripts/experiments/b4_provisional.py --out /tmp/b4_provisional --workers 2
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import current_results as cr  # noqa: E402
import fault_comparison as fc  # noqa: E402
import storm_replay_comparison as sr  # noqa: E402
from negative_results import AVAILABLE, classify, mode_mask  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402
from resync_comparison import SYNC, _protection_digest, _write  # noqa: E402
from resync_comparison import config as resync_config  # noqa: E402
from resync_comparison import jobs as resync_jobs  # noqa: E402

RESULTS = ROOT / "docs" / "results"
B4, NEW, B0, RESYNC = "b4", "b4_provisional", "b0", "b4_resync"
MAY, FAULT = "may2024", "fault"
MAY_ARMS = tuple(v[0] for v in sr.VARIANTS)  # QUIET first
MAY_SEEDS = (1, 2, 3)
FAULT_SEEDS = tuple(range(1, 11))
INERT_FAULTS = ("S00", "S01", "S02", "S03", "S04", "S05")
BYTES_LIMIT = 1.005  # G7
REFUSED_ARM = "no_hysteresis"  # no dwell: the configuration refuses the option (DL-162)
Job = tuple[str, str, str, str, int]  # (group, storm or scenario, arm, variant, seed)
Row = dict[str, Any]


def jobs() -> list[Job]:
    """The storm runs first: they decide most expectations and take most of the time."""
    dev = [(g, s, a, seed) for g, s, a, v, seed in resync_jobs()
           if v == "b4" and g != "test" and a != REFUSED_ARM]  # fmt: skip
    out: list[Job] = [(g, s, a, v, seed) for g, s, a, seed in dev for v in (B4, NEW)]
    for arm in MAY_ARMS:
        for seed in MAY_SEEDS:
            out += [(MAY, MAY, arm, v, seed) for v in (B4, NEW)]
            if arm != "QUIET":
                out.append((MAY, MAY, arm, B0, seed))
        if arm != "QUIET":
            out.append((MAY, MAY, arm, RESYNC, 1))
    out += [(FAULT, s, "24h", v, seed) for s in fc.SCENARIOS for seed in FAULT_SEEDS
            for v in (B4, NEW)]  # fmt: skip
    return out


@functools.cache
def _may_sha() -> str:
    return hashlib.sha256(sr.SERIES.read_bytes()).hexdigest()


def config(job: Job) -> Row:
    group, storm, arm, variant, seed = job
    planner = "static_b0" if variant == B0 else "rule_b4"
    if group == MAY:
        raw = sr.scenario_config(arm, planner, seed, _may_sha())
    elif group == FAULT:
        raw = fc.scenario_config(storm, planner, seed, 24.0)
    else:
        raw = copy.deepcopy(resync_config((group, storm, arm, "b4", seed)))
    if variant == NEW:
        raw["agents"]["provisional_hand_on"] = True
    elif variant == RESYNC:
        raw["agents"]["ownership_sync"] = dict(SYNC)
    return raw


def outputs_digest(run: Any, log: Any) -> str:
    """Events, messages, summary and observations of a run."""
    seg = [(s.spacecraft, s.task_id, s.start_tick, s.stop_tick, s.outcome) for s in run.segments]
    text = json.dumps([log.sha256(), run.trace, run.summary, seg], sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def run_one(job: Job) -> Row:
    from astramesh.agents.supervisor import TASKING_MODES
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    log = EventLog()
    t0 = time.perf_counter()
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), log)
    wall = time.perf_counter() - t0
    group, storm, arm, variant, seed = job
    ids = sorted(run.agents)
    t_s = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64) / 1e9
    tr = run.summary["protection"]["transitions"]
    modes = tuple(TASKING_MODES)
    tasking = {a: mode_mask(tr[a], t_s, modes) for a in ids}
    done = {g.task_id for g in run.segments if g.outcome == "completed"}
    available = sorted(t.task_id for t in run.catalog if t.task_id not in done
                       and classify([(w.spacecraft, w.first_tick, w.last_tick)
                                     for w in t.windows], tasking) == AVAILABLE[0])  # fmt: skip
    split: list[str] | None = None  # B0 agents hold no owner view
    if variant != B0:
        split = [tid for tid in sorted(run.agents[ids[0]]._public)
                 if len({run.agents[a]._public[tid].owner for a in ids}) > 1]  # fmt: skip
    ops, net = run.summary["operations"], run.summary["network"]
    kinds = Counter(
        e.kind for e in log if e.kind == "hand_on_returned" and e.data["to"] == e.source
    )
    return {"group": group, "storm": storm, "arm": arm, "variant": variant, "seed": seed,
            "config_hash": cfg.config_hash(), "utility": ops["utility"],
            "n_completed": ops["n_completed"], "n_duplicates": ops["n_duplicates"],
            "bytes_sent": net["bytes_sent"], "messages_sent": net["sent"],
            "exits": sum(x["from"] in modes and x["to"] not in modes
                         for a in ids for x in tr[a]),
            "tasks_shared": sum(len(t.windows) > 1 for t in run.catalog),
            "tasks_returned": kinds["hand_on_returned"] if variant == NEW else None,
            "protected_payload_steps":
                sum(run.summary["protection"]["payload_steps_in_protected_modes"].values()),
            "protection_digest": _protection_digest(run),
            "outputs_sha256": outputs_digest(run, log),
            "completed": sorted(done), "not_done_available": available, "split": split,
            "wall_s": round(wall, 1)}  # fmt: skip


# -- the recorded runs -----------------------------------------------------------------------
def recorded(results: Path = RESULTS) -> dict[str, list[tuple[str, dict[str, str]]]]:
    """Configuration hash -> the recorded runs with it (current values): file and outcomes."""
    out: dict[str, list[tuple[str, dict[str, str]]]] = {}
    tables = {name: cr.rows(name, results) for name in (
        "heldout_runs.csv", "ablation_runs.csv", "protection_runs.csv", "spread_runs.csv",
        "resync_runs.csv", "storm_replay.csv")}  # fmt: skip
    reference = results / cr.FOLDER / "storm_replay_reference.csv"  # B0 and re-sync (DL-159)
    if reference.is_file():
        tables[reference.name] = cr.read(reference)
    for name, table in tables.items():
        for r in table:
            want = {k: r[k] for k in ("utility", "n_completed", "n_duplicates", "bytes_sent")
                    if r.get(k)}  # fmt: skip
            out.setdefault(r["config_hash"], []).append((name, want))
    for r in cr.read(results / "fault_comparison.csv"):
        want = {k: r[k] for k in ("utility", "n_completed")}  # duplicates: before DL-095
        out.setdefault(r["config_hash"], []).append(("fault_comparison.csv", want))
    return out


def compare_recorded(rows: Sequence[Row], results: Path = RESULTS) -> tuple[list[str], list[str]]:
    """(differences from a recorded run, runs without one), of all runs but the variant's. A B4
    run without a recorded one counts as a difference: nothing shows that it is B4 as recorded."""
    known = recorded(results)
    bad, none = [], []
    for r in rows:
        if r["variant"] == NEW:
            continue
        name = run_name(r)
        if r["config_hash"] not in known:
            none.append(name)
            if r["variant"] == B4:
                bad.append(f"{name}: no recorded run with this configuration")
        bad += [f"{name}: {k} {r[k]} != {want[k]} in {file}"
                for file, want in known.get(r["config_hash"], [])
                for k in want if str(r[k]) != want[k]]  # fmt: skip
    return bad, none


def b4_without_record(todo: Sequence[Job], results: Path = RESULTS) -> list[str]:
    """The B4 jobs that no recorded run can be compared with. It also reads every reference
    file and validates every configuration, so that a bad one stops the batch before it starts."""
    from astramesh.core.config import parse_scenario

    known = recorded(results)
    hashes = {j: parse_scenario(config(j)).config_hash() for j in todo}
    return ["/".join(map(str, j)) for j, h in hashes.items() if j[3] == B4 and h not in known]


# -- pairs and expectations --------------------------------------------------------------------
def run_name(r: Row) -> str:
    return "/".join(map(str, (r["group"], r["storm"], r["arm"], r["variant"], r["seed"])))


def is_quiet(r: Row) -> bool:
    return str(r["arm"]).lower() == "quiet"


def spacing(r: Row) -> str:
    return str(r["storm"]) if r["group"] == "spread" else "20km"


def lost(row: Row, quiet: Row | None) -> list[str] | None:
    """Tasks the QUIET run of the same storm and seed completed and this run did not, though a
    spacecraft was in a tasking mode for a whole window. None without a QUIET run."""
    return None if quiet is None else sorted(
        set(row["not_done_available"]) & set(quiet["completed"]))  # fmt: skip


def pairs(rows: Sequence[Row]) -> list[Row]:
    """The variant against B4, with B0 and the re-sync beside them where they were run. A value
    that was not measured is None."""
    by = {(r["group"], r["storm"], r["arm"], r["variant"], r["seed"]): r for r in rows}
    quiet = {(r["group"], r["storm"], r["seed"]): r
             for r in rows if is_quiet(r) and r["variant"] == B4}  # fmt: skip
    out = []
    for (g, s, a, v, seed), x in by.items():
        if v != NEW or (b := by.get((g, s, a, B4, seed))) is None:
            continue
        row: Row = {"group": g, "storm": s, "arm": a, "seed": seed, "spacing": spacing(x)}
        q = quiet.get((g, s, seed))
        for tag, y in (("b4", b), ("new", x)):
            gone = lost(y, q)
            row.update({
                f"{tag}_utility": y["utility"], f"{tag}_completed": y["n_completed"],
                f"{tag}_duplicates": y["n_duplicates"], f"{tag}_split": len(y["split"]),
                f"{tag}_lost_available": None if gone is None else len(gone),
                f"{tag}_lost_available_split":
                    None if gone is None else len(set(gone) & set(y["split"])),
                f"{tag}_bytes": y["bytes_sent"], f"{tag}_messages": y["messages_sent"],
                f"{tag}_protected_payload_steps": y["protected_payload_steps"],
            })  # fmt: skip
        row["exits"], row["tasks_shared"] = b["exits"], b["tasks_shared"]
        row["tasks_returned"] = x["tasks_returned"]
        row["protection_identical"] = x["protection_digest"] == b["protection_digest"]
        row["outputs_identical"] = x["outputs_sha256"] == b["outputs_sha256"]
        row["bytes_ratio"] = round(x["bytes_sent"] / b["bytes_sent"], 5)
        for tag, y in (("b0", by.get((g, s, a, B0, seed))),
                       ("resync", by.get((g, s, a, RESYNC, seed)))):  # fmt: skip
            row[f"{tag}_utility"] = None if y is None else y["utility"]
            row[f"{tag}_bytes"] = None if y is None else y["bytes_sent"]
            row[f"{tag}_protected_payload_steps"] = (
                None if y is None else y["protected_payload_steps"]
            )
        out.append(row)
    return out


def judge(sel: Sequence[Row], expected: int, needs: Sequence[str],
          ok: Callable[[Row], bool]) -> Row:  # fmt: skip
    """``ok`` on every pair of ``sel`` that has the values in ``needs``; ``expected`` is the
    number of pairs the design has. Held only if every one was measured."""
    measured = [p for p in sel if all(p[k] is not None for k in needs)]
    failures = [f"{p['group']}/{p['storm']}/{p['arm']}/seed{p['seed']}"
                for p in measured if not ok(p)]  # fmt: skip
    missing = expected - len(measured)
    verdict = "not held" if failures else "held" if measured and not missing else "not measured"
    return {"verdict": verdict, "n_measured": len(measured), "n_not_measured": missing,
            "failures": failures}  # fmt: skip


def expectations(prs: Sequence[Row]) -> dict[str, Row]:
    """G1 - G9 (DL-162), over all pairs of the design."""
    design = [{"group": g, "storm": s, "arm": a, "seed": seed} for g, s, a, v, seed in jobs()
              if v == NEW]  # fmt: skip
    may = [p for p in design if p["group"] == MAY and not is_quiet(p)]

    def test(which: Callable[[Row], bool], needs: Sequence[str],
             ok: Callable[[Row], bool]) -> Row:  # fmt: skip
        return judge([p for p in prs if which(p)], sum(map(which, design)), needs, ok)

    def storm(p: Row) -> bool:
        return p["group"] != FAULT and not is_quiet(p)

    def near(p: Row) -> bool:
        return p["group"] != FAULT and spacing(p) == "20km"

    def inert(p: Row) -> bool:
        return is_quiet(p) or p["storm"] in INERT_FAULTS or spacing(p) == "5000km"

    def in_may(p: Row) -> bool:
        return p["group"] == MAY and not is_quiet(p)

    out = {
        "G1_may_2024_at_least_b0": test(
            in_may, ("b0_utility",), lambda p: p["new_utility"] >= p["b0_utility"]),
        "G2_storm_utility_not_below_b4": test(
            storm, (), lambda p: p["new_utility"] >= p["b4_utility"]),
        "G3_no_added_duplicates_at_20km": test(
            lambda p: storm(p) and near(p), (),
            lambda p: p["new_duplicates"] <= p["b4_duplicates"]),
        "G4_protection_identical_and_no_protected_payload_step": test(
            lambda p: True, (),
            lambda p: p["protection_identical"] and not any(
                p[f"{tag}_protected_payload_steps"] for tag in ("b4", "new", "b0", "resync"))),
        "G5_outputs_identical_where_nothing_to_act_on": test(
            inert, (), lambda p: p["outputs_identical"]),
        "G6_no_split_task_lost_while_available_at_20km": test(
            near, ("new_lost_available_split",), lambda p: p["new_lost_available_split"] == 0),
        "G7_same_messages_and_bytes_within_half_a_percent": test(
            lambda p: True, (),
            lambda p: p["new_messages"] == p["b4_messages"] and p["bytes_ratio"] <= BYTES_LIMIT),
        "G8_faults_not_worse_than_b4": test(
            lambda p: p["group"] == FAULT and not inert(p), (),
            lambda p: p["new_utility"] >= p["b4_utility"]
            and p["new_duplicates"] <= p["b4_duplicates"]),
        "G9_may_2024_at_least_the_resync_with_fewer_bytes": judge(
            [p for p in prs if in_may(p) and p["seed"] == 1],
            sum(p["seed"] == 1 for p in may), ("resync_utility", "resync_bytes"),
            lambda p: p["new_utility"] >= p["resync_utility"]
            and p["new_bytes"] < p["resync_bytes"]),
    }  # fmt: skip
    # the second half of G6: fewer lost in total, over the pairs in which both are measured
    g6 = out["G6_no_split_task_lost_while_available_at_20km"]
    both = [p for p in prs if near(p) and p["b4_lost_available"] is not None]
    for tag in ("b4", "new"):
        for k in ("lost_available", "lost_available_split"):
            g6[f"{tag}_{k}"] = sum(p[f"{tag}_{k}"] for p in both) if both else None
    if g6["verdict"] == "held" and not g6["new_lost_available"] < g6["b4_lost_available"]:
        g6["verdict"] = "not held"
        g6["failures"].append("total lost while available")
    # reported, no pass mark
    out["reported_duplicates_at_2000km"] = {
        f"{p['arm']}/seed{p['seed']}": [p["b4_duplicates"], p["new_duplicates"]]
        for p in prs if spacing(p) == "2000km"}  # fmt: skip
    out["reported_exits_in_G5_runs"] = {
        f"{p['storm']}/{p['arm']}/seed{p['seed']}": p["exits"]
        for p in prs if inert(p) and p["exits"]}  # fmt: skip
    return out


# -- cost ----------------------------------------------------------------------------------------
def estimate(todo: Sequence[Job]) -> dict[Job, float]:
    """Wall time of each run [s], from the recorded one of the same storm or scenario, arm and
    seed (B4 for the variant and B0, whose time does not differ by much; the re-sync 1.7 times
    B4, the ratio in ``b4_status_runs.csv``)."""
    dev = {(r["group"], r["storm"], r["arm"]): float(r["wall_s"])
           for r in cr.read(RESULTS / "b4_status_runs.csv") if r["variant"] == "b4"}  # fmt: skip
    may = {(r["variant"], r["seed"]): float(r["wall_s"])
           for r in cr.read(RESULTS / "storm_replay.csv") if r["planner"] == "rule_b4"}  # fmt: skip
    fault = {(r["scenario"], r["seed"]): float(r["wall_s"])
             for r in cr.read(RESULTS / "fault_comparison.csv")
             if r["method"] == "rule_b4"}  # fmt: skip
    out = {}
    for job in todo:
        g, s, a, v, seed = job
        t = (may[a, str(seed)] if g == MAY else fault[s, str(seed)] if g == FAULT
             else dev[g, s, a])  # fmt: skip
        out[job] = t * (1.7 if v == RESYNC else 1.0)
    return out


def show(todo: Sequence[Job], workers: int) -> None:
    cost = estimate(todo)
    print("group      variant          runs   hours of computing")
    for g, v in sorted({(j[0], j[3]) for j in todo}):
        sel = [j for j in todo if (j[0], j[3]) == (g, v)]
        print(f"{g:<10} {v:<15} {len(sel):>5} {sum(cost[j] for j in sel) / 3600:>12.1f}")
    total = sum(cost.values()) / 3600
    print(f"{len(todo)} runs, {total:.1f} h of computing, about {total / workers:.1f} h at "
          f"{workers} workers (from recorded times; other load makes it longer)")  # fmt: skip


def main() -> None:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, help="a folder outside docs/results")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--list", action="store_true", help="print scope and cost; run nothing")
    ap.add_argument("--preview", nargs="+", metavar="JOB",
                    help="group/storm/arm/variant/seed: run these only, unrecorded")  # fmt: skip
    args = ap.parse_args()
    todo = jobs()
    if args.list:
        show(todo, args.workers)
        return
    if args.out is None:
        ap.error("--out is required to run")
    out = args.out.resolve()
    if out == RESULTS or RESULTS in out.parents:
        raise SystemExit("--out must not be under docs/results")
    git = git_state(ROOT)  # before any output is written
    prov = None if args.preview else provenance(ROOT, Path(__file__))
    if not args.preview:
        if prov is None:
            raise SystemExit("the tree is not clean: a recorded run needs a commit (or --preview)")
        if not (RESULTS / cr.FOLDER / cr.META).is_file():
            raise SystemExit("docs/results/rerun_current/ is missing: without the DL-159 rerun the"
                             " B4 runs cannot be checked against current values")  # fmt: skip
        if absent := b4_without_record(todo, RESULTS):
            raise SystemExit("B4 runs without a recorded one to compare with:\n"
                             + "\n".join(absent))  # fmt: skip
    else:
        names = {"/".join(map(str, j)): j for j in todo}
        if unknown := set(args.preview) - set(names):
            raise SystemExit(f"unknown job: {sorted(unknown)}")
        todo = [names[n] for n in args.preview]
        print(f"UNRECORDED PREVIEW of {len(todo)} runs", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    show(todo, args.workers)
    t0 = time.perf_counter()
    rows: list[Row] = []
    n_reused = 0
    with (out / "progress.jsonl").open("w", encoding="utf-8") as pf:
        for _, r, reused in run_jobs(run_one, todo, out, args.workers, prov):
            n_reused += reused
            rows.append(r)
            keys = [k for k in r if k not in ("completed", "not_done_available", "split")]
            pf.write(progress_line(r, keys, reused))
            pf.flush()
    order = {j: i for i, j in enumerate(todo)}
    rows.sort(key=lambda r: order[(r["group"], r["storm"], r["arm"], r["variant"], r["seed"])])
    flat = [{k: (json.dumps(v) if isinstance(v, list) else v) for k, v in r.items()}
            for r in rows]  # fmt: skip
    _write(out / "b4_provisional_runs.csv", flat)  # None becomes an empty cell
    bad, unrecorded = compare_recorded(rows, RESULTS)
    if bad and not args.preview:
        raise SystemExit("a B4, B0 or re-sync run differs from the recorded one (runs kept, "
                         "nothing judged):\n" + "\n".join(bad))  # fmt: skip
    prs = pairs(rows)
    _write(out / "b4_provisional_pairs.csv", prs)
    exp = expectations(prs)
    meta = {
        "experiment": "B4 with a provisional hand-on against B4 (DL-162)",
        "git_commit": git["commit"], "git_dirty": git["dirty"], "preview": bool(args.preview),
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "ownership_sync": SYNC, "workers": args.workers, "n_runs": len(rows),
        "n_runs_planned": len(jobs()),
        "n_runs_kept_from_interrupted_attempts": n_reused, "expectations": exp,
        "differences_from_recorded_runs": bad, "runs_without_a_recorded_one": unrecorded,
        "config_hashes": {run_name(r): r["config_hash"] for r in rows},
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (out / "b4_provisional_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(exp, indent=1))
    print(json.dumps({"runs": len(rows), "git_dirty": git["dirty"]}))


if __name__ == "__main__":
    main()
