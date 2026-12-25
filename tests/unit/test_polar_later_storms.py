"""The 2-s reader of the later polar satellite check, on made-up records."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import h5py
import numpy as np
import pytest
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def later() -> ModuleType:
    path = ROOT / "scripts" / "experiments" / "polar_later_storms.py"
    spec = importlib.util.spec_from_file_location("polar_later_storms", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _records(frames: int = 3) -> dict[str, NDArray[Any]]:
    n = 16 * frames
    k = np.arange(n)
    p8 = np.where(k % 2 == 0, 4.0, -1.0)  # read out every second time
    return {
        "time": 1_369_267_200_250 + 2000 * k,
        "minor_frame": 20 * (k % 16),
        "lat": 0.1 * k,
        "lon": (179.0 + 0.1 * k) % 360,
        "mep_IFC_on": np.where(k % 16 == 6, 0, -1),
        "mep_omni_cps_p6": k.astype(float),
        "mep_omni_cps_p7": 2.0 * k,
        "mep_omni_cps_p8": p8,
    }


def _write(path: Path, records: dict[str, NDArray[Any]]) -> Path:
    with h5py.File(path, "w") as f:
        for name, v in records.items():
            f[name] = v
    return path


def test_samples_are_means_of_eight_at_the_time_and_place_of_the_fifth(
    later: ModuleType, tmp_path: Path
) -> None:
    d = later.read_raw(_write(tmp_path / "poes_n19_20130523_raw.nc", _records()))
    assert np.allclose(d["t"], 1_369_267_200.25 + 8 + 16 * np.arange(6))
    assert np.allclose(d["p6"], 3.5 + 8 * np.arange(6))
    assert np.allclose(d["p8"], 4.0)  # values that were not read are left out
    assert np.allclose(d["lat"], 0.4 + 0.8 * np.arange(6))
    assert d["lon"][:2] == pytest.approx([179.4, -179.8])


def test_a_frame_with_calibration_pulses_has_no_counts(later: ModuleType, tmp_path: Path) -> None:
    r = _records()
    r["mep_IFC_on"][16 + 6] = 1  # second frame
    d = later.read_raw(_write(tmp_path / "a.nc", r))
    assert (d["p6"] == later.FILL).tolist() == [False, False, True, True, False, False]


def test_a_sample_needs_its_fifth_value_and_half_of_the_rest(
    later: ModuleType, tmp_path: Path
) -> None:
    keep = np.ones(48, bool)
    keep[4] = False  # first sample: the fifth value is missing
    keep[[8, 9, 10, 11 + 2, 14]] = False  # second: 3 of 8 are left
    keep[17] = False  # third: 7 of 8 are left
    d = later.read_raw(_write(tmp_path / "a.nc", {k: v[keep] for k, v in _records().items()}))
    assert len(d["t"]) == 4
    assert d["p6"][0] == pytest.approx((sum(range(16, 24)) - 17) / 7)


def test_agreement_accepts_equal_samples_and_rejects_others(
    later: ModuleType, tmp_path: Path
) -> None:
    d = later.read_raw(_write(tmp_path / "a.nc", _records()))
    assert later.agreement(d, d)["agree"]
    assert not later.agreement(d, d | {"p7": d["p7"] + 0.1})["agree"]
    assert not later.agreement(d, d | {"lat": d["lat"] + 0.1})["agree"]
    assert not later.agreement(d, {k: v[:3] for k, v in d.items()})["agree"]
    assert not later.agreement(d, {k: v[:0] for k, v in d.items()})["agree"]
