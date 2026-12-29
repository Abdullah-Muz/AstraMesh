"""Protons met while powered (DL-226): the background, the upper value and the marks."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import powered_dose as pd  # type: ignore[import-not-found,unused-ignore]


def test_the_background_is_the_quiet_mean_at_that_latitude() -> None:
    lam = np.tile(np.linspace(0, 89, 90), 60)
    rate = 0.1 + lam // 5 * 0.01
    storm = np.arange(len(lam)) % 2 == 0
    level, own = pd.background(np.where(storm, 50.0, rate), lam, ~storm)
    assert own
    assert level == pytest.approx(rate)
    assert not pd.background(rate, lam, np.zeros(len(lam), dtype=bool))[1]


def test_the_upper_value_is_never_below_the_sum() -> None:
    x = np.random.default_rng(1).normal(-0.1, 1.0, 1003)
    assert pd.upper(x) >= max(x.sum(), 0.0)
    assert pd.upper(np.full(7, 2.0)) == 14.0
    assert pd.upper(np.full(7, -2.0)) == 0.0


def _rows(**change: float) -> list[dict[str, Any]]:
    base = {"storm_counts": 2e6, "days": 8.0, "quiet_days": 2.0, "belt_quiet_counts": 4e5,
            "off_days": 3.0, "conventional": 1e4, "added": 0.0, "added_upper": 1e4,
            "belt_conventional": 1e6, "belt_added_none": 6e5, "belt_added_map": 1e5,
            "belt_added_alarm": 1e4}  # fmt: skip
    return [{"storm": "a", "satellite": "n15", "channel": c, "limit_pfu": lim, **base, **change}
            for c in pd.CHANNELS for lim in pd.LIMITS]  # fmt: skip


def test_the_marks() -> None:
    res = pd.summarize(_rows())
    assert res["marks"] == {"S": True, "W": True, "B": True}
    at = res["energies"]["above 35 MeV"]
    assert at["storm_in_belt_days"] == 10.0
    assert at["limits"]["10"]["belt_days_per_storm"]["added_none"] == 3.0
    assert not pd.summarize(_rows(added_upper=3e4))["marks"]["S"]
    assert not pd.summarize(_rows(added_upper=2e5))["marks"]["W"]
    assert not pd.summarize(_rows(belt_added_alarm=1e5))["marks"]["B"]
