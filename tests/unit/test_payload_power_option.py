"""The payload power in the configuration and its check against the studied rule (DL-272)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import feed_watch as fw  # type: ignore[import-not-found,unused-ignore]
import payload_check as pc  # type: ignore[import-not-found,unused-ignore]
import payload_power_option as po  # type: ignore[import-not-found,unused-ignore]
import payload_power_recount as again  # type: ignore[import-not-found,unused-ignore]

from astramesh.agents.payload_power import CheckSettings, PowerSettings
from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.scenarios.nominal_operations import power_settings, supervisor_settings

STORM: Any = SimpleNamespace(name="20120305", onset_s=40_000)
S = 10**9


def raw(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = po.config(STORM, "two", po.outage_of("gone"), **kw)
    return out


def parsed(r: dict[str, Any]) -> NominalOperationsScenario:
    cfg = parse_scenario(r)
    assert isinstance(cfg, NominalOperationsScenario)
    return cfg


def test_the_values_are_those_that_were_tested() -> None:
    got = power_settings(parsed(raw()))
    c = pc.CANDIDATES[pc.CHOSEN]
    assert got == PowerSettings(10 * S, 4, 900 * S, CheckSettings(
        60 * c.every_min * S, 60 * S, c.need, 3600 * c.retry_h * S))  # fmt: skip
    cfg = parsed(raw()).supervisor.payload_power
    assert cfg is not None
    assert cfg.check is not None
    assert (cfg.check.missed_fraction, cfg.check.false_fraction) == pc.QUALITY["good"]
    assert supervisor_settings(parsed(raw())).payload_warmup_ns == 0  # the power warms it up


def test_it_is_off_by_default_and_leaves_no_trace_in_the_hash() -> None:
    cfg = parsed(raw(arm="baseline"))
    assert cfg.supervisor.payload_power is None
    assert "payload_power" not in cfg.canonical_dict()["supervisor"]
    assert power_settings(cfg) is None
    assert supervisor_settings(cfg).payload_warmup_ns == 900 * S
    assert parsed(parsed(raw()).canonical_dict()).config_hash() == parsed(raw()).config_hash()


def test_what_it_was_not_tested_with_is_refused() -> None:
    def per_pass(r: dict[str, Any]) -> None:
        r["supervisor"]["per_pass"] = None

    def zone(r: dict[str, Any]) -> None:
        r["environment"]["radiation_belt"]["wider_zone"] = "always"

    def planner(r: dict[str, Any]) -> None:
        r["operations"]["algorithm"] = "cbba_b3"

    def shadow(r: dict[str, Any]) -> None:
        r["supervisor"]["enabled"] = False

    def grid(r: dict[str, Any]) -> None:
        r["supervisor"]["payload_power"]["check"]["every_s"] = 15.0

    for change, word in ((per_pass, "per_pass"), (zone, "wider_zone"), (planner, "cbba_b3_timeout"),
                         (shadow, "enabled"), (grid, "every_s")):  # fmt: skip
        r = raw()
        change(r)
        with pytest.raises(ValueError, match=word):
            parse_scenario(r)


def test_the_faults_are_the_deaths_and_the_outage() -> None:
    got = {(f.type, *f.spacecraft): (f.start_s, f.end_s) for f in parsed(raw()).faults}
    assert got == {("forecast_outage", *po.tf.EVERY): (32_800, 32_800 + 86_400),
                   ("payload_degraded", "sc00"): (40_000, None),
                   ("payload_degraded", "sc03"): (40_000, None)}  # fmt: skip


def rows() -> list[dict[str, Any]]:
    names = [*fw.BUILD, *fw.test_storms()]
    return [
        {"storm": x, "dead": d, "feed": f, "arm": a, "quiet": 1000, "switch_ons": 9,
         "kept": {"option": 600, "unrepaired": 600, "conventional": 500}[a] + i % 3,
         "danger_powered_s": 100, "power_differs": 0, "ready_differs": 0, "steps": 10,
         "second_wait_in_danger": 0}
        for i, x in enumerate(names) for d, f in po.CASES
        for a in ("option", "unrepaired", "conventional")
    ]  # fmt: skip


def changed(what: dict[str, Any], storm: str, **to: Any) -> list[dict[str, Any]]:
    """The rows with ``to`` in the one that ``what`` and ``storm`` name."""
    out = [{**r, **to} if r["storm"] == storm and what.items() <= r.items() else r for r in rows()]
    assert out != rows()
    return out


def test_each_mark_can_fail_and_only_a_looks_at_the_building_storms() -> None:
    assert po.judge(rows()) == dict.fromkeys("AGDN", True)
    test, built = fw.test_storms()[0], fw.BUILD[0]
    joint = {"dead": "two", "feed": "gone", "arm": "option"}
    alone = {"dead": "none", "feed": "none", "arm": "option"}
    for what, to, mark in (
        (joint, {"power_differs": 1}, "A"), (alone, {"ready_differs": 1}, "A"),
        (joint, {"second_wait_in_danger": 1}, "A"),
        (joint, {"kept": 480}, "G"), (joint, {"danger_powered_s": 170}, "D"),
        (alone, {"kept": 570}, "N"),
    ):  # fmt: skip
        got = po.judge(changed(what, test, **to))
        assert [m for m, ok in got.items() if not ok] == [mark]
        assert all(po.judge(changed(what, built, **to)).values()) == (mark != "A")


def test_the_marks_of_the_simulations_can_fail() -> None:
    runs = [{"storm": s, "arm": a, "dead": d, "feed": f, "quiet": 1000,
             "possible": 550 if a == "conventional" else 600,
             "utility": 300 if a == "conventional" else 590, "observed_off_s": 0,
             "observed_in_danger_s": 0, "observations": 5, "observations_sha256": "x"}
            for s, a, d, f in po.FULL]  # fmt: skip
    assert po.judge_full(runs) == {"W": True, "C": True}
    i = next(i for i, r in enumerate(runs) if r["arm"] == "option" and r["dead"] == "two")
    for to, mark in (({"observed_off_s": 10}, "C"), ({"observed_in_danger_s": 10}, "C"),
                     ({"possible": 611}, "C"), ({"possible": 589}, "C"),
                     ({"utility": 550, "possible": 560}, "CW"),
                     ({"observations_sha256": "y"}, "W")):  # fmt: skip
        got = po.judge_full([*runs[:i], {**runs[i], **to}, *runs[i + 1 :]])
        assert sorted(m for m, ok in got.items() if not ok) == sorted(mark)


def test_recent_storms_are_known_while_a_job_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Both parts stopped at the first storm after 2017: only ``load`` knew the recent ones."""

    class Stop(Exception):
        pass

    def load(storm: str) -> None:
        assert storm in po.ps.storms(po.ps.SMALL)
        raise Stop

    monkeypatch.setattr(po, "load", load)
    with pytest.raises(Stop):
        po.one("20240508")
    with pytest.raises(Stop):
        po.full(("20240508", "option", "none", "none"))
    assert "20240508" not in po.ps.storms(po.ps.SMALL)


def test_the_marks_follow_from_the_recorded_tables() -> None:
    results = Path(__file__).resolve().parents[2] / "docs" / "results"

    def read(part: str) -> tuple[list[dict[str, str]], dict[str, Any]]:
        meta = json.loads((results / f"payload_power_{part}_meta.json").read_text())
        assert meta["git_dirty"] is False
        with (results / f"payload_power_{part}.csv").open(newline="") as f:
            return list(csv.DictReader(f)), meta

    replay, meta = read("replay")
    assert {r["storm"] for r in replay} == {*fw.BUILD, *fw.test_storms()}
    assert po.judge(replay) == meta["marks"] == {"A": True, "G": True, "D": False, "N": True}
    assert po.table(replay) == meta["table"]
    full, other = read("full")
    assert {(r["storm"], r["arm"], r["dead"], r["feed"]) for r in full} == set(po.FULL)
    assert po.judge_full(full) == other["marks"] == {"W": True, "C": True}
    assert again.main() == {**meta["marks"], **other["marks"]}


def test_the_mark_that_failed_failed_on_three_storms_without_a_dead_payload() -> None:
    results = Path(__file__).resolve().parents[2] / "docs" / "results"
    with (results / "payload_power_replay.csv").open(newline="") as f:
        at = {(r["storm"], r["dead"], r["feed"], r["arm"]): int(r["danger_powered_s"])
              for r in csv.DictReader(f)}  # fmt: skip
    over = {
        k[:3]: (at[*k[:3], "conventional"], at[*k[:3], "unrepaired"], s)
        for k, s in at.items()
        if k[0] in fw.test_storms() and k[3] == "option"
        and s - at[*k[:3], "conventional"] > po.MORE_S
    }  # fmt: skip
    assert over == {
        ("20150620", "none", "none"): (300, 600, 600),
        ("20250330", "none", "none"): (0, 120, 120),
        ("20011224", "none", "gone"): (0, 20570, 90),
    }
