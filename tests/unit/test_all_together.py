"""All improvements together (DL-257): the rule with the belt, and the storms it may read."""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import all_together as at  # type: ignore[import-not-found,unused-ignore]

on = at.on
DAY, HOUR, N = 8640, 360, 4
RULE = at.CANDIDATES[at.CHOSEN]


def _view(alarm: np.ndarray, seed: int = 0, n_tasks: int = 60) -> Any:
    """Four payloads near the poles for 20 of every 50 min, and in the belt for 15 min every 3 h.
    In an alarm the zone closes 10 min more on each side."""
    steps = len(alarm)
    t = np.arange(steps)[:, None] + 3 * np.arange(N)[None, :]
    guard = 70 * np.abs(np.sin(np.pi * t / 300))
    phase = t % 1080
    known, wide = (phase >= 500) & (phase < 590), (phase >= 440) & (phase < 650)
    edge = np.full(steps, 50.0)
    use = ~known & (~alarm | ((guard < 50.0) & ~wide))
    rng, slots = np.random.default_rng(seed), []
    for _ in range(N):
        a = np.sort(rng.choice(steps // 60, n_tasks, replace=False)) * 60
        slots.append([(i, int(x), int(x) + 6) for i, x in enumerate(a) if x + 6 < steps])
    prio = [1 + i % 5 for i in range(n_tasks)]
    return at.BeltView(use, use, alarm, edge, guard, slots, prio, DAY, 10, 3, known=known,
                       wide=wide)  # fmt: skip


def _alarm(*spans: tuple[float, float], days: int = 3) -> np.ndarray:
    out = np.zeros((days * DAY, N), dtype=bool)
    for a, b in spans:
        out[int(a * HOUR) : int(b * HOUR)] = True
    return out


def test_a_clear_stretch_ends_at_the_belt_and_in_an_alarm_at_the_zone() -> None:
    v = _view(_alarm((10, 20)))
    assert v.clear_until(0, 0, False, 50.0) == 500  # the poles do not matter without an alarm
    assert v.clear_until(1080, 0, False, 50.0) == 1080 + 500
    k = 1080 + 360  # clear of the pole until 1080 + 300 + ..., the zone begins at + 440
    assert v.guard[k : 1080 + 440, 0].max() < 50.0 + 25
    end = v.clear_until(k, 0, True, 90.0)
    assert end == 1080 + 440
    calm = v.later_today(0, 0, 50.0)
    assert [a for a, _ in calm] == list(range(590, DAY, 1080))
    inside = v.later_today(11 * HOUR, 0, 50.0)
    assert len(inside) > 8  # an alarm: every pass between the poles is a stretch of its own


@pytest.mark.parametrize("warmup", [0, 90])
@pytest.mark.parametrize("budget", [1, 2, 4])
def test_the_rule_only_keeps_a_payload_off_longer_and_borrows_only_when_calm(
    budget: int, warmup: int
) -> None:
    alarm = _alarm((1, 47))
    v = _view(alarm)
    power, ready, count = on.fly(v, RULE, budget, warmup)
    assert not (power & ~v.allowed).any()
    assert not (ready & ~v.use).any()
    starts = [(j, a) for j, a, _ in on.sb.runs(power) if a > 0]
    assert count == len(starts)
    held = [(j, a // DAY) for j, a in starts if alarm[a, j]]
    assert max(held.count(x) for x in held) <= budget  # never more than the budget in an alarm
    calm = [(j, a // DAY) for j, a in starts if not alarm[a, j]]
    assert max(calm.count(x) for x in calm) > 1


def test_the_old_repair_spends_the_day_on_the_belt() -> None:
    v = _view(_alarm((30, 60)), n_tasks=20)
    old = on.fly(v, at.CANDIDATES["due_best, ends"], 4, 0)
    new = on.fly(v, RULE, 4, 0)
    assert old[2] > new[2]  # every crossing against only those before an observation

    def in_alarm(power: np.ndarray) -> int:  # switch-ons on the first day of the alarm
        return sum(30 * HOUR <= x < 2 * DAY for _, x, _ in on.sb.runs(power))

    assert in_alarm(old[0]) == 0  # nothing is left
    assert in_alarm(new[0]) > 0


@pytest.mark.parametrize("warmup", [0, 90])
def test_the_rule_cannot_use_the_future(warmup: int) -> None:
    alarm = _alarm((1, 10), (11, 13), (20, 40))
    changed = 0
    for k in (5 * HOUR, 12 * HOUR, 30 * HOUR):
        other = alarm.copy()
        other[k:] = _alarm((0, 18), (31, 60))[k:]
        a, b = _view(alarm), _view(other)
        b.edge[k:] = 40.0
        pa, pb = (on.fly(v, RULE, 2, warmup)[0] for v in (a, b))
        assert (pa[:k] == pb[:k]).all()
        changed += int((pa != pb).any())
    assert changed == 3


def test_from_the_measurements_to_the_decisions_nothing_looks_ahead(tmp_path: Path) -> None:
    """On a building storm: every value that arrives after a moment is changed, and what is powered
    before it stays the same."""
    storm, start, hours, now = "19981112", "1998-11-14T06:10:00Z", 14, 7 * 3600
    raw = at.ps.config((storm, at.ps.B3, "per_pass"))
    raw["time"] |= {"epoch_utc": start, "duration_s": hours * 3600}
    rp = raw["environment"]["replay"]
    series = json.loads((at.ps.ROOT / rp["series_file"]).read_text())
    t0 = np.datetime64(series["record_start_utc"].rstrip("Z"), "s")
    begin = int((np.datetime64(start.rstrip("Z"), "s") - t0).astype(int))
    first = (begin + now - series["latency_s"]) // series["step_s"] + 1
    rng = np.random.default_rng(1)

    def other(x: list[float | None], lo: float, hi: float) -> list[float | None]:
        return [*x[:first], *(float(y) for y in rng.uniform(lo, hi, len(x) - first).round(2))]

    series["truth_flux_pfu"] = other(series["truth_flux_pfu"], 0.1, 5000)
    for k, x in series["forecast_flux_pfu"].items():
        series["forecast_flux_pfu"][k] = other(x, 0.1, 100)
    series["sym_h_nt"] = other(series["sym_h_nt"], -400, 20)
    data = json.dumps(series).encode()
    (tmp_path / "series.json").write_bytes(data)
    new = json.loads(json.dumps(raw))
    new["environment"]["replay"] |= {"series_file": str(tmp_path / "series.json"),
                                     "series_sha256": hashlib.sha256(data).hexdigest()}  # fmt: skip
    got = []
    for r in (raw, new):
        each, heard = at.cases(at.ceiling.scene(storm, r), storm)
        for m, c in each.items():
            at.decide(c, m, at.CHOSEN, at.BUDGET, heard)
        got.append(each)
    k = now // 10
    assert got[0][0].view.alarm[:k].any()
    differ = 0
    for m in at.RESTARTS_MIN:
        for name in ("baseline", "per_pass", f"{at.CHOSEN}|{at.BUDGET}"):
            a, b = (x[m].power[name] for x in got)
            assert (a[:k] == b[:k]).all()
            differ += int((a[k:] != b[k:]).any())
    assert differ


def test_the_recorded_rules_are_unchanged() -> None:
    """``owed`` is new; without it a rule decides as before."""
    v = _view(_alarm((1, 40)))
    for name, rule in on.RULES.items():
        assert not rule.owed, name
        assert (on.fly(v, rule, 4, 0)[0] == on.fly(v, replace(rule, owed=False), 4, 0)[0]).all()


def test_a_payload_is_ready_early_if_the_stretch_allows_it() -> None:
    """An observation in the middle of a clear stretch, and one just as the next begins."""
    steps = DAY
    allowed = np.ones((steps, N), dtype=bool)
    allowed[600:1000] = False
    slots = [[(0, 500, 506), (1, 1090, 1096)] if j == 0 else [] for j in range(N)]
    allowed[:10] = False
    v = at.BeltView(allowed, allowed, np.zeros((steps, N), dtype=bool), np.full(steps, 50.0),
                    np.zeros((steps + 1, N)), slots, [1, 1], DAY, 10, 3, known=~allowed,
                    wide=~allowed)  # fmt: skip
    ready = on.fly(v, RULE, 4, 90)[1]
    late = on.fly(v, replace(RULE, early_s=0), 4, 90)[1]
    lead = 3 * on.TURN_WAIT_S // 10
    assert np.flatnonzero(ready[:600, 0])[0] == 500 - lead - 2
    assert np.flatnonzero(late[:600, 0])[0] == 500 - lead
    v.slots[0].pop(0)  # only the tight one is left, and nobody goes first
    assert np.flatnonzero(on.fly(v, RULE, 4, 90)[1][1000:, 0])[0] == 90  # not refused


def test_the_test_storms_are_refused_while_building() -> None:
    recent = sorted(at.rs.storms())[0]
    with pytest.raises(PermissionError):
        at.guarded(recent, False)
    with pytest.raises(PermissionError):
        at.guarded("20041105", True)
    with pytest.raises(PermissionError):
        at.guarded("20050114", False)  # suggested the repair of DL-246
    at.guarded("20041105", False)
    assert len(at.full_jobs(True)) == 2 * (14 + 4)


def test_the_tables_give_the_marks_of_the_page() -> None:
    """Decided by the study's own function and by the recount, which shares no code with it."""
    import csv
    import json

    import dl257_recount  # type: ignore[import-not-found,unused-ignore]

    results = Path(__file__).resolve().parents[2] / "docs/results"
    with (results / "all_together_test_full.csv").open(newline="") as f:
        full = list(csv.DictReader(f))
    replay = json.loads((results / "all_together_test_meta.json").read_text())
    said = json.loads((results / "all_together_test_full_meta.json").read_text())
    got = at.judged(full, replay["cases"])
    assert len(full) == 36
    assert got["marks"] == said["marks"] == dl257_recount.marks()
    assert got["marks"] == {"G": False, "K": False, "N": True, "S": True, "C": True}
    page = (results / "ALL_TOGETHER.md").read_text()
    assert "**Two of five marks failed" in page
    assert f"{got['share_of_unlimited']:.3f}" in page
