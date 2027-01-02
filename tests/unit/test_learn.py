"""The model that learns from new storms (DL-276): nothing is lost on disk, a storm is used only
when its data are complete, and it is judged before it is learned from."""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("h5py")
pytest.importorskip("sklearn")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "live"))
import learn  # type: ignore[import-not-found,unused-ignore]  # noqa: E402

NOW = dt.datetime(2027, 3, 1, tzinfo=dt.UTC)
STORM = {"storm": "20270110", "closed": True, "peak_pfu": 50.0}


def made_up(n: int, seed: int) -> Any:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, len(learn.em.FEATURES))).astype(np.float32)
    x[:, learn.em.FEATURES.index("log_flux_10")] = 1.5
    x[rng.random(x.shape) < 0.01] = np.nan
    return x, np.nan_to_num(x[:, 0]) + 0.3 * rng.normal(size=n) > 0.5


def test_samples_come_back_exactly(tmp_path: Path) -> None:
    x, y = made_up(1003, 1)
    learn.pack(tmp_path / "a.npz", (x, y))
    a, b = learn.unpack(tmp_path / "a.npz")
    assert a.dtype == np.float32
    assert np.array_equal(a, x, equal_nan=True)
    assert np.array_equal(b, y)


def test_the_loss_is_that_of_the_chances() -> None:
    class Fixed:
        def chance(self, x: Any) -> Any:
            return np.array([0.9, 0.2])

    got = learn.loss(Fixed(), (np.zeros((2, 1)), np.array([True, False])))
    assert got == pytest.approx(-(np.log(0.9) + np.log(0.8)) / 2)


def test_a_storm_waits_for_the_indices_of_nasa() -> None:
    full = {"sym_h_nt": np.zeros(100), "ae_nt": np.r_[np.zeros(60), np.full(40, np.nan)]}
    learn.ready(full)
    for name, have in (("sym_h_nt", 90), ("ae_nt", 40)):
        with pytest.raises(learn.NotYet, match=name):
            learn.ready({**full, name: np.r_[np.zeros(have), np.full(100 - have, np.nan)]})


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    learn.pack(tmp_path / "samples" / "old.npz", made_up(4000, 2))
    learn.learn([made_up(4000, 2)]).save(tmp_path / "model.json")
    learn.save(tmp_path / "history.csv", [], learn.FIELDS)
    learn.save(tmp_path / "files.csv", [], ("storm", "file", "sha256"))
    monkeypatch.setattr(learn.em, "frozen", lambda: learn.em.Forest.load(tmp_path / "model.json"))
    monkeypatch.setattr(learn.em, "training", lambda d: d["own"])
    monkeypatch.setattr(learn.lt, "storms", lambda log: [STORM, {**STORM, "storm": "20270220",
                                                                 "closed": False}])  # fmt: skip
    return tmp_path


def test_nothing_changes_while_the_data_are_not_complete(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def gather(*_: Any) -> Any:
        raise learn.NotYet("not in the archive")

    monkeypatch.setattr(learn, "gather", gather)
    before = {p: p.read_bytes() for p in state.rglob("*") if p.is_file()}
    assert learn.update(state, state, NOW) == 0
    assert before == {p: p.read_bytes() for p in state.rglob("*") if p.is_file()}


def test_a_storm_is_judged_first_and_then_learned_from_once(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own, judged_with = made_up(3000, 3), []
    before = (state / "model.json").read_bytes()

    def counts(sats: Any, first: Any, current: Any) -> Any:
        assert not (state / "samples" / "20270110.npz").exists()
        judged_with.append(np.array_equal(current.value, first.value))
        return [{"rule": j, "limit_pfu": 10.0, "time_s": 100.0, "cleared_s": 50.0,
                 "danger_s": 3600.0, "open_s": 0.0} for j in learn.JUDGES]  # fmt: skip

    monkeypatch.setattr(learn, "counts", counts)
    monkeypatch.setattr(learn, "gather", lambda *_: ([{"own": own}], [
        {"storm": "20270110", "file": "x.nc", "sha256": "0"}]))  # fmt: skip
    assert learn.update(state, state, NOW) == 1
    (row,) = learn.history(state)
    assert judged_with == [True]
    assert (row["version"], row["storm"], row["samples"]) == ("1", "20270110", "3000")
    assert (state / "model.json").read_bytes() != before
    assert row["model_sha256"] == learn.sha256(state / "model.json")
    assert "20270110" in (state / "README.md").read_text()
    assert "did not make the model better" in (state / "README.md").read_text()
    assert learn.update(state, state, NOW) == 0


def test_the_weekly_job_never_writes_to_the_live_trial() -> None:
    path = ROOT / ".github/workflows/learn.yml"
    text = path.read_text()
    assert "HEAD:learned-model" in text
    assert "HEAD:live-trial" not in text
    assert "HEAD:main" not in text


def test_a_silent_archive_is_not_a_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(code: int) -> Any:
        def opened(url: str, timeout: float) -> Any:
            raise learn.urllib.error.HTTPError(url, code, "", None, None)  # type: ignore[arg-type,unused-ignore]

        return opened

    for code, kind in ((404, learn.NotYet), (503, learn.Busy)):
        monkeypatch.setattr(learn.urllib.request, "urlopen", fails(code))
        with pytest.raises(kind):
            learn.get("https://example.org/x", tmp_path / "x")
    assert not issubclass(learn.Busy, learn.NotYet)


def test_the_marks_follow_from_the_published_tables() -> None:
    folder = ROOT / "docs" / "results"

    def table(name: str) -> Any:
        with (folder / name).open(newline="") as f:
            return list(csv.DictReader(f))

    rows = table("learning_rehearsal.csv")
    for r in rows:
        r.update({k: float(v) for k, v in r.items() if k.endswith("_s") or k == "limit_pfu"})
    got = learn.read(rows, table("learning_storms.csv"))
    meta = json.loads((folder / "learning_rehearsal_meta.json").read_text())
    assert got["marks"] == meta["marks"] == {"A": True, "B": False, "T": True}
    assert got["storms_better"] == "5 of 13"
    assert learn.same_as_recorded(rows) == []
    assert not meta["git_dirty"]
    page = (folder / "LEARNING_MODEL.md").read_text()
    gain = got["loss_current_minus_first"]
    text = f"{gain['mean']:+.4f} [{gain['ci_lo']:+.4f}, {gain['ci_hi']:+.4f}]".replace(
        "-", "\u2212"
    )
    assert text in page
