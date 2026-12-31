"""The learned edge of the danger zone (DL-255): inputs, model and rule."""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import edge_model as em  # type: ignore[import-not-found,unused-ignore]  # noqa: E402
import edge_samples as es  # type: ignore[import-not-found,unused-ignore]  # noqa: E402
import recent_storms as rs  # type: ignore[import-not-found,unused-ignore]  # noqa: E402

from astramesh.forecast.replay import FORECASTS, StormSeries  # noqa: E402

RESULTS = ROOT / "docs" / "results"


def series(n: int = 400) -> StormSeries:
    x = np.arange(n, dtype=float)
    return StormSeries(0, 300 * 10**9, 600 * 10**9, 1 + x, dict.fromkeys(FORECASTS, x), -x, x)


def test_only_records_that_had_arrived_are_used() -> None:
    got = es.known(series(), np.array([599.0, 600.0, 899.0, 900.0 + 300 * 99]))
    assert np.isnan(got["sym"][0])  # nothing before the delay of 10 min
    assert got["sym"][1:].tolist() == [0.0, 0.0, -100.0]
    assert got["sym_1h"][3] == -12.0
    assert got["sym_3h"][3] == -36.0
    assert got["sym_min_6h"][3] == -100.0
    assert got["ae_1h"][3] == pytest.approx(np.arange(89, 101).mean())
    assert got["log_flux_max_12h"][3] == pytest.approx(np.log10(101))


def test_magnetic_local_time() -> None:
    noon = dt.datetime(2004, 3, 20, 12, tzinfo=dt.UTC).timestamp()
    t = np.full(3, noon)
    got = es.local_time(t, np.zeros(3), np.array([0.0, 90.0, -90.0]))
    assert got == pytest.approx([12.0, 18.0, 6.0], abs=0.6)


def test_storms_close_in_time_share_a_fold() -> None:
    fold = em.groups(sorted(es.old_storms()))
    assert len(fold) == 102
    assert set(fold.values()) == set(range(em.FOLDS))
    days = {s: dt.datetime.strptime(s, "%Y%m%d") for s in fold}
    names = sorted(fold)
    for a, b in pairwise(names):
        if (days[b] - days[a]).days <= em.APART_DAYS:
            assert fold[a] == fold[b]
    assert not set(names) & set(rs.storms())


def test_forest_repeats_the_library(tmp_path: Path) -> None:
    pytest.importorskip("sklearn")
    rng = np.random.default_rng(1)
    x = rng.normal(size=(4000, len(em.FEATURES))).astype(np.float32)
    y = x[:, 0] + 0.5 * x[:, 3] + rng.normal(size=4000) > 0.5
    model = em.fit(x, y)
    for name in ("m.json", "m.npz"):
        em.Forest.of(model).save(tmp_path / name)
        got = em.Forest.load(tmp_path / name).chance(x)
        assert got == pytest.approx(model.predict_proba(x)[:, 1], abs=1e-12)


def track(n: int = 60) -> dict[str, np.ndarray]:
    lam = np.linspace(20.0, 80.0, n)
    d = {k: np.zeros(n) for k in ("lat", "lon", "mlt", *es.KNOWN)}
    return {**d, "t": 16.0 * np.arange(n), "dipole": lam, "field": lam, "seen": np.full(n, 60.0),
            "satellite": np.full(n, "n15"), "log_flux": np.full(n, 2.0)}  # fmt: skip


def test_frozen_model_rises_with_latitude_and_flux() -> None:
    model, d = em.frozen(), track()
    pick = np.arange(60)
    p = em.chances(model.chance, d, d, pick)
    assert (np.diff(p) >= 0).all()
    assert p[0] == 0.0
    assert p[-1] == 1.0
    more = em.chances(model.chance, {**d, "log_flux": np.full(60, 4.0)}, d, pick)
    assert (more >= p).all()
    weak = em.chances(model.chance, {**d, "log_flux": np.full(60, -1.0)}, d, pick)
    ten = em.chances(model.chance, {**d, "log_flux": np.full(60, 1.0)}, d, pick)
    assert weak.tolist() == ten.tolist()  # a weak storm does not open the pole


def test_nothing_known_and_gaps_stay_closed() -> None:
    model, d = em.frozen(), track()
    blind = {**d, "sym": np.full(60, np.nan)}
    assert (em.chances(model.chance, blind, d, np.arange(60)) == 1.0).all()
    t = d["t"].copy()
    t[30:] += 500.0
    high = em.highest({**d, "t": t}, 60)["field"]
    assert np.isinf(high[26:34]).all()
    assert high[10] == d["field"][14]  # the guard reaches four samples ahead


def test_recent_storms_are_closed_without_the_test() -> None:
    with pytest.raises(PermissionError):
        em.test_job((next(iter(rs.storms())), False))


def test_choice_leaves_no_more_open_than_today() -> None:
    rows = {
        r["rule"]: r
        for r in csv.DictReader((RESULTS / "learned_edge_choice.csv").read_text().splitlines())
    }
    own = rows[f"{em.CHOSEN.chance:g}|{em.CHOSEN.cap_deg:g}|{em.CHOSEN.guard_s}"]
    today = rows["today"]
    assert own["as_safe_as_today"] == "True"
    assert float(own["cleared"]) - float(today["cleared"]) > 0.04
    for q in em.LIMITS:
        assert float(own[f"open_{q:g}_s"]) <= 0.6 * float(today[f"open_{q:g}_s"])
    meta = json.loads((RESULTS / "learned_edge_choice_meta.json").read_text())
    assert meta["model_file_sha256"] == em.MODEL_SHA256
