"""Build B4_PROVISIONAL.md from the finished output of b4_provisional.py (DL-162).

    uv run python scripts/experiments/build_b4_provisional_page.py [<folder>] \\
        --page docs/results/B4_PROVISIONAL.md [--date 2026-12-28]

Without a folder it reads ``docs/results``, where the output files are to be committed, so the page
can be built again at any time. G1 - G9 are judged here from the csv files, not copied: the script's
own verdicts are only compared with them, and a disagreement is shown at the top of the page. Their
texts, the known limits and the consequence of a failure are quoted from DL-162.

A value that a file does not hold is None here and "n/a" on the page, never 0. An expectation with
a missing value and no failure reads "not measured", not "held" (DL-162).

Refuses a folder without the meta file (written last), a preview, a run from a tree that was not
clean, missing or foreign runs, another configuration, and a batch whose repeated runs differ from
the recorded ones; then nothing is written. It does not overwrite a page in which a finding has been
written either. Interpretation is left as TODO text. No simulation is run.
"""

# ruff: noqa: RUF001
from __future__ import annotations

import argparse
import functools
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import b4_provisional as bp  # noqa: E402
from build_rerun_page import (  # noqa: E402
    ARMS,
    TODO,
    IncompleteRun,
    fmt,
    load_finished,
    num,
    read_csv,
    seed_text,
    signed,
    storm_name,
    table,
    warning_block,
)

RUNS, PAIRS = "b4_provisional_runs.csv", "b4_provisional_pairs.csv"
META = "b4_provisional_meta.json"
DECISIONS = ROOT / "docs/DECISION_LOG.md"
B4, NEW, B0, RESYNC = bp.B4, bp.NEW, bp.B0, bp.RESYNC
NAMES = {B4: "B4", NEW: "Variant", B0: "B0", RESYNC: "B4 + re-sync"}
G = tuple(f"G{i}" for i in range(1, 10))
DECIDING = ("G2", "G3", "G4", "G8")  # a failure keeps the variant an experiment (DL-162)
STEPS = "protected_payload_steps"
TASK_LISTS = ("completed", "not_done_available")
TEXT_COLUMNS = (
    "group",
    "storm",
    "arm",
    "variant",
    "config_hash",
    "protection_digest",
    "outputs_sha256",
)
Row = dict[str, Any]
Pair = tuple[str, str, str, int]  # group, storm or scenario, arm, seed
Known = bool | None  # None: the files do not say
#: the storm pairs in which DL-162 expects possible trouble
TROUBLE: tuple[Pair, ...] = (
    ("heldout", "20240606", "no_lookahead", 1),
    ("heldout", "20241007", "no_lookahead", 1),
    ("heldout", "20241025", "no_lookahead", 1),
    ("heldout", "20260117", "no_lookahead", 1),
    ("phase5", "jul18_2023", "no_lookahead", 1),
)


# -- reading and refusing -----------------------------------------------------------------
@functools.cache
def planned() -> dict[bp.Job, str]:
    """The design's runs, with the configuration hash that the repository gives each."""
    from astramesh.core.config import parse_scenario

    return {j: parse_scenario(bp.config(j)).config_hash() for j in bp.jobs()}


def typed(r: dict[str, str]) -> Row:
    """A row with None for every empty cell."""
    out: Row = {}
    for k, v in r.items():
        if k in TEXT_COLUMNS:
            out[k] = v or None
        elif k in ("split", *TASK_LISTS):
            out[k] = json.loads(v) if v else None
        else:
            out[k] = num(v)
    return out


class Batch:
    """The finished output, checked against the design and the repository."""

    def __init__(self, out: Path) -> None:
        self.meta = m = load_finished(out, RUNS, META, (PAIRS,))
        if m.get("preview") is not False:
            raise IncompleteRun(f"{out} is a preview; nothing written")
        if m.get("git_dirty") is not False or not m.get("git_commit"):
            raise IncompleteRun(f"{out} is not from a clean commit; nothing written")
        if m["differences_from_recorded_runs"]:
            raise IncompleteRun("runs differ from the recorded ones: nothing is judged (DL-162)")
        self.warnings: list[str] = []
        self.raw = read_csv(out / RUNS)
        self.runs: dict[bp.Job, Row] = {}
        for r in self.raw:
            job = (r["group"], r["storm"], r["arm"], r["variant"], int(r["seed"]))
            if job in self.runs:
                raise IncompleteRun(f"{bp.run_name(r)} is there twice; nothing written")
            self.runs[job] = typed(r)
        design = planned()
        if wrong := sorted("/".join(map(str, j)) for j in set(design) ^ set(self.runs)):
            raise IncompleteRun(
                f"{len(wrong)} runs missing or unexpected, first {wrong[0]}; nothing written"
            )
        for j, h in design.items():
            name = "/".join(map(str, j))
            if not h == self.runs[j]["config_hash"] == m["config_hashes"].get(name):
                raise IncompleteRun(f"{name}: another configuration than in the repository")
        self.pairs: list[Pair] = [(g, s, a, n) for g, s, a, v, n in design if v == NEW]
        self.has_lists = all(k in self.raw[0] for k in TASK_LISTS)
        self._read_pairs(out)

    def run(self, p: Pair, variant: str) -> Row | None:
        return self.runs.get((*p[:3], variant, p[3]))

    def get(self, p: Pair, variant: str, k: str) -> Any:
        """None if the run is not in the design, or if its row does not hold ``k``."""
        r = self.run(p, variant)
        return None if r is None else r.get(k)

    def both(self, p: Pair, k: str) -> tuple[Any, Any]:
        """``k`` under B4 and under the variant."""
        return self.get(p, B4, k), self.get(p, NEW, k)

    def n_split(self, p: Pair, variant: str) -> int | None:
        s = self.get(p, variant, "split")
        return None if s is None else len(s)

    def _read_pairs(self, out: Path) -> None:
        """The pairs file holds the lost tasks, which the runs file may not; the rest of it is
        compared with the runs file."""
        self.filed: dict[Pair, dict[str, str]] = {
            (r["group"], r["storm"], r["arm"], int(r["seed"])): r for r in read_csv(out / PAIRS)
        }
        if set(self.filed) != set(self.pairs):
            raise IncompleteRun(f"{PAIRS} does not hold the pairs of the design; nothing written")
        bad = 0
        for p, r in self.filed.items():
            for tag, v in (("b4", B4), ("new", NEW)):
                mine = {
                    "utility": self.get(p, v, "utility"),
                    "duplicates": self.get(p, v, "n_duplicates"),
                    "bytes": self.get(p, v, "bytes_sent"),
                    "messages": self.get(p, v, "messages_sent"),
                    "split": self.n_split(p, v),
                }
                if self.has_lists and p[0] != bp.FAULT:
                    mine["lost_available"], mine["lost_available_split"] = self.lost(p, v)
                bad += any(num(r.get(f"{tag}_{k}")) != x for k, x in mine.items())
        if bad:
            self.warnings.append(f"`{PAIRS}` and `{RUNS}` disagree on {bad} runs")

    def lost(self, p: Pair, variant: str) -> tuple[float | None, float | None]:
        """Tasks lost while a spacecraft was available, and how many of them have split views.
        Lost means that the reference run completed them: B4 under QUIET, or S00 for a fault
        scenario. From the task lists, or else from the pairs file, which holds them only for B4
        and the variant, and only for the storms."""
        if not self.has_lists:
            tag = {B4: "b4", NEW: "new"}.get(variant)
            r = self.filed[p]
            return num(r.get(f"{tag}_lost_available")), num(r.get(f"{tag}_lost_available_split"))
        g, s, a, n = p
        arm = {bp.FAULT: a, bp.MAY: "QUIET"}.get(g, "quiet")
        ref = self.get((g, "S00" if g == bp.FAULT else s, arm, n), B4, "completed")
        mine = self.get(p, variant, "not_done_available")
        if ref is None or mine is None:
            return None, None
        gone, split = set(mine) & set(ref), self.get(p, variant, "split")
        return len(gone), None if split is None else len(gone & set(split))


# -- DL-162 -------------------------------------------------------------------------------
@functools.cache
def decision() -> str:
    lines = DECISIONS.read_text(encoding="utf-8").splitlines()
    return next(x for x in lines if x.startswith("| DL-162 |"))


def quote(pattern: str) -> str:
    """The passage of DL-162 that ``pattern`` captures, word for word."""
    got = re.search(pattern, decision())
    if got is None:
        raise SystemExit(f"DL-162 no longer holds the passage {pattern!r}")
    return got[1].strip()


def expectation_text(g: str) -> str:
    return quote(rf"\*\*{g}\*\* (.*?) \*\*(?:G\d|Not blind:)\*\*")


# -- G1 - G9 ------------------------------------------------------------------------------
def kind(p: Pair) -> str:
    if p[0] == bp.FAULT:
        return "fault"
    return "quiet" if p[2].lower() == "quiet" else "storm"


def spacing(p: Pair) -> str:
    return p[1] if p[0] == "spread" else "20km"


def inert(p: Pair) -> bool:
    return kind(p) == "quiet" or p[1] in bp.INERT_FAULTS or spacing(p) == "5000km"


def every(*xs: Known) -> Known:
    """False if one is known to be false; otherwise None if one is not known."""
    return False if False in xs else None if None in xs else True


def known(x: Any, y: Any, ok: Callable[[Any, Any], bool]) -> Known:
    return None if x is None or y is None else ok(x, y)


def at_least(x: Any, y: Any) -> Known:
    return known(x, y, lambda a, b: a >= b)


def equal(x: Any, y: Any) -> Known:
    return known(x, y, lambda a, b: a == b)


def judge(b: Batch, g: str, p: Pair) -> Known:
    """One expectation for one pair."""
    if g in ("G1", "G2", "G9"):
        other = {"G1": B0, "G2": B4, "G9": RESYNC}[g]
        kept = at_least(b.get(p, NEW, "utility"), b.get(p, other, "utility"))
        if g != "G9":
            return kept
        sent = known(b.get(p, NEW, "bytes_sent"), b.get(p, other, "bytes_sent"), lambda x, y: x < y)
        return every(kept, sent)
    if g == "G3":
        return at_least(*b.both(p, "n_duplicates"))
    if g == "G4":  # "no payload step in a protected mode": in every run beside the pair
        steps = [r.get(STEPS) for v in NAMES if (r := b.run(p, v)) is not None]
        return every(equal(*b.both(p, "protection_digest")), *(equal(n, 0) for n in steps))
    if g == "G5":
        return equal(*b.both(p, "outputs_sha256"))
    if g == "G6":
        return equal(b.lost(p, NEW)[1], 0)
    if g == "G7":  # 0.5 % in whole numbers, without rounding
        few = known(*b.both(p, "bytes_sent"), lambda x, y: 1000 * y <= 1005 * x)
        return every(equal(*b.both(p, "messages_sent")), few)
    return every(judge(b, "G2", p), judge(b, "G3", p))  # G8


COVERS: dict[str, Callable[[Pair], bool]] = {
    "G1": lambda p: p[0] == bp.MAY and kind(p) == "storm",
    "G2": lambda p: kind(p) == "storm",
    "G3": lambda p: kind(p) == "storm" and spacing(p) == "20km",
    "G4": lambda p: True,
    "G5": inert,
    "G6": lambda p: kind(p) != "fault" and spacing(p) == "20km",
    "G7": lambda p: True,
    "G8": lambda p: kind(p) == "fault" and not inert(p),
    "G9": lambda p: p[0] == bp.MAY and kind(p) == "storm" and p[3] == 1,
}


def blind(g: str, p: Pair) -> bool:
    """Whether the outcome was unseen when it was predicted (DL-162)."""
    if g in ("G1", "G9"):
        return p[2] != "P-B"
    if g == "G5":
        return kind(p) == "fault" or spacing(p) == "5000km"
    return g == "G8"


def why(b: Batch, g: str, p: Pair) -> str:
    """The values behind a failure."""

    def against(other: str, k: str, what: str) -> str:
        return f"{what} {fmt(b.get(p, NEW, k))} against {fmt(b.get(p, other, k))}"

    if g == "G4":
        parts = []
        if equal(*b.both(p, "protection_digest")) is False:
            parts.append("protection differs")
        steps = [f"{NAMES[v]} {fmt(n)}" for v in NAMES if (n := b.get(p, v, STEPS))]
        if steps:
            parts.append(f"payload steps in protected modes: {', '.join(steps)}")
        return "; ".join(parts)
    if g == "G5":
        return "outputs differ"
    if g == "G6":
        return f"split tasks lost while available: {fmt(b.lost(p, NEW)[1])}"
    if g == "G7":
        return (
            against(B4, "messages_sent", "messages") + f", bytes {change(*b.both(p, 'bytes_sent'))}"
        )
    other = {"G1": B0, "G9": RESYNC}.get(g, B4)
    parts = [] if g == "G3" else [against(other, "utility", "utility")]
    if g in ("G3", "G8"):
        parts.append(against(other, "n_duplicates", "duplicates"))
    if g == "G9":
        parts.append(against(other, "bytes_sent", "bytes"))
    return ", ".join(parts)


def expectations(b: Batch) -> dict[str, Row]:
    out: dict[str, Row] = {}
    for g in G:
        cases = [p for p in b.pairs if COVERS[g](p)]
        got = {p: judge(b, g, p) for p in cases}
        x: Row = {
            "cases": cases,
            "fails": [p for p in cases if got[p] is False],
            "unknown": [p for p in cases if got[p] is None],
            "total_fails": False,
        }
        complete = not x["unknown"]
        if g == "G6":  # its second half: fewer lost in total, over the pairs that hold both
            lost = {p: (*b.lost(p, B4), *b.lost(p, NEW)) for p in cases}
            whole = [v for v in lost.values() if None not in v]
            x["n_total"], x["totals"] = len(whole), [sum(c) for c in zip(*whole, strict=True)]
            complete = complete and len(whole) == len(cases)
            x["total_fails"] = len(whole) == len(cases) and not x["totals"][2] < x["totals"][0]
        failed = x["fails"] or x["total_fails"]
        x["verdict"] = "failed" if failed else "held" if complete else "not measured"
        out[g] = x
    return out


def result(x: Row) -> str:
    n, left = len(x["cases"]), len(x["unknown"])
    if x["verdict"] == "held":
        return f"**Held** ({n} of {n} cases measured)"
    if x["verdict"] == "not measured":
        rest = ", none of them fails" if left < n else ""
        return f"**Not measured** ({n - left} of {n} cases measured{rest})"
    parts = [f"{len(x['fails'])} of {n - left} measured cases fail"]
    if x["total_fails"]:
        parts.append("the total is not lower than under B4")
    if left:
        parts.append(f"{left} not measured")
    return f"**Failed** ({'; '.join(parts)})"


def blind_text(g: str, x: Row) -> str:
    n = Counter(blind(g, p) for p in x["cases"])
    if len(n) == 1:
        return "yes" if n[True] else "no"
    if g == "G5":
        return f"yes for S00 – S05 and 5 000 km ({n[True]} cases); no for QUIET ({n[False]})"
    return f"yes for {n[True]} cases; no for P-B at 100 pfu ({n[False]})"


def compare_script(b: Batch, exp: dict[str, Row]) -> None:
    """The script's verdicts against these."""
    words = {"held": "held", "not held": "failed", "not measured": "not measured"}
    for g, x in exp.items():
        theirs = next(v for k, v in b.meta["expectations"].items() if k.startswith(f"{g}_"))
        said, n = words[theirs["verdict"]], theirs["n_measured"]
        named = {f for f in theirs["failures"] if "/" in f}  # without the total of G6
        mine = {f"{s}/{t}/{a}/seed{k}" for s, t, a, k in x["fails"]}
        measured = len(x["cases"]) - len(x["unknown"])
        if (said, named, n) != (x["verdict"], mine, measured):
            b.warnings.append(
                f"{g}: the script says {said} with {len(named)} failing of {n} measured cases, "
                f"this page {x['verdict']} with {len(mine)} of {measured}"
            )


# -- the check against recorded runs --------------------------------------------------------
def recorded_check(b: Batch) -> list[str]:
    """What the B4, B0 and re-sync runs were compared with, counted from the files."""
    tables = bp.recorded(bp.RESULTS)
    bad, none = bp.compare_recorded(b.raw, bp.RESULTS)
    then = b.meta["runs_without_a_recorded_one"]
    if bad:
        b.warnings.append(
            f"{len(bad)} values differ from the recorded tables as they are now, first {bad[0]}"
        )
    if set(none) != set(then):
        b.warnings.append(
            f"{len(none)} runs have no recorded one now, {len(then)} had none when the batch ran"
        )
    parts: dict[str, Callable[[str], bool]] = {
        "development storms": lambda g: g not in (bp.MAY, bp.FAULT),
        "May 2024 replay": lambda g: g == bp.MAY,
        "fault scenarios": lambda g: g == bp.FAULT,
    }
    body = []
    files: set[str] = set()
    for v in (B4, B0, RESYNC):
        for part, inside in parts.items():
            sel = [r for r in b.raw if r["variant"] == v and inside(r["group"])]
            if not sel:
                continue
            held = [tables.get(r["config_hash"], []) for r in sel]
            files |= {name for x in held for name, _ in x}
            has: list[set[str]] = [{k for _, want in x for k in want} for x in held]
            counts = [len(sel), sum(map(bool, held)), sum(not x for x in held)]
            for k in ("utility", "n_completed", "n_duplicates", "bytes_sent"):
                counts.append(sum(k in x for x in has))
            body.append([f"{NAMES[v]}, {part}", *map(str, counts)])
    n = sum(r["variant"] != NEW for r in b.raw)
    equal_text = (
        f"**{len(bad)} values differ now.**"
        if bad
        else "Every value that a recorded row holds is equal."
    )
    out = [
        f"Of the {n} runs of B4, B0 and B4 + re-sync, {n - len(none)} have a recorded run with the "
        f"same configuration. {equal_text} **{len(none)} have none.** The last four columns count "
        "the runs for which a recorded row holds the value.",
        "",
        *table(
            [
                "Runs",
                "Number",
                "With a recorded run",
                "Without",
                "Utility",
                "Completed",
                "Duplicates",
                "Bytes",
            ],
            body,
        ),
        f"Compared with {', '.join(f'`{x}`' for x in sorted(files))}, at the current values "
        "(DL-159).",
        "",
    ]
    if none:
        seeds: dict[tuple[str, str], list[str]] = defaultdict(list)
        for r in b.raw:
            if bp.run_name(r) in none:
                run = r["arm"] if r["group"] == bp.MAY else f"{r['storm']} {r['arm']}"
                seeds[r["variant"], run].append(r["seed"])
        runs: dict[str, list[str]] = defaultdict(list)  # runs with the same seeds together
        for (v, run), s in seeds.items():
            runs[f"{NAMES[v]}, seed {seed_text(s)}"].append(run)
        listed = "; ".join(f"{k}: {', '.join(x)}" for k, x in runs.items())
        out += [f"Without a recorded run, so nothing checks them ({listed}).", ""]
    return out


# -- tables ---------------------------------------------------------------------------------
def storm_label(p: Pair) -> str:
    if p[0] == bp.MAY:
        return "May 2024 replay"
    if p[1] == bp.MAY:
        return "May 2024, four different tolerances"
    return storm_name(p[1])


def label(p: Pair) -> str:
    if p[0] == bp.FAULT:
        return f"{p[1]}, seed {p[3]}"
    return f"{storm_label(p)}, {ARMS.get(p[2], p[2])}, seed {p[3]}"


def change(x: float | None, y: float | None) -> str:
    """The difference, and in brackets relative to ``x``."""
    if x is None or y is None:
        return "n/a"
    return "0" if x == y else f"{signed(y - x, 0)} ({signed(100 * (y / x - 1), 3)} %)"


def move(x: float | None, y: float | None, nd: int = 0) -> str:
    """B4 → variant, or one number if both are equal."""
    return fmt(x, nd) if x == y else f"{fmt(x, nd)} → **{fmt(y, nd)}**"


def total(xs: Sequence[float | None]) -> float | None:
    """None if a value is missing: the sum of the others would read as the sum of all."""
    there = [x for x in xs if x is not None]
    return sum(there) if len(there) == len(xs) else None


OUTCOMES = [
    "Utility",
    "Lost while available",
    "Of these split",
    "Split views",
    "Duplicates",
    "Bytes, B4",
    "Bytes, change",
]


def outcome_values(b: Batch, p: Pair, v: str) -> list[float | None]:
    return [b.get(p, v, "utility"), *b.lost(p, v), b.n_split(p, v), b.get(p, v, "n_duplicates")]


def outcomes(b: Batch, p: Pair) -> list[str]:
    n = b.both(p, "bytes_sent")
    return [
        *map(move, outcome_values(b, p, B4), outcome_values(b, p, NEW)),
        fmt(n[0]),
        change(*n),
    ]


def storm_tables(b: Batch) -> list[str]:
    out = [
        "## Results by storm",
        "",
        "Each cell is B4 → variant, or one number where both are equal; bold marks a change. "
        '"Lost while available": tasks that B4 completed in the QUIET run of the same storm and '
        "seed and this run did not, though a spacecraft was in a tasking mode for a whole window. "
        '"Split views": tasks on whose owner the four spacecraft disagree at the end.',
        "",
    ]
    for s in dict.fromkeys(p[:2] for p in b.pairs if p[0] not in (bp.MAY, bp.FAULT)):
        sel = [p for p in b.pairs if p[:2] == s]
        rows = [[ARMS.get(p[2], p[2]), str(p[3]), *outcomes(b, p)] for p in sel]
        out += [f"### {storm_label(sel[0])}", "", *table(["Run", "Seed", *OUTCOMES], rows)]
    may = [p for p in b.pairs if p[0] == bp.MAY]
    rows = [[p[2], str(p[3]), *outcomes(b, p)] for p in may]
    out += [
        "### May 2024 replay, one tolerance for all four",
        "",
        *table(["Run", "Seed", *OUTCOMES], rows),
        "**Beside B0 and B4 + re-sync.** Each cell is B4 / variant / B0 / B4 + re-sync. A dash "
        "means that the run is not in the design (re-sync at seeds 2 and 3). B0 holds no owner "
        "view, so its split views are n/a.",
        "",
    ]

    def beside(p: Pair, get: Callable[[Pair, str], float | None]) -> str:
        return " / ".join("–" if b.run(p, v) is None else fmt(get(p, v)) for v in NAMES)

    columns: dict[str, Callable[[Pair, str], float | None]] = {
        "Utility": lambda p, v: b.get(p, v, "utility"),
        "Lost while available": lambda p, v: b.lost(p, v)[0],
        "Split views": b.n_split,
        "Duplicates": lambda p, v: b.get(p, v, "n_duplicates"),
        "Bytes": lambda p, v: b.get(p, v, "bytes_sent"),
    }
    out += table(
        ["Run", "Seed", *columns],
        [
            [p[2], str(p[3]), *(beside(p, get) for get in columns.values())]
            for p in may
            if kind(p) == "storm"
        ],
    )
    if not b.has_lists:
        out += [
            f"`{RUNS}` holds no task lists, so the lost tasks of B0 and B4 + re-sync are not "
            "measured.",
            "",
        ]
    return out


def fault_tables(b: Batch) -> list[str]:
    body = []
    differ: list[Pair] = []
    for s in dict.fromkeys(p[1] for p in b.pairs if p[0] == bp.FAULT):
        sel = [p for p in b.pairs if p[:2] == (bp.FAULT, s)]
        x, y = ([outcome_values(b, p, v) for p in sel] for v in (B4, NEW))
        old, new = ([total(c) for c in zip(*z, strict=True)] for z in (x, y))
        mean = [None if z[0] is None else z[0] / len(sel) for z in (old, new)]
        sent = [total([b.get(p, v, "bytes_sent") for p in sel]) for v in (B4, NEW)]
        utility = [(i[0], j[0]) for i, j in zip(x, y, strict=True)]
        there = [(i, j) for i, j in utility if i is not None and j is not None]
        seeds = [sum(j < i for i, j in there), sum(j == i for i, j in there)]
        seeds.append(len(there) - sum(seeds))
        text = " / ".join(map(str, seeds))
        if len(there) < len(sel):
            text += f" ({len(sel) - len(there)} n/a)"
        body.append(
            [
                s,
                seed_text([str(p[3]) for p in sel]),
                move(mean[0], mean[1], 1),
                text,
                *map(move, old[1:], new[1:]),
                fmt(sent[0]),
                change(*sent),
            ]
        )
        differ += [p for p, i, j in zip(sel, x, y, strict=True) if i != j]
    head = ["Scenario", "Seeds", "Utility, mean", "Seeds lower / equal / higher", *OUTCOMES[1:]]
    out = [
        "## Results by fault scenario",
        "",
        "B4 → variant. Utility is the mean over the seeds; the other columns are sums. A sum or "
        "mean with a missing value is n/a.",
        "",
        *table(head, body),
    ]
    if b.has_lists:
        out += [
            '"Lost while available" takes the B4 run of S00 with the same seed as the reference. '
            "This is a definition of this page, not of DL-162, and no expectation uses it. It goes "
            "by the mode alone: a spacecraft in a tasking mode can still be switched off, or have "
            "a payload that gives no valid observation (S01 – S03), so there it does not mean that "
            "the loss could be avoided.",
            "",
        ]
    else:
        out += [
            "**Lost while available is not measured for the fault scenarios:** they have no QUIET "
            f"run, and `{RUNS}` holds no task lists.",
            "",
        ]
    if differ:
        out += [
            "**Seeds with another outcome than under B4** (bytes aside):",
            "",
            *table(["Run", *OUTCOMES], [[label(p), *outcomes(b, p)] for p in differ]),
        ]
    else:
        out += ["Bytes aside, no seed has another outcome than under B4.", ""]
    return out


def trouble_table(b: Batch) -> list[str]:
    def short(x: Known) -> str:
        return "n/a" if x is None else "held" if x else "**failed**"

    judged = ("G2", "G3", "G4", "G6", "G7")
    more = [judge(b, "G3", p) for p in TROUBLE]
    missing = f" ({more.count(None)} not measured)" if None in more else ""
    passage = quote(r"(A replay of the supervisor alone finds .*?May 2024 replays\.)")
    return [
        "## The five storm pairs with expected trouble",
        "",
        "Tasks can be doubled when one spacecraft's exit or return is not yet reported while "
        f'another\'s report arrives. DL-162: "{passage}" The five are shown whatever their result, '
        "and are also in the tables below.",
        "",
        *table(["Run", *OUTCOMES], [[label(p), *outcomes(b, p)] for p in TROUBLE]),
        *table(
            ["Run", "Exits from the tasking modes", "Tasks returned", *judged],
            [
                [
                    label(p),
                    move(*b.both(p, "exits")),
                    fmt(b.get(p, NEW, "tasks_returned")),
                    *(short(judge(b, g, p)) for g in judged),
                ]
                for p in TROUBLE
            ],
        ),
        f"More duplicates than under B4 in {more.count(False)} of the {len(TROUBLE)} pairs"
        f"{missing}.",
        "",
    ]


# -- the page ---------------------------------------------------------------------------------
def names(xs: Sequence[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def consequence(exp: dict[str, Row]) -> str:
    rule = quote(r"(If G2, G3, G4 or G8 fails, .*?new storm\.)")
    failed = [g for g in G if exp[g]["verdict"] == "failed"]
    waiting = [g for g in G if exp[g]["verdict"] == "not measured"]
    deciding = [g for g in failed if g in DECIDING]
    others = [g for g in failed if g not in DECIDING]
    if deciding:
        now = f"{names(deciding)} failed: **the variant stays an experiment.**"
        if others:
            now += f" {names(others)} failed too."
    elif undecided := [g for g in waiting if g in DECIDING]:
        now = f"Not measured: {names(undecided)}. **The rule cannot be applied yet.**"
        if others:
            now += f" {names(others)} failed, which every description of the variant must name."
    elif others:
        now = (
            f"{names(others)} failed, but none of G2, G3, G4 and G8: **the variant stays an "
            "option, off by default, and every description of it names the failure.**"
        )
        if waiting:
            now += f" Not measured: {names(waiting)}."
    elif waiting:
        now = f"Not measured: {names(waiting)}, so not all hold. **The owner decides.**"
    else:
        now = "All nine hold: **the variant stays an option, off by default.**"
    return f'Fixed in DL-162 before the runs: "{rule}"\n\n{now}'


def cases(b: Batch, exp: dict[str, Row]) -> list[str]:
    """Every failing case, what was not measured, and the values without a pass mark."""
    out = ["### Failing cases", ""]
    said = {True: "blind; ", False: "not blind; ", None: ""}
    for g, x in exp.items():
        mixed = len({blind(g, p) for p in x["cases"]}) > 1
        for p in x["fails"]:
            tag = said[blind(g, p)] if mixed else ""
            out.append(f"- **{g}:** {label(p)} ({tag}{why(b, g, p)}).")
        if x["total_fails"]:
            out.append(f"- **{g}, total:** not fewer tasks lost while available than under B4.")
    if len(out) == 2:
        out.append("None of the measured cases fails.")
    out.append("")
    if any(x["unknown"] for x in exp.values()):
        out += ["### Not measured", ""]
        for g, x in exp.items():
            if ps := x["unknown"]:
                rest = f"; and {len(ps) - 12} more" if len(ps) > 12 else ""
                shown = "; ".join(map(label, ps[:12]))
                out.append(f"- **{g} ({len(ps)}):** {shown}{rest}.")
        out.append("")
    g6 = exp["G6"]
    if g6["n_total"]:
        old, old_split, new, new_split = map(fmt, g6["totals"])
        totals = (
            f"lost while available {old} under B4 and {new} under the variant, of these split "
            f"{old_split} and {new_split}, over {g6['n_total']} of {len(g6['cases'])} pairs"
        )
    else:
        totals = "not measured"
    far = "; ".join(
        f"{ARMS.get(p[2], p[2])} {move(*b.both(p, 'n_duplicates'))}"
        for p in b.pairs
        if spacing(p) == "2000km"
    )
    exits = [b.get(p, B4, "exits") for p in exp["G5"]["cases"]]
    unknown = f" ({exits.count(None)} not measured)" if None in exits else ""
    return [
        *out,
        "### Reported beside the expectations",
        "",
        f"- **G6, totals:** {totals}.",
        f"- **Duplicates at 2 000 km** (no pass mark): {far}.",
        f"- **G5 runs with an exit from the tasking modes:** {sum(map(bool, exits))} of "
        f"{len(exits)}{unknown}. In a run without one, no task is handed on for protection, so it "
        "only shows that the option does nothing until it is needed.",
        "",
    ]


def limits(b: Batch) -> list[str]:
    left = [
        s for g, s, a, v, _ in bp.resync_jobs() if v == "b4" and g != "test" and a == bp.REFUSED_ARM
    ]
    seeds = {str(p[3]) for p in b.pairs if p[0] not in (bp.MAY, bp.FAULT)}
    more = [p for p in b.pairs if judge(b, "G3", p) is False]
    doubled = "; ".join(f"{label(p)} ({move(*b.both(p, 'n_duplicates'))})" for p in more)
    g8 = [p for p in b.pairs if COVERS["G8"](p)]
    top = [
        equal(b.get(p, B4, "utility"), b.get((p[0], "S00", p[2], p[3]), B4, "utility")) for p in g8
    ]
    known_limits = quote(r"\*\*Known limits:\*\* (.*?) Random agent-level cases")
    return [
        "- **All storms were seen before.** None is a held-out test: the batch can show that the "
        "variant repairs known failures, not that it helps on a new storm.",
        f"- **The development storms have one seed** ({seed_text(sorted(seeds))}). Messages are "
        "lost at random, and one lost report at the wrong moment can cost or double tasks. One "
        "seed can miss such a case, or show a rare one.",
        f"- **{len(left)} storm pairs are left out,** the runs without hysteresis "
        f"({'; '.join(map(storm_name, left))}). They set `recovery_min_dwell_s` to 0, which the "
        "option refuses. G2, G3, G4, G6 and G7 say nothing about them.",
        "- **S06 (stale status reports) was not run.** The option acts on what the reports say, so "
        "it should not help there. Whether it does harm is not known.",
        f'- **Known cases of double work and loss** (DL-162): "{known_limits}" These numbers come '
        "from unrecorded agent-level tests, not from this batch.",
        f"- **More duplicates than under B4 in this batch:** {doubled or 'in no measured pair'}.",
        f"- **G8, utility:** B4 already reaches the utility of S00 in {top.count(True)} of the "
        f"{len(g8)} runs of S07 – S10. There the variant can only equal it or lose.",
        "- **What the files cannot show:** which tasks were done twice, and when; whether a "
        "failure comes from a lost message or from the order of the reports; how protection "
        "differs if G4 fails, because they hold only a digest of the mode history and hazard "
        "times; and in what the outputs differ if G5 fails.",
        "- **The check against recorded runs** leaves out the duplicates of the fault scenarios, "
        "whose recorded rows predate DL-095, and the bytes of the May 2024 replay and the fault "
        "scenarios. Its table counts what was compared.",
    ]


def build(b: Batch, date: str) -> str:
    exp = expectations(b)
    compare_script(b, exp)
    check = recorded_check(b)  # before the page starts: it may add a warning
    m = b.meta
    n = Counter(j[3] for j in b.runs)
    part = Counter(
        {bp.MAY: "May 2024 replay", bp.FAULT: "fault scenarios"}.get(p[0], "development storms")
        for p in b.pairs
    )
    synthetic = bool(m.get("synthetic"))
    L = ["# B4 with a provisional hand-on" + (" (SYNTHETIC DATA)" if synthetic else ""), ""]
    if synthetic:
        L += [
            "> **SYNTHETIC: the numbers on this page are invented to test the page builder. This "
            "is not a result; no simulation was run.**",
            "",
        ]
    L += [
        f"> **Status:** recorded {date} from clean commit `{m['git_commit'][:7]}` (`git_dirty: "
        f"false`; {len(b.runs)} runs; {float(m['total_wall_s']) / 3600:.1f} h on {m['workers']} "
        f"workers in the last attempt, {m['n_runs_kept_from_interrupted_attempts']} runs kept from "
        "interrupted attempts). Design DL-162. Owner review pending.",
        "",
        *warning_block(b.warnings),
        "## What was run",
        "",
        "- **The variant** (`agents.provisional_hand_on`, off by default): a task that a "
        "spacecraft hands on when it leaves the tasking modes returns to it if no new owner "
        "confirms it. It targets the loss of DL-155: when all spacecraft enter protection in the "
        "same step, B4 drops every remaining task.",
        f"- **Pairs:** {len(b.pairs)} runs of the variant, each paired with B4 at the same commit "
        f"and seed ({', '.join(f'{k} {v}' for k, v in part.items())}); nothing else differs. On "
        f"the May 2024 replay there are also {n[B0]} runs of B0 and {n[RESYNC]} of B4 + re-sync.",
        "- **Reproduce:** `uv run --locked python scripts/experiments/b4_provisional.py --out "
        "<dir>`; this page: `scripts/experiments/build_b4_provisional_page.py`.",
        f"- **Files:** [`{RUNS}`]({RUNS}), [`{PAIRS}`]({PAIRS}), [`{META}`]({META}).",
        "",
        "## Check against the recorded runs",
        "",
        *check,
        "## Expectations stated before the runs",
        "",
        "Texts from DL-162, judged here from the csv files. An expectation with a missing value "
        'and no failure is "not measured", never held. "Blind" says whether the outcome was unseen '
        "when it was predicted.",
        "",
        *table(
            ["", "Expectation", "Result", "Blind"],
            [[g, expectation_text(g), result(x), blind_text(g, x)] for g, x in exp.items()],
        ),
        "### Consequence",
        "",
        consequence(exp),
        "",
        *cases(b, exp),
        *trouble_table(b),
        *storm_tables(b),
        *fault_tables(b),
        "## Findings",
        "",
        "<!-- HAND-WRITTEN: replace the TODO lines after reading the data. -->",
        "",
        f"1. {TODO} what the variant repairs, and where it changes nothing.",
        f"2. {TODO} the variant against B0 and B4 + re-sync on May 2024.",
        f"3. {TODO} the five pairs with expected trouble, and any added duplicates.",
        f"4. {TODO} what the failing cases come from, if any.",
        "",
        "## Limits",
        "",
        *limits(b),
        f"- {TODO} anything seen in the data that limits the conclusions.",
        "",
    ]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument(
        "out",
        type=Path,
        nargs="?",
        default=bp.RESULTS,
        help="the folder with the output files (default: %(default)s)",
    )
    ap.add_argument("--page", type=Path, required=True)
    ap.add_argument("--date", default="TODO-DATE")
    a = ap.parse_args()
    b = Batch(a.out)
    page = build(b, a.date)
    if a.page.is_file() and a.page.read_text(encoding="utf-8").count(TODO) < page.count(TODO):
        raise SystemExit(f"{a.page} has hand-written findings; choose another --page")
    a.page.write_text(page, encoding="utf-8", newline="\n")
    attention = f"; {len(b.warnings)} checks need attention" if b.warnings else ""
    print(f"wrote {a.page}{attention}")


if __name__ == "__main__":
    main()
