"""The study of switch-ons (DL-222): stretches, the choice under a budget, and the checks."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import switch_budget as sb  # type: ignore[import-not-found,unused-ignore]

# one spacecraft, a day of 100 steps: on from the start, then four more stretches in two days
STRETCHES = [(0, 0, 10), (0, 20, 30), (0, 40, 50), (0, 120, 130), (0, 140, 150)]
PRIO = [1, 5, 3, 2, 4]


def test_stretches_by_spacecraft() -> None:
    on = np.array([[1, 0], [1, 1], [0, 1], [1, 1]], dtype=bool)
    assert sb.runs(on) == [(0, 0, 2), (0, 3, 4), (1, 1, 4)]


def test_a_task_needs_its_whole_slot_inside_a_stretch() -> None:
    slots = [[(0, 2, 8), (1, 22, 28), (2, 28, 34), (1, 40, 46)]]
    assert sb.holders(STRETCHES, slots) == {0: [0], 1: [1, 2]}


@pytest.mark.parametrize(("budget", "science", "used"), [(1, 1 + 5 + 4, 2), (2, 15, 4)])
def test_the_budget_takes_the_most_valuable_stretches(budget: int, science: int, used: int) -> None:
    where = {i: [i] for i in range(5)}
    assert sb.choose(STRETCHES, where, PRIO, budget, 100) == (science, used)


def test_all_science_with_the_fewest_switch_ons() -> None:
    where = {0: [0, 1], 1: [1, 2], 2: [2, 3], 3: [2], 4: [0, 4]}  # the first stretch is free
    assert sb.choose(STRETCHES, where, PRIO, None, 100) == (15, 1)
    assert sb.choose(STRETCHES, {}, PRIO, None, 100) == (0, 0)


def test_the_check_reports_a_difference() -> None:
    known = next(r for r in sb.rt._table("restart_times.csv")
                 if r["divisor"] == "5" and r["warmup_s"] == "900")  # fmt: skip
    row = {**known, "budget_per_day": ""}
    assert sb.problems([row]) == []
    assert len(sb.problems([{**row, "best": int(known["best"]) + 1}])) == 1
    assert sb.problems([{**row, "best": 0, "budget_per_day": 4}]) == []


def test_the_mark_on_needed_switch_ons() -> None:
    rows = [{"with_observation": n, "switch_ons": 100} for n in (10, 40)]
    assert sb.summarize_full(rows) == {"share_with_observation": 0.25, "N": True}
    assert not sb.summarize_full([{"with_observation": 26, "switch_ons": 100}])["N"]


def test_the_recorded_storms_meet_the_mark() -> None:
    rows = sb.rt._table("switch_budget.csv")
    assert len(rows) == 49 * 2 * 6
    assert sb.problems(rows) == []
    res = sb.summarize(rows)
    assert res["B"]
    share = {w: [res[w]["by_budget"][b]["share_of_gain"] for b in ("1", "2", "4", "8")]
             for w in ("0", "15")}  # fmt: skip
    assert share == {"0": [0.604, 0.909, 1.0, 1.0], "15": [0.647, 0.995, 1.0, 1.0]}
    now = res["0"]["by_budget"]["none"]["switch_ons_per_spacecraft"]
    fewest = res["0"]["fewest_for_best_per_spacecraft"]
    assert (now, res["0"]["baseline_switch_ons_per_spacecraft"], fewest) == (99.2, 1.5, 6.7)
    assert res["0"]["worst_year_switch_ons"] == (952.2, "2001")


def test_four_switch_ons_a_day_lose_nothing_on_any_storm() -> None:
    at = {(r["storm"], r["warmup_s"], r["arm"], r["budget_per_day"]): int(r["best"])
          for r in sb.rt._table("switch_budget.csv")}  # fmt: skip
    for (storm, w, arm, budget), best in at.items():
        if arm == "per_pass" and budget:
            assert best >= at[storm, w, "baseline", ""]
            if int(budget) >= 4:
                assert best == at[storm, w, "per_pass", ""]


def test_the_recorded_simulations_meet_the_mark() -> None:
    rows = sb.rt._table("switch_budget_full.csv")
    assert sb.full_problems(rows) == []
    assert sum(int(r["with_observation"]) for r in rows) == 215
    assert sum(int(r["switch_ons"]) for r in rows) == 2319
    assert sb.summarize_full(rows) == {"share_with_observation": 0.0927, "N": True}
