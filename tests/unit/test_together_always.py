"""All improvements together for an always-observing payload (DL-259)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import together_always as ta  # type: ignore[import-not-found,unused-ignore]
import together_always_after as after  # type: ignore[import-not-found,unused-ignore]

on = ta.on
DAY, PASS, N = 1000, 280, 4  # steps of 10 s: a short day, a clear stretch about every 280 steps


def _view(seed: int, steps: int = 4000, warmup: int = 0, belt: bool = True) -> Any:
    """Four payloads on nearly the same track, which crosses the belt map on two passes of three.
    Edge and alarms change at random; what today's rule allows is not always what they predict."""
    rng = np.random.default_rng(seed)
    t = np.arange(steps + 1)[:, None] + np.arange(N)[None, :]
    guard = np.abs(80.0 * np.sin(np.pi * t / PASS))
    size = np.array([20, 20, 30, 10])  # half the time in the map: more for a lower limit
    at = np.abs(t % PASS - 40)
    known = (at < size) & (t // PASS % 3 > 0) & belt
    wide = known | ((at < 45) & (t // PASS % 3 > 0) & belt)
    edge = np.repeat(rng.uniform(50, 60, steps // 30 + 1), 30)[:steps]
    alarm = np.repeat(rng.random((steps // 400 + 1, N)) < 0.6, 400, axis=0)[:steps]
    odd = np.repeat(rng.random((steps // 50 + 1, N)) < 0.05, 50, axis=0)[:steps]
    shut = known[:steps] | (wide[:steps] & alarm)
    allowed = (~alarm | (guard[:steps] < edge[:, None])) & ~odd & ~shut
    use = allowed & ~ta.st.held(~allowed, warmup)
    return ta.BeltView(allowed, use, alarm, edge, guard, [[] for _ in range(N)], [], DAY, 10, 3,
                       known=known[:steps], wide=wide[:steps], rank=(1, 2, 3, 0))  # fmt: skip


def _powered_starts(power: np.ndarray) -> list[tuple[int, int]]:
    return [(j, a) for j, a, _ in ta.sb.runs(power) if a > 0]


@pytest.mark.parametrize("name", ta.PLANS)
@pytest.mark.parametrize("warmup", [0, 60])
def test_a_rule_only_keeps_a_payload_off_longer(name: str, warmup: int) -> None:
    for seed in range(4):
        v = _view(seed, warmup=warmup)
        power, ready, left = ta.fly(v, ta.PLANS[name], 2, warmup)
        assert not (power & ~v.allowed).any()
        assert not (ready & ~v.use).any()
        assert len(left) == N
        # over the budget only without an alarm
        for j in range(N):
            for day in range(4):
                at = [a for q, a in _powered_starts(power) if q == j and a // DAY == day]
                assert not any(v.alarm[a, j] for a in at[2:])


def _other_future(v: Any, now: int, seed: int) -> Any:
    """The same view until ``now``; after it another storm. Track, map and zone stay."""
    other = _view(seed + 100, len(v.allowed))
    new = {k: np.concatenate((getattr(v, k)[:now], getattr(other, k)[now:]))
           for k in ("allowed", "use", "alarm", "edge")}  # fmt: skip
    return replace(v, **new, _clear={})


@pytest.mark.parametrize("name", ta.PLANS)
@pytest.mark.parametrize("warmup", [0, 60])
def test_a_rule_cannot_use_the_future(name: str, warmup: int) -> None:
    changed = 0
    for seed in range(4):
        v = _view(seed, warmup=warmup)
        heard = on.silence(*v.allowed.shape, 0.3, seed)
        power, ready, _ = ta.fly(v, ta.PLANS[name], 3, warmup, heard)
        for now in (700, 1500, 2600, 3300):
            late = np.concatenate((heard[:now], np.full_like(heard[now:], now - 1)))
            p, r, _ = ta.fly(_other_future(v, now, seed), ta.PLANS[name], 3, warmup, late)
            assert (p[:now] == power[:now]).all()
            assert (r[:now] == ready[:now]).all()
            changed += int((p[now:] != power[now:]).any())
    assert changed > 8  # the other future does matter afterwards


def test_a_rule_that_looks_ahead_would_be_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    def cheat(self: Any, k: int, j: int, alarm: bool, edge: float) -> int:
        end = np.flatnonzero(~self.allowed[k:, j])
        return k + int(end[0]) if len(end) else len(self.allowed)

    monkeypatch.setattr(ta.BeltView, "clear_until", cheat)
    caught = 0
    for seed in range(4):
        v = _view(seed)
        power = ta.fly(v, ta.PLANS[ta.NEW], 9, 60)[0]
        for now in range(300, 3900, 100):
            p = ta.fly(_other_future(v, now, seed), ta.PLANS[ta.NEW], 9, 60)[0]
            caught += int((p[:now] != power[:now]).any())
    assert caught


@pytest.mark.parametrize("warmup", [0, 60])
def test_without_the_belt_the_old_rule_is_that_of_dl246(warmup: int) -> None:
    rule = ta.sr.CANDIDATES["team"][ta.OLD]
    for seed in range(3):
        v = _view(seed, warmup=warmup, belt=False)
        heard = on.silence(*v.allowed.shape, 0.1, seed)
        for budget in (1, 3):
            power, ready, count = on.fly(v, rule, budget, warmup, heard)
            p, r, _ = ta.fly(v, ta.PLANS[ta.OLD], budget, warmup, heard)
            assert (p == power).all()
            assert (r == ready).all()
            assert count == len(_powered_starts(p))


def _calm(steps: int = 900) -> Any:
    """No alarm at all. The belt map is crossed twice, and the highest limit leaves it first."""
    known = np.zeros((steps, N), dtype=bool)
    for at in (300, 600):
        for j, late in enumerate((6, 6, 12, 0)):
            known[at - late : at + 60 + late, j] = True
    alarm = np.zeros((steps, N), dtype=bool)
    return ta.BeltView(~known, ~known, alarm, np.full(steps, 55.0), np.zeros((steps + 1, N)),
                       [[] for _ in range(N)], [], DAY, 10, 3, known=known, wide=known,
                       rank=(1, 2, 3, 0))  # fmt: skip


def test_without_an_alarm_one_payload_is_enough() -> None:
    v = _calm()
    power, ready, left = ta.fly(v, ta.PLANS[ta.NEW], 1, 30)
    assert _powered_starts(power) == [(3, 360), (3, 660)]  # the first that can, both times
    assert left == [1, 1, 1, -1]  # the second one is borrowed
    old, old_ready, _ = ta.fly(v, ta.PLANS[ta.OLD], 1, 30)
    assert len(_powered_starts(old)) == 2 * N
    assert (ready.any(axis=1) == old_ready.any(axis=1)).all()  # and the team loses nothing
    alone = ta.fly(v, ta.PLANS[ta.NEW], 1, 30, on.silence(900, N, 1.0, 1))[0]
    assert (alone == old).all()  # with no contact every one switches on


def test_a_stretch_that_ends_before_it_is_ready_is_left_out() -> None:
    v = _calm()
    v.known[400:600] = True
    v.allowed[400:600] = v.use[400:600] = False
    assert (3, 360) in _powered_starts(ta.fly(v, ta.PLANS[ta.NEW], 4, 30)[0])
    assert (3, 360) not in _powered_starts(ta.fly(v, ta.PLANS[ta.NEW], 4, 40)[0])


def test_the_whole_chain_cannot_use_later_measurements(tmp_path: Path) -> None:
    """From the measured series to the decisions, on a building storm: every value that arrives
    after a moment is changed, and the decisions before it stay the same."""
    storm, start, hours = "19981112", "1998-11-14T06:10:00Z", 14
    raw = ta.ps.config((storm, ta.ps.B3, "per_pass"))
    raw["time"] |= {"epoch_utc": start, "duration_s": hours * 3600}
    rp = raw["environment"]["replay"]
    series = json.loads((ta.ps.ROOT / rp["series_file"]).read_text())
    t0 = np.datetime64(series["record_start_utc"].rstrip("Z"), "s")
    begin = int((np.datetime64(start.rstrip("Z"), "s") - t0).astype(int))
    now = 7 * 3600
    # the first record that is not yet available at that moment
    first = (begin + now - series["latency_s"]) // series["step_s"] + 1
    rng = np.random.default_rng(1)

    def other(x: list[float | None], lo: float, hi: float) -> list[float | None]:
        return [*x[:first], *(float(y) for y in rng.uniform(lo, hi, len(x) - first).round(2))]

    series["truth_flux_pfu"] = other(series["truth_flux_pfu"], 0.1, 5000)
    for k, x in series["forecast_flux_pfu"].items():
        series["forecast_flux_pfu"][k] = other(x, 0.1, 100)
    series["sym_h_nt"] = other(series["sym_h_nt"], -400, 20)
    series["ae_nt"] = other(series["ae_nt"], 10, 2000)
    data = json.dumps(series).encode()
    (tmp_path / "series.json").write_bytes(data)
    new = json.loads(json.dumps(raw))
    new["environment"]["replay"] |= {"series_file": str(tmp_path / "series.json"),
                                     "series_sha256": hashlib.sha256(data).hexdigest()}  # fmt: skip
    views = []
    shut: tuple[np.ndarray, ...] = ()
    for r in (raw, new):
        sc = ta.ceiling.scene(storm, r)
        shut = shut or ta.closed(sc)  # it follows from the track, which is the same
        may = ta.wz.protections(sc, ta.WARMUPS_MIN)
        views.append({m: ta.setting(sc, may, m, *shut).view for m in ta.WARMUPS_MIN})
    k = now // 10
    assert views[0][0].alarm[:k].any()
    assert views[0][0].known.any()
    differ = 0
    for m in ta.WARMUPS_MIN:
        for plan in (ta.PLANS[ta.OLD], ta.PLANS[ta.NEW]):
            a, b = (ta.fly(v[m], plan, 4, 6 * m)[0] for v in views)
            assert (a[:k] == b[:k]).all()
            differ += int((a[k:] != b[k:]).any())
    assert differ


def test_storms_are_refused_where_they_do_not_belong(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def no_scene(storm: str) -> None:
        raise AssertionError(storm)

    monkeypatch.setattr(ta.ceiling, "scene", no_scene)
    with pytest.raises(PermissionError):
        ta.one(("20150620", True))  # a large storm of an odd year
    for storm in ("20150620", *ta.rs.storms(), *ta.ps.storms(ta.ps.SMALL)):
        with pytest.raises(PermissionError):
            ta.one((storm, False))
    with pytest.raises(PermissionError, match="test storm"):
        ta.one(("20041105", True))
    monkeypatch.setattr(ta, "provenance", lambda *a: None)
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path), "--test"])
    with pytest.raises(SystemExit, match="clean commit"):
        ta.main()


def _rows(change: dict[tuple[str, str], int] | None = None, **count: int) -> list[dict[str, Any]]:
    """Three storms of one day; every case is on for its number of the 8640 steps."""
    level = {"quiet": 8640, "baseline": 5000, "per_pass": 6000, ta.SHARED: 5000}
    rows = []
    zero = dict.fromkeys(("busiest", "days_over", "owed", "monitor"), 0)
    for s, m, belt in ta.product("abc", ta.WARMUPS_MIN, ("none", "map and zone")):
        cases: list[tuple[str, Any, Any, int]] = [(c, "", "", x) for c, x in level.items()]
        for b in (ta.HALF, ta.FULL):
            cases.append(("hindsight", b, "", 5990 if b == ta.FULL else 5700))
            for loss in on.LOSSES:
                cases.append((ta.NEW, b, loss, 5980 if b == ta.FULL else 5680))
        for c, b, loss, x in cases:
            what = f"{c}/{b}/{loss}" if c == ta.NEW else c
            rows.append({"storm": s, "warmup_s": 60 * m, "belt": belt, "case": c,
                         "budget_per_day": b, "report_loss": loss, **zero,
                         "team": (change or {}).get((what, s), x), "switch_ons": 12,
                         "most_a_day": 8, **(count if c == ta.NEW else {})})  # fmt: skip
    return rows


def test_each_mark_can_fail() -> None:
    def failed(change: dict[tuple[str, str], int], **count: int) -> str:
        got = ta.marks(ta.shares(_rows(change, **count)))
        assert got["by_restart_min"]["0"] == got["by_restart_min"]["15"]
        return "".join(k for k in "GKHBNR" if not got[k])

    full, half, poor = (f"{ta.NEW}/{b}/{x}" for b, x in ((8, 0.01), (4, 0.01), (8, 0.3)))
    assert failed({}) == ""
    assert failed({(full, s): 5100 + 30 * i for i, s in enumerate("abc")}) == "GK"  # 0.015
    assert failed({(full, "a"): 5800}) == "K"
    assert failed({(half, "b"): 5400}) == "H"
    assert failed({(half, "b"): 4999, (half, "a"): 5990, (half, "c"): 5990}) == "B"
    assert failed({(full, "b"): 4999, (full, "a"): 6400, (full, "c"): 6500}) == "GB"
    assert failed({(poor, "c"): 5700}) == "R"
    assert failed({}, switch_ons=17) == "N"
    assert failed({}, most_a_day=11) == "N"


def test_the_best_plan_is_the_largest_sum() -> None:
    share = dict(zip(ta.PLANS, (0.7, 0.8, 0.75, 0.9, 0.85), strict=True))
    case = {c: {"share_of_gain": x} for c, x in share.items()}
    res = {m: {str(b): case for b in (ta.HALF, ta.FULL)} for m in ("0", "15")}
    assert ta.best(res) == list(ta.PLANS)[3]


def test_a_difference_from_the_published_tables_is_found() -> None:
    old = {(r["case"], r["budget_per_day"]): r for r in ta.rt._table("switch_repair_build.csv")
           if (r["storm"], r["warmup_s"], r["measure"]) == ("20041105", "900", "team")}  # fmt: skip
    keep = {"storm": "20041105", "warmup_s": 900, "belt": "none", "unprotected_hazard_s": 0}
    rows = [{**keep, "case": c, "budget_per_day": b, "team": int(old[c, b]["kept"]),
             "switch_ons": int(old[c, b]["switch_ons"])}
            for c, b in (("baseline", ""), ("per_pass", ""), (ta.OLD, "8"))]  # fmt: skip
    assert ta.problems(rows) == []
    assert len(ta.problems([*rows[:2], {**rows[2], "switch_ons": 1}])) == 1
    assert len(ta.problems([*rows[1:], {**rows[0], "team": 1}])) == 1
    assert len(ta.problems([*rows[:2], {**rows[2], "unprotected_hazard_s": 10}])) == 1
    assert len(ta.problems([{**rows[0], "storm": "x"}])) == 1


def _recorded(kind: str) -> list[dict[str, Any]]:
    return [{k: int(v) if v.lstrip("-").isdigit() and k != "storm" else v for k, v in r.items()}
            for r in ta.rt._table(f"together_always_{kind}.csv")]  # fmt: skip


def test_the_recorded_building_storms_favour_the_chosen_rule() -> None:
    rows = _recorded("build")
    assert len({r["storm"] for r in rows}) == 28
    assert {ta.sr.group(r["storm"]) for r in rows} == {"build"}
    assert ta.problems(rows) == []
    res = ta.shares(rows)
    assert ta.best(res) == ta.NEW
    meta = json.loads((ta.rt.RESULTS / "together_always_build_meta.json").read_text())
    assert (meta["chosen"], meta["marks"], meta["cases"]) == (ta.NEW, ta.marks(res), res)


@pytest.mark.parametrize("kind", ["build", "test"])
def test_the_recount_agrees(kind: str) -> None:
    script = ta.ps.ROOT / "scripts" / "experiments" / "dl259_recount.py"
    out = subprocess.run([sys.executable, str(script), kind], capture_output=True, text=True,
                         check=True).stdout.splitlines()  # fmt: skip
    marks = ta.marks(ta.shares(_recorded(kind)))
    want = {k: marks[k] for k in "GKHBNR"}
    assert out[-1] == f"marks: {want}"


def test_the_recorded_test_decides_the_marks() -> None:
    rows = _recorded("test")
    assert {r["storm"] for r in rows} == set(ta.rs.storms())
    assert ta.problems(rows) == []
    res = ta.shares(rows)
    got = ta.marks(res)
    assert [got[k] for k in "GKHBNR"] == [True, True, False, True, True, True]
    failed = [(m, k) for m, v in got["by_restart_min"].items() for k, ok in v.items() if not ok]
    assert failed == [("0", "H")]
    assert res["0"][str(ta.HALF)][ta.NEW]["share_of_hindsight"] == 0.8977
    assert [res[m][str(ta.FULL)][ta.NEW]["share_of_gain"] for m in res] == [0.9887, 0.9848]
    meta = json.loads((ta.rt.RESULTS / "together_always_test_meta.json").read_text())
    assert (meta["marks"], meta["cases"]) == (got, res)


def test_what_was_borrowed_is_missing_at_the_start_of_a_day() -> None:
    power = np.zeros((3 * DAY, 2), dtype=bool)
    for a in (10, 30, 50, 70, 90, DAY + 10):
        power[a : a + 5, 0] = True
    assert after.day_starts(power, 2, DAY).tolist() == [[2, 2], [-1, 2], [0, 2]]


def test_the_look_after_the_result_is_as_recorded() -> None:
    rows = ta.rt._table("together_always_after.csv")
    assert after.problems(rows) == []
    meta = json.loads((ta.rt.RESULTS / "together_always_after_meta.json").read_text())
    assert after.summarize(rows) == meta["cases"]
