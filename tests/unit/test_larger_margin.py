"""A larger margin around the danger zone (DL-244): settings, marks and configuration."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import larger_margin as lm  # type: ignore[import-not-found,unused-ignore]
import lower_limits as ll  # type: ignore[import-not-found,unused-ignore]


def test_the_settings_are_those_of_the_published_table() -> None:
    with (lm.rt.RESULTS / "ion_access_keep_out.csv").open() as f:
        rows = {(r["wanted"], r["by"]): r for r in csv.DictReader(f) if r["charge"] == "13.7"}
    for wanted, margin, guard in (
        ("none that just gets through", "m10", "g230"),
        ("1 % of all, E^-5", "m12", "g260"),
        ("1 % of all, E^-3", "m24", "g460"),
    ):
        for by, name in (("margin", margin), ("guard", guard)):
            r = rows[wanted, by]
            assert lm.SETTINGS[name] == (float(r["margin_deg"]), float(r["guard_s"]))
    assert lm.SETTINGS["m15"] == (lm.SETTINGS["m10"][0] + lm.MOVE_DEG, 120.0)


def test_the_guard_looks_both_ways() -> None:
    lam = np.random.default_rng(1).random((200, 2)) * 90
    got = lm.guard_max(lam, 120.0, 10)
    for k in (0, 5, 100, 199):
        assert (got[k] == lam[max(0, k - 12) : k + 13].max(axis=0)).all()


def test_only_the_margin_differs_from_the_recorded_simulation() -> None:
    from astramesh.core.config import parse_scenario

    new, old = lm.config("19971104", 15), ll.config("19971104", ll.MAIN, "per_pass")
    assert new["supervisor"].pop("per_pass") == {"margin_deg": 10.5, "guard_s": 120.0}
    assert new["supervisor"].pop("payload_warmup_s") == 900.0
    old["supervisor"].pop("per_pass")
    assert new.pop("scenario_id") != old.pop("scenario_id")
    assert new == old
    cfg: Any = parse_scenario(lm.config("19971104", 0))
    assert (cfg.supervisor.per_pass.margin_deg, cfg.supervisor.payload_warmup_s) == (10.5, 0.0)


def made_up(gain: dict[str, float], unsafe: str = "") -> list[dict[str, Any]]:
    """Ten storms where the normal shutdown keeps half and each rule ``gain`` more."""
    rows = []
    for i in range(10):
        for d in lm.DIVISORS:
            for w in lm.WARMUPS_MIN:
                for arm in ("baseline", "today", *lm.SETTINGS):
                    more = 0.0 if arm == "baseline" else gain.get(arm, 0.1) + 0.001 * (i - 4.5)
                    danger = {"sc00": 20.0 if arm == unsafe and i == 3 else 10.0}
                    rows.append({"storm": f"s{i}", "divisor": d, "warmup_s": 60 * w, "arm": arm,
                                 **{f"quiet_{m}": 10000 for m in lm.MEASURES},
                                 **{m: round(10000 * (0.5 + more)) for m in lm.MEASURES},
                                 "switch_ons": 40,
                                 "unprotected_hazard_s": json.dumps(danger)})  # fmt: skip
    return rows


def test_the_marks_can_be_met_and_can_fail() -> None:
    res = lm.summarize(made_up({"m10": 0.05, "m12": 0.015}))
    assert {k: v["met"] for k, v in res["marks"].items()} == {
        "F m10": True, "N m10": True, "F m12": False, "N m12": False,
        "F m15": True, "N m15": True}  # fmt: skip
    x = res["by_divisor"]["5"]["0"]["m10"]["targets"]
    assert x["share_of_todays_gain"] == pytest.approx(0.5)
    assert x["less_than_today"]["mean"] == pytest.approx(0.05)
    assert res["longest_useful_warmup_min"]["1"]["m10"]["monitor"] == 25
    assert res["longest_useful_warmup_min"]["1"]["m12"]["monitor"] is None


def test_more_proton_danger_fails_a_mark() -> None:
    res = lm.summarize(made_up({}, unsafe="m10"))
    assert res["by_divisor"]["5"]["0"]["m10"]["more_unprotected"] == ["s3 sc00"]
    assert not res["marks"]["F m10"]["met"]
    assert res["marks"]["F m12"]["met"]


def test_a_difference_from_a_recorded_row_is_reported() -> None:
    name = {"baseline": "baseline", "per_pass": "today"}
    always = {
        (r["storm"], r["divisor"], r["warmup_s"], r["arm"]): r
        for r in lm.rt._table("always_on.csv")
        if r["arm"] in name and not r["choice"]
    }
    rows = []
    for r in lm.rt._table("restart_times.csv"):
        key = (r["storm"], r["divisor"], r["warmup_s"], r["arm"])
        if int(r["warmup_s"]) // 60 in lm.WARMUPS_MIN:
            rows.append({**r, **always[key], "divisor": int(r["divisor"]), "arm": name[r["arm"]],
                         "warmup_s": int(r["warmup_s"]), "targets": r["best"],
                         "quiet_targets": r["quiet_best"]})  # fmt: skip
    assert len(rows) == 49 * 2 * 6 * 2
    assert lm.problems(rows) == []
    rows[7]["monitor"] = "1"
    assert len(lm.problems(rows)) == 1


def test_the_simulations_are_judged_against_the_replay() -> None:
    same = {k: json.dumps({"sc00": 5.0}) for k in lm.rt.SECONDS}
    replayed = {"storm": "a", "divisor": 5, "warmup_s": 0, "arm": "m10", "targets": 900,
                "quiet_targets": 1000, **same}  # fmt: skip
    full = {"storm": "a", "divisor": 5, "warmup_s": 0, "arm": "m10", "utility_dup_charged": 890,
            "payload_steps_in_protected_modes": 0, **same}  # fmt: skip
    assert lm.judge_full([full], [replayed])["C"] is True
    assert lm.judge_full([{**full, "utility_dup_charged": 870}], [replayed])["C"] is False
    off = json.dumps({"sc00": 6.0})
    assert lm.judge_full([{**full, "protected_s": off}], [replayed])["C"] is False
