"""The study of a payload that observes all the time (DL-230): measures, budgets and checks."""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import always_on as ao  # type: ignore[import-not-found,unused-ignore]


def test_a_cell_is_new_on_every_day_and_of_nearly_equal_area() -> None:
    lat, lon = np.array([0.5, 0.5, 0.5, 90.0, -90.0]), np.array([10.5, 10.9, 12.5, 0.0, -180.0])
    a = ao.cells(lat, lon, np.zeros(5, dtype=int))
    b = ao.cells(lat, lon, np.ones(5, dtype=int))
    assert a[0] == a[1]
    assert len({*a.tolist(), *b.tolist()}) == 8
    rng = np.random.default_rng(1)
    lat = np.degrees(np.arcsin(rng.uniform(-1, 1, 400_000)))
    lon = rng.uniform(-180, 180, len(lat))
    _, n = np.unique(ao.cells(lat, lon, np.zeros(len(lat), dtype=int)), return_counts=True)
    assert 10_000 < len(n) < 10_600  # 4 square degrees each, of 41 253
    assert np.std(n) / np.mean(n) < 0.2  # 0.16 from chance alone


def test_measures_count_the_team_once_and_a_cell_once() -> None:
    on = np.array([[1, 1], [1, 0], [0, 0], [0, 1]], dtype=bool)
    where = np.array([[1, 1], [1, 2], [3, 3], [4, 5]])
    lat = np.array([[10.0, 10.0], [40.0, 40.0], [70.0, 70.0], [-90.0, -89.0]])
    assert ao.measure(on, where, lat) == {
        "monitor": 4, "team": 3, "map": 2,
        "team_0_30": 1, "team_30_60": 1, "team_60_90": 1,
    }  # fmt: skip


def test_own_takes_the_longest_of_each_day_and_the_first_is_free() -> None:
    s = [(0, 0, 3), (0, 10, 12), (0, 20, 29), (0, 40, 45), (0, 110, 111), (1, 5, 6)]
    assert sorted(ao.own_choice(s, 1, 100)) == [(0, 0, 3), (0, 20, 29), (0, 110, 111), (1, 5, 6)]
    assert sorted(ao.own_choice(s, 9, 100)) == s


def _team(chosen: list[tuple[int, int, int]]) -> int:
    return int(ao.mask(chosen, (200, 3)).any(axis=1).sum())


def test_turns_equal_the_best_of_all_choices() -> None:
    rng = np.random.default_rng(3)
    for _ in range(12):
        s = []
        for j in range(3):
            cuts = np.sort(rng.choice(np.arange(1, 200), 8, replace=False)).tolist()
            s += [(j, a, b) for a, b in zip(cuts[::2], cuts[1::2], strict=True)]
        best = 0
        for pick in itertools.product((0, 1), repeat=len(s)):
            c = [r for r, x in zip(s, pick, strict=True) if x]
            days = [(j, a // 100) for j, a, _ in c]
            if all(days.count(d) <= 1 for d in days):
                best = max(best, _team(c))
        got = ao.turns_choice(s, 1, 100)
        days = [(j, a // 100) for j, a, _ in got]
        assert all(days.count(d) <= 1 for d in days)
        assert _team(got) == best


def test_turns_share_the_switching() -> None:
    s = [(j, a, a + 10) for a in (20, 40, 60) for j in range(3)]
    assert _team(ao.turns_choice(s, 1, 100)) == 30
    assert _team(ao.own_choice(s, 1, 100)) == 10
    assert ao.turns_choice([], 1, 100) == []


def test_the_check_reports_a_difference_and_a_short_supply() -> None:
    known = next(r for r in ao.rt._table("restart_times.csv")
                 if r["divisor"] == "5" and r["warmup_s"] == "900")  # fmt: skip
    key = f"5 900 {known['arm']}"
    off = list(ao.json.loads(known["protected_s"]).values())
    ok = {"battery_min": 0.5, "battery_reserve": 0.2, "storage_used": 0.9}
    assert ao.problems(known["storm"], {"off_s": {key: off}, "power": ok}) == []
    wrong = {"off_s": {key: [off[0] + 10, *off[1:]]}, "power": {**ok, "storage_used": 1.1}}
    assert len(ao.problems(known["storm"], wrong)) == 2


@pytest.mark.parametrize("kept", [0.95, 0.5])
def test_the_marks(kept: float) -> None:
    rows = []
    for s in ("a", "b", "c"):

        def row(d: int, w: int, arm: str, x: float, choice: str = "", b: str = "",
                storm: str = s) -> None:  # fmt: skip
            v = {k: round(1000 * x) for k in (*ao.MEASURES, *(f"team_{n}" for n, _, _ in ao.BANDS))}
            rows.append({"storm": storm, "divisor": d, "warmup_s": 60 * w, "arm": arm,
                         "choice": choice, "budget_per_day": b, "switch_ons": 4, **v})  # fmt: skip

        row(1, 0, "quiet", 1.0)
        for d in ao.DIVISORS:
            row(d, 0, "danger_only", 0.9)
            for w in ao.WARMUPS_MIN:
                row(d, w, "baseline", 0.6)
                row(d, w, "per_pass", 0.8 if w < 25 else 0.61)
        for w in ao.BUDGET_WARMUPS_MIN:
            for c in ("own", "turns"):
                for b in ao.BUDGETS:
                    row(ao.ll.MAIN, w, "per_pass", 0.6 + 0.2 * kept, c, str(b))
    res = ao.summarize(rows)
    assert (res["P"], res["F"], res["C"]) == (True, kept > 0.9, kept > 0.9)
    assert res["by_divisor"]["5"]["longest_useful_warmup_min"]["map"] == 20


def test_the_recorded_storms_decide_the_marks() -> None:
    rows = ao.rt._table("always_on.csv")
    assert len(rows) == 49 * (1 + 2 + 2 * 7 * 2 + 2 * 5 * 2)
    res = ao.summarize(rows)
    assert (res["P"], res["F"], res["C"]) == (True, False, True)
    share = {k: [v[str(b)]["share_of_gain"] for b in ao.BUDGETS] for k, v in res["budget"].items()}
    assert share["own_0"] == [0.033, 0.087, 0.179, 0.349, 0.634]
    assert share["turns_0"] == [0.174, 0.363, 0.658, 0.998, 1.0]
    main = res["by_divisor"]["5"]
    assert main["longest_useful_warmup_min"] == {"monitor": 20, "team": 20, "map": 20}
    assert main["team_by_latitude"]["60_90"]["per_pass"] == 0.6831
    gains = [main["by_warmup_min"]["0"][m]["gain"]["mean"] for m in ao.MEASURES]
    assert [round(g, 3) for g in gains] == [0.229, 0.18, 0.194]


def test_the_recorded_time_on_is_that_of_the_restart_study() -> None:
    known = {
        (r["storm"], r["divisor"], r["warmup_s"], r["arm"]): sum(
            ao.json.loads(r["protected_s"]).values()
        )
        for r in ao.rt._table("restart_times.csv")
    }
    rows = ao.rt._table("always_on.csv")
    total = {r["storm"]: int(r["monitor"]) for r in rows if r["arm"] == "quiet"}
    seen = 0
    for r in rows:
        if r["arm"] in ao.ll.ARMS and not r["choice"]:
            off = 10.0 * (total[r["storm"]] - int(r["monitor"]))
            assert off == known[r["storm"], r["divisor"], r["warmup_s"], r["arm"]]
            seen += 1
    assert seen == 49 * 2 * 7 * 2
