"""Export for the B4 repair figure (DL-162): its two jobs belong to the recorded batch, a run that
differs from its recorded row is refused, and the flux keeps its times and gaps."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest

from astramesh.core.config import parse_scenario

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def m() -> ModuleType:
    path = ROOT / "scripts/experiments/b4_repair_trace.py"
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location("b4_repair_trace", path)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


def test_the_two_jobs_are_recorded_with_this_configuration(m: ModuleType) -> None:
    assert [j[3] for j in m.JOBS] == ["b4", "b4_provisional"]
    for job in m.JOBS:
        assert job in m.bp.jobs()
        assert parse_scenario(m.bp.config(job)).config_hash() == m.recorded(job)["config_hash"]


def test_a_job_without_a_recorded_row_is_refused(m: ModuleType) -> None:
    with pytest.raises(ValueError, match="0 recorded rows"):
        m.recorded(("may2024", "may2024", "P-B", "b4", 99))


def test_differences_name_the_column(m: ModuleType) -> None:
    want = {"utility": "372", "outputs_sha256": "aa"}
    assert m.differences({"utility": 372, "outputs_sha256": "aa"}, want) == []
    assert m.differences({"utility": 372, "outputs_sha256": "ab"}, want) == [
        "outputs_sha256: ab != recorded aa"
    ]


def test_flux_keeps_times_and_gaps_and_stops_at_the_end(m: ModuleType, tmp_path: Path) -> None:
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"record_start_utc": "1970-01-01T00:00:00Z", "step_s": 300,
                             "truth_flux_pfu": [1.0, 2.0, None, 4.0, 5.0]}))  # fmt: skip
    got = m.flux_records(300 * 10**9, 900 * 10**9, f)
    assert got == {"t_s": [0.0, 300.0, 600.0], "pfu": [2.0, None, 4.0]}


def test_the_committed_trace_is_that_of_the_recorded_runs(m: ModuleType) -> None:
    trace = json.loads((ROOT / "docs/results" / m.TRACE_FILE).read_text(encoding="utf-8"))
    for job in m.JOBS:
        run, want = trace["runs"][job[3]], m.recorded(job)
        assert m.differences({k: run[k] for k in ("utility", "config_hash", "outputs_sha256")},
                             want) == []  # fmt: skip
        assert len(run["completed"]) == int(want["n_completed"])
    assert trace["flux"] == m.flux_records(*_span(trace))


def _span(trace: dict[str, object]) -> tuple[int, int]:
    start = int(datetime.fromisoformat(str(trace["epoch_utc"])).timestamp()) * 10**9
    return start, start + int(float(str(trace["duration_s"])) * 1e9)
