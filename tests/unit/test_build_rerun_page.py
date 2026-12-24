"""The results page of the rerun (DL-159, DL-161) on SYNTHETIC output of ``rerun_current.py``.

The output is written by the script's own ``main()``, with every simulation replaced by the
recorded values (``test_rerun_current.py``) plus invented changes. No run is started and no output
of the campaign is read."""

# ruff: noqa: RUF001
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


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


fake = _load("rerun_current_stand_ins", ROOT / "tests/unit/test_rerun_current.py")
br = _load("build_rerun_page", ROOT / "scripts/experiments/build_rerun_page.py")
m = fake.m
vi = sys.modules["verdict_inputs"]
IncompleteRun, read_csv = br.IncompleteRun, br.read_csv
B3, B4 = "cbba_b3_timeout", "rule_b4"


def invented(unit: Any) -> dict[str, Any]:
    """Recorded values with changes that meet C1 - C8: DL-158 runs lose 3 points and are protected
    for 600 s more; B4 on May 2024 keeps 372."""
    res: dict[str, Any] = fake._fake_unit(unit)
    for e, r in res["rows"]:
        r.pop("retention", None)  # storm_replay_comparison.run_one does not give it
        if e.study in ("negative", "recorded_diagnostics", "storm_diagnostics"):
            continue
        if e.study == "storm_replay" and e.role in m.CHANGING and e.job[1] == B4:
            r["utility"], r["n_completed"] = 372, 110
        elif e.role == "DL-158":
            r["utility"] -= 3
            if e.job[0] == "20241025" and "bytes_sent" in r:
                r["bytes_sent"] += 100
        if e.study == "per_spacecraft_risk" and e.job[0] == "position":
            r["row"] = {**r["row"], "utility": 372}
        if e.role == "DL-158":
            if isinstance(r.get("protected_s"), str) and r["protected_s"][:1] == "{":
                more = {k: v + 600.0 for k, v in json.loads(r["protected_s"]).items()}
                r["protected_s"] = json.dumps(more)
            elif "protected_s" in r:
                r["protected_s"] += 600.0
            for q in ("protected_outside_hazard_s", "false_protection_s"):
                if e.study in ("storm_replay", "handover") and q in r:
                    r[q] += 600.0
    return res


def campaign(out: Path, monkeypatch: pytest.MonkeyPatch, stage: int, unit: Any = invented) -> Path:
    from astramesh.evaluation import manifest

    monkeypatch.setattr(manifest, "git_state", lambda root: {"commit": "a" * 40, "dirty": False})
    monkeypatch.setattr(m, "provenance", lambda root, script: {})
    monkeypatch.setattr(m, "run_jobs", lambda run, todo, *a: ((u, unit(u), False) for u in todo))
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), "--stage", str(stage)])
    m.main()
    return out


def as_507bff5(out: Path, stage: int) -> Path:
    """The files as the script wrote them for the campaign: without what DL-161 added later."""
    write(out / "storm_replay.csv", [{k: v for k, v in r.items() if k != "retention"}
                                     for r in read_csv(out / "storm_replay.csv")])  # fmt: skip
    path = out / f"{br.VERDICTS}_stage{stage}.json"
    d = json.loads(path.read_text())
    exp = {k: v for k, v in d["expectations"].items() if k[:2] != "C2"}
    for x in exp.values():
        for k in ("not_measured", "n_verdicts", "use_no_rerun_row", "waiting"):
            x.pop(k, None)
        x["held"] = not x["failures"] if x["n"] else None
    path.write_text(json.dumps({**d, "expectations": exp}))
    return out


@pytest.fixture(scope="module")
def stages(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(m.cr, "FOLDER", "no_rerun")
        one = as_507bff5(campaign(tmp_path_factory.mktemp("one"), mp, 1), 1)
        mp.setattr(m.cr, "FOLDER", str(one))
        two = as_507bff5(campaign(tmp_path_factory.mktemp("two"), mp, 2), 2)
    return one, two


def edit(path: Path, change: Any) -> None:
    write(path, [r for r in read_csv(path) if change(r) is not False])


def write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def line(page: str, start: str) -> str:
    return next(x for x in page.splitlines() if x.startswith(start))


def test_both_stages(stages: tuple[Path, Path]) -> None:
    c = br.Campaign(stages)
    page, notes = br.build(c, "2026-12-24")
    assert "need attention" not in page, page[:1500]
    assert "451 configurations, 604 runs of 15 studies" in page
    assert "Stage 1 only" not in page
    for k in ("C1", "C2", "C3", "C4", "C5", "C7", "C9"):
        assert "| **Held where measured** (" in line(page, f"| {k} |"), k
    assert "| **Held** (110 runs) |" in line(page, "| C6 |")
    assert page.count("| C8 | ") == 2
    assert "| **Held** (110 runs) |" in line(page, "| C8 | B4")  # 11 variants of 10 seeds
    assert "| P-B | rule" not in page
    assert "| P-B, B4 | 1 – 10 | 980 → **372** |" in page
    assert "| P-B | 1 – 3 | 980 | 372 |" in page  # beside the references
    assert "| 18 Jul 2023, B3 + timeout, Baseline | 1 – 3 | 1 067 → **1 064** |" in page
    assert "None of the measured cases failed." in page
    assert "| `position` | 1 | 980 → **372** |" in page
    assert page.count(br.TODO) == 5
    assert set(notes) == {p for _, p in br.STUDIES.values()} | {
        "NEGATIVE_RESULTS.md",
        "RECORDED_DIAGNOSTICS.md",
    }
    n = notes["STORM_REPLAY.md"]
    assert n.startswith("> **Current values (note, 2026-12-24, DL-159).** 120 of the 240 recorded")
    assert (
        "(20 with the earlier recovery rule (DL-158), 110 with B4 before the correction of DL-095 "
        "(DL-155); 10 fall under both)"
    ) in n
    assert "B4, 795 to 1 122 recorded and 372 now, a change of −750 to −423" in n
    assert "B3 + timeout, 946 recorded and 943 now, a change of −3" in n
    assert "Changed verdicts" not in n  # the study states no rule
    assert "Unprotected hazard, summed over the spacecraft, is unchanged." in n
    assert notes["PER_SPACECRAFT_RISK.md"].count("All of the 10 recorded runs") == 1
    assert max(map(len, notes.values())) < 1100
    assert "[`RERUN_CURRENT.md`](RERUN_CURRENT.md)" in n
    assert all("\n" not in x for x in notes.values())
    assert "storm_diagnostics.json" in notes["MULTI_STORM.md"]


def c9_of(page: str) -> dict[str, tuple[int, ...]]:
    """Study -> verdicts, those that use rerun rows, those that do not, those that wait."""
    part = page.split("C9, in verdicts:")[1].split("\n\n")[1].splitlines()[2:]
    cells = [[x.strip() for x in r.strip("|").split("|")] for r in part]
    return {r[0]: tuple(map(int, r[1:])) for r in cells}


def coverage_of(page: str) -> dict[str, list[str]]:
    part = page.split("### What was measured")[1].split("C9, in verdicts:")[0]
    rows = [r for r in part.splitlines() if r.startswith("| C")]
    cells = [[x.strip() for x in r.strip("|").split("|")] for r in rows]
    return {r[0]: r[1:] for r in cells}


def test_the_page_and_the_corrected_script_agree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The script counts the unmeasured runs itself; the page counts them from the files."""
    monkeypatch.setattr(m.cr, "FOLDER", "no_rerun")
    out = campaign(tmp_path, monkeypatch, 1)
    c = br.Campaign([out])
    page, _ = br.build(c, "d")
    assert "need attention" not in page
    assert "The rerun tables hold every recorded column." in page
    assert page.count("The script's verdict file lists them too.") == 2
    assert "`held: true`" not in page
    script = c.judged[0]["expectations"]
    exp = br.expectations(c)
    for k, name in {**br.SCRIPT, "C2": "C2_no_payload_step_in_protected_mode"}.items():
        assert script[name]["not_measured"] == dict(exp[k]["unknown"]), k
    p = out / f"{br.VERDICTS}_stage1.json"
    d = json.loads(p.read_text())
    d["expectations"]["C2_no_payload_step_in_protected_mode"]["n_not_measured"] = 0
    p.write_text(json.dumps(d))
    page, _ = br.build(br.Campaign([out]), "d")
    assert "C2: the script did not measure 0 configurations, this page 132" in page


# ---- what was measured (DL-161) -------------------------------------------------------------
def test_the_page_counts_what_was_not_measured(stages: tuple[Path, Path]) -> None:
    """Against a count from the raw rows, which the page does not read."""
    n: dict[str, set[str]] = {"C2": set(), "C5": set()}
    runs = dict.fromkeys(n, 0)
    units, _ = br.planned()
    for u in units:
        holds = {"C2": False, "C5": False}
        for e, raw in invented(u)["rows"]:
            r = raw.get("row", raw)
            c2 = any(r.get(x, "") != "" for x in br.C2_COLUMNS)
            c5 = "protected" in m.protection(r)
            runs["C2"] += not c2
            runs["C5"] += e.role == "DL-158" and not c5
            holds = {"C2": holds["C2"] or c2, "C5": holds["C5"] or c5}
        n["C2"] |= set() if holds["C2"] else {u.config_hash}
        if not holds["C5"] and any(e.role == "DL-158" for e in u.entries):
            n["C5"].add(u.config_hash)
    page, _ = br.build(br.Campaign(stages), "d")
    cover = coverage_of(page)
    assert cover["C2"][:5] == ["604", str(604 - runs["C2"]), str(runs["C2"]), "0",
                               f"{len(n['C2'])} of 451"]  # fmt: skip
    assert cover["C5"][:5] == ["401", str(401 - runs["C5"]), str(runs["C5"]), "0",
                               f"{len(n['C5'])} of 277"]  # fmt: skip
    assert (len(n["C2"]), runs["C2"]) == (143, 260)
    assert "Forecast handover, May 2024: 31" in cover["C2"][5]
    for k in ("C3", "C4", "C5"):
        assert "Ownership re-sync: 42; B4 status on mode change: 84" in cover[k][5]


def test_limits_name_the_five_points(stages: tuple[Path, Path]) -> None:
    page, _ = br.build(br.Campaign(stages), "d")
    text = page.split("## Limits")[1]
    assert "C2 was not measured for 143 of 451 configurations**" in text
    assert "(132 of 368 in stage 1, 11 of 83 in stage 2)" in text
    assert "The script read the missing count as 0." in text
    assert "C3 – C5 leave out the runs" in text
    assert "C9 does not test 13 of its 66 verdicts" in text
    assert "For Forecast handover, May 2024 that is every verdict." in text
    one = line(text, "- **C1, stage 1:** 24 of 40")
    assert "15 by utility and completed tasks, 1 by completed tasks alone" in one
    assert "- **C1, stage 2:** 6 of 6" in text
    assert "`retention` in `storm_replay.csv`." in text
    assert "- **DL-160**" in text


def test_a_missing_column_is_not_a_zero(stages: tuple[Path, Path], tmp_path: Path) -> None:
    """Without its columns a table measures nothing, and the page says which it lacks."""
    out = tmp_path / "one"
    shutil.copytree(stages[0], out)
    for name in ("heldout_runs.csv", "ablation_runs.csv"):
        rows = read_csv(out / name)
        for r in rows:
            del r["payload_steps_in_protected_modes"]
        write(out / name, rows)
    before = coverage_of(br.build(br.Campaign(stages[:1]), "d")[0])
    page, _ = br.build(br.Campaign([out]), "d")
    after = coverage_of(page)
    gone = len(read_csv(out / "heldout_runs.csv")) + len(read_csv(out / "ablation_runs.csv"))
    assert int(before["C2"][1]) - int(after["C2"][1]) == gone > 0
    assert "Held-out storms: 24" in after["C2"][5]
    assert {k: v for k, v in after.items() if k != "C2"} == {
        k: v for k, v in before.items() if k != "C2"}  # fmt: skip
    assert "`payload_steps_in_protected_modes` in `heldout_runs.csv`" in page


def test_nothing_measured_is_neither_held_nor_failed() -> None:
    x = {"n": 5, "measured": 0, "failing": 0, "fails": [], "waiting": 0}
    assert br.result(x) == "**Not measured** (0 of 5 runs)"
    assert br.result({**x, "n": 0, "waiting": 7}).endswith("; 7 wait for stage 2")
    assert br.result({**x, "measured": 3}) == (
        "**Held where measured** (3 of 5 runs); **2 not measured**")  # fmt: skip
    assert br.result({**x, "measured": 5}) == "**Held** (5 runs)"
    assert br.result({**x, "measured": 3, "failing": 1, "fails": ["a", "b"]}) == (
        "**Not held** (1 of 3 measured runs fail; 2 not measured)")  # fmt: skip
    study = {"verdicts": ["a", "b"], "tested": [], "fixed": ["a"], "waiting": ["b"]}
    text = br.c9_text({"handover": study}, 0)
    assert text.startswith("**Not measured** (0 of 2 verdicts)")
    assert "held" not in text.lower()


def test_verdicts_that_use_no_rerun_row(stages: tuple[Path, Path]) -> None:
    """By trial (``verdict_inputs``), and by the arms that each of these verdicts compares."""
    fixed = {s: vi.untouched(m, s) for s in (*m.RULED, "heldout")}
    hazard = {f"{p}/hazard_identical/jan29_2024" for p in (B3, B4)}
    assert fixed == {
        "handover": {f"{B3}/hypothesis", f"{B4}/hypothesis"},
        "multi_storm": hazard,
        "protection": set(),
        "protection_tuning": set(),
        "resync": {f"{x}/R5_quiet_unchanged/held" for x in ("test", "development")},
        "b4_status": {f"{v}/{x}/F4_quiet_unchanged/held" for v in ("b4_status", "b4_status_resync")
                      for x in ("test", "development")},
        "heldout": {"all/E1_handover_no_reliable_gain/held",
                    "all/E3_reconciliation_costs_science/held",
                    "all/E4_ablations_add_hazard_on_most_storms/held/no_hysteresis"},
    }  # fmt: skip
    keys = {s: m.out_of_date(s) for s in ("handover", "multi_storm", "resync", "b4_status",
                                          "heldout")}  # fmt: skip
    assert {k[:2] for k in keys["handover"]} == {("S11-H", "P-C")}  # the rule is on P-B
    assert "jan29_2024" not in {k[0] for k in keys["multi_storm"]}
    assert not [k for s in ("resync", "b4_status") for k in keys[s] if k[2] == "quiet"]
    # E1 and E3 compare these arms with the baseline, E4 each ablation
    assert not {"baseline", "handover", "no_reconciliation", "no_hysteresis"} & {
        k[2] for k in keys["heldout"]}  # fmt: skip


def test_unused_finds_a_verdict_far_from_its_limit() -> None:
    rows = [{"arm": a, "x": x, "y": 5} for a, x in (("new", 1), ("old", 1000), ("other", 3))]

    def judge(rs: list[dict[str, Any]]) -> dict[str, Any]:
        by = {r["arm"]: r for r in rs}
        return {"uses": by["new"]["x"] < by["old"]["x"], "does_not": by["other"]["x"] > 2}

    first = vi.unused(judge, rows, {"arm"}, lambda r: r["arm"] == "new")
    assert first["does_not"] is None
    assert first["uses"] is not None


@pytest.mark.parametrize(
    ("log", "text"),
    [(None, "cannot be placed, because this repository does not hold its commit"),
     ("| DL-159 | x |\n", "stage 1 (`aaaaaaa`) predates it"),
     ("| DL-159 | x |\n| DL-160 | x |\n", "stage 1 (`aaaaaaa`) already holds it")],
)  # fmt: skip
def test_the_page_says_whether_the_runs_hold_dl160(
    log: str | None, text: str, stages: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(br, "decisions_at", lambda commit: log)
    said = br.first_packet(br.Campaign(stages))
    assert text in said
    assert "Of the 451 configurations here 431 have a forecast service" in said
    assert "none has an outage at the first step (the earliest starts at 231 000 s)" in said


def test_one_folder_with_both_stages_gives_the_same_page(
    stages: tuple[Path, Path], tmp_path: Path
) -> None:
    """As committed: the stage 2 files are copied over those of stage 1."""
    both = tmp_path / "rerun_current"
    for out in stages:
        shutil.copytree(out, both, dirs_exist_ok=True)
    (page, notes), (want, want_notes) = (
        br.build(br.Campaign(x), "d") for x in ([both], stages))  # fmt: skip
    assert page.splitlines() == want.splitlines()
    assert notes == want_notes


def test_recomputed_intervals_are_the_scripts(stages: tuple[Path, Path]) -> None:
    """A changed interval on the page is the one in the script's summary file."""
    page, _ = br.build(br.Campaign(stages), "d")
    for row in read_csv(stages[1] / "ablation_summary.csv"):
        if (row["scope"], row["planner"], row["ablation"]) == (
            "pooled over storms",
            B4,
            "no_lookahead",
        ):
            want = br._iv([float(row[k]) for k in ("mean", "ci_lo", "ci_hi")], 6)
    assert want in line(page, "| Ablations | pooled over storms, B4, A1 no look-ahead |")


def test_stage_1_alone_says_what_waits(stages: tuple[Path, Path]) -> None:
    page, notes = br.build(br.Campaign(stages[:1]), "d")
    assert "**Stage 1 only:**" in page
    assert "Held-out storms (24 B3 + timeout rows)" in page
    # E1 - E5 (7 verdicts) need both planners. The script's file calls C9 held without them.
    assert c9_of(page)["Held-out storms"] == (7, 0, 3, 4)
    assert "**Held where measured** (42 of 66 verdicts" in line(page, "| C9 |")
    assert "11 wait for stage 2" in line(page, "| C9 |")
    says = json.loads((stages[0] / f"{br.VERDICTS}_stage1.json").read_text())["expectations"]
    assert says["C9_no_ruled_verdict_changes"]["held"] is True
    assert "the script's verdict file says `held: true` for 7 studies without them" in page
    assert "| B3 + timeout" not in page.split("### Changed intervals")[1].split("## Recorded")[0]
    assert "24 B3 + timeout runs are out of date too and not rerun yet" in notes["HELDOUT.md"]
    assert "368 configurations" in page


def test_failures_and_changed_verdicts_are_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def worse(unit: Any) -> dict[str, Any]:
        res = invented(unit)
        for e, r in res["rows"]:
            if e.study == "heldout" and e.job == ("20260117", B4, "no_forecast", 2):
                h = json.loads(r["unprotected_hazard_s"])
                r["unprotected_hazard_s"] = json.dumps({**h, "sc01": h["sc01"] + 10})
                r["utility"] -= 40
            if e.study == "protection_tuning" and e.job[0] == "pt:1200:600:none":
                r["utility"] += 400  # now the best eligible arm
            if (
                e.study == "resync"
                and e.role == "DL-158"
                and e.job[3] == "b4_resync"
                and e.job[0] != "test"
            ):
                r["n_duplicates"] += 2
        return res

    monkeypatch.setattr(m.cr, "FOLDER", "no_rerun")
    out = campaign(tmp_path, monkeypatch, 1, worse)
    page, notes = br.build(br.Campaign([out]), "d")
    assert "- **C4, fails (1):** 17 Jan 2026, B4, A2 no forecast, seed 2." in page
    c7 = line(page, "- **C7, fails (")
    assert "17 Jan 2026, B4, A2 no forecast, seed 2" in c7
    assert "`pt:1200:600:none`, seed 1" in c7
    assert "**Not held** (1 of " in line(page, "| C4 |")
    # new duplicates change which pairs fail R3, not that it fails: a detail, not a verdict
    changed, details = page.split("### Changed details of verdicts")
    assert "R3_no_duplicates" not in changed.split("### Changed verdicts")[1]
    r3 = line(details, "| Ownership re-sync | development / R3_no_duplicates / failures | 2: ")
    assert "`mar23_2024/baseline/seed1`" in r3
    # the test expects one changed verdict: the tuning choice
    assert "**Not held** (1 of 42 verdicts that use rerun rows changed)" in line(page, "| C9 |")
    assert "**pt:1200:600:none**" in line(page, "| Protection tuning | B4 / chosen | yes |")
    assert (
        "Changed verdicts: B4 / chosen: pt:600:600:none → pt:1200:600:none"
        in notes["PROTECTION_TUNING.md"]
    )
    # the tables of the two studies no longer agree on their shared runs
    assert "runs differ between the re-sync and B4 status tables" not in page  # duplicates only
    assert "need attention" not in page


def test_refuses_unfinished_preview_and_incomplete_output(
    stages: tuple[Path, Path], tmp_path: Path
) -> None:
    def broken(name: str, change: Any) -> Path:
        out = tmp_path / name
        shutil.copytree(stages[0], out)
        change(out)
        return out

    def meta(**new: Any) -> Any:
        def f(out: Path) -> None:
            p = out / br.META
            p.write_text(json.dumps({**json.loads(p.read_text()), **new}))

        return f

    def drop_run(out: Path) -> None:
        p = out / br.META
        d = json.loads(p.read_text())
        d["config_hashes"].popitem()
        p.write_text(json.dumps(d))

    def drop_row(out: Path) -> None:
        edit(
            out / "resync_runs.csv", lambda r: r["storm"] != "mar23_2024" or r["arm"] != "baseline"
        )

    cases = {
        "unfinished": (lambda o: (o / br.META).unlink(), "not a finished run"),
        "preview": (meta(preview=True), "is a preview"),
        "dirty": (meta(git_dirty=True), "clean commit"),
        "run": (drop_run, "1 runs missing"),
        "row": (drop_row, "resync_runs.csv: 2 rows missing"),
        "json": (
            lambda o: (o / "negative_results.json").unlink(),
            "negative_results.json is missing",
        ),
        "file": (meta(recorded_sha256={"heldout_runs.csv": "x"}), "not the recorded file"),
    }
    for name, (change, text) in cases.items():
        with pytest.raises(IncompleteRun, match=text):
            br.Campaign([broken(name, change)])
    with pytest.raises(IncompleteRun, match="need stage 1"):
        br.Campaign([stages[1]])


def test_edited_files_are_flagged(stages: tuple[Path, Path], tmp_path: Path) -> None:
    """The page rests on the csv files; a summary or verdict file that disagrees is reported."""
    out = tmp_path / "one"
    shutil.copytree(stages[0], out)

    def f(r: dict[str, str]) -> None:
        if r["scope"].startswith("pooled"):
            r["mean"] = "0.5"

    edit(out / "protection_summary.csv", f)
    p = out / f"{br.VERDICTS}_stage1.json"
    d = json.loads(p.read_text())
    d["expectations"]["C4_unprotected_hazard_does_not_rise"]["failures"] = ["x"]
    p.write_text(json.dumps(d))
    edit(
        out / f"{br.RUNS}_stage1.csv",
        lambda r: (
            r.update(old_utility="1")
            if r["role"] == "control" and r["study"] == "heldout"
            else None
        ),
    )
    page, _ = br.build(br.Campaign([out]), "d")
    assert "protection_summary.csv: the summary recomputed here differs" in page
    assert "C4: the script lists 1 failures, this page 0" in page
    assert "the old values are not those of the recorded file" in page
    assert "**Not held** (2 of " in line(page, "| C1 |")


def test_main_writes_page_and_notes(
    stages: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, notes = tmp_path / "RERUN_CURRENT.md", tmp_path / "notes"
    monkeypatch.setattr(
        sys, "argv", ["x", *map(str, stages), "--page", str(page), "--notes", str(notes)]
    )
    br.main()
    text = page.read_text(encoding="utf-8")
    assert "recorded TODO-DATE from" in text
    for x in text.splitlines():  # every table row has the columns of its header
        assert not x.startswith("|") or x.endswith("|")
    blocks = [b.splitlines() for b in text.split("\n\n") if b.startswith("|")]
    assert all(len({r.count("|") for r in b}) == 1 for b in blocks)
    assert len(list(notes.glob("*.md"))) == 13


def test_findings_replace_every_todo(stages: tuple[Path, Path], tmp_path: Path) -> None:
    page, _ = br.build(br.Campaign(list(stages)), "2026-12-24")
    text = "<!-- note -->\n\n## Findings\n\n1. One.\n\n## Limits\n\n- Two.\n"
    full = br.with_findings(page, text)
    assert br.TODO in page
    assert br.TODO not in full
    assert "\n## Findings\n\n1. One.\n\n## Limits\n\n- Two.\n- The reuse of" in full
    kept = [x for x in page.splitlines() if br.TODO not in x]
    assert all(x in full.splitlines() for x in kept)  # nothing else is lost
    with pytest.raises(SystemExit, match="Findings and Limits"):
        br.with_findings(page, "## Findings\n\n1. One.\n")


def test_an_interval_that_ends_at_zero_is_named() -> None:
    assert br._at_zero((-0.054721, -0.109442, -0.0), 6)
    assert not br._at_zero((0.002991, 0.000603, 0.005378), 6)
    assert not br._at_zero((0.0, 0.0, 0.0), 6)


def test_the_committed_page_holds_the_committed_findings() -> None:
    root = Path(__file__).resolve().parents[2]
    text = (root / "scripts" / "experiments" / "rerun_current_findings.md").read_text("utf-8")
    page = (root / "docs" / "results" / "RERUN_CURRENT.md").read_text("utf-8")
    assert "TODO" not in page
    assert "Checks that need attention" not in page
    for part in text.split("## ")[1:]:
        assert part.split("\n", 1)[1].strip() in page
