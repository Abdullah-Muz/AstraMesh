"""The outcome of DL-240 (DL-241), decided again from the recorded tables."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import ten_mev_check as tm  # type: ignore[import-not-found,unused-ignore]
import ten_mev_open as op  # type: ignore[import-not-found,unused-ignore]

RESULTS = tm.ps.ROOT / "docs" / "results"
PAGE = (RESULTS / "TEN_MEV_CHECK.md").read_text()
ALLOWED = {"A": (0.01, 0.05), "S": (0.0005, 0.01)}  # as published in DL-240


def rows(name: str) -> list[dict[str, str]]:
    with (RESULTS / f"ten_mev_{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def result(name: str) -> dict[str, Any]:
    got: dict[str, Any] = json.loads((RESULTS / f"ten_mev_{name}_meta.json").read_text())
    assert got["git_dirty"] is False
    return got["result"]  # type: ignore[no-any-return]


def shares(own: list[dict[str, str]], danger: str, left: str) -> tuple[float, float, float]:
    """(danger [s], share left open, largest share of a storm with an hour of danger)."""
    d: Counter[str] = Counter()
    o: Counter[str] = Counter()
    for r in own:
        d[r["storm"]] += float(r[danger])  # type: ignore[assignment]
        o[r["storm"]] += float(r[left])  # type: ignore[assignment]
    each = [o[s] / d[s] for s in d if d[s] >= 3600]
    return sum(d.values()), sum(o.values()) / sum(d.values()), max(each, default=0.0)


def verdicts() -> dict[tuple[str, str], dict[str, str]]:
    table = [r for r in rows("check") if r["used"] == "True"]
    quiet = result("validation")["quiet_days"]
    out: dict[tuple[str, str], dict[str, str]] = {}
    for key in sorted({(r["set"], r["estimate"], r["limit_pfu"]) for r in table}):
        own = [r for r in table if (r["set"], r["estimate"], r["limit_pfu"]) == key]
        danger, share, worst = shares(own, "danger_s", "open_s")
        assert danger >= 3600
        case = f"{key[1]} {float(key[2]):g}"
        exposed = sum(float(r["exposed_to_electrons_s"]) for r in own)
        alone = exposed * quiet[key[1]][f"{float(key[2]):g}_left"]
        for mark, (most, storm) in ALLOWED.items():
            said = "met" if share <= most and worst <= storm else "failed"
            if said == "failed" and alone > most * danger:
                said = "not decidable"
            out.setdefault((key[0], mark), {})[case] = said
    return out


def test_the_marks_follow_from_the_table() -> None:
    got, said = verdicts(), result("check")
    for kind in tm.SETS:
        assert set(got[kind, "A"].values()) == {"met"}
        for case, verdict in got[kind, "S"].items():
            assert said[kind][case]["S"] == verdict
            assert said[kind][case]["A"] == "met"
    failed = {k: [c for c, v in got[k, "S"].items() if v == "failed"] for k in tm.SETS}
    open_ = {k: [c for c, v in got[k, "S"].items() if v == "not decidable"] for k in tm.SETS}
    assert failed == {"large": [], "small": ["B 20", "T 20"], "recent": []}
    assert open_ == {"large": ["T 10"], "small": ["B 10", "T 10"], "recent": ["T 10"]}
    assert [said[k]["S"]["verdict"] for k in ("large", "small", "recent")] == [
        "not decidable", "failed", "not decidable"]  # fmt: skip


def test_the_script_judges_the_same() -> None:
    table: list[dict[str, Any]] = [dict(r) for r in rows("check")]
    again = tm.judge(table, result("validation")["quiet_days"])
    assert json.loads(json.dumps(again)) == result("check")


def test_the_validation_let_the_storms_be_scored() -> None:
    res = result("validation")
    assert res["V3_V4"]["V3"]
    assert res["V3_V4"]["V4"]
    assert not res["V1"]["met"]
    assert not res["V2"]["met"]
    ratio = np.array([float(r["T_ratio"]) for r in rows("validation")])
    assert len(ratio) == 715
    assert float(((ratio >= 0.5) & (ratio <= 2)).mean()) == pytest.approx(0.919, abs=5e-4)


def test_most_of_it_is_the_belt() -> None:
    quiet = rows("quiet")
    assert (len(quiet), sum(r["west"] == "True" for r in quiet)) == (84, 81)
    after = [r for r in rows("after") if r["used"] == "True" and float(r["limit_pfu"]) == 10]
    check = [r for r in rows("check") if r["used"] == "True" and float(r["limit_pfu"]) == 10]
    for kind, e, all_, strip in (("large", "T", 18880, 17200), ("large", "B", 5648, 3968),
                                 ("small", "T", 14928, 14608), ("small", "B", 6096, 5616),
                                 ("recent", "T", 4576, 4176),
                                 ("recent", "B", 1232, 1040)):  # fmt: skip
        own = (kind, e)
        assert sum(float(r["open_s"]) for r in check if (r["set"], r["estimate"]) == own) == all_
        assert (
            sum(float(r["open_west_s"]) for r in after if (r["set"], r["estimate"]) == own) == strip
        )
        assert f"{all_:,} s | {strip:,} s".replace(",", " ") in PAGE


def test_without_the_belt_the_strict_mark_would_be_met() -> None:
    key = ("set", "storm", "satellite", "estimate", "limit_pfu")
    west = {tuple(r[k] for k in key): r for r in rows("after")}
    table = []
    for r in rows("check"):
        if r["used"] == "True":
            w = west[tuple(r[k] for k in key)]
            less = {f"{k}_s": str(float(r[f"{k}_s"]) - float(w[f"{k}_west_s"]))
                    for k in ("danger", "open")}  # fmt: skip
            table.append(r | less)
    for group in {(r["set"], r["estimate"], r["limit_pfu"]) for r in table}:
        own = [r for r in table if (r["set"], r["estimate"], r["limit_pfu"]) == group]
        _, share, worst = shares(own, "danger_s", "open_s")
        assert share <= ALLOWED["S"][0], group
        assert worst <= ALLOWED["S"][1], group


def test_the_strip_and_the_reasons() -> None:
    lat, lon = np.array([-10.0, -10.0, 10.0]), np.array([-120.0, -110.0, -120.0])
    assert op.west(lat, lon).tolist() == [True, False, False]
    n = {"side": np.array([9.0, 0.0, 0.0]), "up": np.zeros(3)}
    why = op.reasons(n, np.array([20.0, 20.0, 900.0]), np.full(3, 50.0), "T")
    assert [k for i in range(3) for k, v in why.items() if v[i]] == ["trapped", "no_p7", "goes"]


def test_the_page_says_what_was_found() -> None:
    zone = result("zone")["840_km"]
    for k in ("samples", "in_zone", "in_zone_as_coded"):
        assert f"{zone[k]:,}".replace(",", " ") in PAGE
    for kind, name in (("large", "44 large"), ("small", "58 small"), ("recent", "14 recent")):
        for q in tm.SETS[kind]:
            line = next(x for x in PAGE.splitlines() if x.startswith(f"| {name} | {q:g} pfu | ")
                        and x.count("|") == 11)  # fmt: skip
            for e in tm.ESTIMATES:
                j = result("check")[kind][f"{e} {q:g}"]
                seconds = f"{j['open_s']:,.0f}".replace(",", " ")
                assert f"| {seconds} s, {100 * j['share']:.3f} % |" in line
