"""The wider zone on recent storms (DL-253): what is counted, the reader's check, and the marks."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import recent_zone as rz  # type: ignore[import-not-found,unused-ignore]


def test_what_was_left_out_beforehand() -> None:
    used = ["m01", "m03", "n18", "n19"]
    assert not rz.counted({"storm": "20240508", "satellite": "n15"}, used)
    assert not rz.counted({"storm": "20250530", "satellite": "n18"}, used)
    assert rz.counted({"storm": "20240508", "satellite": "n18"}, used)
    assert rz.counted({"storm": "20250530", "satellite": "m01"}, used)


def test_satellites_are_summed_by_storm() -> None:
    row = {"storm": "x", "limit_pfu": "10.0", "zone": "map", "danger_s": "16.0"}
    got = rz.merged([{**row, "satellite": "a"}, {**row, "satellite": "b", "allowed_s": ""}])
    assert got == [{"storm": "x", "limit_pfu": 10.0, "zone": "map", "danger_s": 32.0}]


def test_the_check_of_the_reader_can_fail() -> None:
    rows = [
        {
            "storm": "20130520",
            "limit_pfu": 10.0,
            "zone": z,
            "danger_s": 288560.0,
            "allowed_s": left,
        }
        for z, left in (("map", 16.0), ("wider", 0.0))
    ]
    assert rz.differences(rows) == []
    assert len(rz.differences([{**rows[0], "danger_s": 280000.0}])) == 1
    assert len(rz.differences([{**rows[1], "allowed_s": 320.0}])) == 1


def _rows(wider: float = 16.0, alarm: float = 1000.0) -> list[dict[str, Any]]:
    out = []
    for q in rz.wz.LIMITS:
        row = {"storm": "x", "satellite": "m01", "limit_pfu": q, "danger_s": 100_000.0,
               "danger_no_electrons_s": 100_000.0, "allowed_no_electrons_s": 0.0}  # fmt: skip
        out.append({**row, "zone": "map", "allowed_s": 4000.0})
        out.append({**row, "zone": "wider", "allowed_s": wider, "conventional_s": 1000.0,
                    "per_pass_map_s": 5000.0, "per_pass_always_s": 0.0,
                    "per_pass_alarm_s": alarm})  # fmt: skip
    return out


@pytest.mark.parametrize(
    ("rows", "marks"),
    [
        (_rows(), {"S": "met", "D": "met", "T": "met"}),
        (_rows(wider=300.0), {"S": "met", "D": "met", "T": "failed"}),
        (_rows(wider=500.0), {"S": "failed", "D": "met", "T": "failed"}),
        (_rows(alarm=1500.0), {"S": "met", "D": "failed", "T": "met"}),
    ],
)
def test_each_mark_can_fail(rows: list[dict[str, Any]], marks: dict[str, str]) -> None:
    assert rz.judge(rows, ["m01"])["marks"] == marks


def test_little_open_with_the_map_leaves_the_tenth_undecided() -> None:
    rows = copy.deepcopy(_rows())
    for r in rows:
        if r["zone"] == "map":
            r["allowed_s"] = 300.0
    assert rz.judge(rows, ["m01"])["marks"]["S"] == "undecided"


def test_the_recorded_table_decides_the_marks() -> None:
    rows = rz.rt._table("recent_zone.csv")
    assert {r["storm"] for r in rows} == set(rz.rs.storms())
    meta = json.loads((rz.rt.RESULTS / "recent_zone_meta.json").read_text())
    res = rz.judge(rows, meta["satellites"])
    assert res["marks"] == {"S": "met", "D": "met", "T": "met"} == meta["marks"]
    left = {q: (v["map"]["allowed_s"], v["wider"]["allowed_s"]) for q, v in res["S"].items()}
    assert left == {"10": (58704.0, 80.0), "20": (42672.0, 16.0), "40": (28848.0, 0.0)}
    assert (res["S"], res["D"]) == (meta["S"], meta["D"])


def test_what_the_map_misses_begins_with_may_2024_and_looks_like_electrons() -> None:
    rows = rz.rt._table("recent_zone_shells.csv")
    assert min(r["storm"] for r in rows) == "20240508"
    assert all(r["electrons_s"] == r["open_map_s"] for r in rows)
    assert sum(float(r["open_map_s"]) for r in rows) == 58704.0
    low = [r for r in rows if float(r["shell_from"]) < 2.2]
    assert [r["open_map_s"] for r in low] == ["16.0"]
