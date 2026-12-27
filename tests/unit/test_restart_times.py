"""The study of restart times with lower limits (DL-202): configuration, check and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import restart_times as rt  # type: ignore[import-not-found,unused-ignore]


@pytest.mark.parametrize("arm", ["baseline", "per_pass"])
def test_only_the_warmup_is_added(arm: str) -> None:
    old, new = rt.ll.config("20010814", rt.ll.MAIN, arm), rt.config("20010814", arm)
    assert new["supervisor"].pop("payload_warmup_s") == 900.0
    old.setdefault("supervisor", {})
    assert {**new, "scenario_id": ""} == {**old, "scenario_id": ""}


def _rows(gain: dict[int, int], left: float = 0.0) -> list[dict[str, Any]]:
    """Three storms; ``gain``: points of 1000 that per pass gains, by warm-up [min]."""
    out = []
    for d in rt.DIVISORS:
        for m in rt.WARMUPS_MIN:
            for k, s in enumerate(("a", "b", "c")):
                for arm in rt.ll.ARMS:
                    pp = arm == "per_pass"
                    best = 700 + k + (gain.get(m, 0) + k if pp else 0)
                    out.append({"storm": s, "divisor": d, "warmup_s": 60 * m, "arm": arm,
                                "quiet_best": 1000, "best": best,
                                "protected_s": json.dumps({"sc00": 3600.0}),
                                "unprotected_hazard_s": json.dumps(
                                    {"sc00": left * pp})})  # fmt: skip
    return out


def test_the_mark_needs_a_useful_gain_and_no_added_hazard() -> None:
    gain = {0: 130, 5: 110, 10: 90, 15: 60, 20: 40, 25: 10, 30: 50}
    res = rt.summarize(_rows(gain))["5"]
    assert res["R"]
    assert res["longest_useful_warmup_min"] == 20  # 30 min does not count: 25 failed
    assert res["by_warmup_min"]["25"]["better"]
    assert not res["by_warmup_min"]["25"]["useful"]
    assert not rt.summarize(_rows({**gain, 15: 10}))["5"]["R"]
    worse = rt.summarize(_rows(gain, left=10.0))["5"]
    assert not worse["R"]
    assert worse["longest_useful_warmup_min"] is None


def test_the_check_reports_a_difference() -> None:
    known = rt._table("lower_limits.csv")[0]
    row = {**known, "warmup_s": 0}
    assert rt.problems([row]) == []
    assert len(rt.problems([{**row, "best": int(known["best"]) + 1}])) == 1


def test_the_recorded_runs_meet_both_marks() -> None:
    replay = rt._table("restart_times.csv")
    assert rt.problems(replay) == []
    res = rt.summarize(replay)
    main, old = res[str(rt.ll.MAIN)], res["1"]
    assert main["R"]
    assert (main["longest_useful_warmup_min"], old["longest_useful_warmup_min"]) == (20, 15)
    gains = [round(main["by_warmup_min"][m]["gain"]["mean"], 3) for m in ("0", "5", "15", "25")]
    assert gains == [0.133, 0.127, 0.069, 0.007]
    at = {(r["storm"], r["arm"]): r for r in replay
          if (int(r["divisor"]), int(r["warmup_s"])) == (rt.ll.MAIN, 60 * rt.FULL_MIN)}  # fmt: skip
    runs, gaps = rt._table("restart_times_full.csv"), []
    assert len(runs) == 10
    for r in runs:
        known = at[r["storm"], r["arm"]]
        gaps.append((int(known["best"]) - int(r["utility_dup_charged"])) / int(known["quiet_best"]))
        assert int(r["payload_steps_in_protected_modes"]) == int(r["n_duplicates"]) == 0
        for k in rt.SECONDS:
            assert json.loads(r[k]) == json.loads(known[k])
    assert min(gaps) == 0
    assert max(gaps) == pytest.approx(0.0053, abs=5e-5)  # mark C: at most 0.02
