"""``keep_trace=False`` (DL-195) saves memory and changes nothing but the trace."""

from __future__ import annotations

from pathlib import Path

import yaml

from astramesh.core.config import NominalOperationsScenario, parse_scenario
from astramesh.core.events import EventLog
from astramesh.core.rng import RandomStreams
from astramesh.scenarios.nominal_operations import OperationsRun, run_nominal_operations

CONFIG = Path(__file__).resolve().parents[2] / "configs/experiments/nominal_ops_b3_24h.yaml"


def _run(keep_trace: bool) -> tuple[OperationsRun, str]:
    raw = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw["time"]["duration_s"] = 7200
    raw["formation"]["n_spacecraft"] = 8  # 140 km long: the ends are out of range
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    log = EventLog()
    return run_nominal_operations(cfg, RandomStreams(1), log, keep_trace=keep_trace), log.sha256()


def test_summary_and_events_do_not_depend_on_the_trace() -> None:
    kept, h_kept = _run(True)
    left_out, h_left_out = _run(False)
    assert kept.trace
    assert not left_out.trace
    assert kept.summary == left_out.summary
    assert h_kept == h_left_out
    assert kept.summary["network"]["unreachable"] > 0
