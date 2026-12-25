"""Report figures (DL-125): every figure draws from committed files into a temporary folder,
with a generated README, and reads only docs/results and configs/data."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import matplotlib as mpl
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _mod(name: str = "make_figures") -> ModuleType:
    path = ROOT / f"scripts/figures/{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m  # dataclasses look their module up while the class is built
    sys.path.insert(0, str(path.parent))  # it imports paper_style.py
    try:
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(path.parent))
    return m


def test_sources_exist_and_are_committed_result_or_series_files() -> None:
    m = _mod()
    assert len(m.FIGURES) == 12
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


def test_f10_shows_every_fault_scenario_and_its_caption_counts_the_intervals() -> None:
    m = _mod()
    rows = m.read_csv(ROOT, m.F10_SRC)
    assert set(m.F10_SCENARIOS) == {r["scenario"] for r in rows} - {"S00"}  # none left out
    shown = [r for r in rows if r["scenario"] != "S00" and r["method"] in m.F10_PLANNERS]
    assert len(shown) == 27
    assert sum(float(r["retention_ci95_hi"]) > 1.0 for r in shown) == 3  # "three of them"
    assert max(float(r["retention_mean"]) for r in shown) == 1.0
    added = [float(r["n_duplicates_mean"]) for r in shown
             if r["scenario"] in ("S04", "S05") and r["method"] != "static_b0"]  # fmt: skip
    assert (round(min(added)), round(max(added))) == (6, 33)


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


def test_current_captions_say_what_the_current_data_show() -> None:
    m = _mod()
    spec = {f.name[:2]: f for f in m.FIGURES}
    folder = ROOT / "docs" / "results" / "rerun_current"
    for f in m.FIGURES:
        assert (m.current_caption(f) != f.caption) == (f.name in m.CURRENT_CAPTIONS)
    changed = replace(spec["f4"], caption="another text")
    with pytest.raises(ValueError, match="no longer says"):
        m.current_caption(changed)

    # F4: only H 1200 s with D 600 s differs from "one value per margin"
    extra: dict[str, set[float]] = {}
    for r in m.read_csv(folder, "protection_tuning_summary.csv"):
        if r["arm"] != "baseline":
            _, h, d, margin = r["arm"].split(":")
            key = "1200:600" if (h, d) == ("1200", "600") else margin
            extra.setdefault(key, set()).add(float(r["max_extra_unprotected_s"]))
    assert extra["1200:600"] == {0.0}
    assert extra["ratio_0.9"] == {70.0}
    assert extra["q90"] == {0.0}

    # F3: the only two gains above zero, and the interval that ends at zero
    low = {(r["planner"], r["ablation"]): (float(r["ci_lo"]), float(r["ci_hi"]))
           for r in m.read_csv(folder, "ablation_summary.csv") if r.get("ci_lo")}  # fmt: skip
    assert {k for k, (lo, _) in low.items() if lo > 0} == {
        ("cbba_b3_timeout", "no_lookahead"), ("cbba_b3_timeout", "no_forecast")}  # fmt: skip
    assert round(low["rule_b4", "no_reconciliation"][1], 6) == 0

    # F7: the axis is still broken for one storm, and spread duplicates are as the caption says
    pairs = m.read_csv(folder, "resync_pairs.csv")
    two = next(r for r in pairs if (r["storm"], r["arm"]) == ("2000km", "baseline"))
    assert (two["b4_duplicates"], two["resync_duplicates"]) == ("15", "111")


def test_a_point_outside_fixed_axes_is_noticed() -> None:
    m = _mod()
    fig, (ax,) = m.ps.new(2.0)
    ax.plot([0, 1], [0.8, 0.85])
    ax.axhline(5.0)
    ax.set_ylim(0.75, 0.9)
    assert not m.outside_axes(fig)
    ax.plot([0], [0.7])
    ax.set_ylim(0.75, 0.9)
    assert m.outside_axes(fig)


def test_an_interval_outside_fixed_axes_is_noticed() -> None:
    m = _mod()
    fig, (ax,) = m.ps.new(2.0)
    ax.errorbar([0, 1], [0.8, 0.85], yerr=[[0.01, 0.01], [0.01, 0.2]])
    assert not m.outside_axes(fig)
    ax.set_ylim(0.75, 0.9)
    assert m.outside_axes(fig)


# ---- the style ----------------------------------------------------------------------------------
@pytest.mark.parametrize("k", range(10))
def test_no_text_is_covered_cut_or_too_small(k: int) -> None:
    m = _mod()
    fig = m.FIGURES[k].draw(ROOT)
    assert fig.get_figwidth() == 7.0
    assert m.ps.problems(fig) == []
    assert not m.outside_axes(fig)


def test_the_diagrams_are_clean_and_committed() -> None:
    d = _mod("make_diagrams")
    readme = (ROOT / "README.md").read_text()
    for name, draw in d.DIAGRAMS.items():
        assert d.ps.problems(draw()) == []
        assert (ROOT / "docs" / "figures" / name).is_file()
        assert f"](docs/figures/{name})" in readme


def test_the_text_check_finds_each_kind_of_fault() -> None:
    ps = _mod().ps
    fig, (ax,) = ps.new(2.0)
    ax.plot([0, 1], [0, 1])
    assert ps.problems(fig) == []
    ax.text(0.5, 0.5, "on the line")
    ax.text(0.2, 0.7, "twice")
    ax.text(0.2, 0.7, "TWICE")
    ax.text(0.7, 0.2, "tiny", fontsize=5)
    ax.text(3.0, 0.2, "far away").set_in_layout(False)
    found = "; ".join(ps.problems(fig))
    for part in ("'on the line' lies on a line", "'twice' overlaps 'TWICE'", "'tiny' is 5 pt",
                 "'far away' leaves the figure"):  # fmt: skip
        assert part in found


def test_drawing_leaves_the_global_settings_alone(tmp_path: Path) -> None:
    before = dict(mpl.rcParams)
    m = _mod()
    m.ps.save(m.draw_f2(ROOT), tmp_path / "f2.png", tmp_path / "pdf")
    assert dict(mpl.rcParams) == before


def test_pdf_embeds_truetype_fonts(tmp_path: Path) -> None:
    m = _mod()
    m.ps.save(m.draw_f2(ROOT), tmp_path / "f2.png", tmp_path / "pdf")
    pdf = (tmp_path / "pdf" / "f2.pdf").read_bytes()
    assert b"/FontFile2" in pdf
    assert b"/Type3" not in pdf


def test_a_planner_shares_its_colour_with_nothing_else() -> None:
    ps = _mod().ps
    planners = [s.colour for s in ps.PLANNERS.values()]
    assert len(set(planners)) == len(planners)
    others = {s.colour for group in (ps.ARMS.values(), ps.MODELS.values(), ps.STORMS)
              for s in group} | set(ps.MODES.values())  # fmt: skip
    assert not others & set(planners)


def test_labels_of_close_lines_are_moved_apart() -> None:
    ps = _mod().ps
    with ps.styled():
        fig, (ax,) = ps.new(2.0)
        ax.plot([0, 1], [0, 1])
        ps.end_labels(ax, [(0.50, "first", "k"), (0.51, "second", "k"), (0.52, "third", "k")])
    assert ps.problems(fig) == []


@pytest.mark.parametrize("longest", [178, 40])
def test_f7_breaks_its_axis_only_for_an_outlier_and_shows_every_bar_end(
    tmp_path: Path, longest: int
) -> None:
    m = _mod()
    rows = m.read_csv(ROOT, m.F7_SRC)
    if longest == 40:
        for r in rows:
            if r["storm"] == "20241007":
                for k in ("b4_lost_available", "b4_lost_available_split"):
                    r[k] = str(min(int(r[k]), 10))
    (tmp_path / m.F7_SRC).parent.mkdir(parents=True)
    with (tmp_path / m.F7_SRC).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    fig = m.draw_f7(tmp_path)
    assert len(fig.axes) == (2 if longest == 178 else 1)
    assert m.ps.problems(fig) == []
    views = [ax.get_xlim() for ax in fig.axes]
    ends = [p.get_x() + p.get_width() for p in fig.axes[0].patches]
    assert all(any(a <= x <= b for a, b in views) for x in ends)
    scales = [ax.get_window_extent().width / (b - a)
              for ax, (a, b) in zip(fig.axes, views, strict=True)]  # fmt: skip
    assert max(scales) == pytest.approx(min(scales), rel=1e-3)
