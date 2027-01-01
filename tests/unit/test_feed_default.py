"""Version 2 of the configuration: a missing feed is an alarm unless said otherwise (DL-268)."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import feed_default as fd  # type: ignore[import-not-found,unused-ignore]
import feed_watch_option as fo  # type: ignore[import-not-found,unused-ignore]

from astramesh.core.config import NominalOperationsScenario, load_scenario, parse_scenario

ROOT = Path(__file__).resolve().parents[2]


def raw(arm: str = "per_pass", on: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = fd.config("cbba_b3_timeout", "20120305", arm, None, 0, on)
    return out


def parsed(r: dict[str, Any]) -> NominalOperationsScenario:
    cfg = parse_scenario(r)
    assert isinstance(cfg, NominalOperationsScenario)
    return cfg


@pytest.mark.parametrize("arm", ["baseline", "per_pass"])
def test_version_2_has_it_and_version_1_has_not(arm: str) -> None:
    r = raw(arm)
    before = repr(r)
    assert parsed(r).supervisor.missing_feed_s == 2400 == fo.WAIT_S
    assert repr(r) == before  # the input is not changed
    old = fo.config("20120305", arm, None, 0, False)
    assert old["schema_version"] == 1
    assert parsed(old).supervisor.missing_feed_s is None
    assert "missing_feed_s" not in parsed(old).canonical_dict()["supervisor"]


@pytest.mark.parametrize("on", [True, False])
def test_what_a_run_writes_down_reads_back_the_same(on: bool) -> None:
    cfg = parsed(raw(on=on))
    again = parsed(cfg.canonical_dict())
    assert again == cfg
    assert again.config_hash() == cfg.config_hash()
    assert cfg.config_hash() != parsed(raw(on=not on)).config_hash()


def test_what_was_not_tested_has_to_be_said() -> None:
    def no_access(r: dict[str, Any]) -> None:
        del r["environment"]["replay"]["access"]

    def no_zone(r: dict[str, Any]) -> None:
        del r["environment"]["radiation_belt"]

    def b4(r: dict[str, Any]) -> None:
        r["operations"]["algorithm"] = "rule_b4"

    def handover(r: dict[str, Any]) -> None:
        r["agents"]["handover"] = {}

    def early(r: dict[str, Any]) -> None:
        r["supervisor"]["per_pass"]["early_warmup"] = "edge"

    for change, word in ((no_access, "access"), (no_zone, "wider_zone"), (b4, "rule_b4"),
                         (handover, "handover"), (early, "early_warmup")):  # fmt: skip
        r = raw()
        change(r)
        with pytest.raises(ValueError, match=f"not tested with: .*{word}"):
            parse_scenario(r)
    r = raw("baseline", on=False)
    b4(r)
    assert parsed(r).supervisor.missing_feed_s is None


def test_without_a_storm_replay_version_2_adds_nothing() -> None:
    r = yaml.safe_load((ROOT / "configs/experiments/nominal_ops_b3_24h.yaml").read_text())
    r["schema_version"] = 2
    assert parsed(r).supervisor.missing_feed_s is None


def test_the_ready_storm_configuration_uses_it() -> None:
    cfg = load_scenario(ROOT / "configs/experiments/storm_mar_2024.yaml")
    assert isinstance(cfg, NominalOperationsScenario)
    assert cfg.schema_version == 2
    assert cfg.supervisor.missing_feed_s == 2400
    assert cfg.environment is not None
    assert cfg.environment.replay is not None
    assert cfg.environment.replay.series_file is not None
    series = ROOT / cfg.environment.replay.series_file
    assert hashlib.sha256(series.read_bytes()).hexdigest() == cfg.environment.replay.series_sha256


def test_the_marks_can_fail() -> None:
    base = {"storm": "s", "planner": "p", "steps": 1000, "on_but_should_be_off": 0,
            "off_but_could_be_on": 0, "danger_observed_s": 0, "observed_while_off_s": 0,
            "utility": 500, "quiet": 1000}  # fmt: skip
    runs = [{**base, "outage": k, "option": o} for k in ("none", "outage") for o in (True, False)]
    assert fd.judge(runs) == dict.fromkeys("PDN", True)
    for field, value, mark in (("off_but_could_be_on", 2, "P"), ("danger_observed_s", 10, "D"),
                               ("utility", 479, "N")):  # fmt: skip
        assert fd.judge([{**runs[0], field: value}, *runs[1:]])[mark] is False


def test_the_marks_follow_from_the_recorded_table() -> None:
    results = ROOT / "docs" / "results"
    with (results / "feed_default.csv").open(newline="") as f:
        runs = list(csv.DictReader(f))
    meta = json.loads((results / "feed_default_meta.json").read_text())
    assert fd.judge(runs) == meta["marks"] == dict.fromkeys("PDN", True)
    assert meta["git_dirty"] is False
    assert {(r["storm"], r["arm"], r["planner"], r["outage"], r["option"]) for r in runs} == {
        (*c, p, k, o)
        for c in fd.CASES for p in fd.PLANNERS
        for k in ("none", "outage") for o in ("True", "False")
    }  # fmt: skip
    gone = [int(r["danger_observed_s"]) for r in runs
            if r["outage"] == "outage" and r["option"] == "False"]  # fmt: skip
    assert (min(gone), max(gone)) == (690, 730)
