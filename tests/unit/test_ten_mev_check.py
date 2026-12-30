"""Danger measured at 10 MeV (DL-240): the estimates and the marks, on made-up data."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "experiments" / "ten_mev_check.py"


def _mod() -> Any:
    sys.path.insert(0, str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("ten_mev_check", SCRIPT)
    assert spec
    assert spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["ten_mev_check"] = m
    spec.loader.exec_module(m)
    return m


tm = _mod()


def counts(j7: float, j16: float, side: float | None = None, p7: float = 0.5) -> dict[str, Any]:
    """100 samples over a cap (0 to 49), then at 55 deg (50 to 99), of one flux everywhere."""
    lam = np.r_[np.full(50, 80.0), np.full(50, 55.0)]
    n = len(lam)
    p6 = j16 * tm.polar.RESPONSE_CM2SR
    other = 0.47 * np.interp(lam, [55.0, 72.0], [0.64, 1.0]) + tm.WALLS * p7 * p6
    d = {"t": 16.0 * np.arange(n), "p6": np.full(n, p6 + 0.6), "p7": np.full(n, p7 * p6 + 0.6),
         "p8": np.full(n, 0.6), "up": 0.01 * j7 + other,
         "side": 0.01 * (j7 if side is None else side) + other}  # fmt: skip
    return {"d": d, "lam": lam}


def test_a_power_law_is_read_back_at_10_mev() -> None:
    for g in (1.0, 3.0, 5.0):
        j = [100.0 * e**-g for e in (6.9, 16.0, 10.0)]
        assert tm.between(np.array([j[0]]), np.array([j[1]]))[0] == pytest.approx(j[2])


def test_a_telescope_below_the_wider_channel_is_not_believed() -> None:
    assert tm.between(np.array([1.0]), np.array([5.0]))[0] == pytest.approx(5.0)


def test_both_estimates_agree_on_storm_protons() -> None:
    x = counts(1000.0, 100.0)
    est = tm.estimates(x["d"], x["lam"], np.ones(100, dtype=bool), np.full(100, 500.0),
                       np.zeros(100, dtype=bool))  # fmt: skip
    want = 1000.0 * (100.0 / 1000.0) ** tm.WEIGHT
    for pfu, electrons in est.values():
        assert pfu == pytest.approx(np.full(100, want), rel=1e-6)
        assert not electrons.any()


def test_electrons_are_told_from_protons() -> None:
    use, storm = np.ones(100, dtype=bool), np.full(100, 500.0)
    x = counts(1000.0, 100.0, side=20000.0)  # trapped particles from the side
    assert tm.estimates(x["d"], x["lam"], use, storm, ~use)["T"][1].all()
    x = counts(0.0, 100.0, p7=0.0)  # P6 alone, and no telescope sees it
    est = tm.estimates(x["d"], x["lam"], use, storm, ~use)
    assert est["T"][1].all()
    assert est["B"][1].all()
    x = counts(2000.0, 100.0, p7=0.0)  # soft protons: both telescopes see them
    est = tm.estimates(x["d"], x["lam"], use, storm, ~use)
    assert not est["T"][1].any()
    assert not est["B"][1].any()
    x = counts(1000.0, 100.0)  # far more than there is outside the magnetic field
    est = tm.estimates(x["d"], x["lam"], use, np.full(100, 10.0), ~use)
    assert est["T"][1].all()
    assert est["B"][1].all()


def test_the_level_of_cosmic_rays_is_measured_over_quiet_caps() -> None:
    lam = np.r_[np.full(60, 80.0), np.full(60, 55.0)]
    d = {k: np.full(120, 0.6) for k in ("p6", "p7", "up", "side")}
    d["up"][60:] = 9.0  # electrons, which must not pass for cosmic rays
    n = tm.net(d, lam, np.ones(120, dtype=bool))
    assert n["up"][:60] == pytest.approx(np.zeros(60))
    assert n["up"][60:] == pytest.approx(np.full(60, 9.0 - 0.64 * 0.6))
    n = tm.net(d, lam, np.zeros(120, dtype=bool))
    assert n["up"][:60] == pytest.approx(np.full(60, 0.6 - tm.TEL_QUIET_CPS))


def test_the_softer_neighbouring_cap_sets_the_ratio() -> None:
    t = np.r_[16.0 * np.arange(30), 3000.0, 6000.0 + 16.0 * np.arange(30)]
    cap = np.ones(len(t), dtype=bool)
    cap[30] = False
    tel = np.r_[np.full(30, 2.0), 0.0, np.full(30, 8.0)]
    n = {"p6": np.full(len(t), 11.1), "up": tel, "side": tel}
    want = [float(tm.between(np.array([x / 0.01]), np.array([10.0]))[0] / 10.0) for x in (2, 8)]
    got = tm.softness(t, n, cap)
    assert want[1] > want[0]
    assert got[30] == pytest.approx(want[1])


def test_the_largest_flux_within_an_hour() -> None:
    truth = [1.0] * 30
    truth[15] = 90.0
    ser = SimpleNamespace(step_ns=300 * 10**9, start_ns=0, truth_pfu=[*truth[:-1], None])
    got = tm.largest_near(ser, 300.0 * np.array([0, 4, 15, 27, 28, 9999]))
    assert got[:5].tolist() == [1.0, 90.0, 90.0, 90.0, 1.0]
    assert math.isnan(got[5])


def test_spectra_cut_off_by_the_field() -> None:
    soft = np.array([tm.GRID**-3.0, tm.GRID**-5.0])
    step = np.where(tm.GRID >= tm.OMNI_MEV, tm.polar.RESPONSE_CM2SR, 0.0)
    r = tm.folded(soft, 0.0, step)
    assert r["T"] == pytest.approx(np.ones(2), rel=0.02)
    assert r["B"] == pytest.approx(np.ones(2), rel=0.02)
    r = tm.folded(soft, 25.0, step)
    assert r["T"] == pytest.approx(np.ones(2), rel=0.02)
    assert (r["B"] > 1.5).all()  # too high below the edge, never too low


def test_the_reader_works_in_the_place_of_the_plain_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = "year mo dy hr mi second sslat sslon mepomp6 mepomp7 mepomp8 mep0p6 mep90p6"
    text = f"{names}\n2003 10 29 1 2 3 70.0 10.0 5.0 4.0 3.0 2.0 1.0\n"
    path = tmp_path / "poes_n15_20031029.txt"
    path.write_text(text)
    monkeypatch.setattr(tm.polar, "read", tm.read_text)
    d = tm.polar.read(path)
    assert (d["p6"][0], d["up"][0], d["side"][0]) == (5.0, 2.0, 1.0)


def test_the_quality_of_a_satellite() -> None:
    assert tm.quality([1.0] * 5)["used"]
    assert not tm.quality([1.0] * 4)["used"]
    assert not tm.quality([0.4] * 9)["used"]
    assert not tm.quality([])["used"]


def row(e: str, storm: str, left: float, used: bool = True, exposed: float = 0.0) -> Any:
    return {"set": "small", "storm": storm, "satellite": "n15", "estimate": e, "used": used,
            "limit_pfu": 10.0, "time_s": 9e5, "cleared_s": 6e5, "danger_s": 1e5, "open_s": left,
            "danger_all_s": 1e5, "open_all_s": left, "exposed_to_electrons_s": exposed}  # fmt: skip


def test_the_marks() -> None:
    none = {e: {f"{q:g}_left": 0.0 for q in (10, 20, 40)} for e in tm.ESTIMATES}
    some = {e: {f"{q:g}_left": 1e-3 for q in (10, 20, 40)} for e in tm.ESTIMATES}
    good = [row(e, s, 16.0) for e in tm.ESTIMATES for s in "ab"]
    res = tm.judge(good, none)["small"]
    assert res["A"]["verdict"] == res["S"]["verdict"] == "met"
    bad = [*good[:-1], row("B", "b", 800.0)]  # one estimate, 0.4 % of all
    res = tm.judge(bad, none)["small"]
    assert (res["A"]["verdict"], res["S"]["verdict"]) == ("met", "failed")
    assert res["S"]["failed"] == ["B 10"]
    res = tm.judge([r | {"exposed_to_electrons_s": 6e5} for r in bad], some)["small"]
    assert res["S"]["verdict"] == "not decidable"
    worst = [row(e, s, 6000.0 if s == "b" else 0.0) for e in tm.ESTIMATES for s in "abcdefgh"]
    assert tm.judge(worst, none)["small"]["A"]["verdict"] == "failed"  # 6 % of one storm
    res = tm.judge([*good, row("T", "c", 1e5, used=False)], none)["small"]
    assert res["A"]["verdict"] == "met"
    assert res["left_out"] == ["c n15"]
