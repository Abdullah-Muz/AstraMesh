"""The field of the short film: what drives it, and that the compiled model is the published one."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("numba")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_storm_field as sf  # type: ignore[import-not-found,unused-ignore]


def test_in_a_steady_wind_each_sum_comes_to_what_the_wind_puts_in() -> None:
    n = 12 * 24 * 60
    steady = {"bz": np.full(n, -5.0), "n": np.full(n, 5.0), "v": np.full(n, 400.0)}
    assert sf.sums(steady)[-1] == pytest.approx(np.ones(6), rel=0.05)
    assert sf.sums({**steady, "bz": np.full(n, 5.0)}).max() == 0  # a northward field adds nothing


def test_the_sums_have_the_numbers_of_the_model_itself() -> None:
    t04 = pytest.importorskip("geopack.t04")
    import inspect

    code = inspect.getsource(t04.t04).replace(" ", "")
    for numbers in sf.SUMS:
        for x in numbers:
            assert (
                any(f"{x:{f}}".lstrip("0") in code for f in ("g", ".5f", ".6f")) or x == 0.0318752
            )


def test_a_foot_is_at_its_latitude_and_noon_is_towards_the_sun() -> None:
    tilt = 0.4
    north = np.array([math.sin(tilt), 0, math.cos(tilt)])
    for lat, hour in sf.FEET:
        assert math.degrees(math.asin(sf.foot(tilt, lat, hour) @ north)) == pytest.approx(lat)
    assert sf.foot(tilt, 0, 12)[0] > 0.9
    assert sf.foot(tilt, 0, 0)[0] < -0.9


def test_the_storm_presses_the_field_as_measured() -> None:
    if not sf.OMNI.exists():
        pytest.skip("needs the OMNI file (DS-06)")
    hours, par = sf.drivers()
    pressure, symh = (np.interp((15.0, 17.25, 20.0), hours, par[:, k]) for k in (0, 1))
    assert pressure[0] < 4 < 20 < pressure[1]
    assert pressure[2] > 40
    assert symh[2] < -100
    assert np.isfinite(par).all()


def test_the_compiled_model_is_the_published_one() -> None:
    t04 = pytest.importorskip("geopack.t04")
    model = sf.compiled()
    par = np.array([50.0, -130, 5, -28, 6, 7, 3, 19, 12, 88])
    for p in ((-5.0, 1.0, 2.0), (6.0, -2.0, 1.0), (3.0, 3.0, -3.0), (12.0, 0.0, 0.0)):
        assert model(par, 0.4, *p, np.zeros(32)) == pytest.approx(t04.t04(par, 0.4, *p), abs=1e-6)
