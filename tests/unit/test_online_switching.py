"""Switch-ons chosen on board (DL-235): what a rule may do, what it may know, and the test set."""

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
import online_switching as on  # type: ignore[import-not-found,unused-ignore]

DAY, PASS, N = 1000, 280, 4  # steps of 10 s: a short day, a clear stretch about every 280 steps
CASES = [(name, b, w) for name in on.RULES for b in (1, 3, None) for w in (0, 60)]


def _view(seed: int, steps: int = 4000, warmup: int = 0) -> Any:
    """Four spacecraft on nearly the same track. The edge, the alarms and what today's rule allows
    change at random; what it allows is not always what the track predicts."""
    rng = np.random.default_rng(seed)
    t = np.arange(steps + 1)[:, None] + np.arange(N)[None, :]
    guard = np.abs(80.0 * np.sin(np.pi * t / PASS))
    edge = np.repeat(rng.uniform(50, 60, steps // 30 + 1), 30)[:steps]
    alarm = np.repeat(rng.random((steps // 400 + 1, N)) < 0.8, 400, axis=0)[:steps]
    odd = np.repeat(rng.random((steps // 50 + 1, N)) < 0.05, 50, axis=0)[:steps]
    allowed = (~alarm | (guard[:steps] < edge[:, None])) & ~odd
    use = allowed.copy()
    for j, a, b in on.sb.runs(allowed):
        if a > 0:
            use[a : min(b, a + warmup), j] = False
    slots: list[list[tuple[int, int, int]]] = [[] for _ in range(N)]
    for i, a in enumerate(np.sort(rng.choice(np.arange(5, steps - 20), 60, replace=False))):
        for j in range(N):
            slots[j].append((i, int(a) - j, int(a) - j + 6))
    prio = rng.integers(1, 5, 60).tolist()
    return on.View(allowed, use, alarm, edge, guard, slots, prio, DAY, 10, 3)


@pytest.mark.parametrize(("name", "budget", "warmup"), CASES)
def test_a_rule_only_keeps_a_payload_off_longer(name: str, budget: int | None, warmup: int) -> None:
    for seed in range(4):
        v = _view(seed, warmup=warmup)
        power, ready, count = on.fly(v, on.RULES[name], budget, warmup)
        assert not (power & ~v.allowed).any()
        assert not (ready & ~v.use).any()
        paid = [(j, a // DAY) for j, a, _ in on.sb.runs(power) if a > 0]
        assert count == len(paid)
        if budget is not None:
            assert max(paid.count(x) for x in paid) <= budget
        elif name == "naive":
            assert (ready == v.use).all()


def _other_future(v: Any, now: int, seed: int) -> Any:
    """The same view until ``now``; after it another storm. The predicted track stays."""
    other = _view(seed + 100, len(v.allowed))
    new = {k: np.concatenate((getattr(v, k)[:now], getattr(other, k)[now:]))
           for k in ("allowed", "use", "alarm", "edge")}  # fmt: skip
    return replace(v, **new, _clear={})


@pytest.mark.parametrize(("name", "budget", "warmup"), CASES)
def test_a_rule_cannot_use_the_future(name: str, budget: int | None, warmup: int) -> None:
    changed = 0
    for seed in range(4):
        v = _view(seed, warmup=warmup)
        heard = on.silence(*v.allowed.shape, 0.3, seed)
        power, ready, _ = on.fly(v, on.RULES[name], budget, warmup, heard)
        for now in (700, 1500, 2600, 3300):
            # the reports lost so far stay the same, those after it do not
            late = np.concatenate((heard[:now], np.full_like(heard[now:], now - 1)))
            p, r, _ = on.fly(_other_future(v, now, seed), on.RULES[name], budget, warmup, late)
            assert (p[:now] == power[:now]).all()
            assert (r[:now] == ready[:now]).all()
            changed += int((p[now:] != power[now:]).any())
    assert changed > 8  # the other future does matter afterwards


def test_a_rule_that_looks_ahead_would_be_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    def cheat(self: Any, k: int, j: int, alarm: bool, edge: float) -> int:
        end = np.flatnonzero(~self.allowed[k:, j])
        return k + int(end[0]) if len(end) else len(self.allowed)

    monkeypatch.setattr(on.View, "clear_until", cheat)
    caught = 0
    for seed in range(4):
        v = _view(seed)
        power = on.fly(v, on.RULES["turns"], None, 0)[0]
        for now in range(300, 3900, 100):
            p = on.fly(_other_future(v, now, seed), on.RULES["turns"], None, 0)[0]
            caught += int((p[:now] != power[:now]).any())
    assert caught


def test_the_whole_chain_cannot_use_later_measurements(tmp_path: Path) -> None:
    """From the measured series to the decisions, on a building storm: every value that arrives
    after a moment is changed, and the decisions before it stay the same."""
    storm, start, hours = "19981112", "1998-11-14T06:10:00Z", 14
    raw = on.ps.config((storm, on.ps.B3, "per_pass"))
    raw["time"] |= {"epoch_utc": start, "duration_s": hours * 3600}
    rp = raw["environment"]["replay"]
    series = json.loads((on.ps.ROOT / rp["series_file"]).read_text())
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
    for r in (raw, new):
        sc = on.scene(storm, r)
        may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1]
               for a in on.ll.ARMS for w in on.WARMUPS_MIN}  # fmt: skip
        views.append({w: on.view(sc, may, w) for w in on.WARMUPS_MIN})
    k = now // 10
    assert views[0][0].alarm[:k].any()
    differ = 0
    for w in on.WARMUPS_MIN:
        for rule in on.RULES.values():
            a, b = (on.fly(v[w], rule, 4, 6 * w)[0] for v in views)
            assert (a[:k] == b[:k]).all()
            differ += int((a[k:] != b[k:]).any())
    assert differ


def _calm(steps: int = 900, slots: list[tuple[int, int, int]] | None = None) -> Any:
    """An alarm all the time, and one clear stretch in every 280 steps, the same for all four."""
    guard = np.repeat(np.abs(80.0 * np.sin(np.pi * np.arange(steps + 1) / PASS))[:, None], N, 1)
    allowed = guard[:steps] < 55.0
    allowed[0] = False
    return on.View(allowed, allowed, np.ones_like(allowed), np.full(steps, 55.0), guard,
                   [list(slots or []) for _ in range(N)], [3, 1, 2, 4], 10**6, 10, 3)  # fmt: skip


def test_turns_share_the_stretches() -> None:
    v = _calm()
    stretches = {(a, b) for _, a, b in on.sb.runs(v.allowed)}
    power, _, count = on.fly(v, on.RULES["turns"], 1, 0)
    assert count == len(stretches) == 4
    assert sorted(j for j, _, _ in on.sb.runs(power)) == [0, 1, 2, 3]  # one each
    assert on.fly(v, on.RULES["naive"], 1, 0)[0].any(axis=1).sum() < power.any(axis=1).sum()


def test_reports_are_lost_late_and_expire() -> None:
    heard = on.silence(5000, N, 0.3, 1)
    age = np.arange(5000)[:, None, None] - heard
    assert (age >= 0).all()
    assert abs((age == 0).mean() - 0.7) < 0.01
    assert (on.silence(9, N, 1.0, 1) == -1).all()
    v = _calm()
    every = on.fly(v, on.RULES["turns"], None, 0, on.silence(900, N, 0.0, 1))
    assert (every[0] == on.fly(v, on.RULES["turns"], None, 0)[0]).all()
    assert every[2] == 4
    alone = on.fly(v, on.RULES["turns"], None, 0, on.silence(900, N, 1.0, 1))
    assert alone[2] == 4 * N  # without any contact everyone goes
    # contact breaks off for good while a peer is powered: after 60 s it no longer counts
    lost = np.minimum(on.silence(900, N, 0.0, 1), 250)
    power = on.fly(v, on.RULES["turns"], None, 0, lost)[0]
    assert power[250:257].sum(axis=1).max() == 1
    assert power[270].sum() == N


def test_a_payload_waits_for_its_observation_and_leaves_it_to_a_peer() -> None:
    slots = [(0, 250, 256), (1, 270, 276), (2, 700, 706)]  # the last lies in a closed stretch
    v = _calm(slots=slots)
    assert not v.allowed[700].any()
    power, ready, count = on.fly(v, on.RULES["due"], None, 20)
    assert [a for _, a, _ in on.sb.runs(power)] == [230] * N
    assert (count, on.science(ready, v)) == (N, 3 + 1)
    power, ready, count = on.fly(v, on.RULES["due_shared"], None, 20)
    assert (count, on.science(ready, v)) == (1, 3 + 1)
    assert on.sb.runs(power)[0][:2] == (0, 230 - 9)  # 90 s early, to leave time for the others


def test_the_last_switch_on_is_for_the_end_of_the_alarm() -> None:
    v = _calm(1100)
    v.alarm[900:] = False
    v.allowed[900:] = v.use[900:] = True
    last = {name: on.fly(v, on.RULES[name], 1, 0)[0][-1].sum() for name in ("naive", "own_keep")}
    assert last == {"naive": 0, "own_keep": N}


def test_the_best_stretches_come_first() -> None:
    v = _calm(1200, [(1, 230, 236), (2, 500, 506), (3, 800, 806)])
    power, ready, _ = on.fly(v, replace(on.RULES["due_best"], shared=False), 1, 0)
    assert on.science(ready, v) == 4
    assert {a for _, a, _ in on.sb.runs(power)} == {800}


def test_the_test_storms_are_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    names = sorted([*on.ps.storms(), *on.ps.storms(on.ps.ADDED)])
    test = [s for s in names if on.is_test(s)]
    assert (len(names), len(test)) == (49, 21)

    def no_scene(storm: str) -> None:
        raise AssertionError(storm)

    monkeypatch.setattr(on, "scene", no_scene)
    with pytest.raises(PermissionError, match="test storm"):
        on.one((test[0], False))
    for args in ([], ["--build", "--storms", test[0]], ["--test", "--storms", names[1]]):
        monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path), *args])
        with pytest.raises(SystemExit):
            on.main()
    monkeypatch.setattr(on, "provenance", lambda *a: None)
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path), "--test"])
    with pytest.raises(SystemExit, match="clean commit"):
        on.main()


def _rows(kept: float, half: float, lost: float, one: float = 0.0) -> list[dict[str, Any]]:
    """Rows in which the chosen rules keep these shares of the hindsight gain on the test storms;
    on one storm they keep ``one`` less of the quiet week with the marked budget."""
    arms, most = on.recorded()
    rows = []
    names = [s for s in sorted({k[0] for k in most}) if on.is_test(s)]
    for s, w, (m, name), b in on.product(names, (0, 900), on.CHOSEN.items(), on.BUDGETS):
        top = most.get((s, w, str(b)), {}).get(m)
        if top is None:
            continue
        base, quiet = arms[s, w, "baseline"][m], arms[s, "quiet"][m]
        for x in on.LOSSES:
            share = {on.LOSS: kept if b == on.MARKED[m] else half, on.STRESS: lost}.get(x, 0.1)
            got = base + share * (top - base)
            got -= one * quiet * (s == names[3] and x == on.LOSS and b == on.MARKED[m])
            rows.append({"storm": s, "warmup_s": w, "rule": name, "budget_per_day": str(b),
                         "report_loss": str(x), "switch_ons": 4, m: got})  # fmt: skip
    return rows


@pytest.mark.parametrize(
    ("shares", "met"),
    [((1.0, 0.95, 0.96), "HELR"), ((0.94, 0.95, 0.96), "LR"), ((1.0, 0.85, 0.96), "HER"),
     ((1.0, 0.95, 0.9), "HEL"), ((1.0, 0.95, 0.96, 0.02), "HLR"), ((1.0, -0.1, 0.96), "HER")],
)  # fmt: skip
def test_each_mark_can_fail(shares: tuple[float, ...], met: str) -> None:
    rows = _rows(*shares)
    if len(rows[0]) < 9:  # both measures in every row
        rows = [{"science": 0, "team": 0, **r} for r in rows]
    res = on.marks(on.summarize(rows)["cases"])
    assert "".join(k for k in "HELR" if res[k]) == met


def test_the_recorded_test_storms_decide_the_marks() -> None:
    rows = on.rt._table("online_switching_test.csv")
    assert len(rows) == 21 * (4 + 2 * 9 * 6 + 2 * 2 * 5 * 2)
    assert all(on.is_test(r["storm"]) for r in rows)
    assert on.problems(rows) == []  # and no rule is less safe than today's
    res = on.summarize(rows)
    assert [res["marks"][k] for k in "HELR"] == [True, True, False, True]
    failed = {(c, k) for c, v in res["marks"]["by_case"].items() for k, ok in v.items() if not ok}
    assert failed == {("science|15", "L"), ("team|15", "L")}
    share = {c: res["cases"][c][n]["share_of_hindsight"] for c, n in (
        ("science|0|4", "due_best"), ("science|15|4", "due_best"), ("team|0|8", "turns_keep"),
        ("team|15|8", "turns_keep"), ("science|15|2", "due_best"), ("team|15|4", "turns_keep"),
    )}  # fmt: skip
    assert list(share.values()) == [0.998, 0.995, 0.995, 0.982, 0.947, 0.862]
    assert res["cases"]["science|15|2"]["due_best"]["storms_below_baseline"] == 1
    meta = json.loads((on.rt.RESULTS / "online_switching_test_meta.json").read_text())
    assert (meta["marks"], meta["cases"]) == (res["marks"], res["cases"])


def test_the_building_storms_meet_the_marks_and_favour_the_chosen_rules() -> None:
    rows = on.rt._table("online_switching_build.csv")
    assert len({r["storm"] for r in rows}) == 28
    assert not any(on.is_test(r["storm"]) for r in rows)
    res = on.summarize(rows)
    assert all(res["marks"][k] for k in "HELR")
    for m, chosen in on.CHOSEN.items():
        total = {
            name: sum(res["cases"][f"{m}|{w}|{b}"][name]["share_of_gain"]
                      for w in on.WARMUPS_MIN for b in (on.MARKED[m], on.MARKED[m] // 2))
            for name in on.USES[m]
        }  # fmt: skip
        assert max(total, key=lambda x: total[x]) == chosen


@pytest.mark.parametrize(("kind", "low"), [("test", False), ("build", True)])
def test_the_recount_agrees(kind: str, low: bool) -> None:
    script = on.ps.ROOT / "scripts" / "experiments" / "online_switching_recount.py"
    out = subprocess.run([sys.executable, str(script), kind], capture_output=True, text=True,
                         check=True).stdout  # fmt: skip
    assert out.splitlines()[-1] == f"marks: {{'H': True, 'E': True, 'L': {low}, 'R': True}}"
