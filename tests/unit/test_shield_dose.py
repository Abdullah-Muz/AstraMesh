"""From counts to dose behind aluminium (DL-232): the kernel, the weights and the marks."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import shield_dose as sd  # type: ignore[import-not-found,unused-ignore]

HAVE_TABLES = (sd.RAW / "DS-19" / "pstar_al.html").exists()
needs_tables = pytest.mark.skipif(not HAVE_TABLES, reason="NIST and NOAA tables not fetched")
P = 1.77  # range = A * energy**P, close to the real one
A = 0.0026


def made_up(material: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    e = np.geomspace(0.01, 3000, 4000)
    return e, 1 / (A * P * e ** (P - 1)), A * e**P


def test_the_dose_of_one_proton(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sd, "pstar", made_up)
    e = np.array([10.0, 60.0, 200.0])
    depth = 10.0  # mm
    left = (e[1:] ** P - depth / 10 * sd.AL_G_CM3 / A) ** (1 / P)
    want = sd.RAD / (A * P * left ** (P - 1))
    got = sd.kernel(e, depth)
    assert got[0] == 0  # stopped
    assert got[1:] == pytest.approx(want, rel=1e-3)
    assert got[1] > 2 * got[2]  # the slower one leaves more


def test_ranges_of_energy_from_channels() -> None:
    assert sd.bands(np.array([[10.0, 4.0, 1.0]])).tolist() == [[6.0, 3.0, 1.0]]


def test_the_fit_finds_exact_weights_and_never_goes_below_zero() -> None:
    rng = np.random.default_rng(1)
    parts = rng.uniform(1, 10, (30, 3))
    w, err = sd.fit(parts, parts @ np.array([3e-6, 2e-6, 5e-7]))
    assert w == pytest.approx([3e-6, 2e-6, 5e-7], rel=1e-6)
    assert err < 1e-6
    w, err = sd.fit(parts, parts @ np.array([3.0, -0.2, 1.0]))
    assert w.min() >= 0
    assert err > 0


def test_the_published_spectra_are_smooth_and_fall() -> None:
    rows = sd.table(sd.SPECTRA)
    assert len(rows) == 58
    for p in rows:
        rb = float(p["rb"])
        e = np.sqrt((1e3 * rb * np.array([0.9999, 1.0001])) ** 2 + sd.PROTON_MEV**2) - sd.PROTON_MEV
        low, high = sd.event_fluence(e, p)
        assert low == pytest.approx(high, rel=0.03)  # rounded parameters
        f = sd.event_fluence(np.geomspace(20, 500, 200), p)
        assert np.all(np.diff(f) < 0)


def test_the_published_function_gives_the_published_fluences() -> None:
    """Above 30 and 100 MeV, table 1 of the same paper, for three storms."""
    table_1 = {"43": (4104e5, 1480e5), "44": (8199e5, 1149e5), "72": (3383e5, 395e5)}
    rows = {p["event"]: p for p in sd.table(sd.SPECTRA)}
    for event, want in table_1.items():
        got = sd.event_fluence(np.array([30.0, 100.0]), rows[event])
        assert got == pytest.approx(want, rel=0.25)


@pytest.mark.parametrize("gamma", [2.0, 4.0])
def test_dose_of_a_power_law_from_bands(monkeypatch: pytest.MonkeyPatch, gamma: float) -> None:
    monkeypatch.setattr(sd, "pstar", made_up)
    edges = np.geomspace(5, 500, 14)
    lo, hi = edges[:-1], edges[1:]
    j = np.sqrt(lo * hi) ** -gamma
    want = [sd.sky() * sd.integral(sd.ENERGY**-gamma * sd.kernel(sd.ENERGY, z))
            for z in sd.DEPTHS_MM]  # fmt: skip
    assert sd.band_dose(lo, hi, j) == pytest.approx(want, rel=1e-6)
    assert sd.band_dose(lo, hi, np.zeros(13)).tolist() == [0, 0, 0, 0]


def test_mark_r() -> None:
    rows = [{f"ratio_{z:g}mm": 1.0 + (0.15 if i < 2 else 0.0) for z in sd.DEPTHS_MM}
            for i in range(10)]  # fmt: skip
    got = sd.mark_r(rows)
    assert [got[k]["met"] for k in ("2", "5", "10", "20")] == [False, True, True, True]
    assert got["2"]["share_within"] == 0.8


def test_mark_g_leaves_out_weak_storms() -> None:
    def row(storm: str, polar: float, goes: float) -> dict[str, object]:
        return {"storm": storm, "depth_mm": 2.0, "samples": 5, "polar_rad_per_s": polar,
                "goes_rad_per_s": goes, "cosmic_rad_per_s": 1.0}  # fmt: skip

    rows = [row("a", 9, 10), row("b", 12, 10), row("c", 5, 0.5)]
    got = sd.mark_g(rows)["2"]
    assert got["ratio"] == {"a": 0.9, "b": 1.2}
    assert got["met"]
    assert not sd.mark_g([*rows, row("d", 30, 10)])["2"]["met"]
    assert not sd.mark_g(rows)["5"]["met"]  # nothing to compare


@needs_tables
def test_the_kernel_agrees_with_shieldose2() -> None:
    spectra, names = sd.family()
    own = sd.terms(spectra)[1]
    recorded = sd.table(sd.ps.ROOT / "docs" / "results" / "shield_dose_reference.csv")
    ref = {(r["spectrum"], r["depth_mm"]): float(r["shieldose2_rad"]) for r in recorded}
    assert len(ref) == 46 * 4
    for i, n in enumerate(names):
        for k, z in enumerate(sd.DEPTHS_MM):
            assert own[i, k] == pytest.approx(ref[n, f"{z:g}"], rel=0.07)


@needs_tables
def test_the_files_are_the_pinned_ones() -> None:
    sd.check_pins()


RESULTS = sd.ps.ROOT / "docs" / "results"


def test_the_recorded_marks() -> None:
    r = sd.mark_r(sd.table(RESULTS / "shield_dose_published.csv"))
    assert all(v["met"] and v["share_within"] == 1 for v in r.values())
    g = sd.mark_g(sd.table(RESULTS / "shield_dose_goes.csv"))
    assert [g[k]["met"] for k in ("2", "5", "10", "20")] == [False, False, True, True]
    assert [round(g[k]["median"], 2) for k in ("2", "5", "10", "20")] == [0.23, 0.52, 0.76, 0.76]


def test_no_dose_is_given_where_the_comparison_failed() -> None:
    rows = sd.table(RESULTS / "shield_dose_storms.csv")
    assert {r["depth_mm"] for r in rows} == {"10.0", "20.0"}


def test_the_recorded_doses_follow_from_the_recorded_counts() -> None:
    meta = sd.json.loads((RESULTS / "shield_dose_published_meta.json").read_text())
    w = np.array(meta["result"]["weights"]["10"]["weights"])
    case = ("20000712", "n15", "10.0")
    recorded = sd.table(RESULTS / "powered_dose_choose.csv")
    mine = [r for r in recorded if (r["storm"], r["satellite"], r["limit_pfu"]) == case]
    counts = {r["channel"]: float(r["storm_counts"]) for r in mine}
    want = sd.bands(np.array([counts[c] for c in sd.CHANNELS])) @ w
    rows = sd.table(RESULTS / "shield_dose_storms.csv")
    got = next(r for r in rows if (r["storm"], r["satellite"], r["limit_pfu"], r["depth_mm"])
               == ("20000712", "n15", "10.0", "10.0"))  # fmt: skip
    assert float(got["storm_counts"]) == pytest.approx(want, rel=1e-4)
    res = sd.read_doses(rows)["10"]
    assert (res["largest_storm"], res["worst_year"]) == ("20000712", "2000")
    assert res["large_storm_median_rad"] == pytest.approx(0.7345)
    assert res["shares"]["large 10"]["added_generous"] == pytest.approx(0.000673)
