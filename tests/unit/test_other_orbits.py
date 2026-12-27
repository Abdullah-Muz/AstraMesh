"""The study of restart times on other orbits (DL-204): configuration, check and marks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import other_orbits as oo  # type: ignore[import-not-found,unused-ignore]


@pytest.mark.parametrize("orbit", list(oo.ORBITS))
def test_only_the_orbit_changes(orbit: str) -> None:
    old, new = oo.rt.config("20010814", "per_pass"), oo.config(orbit, "20010814", "per_pass")
    assert new["reference_orbit"] == {**old["reference_orbit"], **oo.ORBITS[orbit]}
    assert (new["reference_orbit"] == old["reference_orbit"]) == (orbit == oo.BASE)
    same = {"scenario_id": "", "reference_orbit": {}}
    assert {**new, **same} == {**old, **same}


def test_typical_gap_weighs_by_time() -> None:
    clear = np.array([1] * 2 + [0] + [1] * 2 + [0] * 3 + [1] * 10, dtype=bool)
    assert oo.ll.typical_gap(clear) == 10  # most clear time lies in the long stretch
    assert oo.ll.typical_gap(np.zeros(4, dtype=bool)) == 0


def _rows(gain: dict[int, int], left: float = 0.0) -> list[dict[str, Any]]:
    out = []
    for o in oo.ORBITS:
        for s in ("a", "b", "c"):
            for m in oo.WARMUPS_MIN:
                for arm in oo.ll.ARMS:
                    pp = arm == "per_pass"
                    more = left * (pp and o == "525_60" and s == "b" and m == 45)
                    out.append({"orbit": o, "storm": s, "warmup_s": 60 * m, "arm": arm,
                                "quiet_best": 1000, "best": 700 + ord(s) * (gain.get(m, 0) > 0) * pp
                                - 97 * (gain.get(m, 0) > 0) * pp + gain.get(m, 0) * pp,
                                "gap_s": 1800, "protected_s": json.dumps({"sc00": 3600.0}),
                                "hazard_s": json.dumps({"sc00": 1800.0}),
                                "unprotected_edge_s": json.dumps({"sc00": 0.0}),
                                "unprotected_hazard_s": json.dumps({"sc00": more})})  # fmt: skip
    return out


def test_the_marks() -> None:
    gain = {0: 130, 5: 110, 10: 90, 15: 60, 20: 40, 25: 10}
    res = oo.summarize(_rows(gain))
    assert res["marks"] == {"H": True, "N": dict.fromkeys(oo.NEAR_POLAR, True)}
    assert res["by_orbit"]["525_60"]["longest_useful_warmup_min"] == 20
    assert not any(oo.summarize(_rows({**gain, 15: 10}))["marks"]["N"].values())
    assert not oo.summarize(_rows(gain, left=10.0))["marks"]["H"]
    assert oo.summarize(_rows({}))["by_orbit"]["525_60"]["longest_useful_warmup_min"] is None


def test_the_check_reports_a_difference() -> None:
    known = next(r for r in oo.rt._table("restart_times.csv") if r["divisor"] == "5")
    row = {**known, "orbit": oo.BASE}
    assert oo.problems([row]) == []
    assert len(oo.problems([{**row, "best": int(known["best"]) + 1}])) == 1


def test_the_recorded_runs_meet_the_marks() -> None:
    replay = oo.rt._table("other_orbits.csv")
    assert oo.problems(replay) == []
    res = oo.summarize(replay)
    assert res["marks"] == {"H": True, "N": dict.fromkeys(oo.NEAR_POLAR, True)}
    longest = {o: r["longest_useful_warmup_min"] for o, r in res["by_orbit"].items()}
    assert longest == {"525_97.5": 20, "400_97.0": 15, "700_98.2": 20, "525_97.5_node90": 20,
                       "525_82": 15, "525_70": 20, "525_60": 15, "525_51.6": 0}  # fmt: skip
    for r in res["by_orbit"].values():
        gain = {m: w["gain"]["mean"] for m, w in r["by_warmup_min"].items()}
        assert gain["25"] < 0.105 * gain["0"]
    at = {(r["orbit"], r["storm"], r["arm"]): r for r in replay
          if int(r["warmup_s"]) == 60 * oo.rt.FULL_MIN}  # fmt: skip
    runs, gaps = oo.rt._table("other_orbits_full.csv"), []
    assert [(r["orbit"], r["storm"], r["arm"]) for r in runs] == sorted(oo.FULL)
    for r in runs:
        known = at[r["orbit"], r["storm"], r["arm"]]
        gaps.append((int(known["best"]) - int(r["utility_dup_charged"])) / int(known["quiet_best"]))
        assert int(r["n_duplicates"]) == 0
        for k in oo.rt.SECONDS:
            assert json.loads(r[k]) == json.loads(known[k])
    assert gaps.count(0) == 6
    assert max(gaps) == pytest.approx(0.0029, abs=5e-5)  # mark C: at most 0.02
