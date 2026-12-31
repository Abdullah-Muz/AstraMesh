"""The picture of the learned edge: its lines follow the rules of the study, and its numbers are the
published ones."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_model_view as mv  # type: ignore[import-not-found,unused-ignore]

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
PEAK = dt.datetime(2024, 5, 11, 9, 20, tzinfo=dt.UTC).timestamp()


@pytest.fixture(scope="module")
def view() -> mv.View:
    """With the dipole in the place of the real field, whose table takes most of a minute."""

    class Dipole:
        def at(self, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
            return np.asarray(mv.polar.invariant_lat({"lat": lat, "lon": lon}, PEAK))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(mv.es, "grid", lambda year: Dipole())
        return mv.View(measured=False)


def test_the_lines_follow_the_two_rules(view: mv.View) -> None:
    p, learned, today, core = view.chances(PEAK)
    edge = view.known(PEAK, 1)["seen"][0]
    assert mv.em.Learned(0.01, 3.0, 60) == mv.em.CHOSEN
    np.testing.assert_array_equal(learned, ~((p < 0.01) & (view.field - edge < -3.0)))
    np.testing.assert_array_equal(today, view.dipole >= edge - 5.0)
    assert (p[core] == 1.0).all()
    assert learned[core].all()
    assert 0 < core.sum() < learned.sum() < len(p)


def test_only_readings_that_had_arrived_are_used(view: mv.View) -> None:
    k = view.known(PEAK, 1)
    ser = view.ser
    last = int((PEAK - ser.start_ns / 1e9 - ser.latency_ns / 1e9) // 300)
    assert 10 ** k["log_flux"][0] == pytest.approx(ser.truth_pfu[last], rel=1e-6)


def test_the_result_is_that_of_the_published_test() -> None:
    kept = json.loads((RESULTS / "learned_edge_test_meta.json").read_text())["result"]["main"]
    science = json.loads((RESULTS / "learned_edge_science_recent_meta.json").read_text())
    own, today = kept["learned"]["10"], kept["today"]["10"]
    (_, missed, of), (_, free, fixed), (_, gain, _) = mv.RESULT
    assert missed == f"{own['open_s']:.0f} s"
    assert float(of.split()[1]) == pytest.approx(own["danger_h"], abs=0.51)
    assert free == f"{own['cleared']:.1%}"
    assert fixed == f"fixed distance: {today['cleared']:.1%}"
    assert gain == f"{100 * science['result']['0 min']['learned_minus_today']['mean']:+.1f}"
    assert science["marks"]["W"] is False


def test_every_frame_lies_in_the_storm() -> None:
    times = mv.moments()
    assert times[0] == mv.START.timestamp()
    assert times[-1] == mv.STOP.timestamp()
    assert set(np.diff(times)) == {float(mv.STEP_S)}
