"""The bound on what a shutdown rule could keep (DL-184)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

EXPERIMENTS = Path(__file__).resolve().parents[2] / "scripts" / "experiments"


@pytest.fixture(scope="module")
def m() -> Any:
    sys.path.insert(0, str(EXPERIMENTS))
    try:
        spec = importlib.util.spec_from_file_location(
            "ceiling", EXPERIMENTS / "shutdown_ceiling.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["ceiling"] = module  # dataclasses look their module up
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(EXPERIMENTS))


def test_best_assignment(m: Any) -> None:
    on = np.ones((20, 2), dtype=bool)
    # tasks 0 and 1 overlap on both spacecraft, task 2 overlaps task 1 on spacecraft 0 only
    slots = [[(0, 0, 6), (1, 3, 9), (2, 8, 14)], [(0, 0, 6), (1, 3, 9)]]
    assert m.best_utility(slots, on, [5, 4, 3]) == 12  # spacecraft 1 takes task 1
    on[4, 1] = False  # spacecraft 1 can do neither: 5 + 3 on spacecraft 0
    assert m.best_utility(slots, on, [5, 4, 3]) == 8
    assert m.best_utility([slots[0]], on[:, :1], [5, 9, 3]) == 9
    assert m.best_utility(slots, np.zeros((20, 2), dtype=bool), [5, 4, 3]) == 0


def _row(storm: str, old: dict[Any, Any], **bounds: int) -> dict[str, Any]:
    b, p = old[(storm, "baseline")], old[(storm, "per_pass")]
    return {
        "storm": storm, "none": old[(storm, "quiet")]["utility"], "no_truth_h": 0.0,
        "same_baseline": b["utility"], "same": p["utility"], "warned": p["utility"],
        "guard_only": p["utility"],
        "ceiling": p["utility"], "ceiling_free": p["utility"],
        "hazard_s": json.loads(b["hazard_s"]),
        "protected_s": {"same_baseline": json.loads(b["protected_s"]),
                        "same": json.loads(p["protected_s"])},
        "unprotected_hazard_s": {"same_baseline": json.loads(b["unprotected_hazard_s"]),
                                 "same": json.loads(p["unprotected_hazard_s"])},
        **bounds,
    }  # fmt: skip


def test_checks_and_reading(m: Any) -> None:
    old = {(r["storm"], r["arm"]): r for r in m.recorded()}
    storms = sorted({s for s, _ in old})
    rows = [_row(s, old) for s in storms]
    assert not [x for r in rows for x in m.problems(r, old)]
    _, res = m.summarize(rows, old)
    assert res["mean_retention"]["achieved"] == pytest.approx(0.9103, abs=2e-3)
    assert res["room"]["mean"] == 0
    assert not res["worth_pursuing"]
    up = [_row(s, old, ceiling=old[(s, "quiet")]["utility"]) for s in storms]
    _, res = m.summarize(up, old)
    assert res["worth_pursuing"]
    assert res["largest_step"] == "margin"

    bad = _row(storms[0], old, none=1, same=0)
    bad["protected_s"]["same"]["sc00"] += 10.0
    assert len(m.problems(bad, old)) == 3
