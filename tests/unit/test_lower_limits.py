"""The study with lower radiation limits (DL-200): configuration, check and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import lower_limits as ll  # type: ignore[import-not-found,unused-ignore]


def test_only_the_limits_change() -> None:
    old = ll.ps.config(("20010814", ll.ps.B3, "per_pass"))
    new = ll.config("20010814", 5, "per_pass")
    replay = new["environment"]["replay"]
    assert replay["radiation_tolerance_pfu"] == [20.0, 20.0, 10.0, 40.0]
    replay["radiation_tolerance_pfu"] = old["environment"]["replay"]["radiation_tolerance_pfu"]
    assert {**new, "scenario_id": ""} == {**old, "scenario_id": ""}


def _row(storm: str, d: int, arm: str, best: int, static: int, left: float) -> dict[str, Any]:
    return {"storm": storm, "divisor": d, "arm": arm, "quiet_best": 100, "quiet_static": 100,
            "best": best, "static": static, "ceiling": 99,
            **{k: json.dumps({"sc00": 3600.0}) for k in ("protected_s", "hazard_s")},
            "unprotected_hazard_s": json.dumps({"sc00": left})}  # fmt: skip


@pytest.mark.parametrize(("left", "met"), [(0.0, True), (10.0, False)])
def test_one_spacecraft_with_more_hazard_fails_the_mark(left: float, met: bool) -> None:
    rows = []
    for d in ll.DIVISORS:
        for k, s in enumerate(("a", "b", "c")):
            rows.append(_row(s, d, "baseline", 80 + k, 70, 0.0))
            rows.append(_row(s, d, "per_pass", 90 + k, 85, left if s == "b" else 0.0))
    res = ll.summarize(rows)["5"]
    assert res["per_pass_gain"]["mean"] == pytest.approx(0.1)
    assert (res["P"], res["S"]) == (met, True)
    assert res["more_unprotected"] == ([] if met else ["b sc00"])
