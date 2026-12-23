"""Report figures (DL-125): every figure draws from committed files into a temporary folder,
with a generated README, and reads only docs/results and configs/data."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _mod() -> ModuleType:
    path = ROOT / "scripts/figures/make_figures.py"
    spec = importlib.util.spec_from_file_location("make_figures", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m  # dataclasses look their module up while the class is built
    spec.loader.exec_module(m)
    return m


def test_sources_exist_and_are_committed_result_or_series_files() -> None:
    m = _mod()
    assert len(m.FIGURES) == 9
    for f in m.FIGURES:
        assert f.sources
        for s in f.sources:
            assert not Path(s).is_absolute()
            assert s.startswith(("docs/results/", "configs/data/")), s
            assert (ROOT / s).is_file(), s


def test_names_unique_and_captions_label_data() -> None:
    m = _mod()
    names = [f.name for f in m.FIGURES]
    assert len(names) == len(set(names))
    assert all(n.endswith(".png") for n in names)
    for f in m.FIGURES:  # spec §19: say what is simulated and what is measured
        assert "simulated" in f.caption.lower() or "measured" in f.caption.lower(), f.name


def test_main_writes_every_figure_and_readme(tmp_path: Path) -> None:
    m = _mod()
    m.main(["--out", str(tmp_path)])
    for f in m.FIGURES:
        png = tmp_path / f.name
        assert png.is_file()
        assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    readme = (tmp_path / "README.md").read_text()
    assert "uv run python scripts/figures/make_figures.py" in readme
    for f in m.FIGURES:
        assert f"]({f.name})" in readme
        for s in f.sources:
            assert f"`{s}`" in readme


# ---- F2 - F7 from the rerun (DL-159) ---------------------------------------------------------
RESULTS = ROOT / "docs" / "results"
STAGE_2 = {"heldout_runs.csv", "ablation_runs.csv"}


def _rerun(root: Path, m: ModuleType, *, stage_1_only: bool, **meta: Any) -> Path:
    """Synthetic: the recorded files with a rerun beside them that repeats the recorded values,
    except one B4 count of F7. After stage 1 the B3 rows of F2 and F3 are withdrawn."""
    results = root / "docs" / "results"
    folder = results / "rerun_current"
    folder.mkdir(parents=True)
    withdrawn = {}
    for rel, runs in m.CURRENT.items():
        name = Path(rel).name
        (results / name).write_bytes((RESULTS / name).read_bytes())
        if runs is None:
            (folder / name).write_bytes((RESULTS / name).read_bytes())
            continue
        (results / runs).write_bytes((RESULTS / runs).read_bytes())
        rows = m.read_csv(results, name)
        if stage_1_only and runs in STAGE_2:
            withdrawn[runs] = [["jul18_2023", "cbba_b3_timeout", "no_lookahead", "1"]
                               if runs == "ablation_runs.csv" else
                               ["20240606", "cbba_b3_timeout", "no_lookahead", "1"]]  # fmt: skip
            rows = [r for r in rows if r["planner"] == "rule_b4"]
        if name == "resync_pairs.csv":
            rows[0]["b4_lost_available"] = "300"
        with (folder / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    sha = {n: hashlib.sha256((results / n).read_bytes()).hexdigest()
           for n in m.CURRENT.values() if n}  # fmt: skip
    (folder / "rerun_current_meta.json").write_text(json.dumps(
        {"git_dirty": False, "preview": False, "recorded_sha256": sha, "withdrawn": withdrawn,
         **meta}))  # fmt: skip
    return root


def test_current_figures_read_the_rerun(tmp_path: Path) -> None:
    m = _mod()
    root = _rerun(tmp_path / "root", m, stage_1_only=False)
    names = [f.name for f in m.FIGURES if f.name[:2] in ("f2", "f3", "f4", "f5", "f6", "f7")]
    out = m.make_current(tmp_path / "out", root)
    assert [p.name for p in out] == [*names, "README.md"]
    readme = (tmp_path / "out" / "README.md").read_text()
    assert "`docs/results/rerun_current/resync_pairs.csv`" in readme
    assert "`docs/results/resync_pairs.csv`" not in readme
    # unchanged values draw the recorded figure; F7 has one changed count
    m.make(tmp_path / "recorded")
    same = {n: (tmp_path / "out" / n).read_bytes() == (tmp_path / "recorded" / n).read_bytes()
            for n in names}  # fmt: skip
    assert {n for n, x in same.items() if not x} == {"f7_resync_lost.png"}


def test_current_figures_wait_for_all_their_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    m = _mod()
    root = _rerun(tmp_path / "root", m, stage_1_only=True)
    out = m.make_current(tmp_path / "out", root)
    assert [p.name[:2] for p in out[:-1]] == ["f4", "f5", "f6", "f7"]
    said = capsys.readouterr().out
    assert "skipped f2_heldout_retention.png" in said
    assert "skipped f3_ablations.png" in said


def test_current_figures_need_a_recorded_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = _mod()
    with pytest.raises(SystemExit, match="no recorded rerun"):
        m.make_current(tmp_path / "out", tmp_path)
    root = _rerun(tmp_path / "root", m, stage_1_only=False, preview=True)
    with pytest.raises(ValueError, match="not a recorded rerun"):
        m.make_current(tmp_path / "out", root)
    monkeypatch.setattr(m, "make_current", lambda out: pytest.fail("would replace the figures"))
    with pytest.raises(SystemExit, match="does not replace"):
        m.main(["--current", "--out", str(ROOT / "docs" / "figures")])


def test_a_point_outside_fixed_axes_is_noticed() -> None:
    m = _mod()
    fig, (ax,) = m._new(2.0)
    ax.plot([0, 1], [0.8, 0.85])
    ax.axhline(5.0)
    ax.set_ylim(0.75, 0.9)
    assert not m.outside_axes(fig)
    ax.plot([0], [0.7])
    ax.set_ylim(0.75, 0.9)
    assert m.outside_axes(fig)
