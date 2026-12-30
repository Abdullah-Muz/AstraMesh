"""The outcome of DL-242 (DL-243), decided again from the recorded tables."""

from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import ion_access as ia  # type: ignore[import-not-found,unused-ignore]
import ion_access_after as after  # type: ignore[import-not-found,unused-ignore]

RESULTS = ia.ROOT / "docs" / "results"


def rows(name: str) -> list[dict[str, str]]:
    with (RESULTS / f"ion_access_{name}.csv").open() as f:
        return list(csv.DictReader(f))


def meta(name: str) -> dict[str, Any]:
    got: dict[str, Any] = json.loads((RESULTS / name).read_text())
    assert got["git_dirty"] is False
    return got


def again() -> dict[str, Any]:
    tables: dict[str, dict[str, dict[str, Any]]] = {}
    for r in rows("cells"):
        t = tables.setdefault(r["storm"], {"storm": {}, "quiet": {}})[r["kind"]]
        for k, v in r.items():
            if k not in after.KEYS:
                t.setdefault(k, np.zeros((len(ia.CELLS) - 1, 2)))
                t[k][int(float(r["from_deg"]) // 3), int(r["open"])] = float(v)
    edge = [float(r["edge_deg"]) for r in rows("edges")]
    got: dict[str, Any] = ia.verdict({k: (v["storm"], v["quiet"]) for k, v in tables.items()}, edge)
    return got


def test_the_marks_follow_from_the_tables() -> None:
    res, said = again(), meta("ion_access_meta.json")["result"]
    assert res["edge"]["crossings"] == 3220
    assert res["edge"]["median_deg"] == pytest.approx(64.4, abs=0.05)
    assert res["method_met"] is True
    assert (res["thin"], res["thick"]) == ("open", "open") == (said["thin"], said["thick"])
    for name, judged, left in (
        ("thin", 22, {"19980430"}),
        ("thick", 10, {"19971104", "20011121", "20020419", "20031031"}),
    ):
        c = res["channels"][name]
        assert (c["all_storms"], c["single_storms"]) == ("met", "open")
        assert len(c["judged"]) == judged
        marks = {k: ia.decide(c["storms"][k], ia.SHARE_STORM) for k in c["judged"]}
        assert {k for k, v in marks.items() if v == "open"} == left
        assert "failed" not in marks.values()
        for k in ("open", "low", "high"):
            assert c["total"][k] == pytest.approx(said["channels"][name]["total"][k], abs=2e-6)
    assert res["channels"]["helium"]["all_storms"] == "met"


def test_the_recount_gives_the_same_shares() -> None:
    said = meta("ion_access_meta.json")["result"]["channels"]
    for r in rows("recount"):
        c = said[r["channel"]]
        want = c["total"] if r["storm"] == "total" else c["storms"][r["storm"]]
        assert float(r["all"]) == pytest.approx(want["all"], rel=1e-3)
        if want["all"] > 0:
            assert float(r["open_share"]) == pytest.approx(want["open"], rel=0.01, abs=1e-6)


def test_the_deep_channel_climbs_with_the_protons() -> None:
    said = meta("ion_access_after_meta.json")["result"]
    assert said["done"] == "after the marks were known"
    hours: list[dict[str, Any]] = [
        {k: v if k in ("storm", "day") else float(v) for k, v in r.items()} for r in rows("hours")
    ]
    steps = after.pileup(hours)["by_protons"]
    assert [s["o_93"] for s in steps] == [s["o_93"] for s in said["pileup"]["by_protons"]]
    assert steps[-1]["o_93"] > 100 > 40 * steps[-1]["o_21"]
    grown = after.growth(hours)
    assert grown == said["growth"]
    assert (round(grown["o_27"], 2), round(grown["o_93"], 1)) == (1.25, 1.9)
    assert sum(s["o_93"] > s["o_27"] for s in grown["storms"].values()) == 9
    assert len(grown["storms"]) == 10
    low, high = (said["without_pileup"]["thick"][k] for k in ("low", "high"))
    assert low < -ia.SHARE_ALL < ia.SHARE_ALL < high
    assert said["without_pileup"]["thin"]["high"] < ia.SHARE_ALL
    assert said["without_pileup"]["thick"]["share_of_four_largest_storms"] > 0.98


def test_the_iron_and_what_would_keep_it_out() -> None:
    iron = [r for r in rows("iron") if r["slope"]]
    assert len(iron) == 11
    most = {r["storm"]: max(float(v) for k, v in r.items() if k.startswith("open")) for r in iron}
    assert most["19971104"] == 30.0
    assert max(most, key=lambda k: most[k]) == "20031024"
    said = meta("ion_access_after_meta.json")["result"]["iron"]
    assert said["cosmic_iron_8_days"] == pytest.approx(191, abs=1)
    assert said["cosmic_iron_8_days_in_open_time"] == pytest.approx(63, abs=1)
    e, y, _ = zip(*after.CRIS_FE, strict=True)
    model = after.cosmic_iron(np.array(e), said["w"]) * 1e9
    assert np.abs(model / np.array(y) - 1).max() < 0.05
    out = {(r["wanted"], r["charge"], r["by"]): r for r in rows("keep_out")}
    now = out["as it is", "", ""]
    assert float(now["open_time"]) == pytest.approx(0.581, abs=0.001)
    need = out["none that just gets through", "13.7", "margin"]
    assert (need["margin_deg"], need["guard_s"]) == ("10.5", "120.0")


def test_the_derived_table_is_what_the_page_says() -> None:
    fe = [r for r in rows("derived") if (r["ion"], r["depth_mm"]) == ("Fe", "10.0")]
    measured = [r for r in fe if r["charge"] != "26.0"]
    just = [float(r["open_share_just_through"]) for r in measured]
    assert (round(min(just), 3), round(max(just), 3)) == (0.014, 0.121)
    assert statistics.fmean(float(r["mev_per_nucleon"]) for r in fe) == 197.0
