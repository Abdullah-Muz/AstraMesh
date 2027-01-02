"""The page that explains the learned edge: its numbers are those of the model."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_model_explained as mx  # type: ignore[import-not-found,unused-ignore]


@pytest.fixture(scope="module")
def page() -> mx.Page:
    """Made-up readings of one satellite that flies from safe to dangerous places."""
    n = 60
    zero = ("sym_1h", "sym_3h", "ae_1h", "ae_6h", "log_flux_3h", "lon")
    d: dict[str, np.ndarray] = {f: np.zeros(n) for f in zero}
    below = np.linspace(-20.0, 7.9, n)
    d |= {f: np.full(n, -100.0) for f in ("sym", "sym_min_6h", "sym_min_24h")}
    d |= {"t": np.arange(n) * 16.0, "seen": np.full(n, 58.0), "field": 58.0 + below}
    d |= {"dipole": 58.0 + below, "lat": np.full(n, 60.0), "mlt": np.full(n, 6.0)}
    d |= {"log_flux": np.full(n, 2.0), "log_flux_max_12h": np.full(n, 2.0)}
    d |= {"pfu": np.linspace(0.0, 50.0, n), "satellite": np.full(n, "m01")}
    return mx.Page(d)


def test_the_weights_are_those_of_the_frozen_model() -> None:
    w = json.loads(mx.WEIGHTS.read_text())
    assert w["model_sha256"] == hashlib.sha256(mx.em.MODEL.read_bytes()).hexdigest()
    assert set(w["rise"]) == set(mx.NAMES) == set(mx.em.FEATURES)
    m = mx.em.frozen()
    assert sum(w["questions"].values()) == int((m.feature >= 0).sum())


def test_three_inputs_do_most_of_the_work() -> None:
    rise = json.loads(mx.WEIGHTS.read_text())["rise"]
    top = sorted(rise, key=lambda f: -rise[f])[:3]
    assert set(top) == {"log_flux_10", "field", "below_field"}
    assert sum(rise[f] for f in top) > 0.8 * sum(max(v, 0) for v in rise.values())


def test_the_votes_of_one_reading_add_up_to_the_models_chance(page: mx.Page) -> None:
    for k in (0, 30, 45, 59):
        total = page.model.base + page.reading(k)["vote"].sum()
        assert 1 / (1 + np.exp(-total)) == pytest.approx(float(page.art.chance[k]), rel=1e-9)


def test_the_example_tree_gives_its_own_vote(page: mx.Page) -> None:
    for k in (0, 59):
        now = page.reading(k)
        vote = "danger" if now["vote"][0] > 0 else "safe"
        assert page.path(now["x"]).endswith(f"its vote: {vote}")


def test_values_are_written_for_people(page: mx.Page) -> None:
    assert page.value("log_flux_10", 2.0) == "100 pfu"
    assert page.value("sym", -372.4) == "\N{MINUS SIGN}372 nT"
    assert page.value("log_flux_3h", 0.0).endswith("1.0")
    assert page.value("south", 0.0) == "north"


def test_what_it_has_learned_rises_with_latitude_and_protons(page: mx.Page) -> None:
    calm, storm = page.nets
    for z in (calm, storm):
        assert (np.diff(z, axis=0) >= -1e-9).all()
        # the most in 12 h rises with the protons here, and is free to go either way in the model
        assert (np.maximum.accumulate(z, axis=1) - z).max() < 0.06
        assert (z[:, -1] >= z[:, 0]).all()
    assert storm.mean() > calm.mean()


def test_a_beat_goes_from_one_reading_to_the_next_in_the_order_of_the_model(page: mx.Page) -> None:
    a, b = page.reading(40), page.reading(50)
    before, after = float(page.art.chance[40]), float(page.art.chance[50])
    now, chance = page.between(40, 50, 0.0)
    assert np.array_equal(now["x"], a["x"])
    assert chance == pytest.approx(before)
    now, chance = page.between(40, 50, 0.3)  # the inputs are new, nothing else is
    assert np.allclose(now["x"], b["x"])
    assert np.array_equal(now["vote"], a["vote"])
    assert chance == pytest.approx(before)
    now, chance = page.between(40, 50, 0.7)  # the trees too
    assert np.allclose(now["vote"], b["vote"])
    assert chance == pytest.approx(before)
    now, chance = page.between(40, 50, 0.99)
    assert chance == pytest.approx(after)
    assert now["pfu"] == pytest.approx(b["pfu"])


def test_every_colour_has_reached_the_trees_before_they_vote() -> None:
    assert max(mx.START.values()) + mx.TRAVEL <= mx.REACH + 0.02
    assert mx.REACH + 0.07 + 0.05 < mx.LAND < 0.92


def test_the_pulses_are_slow_enough_to_watch_safely() -> None:
    assert mx.FPS / mx.BETWEEN < 1.0  # fewer than one flash a second; the limit is three


def test_the_large_page_shows_the_same_model(page: mx.Page) -> None:
    large = mx.Page(page.d, large=True)
    assert large.between(40, 50, 0.7)[1] == page.between(40, 50, 0.7)[1]
    assert np.array_equal(large.reading(45)["vote"], page.reading(45)["vote"])
    assert large.out[0] + sum(large.ring) < mx.W
    assert max(large.trees[:, 0]) < large.out[0] - sum(large.ring)
    assert large.rows.keys() == page.rows.keys()
