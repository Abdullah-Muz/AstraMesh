"""Heavy ions and the per-pass rule (DL-242): the arithmetic, the weighting and the marks."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import ion_access as ia  # type: ignore[import-not-found,unused-ignore]

HAVE_TABLES = (ia.ROOT / "data" / "raw" / "DS-19" / "pstar_al.html").exists()
#: MeV per nucleon through 2, 5, 10 and 20 mm: NIST ASTAR (He); the code CATIMA 1.982 (O, Fe)
OTHERS = {"He": (19.2, 32.2, 47.6, 70.3), "O": (41.7, 70.2, 104.1, 155.1),
          "Fe": (74.9, 129.4, 195.8, 298.7)}  # fmt: skip


@pytest.mark.skipif(not HAVE_TABLES, reason="NIST tables not fetched")
@pytest.mark.parametrize("ion", OTHERS)
def test_the_scaled_range_agrees_with_other_sources(ion: str) -> None:
    for depth, want in zip(ia.DEPTHS_MM, OTHERS[ion], strict=True):
        assert ia.through(ion, depth) == pytest.approx(want, rel=0.01 if ion == "He" else 0.05)


def test_rigidity_and_latitude() -> None:
    # 1 GeV per nucleon: momentum 1696 MeV/c per nucleon, two nucleons per charge
    assert float(ia.rigidity_gv("O", 1000.0, 8.0)) == pytest.approx(2 * 1.692, rel=0.003)
    lam = float(ia.quiet_edge_deg(1.0))
    assert 15.062 * np.cos(np.radians(lam)) ** 4 - 0.363 == pytest.approx(1.0)
    assert lam == pytest.approx(56.7, abs=0.1)  # the example in fig. 2 of the source
    assert ia.charges("Fe") == [13.7, 20.7, 26.0]
    assert ia.charges("O") == [6.6, 7.9, 8.0]


def test_the_rule_opens_only_where_the_whole_guard_is_clear() -> None:
    lam = np.concatenate([np.arange(30.0, 80.0, 0.5), np.arange(80.0, 30.0, -0.5)])
    got = ia.cleared(lam, np.full(len(lam), 65.2), 6.0)
    assert lam[got].max() == 60.0 - 21 * 0.5
    assert not ia.cleared(lam[:40], np.full(40, 65.2), 6.0).any()


LAM = ia.track(days=2)
OPEN = ia.cleared(LAM, np.full(len(LAM), 65.2), 10.0)


def flown(edge: float, level: float, base: float, seed: int, off: bool = True) -> dict[str, Any]:
    """A tally of made-up ions that arrive above ``edge``; the instrument is mostly off below 57."""
    rng = np.random.default_rng(seed)
    d: dict[str, np.ndarray] = {}
    on = (LAM > 57) | (rng.random(len(LAM)) < 0.35) | (not off)
    for name, (_, cols, width) in ia.CHANNELS.items():
        n = rng.poisson(np.where(edge < LAM, level, 0.0) + base, (len(cols), len(LAM))).T
        flux = np.where(on[:, None], n / np.array(width), np.nan)
        d[f"{name}_flux"], d[f"{name}_error"] = flux, np.sqrt(n) / np.array(width)
    return dict(ia.tally(d, np.ones(len(LAM), dtype=bool), OPEN, LAM))


def test_ions_that_stay_near_the_poles_pass_and_others_fail() -> None:
    assert LAM[OPEN].max() < 57
    quiet = flown(0.0, 0.0, 0.02, 1)
    for edge, want in ((57.0, "met"), (48.0, "failed")):
        storm = flown(edge, 1.0, 0.02, 2)
        res = ia.verdict({"made up": (storm, quiet)}, [64.0, 64.4])
        assert res["channels"]["thick"]["all_storms"] == want
        true = (OPEN & (edge < LAM)).sum() / (edge < LAM).sum()
        assert res["channels"]["thick"]["total"]["open"] == pytest.approx(true, abs=0.01)
        assert res["thick"] == ("met" if want == "met" else "no verdict")  # helium fails with it


def test_an_instrument_that_is_off_in_the_middle_does_not_hide_ions() -> None:
    quiet = flown(0.0, 0.0, 0.02, 1)
    a, b = (
        ia.share(flown(45.0, 2.0, 0.02, 3, off), quiet, "thick")["open"] for off in (False, True)
    )
    assert a > 0.1
    assert b == pytest.approx(a, rel=0.1)


def test_daily_ions_are_taken_off() -> None:
    quiet, storm = flown(0.0, 0.0, 0.3, 4), flown(57.0, 1.0, 0.3, 5)
    assert abs(ia.share(storm, quiet, "thick")["open"]) < 0.02
    assert ia.share(storm, quiet, "thick", 0.0)["open"] > 0.2


def test_a_quiet_level_from_few_days_widens_the_interval() -> None:
    quiet, storm = flown(0.0, 0.0, 0.3, 4), flown(57.0, 1.0, 0.3, 5)
    tenth: dict[str, Any] = {
        k: v / 10 for k, v in quiet.items()
    }  # the same level from a tenth of the days
    wide, narrow = (ia.share(storm, q, "thick") for q in (tenth, quiet))
    assert wide["open"] == pytest.approx(narrow["open"])
    assert wide["low"] < narrow["low"] < narrow["open"] < narrow["high"] < wide["high"]


def test_few_counts_decide_nothing() -> None:
    quiet = flown(0.0, 0.0, 0.0001, 6)
    res = ia.verdict({"weak": (flown(57.0, 0.005, 0.0001, 7), quiet)}, [64.2])
    assert res["channels"]["thick"]["all_storms"] == "open"
    assert res["channels"]["thick"]["judged"] == []
    assert res["thick"] == "no verdict"


def test_the_edge_of_helium_is_needed() -> None:
    quiet, storm = flown(0.0, 0.0, 0.02, 1), flown(57.0, 1.0, 0.02, 2)
    assert ia.verdict({"x": (storm, quiet)}, [64.2])["thick"] == "met"
    assert ia.verdict({"x": (storm, quiet)}, [62.0])["thick"] == "no verdict"
    assert ia.verdict({"x": (storm, quiet)}, [])["thick"] == "no verdict"


def test_the_storms_and_the_quiet_days() -> None:
    names = [s["name"] for s in ia.storms()]
    assert len(names) == 26
    assert (names[0], names[-1]) == ("19971104", "20031031")
    day = dt.date(2001, 5, 1)
    level = {day + dt.timedelta(days=k): 0.3 for k in range(-60, 60)}
    level[day - dt.timedelta(days=1)] = 1.5
    got = ia.quiet_choice(level, [day], day)
    assert got == [day - dt.timedelta(days=k) for k in (4, 3, 2)]
    pool = {dt.date(2000, 2, 20): {"a": 1}, dt.date(2000, 3, 20): {"a": 2}}
    assert ia.quiet_pool(dt.date(2000, 4, 4), pool) == [{"a": 2}]


def test_the_edge_of_helium_is_found_at_the_sampling_of_the_satellite() -> None:
    lam = np.interp(np.arange(0, 17000), np.arange(0, 17000, 10 / 6), LAM[:10200])
    rng = np.random.default_rng(8)
    counts = rng.poisson(np.where(lam > 60.2, 40.0, 0.0)).astype(float)
    d = {"t": np.arange(17000) * ia.STEP_S, "l": 1 / np.cos(np.radians(lam)) ** 2,
         "helium_flux": counts[:, None], "helium_error": np.sqrt(counts)[:, None]}  # fmt: skip
    cutoff = np.full(17000, 61.2)  # a field disturbed by 4 deg, so 60.2 is 64.2 in a quiet one
    got = ia.helium_edges(d, cutoff, np.ones(17000, dtype=bool))
    assert len(got) > 30
    assert np.median(got) == pytest.approx(64.2, abs=0.3)


def test_a_made_up_satellite_day_goes_through_the_whole_program(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No file of the satellite is read: ions with a known edge on the dates of a real storm."""
    storm = next(s for s in ia.storms() if s["name"] == "20010408")
    n = 14400

    def made_up(_: Path, day: dt.date) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(day.toordinal())
        t = np.arange(n) * ia.STEP_S
        u, turn = t * 2 * np.pi / 5760, np.degrees(t * 2 * np.pi / 86400)
        tilt = np.radians(82.0)
        lat = np.degrees(np.arcsin(np.sin(u) * np.sin(tilt)))
        lon = np.degrees(np.arctan2(np.sin(u) * np.cos(tilt), np.cos(u))) - turn
        start = dt.datetime.combine(day, dt.time(), dt.UTC).timestamp()
        d = {"t": start + t, "r_km": np.full(n, 6971.0), "lat": lat, "lon": (lon + 180) % 360 - 180}
        lam = ia.dipole_lat(d)
        d["l"] = 1 / np.cos(np.radians(lam)) ** 2
        level = 0.01 if day.month != storm_days[0].month or day not in storm_days else 40.0
        for name, (_, cols, width) in ia.CHANNELS.items():
            k = rng.poisson(np.where(lam > 60, level, 0.01), (len(cols), n)).T
            d[f"{name}_flux"] = k / np.array(width)
            d[f"{name}_error"] = np.sqrt(k) / np.array(width)
        return d

    storm_days = ia.storm_days(storm)
    assert storm_days
    monkeypatch.setattr(ia, "read", made_up)
    jobs = [("20010408", "storm", d, tmp_path) for d in storm_days]
    jobs += [("20010408", "quiet", dt.date(2001, 3, k), tmp_path) for k in (1, 2)]
    res = ia.report([ia.one(j) for j in jobs], tmp_path)
    assert len(res["left_out"]) == 25
    assert set(res["channels"]["thick"]["storms"]) == {"20010408"}
    assert res["channels"]["thick"]["all_storms"] == "met"
    assert res["channels"]["thick"]["judged"] == ["20010408"]
    assert res["edge"]["crossings"] > 20
    assert (tmp_path / "ion_access_cells.csv").exists()
    assert "git_commit" in (tmp_path / "ion_access_meta.json").read_text()


HAVE_GOES = (ia.ROOT / "data/raw/DS-13/g08_eps_5m_19971101_19971130.csv").exists()


@pytest.mark.skipif(not HAVE_GOES, reason="GOES files not fetched")
def test_every_storm_has_storm_days_and_quiet_days() -> None:
    got = ia.plan()
    quiet: dict[dt.date, dict[str, Any]] = {d: {} for _, k, d in got if k == "quiet"}
    storm_days = [d for _, k, d in got if k == "storm"]
    assert len(storm_days) == len(set(storm_days)) == 132
    for s in ia.storms():
        first = dt.date.fromisoformat(s["window_start_utc"])
        assert [1 for n, k, _ in got if (n, k) == (s["name"], "storm")]
        assert len(ia.quiet_pool(first, quiet)) >= 3, s["name"]
    with (ia.ROOT / "configs/data/ions/sampex_files.csv").open() as f:
        pinned = {r["file"][-16:-8] for r in ia.csv.DictReader(f)}
    assert {f"{d:%Y%m%d}" for _, _, d in got} == pinned


def test_the_pinned_files_are_two_a_day() -> None:
    with (ia.ROOT / "configs/data/ions/sampex_files.csv").open() as f:
        rows = list(ia.csv.DictReader(f))
    assert len(rows) == len({r["file"] for r in rows}) == 400
    days = {k: {r["file"][-16:-8] for r in rows if k in r["file"]} for k in ia.KINDS}
    assert days[ia.KINDS[0]] == days[ia.KINDS[1]]
    assert all(len(r["sha256"]) == 64 for r in rows)
