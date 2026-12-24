"""The results page of the DL-162 batch on SYNTHETIC output of ``b4_provisional.py``.

The files are written by the script's own ``main()`` with every simulation replaced by the
recorded values plus invented outcomes, and marked ``"synthetic": true``. No run is started and
no output of the batch is read."""

# ruff: noqa: RUF001
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
Row = dict[str, Any]
Job = tuple[str, str, str, str, int]
Edit = Callable[[Job, Row], None]


def _load(name: str, path: Path) -> ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


page_of = _load(
    "build_b4_provisional_page", ROOT / "scripts/experiments/build_b4_provisional_page.py"
)
M = page_of.bp
B4, NEW, B0, RESYNC = M.B4, M.NEW, M.B0, M.RESYNC
P_B2: Job = ("may2024", "may2024", "P-B", NEW, 2)
OCT7: Job = ("heldout", "20241007", "no_lookahead", NEW, 1)


# -- the stand-in runs --------------------------------------------------------------------------
def ids(a: int, b: int) -> list[str]:
    return [f"T{i:04d}" for i in range(a, b)]


def invented(job: Job, tables: dict[str, Any]) -> Row:
    """B4 as recorded, with invented losses; the variant returns them, so G1 - G9 hold."""
    group, storm, arm, variant, seed = job
    b4 = tables[page_of.planned()[(group, storm, arm, B4, seed)]]
    n, utility = int(b4["n_completed"]), int(float(b4["utility"]))
    pair = (group, storm, arm, seed)
    nothing_to_do = page_of.inert(pair)
    lost = [] if nothing_to_do or group == "fault" else ids(n, n + 2)  # QUIET completes them
    keeps = variant != B4 and bool(lost)
    more = 2 if keeps or page_of.kind(pair) == "quiet" else 0
    row = {
        "group": group,
        "storm": storm,
        "arm": arm,
        "variant": variant,
        "seed": seed,
        "config_hash": page_of.planned()[job],
        "utility": utility + (6 if keeps else 0),
        "n_completed": n + (2 if keeps else 0),
        "n_duplicates": int(b4.get("n_duplicates", 0)),
        "bytes_sent": int(b4.get("bytes_sent", 100_000)),
        "messages_sent": 50,
        "exits": 0 if nothing_to_do else 4,
        "tasks_shared": 9,
        "tasks_returned": (0 if nothing_to_do else 2) if variant == NEW else None,
        "protected_payload_steps": 0,
        "protection_digest": "p",
        "outputs_sha256": "n" if variant == NEW and not nothing_to_do else "o",
        "completed": ids(0, n + more),
        "not_done_available": [] if keeps else lost,
        "split": None if variant == B0 else [] if keeps else lost[:1],
        "wall_s": 1.0,
    }
    if variant == NEW and not nothing_to_do:
        row["bytes_sent"] += 10
    if variant == RESYNC:
        row["bytes_sent"] += 500
    return row


def batch(out: Path, monkeypatch: pytest.MonkeyPatch, edit: Edit | None = None) -> Path:
    """``main()`` on invented rows; ``edit`` changes a row before the script sees it."""
    from astramesh.evaluation import manifest

    # a rerun (DL-159) without new rows but with the references of seed 1 - 3 on P-A, P-B, P-C
    folder = out / "stand_in_rerun"
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(M.cr, "FOLDER", str(folder))
    (folder / M.cr.META).write_text(
        json.dumps({"git_dirty": False, "preview": False, "recorded_sha256": {}, "withdrawn": {}})
    )
    plain = {h: {k: v for _, want in x for k, v in want.items()} for h, x in M.recorded().items()}
    rows = {j: invented(j, plain) for j in M.jobs()}
    reference = [
        {k: r[k] for k in ("utility", "n_completed", "n_duplicates", "bytes_sent", "config_hash")}
        for j, r in rows.items()
        if j[2] in ("P-A", "P-B", "P-C") and j[3] in (B0, RESYNC)
    ]
    write(folder / "storm_replay_reference.csv", reference)
    if edit is not None:
        for j, r in rows.items():
            edit(j, r)
    monkeypatch.setattr(manifest, "git_state", lambda root: {"commit": "a" * 40, "dirty": False})
    monkeypatch.setattr(M, "provenance", lambda root, script: {})
    monkeypatch.setattr(M, "b4_without_record", lambda *_: [])  # slow; test_b4_provisional.py
    monkeypatch.setattr(M, "run_jobs", lambda run, todo, *a: ((j, rows[j], False) for j in todo))
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out)])
    M.main()
    meta = json.loads((out / page_of.META).read_text())
    (out / page_of.META).write_text(json.dumps({**meta, "synthetic": True}))
    # the task lists, whether or not the script writes them
    change(out, lambda j, r: r.update({k: json.dumps(rows[j][k]) for k in page_of.TASK_LISTS}))
    return out


def write(path: Path, rows: list[Row]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def change(out: Path, edit: Edit, name: str = page_of.RUNS) -> None:
    """Edit the written file, as damage or a missing measurement would."""
    rows: list[Row] = page_of.read_csv(out / name)
    for r in rows:
        edit((r["group"], r["storm"], r["arm"], r.get("variant", ""), int(r["seed"])), r)
    write(out / name, rows)


def at(*jobs: Job, **values: Any) -> Edit:
    def edit(j: Job, r: Row) -> None:
        if j in jobs:
            r.update(values)

    return edit


def line(page: str, start: str) -> str:
    return next(x for x in page.splitlines() if x.startswith(start))


def results(page: str) -> dict[str, str]:
    """G -> its result cell."""
    rows = [x for x in page.split("### Consequence")[0].splitlines() if x.startswith("| G")]
    return {r.split("|")[1].strip(): r.split("|")[3].strip() for r in rows}


def make(out: Path) -> str:
    text: str = page_of.build(page_of.Batch(out), "2026-12-28")
    return text


# -- all held -----------------------------------------------------------------------------------
CASES = {"G1": 33, "G2": 78, "G3": 76, "G4": 194, "G5": 77, "G6": 90, "G7": 194, "G8": 40, "G9": 11}


def test_all_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page = make(batch(tmp_path, monkeypatch))
    assert "need attention" not in page, page[:1500]
    assert page.startswith("# B4 with a provisional hand-on (SYNTHETIC DATA)\n\n> **SYNTHETIC:")
    assert "commit `aaaaaaa` (`git_dirty: false`; 432 runs;" in page
    assert results(page) == {g: f"**Held** ({n} of {n} cases measured)" for g, n in CASES.items()}
    assert "All nine hold: **the variant stays an option, off by default.**" in page
    assert "None of the measured cases fails." in page
    assert "### Not measured" not in page
    # 238 runs beside the variant: 194 B4, and 9 B0 and 3 re-sync runs have a stand-in reference
    assert "Of the 238 runs of B4, B0 and B4 + re-sync, 206 have a recorded run" in page
    assert "**32 have none.**" in page
    assert "| B0, May 2024 replay | 33 | 9 | 24 | 9 | 9 | 9 | 9 |" in page
    assert "| B4 + re-sync, May 2024 replay | 11 | 3 | 8 | 3 | 3 | 3 | 3 |" in page
    assert "| B4, May 2024 replay | 36 | 36 | 0 | 36 | 36 | 36 | 0 |" in page
    assert "| B4, fault scenarios | 100 | 100 | 0 | 100 | 100 | 0 | 0 |" in page
    assert "(B0, seed 1 – 3: P-B/q90, P-C/q90, P-A/tol50," in page
    assert "; B4 + re-sync, seed 1: P-B/q90, P-C/q90," in page
    assert page.count(page_of.TODO) == 5
    # texts come from the decision, word for word
    assert (
        "| G8 | S07 – S10: utility not below B4 and duplicates not above it on any seed. |" in page
    )
    assert "If G2, G3, G4 or G8 fails, the variant stays an experiment. If only G1," in page
    blind = {x.split("|")[1].strip(): x.split("|")[4].strip() for x in page.splitlines()
             if x.startswith("| G")}  # fmt: skip
    assert [g for g, x in blind.items() if x == "no"] == ["G2", "G3", "G4", "G6", "G7"]
    assert blind["G1"] == "yes for 30 cases; no for P-B at 100 pfu (3)"
    assert blind["G5"] == "yes for S00 – S05 and 5 000 km (62 cases); no for QUIET (15)"
    assert blind["G8"] == "yes"
    assert blind["G9"] == "yes for 10 cases; no for P-B at 100 pfu (1)"
    # one table for each of the 13 development storms and spacings, and a row for each run
    assert page.count("\n### ") == 13 + 1 + 3
    assert "- **11 storm pairs are left out,**" in page
    tail = page.split("## Results by storm")[1]
    assert sum(x.startswith("| ") and "---" not in x for x in tail.splitlines()) >= 58 + 36 + 33
    assert line(tail, "| P-B | 1 | 980 → **986** | 2 → **0** | 1 → **0** | 1 → **0** |")
    assert "| P-B | 2 | 980 / 986 / 986 / – | 2 / 0 / 0 / – | 1 / 0 / n/a / – |" in tail


def test_the_decision_still_names_the_five_pairs() -> None:
    text = page_of.quote(r"(only in 5 of the storm pairs .*?\))")
    for _, storm, _, _ in page_of.TROUBLE:
        name = f"{storm[:4]}-{storm[4:6]}-{storm[6:]}" if storm.isdigit() else "18 Jul 2023"
        assert name in text
    assert "all without look-ahead" in text
    design = {(g, s, a, n) for g, s, a, _, n in M.jobs()}
    assert set(page_of.TROUBLE) <= design
    with pytest.raises(SystemExit, match="no longer holds"):
        page_of.quote("(a passage that is not there)")


# -- one failure of each kind ---------------------------------------------------------------------
@pytest.mark.parametrize(("g", "job", "values", "shown"), [
    ("G1", ("may2024", "may2024", "P-A", B0, 2), {"utility": 5000},
     "- **G1:** May 2024 replay, P-A, seed 2 (blind; utility 1 042 against 5 000)."),
    ("G2", OCT7, {"utility": 1},
     "- **G2:** 7 Oct 2024, A1 no look-ahead, seed 1 (utility 1 against 347)."),
    ("G3", OCT7, {"n_duplicates": 7},
     "- **G3:** 7 Oct 2024, A1 no look-ahead, seed 1 (duplicates 7 against 0)."),
    ("G4", ("fault", "S09", "24h", NEW, 4), {"protection_digest": "q"},
     "- **G4:** S09, seed 4 (protection differs)."),
    ("G4", ("may2024", "may2024", "P-A", RESYNC, 1), {"protected_payload_steps": 3},
     "- **G4:** May 2024 replay, P-A, seed 1 (payload steps in protected modes: B4 + re-sync 3)."),
    ("G5", ("fault", "S04", "24h", NEW, 4), {"outputs_sha256": "x"},
     "- **G5:** S04, seed 4 (blind; outputs differ)."),
    ("G5", ("may2024", "may2024", "QUIET", NEW, 1), {"outputs_sha256": "x"},
     "- **G5:** May 2024 replay, QUIET, seed 1 (not blind; outputs differ)."),
    ("G6", P_B2, {"not_done_available": ["T0001"], "split": ["T0001"]},
     "- **G6:** May 2024 replay, P-B, seed 2 (split tasks lost while available: 1)."),
    ("G7", ("fault", "S07", "24h", NEW, 4), {"messages_sent": 51},
     "- **G7:** S07, seed 4 (messages 51 against 50, bytes +10 (+0.010 %))."),
    ("G7", ("fault", "S07", "24h", NEW, 4), {"bytes_sent": 100_501},
     "- **G7:** S07, seed 4 (messages 50 against 50, bytes +501 (+0.501 %))."),
    ("G8", ("fault", "S08", "24h", NEW, 9), {"n_duplicates": 2},
     "- **G8:** S08, seed 9 (utility 144 against 144, duplicates 2 against 0)."),
    ("G9", ("may2024", "may2024", "P-B", RESYNC, 1), {"bytes_sent": 100_010},
     "- **G9:** May 2024 replay, P-B, seed 1 (not blind; utility 986 against 986, bytes 100 010 "
     "against 100 010)."),
])  # fmt: skip
def test_one_failure_of_each_kind(
    g: str, job: Job, values: Row, shown: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if g in ("G1", "G9"):  # these change a run that the check against recorded runs covers
        monkeypatch.setattr(M, "compare_recorded", lambda rows, results=None: ([], []))
    page = make(batch(tmp_path, monkeypatch, at(job, **values)))
    got = results(page)
    assert {k for k, v in got.items() if not v.startswith("**Held**")} == {g}
    assert got[g] == f"**Failed** (1 of {CASES[g]} measured cases fail)"
    assert shown in page
    assert "the script says" not in page
    if g in page_of.DECIDING:
        assert f"{g} failed: **the variant stays an experiment.**" in page
    else:
        assert f"{g} failed, but none of G2, G3, G4 and G8:" in page
        assert "stays an experiment.**" not in page


def test_g6_total_can_fail_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def as_many(j: Job, r: Row) -> None:
        if j[3] == NEW and r["group"] != "fault" and r["exits"]:
            n = r["n_completed"]
            r["not_done_available"] = ids(n - 2, n)

    page = make(batch(tmp_path, monkeypatch, as_many))
    assert results(page)["G6"] == (
        "**Failed** (0 of 90 measured cases fail; the total is not lower than under B4)"
    )
    assert "- **G6, total:** not fewer tasks lost while available than under B4." in page


def test_the_five_pairs_are_always_shown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page = make(batch(tmp_path, monkeypatch, at(OCT7, n_duplicates=7)))
    part = page.split("## The five storm pairs")[1].split("\n## ")[0]
    for name in ("6 Jun 2024", "7 Oct 2024", "25 Oct 2024", "17 Jan 2026", "18 Jul 2023"):
        assert part.count(f"| {name}, A1 no look-ahead, seed 1 |") == 2
    assert "| held | **failed** | held | held | held |" in part
    assert "More duplicates than under B4 in 1 of the 5 pairs." in part
    assert "7 Oct 2024, A1 no look-ahead, seed 1 (0 → **7**)" in page.split("## Limits")[1]


# -- missing values -----------------------------------------------------------------------------
def test_a_missing_value_is_never_held_and_never_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s08: Job = ("fault", "S08", "24h", NEW, 9)
    out = batch(tmp_path, monkeypatch)
    change(out, at(OCT7, n_duplicates=""))
    change(out, at(s08, protected_payload_steps="", utility=""))
    page = make(out)
    got = results(page)
    assert got["G2"] == "**Held** (78 of 78 cases measured)"
    assert got["G3"] == "**Not measured** (75 of 76 cases measured, none of them fails)"
    assert got["G4"] == "**Not measured** (193 of 194 cases measured, none of them fails)"
    assert got["G8"] == "**Not measured** (39 of 40 cases measured, none of them fails)"
    assert "Not measured: G3, G4 and G8. **The rule cannot be applied yet.**" in page
    assert "- **G3 (1):** 7 Oct 2024, A1 no look-ahead, seed 1." in page
    assert "0 → **n/a**" in line(page, "| 7 Oct 2024, A1 no look-ahead, seed 1 |")
    row = line(page.split("## Results by fault scenario")[1], "| S08 |")
    assert "| 144.0 → **n/a** | 0 / 9 / 0 (1 n/a) |" in row
    # the script had the values, so the two disagree, and the page says so
    assert "> - G3: the script says held with 0 failing of 76 measured cases, this page not" in page
    assert f"`{page_of.PAIRS}` and `{page_of.RUNS}` disagree on 2 runs" in page


def test_a_failure_counts_although_other_values_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = batch(tmp_path, monkeypatch, at(P_B2, protection_digest="q"))
    change(out, lambda j, r: r.update(protected_payload_steps="") if j[3] != B4 else None)
    page = make(out)
    assert results(page)["G4"].startswith("**Failed** (1 of 1 measured cases fail; 193 not")
    assert "G4 failed: **the variant stays an experiment.**" in page


def test_a_missing_column_is_not_measured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = batch(tmp_path, monkeypatch)
    change(out, lambda j, r: r.pop("outputs_sha256"))
    page = make(out)
    assert results(page)["G5"] == "**Not measured** (0 of 77 cases measured)"
    assert "Not measured: G5, so not all hold. **The owner decides.**" in page
    assert "; and 65 more." in page


def test_without_task_lists_the_lost_tasks_come_from_the_pairs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = batch(tmp_path, monkeypatch)
    with_lists = make(out)
    s01 = "| S01 | 1 – 10 | 144.0 | 0 / 10 / 0 |"
    assert line(with_lists, s01).startswith(f"{s01} 0 | 0 | 0 | 0 |")
    assert "is a definition of this page, not of DL-162" in with_lists

    def drop(j: Job, r: Row) -> None:
        for k in page_of.TASK_LISTS:
            del r[k]

    change(out, drop)
    page = make(out)
    assert "need attention" not in page
    assert results(page) == results(with_lists)
    assert "| P-B | 2 | 980 / 986 / 986 / – | 2 / 0 / n/a / – |" in page
    assert line(page, s01).startswith(f"{s01} n/a | n/a | 0 | 0 |")
    assert "**Lost while available is not measured for the fault scenarios:**" in page
    # and without the pairs' values either, G6 is not measured
    change(out, lambda j, r: r.update(new_lost_available_split=""), page_of.PAIRS)
    page = make(out)
    assert results(page)["G6"] == "**Not measured** (0 of 90 cases measured)"
    assert "- **G6, totals:** not measured." in page


# -- refusing -----------------------------------------------------------------------------------
def test_what_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = batch(tmp_path, monkeypatch)
    good = json.loads((out / page_of.META).read_text())
    for changed, message in (
        ({"preview": True}, "preview"),
        ({"git_dirty": True}, "clean commit"),
        ({"differences_from_recorded_runs": ["x"]}, "nothing is judged"),
        ({"config_hashes": {}}, "another configuration"),
    ):
        (out / page_of.META).write_text(json.dumps({**good, **changed}))
        with pytest.raises(page_of.IncompleteRun, match=message):
            page_of.Batch(out)
    (out / page_of.META).write_text(json.dumps(good))
    rows = page_of.read_csv(out / page_of.RUNS)
    write(out / page_of.RUNS, rows[:-1])
    with pytest.raises(
        page_of.IncompleteRun, match="1 runs missing or unexpected, first fault/S10"
    ):
        page_of.Batch(out)
    write(out / page_of.RUNS, [*rows, rows[0]])
    with pytest.raises(page_of.IncompleteRun, match="there twice"):
        page_of.Batch(out)
    (out / page_of.META).unlink()  # written last: the run has not ended
    with pytest.raises(page_of.IncompleteRun, match="not a finished run"):
        page_of.Batch(out)


def test_hand_written_findings_are_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out, page = batch(tmp_path / "out", monkeypatch), tmp_path / "page.md"
    monkeypatch.setattr(sys, "argv", ["x", str(out), "--page", str(page)])
    page_of.main()
    page_of.main()  # still untouched, so it may be built again
    edited = page.read_text(encoding="utf-8").replace(page_of.TODO, "A finding:", 1)
    page.write_text(edited, encoding="utf-8")
    with pytest.raises(SystemExit, match="hand-written findings"):
        page_of.main()
    assert page.read_text(encoding="utf-8") == edited
