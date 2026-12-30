"""From proton counts to upsets of real parts (DL-236): the kernel, the weights and the marks."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import proton_upsets as pu  # type: ignore[import-not-found,unused-ignore]

sd = pu.sd
HAVE_TABLES = (sd.RAW / "DS-19" / "pstar_al.html").exists()
needs_tables = pytest.mark.skipif(not HAVE_TABLES, reason="NIST and NOAA tables not fetched")
SLOW = [p for p, r in pu.parts().items() if r["direct"] == "1"]


def test_every_part_has_a_source_and_points_in_order() -> None:
    rows = sd.table(pu.CONFIG / "cross_sections.csv")
    assert {r["part"] for r in rows} == set(pu.parts())
    for p, r in pu.parts().items():
        assert "http" in r["source"] or "as above" in r["source"]
        e = [float(x["energy_mev"]) for x in rows if x["part"] == p]
        assert e == sorted(set(e))
        assert max(e) >= 58


def test_cross_sections_at_and_outside_the_published_points() -> None:
    e = np.array([0.5, 0.8, 184.0, 500.0])
    assert pu.cross_section("issi_40nm", e) == pytest.approx([0, 5e-10, 1.4e-14, 1.4e-14])
    e = np.array([1.0, 20.0, 58.0, 300.0])
    want = [6.48e-9, 6.48e-9, 2.84e-9, 2.84e-9]
    assert pu.cross_section("linux_pi_zero2", e) == pytest.approx(want)


@needs_tables
@pytest.mark.parametrize("depth", pu.DEPTHS_MM)
def test_a_constant_cross_section_counts_the_protons_that_come_through(
    monkeypatch: pytest.MonkeyPatch, depth: float
) -> None:
    pu.kernel.cache_clear()
    monkeypatch.setattr(pu, "cross_section", lambda _, e: np.full(e.shape, 2e-14))
    got = float(sd.integral(sd.ENERGY**-3.0 * pu.kernel("made up", depth)))
    pu.kernel.cache_clear()
    ea, _, ra = sd.pstar("al")
    least = float(sd.loglog(np.array([depth / 10 * sd.AL_G_CM3]), ra, ea)[0])
    assert least == pytest.approx({10.0: 47.8, 20.0: 70.6}[depth], abs=0.1)
    assert got == pytest.approx(2e-14 * (least**-2 - 1e3**-2) / 2, rel=3e-3)


@needs_tables
@pytest.mark.parametrize("part", SLOW)
@pytest.mark.parametrize("depth", pu.DEPTHS_MM)
def test_slow_protons_are_summed_without_loss(part: str, depth: float) -> None:
    """Against the same integral over the energy at the part, where the peak is wide."""
    e, through = pu.left_over(depth)
    k = np.where(through & (e < 3), pu.cross_section(part, e), 0.0).mean(axis=1)
    ea, sa, ra = sd.pstar("al")
    x = np.geomspace(0.3, 3, 20001)
    outside = sd.loglog(sd.loglog(x, ea, ra) + depth / 10 * sd.AL_G_CM3, ra, ea)
    stretch = sd.loglog(outside, ea, sa) / sd.loglog(x, ea, sa)
    want = np.trapezoid(pu.cross_section(part, x) * outside**-3.0 * stretch, x)
    assert float(sd.integral(sd.ENERGY**-3.0 * k)) == pytest.approx(float(want), rel=0.01)


@needs_tables
def test_published_rates_of_the_three_memories_in_the_belt() -> None:
    """Table V of Coronetti et al. (2021), "energy convolution": orbit of the space station, 2.54 mm
    of aluminium. Its spectrum is not printed; one that falls by e in 55 MeV stands for it."""
    table_v = {
        "low_voltage_65nm": (5.42e-7, 8.49e-6),
        "issi_40nm": (4.06e-8, 6.27e-7),
        "cypress_65nm": (2.25e-7, 1.92e-6),
    }
    e, through = pu.left_over(2.54)
    got = {}
    for part in table_v:
        s = np.where(through, pu.cross_section(part, e), 0.0)
        got[part] = [float(sd.integral(np.exp(-sd.ENERGY / 55) * np.where(cut, s, 0).mean(axis=1)))
                     for cut in (e >= 20, e < 20)]  # fmt: skip
    for part, (fast, slow) in table_v.items():
        assert got[part][1] / got[part][0] == pytest.approx(slow / fast, rel=0.4)
        per_monitor = got[part][0] / got["issi_40nm"][0]
        assert per_monitor == pytest.approx(fast / table_v["issi_40nm"][0], rel=0.15)


@needs_tables
def test_weights_on_the_made_up_spectra() -> None:
    m, error, _ = pu.matrix()
    assert m.shape == (3, 16)
    assert m.min() >= 0
    assert (m[0] == 0).all()  # the channel that DL-233 found wrong has no part in this
    by = dict(zip(pu.cases(), error, strict=True))
    assert max(v for (_, z), v in by.items() if z == 10) == by["fpga_config_16nm", 10.0]
    assert max(v for (p, z), v in by.items() if z == 10 and p != "fpga_config_16nm") < 0.3
    assert max(v for (p, z), v in by.items() if z == 20 and p != "fpga_config_16nm") < 0.53
    assert sd.DEPTHS_MM == (2.0, 5.0, 10.0, 20.0)  # put back


def test_mark_r() -> None:
    rows = [{"part": p, "depth_mm": z, "ratio": 1.4 if i < 2 else 1.0}
            for p, z in pu.cases() for i in range(10)]  # fmt: skip
    got = pu.mark_r(rows)
    assert not got["esa_monitor 10"]["met"]
    assert got["esa_monitor 20"]["met"]


def test_mark_g_goes_through_the_one_of_the_dose() -> None:
    def row(part: str, ratio: float) -> dict[str, object]:
        return {"storm": "a", "part": part, "depth_mm": 20.0, "samples": 5,
                "polar_upsets_per_s": ratio, "goes_upsets_per_s": 1.0,
                "cosmic_upsets_per_s": 0.1}  # fmt: skip

    got = pu.mark_g([row("esa_monitor", 0.8), row("issi_40nm", 3.0)])
    assert got["esa_monitor 20"]["met"]
    assert not got["issi_40nm 20"]["met"]
    assert not got["esa_monitor 10"]["met"]  # nothing to compare


def flight(ratio: list[float]) -> list[dict[str, object]]:
    return [{"depth_mm": z, "ratio": r, "extra_flips": 26.0 if i == 7 else 300.0}
            for z in pu.DEPTHS_MM for i, r in enumerate([*ratio, 50.0])]  # fmt: skip


def test_marks_l_and_d() -> None:
    got = pu.mark_orbit(flight([1.2, 1.2, 1.2, 1.2, 1.0, 3.0, 0.2]))["10"]  # the weak day is out
    assert (got["days"], got["days_within"], got["L"], got["D"]) == (7, 5, True, True)
    assert not pu.mark_orbit(flight([1.2, 1.2, 1.2, 1.2, 3.0, 3.0, 0.2]))["20"]["D"]
    assert not pu.mark_orbit(flight([2.1] * 7))["20"]["L"]
    assert not pu.mark_orbit(flight([0.4] * 7))["20"]["L"]


def counts(satellite: str, storm: float, belt: float) -> list[dict[str, str]]:
    return [{"set": "large", "storm": "20010408", "satellite": satellite, "channel": c,
             "limit_pfu": "10.0", "quiet_days": "2", "belt_quiet_counts": str(2 * belt * k),
             "storm_counts": str(storm * k), "conventional": "0", "added": "0", "added_upper": "1",
             "belt_conventional": "0", "belt_added_none": "0", "belt_added_alarm": "0"}
            for c, k in zip(sd.CHANNELS, (3, 2, 1), strict=True)]  # fmt: skip


ALL, BOTH = set(pu.cases()), set(pu.DEPTHS_MM)


@needs_tables
def test_a_storm_in_belt_days_and_the_rule() -> None:
    rows = pu.upsets([*counts("n15", 160.0, 10.0), *counts("n16", 240.0, 10.0)], ALL, BOTH)
    got = pu.read_upsets(rows)["esa_monitor 10"]
    assert got["median_storm_belt_days"] == 20
    assert got["worth"] == "often"
    w = pu.matrix()[0][:, pu.cases().index(("esa_monitor", 10.0))].sum()
    assert got["belt_day_upsets"] == pytest.approx(10 * w * 16777216, rel=1e-4)
    assert got["median_storm_upsets"] == pytest.approx(200 * w * 16777216, rel=1e-3)
    few = pu.read_upsets(pu.upsets(counts("n15", 70.0, 10.0), ALL, BOTH))["esa_monitor 10"]
    assert few["worth"] == "not"


@needs_tables
def test_nothing_is_written_that_a_mark_forbids() -> None:
    ok = {("esa_monitor", 10.0), ("issi_40nm", 20.0)}
    rows = pu.upsets(counts("n15", 160.0, 10.0), ok, {20.0})
    assert {(r["part"], r["depth_mm"]) for r in rows} == ok
    by = {r["depth_mm"]: r for r in rows}
    assert all((by[10.0][k] == "") == k.startswith("belt") for k in ("belt_day", *pu.KINDS))
    assert "" not in by[20.0].values()
    got = pu.read_upsets(rows)
    assert set(got) == {"esa_monitor 10", "issi_40nm 20"}
    assert "worth" in got["issi_40nm 20"]
    assert not [k for k in got["esa_monitor 10"] if "belt" in k or k in ("worth", "matter")]
    day = {"day": "2001-04-15", "p6": 3.0, "p7": 2.0, "p8": 1.0}
    assert {(r["part"], r["depth_mm"]) for r in pu.day_upsets([day], ok)} == ok


def recorded_marks(out: Path, bad_r: str = "", bad_g: str = "", bad_d: float = 0.0) -> None:
    def save(name: str, key: str, rows: list[dict[str, object]], marks: object) -> None:
        pu.ps._write(out / f"proton_upsets_{name}.csv", rows)
        text = sd.json.dumps({"result": {key: marks}})
        (out / f"proton_upsets_{name}_meta.json").write_text(text)

    r = [{"part": p, "depth_mm": z, "ratio": 2.0 if f"{p} {z:g}" == bad_r else 1.0}
         for p, z in pu.cases()]  # fmt: skip
    g = [{"storm": "a", "part": p, "depth_mm": z, "samples": 5, "goes_upsets_per_s": 1.0,
          "polar_upsets_per_s": 9.0 if f"{p} {z:g}" == bad_g else 1.0,
          "cosmic_upsets_per_s": 0.1} for p, z in pu.cases()]  # fmt: skip
    f = [{**x, "ratio": [1, 1, 1, 1, 9, 9, 9, 1][i % 8] if x["depth_mm"] == bad_d else 1.0}
         for i, x in enumerate(flight([1.0] * 7))]  # fmt: skip
    save("published", "R", r, pu.mark_r(r))
    save("goes", "G", g, pu.mark_g(g))
    save("orbit", "marks", f, pu.mark_orbit(f))


def test_the_marks_are_read_from_the_recorded_results(tmp_path: Path) -> None:
    recorded_marks(tmp_path)
    assert pu.allowed(tmp_path) == (ALL, BOTH)
    recorded_marks(tmp_path, bad_r="fpga_config_16nm 10", bad_g="issi_40nm 20", bad_d=10.0)
    ok, belt = pu.allowed(tmp_path)
    assert ALL - ok == {("fpga_config_16nm", 10.0), ("issi_40nm", 20.0)}
    assert belt == {20.0}


@pytest.mark.parametrize("name", ["published", "goes", "orbit"])
def test_no_upsets_without_every_mark(tmp_path: Path, name: str) -> None:
    recorded_marks(tmp_path)
    (tmp_path / f"proton_upsets_{name}_meta.json").unlink()
    with pytest.raises(SystemExit, match="run it first"):
        pu.allowed(tmp_path)


def test_marks_that_do_not_follow_from_their_table_are_refused(tmp_path: Path) -> None:
    recorded_marks(tmp_path)
    path = tmp_path / "proton_upsets_goes_meta.json"
    path.write_text(path.read_text().replace("true", "false", 1))
    with pytest.raises(SystemExit, match="do not agree"):
        pu.allowed(tmp_path)


@needs_tables
def test_the_recorders_day_in_belt_days() -> None:
    day = {"day": "2001-04-15", "satellite": "n16", "height_km": 849.0,
           "p6": 30.0, "p7": 20.0, "p8": 10.0}  # fmt: skip
    all_days = [{**day, "day": r["day"]} for r in sd.table(pu.CONFIG / "seastar_days.csv")]
    rows = pu.orbit(all_days, counts("n16", 1.0, 10.0))
    one = next(r for r in rows if r["day"] == "2001-04-15" and r["depth_mm"] == 10)
    assert one["flown_belt_days"] == pytest.approx(272 / (0.8 * 196), abs=1e-3)
    assert one["counts_belt_days"] == pytest.approx(9.5 ** (144 / 600), abs=1e-3)
    assert pu.lower(1305.0) == pytest.approx(9.5)


RESULTS = pu.ps.ROOT / "docs" / "results"
FAILED_G = ("fpga_config_16nm", 20.0)


def test_the_recorded_marks() -> None:
    r = pu.mark_r(sd.table(RESULTS / "proton_upsets_published.csv"))
    assert all(v["met"] for v in r.values())
    assert len(r) == 16
    g = pu.mark_g(sd.table(RESULTS / "proton_upsets_goes.csv"))
    assert [k for k, v in g.items() if not v["met"]] == ["fpga_config_16nm 20"]
    assert g["fpga_config_16nm 20"]["median"] == pytest.approx(0.538)
    o = pu.mark_orbit(sd.table(RESULTS / "proton_upsets_orbit.csv"))
    assert [(o[z]["L"], o[z]["D"]) for z in ("10", "20")] == [(False, True)] * 2
    assert [o[z]["median_ratio"] for z in ("10", "20")] == [3.947, 2.547]
    assert [o[z]["days_within"] for z in ("10", "20")] == [5, 6]


def test_the_recorded_upsets_are_those_that_the_marks_allow() -> None:
    ok, belt = pu.allowed(RESULTS)
    assert ALL - ok == {FAILED_G}
    assert belt == set()
    rows = sd.table(RESULTS / "proton_upsets_storms.csv")
    assert {(r["part"], float(r["depth_mm"])) for r in rows} == ok
    assert {r[k] for r in rows for k in ("belt_day", *(k for k in pu.KINDS if "belt" in k))} == {""}
    by_day = sd.table(RESULTS / "proton_upsets_days.csv")
    assert {(r["part"], float(r["depth_mm"])) for r in by_day} == ok
    got = pu.read_upsets(rows)
    assert got["cypress_65nm 10"]["median_storm_upsets"] == pytest.approx(63.82)
    assert got["linux_pi_zero2 10"]["median_storm_upsets"] == pytest.approx(0.01477)
    assert not [k for v in got.values() for k in v if "belt" in k or k == "worth"]


def test_the_recorded_upsets_follow_from_the_recorded_counts() -> None:
    meta = sd.json.loads((RESULTS / "proton_upsets_published_meta.json").read_text())
    w = np.array(meta["result"]["weights"]["cypress_65nm 10"]["weights"])
    counts_ = [r for r in sd.table(RESULTS / "powered_dose_choose.csv")
               if r["storm"] == "20000712" and r["limit_pfu"] == "10.0"]  # fmt: skip
    c = [np.mean([float(r["storm_counts"]) for r in counts_ if r["channel"] == k])
         for k in sd.CHANNELS]  # fmt: skip
    row = next(r for r in sd.table(RESULTS / "proton_upsets_storms.csv")
               if (r["storm"], r["part"], r["depth_mm"], r["limit_pfu"])
               == ("20000712", "cypress_65nm", "10.0", "10.0"))  # fmt: skip
    want = float(sd.bands(np.array(c)) @ w) * 16777216
    assert float(row["storm_counts"]) == pytest.approx(want, rel=1e-3)


def test_the_second_count_is_separate_and_agrees_as_the_page_says() -> None:
    code = (pu.ps.ROOT / "scripts" / "experiments" / "proton_upsets_recount.py").read_text()
    assert "import proton_upsets" not in code
    assert "shield_dose" not in code
    x = sd.json.loads((RESULTS / "proton_upsets_recount.json").read_text())
    ratio = {k: v["median_storm"][0] / v["median_storm"][1] for k, v in x["cases"].items()}
    assert all(0.74 < v < 1.34 for k, v in ratio.items() if k.endswith(" 10"))
    assert all(1.5 < ratio[f"{p} 20"] < 1.6 for p in SLOW)
    assert [x["orbit"][f"{z} mm"]["median"] > 2 for z in (10, 20)] == [True, True]
