"""The outcome of DL-248 (DL-249), decided again from the recorded tables."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import low_height_check as lh  # type: ignore[import-not-found,unused-ignore]

RESULTS = lh.ROOT / "docs" / "results"
PAGE = (RESULTS / "LOW_HEIGHT_CHECK.md").read_text()
Row = dict[str, str]


def rows(name: str) -> list[Row]:
    with (RESULTS / f"low_height_{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def result(name: str) -> dict[str, Any]:
    got: dict[str, Any] = json.loads((RESULTS / f"low_height_{name}_meta.json").read_text())
    assert got["git_dirty"] is False
    return got["result"]  # type: ignore[no-any-return]


TABLE = rows("check")


def sums(time: str, part: str, reading: str, limit: float, zone: str) -> dict[str, Any]:
    """Hours of danger, seconds open, both shares, edge seen and doubtful share, as published."""
    key = (time, part, reading, limit, zone)
    own = [r for r in TABLE if (r["time"], r["part"], r["reading"], float(r["limit_pfu"]),
                                r["zone"]) == key]  # fmt: skip
    danger = {r["group"]: float(r["danger_s"]) for r in own}
    left = {r["group"]: float(r["open_s"]) for r in own}
    d, o = sum(danger.values()), sum(left.values())
    doubt = sum(float(r["doubtful_open_s"]) for r in own)
    edge = sum(float(r["edge_seen_s"]) for r in own) / sum(float(r["edge_time_s"]) for r in own)
    worst = max(left[g] / danger[g] for g in danger if danger[g] >= 3600)
    return {"h": d / 3600, "open": o, "share": o / d, "worst": worst, "edge": edge,
            "with_doubt": (o + doubt) / d}  # fmt: skip


def said(x: dict[str, Any], share: float, storm: float) -> str:
    enough = x["h"] >= 20 and x["edge"] >= 0.5
    if x["share"] > share or x["worst"] > storm:
        return "failed" if enough else "not decidable"
    return "met" if enough and x["with_doubt"] <= share else "not decidable"


def test_near_the_belt_both_marks_are_met() -> None:
    for r in ("N", "S"):
        for q in (10.0, 20.0, 40.0):
            zone, alone = (sums("marks", "B", r, q, z) for z in ("zone", "map"))
            assert said(zone, 0.01, 0.05) == "met"
            assert alone["open"] >= 600
            assert zone["open"] <= alone["open"] / 10
            assert said(alone, 0.01, 0.05) == "failed"  # the map alone would not do


def test_elsewhere_the_mark_is_met_and_the_strict_one_fails() -> None:
    strict = {}
    for r in ("S", "G"):
        for q in (10.0, 20.0, 50.0, 100.0, 200.0):
            x = sums("marks", "A", r, q, "none")
            assert said(x, 0.01, 0.05) == "met"
            strict[f"{r} {q:g}"] = said(x, 0.0005, 0.01)
    assert [k for k, v in strict.items() if v != "met"] == ["G 10", "G 200"]
    assert strict["G 10"] == strict["G 200"] == "failed"


def test_the_script_judges_the_same() -> None:
    again = lh.judge([dict(r) for r in TABLE], result("validation"))
    assert json.loads(json.dumps(again)) == result("check")
    assert again["marks"] == {"B1": "met", "B2": "met", "A": "met", "A strict": "failed"}


def of_events(name: str) -> list[Row]:
    return [r for r in rows(name) if r["group"].startswith("event")]


def test_the_second_validation_let_the_marks_stand() -> None:
    v = of_events("validation")
    level = np.array([float(r["goes_pfu"]) for r in v])
    for lo, hi, n in ((10, 100, 765), (100, 1000, 34), (1000, 1e99, 0)):
        m = (level >= lo) & (level < hi)
        assert m.sum() == n
        for k in ("S", "G") if n else ():
            x = np.array([float(r[f"{k}_ratio"]) for r in v])[m]
            assert 0.67 <= np.median(x) <= 1.5
            assert ((x >= 0.5) & (x <= 2)).mean() >= 0.8
    assert result("validation")["levels_left_out"] == [[1000.0, 1e99]]


def test_the_first_validation_failed() -> None:
    v = rows("validation_first")
    s = np.array([float(r["S_ratio"]) for r in v])
    level = np.array([float(r["goes_pfu"]) for r in v])
    assert len(v) == 2081
    for lo, hi in ((10, 100), (100, 1000), (1000, 1e99)):
        assert np.median(s[(level >= lo) & (level < hi)]) > 1.5
    n = np.array([float(r["N_ratio"]) for r in v])
    assert round(1.85 / float(np.median(n)), 2) == lh.SCALE  # where the second factor comes from


def test_the_open_samples_add_up() -> None:
    left: Counter[tuple[str, str]] = Counter()
    for r in rows("open"):
        if r["open"] == "True" and r["in_marks"] == "True":
            left[r["part"], r["reading"]] += 6
    raw: Counter[tuple[str, str]] = Counter()
    for r in TABLE:
        if r["time"] == "marks" and float(r["limit_pfu"]) == 10 and r["zone"] != "map":
            raw[r["part"], r["reading"]] += round(float(r["raw_open_s"]))
    for key in (("B", "N"), ("B", "S"), ("A", "S"), ("A", "G")):
        assert left[key] == raw[key]


def test_the_page_gives_the_numbers() -> None:
    for part, zone in (("B", "zone"), ("A", "none")):
        for q in lh.LIMITS[part]:
            line = next(x for x in PAGE.splitlines() if x.startswith(f"| **{part}** | {q:g} pfu |"))
            for r in lh.READINGS[part]:
                x = sums("marks", part, r, q, zone)
                assert f"{x['h']:.0f} h | {x['open']:.0f} s, {100 * x['share']:.3f} % | " in line
                assert f"| {100 * x['worst']:.2f} %" in line
