"""The opening of the film and the sky behind the Earth: times, places and light are real ones."""

from __future__ import annotations

import datetime as dt
import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_sun_intro as si  # type: ignore[import-not-found,unused-ignore]
import space_sky as sky  # type: ignore[import-not-found,unused-ignore]

EPOCH = dt.datetime(2024, 5, 8, tzinfo=dt.UTC)
SIRIUS = (
    "2491  9Alp CMaBD-16 1591  48915151881 257I   5423           064044.6-163444064508.9-164258"
    "227.22-08.88-1.46   0.00 -0.05 -0.03   A1Vm               -0.553-1.205 +.375-008SBO"
)


def test_sidereal_time_is_that_of_astropy() -> None:
    time = pytest.importorskip("astropy.time")
    for when in (EPOCH, EPOCH + dt.timedelta(days=2.9)):
        t = time.Time(when.replace(tzinfo=None), scale="utc", location=(0, 0))
        t.delta_ut1_utc = 0.0
        want = t.sidereal_time("mean").radian
        assert math.remainder(sky.sidereal_rad(when) - want, 2 * math.pi) == pytest.approx(
            0, abs=1e-4)  # fmt: skip


def test_a_line_of_the_catalogue_is_read(tmp_path: Path) -> None:
    path = tmp_path / "bsc5.dat.gz"
    with gzip.open(path, "wt") as f:
        f.write(SIRIUS + "\n" + " " * 120 + "\n")
    place, mag, hue = sky.catalogue(path)
    assert np.degrees(place[0]).tolist() == pytest.approx([101.287, -16.716], abs=1e-3)
    assert (len(mag), mag[0], hue[0]) == (1, -1.46, 0.0)


def test_the_sun_of_the_sky_is_where_the_earth_is_lit_from() -> None:
    coordinates = pytest.importorskip("astropy.coordinates")
    time = pytest.importorskip("astropy.time")
    when = EPOCH + dt.timedelta(days=2.6)
    x = (when - EPOCH).total_seconds()
    sun = coordinates.get_sun(time.Time(when.replace(tzinfo=None), scale="utc"))
    lon, dec = sun.ra.radian - sky.sidereal_rad(EPOCH), sun.dec.radian
    v = [math.cos(dec) * math.cos(lon), math.cos(dec) * math.sin(lon), math.sin(dec)]
    assert np.dot(v, sky.mg.sun_direction(when, x)) > math.cos(math.radians(1.5))


def test_the_clock_passes_the_flare_and_never_runs_back(monkeypatch: pytest.MonkeyPatch) -> None:
    names = json.loads(si.PINS.read_text())
    shots = tuple((si.taken(Path(n)), Path(n)) for n in sorted(names) if n.endswith(".jpg"))
    assert len(shots) == 25
    assert all(name in url for name, (url, _) in names.items() if name.endswith(".jpg"))
    monkeypatch.setattr(si, "images", lambda: shots)
    times = [si.clock(n / si.FPS) for n in range(round(si.SUN_S * si.FPS) + 1)]
    assert times == sorted(times)
    assert times[0] < si.FLARE < times[-1]
    assert (times[0], times[-1]) == (shots[0][0], shots[-1][0])


def test_in_the_opening_the_earth_is_lit_from_the_side_of_the_sun() -> None:
    right, up, towards = si.camera()
    x = si.sv.START_S
    epoch = dt.datetime.fromisoformat(json.loads(si.sv.TRACE.read_text())["epoch_utc"])
    sun = si.mg.sun_direction(epoch + dt.timedelta(seconds=x), x)
    assert float(right @ sun) < -0.9
    assert np.allclose(np.cross(right, up), towards)


def test_the_sun_and_the_earth_have_their_true_sizes_beside_each_other() -> None:
    before = None
    for n in range(round(si.WAY_S * si.FPS) + 1):
        sun, radius, earth, size = si.scene(n / si.FPS)
        assert radius / size == pytest.approx(109.2, abs=0.05)
        assert earth[0] - sun[0] == pytest.approx(si.GAP * radius)
        now = (sun[0], radius, earth[0], size)
        if before is not None:  # no jump: at most a fifth from one frame to the next
            assert abs(now[3] / before[3] - 1) < 0.2
            assert abs(now[2] - before[2]) < 120
        before = now
    sun, radius, earth, size = si.scene(si.SHOW_S)
    assert sun[0] - radius > 0
    assert earth[0] + size < si.W
    assert si.scene(0)[:2] == ((1330, 560), si.sun_radius(si.SUN_S))
    assert si.scene(si.WAY_S)[3] == pytest.approx(245)


def test_a_picture_is_placed_to_a_fraction_of_a_pixel() -> None:
    for at, size in (((100.3, 60.7), 8.4), ((700.5, 500.25), 301.7)):
        new = si.scaled(np.full((64, 64), 200.0), at, size)
        assert new is not None
        rows, columns, light = new
        y, x = np.mgrid[rows, columns]
        assert light.sum() / 200 == pytest.approx(size**2, rel=0.03)
        assert (light * (x + 0.5)).sum() / light.sum() == pytest.approx(at[0], abs=0.1)
        assert (light * (y + 0.5)).sum() / light.sum() == pytest.approx(at[1], abs=0.1)
    assert si.scaled(np.zeros((8, 8)), (-50.0, 20.0), 30.0) is None
