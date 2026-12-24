"""Rerun the recorded storm results that the current code no longer gives (DL-159).

Two changes left recorded rows behind:

* **DL-158:** RECOVERY is left only with valid, low radiation. It changes the mode history of
  35 of the 159 distinct supervisor input sequences (``MODE_CHANGES``, ``TUNING_CHANGES`` and
  the P-C runs of May 2024). Every recorded run of those sequences is rerun.
* **DL-155:** the B4 rows of ``storm_replay.csv`` and ``per_spacecraft_risk_cases.csv`` predate
  the B4 correction of DL-095. The B4 rows are rerun for all ten seeds and all ten cases, with
  B0 and B4 + re-sync on P-A, P-B and P-C as references (never recorded before).

Unchanged configurations are rerun only (a) where a summary needs something its recorded row
does not hold (which tasks a QUIET run completed; the raw runs behind ``negative_results.json``
and ``storm_diagnostics.json``) and (b) as controls. All other rows are reused. One simulation
serves every study with the same configuration hash; each study's own ``run_one`` turns it into
that study's row, and each study's own summary function gives its intervals and verdicts. Until
its stage has run, an out-of-date row is withdrawn, not reused.

**Expectations, stated before any recorded run** (``expectations`` evaluates C3 - C9):

* **C1 (gate):** every QUIET run and every configuration predicted unchanged gives its
  recorded row again, in every column but the wall time. These runs go first. A difference
  stops the script, because the reuse of the other recorded rows rests on this.
* **C2 (gate):** no payload step in a protected mode, in any run. Not every study's rows count
  such steps: a configuration without a count is reported as not measured, never as 0 (DL-161).
* **C3:** hazard time is the recorded one in every run: it does not depend on behaviour.
* **C4:** unprotected hazard does not rise for any spacecraft in any run.
* **C5:** in every DL-158 configuration protected time falls for no spacecraft and rises for at
  least one.
* **C6:** in the DL-155 rows (P-C excepted) protection is as recorded: the hazard and protected
  time of ``storm_replay.csv`` and every column of ``per_spacecraft_risk.csv``.
* **C7:** utility in the DL-158 configurations does not rise, and falls by at most 20 points of
  about 1 136.
* **C8:** in the DL-155 storm replays B4 keeps 366 - 382 points; B0 and B4 + re-sync keep at
  least 900.
* **C9:** no verdict of a study with a stated rule changes (handover, multi-storm, shorter
  protection and its tuning choice, held-out E1 - E5, re-sync R1 - R6, B4 status F1 - F6).
  The ablation study states none. Its pooled "no reconciliation" interval ends within 0.001
  of zero under both planners, so whether it includes zero may change. C9 is judged on the
  verdicts themselves: held or not, rejected or not, hazard identical or not, and the chosen
  setting. Which runs fail an expectation, and the counts behind it, are details: changed ones
  are listed separately and do not decide C9.

Each expectation lists the runs it covers but could not measure, by study (DL-161). C9 also names
the verdicts that no rerun can change, because they use no replaced row, and is left open while
verdicts wait for a later stage.

These are not blind: DL-158 and DL-155 ran 30 of the DL-158 configurations and about 20 of the
DL-155 ones before (unrecorded, nearly all seed 1). C4, C5, C7 and C8 generalise what they
showed.

**Rules.** A recorded run needs a clean tree, as in ``resumable.py``; from a dirty one only
``--preview`` runs, whose files are marked as a preview and are not served as current. Rows are
written before anything is judged. A study is summarised only from complete rows: a planner with
rows still to be rerun is left out. All changes of verdict are listed, expected or not. Nothing
is written under ``docs/results``.

Writes to ``--out``: ``rerun_current_runs.csv`` (old and new values side by side), one table per
study with the rerun rows (the recorded name and columns), the summaries computed with them,
``storm_replay_reference.csv``, ``rerun_current_verdicts.json`` and ``rerun_current_meta.json``.
With ``--stage`` the side-by-side and verdict files carry the stage in their name, and a later
stage keeps the rows of the recorded earlier one. To record the campaign, copy these files (not
``partial/``) to ``docs/results/rerun_current/``; ``current_results.py`` then serves the new
values.

    uv run python scripts/experiments/rerun_current.py --list
    uv run python scripts/experiments/rerun_current.py --out /tmp/rerun --stage 1
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import hashlib
import json
import resource
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ablation_study as ab  # noqa: E402
import b4_status_fix as b4  # noqa: E402
import current_results as cr  # noqa: E402
import handover_comparison as hc  # noqa: E402
import heldout_comparison as he  # noqa: E402
import multi_storm_comparison as ms  # noqa: E402
import negative_results as nr  # noqa: E402
import per_spacecraft_risk_study as ps  # noqa: E402
import protection_comparison as pc  # noqa: E402
import protection_tuning as pt  # noqa: E402
import recorded_diagnostics as rd  # noqa: E402
import resync_comparison as rs  # noqa: E402
import spread_formation as sp  # noqa: E402
import storm_diagnostics as sd  # noqa: E402
import storm_replay_comparison as sr  # noqa: E402
import verdict_inputs  # noqa: E402
from resumable import progress_line, provenance, run_jobs  # noqa: E402

RESULTS = ROOT / "docs" / "results"
B3, B4, B0 = "cbba_b3_timeout", "rule_b4", "static_b0"
Job = tuple[Any, ...]
Row = dict[str, Any]

# -- which recorded runs DL-158 changes ----------------------------------------------------
#: protection arm -> storms whose mode history changes. The handover arm protects as the
#: baseline does; planner, seed, spacing and the B4 options do not matter.
MODE_CHANGES = {
    "baseline": {"jul18_2023", "jul29_2023", "mar23_2024"},
    "shorter": {"20241025"},
    "no_lookahead": {"jul18_2023", "jul29_2023", "jan29_2024", "mar23_2024", "may2024",
                     "20240606", "20241025", "20241119", "20250330", "20251109", "20260117"},
    "no_forecast": {"20241025", "20260117"},
}  # fmt: skip
TUNING_CHANGES = {"pt:300:300:q90", "pt:600:300:q90", "pt:1200:300:ratio_0.9", "pt:1200:300:q90",
                  "pt:1200:600:none", "pt:1200:600:ratio_0.9", "pt:1200:600:q90"}  # fmt: skip


def storm_changes(storm: str, arm: str) -> bool:
    return storm in MODE_CHANGES.get("baseline" if arm == "handover" else arm, ())


def spread_changes(arm: str) -> bool:
    return storm_changes(sp.STORM, arm)


# -- the studies --------------------------------------------------------------------------
@dataclass(frozen=True)
class Study:
    """One recorded study: its runs (as the key of the recorded row, or its own job), their
    configuration and row functions, and whether DL-158 changes a run."""

    file: str | None
    jobs: Callable[[], list[Job]]
    config: Callable[[Job, Path], Row]
    run: Callable[[Job, Path], Row]
    changes: Callable[[Job], bool]
    #: wraps the simulation to read its internals, so it needs a simulation of its own
    instrumented: bool = False


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _replay_reference(job: Job) -> Row:
    """May 2024 under B0, or under B4 + re-sync (``rs.SYNC``)."""
    variant, method, seed = job
    planner = B4 if method == "b4_resync" else method
    raw = sr.scenario_config(variant, planner, seed, _sha(sr.SERIES))
    if method == "b4_resync":
        raw["agents"]["ownership_sync"] = dict(rs.SYNC)
    return raw


def _run_replay_reference(job: Job) -> Row:
    raw = _replay_reference(job)
    with patched(sr, scenario_config=lambda *_: copy.deepcopy(raw)):
        return sr.run_one((*job, _sha(sr.SERIES)))


def _pair_changes(job: Job) -> bool:
    group, storm, arm = job[:3]
    return spread_changes(arm) if group == "spread" else storm_changes(storm, arm)


def _negative_changes(job: Job) -> bool:
    group, storm, _ = job
    return storm_changes(storm, "baseline") if group == "latency" else _pair_changes(job)


STUDIES: dict[str, Study] = {
    "storm_replay": Study(
        "storm_replay.csv",
        lambda: [(v[0], p, s) for v in sr.VARIANTS for p in sr.PLANNERS for s in range(1, 11)],
        lambda j, _: sr.scenario_config(*j, _sha(sr.SERIES)),
        lambda j, _: sr.run_one((*j, _sha(sr.SERIES))),
        lambda j: j[0] == "P-C",
    ),
    "storm_replay_reference": Study(
        None,
        lambda: [(v, m, s) for v in ("P-A", "P-B", "P-C") for m in (B0, "b4_resync")
                 for s in (1, 2, 3)],
        lambda j, _: _replay_reference(j),
        lambda j, _: _run_replay_reference(j),
        lambda j: False,
    ),
    "per_spacecraft_risk": Study(
        "per_spacecraft_risk_cases.csv",
        lambda: [(c,) for c in ps.CASES],
        lambda j, _: ps.config(j[0], _sha(sr.SERIES)),
        lambda j, _: ps.run_case((j[0], _sha(sr.SERIES))),
        lambda j: False,
    ),
    "handover": Study(
        "handover_runs.csv",
        lambda: [j[:5] for j in hc.jobs("")],
        lambda j, _: hc.config(*j, _sha(sr.SERIES)),
        lambda j, _: hc.run_one((*j, _sha(sr.SERIES))),
        lambda j: j[1] == "P-C",
    ),
    "protection_tuning": Study(
        "protection_tuning.csv",
        lambda: [(a, s) for a in pt.ARMS for s in pt.SEEDS],
        lambda j, _: pt.config(*j, _sha(pt.SERIES)),
        lambda j, _: pt.run_one((*j, _sha(pt.SERIES))),
        lambda j: j[0] in TUNING_CHANGES,
    ),
    "multi_storm": Study(
        "multi_storm_runs.csv",
        lambda: [(st, p, a, s) for p in ms.PLANNERS for st in ms.STORMS for a in ms.ARMS
                 for s in ms.SEEDS],
        lambda j, _: ms.config(*j),
        lambda j, _: ms.run_one(j),
        lambda j: storm_changes(j[0], "handover" if j[2] == "candidate" else j[2]),
    ),
    "protection": Study(
        "protection_runs.csv",
        lambda: [(st, p, a, s) for p in pc.PLANNERS for st in pc.STORMS for a in pc.ARMS
                 for s in pc.SEEDS],
        lambda j, _: pc.config(*j),
        lambda j, _: pc.run_one(j),
        lambda j: storm_changes(j[0], "shorter" if j[2] == "candidate" else j[2]),
    ),
    "ablation": Study(
        "ablation_runs.csv", lambda: list(ab.jobs()), lambda j, _: ab.config(*j),
        lambda j, _: ab.run_one(j), lambda j: storm_changes(j[0], j[2]),
    ),
    "heldout": Study(
        "heldout_runs.csv", lambda: list(he.jobs(sorted(he.held_out_storms()))),
        lambda j, _: he.config(*j), lambda j, _: he.run_one(j),
        lambda j: storm_changes(j[0], j[2]),
    ),
    "spread": Study(
        "spread_runs.csv",
        lambda: [(k, a, s) for k in sp.SPACINGS_KM for a in sp.ARMS for s in sp.SEEDS],
        lambda j, _: sp.config(*j), lambda j, _: sp.run_one(j), lambda j: spread_changes(j[1]),
    ),
    "resync": Study(
        "resync_runs.csv", lambda: list(rs.jobs()), lambda j, _: rs.config(j),
        lambda j, _: rs.run_one(j), _pair_changes,
    ),
    "b4_status": Study(
        "b4_status_runs.csv", lambda: list(b4.jobs()), lambda j, _: b4.config(j),
        lambda j, _: b4.run_one(j), _pair_changes,
    ),
    "negative": Study(
        None, lambda: list(nr.jobs()), lambda j, folder: nr.config(j, folder),
        lambda j, folder: nr.run_one(j, str(folder)), _negative_changes, instrumented=True,
    ),
    "recorded_diagnostics": Study(
        None, lambda: list(rd.JOBS), lambda j, _: rd.config(j), lambda j, _: rd.run_one(j),
        lambda j: spread_changes(j[2]), instrumented=True,
    ),
    "storm_diagnostics": Study(
        None, lambda: list(sd.RUNS),
        lambda j, _: pc.config(j[0], sd.PLANNER, j[1], sd.SEED), lambda j, _: sd.run_one(j),
        lambda j: storm_changes(j[0], "shorter" if j[1] == "candidate" else j[1]),
    ),
}  # fmt: skip


# -- scope --------------------------------------------------------------------------------
@dataclass(frozen=True)
class Entry:
    """One run of one study. ``role``: ``DL-158``, ``DL-155``, ``reference`` (new
    configurations), ``pairing`` (unchanged, but its recorded row lacks what a summary
    needs) or ``control`` (unchanged, rerun to test the reuse of the others)."""

    study: str
    job: Job
    role: str


CHANGING = ("DL-158", "DL-155")
UNCHANGED = ("pairing", "control")
#: controls beyond the pairing runs: each covers recorded rows that no other run here tests
CONTROLS: tuple[tuple[str, Job], ...] = (
    ("storm_replay", ("QUIET", B3, 1)),  # the oldest recorded code (fc27fa3)
    ("storm_replay", ("P-A", B3, 1)),
    ("handover", ("S11-H", "P-B", B3, "baseline", 1)),
    ("ablation", ("jan29_2024", B3, "no_forecast", 1)),
    ("heldout", ("20240606", B3, "baseline", 1)),
    ("heldout", ("20241007", B3, "no_lookahead", 1)),
    ("heldout", ("20240606", B0, "baseline", 1)),
    ("heldout", ("20241007", B4, "no_lookahead", 1)),
    ("ablation", ("jul29_2023", B4, "no_hysteresis", 1)),
    ("protection", ("jul18_2023", B4, "candidate", 1)),
    ("protection_tuning", ("quiet", 1)),
    ("protection_tuning", ("baseline", 1)),
)
#: the storms for which ``negative_results.analyse`` is computed again: all with a changed run
NEGATIVE_HELDOUT = ("20240606", "20241025", "20250330", "20251109", "20260117")
NEGATIVE_LATENCY = ("jul18_2023",)


def _negative_needed(job: Job) -> bool:
    group, storm, arm = job
    if group == "latency":
        return storm in NEGATIVE_LATENCY
    pairs = arm in ("quiet", "baseline", "no_lookahead", "no_forecast")
    return pairs and (group != "heldout" or storm in NEGATIVE_HELDOUT)


def entries() -> list[Entry]:
    out: dict[tuple[str, Job], str] = {}

    def add(study: str, job: Job, role: str) -> None:
        out.setdefault((study, job), role)

    for name, study in STUDIES.items():
        for job in study.jobs():
            if study.changes(job):
                add(name, job, "DL-158")
    for job in STUDIES["storm_replay"].jobs():
        if job[1] == B4 and job[0] != "QUIET":
            add("storm_replay", job, "DL-155")
        elif job[1] == B4 and job[2] <= 3:
            add("storm_replay", job, "control")
    for job in STUDIES["per_spacecraft_risk"].jobs():
        add("per_spacecraft_risk", job, "DL-155")
    for job in STUDIES["storm_replay_reference"].jobs():
        add("storm_replay_reference", job, "reference")
    for name in ("resync", "b4_status"):  # the pairs need the tasks that QUIET completed
        for _, job in [k for k in out if k[0] == name]:
            add(name, (*job[:2], "quiet", "b4", job[4]), "pairing")
    for job in STUDIES["negative"].jobs():
        if _negative_needed(job):
            add("negative", job, "pairing")
    for job in STUDIES["storm_diagnostics"].jobs():
        add("storm_diagnostics", job, "pairing")
    for name, job in CONTROLS:
        add(name, job, "control")
    return [Entry(s, j, r) for (s, j), r in out.items()]


@dataclass(frozen=True)
class Unit:
    """One configuration and the runs it serves."""

    config_hash: str
    planner: str
    entries: tuple[Entry, ...]
    folder: str  # the latency series of negative_results.py

    @property
    def unchanged(self) -> bool:
        return all(e.role in UNCHANGED for e in self.entries)

    @property
    def stage(self) -> int:
        return 2 if self.planner == B3 else 1

    @property
    def simulations(self) -> int:
        return max(sum(STUDIES[e.study].instrumented for e in self.entries), 1)


def units(folder: Path) -> list[Unit]:
    """The runs grouped by configuration hash: B3 last, the unchanged ones first."""
    from astramesh.core.config import NominalOperationsScenario, parse_scenario

    groups: dict[str, list[Entry]] = {}
    planner: dict[str, str] = {}
    for e in entries():
        cfg = parse_scenario(STUDIES[e.study].config(e.job, folder))
        assert isinstance(cfg, NominalOperationsScenario)
        groups.setdefault(cfg.config_hash(), []).append(e)
        planner[cfg.config_hash()] = cfg.operations.algorithm
    out = [Unit(h, planner[h], tuple(es), str(folder)) for h, es in groups.items()]
    for u in out:
        if any(e.role in UNCHANGED for e in u.entries) and not u.unchanged:
            raise ValueError(f"{u.config_hash}: predicted both changed and unchanged")
    return sorted(out, key=lambda u: (u.stage, not u.unchanged))


# -- running ------------------------------------------------------------------------------
@contextlib.contextmanager
def patched(module: Any, **names: Any) -> Iterator[None]:
    old = {k: getattr(module, k) for k in names}
    for k, v in names.items():
        setattr(module, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(module, k, v)


@contextlib.contextmanager
def shared_simulation() -> Iterator[dict[str, tuple[Any, list[Any], float]]]:
    """Simulate each configuration once: a later call with the same configuration hash gets
    the finished run and a copy of its events. Yields the finished runs by hash."""
    from astramesh.scenarios import nominal_operations as nops

    real = nops.run_nominal_operations
    done: dict[str, tuple[Any, list[Any], float]] = {}

    def run(cfg: Any, streams: Any, log: Any) -> Any:
        h = cfg.config_hash()
        if h not in done:
            t0 = time.perf_counter()
            result = real(cfg, streams, log)
            done[h] = (result, list(log), time.perf_counter() - t0)
        else:
            log._events.extend(done[h][1])
        return done[h][0]

    with patched(nops, run_nominal_operations=run):
        yield done


def run_unit(unit: Unit) -> dict[str, Any]:
    """Every row of one configuration, each from its study's own function."""
    rows: list[tuple[Entry, Row]] = []
    n_sim = 0
    with shared_simulation() as done:
        for e in sorted(unit.entries, key=lambda e: not STUDIES[e.study].instrumented):
            if STUDIES[e.study].instrumented:
                done.pop(unit.config_hash, None)
            n_sim += unit.config_hash not in done
            row = STUDIES[e.study].run(e.job, Path(unit.folder))
            if set(done) != {unit.config_hash}:
                raise RuntimeError(f"{e}: another configuration was run")
            wall = round(done[unit.config_hash][2], 1)
            for r in (row, row.get("row")):  # the simulation's wall time, not the row's
                if isinstance(r, dict) and "wall_s" in r:
                    r["wall_s"] = wall
            rows.append((e, row))
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    return {"config_hash": unit.config_hash, "rows": rows, "n_simulations": n_sim,
            "sim_wall_s": wall, "worker_peak_mb": round(peak_mb)}  # fmt: skip


# -- tables -------------------------------------------------------------------------------
TEXT = {"group", "storm", "scenario", "forecast", "planner", "arm", "variant", "case",
        "spacecraft", "config_hash", "protection_digest"}  # fmt: skip


def _value(x: Any) -> Any:
    """A CSV cell as the number or truth value the study's script had; other text stays."""
    if not isinstance(x, str):
        return x
    if x in ("True", "False"):
        return x == "True"
    for kind in (int, float):
        with contextlib.suppress(ValueError):
            return kind(x)
    return x


def typed(rows: Sequence[Row]) -> list[Row]:
    return [{k: v if k in TEXT else _value(v) for k, v in r.items()} for r in rows]


def as_recorded(name: str, row: Row) -> Row:
    """``row`` with the columns of the recorded table ``name`` that it holds."""
    header = list(cr.read(RESULTS / name)[0])
    return {k: json.dumps(row[k]) if isinstance(row[k], list) else row[k]
            for k in header if k in row}  # fmt: skip


def study_rows(e: Entry, result: Row) -> dict[str, list[Row]]:
    """Recorded table -> the rows of it that one run gives."""
    if e.study == "per_spacecraft_risk":
        cases, per = "per_spacecraft_risk_cases.csv", "per_spacecraft_risk.csv"
        return {cases: [as_recorded(cases, result["row"])],
                per: [as_recorded(per, r) for r in result["per"]]}  # fmt: skip
    file = STUDIES[e.study].file
    return {} if file is None else {file: [as_recorded(file, result)]}


def _cell(column: str, x: Any) -> Any:
    if column in TEXT:
        return str(x)
    x = _value(x)
    return json.loads(x) if isinstance(x, str) and x[:1] in ("{", "[") else x


def differences(old: Row, new: Row) -> list[str]:
    """Columns of ``new`` that differ from the recorded row, the wall time apart. Where the
    new row leaves a column empty it was not measured; the recorded files hold a 0 (DL-156)."""
    out = []
    for k in new:
        if k in ("wall_s", "retention"):  # retention: computed from the merged table
            continue
        a, b = _cell(k, old[k]), _cell(k, new[k])
        if a != b and not (b == "" and a == 0):
            out.append(k)
    return out


def _per_sc(x: Any) -> dict[str, float]:
    """A per-spacecraft JSON cell, or a formation total as one entry."""
    x = _cell("", x)
    return x if isinstance(x, dict) else {"all": float(x)}


def protection(row: Row) -> dict[str, dict[str, float]]:
    """Hazard, unprotected hazard and protected time of a row, as far as it holds them [s];
    per spacecraft where the table does. ``storm_replay.csv`` and ``handover_runs.csv`` do not
    count protected steps without a flux record (at most 1 200 s a run), so neither does this."""
    out: dict[str, dict[str, float]] = {}
    if row.get("hazard_s") in (None, "", "{}"):
        return out
    out["hazard"] = _per_sc(row["hazard_s"])
    if "protected_in_hazard_s" in row:  # storm_replay.csv
        inside = _per_sc(row["protected_in_hazard_s"])
        outside = _per_sc(row["protected_outside_hazard_s"])
        out["unprotected"] = {a: v - inside[a] for a, v in out["hazard"].items()}
        out["protected"] = {a: v + outside[a] for a, v in inside.items()}
        return out
    unprotected = row.get("unprotected_by_sc") or row.get("unprotected_hazard_s")
    if unprotected not in (None, ""):
        out["unprotected"] = _per_sc(unprotected)
    if row.get("protected_s") not in (None, ""):
        out["protected"] = _per_sc(row["protected_s"])
    elif "false_protection_s" in row and "unprotected" in out:  # handover_runs.csv
        inside_all = sum(out["hazard"].values()) - sum(out["unprotected"].values())
        out["protected"] = {"all": inside_all + float(row["false_protection_s"])}
    return out


SIDE = ("utility", "n_completed", "n_duplicates", "bytes_sent", "protection_digest")


def side_by_side(e: Entry, config_hash: str, file: str, old: Row, new: Row) -> Row:
    out: Row = {"study": e.study, "file": file, "key": "|".join(cr.key(file, new)),
                "role": e.role, "config_hash": config_hash}  # fmt: skip
    for c in SIDE:
        out[f"old_{c}"], out[f"new_{c}"] = old.get(c, ""), new.get(c, "")
    a, b = protection(old), protection(new)
    for q in ("hazard", "unprotected", "protected"):
        for tag, p in (("old", a), ("new", b)):
            out[f"{tag}_{q}_s"] = sum(p[q].values()) if q in p else ""
        change = [b[q][x] - a[q][x] for x in b[q]] if q in a and q in b else []
        out[f"{q}_change_s_min"] = min(change) if change else ""
        out[f"{q}_change_s_max"] = max(change) if change else ""
    out["changed_columns"] = json.dumps(differences(old, new))
    return out


# -- each study's own summary and verdicts ------------------------------------------------
Summary = tuple[dict[str, list[Row]], dict[str, Any]]  # tables by recorded name, verdicts


def side(row: Row) -> str:
    lo, hi = row["ci_lo"], row["ci_hi"]
    if lo in (None, "") or hi in (None, ""):
        return "no interval"
    return "above 0" if lo > 0 else "below 0" if hi < 0 else "includes 0"


def _handover_rule(row: Row) -> str:
    """DL-094: rejected if the interval includes 0 or lies below it."""
    return "not rejected" if row["ci_lo"] > 0 else "rejected"


def sum_storm_replay(rows: list[Row]) -> Summary:
    sr.add_retention(rows)
    return {"storm_replay_summary.csv": sr.summarize(rows)}, {}


def sum_handover(rows: list[Row]) -> Summary:
    out = hc.summarize(rows)
    main = ("S11-H", "P-B", "candidate", "utility")
    verdicts = {f"{r['planner']}/hypothesis": _handover_rule(r) for r in out
                if (r["scenario"], r["forecast"], r["arm"], r["utility_kind"]) == main}  # fmt: skip
    return {"handover_summary.csv": out, "handover_value.csv": hc.value_rows(rows)}, verdicts


def sum_multi_storm(rows: list[Row]) -> Summary:
    out = ms.summarize(rows)
    verdicts: dict[str, Any] = {}
    for r in out:
        if r["scope"].startswith("pooled"):
            verdicts[f"{r['planner']}/hypothesis/{r['scope']}"] = _handover_rule(r)
        else:
            verdicts[f"{r['planner']}/hazard_identical/{r['scope']}"] = bool(r["hazard_identical"])
    return {"multi_storm_summary.csv": out}, verdicts


def sum_protection(rows: list[Row]) -> Summary:
    out = pc.summarize(rows)
    verdicts = {f"{r['planner']}/hypothesis/{r['scope']}": r["verdict"] for r in out
                if "verdict" in r}  # fmt: skip
    return {"protection_summary.csv": out}, verdicts


def sum_protection_tuning(rows: list[Row]) -> Summary:
    out, chosen = pt.summarize(rows)
    return {"protection_tuning_summary.csv": out}, {f"{B4}/chosen": chosen}


def sum_ablation(rows: list[Row]) -> Summary:
    out = ab.summarize(rows)
    verdicts = {f"{r['planner']}/interval/{r['ablation']}": side(r) for r in out
                if r["scope"] == "pooled over storms"}  # fmt: skip
    return {"ablation_summary.csv": out}, verdicts


def sum_heldout(rows: list[Row]) -> Summary:
    meta = json.loads((RESULTS / "heldout_meta.json").read_text())
    out = he.summarize(rows, meta["processing"])
    verdicts: dict[str, Any] = {f"{r['planner']}/interval/{r['compared']}/{r['scope']}": side(r)
                                for r in out if r["scope"].startswith("pooled")}  # fmt: skip
    for k, v in he.expectations(out, rows).items():
        verdicts |= {f"all/{k}/{x}": y for x, y in v.items() if x != "rule"}
    return {"heldout_summary.csv": out}, verdicts


def sum_spread(rows: list[Row]) -> Summary:
    return {"spread_summary.csv": sp.summarize(rows)}, {}


SUMMARIES: dict[str, Callable[[list[Row]], Summary]] = {
    "storm_replay": sum_storm_replay,
    "handover": sum_handover,
    "protection_tuning": sum_protection_tuning,
    "multi_storm": sum_multi_storm,
    "protection": sum_protection,
    "ablation": sum_ablation,
    "heldout": sum_heldout,
    "spread": sum_spread,
}
PAIRS: dict[str, tuple[ModuleType, str, tuple[str, ...]]] = {  # pairs table and its key
    "resync": (rs, "resync_pairs.csv", ("group", "storm", "arm", "seed")),
    "b4_status": (b4, "b4_status_pairs.csv", ("group", "storm", "arm", "seed", "variant")),
}


def pair_verdicts(study: str, prs: list[Row]) -> dict[str, Any]:
    """The study's own expectations over its pairs, one key per scope and expectation."""
    return {f"{scope}/{k}": v for scope, d in PAIRS[study][0].expectations(prs).items()
            for k, v in d.items()}  # fmt: skip


def new_pairs(study: str, rows: Sequence[Row]) -> list[Row]:
    """The study's pairs over rerun ``rows`` (every variant of an arm, and its B4 QUIET)."""
    if study == "resync":  # it pairs QUIET with itself too; that pair is dropped
        rows = [*rows, *({**r, "variant": "b4_resync"} for r in rows if r["arm"] == "quiet")]
    return [p for p in PAIRS[study][0].pairs(list(rows)) if p["arm"] != "quiet"]


def merge_pairs(study: str, new: Sequence[Row]) -> list[Row]:
    _, file, keys = PAIRS[study]
    by = {tuple(str(p[k]) for k in keys): p for p in new}
    out = [by.pop(tuple(str(p[k]) for k in keys), p) for p in typed(cr.read(RESULTS / file))]
    if by:
        raise ValueError(f"{study}: pairs without a recorded one: {sorted(by)}")
    return out


def negative_analysis(results: list[Row]) -> Row:
    """``negative_results.analyse`` over the storms rerun here."""
    held = he.held_out_storms()
    with patched(
        nr,
        held_out_storms=lambda: {s: held[s] for s in NEGATIVE_HELDOUT},
        LATENCY_STORMS=NEGATIVE_LATENCY,
        DL115_RUNS=tuple(r for r in nr.DL115_RUNS if r[0] in NEGATIVE_HELDOUT),
    ):
        out: Row = json.loads(json.dumps(nr.analyse(results)))
    return out


def merge_negative(recorded: Row, part: Row) -> Row:
    """``negative_results.json`` with the recomputed entries in place of the recorded ones."""
    out = copy.deepcopy(recorded)
    keys = ("group", "storm", "arm")
    new = {tuple(p[k] for k in keys): p for p in part["prevalence"]}
    out["prevalence"] = [new.pop(tuple(p[k] for k in keys), p) for p in out["prevalence"]]
    if new:
        raise ValueError(f"no recorded entry for {sorted(new)}")
    for n in ("N1", "N2", "N3", "N4", "N5", "N6"):
        if not set(part[n]) <= set(out[n]):
            raise ValueError(f"{n}: no recorded entry for {sorted(set(part[n]) - set(out[n]))}")
        out[n].update(part[n])
    return out


def diagnostics(new: dict[str, Row]) -> Row:
    """``recorded_diagnostics.json`` with the rerun runs in place, and its own verdicts."""
    recorded = json.loads((RESULTS / "recorded_diagnostics.json").read_text())
    runs = {**recorded["runs"], **json.loads(json.dumps(new, default=str))}
    return {"verdict_inputs": rd.verdicts(runs), "runs": runs}


def _flat(d: Any, at: str = "") -> dict[str, Any]:
    if isinstance(d, dict) and d:
        return {k: v for x, y in d.items() for k, v in _flat(y, f"{at}/{x}" if at else x).items()}
    return {at: d}


def verdict_changes(old: Row, new: Row) -> list[Row]:
    """Every verdict of ``new`` that differs from ``old``."""
    a, b = (json.loads(json.dumps(_flat(x) if x else {})) for x in (old, new))
    return [{"verdict": k, "recorded": a.get(k), "current": v}
            for k, v in b.items() if k not in a or a[k] != v]  # fmt: skip


# -- judging ------------------------------------------------------------------------------
def is_verdict(name: str) -> bool:
    """A verdict itself, or the side of zero of an interval. The other entries are details:
    which runs fail, counts, and the measured inputs of ``recorded_diagnostics.json``."""
    return any(x in ("held", "hypothesis", "hazard_identical", "chosen", "interval")
               or x.startswith("F1_fewer") for x in name.split("/"))  # fmt: skip


#: studies whose verdicts follow a stated rule (C9); in the held-out study only E1 - E5 do
RULED = ("handover", "multi_storm", "protection", "protection_tuning", "resync", "b4_status")


#: the columns that count payload steps in a protected mode (C2)
PAYLOAD = ("payload_steps_in_protected_modes", "protected_payload_steps")


def unsafe(row: Row) -> list[str] | None:
    """C2: the counts that are not 0; None if the row holds no count of payload steps in a
    protected mode, so that it says nothing about C2 (DL-161)."""
    cols = (*PAYLOAD, "confirmed_while_available")
    bad = [f"{c} = {row[c]}" for c in cols if int(row.get(c) or 0) != 0]
    measured = any(row.get(c) not in (None, "") for c in PAYLOAD)
    return bad if bad or measured else None


def payload_gate(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """C2 over ``results``. A configuration is measured if a row of any of its studies is;
    ``not_measured`` counts the runs without a count, by study."""
    failures: list[str] = []
    missing: Counter[str] = Counter()
    n = 0
    for r in results:
        found = [(e, unsafe(row.get("row", row))) for e, row in r["rows"]]
        failures += [
            "/".join(map(str, (e.study, *e.job, x))) for e, bad in found for x in bad or ()
        ]
        missing.update(e.study for e, bad in found if bad is None)
        n += any(bad is not None for _, bad in found)
    return {"held": not failures if n else None, "n": n, "n_not_measured": len(results) - n,
            "failures": failures, "not_measured": dict(missing)}  # fmt: skip


def gates_text(results: Sequence[dict[str, Any]]) -> str:
    """What C1 and C2 showed, once neither fails."""
    same = [r for r in results if all(e.role in UNCHANGED for e, _ in r["rows"])]
    part = sum(all(STUDIES[e.study].file is None for e, _ in r["rows"]) for r in same)
    c2 = payload_gate(results)
    text = f"C1 holds for {len(same)} unchanged configurations"
    if part:
        text += f", {part} of them compared only by utility or completed tasks"
    text += f"; C2 holds for {c2['n']} configurations"
    if c2["n_not_measured"]:
        runs = ", ".join(f"{s} {n}" for s, n in sorted(c2["not_measured"].items()))
        text += f" and is not measured for {c2['n_not_measured']} (runs without a count: {runs})"
    return text


def verdict_cover(verdicts: dict[str, Row], incomplete: Collection[str]) -> dict[str, Any]:
    """C9: how many ruled verdicts were judged from rerun rows, which use no replaced row, and
    which wait for the rows of another stage."""
    me = sys.modules[__name__]
    judged, unused, waiting = 0, [], []
    for study in (*RULED, "heldout"):
        if study not in verdicts and study not in incomplete:
            continue  # another stage judges it, or no row of it is here
        if study in PAIRS:
            recorded = pair_verdicts(study, typed(cr.read(RESULTS / PAIRS[study][1])))
        else:
            recorded = SUMMARIES[study](typed(cr.read(RESULTS / (STUDIES[study].file or ""))))[1]
        now = verdict_inputs.flat(me, verdicts.get(study, {}))
        fixed = verdict_inputs.untouched(me, study)
        for v in verdict_inputs.flat(me, recorded):
            if not verdict_inputs.ruled(me, study, v):
                continue
            if v in fixed:
                unused.append(f"{study}: {v}")
            elif v in now:
                judged += 1
            else:
                waiting.append(f"{study}: {v}")
    return {"n_verdicts": judged, "use_no_rerun_row": unused, "waiting": waiting}


def expectations(
    side_rows: Sequence[Row], reference: Sequence[Row], changes: dict[str, list[Row]],
    runs: Sequence[Entry], cover: dict[str, Any],
) -> dict[str, Any]:  # fmt: skip
    """C3 - C9 (module docstring), each with the runs that fail it and, by study, the number of
    ``runs`` it covers but could not measure; ``held`` is None where no run tests it."""

    def run_of(study: str, key: str) -> tuple[str, str]:
        return study, key.split("|")[0] if study == "per_spacecraft_risk" else key

    def test(
        rows: Sequence[Row], bad: Callable[[Row], bool], covers: Callable[[Entry], bool]
    ) -> dict[str, Any]:
        out = [f"{r['study']}/{r['key']}" for r in rows if bad(r)]
        seen = {run_of(r["study"], r["key"]) for r in rows}
        left = Counter(e.study for e in runs if covers(e)
                       and (e.study, "|".join(map(str, e.job))) not in seen)  # fmt: skip
        return {"held": not out if rows else None, "n": len(rows), "failures": out,
                "not_measured": dict(left)}  # fmt: skip

    def storm(e: Entry) -> bool:
        return not {"quiet", "QUIET"} & set(map(str, e.job))

    def is_replay(e: Entry) -> bool:
        return e.study == "storm_replay" and e.role in CHANGING and e.job[1] == B4

    def moved(r: Row, q: str) -> bool:
        return r[f"{q}_change_s_max"] != "" and any(
            r[f"{q}_change_s_{end}"] != 0 for end in ("min", "max"))  # fmt: skip

    def measured(rows: Sequence[Row], q: str) -> list[Row]:
        return [r for r in rows if r[f"{q}_change_s_max"] != ""]

    x6 = [r for r in side_rows if r["role"] == "DL-158"]
    x7 = [r for r in side_rows if r["role"] == "DL-155"]
    # the B4 storm replays carry the DL-095 change, whichever role they have
    replay = [r for r in side_rows if r["study"] == "storm_replay" and r["role"] in CHANGING
              and r["key"].split("|")[1] == B4]  # fmt: skip
    rest = [r for r in x6 if r["new_utility"] != "" and not any(r is q for q in replay)]
    ruled = {s: [c for c in v if s in RULED or c["verdict"].startswith("all/")]
             for s, v in changes.items() if s in (*RULED, "heldout")}  # fmt: skip
    return {
        "C3_hazard_as_recorded": test(
            measured(side_rows, "hazard"), lambda r: moved(r, "hazard"), storm),
        "C4_unprotected_hazard_does_not_rise": test(
            measured(side_rows, "unprotected"), lambda r: r["unprotected_change_s_max"] > 0,
            storm),
        "C5_protected_time_rises": test(
            measured(x6, "protected"),
            lambda r: r["protected_change_s_min"] < 0 or r["protected_change_s_max"] <= 0,
            lambda e: e.role == "DL-158"),
        "C6_protection_as_recorded_in_x7_rows": test(
            [r for r in x7 if r["file"] != "per_spacecraft_risk_cases.csv"],
            lambda r: moved(r, "protected") or moved(r, "unprotected")
            or (r["file"] == "per_spacecraft_risk.csv" and r["changed_columns"] != "[]"),
            lambda e: e.role == "DL-155"),
        "C7_utility_falls_by_at_most_20": test(
            rest, lambda r: not -20 <= float(r["new_utility"]) - float(r["old_utility"]) <= 0,
            lambda e: e.role == "DL-158" and not is_replay(e)),
        "C8_b4_keeps_366_to_382": test(
            replay, lambda r: not 366 <= float(r["new_utility"]) <= 382, is_replay),
        "C8_references_keep_900": test(
            [{"study": "storm_replay_reference", "utility": r["utility"],
              "key": f"{r['variant']}|{r['planner']}|{r['seed']}"} for r in reference],
            lambda r: r["utility"] < 900, lambda e: e.role == "reference"),
        "C9_no_ruled_verdict_changes": {
            "held": False if any(ruled.values())
            else None if cover["waiting"] or not cover["n_verdicts"] else True,
            "n": len(ruled),
            "failures": [f"{s}: {c['verdict']}" for s, v in ruled.items() for c in v], **cover},
    }  # fmt: skip


# -- collecting ---------------------------------------------------------------------------
Keys = list[tuple[str, ...]]


def out_of_date(study: str) -> Keys:
    """The keys of the recorded rows that need new values."""
    return [tuple(map(str, e.job)) for e in entries() if e.study == study and e.role in CHANGING]


def evaluate(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """All outputs of the campaign from the finished ``results`` of ``run_unit``."""
    raw: dict[str, list[tuple[Entry, Row]]] = {}
    tables: dict[str, list[Row]] = {}
    side_rows: list[Row] = []
    recorded: dict[str, dict[tuple[str, ...], Row]] = {}
    for res in results:
        for e, result in res["rows"]:
            raw.setdefault(e.study, []).append((e, result))
            for file, rows in study_rows(e, result).items():
                if file not in recorded:
                    recorded[file] = {cr.key(file, r): r for r in cr.read(RESULTS / file)}
                for r in rows:
                    old = recorded[file][cr.key(file, r)]
                    side_rows.append(side_by_side(e, res["config_hash"], file, old, r))
                    if e.role in CHANGING:
                        tables.setdefault(file, []).append(r)
    out: dict[str, Any] = {"side_by_side": side_rows, "tables": tables, "withdrawn": {},
                           "summaries": {}, "verdicts": {}, "changes": {}, "documents": {},
                           "incomplete": {}}  # fmt: skip
    for study, spec in STUDIES.items():
        if spec.file is not None:
            _summarise(study, spec.file, study in raw, out)
    for study, (_, file, _) in PAIRS.items():
        if study in raw and study not in out["incomplete"]:
            prs = merge_pairs(study, new_pairs(study, [r for _, r in raw[study]]))
            old_verdicts = pair_verdicts(study, typed(cr.read(RESULTS / file)))
            out["summaries"][file] = prs
            out["verdicts"][study] = pair_verdicts(study, prs)
            out["changes"][study] = verdict_changes(old_verdicts, out["verdicts"][study])
    _add_retention(tables["storm_replay.csv"])
    _documents(raw, out)
    quiet = {r["seed"]: r["utility"] for r in typed(cr.read(RESULTS / "storm_replay.csv"))
             if (r["variant"], r["planner"]) == ("QUIET", B4)}  # fmt: skip
    out["reference"] = [{**r, "retention_of_b4_quiet": round(r["utility"] / quiet[r["seed"]], 6)}
                        for _, r in raw.get("storm_replay_reference", [])]  # fmt: skip
    everything = out["changes"]
    out["changes"] = {s: [c for c in v if is_verdict(c["verdict"])]
                      for s, v in everything.items()}  # fmt: skip
    out["changed_details"] = {s: [c for c in v if not is_verdict(c["verdict"])]
                              for s, v in everything.items()}  # fmt: skip
    out["expectations"] = {
        "C2_no_payload_step_in_protected_mode": payload_gate(results),
        **expectations(side_rows, out["reference"], out["changes"],
                       [e for r in results for e, _ in r["rows"]],
                       verdict_cover(out["verdicts"], out["incomplete"])),
    }  # fmt: skip
    return out


def _add_retention(fresh: list[Row]) -> None:
    """The recorded column ``retention`` of ``storm_replay.csv``, which its study computes from
    the whole table and not in a run (DL-161)."""
    name = "storm_replay.csv"
    merged = cr.merge(name, typed(cr.read(RESULTS / name)), typed(fresh))
    sr.add_retention(merged)
    by = {cr.key(name, r): r["retention"] for r in merged}
    for r in fresh:
        r["retention"] = by[cr.key(name, r)]


def _summarise(study: str, file: str, rerun: bool, out: dict[str, Any]) -> None:
    """Which rows of the study are still out of date; if any of it was ``rerun`` here, its
    summary and verdicts from the current rows."""
    fresh = out["tables"].setdefault(file, [])
    earlier = RESULTS / cr.FOLDER / file  # rows recorded in an earlier stage
    have = {cr.key(file, r) for r in fresh}
    if earlier.is_file():
        fresh.extend(r for r in cr.read(earlier) if cr.key(file, r) not in have)
        have = {cr.key(file, r) for r in fresh}
    missing = [k for k in out_of_date(study) if k not in have]
    out["withdrawn"][file] = missing
    if missing:
        out["incomplete"][study] = {"rows_to_rerun": len(missing)}
    if study not in SUMMARIES or not rerun:
        return
    planners = cr.KEYS[file].index("planner") if "planner" in cr.KEYS[file] else None
    if missing and planners is None:
        return
    # A planner with rows still to come is computed from its recorded rows, because the study
    # summarises both planners together, and is then left out.
    stale = set() if planners is None else {k[planners] for k in missing}
    old = typed(cr.read(RESULTS / file))
    tables, verdicts = SUMMARIES[study](cr.merge(file, old, typed(fresh)))
    _, old_verdicts = SUMMARIES[study](copy.deepcopy(old))
    drop = stale | {"all"} if stale else set()
    for name, rows in tables.items():
        out["summaries"][name] = [r for r in rows if r.get("planner") not in stale]
    out["verdicts"][study] = {k: v for k, v in verdicts.items() if k.split("/")[0] not in drop}
    out["changes"][study] = verdict_changes(old_verdicts, out["verdicts"][study])
    if stale:
        out["incomplete"][study]["planners_left_out"] = sorted(stale)


def _documents(raw: dict[str, list[tuple[Entry, Row]]], out: dict[str, Any]) -> None:
    """The JSON results that analyse several runs together, where all their runs are here."""
    want = Counter(e.study for e in entries())
    for study in ("negative", "recorded_diagnostics", "storm_diagnostics"):
        got = [r for _, r in raw.get(study, [])]
        if len(got) != want[study]:
            if got:
                out["incomplete"][study] = {"runs_to_rerun": want[study] - len(got)}
        elif study == "negative":
            recorded = json.loads((RESULTS / "negative_results.json").read_text())
            order = {j: i for i, j in enumerate(nr.jobs())}
            got.sort(key=lambda r: order[tuple(r["job"])])
            out["documents"]["negative_results.json"] = merge_negative(
                recorded, negative_analysis(got)
            )
        elif study == "recorded_diagnostics":
            recorded = json.loads((RESULTS / "recorded_diagnostics.json").read_text())
            doc = diagnostics({r["job"][0]: r for r in got})
            out["documents"]["recorded_diagnostics.json"] = doc
            out["changes"][study] = verdict_changes(
                recorded["verdict_inputs"], doc["verdict_inputs"]
            )
        else:
            out["documents"]["storm_diagnostics.json"] = sd.assemble(
                {(r["storm"], r["arm"]): r for r in got}
            )


def check_unchanged(results: Sequence[dict[str, Any]]) -> list[str]:
    """C1: runs predicted unchanged that differ from their recorded row. A run without a row
    of its own is compared with every recorded run of the same configuration."""
    by_hash = rs.recorded_by_hash(tuple(f for f in cr.KEYS if f != "per_spacecraft_risk.csv"))
    current: dict[str, dict[tuple[str, ...], Row]] = {}
    out: list[str] = []
    for res in results:
        for e, result in res["rows"]:
            if e.role not in UNCHANGED:
                continue
            name = "/".join(map(str, (e.study, *e.job)))
            tables = study_rows(e, result)
            for file, rows in tables.items():
                if file not in current:
                    current[file] = {cr.key(file, r): r for r in cr.rows(file)}
                for r in rows:
                    old = current[file][cr.key(file, r)]
                    out += [f"{name}: {c} {r[c]} != {old[c]} in {file}"
                            for c in differences(old, r)]  # fmt: skip
            if not tables:
                got = {"utility": result.get("utility"), "n_completed": len(result["completed"])}
                out += [f"{name}: {k} {got[k]} != {want[k]} in {file}"
                        for file, want in by_hash.get(res["config_hash"], [])
                        for k in got if got[k] is not None and k in want
                        and str(got[k]) != want[k]]  # fmt: skip
    return out


# -- main ---------------------------------------------------------------------------------
def estimate(todo: Sequence[Unit]) -> dict[str, float]:
    """Recorded wall time of each configuration [s]; B3 halved (DL-148). One that was never
    recorded gets the mean of its planner."""
    seen = {r["config_hash"]: float(r["wall_s"]) for file in cr.KEYS
            if file != "per_spacecraft_risk.csv" for r in cr.read(RESULTS / file)}  # fmt: skip
    out = {u.config_hash: seen[u.config_hash] * (0.5 if u.planner == B3 else 1.0)
           for u in todo if u.config_hash in seen}  # fmt: skip
    for u in todo:
        same = [out[v.config_hash] for v in todo if v.planner == u.planner
                and v.config_hash in seen]  # fmt: skip
        out.setdefault(u.config_hash, sum(same) / len(same))
    return out


def show(todo: Sequence[Unit], workers: int) -> None:
    cost = estimate(todo)
    print(f"stage planner           configs  runs  simulations  hours in all, at {workers} workers")
    for stage, planner in sorted({(u.stage, u.planner) for u in todo}):
        sel = [u for u in todo if (u.stage, u.planner) == (stage, planner)]
        hours = sum(cost[u.config_hash] * u.simulations for u in sel) / 3600
        print(
            f"{stage:<5} {planner:<17} {len(sel):>7} {sum(len(u.entries) for u in sel):>5}"
            f" {sum(u.simulations for u in sel):>12}  {hours:12.1f}, {hours / workers:.1f}"
        )
    roles = Counter((e.study, e.role) for u in todo for e in u.entries)
    print("\nruns per study and role")
    for (study, role), n in sorted(roles.items()):
        print(f"  {study:<24} {role:<10} {n:>4}")


def _write(path: Path, rows: Sequence[Row]) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _meta(results: Sequence[dict[str, Any]], result: dict[str, Any], folder: Path) -> Row:
    """Scope and provenance of the rows; an earlier recorded stage is carried forward."""
    path = RESULTS / cr.FOLDER / cr.META
    earlier = json.loads(path.read_text()) if path.is_file() else None
    files = [f for f in cr.KEYS if f in result["withdrawn"] or f in result["tables"]]
    sha = dict(earlier["recorded_sha256"]) if earlier else {}
    withdrawn = dict(earlier["withdrawn"]) if earlier else {}
    return {
        "n_configurations": len(results), "n_runs": sum(len(r["rows"]) for r in results),
        "recorded_sha256": sha | {f: _sha(RESULTS / f) for f in files},
        "withdrawn": withdrawn | {f: [list(k) for k in v] for f, v in result["withdrawn"].items()},
        "latency_series_sha256": {p.name: _sha(p) for p in sorted(folder.glob("*.json"))},
        "worker_peak_mb": max((r["worker_peak_mb"] for r in results), default=None),
        "config_hashes": {"/".join(map(str, (e.study, *e.job))): r["config_hash"]
                          for r in results for e, _ in r["rows"]},
        "earlier_stage": earlier,
    }  # fmt: skip


def main() -> None:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, help="a folder outside docs/results")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--stage", type=int, choices=(1, 2), help="1: B4 and B0; 2: B3; default both")
    ap.add_argument("--list", action="store_true", help="print scope and cost; run nothing")
    ap.add_argument("--preview", nargs="+", metavar="HASH", help="run these only, unrecorded")
    args = ap.parse_args()
    if args.list:
        with tempfile.TemporaryDirectory() as tmp:
            show(units(Path(tmp)), args.workers)
        return
    if args.out is None:
        ap.error("--out is required to run")
    out = args.out.resolve()
    if out == RESULTS or RESULTS in out.parents:
        raise SystemExit("--out must not be under docs/results: recorded files stay as they are")
    git = git_state(ROOT)  # before any output is written
    prov = None if args.preview else provenance(ROOT, Path(__file__))
    if prov is None and not args.preview:
        raise SystemExit("the tree is not clean: a recorded run needs a commit (or --preview)")
    folder = out / "latency_series"
    folder.mkdir(parents=True, exist_ok=True)
    todo = [u for u in units(folder) if args.stage in (None, u.stage)]
    if args.preview:
        todo = [u for u in todo if u.config_hash.startswith(tuple(args.preview))]
        print(f"UNRECORDED PREVIEW of {len(todo)} configurations", flush=True)
    t0 = time.perf_counter()
    order = {u.config_hash: i for i, u in enumerate(todo)}
    results: list[dict[str, Any]] = []
    reused = 0
    tag = f"_stage{args.stage}" if args.stage else ""  # a later stage must not replace these
    with (out / "progress.jsonl").open("w", encoding="utf-8") as pf:
        for part in ([u for u in todo if u.unchanged], [u for u in todo if not u.unchanged]):
            for unit, res, saved in run_jobs(run_unit, part, out, args.workers, prov):
                reused += saved
                results.append(res)
                runs = ["/".join(map(str, (e.study, *e.job))) for e in unit.entries]
                line = {**res, "planner": unit.planner, "runs": runs}
                del line["rows"]
                pf.write(progress_line(line, tuple(line), saved))
                pf.flush()
            results.sort(key=lambda r: order[r["config_hash"]])
            result = evaluate(results)
            _write(out / f"rerun_current_runs{tag}.csv", result["side_by_side"])
            bad = check_unchanged(results) + payload_gate(results)["failures"]
            if bad:
                raise SystemExit("C1 or C2 fails (runs kept, no summaries):\n" + "\n".join(bad))
            print(gates_text(results), flush=True)
    for name, rows in (*result["tables"].items(), *result["summaries"].items()):
        if rows:
            _write(out / name, rows)
    if result["reference"]:
        _write(out / "storm_replay_reference.csv", result["reference"])
    stamp = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    for name, doc in result["documents"].items():
        (out / name).write_text(json.dumps({**stamp, **doc}, indent=1, default=str) + "\n")
    judged = {k: result[k] for k in ("expectations", "changes", "changed_details",
                                     "incomplete", "verdicts")}  # fmt: skip
    (out / f"rerun_current_verdicts{tag}.json").write_text(json.dumps(judged, indent=2) + "\n")
    meta = {
        "experiment": "Recorded storm results rerun at the current code (DL-159)", **stamp,
        "preview": bool(args.preview), "stage": args.stage or "all", "workers": args.workers,
        "lockfile_sha256": _sha(ROOT / "uv.lock"),
        "n_configurations_kept_from_interrupted_attempts": reused,
        **_meta(results, result, folder),
        "total_wall_s": round(time.perf_counter() - t0, 1),
    }  # fmt: skip
    (out / cr.META).write_text(json.dumps(meta, indent=2) + "\n")
    cover = result["expectations"]["C9_no_ruled_verdict_changes"]
    print(json.dumps({"expectations": {k: v["held"] for k, v in result["expectations"].items()},
                      "runs_not_measured": {k: sum(v["not_measured"].values()) for k, v
                                            in result["expectations"].items()
                                            if v.get("not_measured")},
                      "verdicts_not_judged": {k: len(cover[k]) for k in ("use_no_rerun_row",
                                                                         "waiting")},
                      "verdict_changes": result["changes"],
                      "n_changed_details": {k: len(v) for k, v
                                            in result["changed_details"].items() if v},
                      "incomplete": result["incomplete"]}, indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
