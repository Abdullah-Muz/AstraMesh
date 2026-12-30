"""The repair of the switching rules (DL-246, part B)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import switch_repair as sr  # type: ignore[import-not-found,unused-ignore]
import switch_repair_borrowed as sb  # type: ignore[import-not-found,unused-ignore]

on = sr.on
DAY, HOUR = 8640, 360


def _view(alarm: np.ndarray, seed: int = 0) -> Any:
    """Four payloads on a made-up track: near the poles for 20 of every 50 min, all alike."""
    steps, n = alarm.shape
    t = np.arange(steps)
    guard = np.stack([70 * np.abs(np.sin(np.pi * (t + 3 * j) / 300)) for j in range(n)], axis=1)
    edge = np.full(steps, 50.0)
    use = ~alarm | (guard < 50.0)
    rng, slots = np.random.default_rng(seed), []
    for _ in range(n):
        at = np.sort(rng.choice(steps // 60, 60, replace=False)) * 60
        slots.append([(i, int(a), int(a) + 6) for i, a in enumerate(at) if a + 6 < steps])
    return on.View(use, use, alarm, edge, guard, slots, [1 + i % 5 for i in range(60)], DAY, 10, 3)


def _alarm(spans: list[tuple[float, float]], days: int = 3, n: int = 4) -> np.ndarray:
    out = np.zeros((days * DAY, n), dtype=bool)
    for a, b in spans:
        out[int(a * HOUR) : int(b * HOUR)] = True
    return out


@pytest.mark.parametrize("kind", ["science", "team"])
@pytest.mark.parametrize("warmup", [0, 90])
def test_a_returning_alarm_no_longer_leaves_the_payload_off(kind: str, warmup: int) -> None:
    alarm = _alarm([(1, 10), (11, 13), (14, 15)])
    v = _view(alarm)
    rule = sr.CANDIDATES[kind][sr.REPAIRED[kind]]
    power, _, _ = on.fly(v, rule, 1, warmup)
    assert power[~alarm].all()  # on whenever no alarm is up, as in the baseline
    old, _, _ = on.fly(v, on.RULES[on.CHOSEN[kind]], 1, warmup)
    assert not old[~alarm].all()
    assert not (power & ~v.allowed).any()


def test_what_is_borrowed_is_missing_the_next_day() -> None:
    alarm = _alarm([(1, 10), (11, 13), (14, 15), (25, 47)])
    v = _view(alarm)
    rule = sr.CANDIDATES["team"]["turns, ends"]
    power, _, count = on.fly(v, rule, 2, 0)
    starts = [(j, a // DAY) for j, a, _ in sr.sb.runs(power) if a > 0]
    assert len(starts) == count
    for j in range(4):
        first, second = starts.count((j, 0)), starts.count((j, 1))
        assert first >= 3  # three ends of an alarm on the first day
        assert second == 1  # nothing is left on the second, but its own end is served


@pytest.mark.parametrize("kind", ["science", "team"])
def test_the_repaired_rules_do_not_see_the_future(kind: str) -> None:
    alarm, k = _alarm([(1, 10), (11, 13), (20, 40)]), 12 * HOUR
    other = alarm.copy()
    other[k:] = _alarm([(12.5, 30), (31, 60)])[k:]
    a, b = _view(alarm), _view(other)
    b.edge[k:] = 44.0
    rule = sr.CANDIDATES[kind][sr.REPAIRED[kind]]
    pa, pb = (on.fly(v, rule, 2, 90)[0] for v in (a, b))
    assert (pa[:k] == pb[:k]).all()
    assert (pa != pb).any()


def test_the_rules_of_dl235_are_untouched() -> None:
    assert not any(r.ends or r.reserve != 1 for r in on.RULES.values())
    assert sr.CANDIDATES["science"]["due_best"] == on.RULES["due_best"]
    assert sr.CANDIDATES["team"]["turns_keep"] == on.RULES["turns_keep"]


def test_storms_are_refused_where_they_do_not_belong() -> None:
    with pytest.raises(PermissionError, match="suggested"):
        sr.one(("20150620", True))
    with pytest.raises(PermissionError, match="test storm"):
        sr.one(("20240508", False))
    with pytest.raises(PermissionError, match="building storm"):
        sr.one(("20041105", True))
    small = sorted(sr.ps.storms(sr.ps.SMALL))
    assert len(small) == 62
    with pytest.raises(PermissionError, match="test storm"):
        sr.one((small[0], False))
    assert {sr.group(s) for s in small} == {"small"}


def _rows(change: dict[tuple[str, str], int] | None = None) -> list[dict[str, Any]]:
    """Three storms of which one is recent; every case keeps its share of 1000."""
    rows = []
    level = {"quiet": 1000, "baseline": 500, "per_pass": 700, "hindsight": 700, "fixed turns": 695}
    for s, kind in (("a", "small"), ("b", "small"), ("c", "recent")):
        for m in sr.CANDIDATES:
            for w in (0, 900):
                for b in ("", sr.on.MARKED[m] // 2, sr.on.MARKED[m]):
                    names = ("quiet", "baseline", "per_pass") if b == "" else (
                        "hindsight", "fixed turns", on.CHOSEN[m], sr.REPAIRED[m])  # fmt: skip
                    for c in names:
                        kept = level.get(c, 694 if c == on.CHOSEN[m] else 696)
                        half = b == sr.on.MARKED[m] // 2
                        kept = (change or {}).get((f"{c}{'/half' if half else ''}", s), kept)
                        rows.append({"storm": s, "set": kind, "warmup_s": w, "measure": m,
                                     "case": c, "budget_per_day": b, "kept": kept,
                                     "switch_ons": 8, "most_a_day": 2})  # fmt: skip
    return rows


def test_each_mark_can_fail() -> None:
    def failed(change: dict[tuple[str, str], int]) -> list[str]:
        got = sr.summarize(_rows(change))["marks"]
        return [k for k in "LPHT" if not got[k]]

    new = {m: sr.REPAIRED[m] for m in sr.CANDIDATES}["science"]
    assert failed({}) == []
    assert failed({(f"{new}/half", "c"): 670}) == ["L", "P"]  # 0.85 on the recent one alone
    assert failed({(f"{new}/half", "a"): 685}) == ["P"]
    assert failed({(new, "a"): 685}) == ["H"]  # 0.015 of the week on one storm
    assert failed({("fixed turns", "c"): 680}) == ["T"]  # 0.90 on the recent one alone


def test_the_best_candidate_is_the_largest_sum() -> None:
    share = {"science": (0.9, 0.8, 0.95), "team": (0.6, 0.7, 0.8, 0.9, 0.5)}
    cases = {f"{m}|{w}|{b}": {c: {"share_of_gain": x} for c, x in zip(rules, share[m], strict=True)}
             for m, rules in sr.CANDIDATES.items() for w in (0, 15) for b in (1, 2)}  # fmt: skip
    assert sr.best(cases) == sr.REPAIRED


def test_a_storm_without_any_alarm_changes_nothing() -> None:
    v = _view(_alarm([]))
    stretches = sr.sb.runs(v.use)
    best = sr.sb.choose(stretches, sr.sb.holders(stretches, v.slots), v.prio, 2, DAY)
    assert best == (on.science(v.use, v), 0)
    assert sr.ao.mask(sr.ao.turns_choice(stretches, 4, DAY), v.use.shape).all()
    for kind, name in sr.REPAIRED.items():
        _, ready, count = on.fly(v, sr.CANDIDATES[kind][name], 1, 90)
        assert ready.all()
        assert count == 0


def _recorded(name: str) -> list[dict[str, Any]]:
    whole = ("warmup_s", "kept", "switch_ons", "unprotected_hazard_s", "most_a_day")
    return [{k: int(v) if k in whole and v else v for k, v in r.items()}
            for r in sr.rt._table(name)]  # fmt: skip


def test_the_recorded_test_decides_the_marks() -> None:
    rows = _recorded("switch_repair_test.csv")
    assert {(r["storm"], r["set"]) for r in rows} == {
        *((s, "recent") for s in sr.rs.storms()), *((s, "small") for s in sr.ps.storms(sr.ps.SMALL))
    }  # fmt: skip
    assert sr.problems(rows) == []
    res = sr.summarize(rows)
    assert [res["marks"][k] for k in "LPHT"] == [True, True, True, False]
    failed = [(c, k) for c, v in res["marks"]["by_case"].items() for k, ok in v.items() if not ok]
    assert failed == [("science|15", "T")]
    assert res["all"]["science|15|4"]["fixed turns"]["share_of_hindsight"] == 0.9359
    half = {m: res["all"][f"{m}|15|{b}"] for m, b in (("science", 2), ("team", 4))}
    share = [half[m][sr.REPAIRED[m]]["share_of_hindsight"] for m in half]
    assert share == [0.9809, 0.9611]
    assert half["team"]["turns_keep"]["share_of_hindsight"] == 0.8858
    assert half["team"]["turns_keep"]["storms_below_baseline"] == 2
    meta = json.loads((sr.rt.RESULTS / "switch_repair_test_meta.json").read_text())
    assert (meta["marks"], meta["all"]) == (res["marks"], res["all"])


def test_borrowed_switch_ons_as_recorded() -> None:
    assert sb.debt([5, 1, 0, 2], 2) == (1, 3, 0)
    assert sb.debt([0, 3, 2, 3], 2) == (2, 2, 2)
    rows = sr.rt._table("switch_repair_borrowed.csv")
    assert len(rows) == 76 * 8
    assert len({r["storm"] for r in rows if r["days_over_budget"] != "0"}) == 14


def test_the_recount_agrees() -> None:
    script = sr.ps.ROOT / "scripts" / "experiments" / "dl246_recount.py"
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                         check=True).stdout.splitlines()  # fmt: skip
    a, b = (next(x for x in out if x.startswith(f"part {p}:")) for p in "AB")
    assert a == "part A: {'G': True, 'Z': True, 'W': True, 'C': True}"
    assert b == "part B: {'L': True, 'P': True, 'H': True, 'T': False}"
