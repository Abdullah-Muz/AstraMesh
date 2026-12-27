"""CALIPSO's logged shutdowns (DL-198): the table, the orbit, the rules and the sums."""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import calipso_shutdowns as cs  # type: ignore[import-not-found,unused-ignore]

from astramesh.agents.supervisor import Supervisor, SupervisorSettings
from astramesh.dynamics.sun import sun_direction_gcrs

RESULTS = cs.ROOT / "docs" / "results"


def test_events_are_in_order_and_do_not_overlap() -> None:
    ev = cs.read_events()
    assert len(ev) == 32
    assert sum(int(e["start_utc"][:4]) <= cs.LAST_YEAR for e in ev) == 27
    t = [cs.seconds(e[k]) for e in ev for k in ("start_utc", "end_utc")]
    assert t == sorted(set(t))
    for e in ev:
        assert e["mode"] in ("SAFE", "OFF")
        assert "proton flux" in e["reason"] or "solar fl" in e["reason"]
        assert e["source_page"] == e["start_utc"][:4]
        a, b = cs.seconds(e["start_utc"]), cs.seconds(e["end_utc"])
        assert not e["restart_utc"] or a < cs.seconds(e["restart_utc"]) < b
        assert not e["lost_from_utc"] or a - 86400 < cs.seconds(e["lost_from_utc"]) < a


def test_orbit_is_sun_synchronous_at_the_stated_height() -> None:
    epoch = dt.datetime(2012, 3, 7, tzinfo=dt.UTC)
    day = np.array([0.0, 30.0]) * 86400
    # a quarter orbit after the start at the node: the two span the orbit plane
    period = 98.88 * 60
    t = np.concatenate([day, day + period / 4])
    r = cs.orbit_gcrs(epoch, t, np.array([0.0]))[:, 0]
    assert np.linalg.norm(r, axis=1) == pytest.approx(6378137.0 + 705000.0)
    h = np.cross(r[:2], r[2:])
    h /= np.linalg.norm(h, axis=1)[:, None]
    assert np.degrees(np.arccos(h[:, 2])) == pytest.approx(98.2, abs=0.05)
    node = np.degrees(np.arctan2(h[:, 0], -h[:, 1]))
    sun = sun_direction_gcrs(epoch, (day * 1e9).astype(np.int64))
    ra = np.degrees(np.arctan2(sun[:, 1], sun[:, 0]))
    local = 12.0 + ((node - ra + 180) % 360 - 180) / 15.0
    assert local[0] == pytest.approx(13.5, abs=0.01)
    assert local[1] == pytest.approx(13.5, abs=0.2)  # the true sun is not quite even


def test_alarm_goes_off_at_the_limit_and_back_on_after_the_dwell() -> None:
    risk = np.concatenate([np.full(10, 0.5), np.full(10, 1.0), np.full(400, 0.7)])
    off = cs.alarm(risk)
    assert not off[:10].any()
    assert off[10:200].all()
    assert int(off.sum()) == 10 + (1800 + 300) // cs.STEP_S
    held = cs.alarm(np.concatenate([[1.0], np.full(400, np.nan)]))
    assert held.all()  # no forecast never releases it


def test_warm_up_is_the_supervisors() -> None:
    n, warm = 600, 90
    rng = np.random.default_rng(3)
    clear = np.repeat(rng.random(20) < 0.6, 30)
    risk = np.where(np.arange(n) < 20, 0.1, 2.0)
    sup = Supervisor(SupervisorSettings(per_pass=True, payload_warmup_ns=warm * 10**10))
    off = np.zeros(n, dtype=bool)
    for k in range(n):
        sup.update(k * 10**10, battery_fraction=1.0, critical_flags=(), forecast_enabled=True,
                   risks={"radiation": risk[k], "navcomms": 0.0, "orbital": 0.0},
                   track_clear=bool(clear[k]))  # fmt: skip
        off[k] = not sup.allows_payload()
    mine = cs.after(cs.alarm(risk) & ~clear, warm)
    assert np.array_equal(mine, off)
    assert off.sum() > (cs.alarm(risk) & ~clear).sum()


def test_near_track_looks_both_ways() -> None:
    x = np.zeros((9, 1))
    x[4] = 1.0
    assert cs.near_track(x, 2)[:, 0].tolist() == [0, 0, 1, 1, 1, 1, 1, 0, 0]


def test_missing_magnetic_reading_moves_the_edge_all_the_way() -> None:
    assert cs.edges(np.array([np.nan, 0.0, -191.1])).tolist() == pytest.approx([50.2, 65.2, 55.2])


def test_recorded_events_add_up_to_the_recorded_totals() -> None:
    meta = json.loads((RESULTS / "calipso_shutdowns_meta.json").read_text())
    with (RESULTS / "calipso_shutdowns.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 27 * len(cs.LIMITS_PFU)
    for limit, tot in meta["limits_pfu"].items():
        mine = [r for r in rows if float(r["limit_pfu"]) == float(limit)]
        for k in ("off_h", "flux_h", "in_region_h", "danger_h", "alarm_off_h", "pass_off_h"):
            assert sum(float(r[k]) for r in mine) == pytest.approx(tot[k], abs=0.02)
        assert tot["pass_off_h"] + tot["kept_a_h"] + tot["kept_b_more_h"] == pytest.approx(
            tot["off_h"], abs=0.01
        )
        for r in mine:
            assert float(r["danger_h"]) <= min(float(r["flux_h"]), float(r["in_region_h"])) + 0.001
            assert float(r["pass_off_h"]) <= float(r["alarm_off_h"]) <= float(r["off_h"]) + 0.003
    parts = [meta[k] for k in ("main_with_sym_h", "main_without_sym_h")]
    assert sum(p["n_events"] for p in parts) == 27
    whole = meta["limits_pfu"]["10"]
    assert sum(p["danger_h"] for p in parts) == pytest.approx(whole["danger_h"], abs=0.01)
    assert meta["events_sha256"] == cs.hashlib.sha256(cs.EVENTS.read_bytes()).hexdigest()
