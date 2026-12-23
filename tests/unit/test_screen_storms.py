"""Storm screen (scripts/data/screen_storms.py): the DL-113 rule on a gappy period, file
choice, and the old GOES-R file format. Synthetic data, no network."""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from astramesh.datasets import goes
from astramesh.datasets.goes import ProtonSeries

h5py = pytest.importorskip("h5py")
ROOT = Path(__file__).resolve().parents[2]
STEP = 300 * 10**9
H = 3600 * 10**9
DAY = 86_400 * 10**9


def _load() -> ModuleType:
    path = ROOT / "scripts/data/screen_storms.py"
    spec = importlib.util.spec_from_file_location("screen_storms", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules["screen_storms"] = m  # dataclasses look their module up
    spec.loader.exec_module(m)
    return m


M = _load()
LO = M.rule.ns("2030-01-01")


def _series(days: int, spikes: dict[float, float], gaps: tuple[int, ...] = ()) -> Any:
    """Quiet 1 pfu series; ``spikes``: day offset -> pfu for one record; ``gaps``: records
    absent (index)."""
    n = days * 288
    t = LO + np.arange(n, dtype=np.int64) * STEP
    f = np.full(n, 1.0)
    for d, v in spikes.items():
        f[round(d * 288)] = v
    have = np.ones(n, dtype=bool)
    for k in gaps:
        have[k], f[k] = False, np.nan
    return M.Series(t, f, have, np.full(n, 2))


def _ok(_a: int, _b: int) -> str | None:
    return None


def test_windows_follow_the_dl113_rule_and_absorb() -> None:
    s = _series(40, {10.5: 150.0, 12.0: 300.0, 17.0: 120.0, 30.0: 100.0})
    out = M.screen(s, _ok)
    # 10.5 and 12.0 merge (< 48 h); their window is days 8 - 16, so 17.0 opens its own
    assert [e["peak_pfu"] for e in out["episodes"]] == [300.0, 120.0, 100.0]
    assert [w["window_start_utc"] for w in out["windows"]] == [
        "2030-01-09", "2030-01-16", "2030-01-29"]  # fmt: skip
    assert {w["status"] for w in out["windows"]} == {"qualifies"}
    absorbed = M.screen(_series(40, {10.5: 150.0, 15.9: 120.0}), _ok)
    assert [len(w["episodes_utc"]) for w in absorbed["windows"]] == [2]


def test_same_windows_as_the_dl113_code_without_gaps() -> None:
    rng = np.random.default_rng(3)
    for _ in range(20):
        spikes = {float(d): 150.0 for d in rng.integers(0, 60 * 288, 6) / 288}
        s = _series(60, spikes)
        eps = M.rule.episodes(s.t_ns, s.flux)
        ref = M.rule.windows([int(s.t_ns[a]) for a, _ in eps], LO, LO + 60 * DAY)
        got = M.screen(s, _ok)["windows"]
        assert [w["window_start_utc"] for w in got] == [M.day_str(w["start_ns"]) for w in ref]
        assert [w["status"] == "qualifies" for w in got] == [w["qualifies"] for w in ref]


def test_missing_records_disqualify_and_do_not_absorb() -> None:
    gap = 14 * 288 + 5  # inside the first window (days 8 - 16)
    out = M.screen(_series(40, {10.0: 150.0, 15.0: 150.0}, (gap,)), _ok)
    first, second = out["windows"]
    assert first["status"] == "does not qualify"
    assert first["reason"] == "GOES records missing inside the window"
    assert second["window_start_utc"] == "2030-01-14"  # not absorbed by a failed window
    assert second["status"] == "does not qualify"  # it holds the gap too
    invalid = _series(40, {10.0: 150.0})
    invalid.flux[gap] = np.nan  # present but no valid flux: allowed, as in DL-113
    assert M.screen(invalid, _ok)["windows"][0]["status"] == "qualifies"


def test_edges_of_the_period_and_omni() -> None:
    out = M.screen(_series(20, {1.0: 150.0, 15.0: 150.0}), _ok)
    assert [w["status"] for w in out["windows"]] == ["does not qualify", "pending"]
    assert out["windows"][0]["reason"] == "window starts before the period"
    out = M.screen(_series(40, {10.0: 150.0}), lambda a, b: "OMNI file not available")
    assert out["windows"][0]["status"] == "pending"
    assert out["windows"][0]["reason"] == "OMNI file not available"


def test_newest_version_per_day() -> None:
    stem = "sci_sgps-l2-avg5m_g"
    names = [f"{stem}{x}.nc" for x in ("18_d20300101_v3-0-3", "18_d20300101_v3-0-4",
             "18_d20300102_v3-0-10", "18_d20300102_v3-0-9", "16_d20300103_v9-0-0")]  # fmt: skip
    assert M.newest([*names, "other.nc"], 18) == {"20300101": names[1], "20300102": names[2]}


def _write(path: Path, day: str, time_name: str, scale: float = 1.0) -> None:
    lo = np.array([1020, 1900, 2310, 3400, 5840, 11640, 24900, 40300, 83700, 99900, 115000,
                   160000, 276000], dtype="f4")  # fmt: skip
    hi = np.array([1860, 2300, 3340, 6480, 11000, 23270, 38100, 73400, 98500, 118000, 143000,
                   242000, 404000], dtype="f4")  # fmt: skip
    n = 288
    sec = (M.rule.ns(day) - goes.TIME_EPOCH_NS) // 10**9 + 300 * np.arange(n)
    j = np.broadcast_to(scale * (np.sqrt(lo * hi) / 1e4) ** -2.0, (n, 2, 13)).astype("f4").copy()
    j[5, 1, 6] = -1e31  # one unit invalid in record 5
    j[6, :, 6] = -1e31  # both units invalid in record 6
    with h5py.File(path, "w") as h:
        h[time_name] = sec.astype("f8")
        h[time_name].attrs["units"] = b"seconds since 2000-01-01 12:00:00"
        h["AvgDiffProtonFlux"] = j
        h["AvgDiffProtonFlux"].attrs["_FillValue"] = np.array([-1e31], dtype="f4")
        h["DiffValidL1bSamplesInAvg"] = np.full((n, 2, 13), 300, dtype="u4")
        h["L1bRecordsInAvg"] = np.full(n, 300, dtype="u4")
        h["AvgIntProtonFlux"] = np.full((n, 2), 0.1, dtype="f4")
        h["DiffProtonLowerEnergy"] = np.stack((lo, lo))
        h["DiffProtonUpperEnergy"] = np.stack((hi, hi))


def test_old_format_reads_as_the_loader_reads_the_new_one(tmp_path: Path) -> None:
    old, new = tmp_path / "old.nc", tmp_path / "new.nc"
    _write(old, "2030-01-01", M.OLD_TIME)
    _write(new, "2030-01-01", "time")
    a, b = M.read_day(old), goes.read_file(new)
    np.testing.assert_array_equal(a.t_ns, b.t_ns)
    np.testing.assert_array_equal(a.flux_ge10, b.flux_ge10)
    np.testing.assert_array_equal(a.flux_by_unit, b.flux_by_unit)
    assert np.isfinite(a.flux_ge10[5])
    assert np.isnan(a.flux_ge10[6])
    with pytest.raises(KeyError):  # the simulation's loader still refuses the old format
        goes.read_file(old)


def test_missing_unreadable_and_misdated_days_are_listed(tmp_path: Path) -> None:
    good, bad, wrong = tmp_path / "good.nc", tmp_path / "bad.nc", tmp_path / "wrong.nc"
    _write(good, "2030-01-01", "time")
    bad.write_bytes(b"not a netCDF file")
    _write(wrong, "2030-01-07", "time")
    s = M.assemble({"20300101": good, "20300102": bad, "20300103": wrong}, LO, LO + 4 * DAY,
                   {"2030-01-04": "no file in the archive"})  # fmt: skip
    assert list(s.missing) == ["2030-01-02", "2030-01-03", "2030-01-04"]
    assert s.missing["2030-01-02"].startswith("unreadable: bad.nc")
    assert "not this day's" in s.missing["2030-01-03"]
    assert s.missing["2030-01-04"] == "no file in the archive"
    assert s.have.sum() == 288
    assert s.n_units[5] == 1
    out = M.screen(s, _ok)
    assert out["records_without_valid_flux"] == 1
    assert out["records_from_one_sensor_unit"] == 1


def test_incomplete_day_is_listed_but_its_records_are_used() -> None:
    t = LO + np.arange(100, dtype=np.int64) * STEP
    part = ProtonSeries(t, np.full(100, 2.0), np.full((100, 2), 2.0), np.full(100, 2.0))
    s = M.assemble({"20300101": Path(__file__)}, LO, LO + DAY, {}, read=lambda p: part)
    assert s.missing == {"2030-01-01": "incomplete: 100 of 288 records"}
    assert s.have.sum() == 100


def test_command_line_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                 capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    """Downloads go through one function, replaced here; a day without a file gives exit 1."""
    data, urls = tmp_path / "data", []

    def names(satellite: int, year: str, month: str) -> list[str]:
        stem = f"sci_sgps-l2-avg5m_g{satellite}_d{year}{month}"
        return [f"{stem}{d:02d}_v3-0-4.nc" for d in (1, 2, 4)]

    def fake(url: str, dest: Path) -> None:
        urls.append(url)
        if dest.suffix == ".asc":
            raise urllib.error.URLError("not published")
        d = dest.name.split("_d")[1][:8]
        _write(dest, f"{d[:4]}-{d[4:6]}-{d[6:]}", "time", scale=1e-4)

    monkeypatch.setattr(M, "list_month", names)
    monkeypatch.setattr(M, "download", fake)
    argv = ["--satellite", "18", "--start", "2030-01-01", "--end", "2030-01-04", "--dir", str(data)]
    report = tmp_path / "r.json"
    assert M.main([*argv, "--report", str(report)]) == 1
    out = json.loads(report.read_text())
    assert list(out["days_missing_or_incomplete"]) == ["2030-01-03"]
    assert out["files_by_version"] == {"v3-0-4": 3}
    assert len(urls) == 3
    M.main([*argv, "--no-download"])  # local files only
    assert len(urls) == 3
    assert "0 qualifying window(s)" in capsys.readouterr().out
    with pytest.raises(SystemExit):  # never downloads into the pinned data
        M.main([*argv[:-1], str(ROOT / "data" / "raw" / "DS-11")])


def test_omni_check(tmp_path: Path) -> None:
    check = M.omni_checker(tmp_path, fetch=False)
    a = M.rule.ns("2030-01-01")
    assert check(a, a + 8 * DAY) == "OMNI omni_min203001.asc not available"
    row = "2030 {doy} {h} {m} " + " ".join(["0"] * 42)
    (tmp_path / "omni_min203001.asc").write_text(
        "".join(row.format(doy=d, h=h, m=m) + "\n" for d in range(1, 9) for h in range(24)
                for m in range(60)))  # fmt: skip
    assert check(a, a + 8 * DAY) is None
    assert check(a + DAY, a + 9 * DAY) == "OMNI covers 10080 of 11520 minutes"
