"""The two-minute check for readers (scripts/experiments/quick_check.py), without its runs."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from astramesh.core.config import parse_scenario

EXPERIMENTS = Path(__file__).resolve().parents[2] / "scripts/experiments"


@pytest.fixture
def qc(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(sys, "path", [str(EXPERIMENTS), *sys.path])
    spec = importlib.util.spec_from_file_location("quick_check", EXPERIMENTS / "quick_check.py")
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_recorded_rows_belong_to_the_configurations_it_runs(qc: Any) -> None:
    rows = qc.recorded()
    assert set(rows) == {(s, m) for s in qc.SCENARIOS for m in qc.METHODS}
    for (scenario, method), row in rows.items():
        cfg = parse_scenario(qc.fc.scenario_config(scenario, method, qc.SEED, qc.HOURS))
        assert cfg.config_hash() == row["config_hash"]


def test_reports_equal_runs_and_every_kind_of_difference(
    qc: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = qc.recorded()

    def replayed(job: tuple[str, str, int, float]) -> dict[str, Any]:
        row = dict(rows[job[0], job[1]])
        del row["retention"]
        return {**row, "utility": int(row["utility"]), "wall_s": -1.0}

    monkeypatch.setattr(qc.fc, "run_one", replayed)
    assert qc.main() == 0
    out = capsys.readouterr().out
    assert "6 of 6 runs equal" in out
    assert "DIFFERENT" not in out

    def changed(job: tuple[str, str, int, float]) -> dict[str, Any]:
        got = replayed(job)
        if job[:2] == ("S01", "rule_b4"):
            got["utility"] = 143
        return got

    monkeypatch.setattr(qc.fc, "run_one", changed)
    assert qc.main() == 1
    out = capsys.readouterr().out
    assert "utility: 143 here, 144 recorded" in out
    assert "5 of 6 runs equal" in out

    row = rows["S00", "static_b0"]
    assert qc.differences({k: v for k, v in row.items() if k != "bytes_sent"}, row) == [
        f"bytes_sent: None here, {row['bytes_sent']} recorded"
    ]
    assert qc.differences({**row, "new": 1}, row) == ["new: 1 here, None recorded"]
