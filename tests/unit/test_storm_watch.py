"""Live storm watch (DL-172): the feeds, the recorded protection rule and the page. No network."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
S = 10**9


def _mod() -> Any:
    path = ROOT / "scripts/live/storm_watch.py"
    spec = importlib.util.spec_from_file_location("storm_watch", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules["storm_watch"] = m  # its dataclass looks its module up
    spec.loader.exec_module(m)
    return m


w = _mod()


def _protons(values: list[Any], start: str = "2026-12-20T00:00:00Z") -> list[dict[str, Any]]:
    t0 = w.unix_ns(start)
    out = []
    for i, v in enumerate(values):
        tag = w.iso(t0 + i * 300 * S)
        out.append({"time_tag": tag, "satellite": 18, "flux": 9e9, "energy": ">=1 MeV"})
        out.append({"time_tag": tag, "satellite": 18, "flux": v, "energy": ">=10 MeV"})
    return out


def _dst(n: int, value: Any = -10) -> list[dict[str, Any]]:
    t0 = w.unix_ns("2026-12-19T00:00:00Z")
    return [{"time_tag": w.iso(t0 + i * 3600 * S).rstrip("Z"), "dst": value} for i in range(n)]


def test_feed_waits_for_availability_and_expires() -> None:
    f = w.Feed(np.array([10, 20, 30]), np.array([1.0, math.nan, 3.0]), 15)
    got = f.at(np.array([9, 10, 20, 25, 26, 30, 45, 46]))
    np.testing.assert_array_equal(got, [np.nan, 1, 1, 1, np.nan, 3, 3, np.nan])


def test_bad_values_are_missing_and_only_10_mev_is_read() -> None:
    feed, sat = w.parse_protons(_protons([1.5, -1.0, None, "x", 2.0]))
    assert sat == 18
    np.testing.assert_array_equal(feed.value, [1.5, np.nan, np.nan, np.nan, 2.0])
    np.testing.assert_array_equal(w.parse_dst(_dst(2, None)).value, [np.nan, np.nan])
    with pytest.raises(ValueError, match="no >= 10 MeV"):
        w.parse_protons([])


def test_same_inputs_give_the_simulators_protected_time() -> None:
    """23 March 2024 with the simulator's own inputs (P-B, SYM-H): the closed-form orbit and
    this loop reproduce the recorded baseline on every spacecraft."""
    d = json.loads((ROOT / "configs/data/fold_mar23_2024_series.json").read_text())
    epoch = "2024-03-21T00:10:00Z"
    t = w.unix_ns(epoch) + np.arange(0, 690_601, 10, dtype=np.int64) * S
    i = (t - w.unix_ns(d["record_start_utc"]) - 600 * S) // (300 * S)

    def pick(xs: list[float | None]) -> Any:
        a = np.array([math.nan if x is None else x for x in xs])
        return a[np.minimum(i, len(a) - 1)]

    ahead = t[-1] + np.arange(1, 361, dtype=np.int64) * 10 * S
    r = w.positions(np.concatenate([t, ahead]), epoch)
    got = {}
    for j, h in enumerate(
        w.protect(t, pick(d["forecast_flux_pfu"]["P-B/q50"]), pick(d["sym_h_nt"]), r)
    ):
        ends = [x[0] for x in h[1:]] + [int(t[-1])]
        spans = [(e - a) / S for (a, m), e in zip(h, ends, strict=True)
                 if m in ("PROTECTIVE", "RECOVERY")]  # fmt: skip
        got[f"sc{j:02d}"] = sum(spans)
    with (ROOT / "docs/results/pass_protection_runs.csv").open() as f:
        want = next(json.loads(q["protected_s"]) for q in csv.DictReader(f)
                    if (q["storm"], q["planner"], q["arm"])
                    == ("mar23_2024", "static_b0", "baseline"))  # fmt: skip
    assert got == want


def test_storm_missing_data_and_quiet() -> None:
    now = w.unix_ns("2026-12-21T00:00:00Z")
    dst = w.parse_dst(_dst(60))

    def last(values: list[Any]) -> tuple[list[str], dict[str, Any]]:
        flux, _ = w.parse_protons(_protons(values))
        d = w.build(flux, dst, now, "GOES-18", False)
        return [m[-1][1] for m in d["modes"]], d

    modes, d = last([0.3] * 288)
    assert modes == ["NOMINAL"] * 4
    assert d["candidate"] is False
    assert all(len(m) == 1 for m in d["modes"])  # no false alert while the feeds start
    modes, d = last([0.3] * 200 + [120.0] * 88)
    assert modes == ["PROTECTIVE", "PROTECTIVE", "PROTECTIVE", "STORM_WATCH"]
    assert d["candidate"] is True
    modes, d = last([0.3] * 200)  # the feed stopped hours ago: unknown, not safe
    assert modes == ["STORM_WATCH"] * 4
    assert d["flux_now"] is None


def test_every_headline_says_the_satellites_are_simulated() -> None:
    html = w.TEMPLATE.read_text(encoding="utf-8")
    headline = html.split("$('answer').textContent = ")[1].split("$('why')")[0]
    assert headline.count("satellites") == headline.count("simulated satellites") == 5


def test_page_embeds_data_safely() -> None:
    flux, _ = w.parse_protons(_protons([0.3] * 20))
    now = w.unix_ns("2026-12-20T02:00:00Z")
    d = w.build(flux, w.parse_dst(_dst(60)), now, "</script><b>", False)
    html = w.page(d, 300)
    assert "</script><b>" not in html
    assert "/*DATA*/null" not in html
    assert '<meta http-equiv="refresh" content="300">' in html
    assert "http-equiv" not in w.page(d, None)


def test_site_links_both_pages_and_writes_nothing_without_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = w.unix_ns("2026-12-21T00:00:00Z")
    feeds = {w.PROTONS: _protons([0.3] * 288), w.DST: _dst(60)}
    monkeypatch.setattr(w.time, "time", lambda: now / S)
    monkeypatch.setattr(w, "fetch", lambda path: feeds[path])
    w.site(tmp_path / "a")
    index = (tmp_path / "a/index.html").read_text(encoding="utf-8")
    past = (tmp_path / "a/march-2024.html").read_text(encoding="utf-8")
    assert '"link":["march-2024.html"' in index
    assert '"stale_min":90' in index
    assert '"replay":true' in past
    assert '"link":["./"' in past
    assert (tmp_path / "a/preview.png").stat().st_size > 0

    feeds[w.PROTONS] = [{"error": "maintenance"}]
    monkeypatch.setattr(sys, "argv", ["storm_watch.py", "--site", str(tmp_path / "b")])
    with pytest.raises(SystemExit) as stop:
        w.main()
    assert stop.value.code == w.NO_DATA
    assert not (tmp_path / "b").exists()


def test_zone_is_poleward_and_grows_with_disturbance() -> None:
    quiet, storm = w.zone_boundary(65.2, 2026.9), w.zone_boundary(55.0, 2026.9)
    for a, b in zip(quiet["north"], storm["north"], strict=True):
        assert 40 < b[1] < a[1] < 90
    for a, b in zip(quiet["south"], storm["south"], strict=True):
        assert -90 < a[1] < b[1] < -40
