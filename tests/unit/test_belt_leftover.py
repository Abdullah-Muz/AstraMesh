"""The split of what is left near the belt (DL-210): bins and sums."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import belt_leftover as bl  # type: ignore[import-not-found,unused-ignore]


def test_every_hot_sample_falls_in_one_bin() -> None:
    x = np.array([0.9, 1.0, 1.7, 2.2, 3.2, 99.0])
    hot = np.array([True, True, True, False, True, True])
    got = bl.split(x, bl.SHELLS, hot)
    assert got == {"1-1.5": 32.0, "1.5-2": 16.0, "2-2.5": 0.0, "2.5-3.2": 0.0, "3.2+": 32.0}


def test_satellites_are_summed() -> None:
    a, b = {"x": 1.0, "d": {"m": 2.0}}, {"x": 3.0, "d": {"m": 4.0, "n": 5.0}}
    assert bl.added(bl.added({}, a), b) == {"x": 4.0, "d": {"m": 6.0, "n": 5.0}}
    assert json.dumps(a) == json.dumps({"x": 1.0, "d": {"m": 2.0}})
