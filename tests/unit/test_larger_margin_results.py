"""The outcome of DL-244 (DL-245), decided again from the recorded tables."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import larger_margin as lm  # type: ignore[import-not-found,unused-ignore]
import larger_margin_after as after  # type: ignore[import-not-found,unused-ignore]
import larger_margin_recount as recount  # type: ignore[import-not-found,unused-ignore]

RESULTS = lm.rt.RESULTS
MARKS = {"F m10": True, "N m10": True, "F m12": True, "N m12": False, "F m15": True, "N m15": False}


def rows(name: str) -> list[dict[str, str]]:
    with (RESULTS / f"{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def meta(name: str) -> dict[str, Any]:
    got: dict[str, Any] = json.loads((RESULTS / f"{name}_meta.json").read_text())
    assert got["git_dirty"] is False
    return got


@pytest.fixture(scope="module")
def table() -> list[dict[str, str]]:
    return rows("larger_margin")


def test_the_marks_follow_from_the_table(table: list[dict[str, str]]) -> None:
    said = meta("larger_margin")
    assert json.loads(json.dumps(lm.summarize(table))) == {
        k: said[k] for k in ("by_divisor", "marks", "longest_useful_warmup_min")
    }
    assert {k: v["met"] for k, v in said["marks"].items()} == MARKS


def test_the_second_count_agrees(table: list[dict[str, str]]) -> None:
    res = meta("larger_margin")["by_divisor"]
    for g in recount.marks(table):
        d = {"F": "5", "N": "1"}[str(g["mark"])]
        x = res[d][str(g["restart_min"])][str(g["setting"])][str(g["measure"])]
        assert g["met"] == x["useful"]
        for mine, theirs in (("gain", "mean"), ("ci_lo", "ci_lo"), ("ci_hi", "ci_hi")):
            assert g[mine] == pytest.approx(x["gain"][theirs], abs=1e-4)


def test_today_and_the_baseline_are_the_recorded_ones(table: list[dict[str, str]]) -> None:
    typed = [{**r, "divisor": int(r["divisor"]), "warmup_s": int(r["warmup_s"])} for r in table]
    assert len(typed) == 49 * 2 * 6 * 8 + 49 * 2 * 6
    assert lm.problems(typed) == []


def test_a_larger_margin_never_keeps_more(table: list[dict[str, str]]) -> None:
    at = {(r["storm"], r["divisor"], r["warmup_s"], r["arm"]): r for r in table}
    for (s, d, w, a), r in at.items():
        if a == "today":
            chain = [r, *(at[s, d, w, x] for x in ("m10", "m12", "m15", "m24"))]
            for m in ("targets", "monitor"):
                kept = [int(x[m]) for x in chain]
                assert kept == sorted(kept, reverse=True)


def test_the_simulations(table: list[dict[str, str]]) -> None:
    sims, said = rows("larger_margin_full"), meta("larger_margin_full")
    assert {k: said[k] for k in ("largest_shortfall", "equal", "n", "problems", "C")} == (
        lm.judge_full(sims, table)
    )
    got = recount.full(sims, table)
    assert got["wrong"] == 0
    assert got["largest_shortfall"] == pytest.approx(said["largest_shortfall"], abs=1e-4)


def test_the_closer_look(table: list[dict[str, str]]) -> None:
    said = meta("larger_margin_after")
    storms = after.by_storm(table)
    again = json.loads(json.dumps(after.compare(storms)))
    assert {k: v for k, v in said.items() if k.startswith("limits")} == again
    assert [{k: str(v) for k, v in r.items()} for r in storms] == rows("larger_margin_storms")


def test_the_guard_of_the_keep_out_table_is_one_sample_longer() -> None:
    got = {(r["depth_mm"], r["charge"], r["guard_as_in"]): r for r in rows("larger_margin_step")}
    old = {(r["depth_mm"], r["charge"]): r for r in rows("ion_access_derived") if r["ion"] == "Fe"}
    for (depth, q, name), r in got.items():
        if name == "DL-243":  # repeats the published values
            for k in ("just_through", "spectrum_3", "spectrum_5"):
                assert float(r[f"open_share_{k}"]) == float(old[depth, q][f"open_share_{k}"])
    now = got["10.0", "13.7", "simulator"]
    assert (now["margin_for_none"], now["margin_for_1_percent_5"]) == ("11.0", "13.0")
    assert float(got["10.0", "20.7", "simulator"]["open_share_just_through"]) == 0.0301
