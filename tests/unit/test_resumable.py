"""Resumable experiment runs (DL-149): finished jobs are kept across an interruption, and
reused only for the same script, commit and lockfile, from a clean tree."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROV = {"commit": "c1", "script_sha256": "s1", "lockfile_sha256": "l1"}
JOBS = (("a", 1), ("b", 2), ("c", 3))


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "resumable", ROOT / "scripts" / "experiments" / "resumable.py"
    )
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules["resumable"] = m
    spec.loader.exec_module(m)
    return m


R = _load()


def _double(job: tuple[str, int]) -> dict[str, Any]:
    return {"name": job[0], "value": 2 * job[1], "pair": job}


def _fails_on_c(job: tuple[str, int]) -> dict[str, Any]:
    if job[0] == "c":
        raise RuntimeError("stopped")
    return _double(job)


def _run(fn: Any, out: Path, prov: dict[str, Any] | None) -> dict[tuple[str, int], Any]:
    return {j: (r, reused) for j, r, reused in R.run_jobs(fn, JOBS, out, 1, prov)}


def test_finished_jobs_survive_an_interruption(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="stopped"):
        _run(_fails_on_c, tmp_path, PROV)
    got = _run(_double, tmp_path, PROV)
    assert {j: r for j, (r, _) in got.items()} == {j: _double(j) for j in JOBS}
    assert {j[0]: reused for j, (_, reused) in got.items()} == {"a": True, "b": True, "c": False}


@pytest.mark.parametrize("field", ["commit", "script_sha256", "lockfile_sha256"])
def test_other_provenance_is_not_reused(tmp_path: Path, field: str) -> None:
    _run(_double, tmp_path, PROV)
    assert not any(reused for _, reused in _run(_double, tmp_path, {**PROV, field: "x"}).values())


def test_dirty_tree_neither_saves_nor_reuses(tmp_path: Path) -> None:
    _run(_double, tmp_path, None)
    assert not list((tmp_path / "partial").glob("*.pkl"))
    _run(_double, tmp_path, PROV)
    assert not any(reused for _, reused in _run(_double, tmp_path, None).values())


def test_truncated_file_is_run_again(tmp_path: Path) -> None:
    _run(_double, tmp_path, PROV)
    for f in (tmp_path / "partial").glob("*.pkl"):
        f.write_bytes(f.read_bytes()[:10])
    got = _run(_double, tmp_path, PROV)
    assert all(r == _double(j) and not reused for j, (r, reused) in got.items())


def test_provenance_is_none_for_a_dirty_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(R, "git_state", lambda _: {"commit": "c1", "dirty": True})
    assert R.provenance(ROOT, Path(__file__)) is None
    monkeypatch.setattr(R, "git_state", lambda _: {"commit": "c1", "dirty": False})
    got = R.provenance(ROOT, Path(__file__))
    assert got is not None
    assert set(got) == set(PROV)
