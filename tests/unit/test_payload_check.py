"""The payload check on board (DL-270)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import online_switching as on  # type: ignore[import-not-found,unused-ignore]
import payload_check as pc  # type: ignore[import-not-found,unused-ignore]
import payload_check_recount as again  # type: ignore[import-not-found,unused-ignore]

STEP_S, WARMUP, STEPS = 10, 90, 20_000
RULE = on.Rule(due=True, shared=True, best=True, owed=True, early_s=20)


def gate(works: np.ndarray, check: pc.Check, u: float = 0.5, missed: float = 0.0,
         false: float = 0.0) -> pc.Checked:  # fmt: skip
    return pc.Checked(works, check, WARMUP, STEP_S, np.full(works.shape, u), missed, false)


def held(g: pc.Checked, since: int | None, upto: int, start: int = 0) -> list[int]:
    """Steps on which a payload that is on from ``since`` is switched off or kept off."""
    out: list[int] = []
    for k in range(start, upto):
        if g.holds(0, k, None if out else since):
            out.append(k)
    return out


def test_a_dead_payload_is_found_when_its_restart_is_over() -> None:
    dead = np.zeros((STEPS, 1), dtype=bool)
    off = held(gate(dead, pc.Check(None, 1, 6)), 100, 5000, 100)
    assert off == list(range(190, 190 + 6 * 360))
    assert held(gate(dead, pc.Check(None, 2, 6)), 100, 300, 100)[0] == 196  # a minute later
    assert held(gate(dead, pc.Check(None, 1, None)), 100, STEPS, 100)[-1] == STEPS - 1


def test_a_payload_that_dies_while_on_is_found_only_by_the_repeated_check() -> None:
    works = np.ones((STEPS, 1), dtype=bool)
    works[1000:] = False
    assert held(gate(works, pc.Check(None, 1, 6)), 100, STEPS, 100) == []
    first = held(gate(works, pc.Check(5, 1, 6)), 100, STEPS, 100)[0]
    assert 1000 <= first < 1000 + 30


def test_it_is_trusted_again_only_after_a_passed_check() -> None:
    works = np.zeros((STEPS, 1), dtype=bool)
    works[500:] = True
    g = gate(works, pc.Check(None, 1, 1))
    assert g.trusted(0)
    assert held(g, 100, 560, 100) == list(range(190, 550))
    assert not g.trusted(0)
    for k in range(560, 650):
        assert not g.holds(0, k, 560)
        assert not g.trusted(0)
    assert not g.holds(0, 650, 560)
    assert g.trusted(0)


def test_it_errs_as_told() -> None:
    sound, dead = np.ones((STEPS, 1), dtype=bool), np.zeros((STEPS, 1), dtype=bool)
    once = pc.Check(None, 1, 6)
    assert held(gate(sound, once, u=0.005, false=0.01), 0, 200)[0] == WARMUP
    assert held(gate(sound, once, u=0.02, false=0.01), 0, 200) == []
    assert held(gate(dead, once, u=0.05, missed=0.1), 0, 200) == []
    assert held(gate(dead, once, u=0.15, missed=0.1), 0, 200)[0] == WARMUP


def sky() -> on.View:
    """Four spacecraft over the same targets, one after the other, no alarm."""
    slots = [[(i, a + 2 * j, a + 2 * j + 6) for i, a in enumerate(range(300, STEPS - 100, 700))]
             for j in range(4)]  # fmt: skip
    free = np.ones((STEPS, 4), dtype=bool)
    free[:200] = False  # all start with the payload off
    free[np.arange(STEPS) % 700 < 60] = False  # a crossing of the belt before each target
    return on.View(free, free, np.zeros_like(free), np.full(STEPS, 90.0), np.zeros((STEPS, 4)),
                   slots, [1] * len(slots[0]), 8640, STEP_S, 3)  # fmt: skip


def test_without_a_gate_or_with_a_perfect_one_and_no_fault_nothing_changes() -> None:
    v = sky()
    plain = on.fly(v, RULE, 4, WARMUP)
    g = gate(np.ones((STEPS, 4), dtype=bool), pc.Check(5, 1, 6))
    for a, b in zip(plain, on.fly(v, RULE, 4, WARMUP, None, g), strict=True):
        assert np.array_equal(a, b)
    assert g.found == []


def test_the_others_take_over_once_the_check_has_spoken() -> None:
    v = sky()
    ok = np.ones((STEPS, 4), dtype=bool)
    made_by = [j for j in range(4) if on.fly(v, RULE, 4, WARMUP)[1][:, j].any()]
    dead = made_by[0]
    ok[:, dead] = False

    def kept(g: on.Gate | None) -> int:
        return int(on.science(on.fly(v, RULE, 4, WARMUP, None, g)[1] & ok, v))

    unnoticed, check = kept(None), kept(gate(ok, pc.Check(None, 1, None)))
    assert unnoticed < check <= kept(pc.Known(ok))


@pytest.mark.parametrize("name", list(pc.DEATHS))
def test_the_faults_hit_whom_and_when_they_say(name: str) -> None:
    v = sky()
    s = pc.Scene("x", pc.al.Case(v, {}, {}), np.zeros(0), np.zeros((STEPS, 4), dtype=bool),
                 5000, 1, np.zeros((STEPS, 4)))  # fmt: skip
    d, ok = pc.DEATHS[name], pc.working(s, pc.DEATHS[name])
    hit = {int(j) for j in np.flatnonzero(~ok.all(axis=0))}
    assert hit == (set() if d is None else set(d.spacecraft))
    if d is not None:
        first = int(np.argmin(ok[:, d.spacecraft[0]]))
        assert first == (0 if d.start_h is None else 5000 + round(d.start_h * 360))


def rows(**changed: dict[str, int]) -> list[dict[str, object]]:
    """Three storms in which everything is met. ``changed``: by case, other values on storm a."""
    usual = {"baseline": 400, "together": 420, "known": 500, pc.CHOSEN: 498}
    out: list[dict[str, object]] = []
    for storm in "abc":
        for death in pc.DEATHS:
            for case, kept in usual.items():
                for q in pc.MARKED if case == pc.CHOSEN else ("",):
                    more = {"kept": 499 if death == "none" and case != "baseline" else kept}
                    if storm == "a":
                        more |= changed.get(case, {})
                    out.append({"storm": storm, "death": death, "case": case, "quality": q,
                                "quiet": 1000, "switch_ons": 4, "danger_powered_s": 0,
                                **more})  # fmt: skip
    for r in out:
        r["kept"] = int(str(r["kept"])) + "abc".index(str(r["storm"]))  # no spread, no interval
    return out


def test_each_mark_can_fail() -> None:
    def failed(**changed: dict[str, int]) -> set[str]:
        got = pc.judge(rows(**changed))
        return {m for m in "GKND" if not got[m]}

    assert failed() == set()
    assert failed(baseline={"kept": 520}) == {"G"}
    assert failed(known={"kept": 540}) == {"K"}
    assert failed(**{pc.CHOSEN: {"kept": 470}}) == {"K", "N"}
    assert failed(**{pc.CHOSEN: {"danger_powered_s": 70}}) == {"D"}
    often = {"danger_powered_s": 240}  # below the conventional shutdown, but 80 s on the mean
    assert failed(baseline=often, **{pc.CHOSEN: often}) == {"D"}
    less = {"danger_powered_s": 150}
    assert failed(baseline=less, **{pc.CHOSEN: less}) == set()


def test_the_mark_of_the_simulations_can_fail() -> None:
    base = {"quiet": 1000, "observed_off_s": 0}
    runs = [{**base, "storm": s, "death": d, "case": c, "kept": k, "utility": k - 5}
            for s, d, c in pc.FULL
            for k in [{"baseline": 400, "together": 420}.get(c, 500)]]  # fmt: skip
    assert pc.judge_full(runs)
    i = next(i for i, r in enumerate(runs) if r["case"] == pc.CHOSEN)
    for change in ({"observed_off_s": 10}, {"utility": 470}, {"utility": 501},
                   {"utility": 410, "kept": 412}):  # fmt: skip
        assert not pc.judge_full([*runs[:i], {**runs[i], **change}, *runs[i + 1 :]])


def test_the_test_storms_were_not_built_on() -> None:
    assert not set(pc.fw.BUILD) & set(pc.fw.test_storms())
    assert {s for s, _, _ in pc.FULL} <= set(pc.fw.test_storms())
    assert pc.CHOSEN in pc.CANDIDATES


def test_the_marks_follow_from_the_recorded_tables() -> None:
    results = Path(__file__).resolve().parents[2] / "docs" / "results"

    def read(part: str) -> tuple[list[dict[str, str]], dict[str, object]]:
        with (results / f"payload_check_{part}.csv").open(newline="") as f:
            meta = json.loads((results / f"payload_check_{part}_meta.json").read_text())
            assert meta["git_dirty"] is False
            return list(csv.DictReader(f)), meta

    test, meta = read("test")
    got = pc.judge(test)
    assert got == meta["marks"]
    assert {m: got[m] for m in "GKND"} == {"G": False, "K": True, "N": True, "D": True}
    counted = again.main()
    for q in pc.MARKED:
        assert counted[q] == {m: got["by_quality"][q][m] for m in "GKND"}
    assert {r["storm"] for r in test} == set(pc.fw.test_storms())
    assert pc.differences(test) == []

    full, meta = read("full")
    assert [(r["storm"], r["death"], r["case"]) for r in full] == pc.FULL
    assert meta["marks"] == {"C": pc.judge_full(full)} == {"C": True}

    build, meta = read("build")
    assert {r["storm"] for r in build} == set(pc.fw.BUILD)
    t = pc.table(build)

    def mean(check: str) -> float:
        return float(sum(t[f"{d}|{check}|{q}"]["kept"] for d in pc.DEATHS for q in pc.MARKED))

    assert mean(pc.CHOSEN) >= max(mean(c) for c in pc.CANDIDATES) - 1e-9
