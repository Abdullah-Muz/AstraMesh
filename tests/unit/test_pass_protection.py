"""Per-pass protection study (DL-170): configurations, limits of the option and the verdict."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from astramesh.core.config import ConfigError, parse_scenario

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts/experiments"


def _mod() -> Any:
    sys.path.insert(0, str(SCRIPTS))
    try:
        path = SCRIPTS / "pass_protection_comparison.py"
        spec = importlib.util.spec_from_file_location("pass_protection_comparison", path)
        assert spec is not None
        assert spec.loader is not None
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(SCRIPTS))
    return m


def test_only_the_option_differs_and_absent_keeps_the_hash() -> None:
    m = _mod()
    base = m.config(("20241007", "cbba_b3_timeout", "baseline"))
    cand = m.config(("20241007", "cbba_b3_timeout", "per_pass"))
    base["scenario_id"] = cand["scenario_id"]
    absent = parse_scenario(base).config_hash()
    assert parse_scenario(cand).config_hash() != absent
    del cand["supervisor"]["per_pass"]
    assert parse_scenario(cand).config_hash() == absent
    cand["supervisor"]["per_pass"] = None
    assert parse_scenario(cand).config_hash() == absent
    kinds = [v[0] for v in m.storms().values()]
    assert (kinds.count("new"), kinds.count("seen")) == (7, 6)


def test_option_is_refused_where_it_was_not_built_for() -> None:
    m = _mod()
    for change in ("b4", "no_access", "handover", "grid"):
        raw = m.config(("20241007", "cbba_b3_timeout", "per_pass"))
        if change == "b4":
            raw["operations"]["algorithm"] = "rule_b4"
        elif change == "no_access":
            raw["environment"]["replay"]["access"] = None
        elif change == "handover":
            raw["agents"]["handover"] = {"threshold_ratio": 0.9, "lead_time_s": 1800.0}
        else:
            raw["supervisor"]["per_pass"] = {"guard_s": 125.0}
        with pytest.raises(ConfigError):
            parse_scenario(raw)


@pytest.mark.parametrize(
    ("gain", "stress", "better"), [(60, 0, True), (0, 0, False), (60, 10, False)]
)
def test_verdict_needs_both_rules(gain: int, stress: int, better: bool) -> None:
    m = _mod()
    rows = []
    for i, st in enumerate(m.storms()):
        for pl in m.PLANNERS:
            for arm in m.ARMS:
                pp = arm == "per_pass"
                u = {"quiet": 1000, "baseline": 800, "per_pass": 800 + gain + (i % 3) * (gain > 0)}
                rows.append({
                    "storm": st, "planner": pl, "arm": arm, "utility": u[arm],
                    "utility_dup_charged": u[arm], "n_duplicates": 0,
                    "protected_s": json.dumps({"sc00": 400.0 if pp else 1000.0}),
                    "unprotected_hazard_s": json.dumps({"sc00": 20.0}),
                    "clear_s": json.dumps({"sc00": 600.0 if pp else 0.0}),
                    "clear_hazard_s": json.dumps({"sc00": 0.0}),
                    "clear_stress_s": json.dumps({"sc00": float(stress if pp else 0)}),
                    "protective_entries": json.dumps({"sc00": 1}),
                    "payload_steps_in_protected_modes": 0,
                })  # fmt: skip
    _, res = m.summarize(rows)
    assert res["verdict"]["better_than_baseline"] is better
    assert res["verdict"]["E1_alarm_time_equal"]
