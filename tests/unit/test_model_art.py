"""The artistic picture of the learned edge is drawn from the real model."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_model_art as ma  # type: ignore[import-not-found,unused-ignore]

ZERO = ("sym", "sym_1h", "sym_3h", "sym_min_6h", "sym_min_24h", "ae_1h", "ae_6h", "log_flux_3h",
        "log_flux_max_12h", "lon")  # fmt: skip


@pytest.fixture(scope="module")
def art() -> ma.Art:
    """On made-up readings that cross the edge."""
    n = 400
    d: dict[str, np.ndarray] = {f: np.zeros(n) for f in ZERO}
    below = np.linspace(-40.0, 20.0, n)
    d |= {"t": np.arange(n) * 16.0, "seen": np.full(n, 60.0), "field": 60.0 + below,
          "dipole": 60.0 + below, "lat": np.full(n, 60.0), "mlt": np.full(n, 6.0),
          "log_flux": np.full(n, 2.0)}  # fmt: skip
    return ma.Art(d)


def test_every_input_belongs_to_one_stream() -> None:
    names = [f for fs in ma.GROUPS.values() for f in fs]
    assert sorted(names) == sorted(ma.em.FEATURES)
    assert len(names) == 18


def test_a_thread_is_drawn_for_every_input_that_a_tree_uses(art: ma.Art) -> None:
    m = art.model
    assert art.uses.shape == (250, 18)
    assert art.uses.sum() == (m.feature >= 0).sum()
    assert len(art.tree) == (art.uses > 0).sum()


def test_only_inputs_a_tree_uses_are_lit_and_the_votes_give_the_chance(art: ma.Art) -> None:
    last = int(art.near[-1])
    share, _ = art.asked(last)
    assert (share[art.uses == 0] == 0).all()
    assert 0 < share.max() <= 1
    ma.RECENT, kept = 1, ma.RECENT
    try:
        votes = [art.asked(int(i))[1].sum() for i in art.near[-60:]]
    finally:
        ma.RECENT = kept
    # the chance is a rising function of the sum of what the trees add
    order = np.argsort(votes)
    assert (np.diff(art.chance[art.near[-60:]][order]) >= -1e-9).all()


def test_the_digits_are_the_decisions_of_the_rule(art: ma.Art) -> None:
    below = art.d["field"] - art.d["seen"]
    np.testing.assert_array_equal(art.off, (art.chance >= 0.01) | (below >= -3.0))
    assert not art.off[0]
    assert art.off[-1]
