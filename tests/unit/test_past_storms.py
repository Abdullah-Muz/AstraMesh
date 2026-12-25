"""The 1997 - 2017 storms (DL-174): file reading, selection, configurations and the verdict."""

from __future__ import annotations

import importlib.util
import itertools
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from astramesh.core.config import parse_scenario
from astramesh.dynamics.geomagnetic import dipole_coefficients, pole_lat_lon_deg

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _mod(name: str) -> Any:
    folder = SCRIPTS / name.split("/")[0]
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location(name.split("/")[1], SCRIPTS / f"{name}.py")
        assert spec is not None
        assert spec.loader is not None
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(folder))
    return m


def test_dipole_reaches_back_and_keeps_its_recorded_values() -> None:
    assert dipole_coefficients(1995.0) == (-29692.0, -1784.0, 5306.0)
    assert dipole_coefficients(2012.5)[0] == pytest.approx((-29496.57 - 29441.46) / 2)
    # 2020 on: the formula used by every recorded run, bit for bit
    a, b = (-29403.41, -1451.37, 4653.35), (-29350.0, -1410.3, 4545.5)
    for year in (2020.0, 2023.55, 2024.22, 2025.0):
        w = (year - 2020.0) / 5.0
        assert dipole_coefficients(year) == tuple(
            x + w * (y - x) for x, y in zip(a, b, strict=True)
        )
    assert dipole_coefficients(2027.0)[0] == -29350.0 + 2.0 * 12.6
    lat = [pole_lat_lon_deg(y)[0] for y in (1997.0, 2003.8, 2012.2, 2017.7, 2025.0)]
    assert all(79.0 < p < q < 81.0 for p, q in itertools.pairwise(lat))
    with pytest.raises(ValueError, match="1995-2030"):
        dipole_coefficients(1994.9)


def test_both_file_formats(tmp_path: Path) -> None:
    m = _mod("data/make_past_storms")
    eps = tmp_path / "g08.csv"
    eps.write_text(
        'p3_flux_ic:description = "P3 Proton ingegral > 10 MeV corrected.";\ndata:\n'
        "time_tag,p3_flux,p3_flux_ic\n"
        "2000-07-14 10:00:00.000,1.0,2.5E+02\n2000-07-14 10:05:00.000,1.0,-99999\n"
    )
    t, x = m.read_goes(eps)
    assert t[1] - t[0] == 300 * 10**9
    np.testing.assert_array_equal(x, [250.0, np.nan])
    epead = tmp_path / "g13.csv"
    epead.write_text(
        "x\ndata: \ntime_tag,ZPGT10E_QUAL_FLAG,ZPGT10E,ZPGT10W_QUAL_FLAG,ZPGT10W\n"
        "2012-03-07 10:00:00.000,0,10,0,30\n2012-03-07 10:05:00.000,0,10,1,30\n"
        "2012-03-07 10:10:00.000,0,-99999,8,30\n"
    )
    np.testing.assert_array_equal(m.read_goes(epead)[1], [30.0, 10.0, np.nan])
    eps.write_text('p3_flux_ic:description = "other";\ndata:\ntime_tag,p3_flux_ic\n')
    with pytest.raises(ValueError, match="not described"):
        m.read_goes(eps)


def test_months_and_names() -> None:
    m = _mod("data/make_past_storms")
    assert m.goes_name(8, (2000, 2)) == "g08_eps_5m_20000201_20000229.csv"
    assert m.goes_name(13, (2014, 12)) == "g13_epead_cpflux_5m_20141201_20141231.csv"
    assert m.runs([(2000, 11), (2000, 12), (2001, 1), (2001, 3)]) == [
        [(2000, 11), (2000, 12), (2001, 1)], [(2001, 3)]]  # fmt: skip
    ms = m.months()
    assert ms == sorted(set(ms))
    assert ms[0][0] >= 1997
    assert ms[-1][0] <= 2017


def test_selection_is_complete_and_configs_differ_only_in_the_option() -> None:
    m = _mod("experiments/past_storms_comparison")
    sel = json.loads(m.SELECTION.read_text())
    names = [s["name"] for s in sel["test_storms"]]
    assert len(names) == len(set(names)) == sel["n_storms"]
    for s in sel["test_storms"]:
        d = json.loads((m.ROOT / s["series_file"]).read_text())
        flux = np.array([np.nan if x is None else x for x in d["truth_flux_pfu"]], dtype=float)
        assert len(flux) == 8 * 288
        assert np.isfinite(flux).mean() >= sel["min_valid_fraction"]
        assert np.nanmax(flux) >= 100.0
    base = m.config((names[0], m.B3, "baseline"))
    cand = m.config((names[0], m.B3, "per_pass"))
    assert cand["supervisor"].pop("per_pass") == {}
    base["scenario_id"] = cand["scenario_id"]
    assert parse_scenario(cand).config_hash() == parse_scenario(base).config_hash()


@pytest.mark.parametrize(
    ("gain", "stress", "better"), [(30, 0, True), (0, 0, False), (30, 10, False)]
)
def test_verdicts(gain: int, stress: int, better: bool) -> None:
    m = _mod("experiments/past_storms_comparison")
    facts = {f"s{i}": {"peak_pfu": 100.0 if i % 2 else 5000.0, "sym_h_min_nt": -100.0}
             for i in range(8)}  # fmt: skip
    rows = []
    for i, st in enumerate(facts):
        for pl in m.PLANNERS:
            for arm in m.ARMS:
                pp = arm == "per_pass"
                base = (900 if pl == m.B3 else 800) - i
                more = gain * (1 + (i % 2 == 0)) + i % 3 if gain else 0
                u = {"quiet": 1000, "baseline": base, "per_pass": base + more}[arm]
                rows.append({
                    "storm": st, "planner": pl, "arm": arm, "utility": u, "n_duplicates": 0,
                    "protected_s": json.dumps({"sc00": 400.0 if pp else 1000.0}),
                    "unprotected_hazard_s": json.dumps({"sc00": 20.0}),
                    "clear_s": json.dumps({"sc00": 600.0 if pp else 0.0}),
                    "clear_hazard_s": json.dumps({"sc00": 0.0}),
                    "clear_stress_s": json.dumps({"sc00": float(stress if pp else 0)}),
                    "protective_entries": json.dumps({"sc00": 1}),
                    "payload_steps_in_protected_modes": 0,
                })  # fmt: skip
    _, res = m.summarize(rows, facts)
    v = res["verdict"]
    assert v["Q1_sharing_work_holds"]
    assert v["Q2_per_pass_better_than_baseline"] is better
    assert v["E2_alarm_time_equal"]
    if gain:
        assert v["E1_larger_gain_in_severe_storms"]
