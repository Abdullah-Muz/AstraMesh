"""Build RERUN_CURRENT.md and the dated page notes from the finished output of rerun_current.py.

    uv run python scripts/experiments/build_rerun_page.py [<stage 1> [<stage 2>]] \\
        --page <out.md> --notes <folder> [--date 2026-12-24] [--findings <text.md>]

Without a folder it reads ``docs/results/rerun_current``, where both stages are kept together, so
the page can be built again from committed files. C1 - C8 are recomputed here from the csv files;
C9 and the intervals by the studies' own functions from the rerun rows merged into the recorded
ones. The script's verdict file is only compared with them.

For every expectation the page says how many runs were measured, how many were not and of which
studies (DL-161). A run counts as measured only if a file holds the quantity for it; a missing
column is never read as 0, and an expectation that nothing measured reads "not measured". What the
files cannot tell is said on the page.

Refuses a folder without the meta file (written last), a preview, a run from a tree that was not
clean, and missing or foreign rows; then nothing is written. Interpretation is left as TODO text,
unless ``--findings`` names a file with it (``rerun_current_findings.md`` for the committed page).
No simulation is run.
"""

# ruff: noqa: RUF001
from __future__ import annotations

import argparse
import csv
import functools
import hashlib
import inspect
import json
import math
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs/results"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rerun_current as rc  # noqa: E402
from verdict_inputs import flat, ruled, untouched  # noqa: E402

RUNS, META, VERDICTS = "rerun_current_runs", "rerun_current_meta.json", "rerun_current_verdicts"
REFERENCE = "storm_replay_reference.csv"
PLANNERS = {
    "cbba_b3_timeout": "B3 + timeout",
    "rule_b4": "B4",
    "static_b0": "B0",
    "b4_resync": "B4 + re-sync",
}
VARIANTS = {
    "b4": "B4",
    "b4_resync": "B4 + re-sync",
    "b4_status": "B4 + status",
    "b4_status_resync": "B4 + status + re-sync",
}
CASES_CSV, PER_CSV = "per_spacecraft_risk_cases.csv", "per_spacecraft_risk.csv"
DOCS = ("storm_diagnostics.json", "negative_results.json", "recorded_diagnostics.json")
#: study -> (heading, its results page)
STUDIES = {
    "storm_replay": ("May 2024 storm replay", "STORM_REPLAY.md"),
    "per_spacecraft_risk": ("Per-spacecraft risk cases", "PER_SPACECRAFT_RISK.md"),
    "handover": ("Forecast handover, May 2024", "HANDOVER_COMPARISON.md"),
    "multi_storm": ("Forecast handover, four more storms", "MULTI_STORM.md"),
    "protection_tuning": ("Protection tuning", "PROTECTION_TUNING.md"),
    "protection": ("Shorter protection", "PROTECTION_COMPARISON.md"),
    "ablation": ("Ablations", "ABLATIONS.md"),
    "heldout": ("Held-out storms", "HELDOUT.md"),
    "spread": ("Spread formation", "SPREAD_FORMATION.md"),
    "resync": ("Ownership re-sync", "RESYNC_COMPARISON.md"),
    "b4_status": ("B4 status on mode change", "B4_STATUS_FIX.md"),
}
#: JSON result -> the pages that quote it
DOC_PAGES = {
    "storm_diagnostics.json": ("ABLATIONS.md", "MULTI_STORM.md", "PROTECTION_COMPARISON.md"),
    "negative_results.json": ("NEGATIVE_RESULTS.md",),
    "recorded_diagnostics.json": ("RECORDED_DIAGNOSTICS.md",),
}
#: the studies without a table of their own
RAW = {
    "storm_replay_reference": "May 2024 references",
    "negative": "Negative results",
    "recorded_diagnostics": "Recorded diagnostics",
    "storm_diagnostics": "Storm diagnostics",
}
#: the scripts whose raw runs these are; rerun_current.py compares them by outcome only (C1)
RAW_SCRIPTS = {"negative": rc.nr, "recorded_diagnostics": rc.rd, "storm_diagnostics": rc.sd}
C2_COLUMNS = ("payload_steps_in_protected_modes", "protected_payload_steps")
Row = dict[str, Any]
Key = tuple[str, ...]
Run = tuple[str, Key]  # study and job: one run of one study
TODO = "**TODO (write after reading the data):**"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NAMED = {
    "jan29_2024": "29 Jan 2024",
    "jul18_2023": "18 Jul 2023",
    "jul29_2023": "29 Jul 2023",
    "mar23_2024": "23 Mar 2024",
    "may2024": "May 2024",
    "2000km": "2 000 km spread",
    "5000km": "5 000 km spread",
}
ARMS = {
    "quiet": "QUIET",
    "baseline": "Baseline",
    "shorter": "Shorter",
    "no_lookahead": "A1 no look-ahead",
    "no_forecast": "A2 no forecast",
    "no_hysteresis": "A3 no hysteresis",
    "no_supervisor": "Supervisor off",
}


class IncompleteRun(SystemExit):
    """The output folder is not a finished run: nothing is written."""


def storm_name(s: str) -> str:
    if s in NAMED:
        return NAMED[s]
    if len(s) == 8 and s.isdigit():
        return f"{int(s[6:])} {MONTHS[int(s[4:6]) - 1]} {s[:4]}"
    return s


def num(x: str | None) -> float | None:
    """A cell as a number; None if the column or cell is empty or not a finite number."""
    if x is None or x.strip() == "":
        return None
    try:
        v = float(x)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def fmt(v: float | None, nd: int = 0) -> str:
    if v is None:
        return "n/a"
    s = f"{abs(v):,.{nd}f}".replace(",", " ")
    return ("−" if v < 0 and float(f"{v:.{nd}f}") != 0 else "") + s


def signed(v: float | None, nd: int = 4) -> str:
    if v is None:
        return "n/a"
    r = round(v, nd)
    return "0" if r == 0 else ("+" if r > 0 else "") + fmt(r, nd)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_finished(out: Path, runs: str, meta: str, others: tuple[str, ...]) -> dict[str, Any]:
    """Meta is written last by the scripts, so its absence means the run has not ended."""
    absent = [n for n in (meta, runs, *others) if not (out / n).is_file()]
    if absent:
        raise IncompleteRun(f"{out} is not a finished run (missing {absent}); nothing written")
    loaded: Row = json.loads((out / meta).read_text(encoding="utf-8"))
    return loaded


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(head: list[str], body: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
        *("| " + " | ".join(r) + " |" for r in body),
        "",
    ]


def warning_block(warnings: list[str]) -> list[str]:
    if not warnings:
        return []
    return [
        "> **Checks that need attention before this page is used:**",
        ">",
        *(f"> - {w}" for w in warnings),
        "",
    ]


# -- reading and refusing -----------------------------------------------------------------
@functools.cache
def planned() -> tuple[list[Any], dict[str, Row]]:
    """The campaign's configurations as the repository plans them, by hash."""
    with tempfile.TemporaryDirectory() as tmp:
        units = rc.units(Path(tmp))
        return units, {
            u.config_hash: rc.STUDIES[u.entries[0].study].config(u.entries[0].job, Path(tmp))
            for u in units
        }


class Campaign:
    """The finished output of one or two stages, checked against the scope and the repository."""

    def __init__(self, outs: Sequence[Path]) -> None:
        self.results = RESULTS
        self.metas: list[Row] = []
        self.side: list[dict[str, str]] = []
        self.judged: list[Row] = []
        self.warnings: list[str] = []
        self.outs = list(outs)
        for out in outs:
            for meta, tag in self._stages(out):
                self.metas.append(meta)
                self.side += read_csv(out / f"{RUNS}{tag}.csv")
                self.judged.append(json.loads((out / f"{VERDICTS}{tag}.json").read_text()))
        stages = [m["stage"] for m in self.metas]
        if stages not in ([1], [1, 2], ["all"]):
            raise IncompleteRun(
                f"stages {stages}: need stage 1, stages 1 and 2, or one full run; nothing written"
            )
        self.complete = stages != [1]
        self._scope(stages)
        self._rows()

    @staticmethod
    def _stages(out: Path) -> list[tuple[Row, str]]:
        """The stages whose files ``out`` holds. The meta file is that of the last one and
        carries the earlier one; a folder of its own does not hold the earlier one's rows."""
        last = load_finished(out, META, META, ())
        found = []
        for meta in (last.get("earlier_stage"), last):
            if not meta:
                continue
            if meta.get("preview") is not False:
                raise IncompleteRun(f"{out} is a preview; nothing written")
            if meta.get("git_dirty") is not False or not meta.get("git_commit"):
                raise IncompleteRun(f"{out} is not from a clean commit; nothing written")
            tag = "" if meta["stage"] == "all" else f"_stage{meta['stage']}"
            if meta is not last and not (out / f"{RUNS}{tag}.csv").is_file():
                continue
            load_finished(out, f"{RUNS}{tag}.csv", META, (f"{VERDICTS}{tag}.json",))
            found.append((meta, tag))
        return found

    def _scope(self, stages: list[Any]) -> None:
        """Every configuration of the stages is there, with the hash the repository gives."""
        units, configs = planned()
        self.entries = [(e, u) for u in units for e in u.entries]
        self.configs = {
            h: c
            for h, c in configs.items()
            if stages != [1] or any(u.config_hash == h and u.stage == 1 for u in units)
        }
        self.storm = {h for h, c in configs.items() if c.get("environment")}
        for meta, stage in zip(self.metas, stages, strict=True):
            want = {
                "/".join(map(str, (e.study, *e.job))): (u.config_hash, e)
                for e, u in self.entries
                if stage in ("all", u.stage)
            }
            got = meta["config_hashes"]
            missing = sorted(set(want) ^ set(got))
            if missing:
                raise IncompleteRun(
                    f"stage {stage}: {len(missing)} runs missing or unexpected, "
                    f"first {missing[0]}; nothing written"
                )
            for k, (h, e) in want.items():  # the hash of a latency run holds its output path
                if got[k] != h and not (e.study == "negative" and e.job[0] == "latency"):
                    raise IncompleteRun(f"{k}: another configuration than in {self.results}")
            for name, s in meta["recorded_sha256"].items():
                if s != sha(self.results / name):
                    raise IncompleteRun(f"{name} is not the recorded file the rerun started from")

    def _rows(self) -> None:
        """Rerun rows by table and key; the rows of a table that still wait for stage 2."""
        cr = rc.cr
        self.absent: dict[str, list[str]] = {}  # recorded columns that the rerun table lacks
        self.old: dict[str, dict[Key, dict[str, str]]] = {}
        self.new: dict[str, dict[Key, dict[str, str]]] = {}
        self.waiting: dict[str, list[Key]] = {}
        for name in cr.KEYS:
            fresh: dict[Key, dict[str, str]] = {}
            for out in self.outs:
                for r in read_csv(out / name) if (out / name).is_file() else []:
                    k = cr.key(name, r)
                    if k in fresh and fresh[k] != r:
                        raise IncompleteRun(f"{name}: the stages disagree on {k}")
                    fresh[k] = r
            if fresh:
                self.old[name] = {cr.key(name, r): r for r in read_csv(self.results / name)}
                cr.merge(
                    name, list(self.old[name].values()), fresh.values()
                )  # refuses foreign rows
                self.new[name] = {k: fresh[k] for k in self.old[name] if k in fresh}
                have = set.intersection(*(set(r) for r in fresh.values()))
                recorded = list(next(iter(self.old[name].values())))
                if lacks := [x for x in recorded if x not in have]:
                    self.absent[name] = lacks
        for study, spec in rc.STUDIES.items():
            if spec.file is None or not rc.out_of_date(study):
                continue
            missing = [k for k in rc.out_of_date(study) if k not in self.new.get(spec.file, {})]
            if missing and (self.complete or any("cbba_b3_timeout" not in k for k in missing)):
                raise IncompleteRun(
                    f"{spec.file}: {len(missing)} rows missing, first {missing[0]}; nothing written"
                )
            self.waiting[study] = missing
        self.reference = [
            r for out in self.outs if (out / REFERENCE).is_file() for r in read_csv(out / REFERENCE)
        ]
        want = sum(e.role == "reference" for e, _ in self.entries)
        if len(self.reference) != want:
            raise IncompleteRun(f"{REFERENCE}: {len(self.reference)} of {want} rows")
        self.docs = {}
        for name in DOCS:
            got = [out / name for out in self.outs if (out / name).is_file()]
            if not got:
                raise IncompleteRun(f"{name} is missing; nothing written")
            self.docs[name] = json.loads(got[0].read_text(encoding="utf-8"))

    def role(self, study: str, key: Key) -> str:
        if not hasattr(self, "_roles"):
            self._roles = {(e.study, tuple(map(str, e.job))): e.role for e, _ in self.entries}
        return self._roles[(study, key)]

    def changing(self) -> list[tuple[str, str, Key, dict[str, str], dict[str, str]]]:
        """(study, table, key, recorded row, rerun row) of every rerun row."""
        out = []
        for study, spec in rc.STUDIES.items():
            for name in [CASES_CSV, PER_CSV] if study == "per_spacecraft_risk" else [spec.file]:
                out += [
                    (study, name, k, self.old[name][k], r)
                    for k, r in self.new.get(name, {}).items()
                ]
        return out


# -- labels -------------------------------------------------------------------------------
def arm_name(study: str, arm: str) -> str:
    if arm == "candidate":
        return "Shorter" if study == "protection" else "Forecast handover"
    if arm == "handover":
        return "Forecast handover"
    return ARMS.get(arm, f"`{arm}`" if ":" in arm else arm)


def label(study: str, name: str, key: Sequence[str], seed: bool = True) -> str:
    parts = []
    for c, v in zip(rc.cr.KEYS[name], key, strict=True):
        if c == "group" or (c == "seed" and not seed):
            continue
        parts.append(
            {
                "seed": f"seed {v}",
                "storm": storm_name(v),
                "arm": arm_name(study, v),
                "planner": PLANNERS.get(v, v),
                "spacing_km": f"{fmt(num(v))} km",
                "case": f"`{v}`",
            }.get(c, VARIANTS.get(v, v) if study in ("resync", "b4_status") else v)
        )
    return ", ".join(parts)


def arrow(a: float | None, b: float | None, nd: int = 0) -> str:
    if a is None and b is None:
        return "–"  # not a column of this table
    return fmt(a, nd) if a == b else f"{fmt(a, nd)} → **{fmt(b, nd)}**"


# -- C1 - C8 ------------------------------------------------------------------------------
def total(p: Row, q: str) -> float | None:
    return float(sum(p[q].values())) if q in p else None


def spans(a: Row, b: Row, q: str) -> list[float] | None:
    """Change of ``q`` per spacecraft (or for the formation, where the table holds only that)."""
    x, y = rc.protection(a), rc.protection(b)
    return None if q not in x or q not in y else [y[q][s] - x[q][s] for s in y[q]]


class Rows:
    """The rows of each run: recorded and rerun for the changed ones, side by side for the rest."""

    def __init__(self, c: Campaign) -> None:
        self.changed: dict[Run, list[tuple[str, Key, Row, Row]]] = defaultdict(list)
        for study, name, k, a, b in c.changing():
            run = (study, k[:1] if name == PER_CSV else k)
            self.changed[run].append((name, k, a, b))
        self.same: dict[Run, Row] = {}
        self.recorded: dict[str, dict[Key, Row]] = {}
        for r in c.side:
            if r["role"] in rc.UNCHANGED:
                name, key = r["file"], tuple(r["key"].split("|"))
                self.same[(r["study"], key)] = r
                if name not in self.recorded:
                    self.recorded[name] = {
                        rc.cr.key(name, x): x for x in read_csv(c.results / name)
                    }
        self.reference = {
            ("storm_replay_reference", (r["variant"], r["planner"], r["seed"])): r
            for r in c.reference
        }

    def change(self, run: Run, q: str) -> list[tuple[str, list[float] | None]]:
        """Change of ``q`` against the recorded row; None where the files do not hold it."""
        if run in self.same:
            r = self.same[run]
            ends = [num(r[f"{q}_change_s_{x}"]) for x in ("min", "max")]
            known = [x for x in ends if x is not None]
            return [(label(run[0], r["file"], run[1]), known if len(known) == 2 else None)]
        return [(label(run[0], name, k), spans(a, b, q)) for name, k, a, b in self.changed[run]]


Judged = list[tuple[str, bool | None]]  # label and result; None: the files do not say


def check(c: Campaign, covers: Callable[[Any, str], bool], judge: Callable[[Run], Judged]) -> Row:
    """One expectation over the runs it ``covers``: which were measured, and which fail."""
    fails: list[str] = []
    unknown: Counter[str] = Counter()
    n = measured = failing = waiting = 0
    seen: dict[str, bool] = {}
    for e, u in c.entries:
        if not covers(e, u.config_hash):
            continue
        if not c.complete and u.stage == 2:
            waiting += 1
            continue
        n += 1
        got = judge((e.study, tuple(map(str, e.job))))
        bad = [x for x, ok in got if ok is False]
        known = bool(bad) or (bool(got) and all(ok is not None for _, ok in got))
        fails += bad
        failing += bool(bad)
        measured += known
        unknown[e.study] += not known
        seen[u.config_hash] = seen.get(u.config_hash, False) or known
    return {
        "n": n,
        "measured": measured,
        "fails": fails,
        "failing": failing,
        "waiting": waiting,
        "unknown": +unknown,
        "blind": {h for h, ok in seen.items() if not ok},
        "n_configurations": len(seen),
    }


def result(x: Row, rest: str = "not measured") -> str:
    """Held only for what was measured; without any measurement neither held nor failed."""
    left = x["n"] - x["measured"]
    if not x["measured"]:
        text = f"**Not measured** (0 of {x['n']} runs)"
    elif x["fails"]:
        text = f"**Not held** ({x['failing']} of {x['measured']} measured runs fail" + (
            f"; {left} {rest})" if left else ")"
        )
    elif left:
        text = f"**Held where measured** ({x['measured']} of {x['n']} runs); **{left} {rest}**"
    else:
        text = f"**Held** ({x['n']} runs)"
    return text + (f"; {x['waiting']} wait for stage 2" if x["waiting"] else "")


def expectations(c: Campaign) -> dict[str, Row]:
    rows = Rows(c)

    def c1(run: Run) -> Judged:
        if run not in rows.same:
            return []  # no recorded row of its own
        r = rows.same[run]
        rec = rows.recorded[r["file"]][run[1]]
        if any(x in rec and rec[x] != r[f"old_{x}"] for x in rc.SIDE):
            c.warnings.append(
                f"{r['file']} {run[1]}: the old values are not those of the recorded file"
            )
        same = r["changed_columns"] == "[]" and all(r[f"old_{q}"] == r[f"new_{q}"] for q in rc.SIDE)
        return [(label(run[0], r["file"], run[1]), same)]

    def c2(run: Run) -> Judged:
        if run in rows.reference:
            v = num(rows.reference[run].get("protected_payload_steps"))
            return [(_reference(run), None if v is None else v == 0)]
        if run in rows.same:  # the value is that of the recorded row unless the column changed
            r = rows.same[run]
            rec, changed = rows.recorded[r["file"]][run[1]], json.loads(r["changed_columns"])
            values = [None if x in changed else num(rec[x]) for x in C2_COLUMNS if x in rec]
            return [
                (label(run[0], r["file"], run[1]), None if v is None else v == 0) for v in values
            ]
        return [
            (label(run[0], name, k), None if (v := num(b[x])) is None else v == 0)
            for name, k, _, b in rows.changed[run]
            for x in C2_COLUMNS
            if x in b
        ]

    def moved(q: str, ok: Callable[[list[float]], bool]) -> Callable[[Run], Judged]:
        return lambda run: [(x, None if d is None else ok(d)) for x, d in rows.change(run, q)]

    def c6(run: Run) -> Judged:
        out: Judged = []
        for name, k, a, b in rows.changed[run]:
            if name == CASES_CSV:
                continue  # holds no protection
            ok: bool | None
            if name == PER_CSV:
                ok = all(
                    num(a[x]) == num(b[x]) or (b[x] == "" and num(a[x]) in (None, 0.0))
                    for x in b
                    if x not in ("case", "spacecraft")
                )
            else:
                d = [spans(a, b, q) for q in ("unprotected", "protected")]
                ok = None if None in d else not any(any(x or []) for x in d)
            out.append((label(run[0], name, k), ok))
        return out

    def utility(ok: Callable[[float, float], bool]) -> Callable[[Run], Judged]:
        def judge(run: Run) -> Judged:
            got = [
                (label(run[0], n, k), num(a.get("utility")), num(b.get("utility")))
                for n, k, a, b in rows.changed[run]
            ]
            return [(x, None if u is None or v is None else ok(u, v)) for x, u, v in got]

        return judge

    def reference(run: Run) -> Judged:
        u = num(rows.reference[run]["utility"]) if run in rows.reference else None
        return [(_reference(run), None if u is None else u >= 900)]

    def is_b4_replay(e: Any) -> bool:
        return bool(e.study == "storm_replay" and e.role in rc.CHANGING and e.job[1] == rc.B4)

    out = {
        "C1": check(c, lambda e, h: e.role in rc.UNCHANGED, c1),
        "C2": check(c, lambda e, h: True, c2),
        "C3": check(c, lambda e, h: h in c.storm, moved("hazard", lambda d: not any(d))),
        "C4": check(c, lambda e, h: h in c.storm, moved("unprotected", lambda d: max(d) <= 0)),
        "C5": check(
            c,
            lambda e, h: e.role == "DL-158",
            moved("protected", lambda d: min(d) >= 0 and max(d) > 0),
        ),
        "C6": check(c, lambda e, h: e.role == "DL-155", c6),
        "C7": check(
            c,
            lambda e, h: e.role == "DL-158" and not is_b4_replay(e),
            utility(lambda x, y: -20 <= y - x <= 0),
        ),
        "C8a": check(c, lambda e, h: is_b4_replay(e), utility(lambda x, y: 366 <= y <= 382)),
        "C8b": check(c, lambda e, h: e.role == "reference", reference),
    }
    for k, x in out.items():
        x["text"] = result(x, "compared only in part" if k == "C1" else "not measured")
    return out


def _reference(run: Run) -> str:
    variant, planner, seed = run[1]
    return f"{variant}, {PLANNERS[planner]}, seed {seed}"


def in_part(c: Campaign) -> dict[int, Counter[str]]:
    """C1 by stage: what the script compared for each unchanged configuration. One without a
    recorded row of its own is compared by the outcomes that its run gives and that some recorded
    run of the same configuration holds."""
    held: dict[str, set[str]] = defaultdict(set)
    for name in rc.cr.KEYS:
        for r in read_csv(c.results / name) if name != PER_CSV else []:
            held[r["config_hash"]] |= {x for x in ("utility", "n_completed") if r.get(x)}
    out: dict[int, Counter[str]] = defaultdict(Counter)
    for u in dict.fromkeys(u for _, u in c.entries):
        if not u.unchanged or (u.stage == 2 and not c.complete):
            continue
        what = "every recorded column"
        if all(e.study in RAW for e in u.entries):
            source = [inspect.getsource(RAW_SCRIPTS[e.study].run_one) for e in u.entries]
            gives = {"n_completed"} | (
                {"utility"} if any('"utility"' in s for s in source) else set()
            )
            what = {
                (): "nothing",
                ("n_completed",): "completed tasks alone",
                ("utility",): "utility alone",
            }.get(tuple(sorted(gives & held[u.config_hash])), "utility and completed tasks")
        out[u.stage][what] += 1
    return out


# -- C9 and the intervals: the studies' own functions ---------------------------------------
def study_results(c: Campaign) -> dict[str, Row]:
    """Per study: recorded and current summary tables and verdicts, planners still waiting."""
    out: dict[str, Row] = {}
    for study, summarise in rc.SUMMARIES.items():
        name = rc.STUDIES[study].file
        if name not in c.new:
            continue
        old = rc.typed(list(c.old[name].values()))
        waiting = c.waiting[study]
        at = rc.cr.KEYS[name].index("planner") if "planner" in rc.cr.KEYS[name] else None
        stale = {k[at] for k in waiting} if at is not None else set()
        merged = rc.cr.merge(name, old, rc.typed(list(c.new[name].values())))
        tables, verdicts = summarise(merged)
        old_tables, old_verdicts = summarise(rc.typed(list(c.old[name].values())))
        drop = stale | ({"all"} if stale else set())
        verdicts = {k: v for k, v in verdicts.items() if k.split("/")[0] not in drop}
        for t in tables:
            tables[t] = [r for r in tables[t] if r.get("planner") not in stale]
            _same_as_file(c, t, tables[t])
        out[study] = {
            "tables": tables,
            "old_tables": old_tables,
            "stale": sorted(stale),
            "recorded": old_verdicts,
            "changes": rc.verdict_changes(old_verdicts, verdicts),
            "verdicts": verdicts,
        }
    for study, (_, name, _keys) in rc.PAIRS.items():
        files = [o / name for o in c.outs if (o / name).is_file()]
        if not files:
            raise IncompleteRun(f"{name} is missing; nothing written")
        new, old = (rc.typed(read_csv(p)) for p in (files[0], c.results / name))
        _check_pairs(c, study, name, new)
        verdicts, was = rc.pair_verdicts(study, new), rc.pair_verdicts(study, old)
        out[study] = {
            "tables": {name: new},
            "old_tables": {name: old},
            "stale": [],
            "recorded": was,
            "changes": rc.verdict_changes(was, verdicts),
            "verdicts": verdicts,
        }
    return out


def c9_cover(c: Campaign, res: dict[str, Row]) -> dict[str, Row]:
    """Per study with a stated rule: its verdicts, those that use rerun rows, those that cannot
    change, and those that wait for stage 2."""
    out = {}
    for study in (*rc.RULED, "heldout"):
        names = [k for k in flat(rc, res[study]["recorded"]) if ruled(rc, study, k)]
        now, fixed = flat(rc, res[study]["verdicts"]), untouched(rc, study)
        out[study] = {
            "verdicts": names,
            "fixed": [k for k in names if k in fixed],
            "waiting": [k for k in names if k not in fixed and k not in now],
            "tested": [k for k in names if k not in fixed and k in now],
        }
        if odd := [x["verdict"] for x in res[study]["changes"] if x["verdict"] in fixed]:
            c.warnings.append(f"C9: {study}: {odd} changed although no rerun row is behind them")
    return out


def c9_text(cover: dict[str, Row], changed: int) -> str:
    n = {
        k: sum(len(x[k]) for x in cover.values())
        for k in ("verdicts", "tested", "fixed", "waiting")
    }
    if not n["tested"]:
        text = f"**Not measured** (0 of {n['verdicts']} verdicts)"
    elif changed:
        text = f"**Not held** ({changed} of {n['tested']} verdicts that use rerun rows changed)"
    else:
        text = (
            f"**Held where measured** ({n['tested']} of {n['verdicts']} verdicts, those that "
            "use rerun rows)"
        )
    return (
        text
        + (f"; **{n['fixed']} not measured**: they use no rerun row" if n["fixed"] else "")
        + (f"; {n['waiting']} wait for stage 2" if n["waiting"] else "")
    )


def _same_as_file(c: Campaign, name: str, rows: list[Row]) -> None:
    """The recomputed summary against the script's own file (the latest stage that wrote it)."""
    files = [o / name for o in c.outs if (o / name).is_file()]
    if not files:
        c.warnings.append(f"the script wrote no {name}")
        return
    with tempfile.TemporaryDirectory() as tmp:
        rc._write(Path(tmp) / name, rows)
        if (Path(tmp) / name).read_bytes() != files[-1].read_bytes():
            c.warnings.append(f"{name}: the summary recomputed here differs from the script's file")


def _check_pairs(c: Campaign, study: str, name: str, prs: list[Row]) -> None:
    """The pairs must hold the utilities, bytes and duplicates of the run rows."""
    table_ = rc.STUDIES[study].file
    rows = c.old[table_] | c.new[table_]
    variants = {"b4": "b4", "resync": "b4_resync"} if study == "resync" else {"b4": "b4", "var": ""}
    bad = 0
    for p in prs:
        for tag, v in variants.items():
            r = rows[(p["group"], p["storm"], p["arm"], v or p["variant"], str(p["seed"]))]
            bad += any(
                num(r[a]) != p[f"{tag}_{b}"]
                for a, b in (
                    ("utility", "utility"),
                    ("n_duplicates", "duplicates"),
                    ("bytes_sent", "bytes"),
                )
            )
    if bad:
        c.warnings.append(f"{name}: {bad} pairs do not hold the values of {table_}")


def interval_changes(study: str, res: Row) -> list[list[str]]:
    """Every pooled interval whose mean or ends changed."""
    body = []
    for name, rows in res["tables"].items():
        keys = [
            k
            for k in (
                "scenario",
                "forecast",
                "scope",
                "planner",
                "ablation",
                "compared",
                "arm",
                "utility_kind",
                "variant",
            )
            if rows and k in rows[0]
        ]
        old = {tuple(str(r.get(k, "")) for k in keys): r for r in res["old_tables"][name]}
        for r in rows:
            a = old[tuple(str(r.get(k, "")) for k in keys)]
            for tag in (
                ("mean", "ci_lo", "ci_hi"),
                ("utility_mean", "utility_ci95_lo", "utility_ci95_hi"),
                ("retention_mean", "retention_ci95_lo", "retention_ci95_hi"),
            ):
                if any(r.get(t) in (None, "") for t in tag):
                    continue
                x, y = ([float(q[t]) for t in tag] for q in (a, r))
                if x == y:
                    continue
                nd = 1 if tag[0] == "utility_mean" else 6
                zero = (
                    "–"
                    if tag[0] != "mean"
                    else "no" + ("; now ends at zero" if _at_zero(y, nd) else "")
                    if _side(x) == _side(y)
                    else f"**{_side(x)} → {_side(y)}**"
                )
                what = {"mean": "", "utility_mean": ", utility", "retention_mean": ", retention"}[
                    tag[0]
                ]
                name_ = ", ".join(_cell(study, k, r[k]) for k in keys if r.get(k) not in (None, ""))
                body.append([STUDIES[study][0], name_ + what, _iv(x, nd), _iv(y, nd), zero])
    return body


def _side(x: Sequence[float]) -> str:
    return "above 0" if x[1] > 0 else "below 0" if x[2] < 0 else "includes 0"


def _at_zero(x: Sequence[float], nd: int) -> bool:
    """One end of the interval is zero at the decimals shown."""
    return any(round(v, nd) == 0 for v in x[1:]) and x[1] != x[2]


def _iv(x: Sequence[float], nd: int) -> str:
    return f"{fmt(x[0], nd)} [{fmt(x[1], nd)}, {fmt(x[2], nd)}]"


def _cell(study: str, column: str, value: Any) -> str:
    v = str(value)
    if column == "planner":
        return PLANNERS.get(v, v)
    if column in ("arm", "ablation", "compared"):
        return arm_name(study, v)
    return storm_name(v)


# -- old against new, per study ---------------------------------------------------------------
def run_table(c: Campaign, study: str, name: str, keep: Callable[[Key], bool]) -> list[str]:
    """Seeds with the same recorded and rerun values share one row."""
    cols = rc.cr.KEYS[name]
    at = cols.index("seed") if "seed" in cols else None
    groups: dict[tuple[Key, tuple[str, ...]], list[str]] = {}
    for k, a in c.old.get(name, {}).items():  # in the recorded order
        if k not in c.new[name] or not keep(k):
            continue
        b = c.new[name][k]
        p, q = rc.protection(a), rc.protection(b)
        h = [None if (v := total(x, "protected")) is None else v / 3600 for x in (p, q)]
        x, y = num(a.get("bytes_sent")), num(b.get("bytes_sent"))
        cells = (
            arrow(num(a["utility"]), num(b["utility"])),
            arrow(num(a["n_completed"]), num(b["n_completed"])),
            arrow(num(a["n_duplicates"]), num(b["n_duplicates"])),
            "–"
            if x is None or y is None
            else "0"
            if x == y
            else f"{signed(100 * (y / x - 1), 2)} %",
            arrow(total(p, "unprotected"), total(q, "unprotected")),
            arrow(h[0], h[1], 2),
        )
        g = tuple(v for i, v in enumerate(k) if i != at)
        groups.setdefault((g, cells), []).append("" if at is None else k[at])
    if not groups:
        return []
    body = []
    for (g, cells), seeds in groups.items():
        full = [*g[:at], "", *g[at:]] if at is not None else list(g)
        body.append([label(study, name, full, seed=False), seed_text(seeds), *cells])
    return table(
        [
            "Run",
            "Seeds",
            "Utility",
            "Completed",
            "Duplicates",
            "Bytes",
            "Unprotected hazard, all spacecraft [s]",
            "Protected, all spacecraft [h]",
        ],
        body,
    )


def seed_text(seeds: list[str]) -> str:
    xs = sorted(int(s) for s in seeds if s)
    if not xs:
        return "1"
    if len(xs) > 2 and xs == list(range(xs[0], xs[-1] + 1)):
        return f"{xs[0]} – {xs[-1]}"
    return ", ".join(map(str, xs))


def reference_table(c: Campaign) -> list[str]:
    now = c.new["storm_replay.csv"]
    groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for v in ("P-A", "P-B", "P-C"):
        for s in ("1", "2", "3"):
            ref = {r["planner"]: r for r in c.reference if (r["variant"], r["seed"]) == (v, s)}
            rec = c.old["storm_replay.csv"][(v, "rule_b4", s)]
            cells = [
                rec["utility"],
                now[(v, "rule_b4", s)]["utility"],
                ref["b4_resync"]["utility"],
                ref["static_b0"]["utility"],
            ]
            groups[(v, *(fmt(num(x)) for x in cells))].append(s)
    return table(
        ["Variant", "Seeds", "B4, recorded", "B4, current", "B4 + re-sync, current", "B0, current"],
        [[k[0], seed_text(s), *k[1:]] for k, s in groups.items()],
    )


def pair_totals(c: Campaign, res: dict[str, Row]) -> list[str]:
    body = []
    for study in rc.PAIRS:
        name = rc.PAIRS[study][1]
        old, new = res[study]["old_tables"][name], res[study]["tables"][name]
        kinds = (
            [("b4", None, "B4"), ("resync", None, "B4 + re-sync")]
            if study == "resync"
            else [("var", v, VARIANTS[v]) for v in ("b4_status", "b4_status_resync")]
        )
        for tag, variant, text in kinds:
            sel = [[p for p in ps if variant in (None, p.get("variant"))] for ps in (old, new)]
            body.append(
                [
                    STUDIES[study][0],
                    text,
                    str(len(sel[1])),
                    *(
                        arrow(*(float(sum(p[f"{tag}_{q}"] for p in ps)) for ps in sel))
                        for q in ("split", "lost_available", "lost_available_split", "duplicates")
                    ),
                ]
            )
    return table(
        [
            "Study",
            "Variant",
            "Pairs",
            "Split views at the end",
            "Lost while available",
            "of these split",
            "Duplicates",
        ],
        body,
    )


def leaves(d: Any, at: str = "") -> dict[str, Any]:
    if isinstance(d, dict):
        return {
            k: v for x, y in d.items() for k, v in leaves(y, f"{at}/{x}" if at else str(x)).items()
        }
    return {at: d}


def doc_changes(c: Campaign, name: str) -> list[list[str]]:
    """Changed numbers of a JSON result: the counts and times its pages quote."""
    old, new = json.loads((c.results / name).read_text(encoding="utf-8")), c.docs[name]
    if name == "storm_diagnostics.json":
        a, b = (
            {
                k: v
                for part in ("lost_tasks", "protection")
                for k, v in leaves(d[part], part).items()
            }
            for d in (old, new)
        )
    elif name == "recorded_diagnostics.json":
        a, b = leaves(old["verdict_inputs"]), leaves(new["verdict_inputs"])
    else:
        a, b = (_negative_numbers(d) for d in (old, new))
    return [[f"`{k}`", _plain(a.get(k)), _plain(v)] for k, v in b.items() if a.get(k) != v]


def _negative_numbers(d: Row) -> Row:
    out: Row = {}
    for p in d["prevalence"]:
        for q in ("utility", "split_tasks", "split_lost_vs_quiet", "lost_while_available"):
            out[f"prevalence/{p['group']}/{p['storm']}/{p['arm']}/{q}"] = p[q]
    for k, v in d["N1"].items():
        out[f"N1/{k}/n_split_lost"] = v["n_split_lost"]
    for k, v in d["N2"].items():
        out[f"N2/{k}/tasks"] = len(v)
    for n in ("N3", "N4", "N5", "N6"):
        for k, v in leaves(d[n], n).items():  # summed over the spacecraft
            if "/unprotected_s/" in k or "/extra_s/" in k or k.endswith("/n_spans"):
                at = "/".join(
                    "all" if x[:2] == "sc" and x[2:].isdigit() else x for x in k.split("/")
                )
                out[at] = out.get(at, 0) + v
    return out


def _plain(x: Any) -> str:
    return (
        "n/a"
        if x is None
        else fmt(x, 0 if float(x).is_integer() else 2)
        if isinstance(x, (int, float)) and not isinstance(x, bool)
        else f"`{json.dumps(x)}`"
    )


# -- the page ---------------------------------------------------------------------------------
TEXT = {
    "C1": "Unchanged runs give their recorded row again (gate of the script)",
    "C2": "No payload step in a protected mode (gate of the script)",
    "C3": "Hazard time as recorded",
    "C4": "Unprotected hazard rises for no spacecraft",
    "C5": "DL-158 runs: protected time falls for no spacecraft and rises for at least one",
    "C6": "DL-155 rows, P-C excepted: protection as recorded",
    "C7": "DL-158 runs: utility does not rise and falls by at most 20 points",
    "C8a": "B4 keeps 366 – 382 points in the May 2024 replays",
    "C8b": "B0 and B4 + re-sync keep at least 900 points there",
}
SCRIPT = {
    "C3": "C3_hazard_as_recorded",
    "C4": "C4_unprotected_hazard_does_not_rise",
    "C5": "C5_protected_time_rises",
    "C6": "C6_protection_as_recorded_in_x7_rows",
    "C7": "C7_utility_falls_by_at_most_20",
    "C8a": "C8_b4_keeps_366_to_382",
    "C8b": "C8_references_keep_900",
}


def ruled_changes(res: dict[str, Row]) -> list[Row]:
    """Changed verdicts that count for C9."""
    return [
        {"study": s, **ch}
        for s, r in res.items()
        for ch in r["changes"]
        if ruled(rc, s, ch["verdict"])
    ]


def compare_script(c: Campaign, exp: dict[str, Row], changed: list[Row]) -> None:
    """The script's verdicts against these. Its rows also include the unchanged runs."""
    for short, long in SCRIPT.items():
        theirs = {f for j in c.judged for f in j["expectations"][long]["failures"]}
        if bool(theirs) != bool(exp[short]["fails"]):
            c.warnings.append(
                f"{short}: the script lists {len(theirs)} failures, this page "
                f"{len(exp[short]['fails'])}"
            )
    theirs = {
        f for j in c.judged for f in j["expectations"]["C9_no_ruled_verdict_changes"]["failures"]
    }
    mine = {f"{r['study']}: {r['verdict']}" for r in changed}
    if theirs != mine:
        c.warnings.append(f"C9: the script lists {sorted(theirs)}, this page {sorted(mine)}")
    blind = [x["n_not_measured"] for j in c.judged for k, x in j["expectations"].items()
             if k.startswith("C2")]  # fmt: skip
    if blind and sum(blind) != len(exp["C2"]["blind"]):
        c.warnings.append(
            f"C2: the script did not measure {sum(blind)} configurations, this page "
            f"{len(exp['C2']['blind'])}"
        )


def _shown(study: str, v: str) -> str:
    return " / ".join(_cell(study, "arm", PLANNERS.get(p, p)) for p in v.split("/") if p != "all")


def build(c: Campaign, date: str) -> tuple[str, dict[str, str]]:
    exp, res = expectations(c), study_results(c)
    changed = ruled_changes(res)
    cover = c9_cover(c, res)
    compare_script(c, exp, changed)
    intervals = {s: interval_changes(s, r) for s, r in res.items() if s not in rc.PAIRS}
    docs = {n: doc_changes(c, n) for n in DOCS}
    shared = _shared_rows(c)  # before the page starts: it may add a warning
    ran = [e for e, u in c.entries if c.complete or u.stage == 1]
    n_conf = sum(m["n_configurations"] for m in c.metas)
    waiting = {s: len(w) for s, w in c.waiting.items() if w}
    commits = " and ".join(f"`{m['git_commit'][:7]}` (stage {m['stage']})" for m in c.metas)
    hours = sum(float(m["total_wall_s"]) for m in c.metas) / 3600
    kept = sum(m["n_configurations_kept_from_interrupted_attempts"] for m in c.metas)

    L = [
        "# Storm results at the current code",
        "",
        f"> **Status:** recorded {date} from clean commit {commits} (`git_dirty: false`; "
        f"{n_conf} configurations, {len(ran)} runs of {len({e.study for e in ran})} studies; "
        f"{hours:.1f} h in the last attempt, {kept} configurations kept from interrupted attempts)"
        ". Design DL-159. Owner review pending."
        + ("" if c.complete else " **Stage 1 only:** the B3 + timeout runs are not rerun yet."),
        "",
        *warning_block(c.warnings),
        "## What was rerun, and why",
        "",
        "- **Recovery rule (DL-158):** a spacecraft now leaves RECOVERY only with valid, low "
        "radiation. Every recorded run whose mode history this changes was rerun: "
        f"{sum(e.role == 'DL-158' for e in ran)} runs here.",
        "- **B4 on May 2024 (DL-155):** the B4 rows of `storm_replay.csv` (all ten seeds) and of "
        "`per_spacecraft_risk_cases.csv` were recorded before the B4 correction of DL-095: "
        f"{sum(e.role == 'DL-155' for e in ran)} runs. B0 and B4 + re-sync on P-A, P-B and P-C "
        f"({sum(e.role == 'reference' for e in ran)} runs) are new references.",
        f"- **Unchanged runs:** {sum(e.role == 'pairing' for e in ran)} runs were repeated because "
        "a summary needs data their recorded row does not hold, and "
        f"{sum(e.role == 'control' for e in ran)} as controls.",
        "- **All other recorded rows are reused.** A replay of the supervisor predicts the same "
        "modes for them, and C1 tests that prediction by full runs.",
        '- **The recorded files, tables and figures stay as they are.** On this page "recorded" is '
        'the earlier value and "current" the rerun one. Bold marks a value that changed.',
        "- One simulation serves all studies with the same configuration hash. Each study's own "
        "functions give its rows, intervals and verdicts.",
        "- **Reproduce:** `uv run --locked python scripts/experiments/rerun_current.py --out <dir> "
        "--stage 1` (and `--stage 2`); this page: `scripts/experiments/build_rerun_page.py`, with "
        "the Findings from `scripts/experiments/rerun_current_findings.md`.",
        f"- **Files** in `docs/results/rerun_current/`: `{RUNS}*.csv` (old and new side by side), "
        f"the rerun rows and summaries under the recorded names, `{REFERENCE}`, "
        f"`{VERDICTS}*.json` and `{META}`.",
        "",
    ]
    if waiting:
        L += [
            "**Still out of date until stage 2:** "
            + ", ".join(f"{STUDIES[s][0]} ({n} B3 + timeout rows)" for s, n in waiting.items())
            + ". Their B3 + timeout summaries, and verdicts that need both planners, are not "
            "shown.",
            "",
        ]
    L += [
        "## Expectations stated before the runs",
        "",
        "From the header of the script and DL-159. They were not blind: about 50 of the "
        "configurations had been run before, unrecorded. C1 – C8 are recomputed from the csv "
        "files, C9 with the studies' own functions.",
        "",
    ]
    L += table(
        ["", "Expectation", "Result"],
        [[k[:2], TEXT[k], exp[k]["text"]] for k in TEXT]
        + [
            ["C9", "No verdict of a study with a stated rule changes", c9_text(cover, len(changed))]
        ],
    )
    L += coverage(c, exp, cover)
    L += ["### Exceptions", ""]
    some = False
    for k in TEXT:
        if xs := exp[k]["fails"]:
            some = True
            L.append(f"- **{k[:2]}, fails ({len(xs)}):** " + "; ".join(xs) + ".")
    if changed:
        some = True
        L.append(f"- **C9 ({len(changed)}):** listed in the next section.")
    if not some:
        L.append("None of the measured cases failed.")
    L += ["", "## Verdicts and intervals", "", "### Changed verdicts", ""]
    listed = [(s, ch) for s, r in res.items() for ch in r["changes"]]
    every = [(s, ch) for s, ch in listed if rc.is_verdict(ch["verdict"])]
    details = [(s, ch) for s, ch in listed if not rc.is_verdict(ch["verdict"])]
    if every:
        L += table(
            ["Study", "Verdict", "Stated rule", "Recorded", "Current"],
            [
                [
                    STUDIES[s][0],
                    _shown(s, ch["verdict"]),
                    "yes" if {"study": s, **ch} in changed else "no",
                    _verdict(ch["recorded"]),
                    f"**{_verdict(ch['current'])}**",
                ]
                for s, ch in every
            ],
        )
    else:
        L += ["None.", ""]
    L += [
        "### Changed details of verdicts",
        "",
        "Which runs fail an expectation, and the counts behind it. C9 is judged on the verdicts "
        "above, as fixed in DL-159 before the runs.",
        "",
    ]
    L += (
        table(
            ["Study", "Detail", "Recorded", "Current"],
            [
                [
                    STUDIES[s][0],
                    _shown(s, ch["verdict"]),
                    _detail(ch["recorded"]),
                    _detail(ch["current"]),
                ]
                for s, ch in details
            ],
        )
        if details
        else ["None.", ""]
    )
    L += ["### Changed intervals", ""]
    body = [r for rows in intervals.values() for r in rows]
    if body:
        L += [
            "Means with 95 % intervals. The last column says whether the interval's position "
            "against zero changed (retention changes and gains only).",
            "",
            *table(["Study", "Interval", "Recorded", "Current", "Side of zero changed"], body),
        ]
    else:
        L += ["None.", ""]
    L += [
        "## Recorded against current, by study",
        "",
        "Only runs whose recorded row was out of date. Seeds with equal values share a row; "
        '"–" means that the study\'s table does not hold the quantity.',
        "",
    ]
    for study, (title, page) in STUDIES.items():
        name = rc.STUDIES[study].file
        status_only = study == "b4_status"
        rows = run_table(
            c, study, name, lambda k, s=status_only: not s or k[3].startswith("b4_status")
        )
        if not rows:
            continue
        L += [
            f"### {title}",
            "",
            f"[`{page}`]({page})"
            + (
                f"; {waiting[study]} B3 + timeout rows wait for stage 2" if study in waiting else ""
            ),
            "",
            *rows,
        ]
        if study == "storm_replay":
            L += ["B4 beside the new references, utility:", "", *reference_table(c)]
        if status_only:
            L += [shared, ""]
    L += [
        "### Owner views and lost tasks",
        "",
        "Totals over all pairs of both studies, the unchanged ones included.",
        "",
        *pair_totals(c, res),
    ]
    for name in DOCS:
        L += [f"### `{name}`", ""]
        if name == "negative_results.json":
            L += ["Hazard times and span counts (N3 – N6) are summed over the spacecraft.", ""]
        L += (
            table(["Value", "Recorded", "Current"], docs[name])
            if docs[name]
            else ["No input of its verdicts changed. Message and byte counts are not compared.", ""]
            if name == "recorded_diagnostics.json"
            else ["No count or time that the pages quote changed.", ""]
        )
    L += [
        "## Findings",
        "",
        f"1. {TODO} what the recovery rule costs and gains in these runs.",
        f"2. {TODO} B4 on May 2024 against B0 and B4 + re-sync.",
        f"3. {TODO} which statements on the study pages need the current value.",
        f"4. {TODO} what the exceptions and changed verdicts above come from, if any.",
        "",
        "## Limits",
        "",
        "- The reuse of the other rows rests on a supervisor replay and on the controls of C1, not "
        "on rerunning every configuration.",
        *limits(c, exp, cover),
        "- Most seeds of a storm give the same value: they are not independent evidence.",
        "- The expectations were stated after some of these configurations had been seen.",
        *(
            []
            if c.complete
            else [
                "- B3 + timeout is not rerun yet, so no comparison of the two "
                "planners at the current code is possible for the changed "
                "storms."
            ]
        ),
        f"- {TODO} anything seen in the data that limits the conclusions.",
        "",
    ]
    return "\n".join(L), notes(c, exp, res, intervals, docs, date)


def with_findings(page: str, text: str) -> str:
    """The page with its TODO texts replaced by the two sections of ``text``."""
    parts = dict(s.split("\n", 1) for s in text.split("## ")[1:])
    if set(parts) != {"Findings", "Limits"}:
        raise SystemExit("the findings file needs the sections Findings and Limits, and no other")
    head, rest = page.split("## Findings\n", 1)
    _, limits_ = rest.split("## Limits\n", 1)
    kept = [x for x in limits_.strip().splitlines() if TODO not in x]
    new = [*parts["Limits"].strip().splitlines(), *kept]
    return "\n".join(
        [head + "## Findings", "", parts["Findings"].strip(), "", "## Limits", "", *new, ""]
    )


def _count(studies: Counter[str] | dict[str, int]) -> str:
    return "; ".join(f"{name_of(s)}: {n}" for s, n in studies.items()) or "–"


def name_of(study: str) -> str:
    return RAW[study] if study in RAW else STUDIES[study][0]


def coverage(c: Campaign, exp: dict[str, Row], cover: dict[str, Row]) -> list[str]:
    """How much of each expectation was measured."""
    out = [
        "### What was measured",
        "",
        "Counted from the files. A run is one configuration in one study, so a configuration "
        "that serves several studies counts in each; it may be measured in one of them and not "
        "in another. The last column but one counts the configurations that no study measured.",
        "",
    ]
    out += table(
        [
            "",
            "Runs it covers",
            "Measured",
            "Not measured",
            "Wait for stage 2",
            "Configurations never measured",
            "Not measured, by study",
        ],
        [
            [
                f"{k[:2]}{' (B4)' if k == 'C8a' else ' (references)' if k == 'C8b' else ''}",
                str(x["n"]),
                str(x["measured"]),
                str(x["n"] - x["measured"]),
                str(x["waiting"]),
                f"{len(x['blind'])} of {x['n_configurations']}",
                _count(x["unknown"]),
            ]
            for k, x in exp.items()
        ],
    )
    out += [
        '- **C1:** "measured" means compared in every recorded column. The others were compared '
        "in part (see Limits).",
        "- **C2:** for an unchanged run the value is the recorded one, which C1 shows to be "
        "unchanged.",
        "- **C3, C4** cover the runs with a storm. The new references have no recorded run to "
        "compare with.",
        "",
        "C9, in verdicts:",
        "",
    ]
    out += table(
        ["Study", "Verdicts", "Use rerun rows", "Use none: not measured", "Wait for stage 2"],
        [
            [
                STUDIES[s][0],
                str(len(x["verdicts"])),
                *(str(len(x[k])) for k in ("tested", "fixed", "waiting")),
            ]
            for s, x in cover.items()
        ],
    )
    fixed = [
        f"{STUDIES[s][0]}: " + ", ".join(_shown(s, v) for v in x["fixed"])
        for s, x in cover.items()
        if x["fixed"]
    ]
    if fixed:
        out += [
            "Not measured, because none of their rows is replaced: " + "; ".join(fixed) + ". "
            "Found by putting invented values into the replaced rows and judging again "
            "(`verdict_inputs.py`). That a verdict uses rerun rows does not mean that they "
            "could easily change it: a pooled interval also holds storms that were not rerun.",
            "",
        ]
    return out


def limits(c: Campaign, exp: dict[str, Row], cover: dict[str, Row]) -> list[str]:
    """What the expectations and files do not show (DL-161), counted from the files."""
    out = []
    stages = [1, 2] if c.complete else [1]
    hashes = {s: {u.config_hash for _, u in c.entries if u.stage == s} for s in stages}
    blind = exp["C2"]["blind"]
    script = [j["expectations"] for j in c.judged]
    by_stage = ", ".join(f"{len(blind & h)} of {len(h)} in stage {s}" for s, h in hashes.items())
    text = (
        f"- **C2 was not measured for {len(blind)} of {exp['C2']['n_configurations']} "
        f"configurations** ({by_stage}): their rows hold no count of payload steps in protected "
        f"modes. By study, in runs: {_count(exp['C2']['unknown'])}. "
    )
    if any(k.startswith("C2") for x in script for k in x):
        text += "The script's verdict file lists them too."
    else:
        text += (
            'The script read the missing count as 0. Its message "C1 and C2 hold for … '
            'configurations" therefore counts them as held, and its verdict file does not '
            "mention C2."
        )
    out.append(text)
    n = {k: [x[SCRIPT[k]]["n"] for x in script] for k in ("C3", "C4", "C5")}
    out.append(
        "- **C3 – C5 leave out the runs whose rows hold no hazard or protected time in seconds:** "
        + "; ".join(
            f"{k} {exp[k]['n'] - exp[k]['measured']} of {exp[k]['n']} runs "
            f"({len(exp[k]['blind'])} of {exp[k]['n_configurations']} configurations have it in no "
            "study)"
            for k in n
        )
        + ". The re-sync and B4 status tables hold only a digest of the mode history. The "
        "per-spacecraft risk table holds hours, which C6 compares instead. "
        + (
            "The script's verdict file lists them too."
            if all("not_measured" in x[SCRIPT["C3"]] for x in script)
            else "The script's verdict file shows this only in its number of rows ("
            + ", ".join(f"{k}: {' and '.join(map(str, v))}" for k, v in n.items())
            + ")."
        )
    )
    fixed = {s: len(x["fixed"]) for s, x in cover.items() if x["fixed"]}
    total = sum(len(x["verdicts"]) for x in cover.values())
    text = (
        f"- **C9 does not test {sum(fixed.values())} of its {total} verdicts:** they use no row "
        f"that is replaced, so they could not change ({_count(fixed)})."
    )
    if none := [name_of(s) for s, x in cover.items() if len(x["fixed"]) == len(x["verdicts"])]:
        text += f" For {', '.join(none)} that is every verdict."
    if waiting := {s: len(x["waiting"]) for s, x in cover.items() if x["waiting"]}:
        says = script[0]["C9_no_ruled_verdict_changes"]
        text += f" {sum(waiting.values())} more wait for stage 2 ({_count(waiting)})" + (
            f"; the script's verdict file says `held: true` for {says['n']} studies without them."
            if says["held"]
            else "."
        )
    out.append(text)
    for stage, parts in in_part(c).items():
        partly = {k: v for k, v in parts.items() if k != "every recorded column"}
        out.append(
            f"- **C1, stage {stage}:** {parts.total() - sum(partly.values())} of "
            f"{parts.total()} unchanged configurations were compared with a recorded row of "
            "their own"
            + (
                "."
                if not partly
                else f". The other {sum(partly.values())} have none; the script compared them with "
                "recorded runs of the same configuration: "
                + ", ".join(f"{v} by {k}" for k, v in partly.items())
                + ". The output files do not hold these comparisons. That they agreed follows "
                "only from the script having finished."
            )
        )
    out.append(
        "- **C1 takes an empty new cell as equal to a recorded 0,** because the older files "
        "hold a 0 where nothing was measured (DL-156). The output files do not say how often "
        "that happened."
    )
    if c.absent:
        out.append(
            "- **Recorded columns that the rerun tables lack,** although DL-159 promises the "
            "recorded columns: "
            + "; ".join(f"{', '.join(f'`{x}`' for x in v)} in `{k}`" for k, v in c.absent.items())
            + "."
            + (
                " Retention is the utility divided by that of the QUIET run of the same "
                "planner and seed in the recorded table; the summary holds its mean."
                if c.absent.get("storm_replay.csv") == ["retention"]
                else ""
            )
        )
    else:
        out.append("- The rerun tables hold every recorded column.")
    out.append(first_packet(c))
    return out


def decisions_at(commit: str) -> str | None:
    """The decision log at ``commit``; None if this repository does not hold the commit."""
    got = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{commit}:docs/DECISION_LOG.md"],
        capture_output=True,
        check=False,
    )
    return got.stdout.decode("utf-8") if got.returncode == 0 else None


def first_packet(c: Campaign) -> str:
    """Whether the runs hold DL-160, and whether it could matter to one of them."""
    said = []
    for m in c.metas:
        log, at = decisions_at(m["git_commit"]), f"stage {m['stage']} (`{m['git_commit'][:7]}`)"
        said.append(
            f"{at} cannot be placed, because this repository does not hold its commit"
            if log is None
            else f"{at} already holds it"
            if "\n| DL-160 |" in log
            else f"{at} predates it"
        )
    storm = [x for h, x in c.configs.items() if h in c.storm]
    starts = [
        f["start_s"] for x in storm for f in x.get("faults") or [] if f["type"] == "forecast_outage"
    ]
    early = sum(x <= 0 for x in starts)
    return (
        "- **DL-160** (a forecast that never arrived counts as missing): "
        + "; ".join(said)
        + f". It matters only if a spacecraft gets no first forecast. Of the {len(c.configs)} "
        f"configurations here {len(storm)} have a forecast service, and "
        + (
            f"**{early} have an outage from the first step**, so they may change."
            if early
            else "none has an outage at the first step"
            + (f" (the earliest starts at {fmt(min(starts))} s)" if starts else "")
            + ", so every spacecraft gets one and no run here changes."
        )
    )


def _verdict(v: Any) -> str:
    return "–" if v is None else str(v) if not isinstance(v, (dict, list)) else f"`{json.dumps(v)}`"


def _detail(v: Any) -> str:
    if not isinstance(v, list):
        return _verdict(v)
    return (
        "none"
        if not v
        else f"{len(v)}: "
        + ", ".join(f"`{x}`" if isinstance(x, str) else f"`{json.dumps(x)}`" for x in v)
    )


def _shared_rows(c: Campaign) -> str:
    """B4 and B4 + re-sync are the same runs as in the re-sync study."""
    a, b = c.new["resync_runs.csv"], c.new["b4_status_runs.csv"]
    shared = [k for k in b if k in a]
    bad = [
        k
        for k in shared
        if any(
            a[k][q] != b[k][q]
            for q in ("config_hash", "utility", "bytes_sent", "protection_digest")
        )
    ]
    if bad:
        c.warnings.append(f"{len(bad)} runs differ between the re-sync and B4 status tables")
    return (
        f"The {len(shared)} rerun rows of B4 and B4 + re-sync in this study equal those of the "
        "re-sync study above in "
        + ("every case." if not bad else f"{len(shared) - len(bad)} cases only.")
    )


# -- the notes ------------------------------------------------------------------------------
def notes(
    c: Campaign,
    exp: dict[str, Row],
    res: dict[str, Row],
    intervals: dict[str, list[list[str]]],
    docs: dict[str, list[list[str]]],
    date: str,
) -> dict[str, str]:
    """One dated note per affected page. Numbers only; the recorded text and tables stay."""
    out = {}
    ref = "[`RERUN_CURRENT.md`](RERUN_CURRENT.md)"
    for study, (_, page) in STUDIES.items():
        name = rc.STUDIES[study].file
        if name not in c.new:
            continue
        rows = [(k, c.old[name][k], b) for k, b in c.new[name].items()]
        why = {
            "DL-158": "with the earlier recovery rule (DL-158)",
            "DL-155": "with B4 before the correction of DL-095 (DL-155)",
        }
        by_role = {r: sum(c.role(study, k) == r for k, _, _ in rows) for r in why}
        if study == "storm_replay":  # P-C under B4 has both reasons
            both = sum(k[:2] == ("P-C", "rule_b4") for k, _, _ in rows)
            by_role = {"DL-158": by_role["DL-158"], "DL-155": by_role["DL-155"] + both}
        parts = [f"{n} {why[r]}" for r, n in by_role.items() if n]
        text = [
            f"> **Current values (note, {date}, DL-159).** "
            f"{'All' if len(rows) == len(c.old[name]) else len(rows)} of the "
            f"{len(c.old[name])} recorded runs behind this page were recorded before a change "
            "of the code that alters them ("
            + ", ".join(parts)
            + (f"; {both} fall under both" if study == "storm_replay" and both else "")
            + "). They were rerun."
        ]
        if c.waiting.get(study):
            text.append(
                f"{len(c.waiting[study])} B3 + timeout runs are out of date too and not rerun yet."
            )
        text += utility_text(study, name, rows)
        gone = [sum(x) for _, a, b in rows if (x := spans(a, b, "unprotected")) is not None]
        if gone:
            less, more = [x for x in gone if x < 0], [x for x in gone if x > 0]
            said = [f"falls in {len(less)} runs, by up to {fmt(-min(less))} s"] if less else []
            said += [f"**rises in {len(more)}, by up to {fmt(max(more))} s**"] if more else []
            text.append(
                "Unprotected hazard, summed over the spacecraft, "
                + (" and ".join(said) or "is unchanged")
                + "."
            )
        ivs = intervals.get(study, [])
        if ivs:
            crossed = [r for r in ivs if r[4] not in ("no", "–")]
            text.append(
                f"{len(ivs)} intervals change; "
                + (
                    f"{len(crossed)} of them change their position against zero: "
                    + "; ".join(f"{r[1]}, {r[2]} → {r[3]}" for r in crossed)
                    + "."
                    if crossed
                    else "none changes its position against zero."
                    if study != "storm_replay"
                    else "they are listed on the linked page."
                )
            )
        if study in res and res[study]["verdicts"]:
            ch = [x for x in res[study]["changes"] if rc.is_verdict(x["verdict"])]
            text.append(
                "Changed verdicts: "
                + (
                    "none"
                    if not ch
                    else "; ".join(
                        f"{_shown(study, x['verdict'])}: {_verdict(x['recorded'])} → "
                        f"{_verdict(x['current'])}"
                        for x in ch
                    )
                )
                + ("." if not res[study]["stale"] else " so far (B3 + timeout waits for stage 2).")
            )
        text.append(f"The text and tables below are as recorded; the current values are in {ref}.")
        out[page] = " ".join(text)
    for name, pages in DOC_PAGES.items():
        n = len(docs[name])
        text_ = f"`{name}` was computed again from runs at the current code: " + (
            f"{n} of its counts and times change"
            if n
            else "no input of its verdicts changes"
            if name == "recorded_diagnostics.json"
            else "none of its counts and times changes"
        )
        for page in pages:
            out[page] = (
                f"{out[page]} {text_}."
                if page in out
                else f"> **Current values (note, {date}, DL-159).** {text_} ({ref}). The text "
                "and tables below are as recorded."
            )
    return out


def utility_text(study: str, name: str, rows: list[Any]) -> list[str]:
    """Recorded and current utility range of the runs whose utility changes, by planner."""
    cols = rc.cr.KEYS[name]
    at = cols.index("planner") if "planner" in cols else None
    groups: dict[str, list[tuple[float, float]]] = defaultdict(list)
    unknown = 0
    for k, a, b in rows:
        x, y = num(a["utility"]), num(b["utility"])
        if x is None or y is None:
            unknown += 1
        elif x != y:
            groups[PLANNERS[k[at]] if at is not None else "B4"].append((x, y))
    moved = sum(map(len, groups.values()))
    text = f"Utility changes in {moved} of these runs"
    if groups:
        text += ": " + "; ".join(
            f"{p}, {_range([x for x, _ in v])} recorded and {_range([y for _, y in v])} now, "
            f"a change of {_range([y - x for x, y in v], True)}"
            for p, v in groups.items()
        )
    return [text + (f" ({unknown} not measured)" if unknown else "") + "."]


def _range(xs: list[float], sign: bool = False) -> str:
    lo, hi = ((signed if sign else fmt)(v, 0) for v in (min(xs), max(xs)))
    return lo if lo == hi else f"{lo} to {hi}"


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument(
        "out",
        type=Path,
        nargs="*",
        default=[RESULTS / rc.cr.FOLDER],
        help="stage 1 output, then stage 2 if finished, or one folder with both "
        "(default: %(default)s)",
    )
    ap.add_argument("--page", type=Path, required=True)
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--date", default="TODO-DATE")
    ap.add_argument("--findings", type=Path, help="text for the TODOs: Findings and Limits")
    a = ap.parse_args()
    c = Campaign(a.out)
    page, notes_ = build(c, a.date)
    if a.findings:
        page = with_findings(page, a.findings.read_text(encoding="utf-8"))
    a.page.write_text(page, encoding="utf-8", newline="\n")
    a.notes.mkdir(parents=True, exist_ok=True)
    for name, text in notes_.items():
        (a.notes / name).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(
        f"wrote {a.page} and {len(notes_)} notes"
        + (f"; {len(c.warnings)} checks need attention" if c.warnings else "")
    )


if __name__ == "__main__":
    main()
