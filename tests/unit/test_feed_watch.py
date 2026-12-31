"""A missing radiation feed as an alarm (DL-264): the storms are kept apart and the marks decide."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import feed_watch as fw  # type: ignore[import-not-found,unused-ignore]

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"


def building() -> list[dict[str, Any]]:
    with (RESULTS / "feed_watch_build.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def test_the_test_storms_were_not_used_to_choose() -> None:
    test = fw.test_storms()
    assert len(test) == len(set(test)) == 35
    assert not set(test) & set(fw.BUILD)
    assert {r["storm"] for r in building()} == set(fw.BUILD)


def test_forty_minutes_near_the_zone_is_what_the_building_storms_say() -> None:
    t = fw.table(building())
    for arm in fw.ARMS:
        added = {w: t[f"storm|0|{arm}|zone|{w}"]["added_danger_s"] for w in (20, 40, 70, 120)}
        assert added[20] < added[40] < 0.5 * added[70] < added[120]
        for h in (-12, -2, -1):
            assert t[f"storm|{h}|{arm}|zone|40"]["most_added_danger_s"] <= 0
    # as safe as everywhere off, for less science
    for h in (-12, -2, -1, 0):
        off, zone = (t[f"storm|{h}|baseline|{how}|40"] for how in ("all", "zone"))
        assert off["added_danger_s"] == zone["added_danger_s"]
        assert zone["lost"] < off["lost"]


def test_the_marks_can_fail() -> None:
    rows = [r for r in building() if r["how"] in ("", "zone") and r["wait_min"] in ("", "40")]
    assert fw.judge(rows)["marks"] == {"D": True, "N": True, "C": True, "G": True}

    def worse(change: Any) -> dict[str, bool]:
        marks: dict[str, bool] = fw.judge([change(dict(r)) for r in rows])["marks"]
        return marks

    def danger(r: dict[str, Any]) -> dict[str, Any]:
        if r["outage"] == "storm" and r["how"] and float(r["at"]) == -1:
            r["danger_powered_s"] = int(r["danger_powered_s"]) + 8000
        return r

    def science(r: dict[str, Any]) -> dict[str, Any]:
        if r["how"] and r["arm"] == "together":
            r["possible"] = int(r["possible"]) - 100
        return r

    assert worse(danger) == {"D": False, "N": True, "C": True, "G": True}
    assert worse(science) == {"D": True, "N": False, "C": False, "G": False}


def test_the_test_needs_one_of_the_two_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["feed_watch.py", "--out", "x"])
    with pytest.raises(SystemExit):
        fw.main()


def measured() -> list[dict[str, Any]]:
    with (RESULTS / "feed_watch_test.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def test_the_marks_of_the_test_follow_from_the_table() -> None:
    meta = json.loads((RESULTS / "feed_watch_test_meta.json").read_text())
    got = fw.judge(measured())
    assert got["marks"] == meta["marks"] == {"D": True, "N": True, "C": True, "G": True}
    assert got["danger_left"] == meta["danger_left"]
    assert got["together_minus_baseline"] == meta["together_minus_baseline"]
    assert {r["storm"] for r in measured()} == set(fw.test_storms())
    assert meta["git_dirty"] is False


def test_a_recount_without_the_studys_code_agrees() -> None:
    import feed_watch_recount as again  # type: ignore[import-not-found,unused-ignore]

    assert again.main() == {"D": True, "N": True, "C": True, "G": True}


def test_only_storms_already_under_way_keep_danger_if_the_feed_fails_early() -> None:
    rows = measured()
    own = {(r["storm"], r["arm"]): int(r["danger_powered_s"]) for r in rows
           if r["outage"] == "none" and not r["how"]}  # fmt: skip
    left = {r["storm"] for r in rows if r["outage"] == "storm" and r["how"]
            and float(r["at"]) in (-12, -2, -1)
            and int(r["danger_powered_s"]) > own[r["storm"], r["arm"]]}  # fmt: skip
    assert left == {"20010929", "20031031"}
    assert {float(r["onset_h"]) for r in rows if r["storm"] in left} == {0.0}
