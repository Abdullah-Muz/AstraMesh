"""B4 repair figure (DL-155, DL-162): drawn from a synthetic trace. No recorded trace exists yet."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOUR = 3600.0
EXIT_S = 60 * HOUR


def _mod() -> ModuleType:
    path = ROOT / "scripts/figures/make_b4_repair.py"
    sys.path.insert(0, str(path.parent))  # it imports paper_style.py
    try:
        spec = importlib.util.spec_from_file_location("make_b4_repair", path)
        assert spec is not None
        assert spec.loader is not None
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(path.parent))
    return m


def synthetic_trace() -> dict[str, Any]:
    """INVENTED NUMBERS, not a run: a task every 2 h, and one storm in which all four spacecraft
    enter protection together. B4 completes nothing afterwards; the other run resumes."""
    ids = ["sc00", "sc01", "sc02", "sc03"]
    changes = [(EXIT_S - 5 * HOUR, "NOMINAL", "STORM_WATCH"),
               (EXIT_S, "STORM_WATCH", "PROTECTIVE"),
               (EXIT_S + 20 * HOUR, "PROTECTIVE", "RECOVERY"),
               (EXIT_S + 21 * HOUR, "RECOVERY", "NOMINAL")]  # fmt: skip
    one = [{"t_s": t, "from": a, "to": b, "reason": "synthetic"} for t, a, b in changes]
    tasks = [{"t_s": 2 * HOUR * i, "priority": 1 + i % 3} for i in range(1, 96)]
    before = [c for c in tasks if c["t_s"] < EXIT_S]
    resumed = before + [c for c in tasks if c["t_s"] > EXIT_S + 21 * HOUR]
    runs = {name: {"utility": sum(int(c["priority"]) for c in done), "completed": done,
                   "transitions": {a: [dict(x) for x in one] for a in ids}}
            for name, done in (("b4", before), ("b4_provisional", resumed))}  # fmt: skip
    t = [900.0 * i for i in range(764)]
    flux = [2.0 + (400.0 if EXIT_S <= x < EXIT_S + 18 * HOUR else 0.0) for x in t]
    return {
        "synthetic": True, "git_commit": "0" * 40, "git_dirty": False,
        "epoch_utc": "2024-05-08T00:10:00+00:00", "duration_s": 8 * 24 * HOUR - 600.0,
        "spacecraft": ids, "tolerance_pfu": 100.0,
        "flux": {"t_s": t, "pfu": [None, *flux[1:]]}, "runs": runs,
    }  # fmt: skip


def test_the_moment_is_the_first_step_in_which_all_leave_together() -> None:
    m = _mod()
    tr = copy.deepcopy(synthetic_trace()["runs"]["b4"]["transitions"])
    assert m.joint_exit_s(tr) == EXIT_S
    # an earlier exit of one spacecraft alone does not count
    tr["sc02"].insert(0, {"t_s": 10.0, "from": "NOMINAL", "to": "SAFE", "reason": "synthetic"})
    assert m.joint_exit_s(tr) == EXIT_S
    tr["sc01"][1]["t_s"] += 10.0  # one step later
    with pytest.raises(ValueError, match="never leave"):
        m.joint_exit_s(tr)


def test_mode_spans_cover_the_run_without_empty_ones() -> None:
    m = _mod()
    tr = [{"t_s": 5.0, "to": "STORM_WATCH"}, {"t_s": 5.0, "to": "PROTECTIVE"}]
    assert m.mode_spans(tr, 9.0) == [(0.0, 5.0, "NOMINAL"), (5.0, 9.0, "PROTECTIVE")]


def test_figure_counts_what_each_run_completes_after_the_moment() -> None:
    m = _mod()
    trace = synthetic_trace()
    fig = m.draw(trace)
    labels = [t.get_text().replace("\n", " ") for t in fig.axes[2].texts if "point" in t.get_text()]
    b4, new = trace["runs"]["b4"], trace["runs"]["b4_provisional"]
    n = len(new["completed"]) - len(b4["completed"])
    assert labels == [
        f"B4 with provisional hand-on: {new['utility']} points, {n} tasks completed after the line",
        f"B4: {b4['utility']} points, 0 tasks completed after the line",
    ]
    assert [p for p in m.ps.problems(fig) if "SYNTHETIC" not in p] == []
    assert any(t.get_text() == "SYNTHETIC TEST DATA" for t in fig.texts)
    assert not any("SYNTHETIC" in t.get_text() for t in m.draw(trace | {"synthetic": False}).texts)


def test_runs_that_do_not_belong_together_are_refused() -> None:
    m = _mod()
    trace = synthetic_trace()
    trace["runs"]["b4"]["utility"] += 1
    with pytest.raises(ValueError, match="add up"):
        m.draw(trace)
    trace = synthetic_trace()
    trace["runs"]["b4"]["transitions"] = {a: [] for a in trace["spacecraft"]}
    with pytest.raises(ValueError, match="modes of the two runs differ"):
        m.draw(trace)
    trace = synthetic_trace()
    del trace["runs"]["b4"]
    with pytest.raises(ValueError, match="need exactly"):
        m.draw(trace)


def test_main_writes_a_png_but_nothing_unrecorded_into_docs(tmp_path: Path) -> None:
    m = _mod()
    trace = synthetic_trace()
    src, out = tmp_path / "trace.json", tmp_path / "b4.png"
    src.write_text(json.dumps(trace))
    m.main(["--trace", str(src), "--out", str(out)])
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    target = ROOT / "docs" / "figures" / "b4_repair_test.png"
    for bad in (trace, trace | {"synthetic": False, "git_dirty": True}):
        src.write_text(json.dumps(bad))
        with pytest.raises(SystemExit, match="clean commit"):
            m.main(["--trace", str(src), "--out", str(target)])
    assert not target.exists()
