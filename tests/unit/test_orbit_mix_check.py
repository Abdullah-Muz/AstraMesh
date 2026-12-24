"""Mixed-orbit quick check (DL-169): radio contact and the counting of shared goals."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts/experiments"
R = 6.9e6


def _mod() -> Any:
    sys.path.insert(0, str(SCRIPTS))
    try:
        path = SCRIPTS / "orbit_mix_check.py"
        spec = importlib.util.spec_from_file_location("orbit_mix_check", path)
        assert spec is not None
        assert spec.loader is not None
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(SCRIPTS))
    return m


def _at(deg: float, n: int) -> np.ndarray:
    a = np.radians(deg)
    return np.tile([R * np.cos(a), R * np.sin(a), 0.0], (n, 1))


def test_contact_needs_range_and_line_of_sight() -> None:
    m = _mod()
    a = _at(0.0, 1)
    assert m.contact(a, _at(20.0, 1), 6000.0)[0]
    assert not m.contact(a, _at(20.0, 1), 2000.0)[0]  # 2 396 km apart
    assert not m.contact(a, _at(60.0, 1), 1e5)[0]  # the Earth is between them


@pytest.mark.parametrize(("contact_deg", "want"), [(20.0, 1.0), (180.0, 0.5)])
def test_reaction_needs_a_contact_after_the_holder_stops(contact_deg: float, want: float) -> None:
    m = _mod()
    n = 2160  # one 6 h slot
    working = np.ones(n, dtype=bool)
    stopped = working.copy()
    stopped[100:] = False
    data = [
        {"r": _at(0.0, n), "science": stopped, "slots": np.array([[1, 4, 200, 206]])},
        {"r": _at(contact_deg, n), "science": working, "slots": np.array([[1, 4, 900, 906]])},
    ]
    out = m.evaluate(data, 6, 6000.0)
    assert (out["static"], out["reactive"], out["any"]) == (0.5, want, 1.0)
