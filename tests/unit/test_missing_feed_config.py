"""The configuration of the alarm for a missing feed (DL-266)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import feed_watch_option as fo  # type: ignore[import-not-found,unused-ignore]

from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.scenarios.nominal_operations import supervisor_settings


def raw(arm: str = "baseline", on: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = fo.config("20120305", arm, None, 0, on)
    return out


@pytest.mark.parametrize("arm", ["baseline", "per_pass"])
def test_absent_it_leaves_the_hash_and_the_supervisor(arm: str) -> None:
    off, on = parse_scenario(raw(arm, on=False)), parse_scenario(raw(arm))
    assert isinstance(off, NominalOperationsScenario)
    assert isinstance(on, NominalOperationsScenario)
    with_none = raw(arm, on=False)
    with_none["supervisor"]["missing_feed_s"] = None
    assert parse_scenario(with_none).config_hash() == off.config_hash() != on.config_hash()
    assert supervisor_settings(off).missing_feed_ns is None
    assert supervisor_settings(on).missing_feed_ns == 2400 * 10**9


def test_it_refuses_what_it_was_not_tested_with() -> None:
    a = raw()
    del a["environment"]["replay"]["access"]
    with pytest.raises(ValueError, match="access"):
        parse_scenario(a)
    b = raw("per_pass")
    b["supervisor"]["per_pass"]["early_warmup"] = "now"
    with pytest.raises(ValueError, match="early_warmup"):
        parse_scenario(b)
    c = raw()
    c["operations"]["algorithm"] = "rule_b4"
    with pytest.raises(ValueError, match="rule_b4"):
        parse_scenario(c)
    d = raw(on=False)
    d["environment"]["radiation_belt"] = {"wider_zone": "alarm"}
    with pytest.raises(ValueError, match="missing_feed_s"):
        parse_scenario(d)


def test_in_the_simulator_only_the_spacecraft_without_readings_acts() -> None:
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    c = raw()
    c["time"]["duration_s"] = 3 * 3600
    c["faults"] = [{"fault_id": "F1", "type": "forecast_outage", "spacecraft": ["sc01"],
                    "start_s": 3600.0, "cause": "test", "observability": "effects_only",
                    "consequences": "test"}]  # fmt: skip
    cfg = parse_scenario(c)
    assert isinstance(cfg, NominalOperationsScenario)
    run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog(), keep_trace=False)
    acted = {}
    for a, agent in run.agents.items():
        assert agent._sup is not None
        acted[a] = [t for t, _, _, why in agent._sup.history if why == "no_new_reading"]
    assert all(not v for a, v in acted.items() if a != "sc01")
    first = min(acted["sc01"]) / 1e9
    assert 3600 + 2400 - 300 <= first < 3 * 3600  # one reading every 5 min


def test_the_marks_of_the_check_follow_from_its_tables() -> None:
    results = Path(__file__).resolve().parents[2] / "docs" / "results"

    def table(name: str) -> list[dict[str, str]]:
        with (results / name).open(newline="") as f:
            return list(csv.DictReader(f))

    rows, runs = table("feed_watch_option.csv"), table("feed_watch_option_full.csv")
    meta = json.loads((results / "feed_watch_option_meta.json").read_text())
    assert fo.judge(rows, runs) == meta["marks"] == dict.fromkeys("ABDU", True)
    assert meta["git_dirty"] is False
    assert sum(int(r["steps"]) for r in rows) == meta["steps_compared"]
    assert {r["storm"] for r in rows} == {*fo.fw.BUILD, *fo.fw.test_storms()}
    assert len(runs) == 16
    worse = [{**r, "danger_observed_s": "10"} for r in runs]
    assert fo.judge(rows, [*worse[:1], *runs[1:]])["D"] is (worse[0]["option"] == "False")
