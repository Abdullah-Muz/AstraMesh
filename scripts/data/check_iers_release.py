"""Is the IERS data refresh (DL-021) unblocked? Compare the locked and newest releases.

Run:  uv run --locked python scripts/data/check_iers_release.py [--offline]

Reports, for the ``astropy-iers-data`` version in ``uv.lock`` and for the newest release on
PyPI, the leap-second table's expiry and last TAI-UTC, and the range of the IERS-A
Earth-orientation table (last measured day, last predicted day). The refresh is unblocked
when the newest release's leap-second table expires later than the locked one's (DL-134 (A);
2027-06-28 for the November 2026 lock).

The locked version is read from the installed package if its version matches the lock, else
from its wheel. The newest wheel is downloaded to a temporary folder, checked against the
sha256 PyPI publishes, and only its data files are read: nothing is installed or imported,
and ``uv.lock`` is not changed. Exit status: 0 unblocked, 3 still blocked. The steps after
that are in ``docs/IERS_REFRESH.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from importlib import metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "astropy-iers-data"
PYPI = f"https://pypi.org/pypi/{PACKAGE}/json"
LEAP = "astropy_iers_data/data/Leap_Second.dat"
TABLE = "astropy_iers_data/data/finals2000A.all"
USER_AGENT = "research-data-fetch/1.0"
MJD0 = date(1858, 11, 17)
BLOCKED = 3


@dataclass(frozen=True, slots=True)
class Release:
    version: str
    leap_expiry: date
    leap_last: date  # date of the last TAI-UTC step
    tai_utc_s: int
    table_measured_to: date  # last IERS-A row that is not a prediction
    table_end: date  # last usable (predicted) row


def leap_seconds(text: str) -> tuple[date, date, int]:
    """(expiry, date of the last step, TAI-UTC after it) of a Leap_Second.dat file."""
    m = re.search(r"^#\s*File expires on\s+(\d{1,2}) (\w+) (\d{4})\s*$", text, re.MULTILINE)
    if m is None:
        raise ValueError("Leap_Second.dat: no 'File expires on' line")
    expiry = datetime.strptime(" ".join(m.groups()), "%d %B %Y").date()
    rows = [x.split() for x in text.splitlines() if x.strip() and not x.startswith("#")]
    _, day, month, year, value = rows[-1]
    return expiry, date(int(year), int(month), int(day)), int(value)


def table_range(text: str) -> tuple[date, date]:
    """(last measured, last usable) day of a finals2000A file (fixed columns: MJD 8-15,
    polar-motion flag 17, UT1-UTC flag 58 and value 59-68). As in Astropy, a row is usable
    if it has a polar-motion flag and a UT1-UTC value; a row is predicted from the first
    'P' in either flag."""
    measured = end = None
    predicted = False
    for x in text.splitlines():
        if not x[16:17].strip() or not x[58:68].strip():
            continue
        end = MJD0 + timedelta(days=int(float(x[7:15])))
        predicted = predicted or "P" in (x[16], x[57])
        if not predicted:
            measured = end
    if measured is None or end is None:
        raise ValueError("finals2000A.all: no usable rows")
    return measured, end


def release(version: str, read: Callable[[str], str]) -> Release:
    """``read`` returns the text of a data file given its path in the wheel."""
    return Release(version, *leap_seconds(read(LEAP)), *table_range(read(TABLE)))


def locked(lock: Path) -> dict[str, Any]:
    """The package's ``uv.lock`` entry."""
    for p in tomllib.loads(lock.read_text(encoding="utf-8"))["package"]:
        if p["name"] == PACKAGE:
            return dict(p)
    raise ValueError(f"{PACKAGE} is not in {lock}")


def _get(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"not an https url: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        data: bytes = r.read()
    return data


def from_wheel(version: str, url: str, sha256: str, folder: Path) -> Release:
    """Download a wheel, check it, and read its data files without unpacking it."""
    data = _get(url)
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise ValueError(f"{url}: sha256 {got} != published {sha256}")
    path = folder / f"{version}.whl"
    path.write_bytes(data)
    with zipfile.ZipFile(path) as z:
        return release(version, lambda name: z.read(name).decode("ascii"))


def locked_release(entry: dict[str, Any], folder: Path, offline: bool) -> Release:
    dist = metadata.distribution(PACKAGE)
    if dist.version == entry["version"]:
        return release(dist.version, lambda n: Path(str(dist.locate_file(n))).read_text("ascii"))
    if offline:
        raise SystemExit(f"installed {PACKAGE} {dist.version} is not the locked "
                         f"{entry['version']}; run `uv sync --locked`")  # fmt: skip
    w = entry["wheels"][0]
    return from_wheel(entry["version"], w["url"], w["hash"].removeprefix("sha256:"), folder)


def newest_release(folder: Path) -> Release:
    d = json.loads(_get(PYPI))
    wheel = next(u for u in d["urls"] if u["packagetype"] == "bdist_wheel")
    return from_wheel(d["info"]["version"], wheel["url"], wheel["digests"]["sha256"], folder)


def describe(label: str, r: Release) -> str:
    return (f"{label:<7} {PACKAGE} {r.version}\n"
            f"  leap-second table expires {r.leap_expiry}; TAI-UTC = {r.tai_utc_s} s since "
            f"{r.leap_last}\n"
            f"  IERS-A table: measured to {r.table_measured_to}, ends {r.table_end}")  # fmt: skip


def verdict(old: Release, new: Release) -> tuple[bool, str]:
    if new.leap_expiry <= old.leap_expiry:
        return False, (f"BLOCKED: the newest release does not move the leap-second expiry "
                       f"past {old.leap_expiry} (DL-021)")  # fmt: skip
    text = (f"UNBLOCKED: a refresh moves the leap-second expiry from {old.leap_expiry} to "
            f"{new.leap_expiry}; follow docs/IERS_REFRESH.md")  # fmt: skip
    if new.tai_utc_s != old.tai_utc_s:
        text += (f"\nNOTE: a new leap second: TAI-UTC changes from {old.tai_utc_s} to "
                 f"{new.tai_utc_s} s on {new.leap_last}")  # fmt: skip
    return True, text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--lock", type=Path, default=ROOT / "uv.lock")
    ap.add_argument("--offline", action="store_true", help="report the locked version only")
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        old = locked_release(locked(a.lock), Path(tmp), a.offline)
        print(describe("locked", old))
        if a.offline:
            return 0
        new = newest_release(Path(tmp))
    print(describe("newest", new))
    ok, text = verdict(old, new)
    print(text)
    return 0 if ok else BLOCKED


if __name__ == "__main__":
    sys.exit(main())
