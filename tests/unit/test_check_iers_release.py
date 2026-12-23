"""IERS release check (scripts/data/check_iers_release.py, DL-021): parsing and verdict on
synthetic files and on the locked package. No network."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import pytest
from astropy.utils import iers

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    path = ROOT / "scripts/data/check_iers_release.py"
    spec = importlib.util.spec_from_file_location("check_iers_release", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules["check_iers_release"] = m  # dataclasses look their module up
    spec.loader.exec_module(m)
    return m


M = _load()


def _leap(expires: str, last: str = "57754.0    1  1 2017       37") -> str:
    rows = f"    57204.0    1  7 2015       36\n    {last}\n"
    return f"#  Updated\n#\n#  File expires on {expires}\n#\n{rows}"


def _row(mjd: int, pm: str, ut1: str, value: str = " 0.0123456") -> str:
    x = [" "] * 100
    x[7:15] = f"{mjd:8.2f}"
    x[16], x[57] = pm, ut1
    x[58:68] = value
    return "".join(x)


TABLE = "\n".join([_row(61000, "I", "I"), _row(61001, "I", "I"), _row(61002, "P", "I"),
                   _row(61003, "P", "P"), _row(61004, " ", " ", " " * 10)]) + "\n"  # fmt: skip


def _wheel(leap: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(M.LEAP, leap)
        z.writestr(M.TABLE, TABLE)
    return buf.getvalue()


def test_leap_second_file() -> None:
    assert M.leap_seconds(_leap("28 June 2027")) == (date(2027, 6, 28), date(2017, 1, 1), 37)
    with pytest.raises(ValueError, match="File expires on"):
        M.leap_seconds("#  no expiry\n    57754.0    1  1 2017       37\n")


def test_table_range_stops_at_the_first_prediction_and_skips_empty_rows() -> None:
    day = date(1858, 11, 17)
    assert M.table_range(TABLE) == (day + timedelta(61001), day + timedelta(61003))


def test_locked_package_matches_astropy() -> None:
    """The parser agrees with Astropy on the installed (locked) data."""
    entry = M.locked(ROOT / "uv.lock")
    r = M.locked_release(entry, ROOT, offline=True)
    assert r.version == entry["version"]
    bundled = iers.LeapSeconds.open(iers.IERS_LEAP_SECOND_FILE)
    assert r.leap_expiry == bundled.expires.datetime.date()
    assert r.tai_utc_s == int(bundled["tai_utc"][-1])
    t = iers.earth_orientation_table.get()
    assert (r.table_end - M.MJD0).days == int(t["MJD"][-1].value)
    assert (r.table_measured_to - M.MJD0).days == int(t.meta["predictive_mjd"]) - 1


def test_verdict() -> None:
    old = M.release("1", {M.LEAP: _leap("28 June 2027"), M.TABLE: TABLE}.__getitem__)
    same = M.release("2", {M.LEAP: _leap("28 June 2027"), M.TABLE: TABLE}.__getitem__)
    later = M.release("3", {M.LEAP: _leap("28 December 2027"), M.TABLE: TABLE}.__getitem__)
    step = M.release("4", {M.LEAP: _leap("28 December 2027", "61587.0    1  7 2027       38"),
                           M.TABLE: TABLE}.__getitem__)  # fmt: skip
    assert M.verdict(old, same)[0] is False
    ok, text = M.verdict(old, later)
    assert ok
    assert "2027-12-28" in text
    assert "leap second:" not in text
    assert "from 37 to 38 s on 2027-07-01" in M.verdict(old, step)[1]


@pytest.mark.parametrize(("expires", "status"), [("28 June 2027", 3), ("28 December 2099", 0)])
def test_command_line(expires: str, status: int, monkeypatch: pytest.MonkeyPatch,
                      capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    wheel = _wheel(_leap(expires))
    info = {"info": {"version": "9.9"}, "urls": [
        {"packagetype": "sdist", "url": "https://x/s", "digests": {"sha256": "0"}},
        {"packagetype": "bdist_wheel", "url": "https://x/w",
         "digests": {"sha256": hashlib.sha256(wheel).hexdigest()}}]}  # fmt: skip
    replies = {M.PYPI: json.dumps(info).encode(), "https://x/w": wheel}
    monkeypatch.setattr(M, "_get", replies.__getitem__)
    # a synthetic lock that names the installed version, so the test outlives a refresh
    monkeypatch.setattr(M, "locked_release", lambda *_: M.release(
        "1", {M.LEAP: _leap("28 June 2027"), M.TABLE: TABLE}.__getitem__))  # fmt: skip
    assert M.main([]) == status
    out = capsys.readouterr().out
    assert ("UNBLOCKED" in out) is (status == 0)
    replies["https://x/w"] = wheel + b" "
    with pytest.raises(ValueError, match="sha256"):
        M.main([])
