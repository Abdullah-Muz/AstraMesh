"""Checks of the design of DL-248 that need no satellite data."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import low_height_check as lh  # type: ignore[import-not-found,unused-ignore]


def test_a_power_law_is_carried_down_exactly() -> None:
    e = np.array([lh.AT_LOW, lh.AT_NEXT])
    for g in (0.0, 1.0, 2.5, 4.0):
        low, following = 7.0 * e**-g
        want = 7.0 * ((19 ** (1 - g) - 10 ** (1 - g)) / (1 - g) if g != 1 else np.log(1.9))
        got = low * lh.carried_down(np.array([low]), np.array([following]))[0]
        assert got == pytest.approx(want, rel=1e-4)


def test_the_exponent_is_held() -> None:
    nothing_above = lh.carried_down(np.array([1.0]), np.array([0.0]))
    steep = lh.carried_down(np.array([1.0]), np.array([1e-9]))
    rising = lh.carried_down(np.array([1.0]), np.array([5.0]))
    assert nothing_above[0] == steep[0]
    assert rising[0] == pytest.approx(9.0)


def test_readings_are_on_the_scale_of_goes_and_keep_gaps() -> None:
    j = np.ones((9, 15))
    j[4, 14] = np.nan
    r = lh.readings(j)
    assert r["N"][0] == pytest.approx(lh.SCALE * 481.0)
    assert r["N2"][0] == 2 * r["N"][0]
    assert r["S"][0] == pytest.approx(lh.SCALE * 490.0)
    assert np.isnan(r["N"][4])
    assert np.isnan(r["S"][4])
    assert np.isfinite(r["S"][3])


def test_the_four_files_are_read_together() -> None:
    def text(n: int, x: float) -> str:
        names = " ".join(f"Int_{k} Sig_{k}" for k in range(n))
        return f"Time Flag {names}\n8 0 {f'{x} 0.1 ' * n}\n14 1 {'-9.9999e+00 -9.9999e+00 ' * n}\n"

    s, flag, j = lh.bands([text(4, 1.0), text(4, 2.0), text(3, 3.0), text(4, 4.0)])
    assert s.tolist() == [8, 14]
    assert flag.tolist() == [0, 1]
    assert j[0].tolist() == [1.0] * 4 + [2.0] * 4 + [3.0] * 3 + [4.0] * 4
    assert np.isnan(j[1]).all()


def test_gaps_are_filled_by_the_share_seen_in_the_same_cell() -> None:
    cell = np.array([0, 0, 0, 0, 1, 1, 2])
    use = np.array([True] * 7)
    seen = np.array([True, True, False, False, True, False, False])
    hot = np.array([True, False, True, True, False, True, True])
    danger, time, unseen = lh.weighed(cell, use, seen, hot)
    assert danger == 0.5 * 4 * lh.STEP_S  # half of four samples; cell 1 none, cell 2 not known
    assert time == 7 * lh.STEP_S
    assert unseen == lh.STEP_S


def test_a_gap_within_the_guard_takes_a_sample_out() -> None:
    t = np.arange(200) * 6.0
    t[100:] += 60.0
    ok = lh.whole(t)
    assert ok[lh.GUARD]
    assert not ok[lh.GUARD - 1]
    assert ok[100 - lh.GUARD - 1]
    assert not ok[100 - lh.GUARD : 100 + lh.GUARD].any()
    assert ok[100 + lh.GUARD]


def test_the_field_at_the_height_of_each_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lh, "HEIGHTS", np.array([500.0, 550.0]))
    monkeypatch.setattr(lh.rb, "GRID_DEG", 2.0)
    zone = lh.Zone(1.0e9)
    lat, lon = np.array([-30.0, -20.0, -5.0, -45.0]), np.array([-50.0, -40.0, -70.0, 10.0])
    a, b = np.radians(lat), np.radians(lon)
    pos = np.column_stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)]) * 6897.0
    x = zone.at({"lat": lat, "lon": lon, "r_km": np.full(4, 6897.0)})
    b_nt, ell = zone.field.b_and_l(pos)
    assert x["b"] == pytest.approx(b_nt, rel=3e-3)
    assert x["ell"] == pytest.approx(ell, rel=1e-2)
    assert x["box"].all()


def rows(part: str, danger_h: float, open_s: float, **more: float) -> list[dict[str, Any]]:
    arms = (
        {"map": more.get("with_map", 1000.0), "zone": open_s} if part == "B" else {"none": open_s}
    )
    seen = more.get("seen", 80.0)
    return [
        {"time": "marks", "part": part, "group": "quiet 2001", "reading": r, "limit_pfu": lim,
         "zone": arm,
         "danger_s": danger_h * 3600, "open_s": left, "open_unseen_s": 0.0,
         "doubtful_open_s": more.get("doubt", 0.0), "edge_time_s": 100.0, "edge_seen_s": seen}
        for r in (*lh.READINGS[part], *((lh.TWICE,) if part == "B" else ()))
        for lim in lh.LIMITS[part] for arm, left in arms.items()
    ]  # fmt: skip


GOOD: dict[str, Any] = {"storms": {}, "levels_left_out": [], "V3": {"met": True},
                        "V2": {"N": {"met": True}}}  # fmt: skip


def marks(b: list[dict[str, Any]], a: list[dict[str, Any]], **before: Any) -> dict[str, str]:
    got: dict[str, str] = lh.judge(b + a, GOOD | before)["marks"]
    return got


def test_the_marks() -> None:
    fine = rows("A", 100, 10)
    assert marks(rows("B", 100, 90), fine) == {
        "B1": "met", "B2": "met", "A": "met", "A strict": "met"}  # fmt: skip
    assert marks(rows("B", 100, 4000), fine)["B1"] == "failed"
    left_out = [r | {"time": "all"} for r in rows("B", 100, 4000)]
    assert marks(rows("B", 100, 90) + left_out, fine)["B1"] == "met"
    assert marks(rows("B", 10, 0), fine)["B1"] == "not decidable"  # too little danger
    assert marks(rows("B", 100, 0, seen=40.0), fine)["B1"] == "not decidable"  # edge not seen
    assert marks(rows("B", 100, 0, doubt=4000.0), fine)["B1"] == "not decidable"
    assert marks(rows("B", 100, 150), fine)["B2"] == "failed"
    assert marks(rows("B", 100, 0, with_map=500.0), fine)["B2"] == "not decidable"
    assert marks(rows("B", 100, 0), rows("A", 100, 200))["A strict"] == "failed"


def test_what_a_failed_validation_costs() -> None:
    b, a = rows("B", 100, 0), rows("A", 100, 0)
    assert marks(b, a, V3={"met": False})["B1"] == "not decidable"
    off = {"V2": {"N": {"met": False}}}
    assert marks(b, a, **off)["B1"] == "met"  # also met with the reading doubled
    for r in b:
        if r["reading"] == lh.TWICE and r["zone"] == "zone":
            r["open_s"] = 9000.0
    assert marks(b, a)["B1"] == "met"  # the doubled reading is only reported
    assert marks(b, a, **off)["B1"] == "not decidable"
    assert marks(b, a, levels_left_out=[[10.0, 100.0]])["A"] == "not decidable"
    assert marks(b, a, levels_left_out=[[1000.0, 1e99]])["A"] == "met"


def test_the_development_days_are_no_part_of_the_test() -> None:
    root = Path(__file__).resolve().parents[2] / "configs" / "data"
    with (root / "low_height" / "pet_files.csv").open() as f:
        pet = {r["file"][4:11] for r in csv.DictReader(f)}
    with (root / "ions" / "sampex_files.csv").open() as f:
        test = {r["file"].split("_")[-2] for r in csv.DictReader(f)}
    dev = {str(n) for n in lh.DEV}
    check = {lh.tag(d) for d in lh.check_days()}
    assert len(pet) == 216 + 44
    assert check <= pet
    assert not {f"{d:%Y%m%d}" for d in lh.check_days()} & (test | dev)
    assert sum(len(d) for _, _, d in lh.events()) == 44
    assert len(test) == 200
    assert not dev & test
