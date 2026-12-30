"""Live trial of the per-pass rule (DL-234): the log, its predictions and the score. No network."""

from __future__ import annotations

import csv
import importlib
import importlib.util
import io
import math
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _mod() -> Any:
    path = ROOT / "scripts/live/live_trial.py"
    spec = importlib.util.spec_from_file_location("live_trial", path)
    assert spec is not None
    assert spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules["live_trial"] = m
    spec.loader.exec_module(m)
    return m


lt = _mod()
S = 10**9
T0 = lt.sw.unix_ns("2027-01-10T00:00:00Z")


def _at(hours: float) -> int:
    return int(T0 + round(hours * 3600) * S)


def _protons(hours: float, storm: tuple[float, float] = (1e9, 0), pfu: float = 50.0) -> Any:
    out = []
    for i in range(int(hours * 12)):
        x = pfu if storm[0] <= i / 12 < storm[1] else 0.3
        out.append({"time_tag": lt.sw.iso(T0 + i * 300 * S), "satellite": 18, "flux": x,
                    "energy": ">=10 MeV"})  # fmt: skip
    return out


def _dst(values: list[Any]) -> Any:
    """One value per hour, every minute of it."""
    return [{"time_tag": lt.sw.iso(_at(i) + k * 60 * S).rstrip("Z"), "dst": x}
            for i, x in enumerate(values) for k in range(60)]  # fmt: skip


def test_the_rule_is_the_one_that_was_registered() -> None:
    assert (lt.MARGIN_DEG, lt.GUARD_S, lt.LIMITS) == (5.0, 120, (10.0, 20.0, 50.0, 100.0, 200.0))
    assert math.isclose(lt.EXPIRED_DEG, 65.2 - 15 - 5)
    m = lt.CutoffModel()
    assert (m.quiet_deg, m.max_shift_deg) == (65.2, 15.0)
    assert m.slope_deg_per_nt == pytest.approx(1 / 19.11)


def test_nothing_is_logged_before_its_time(tmp_path: Path) -> None:
    lt.log_once(tmp_path, _protons(3.5), _dst([-10, -20, -30, -99]), _at(3), "x")  # 1 h ahead
    rows = lt.read(tmp_path, "dst")
    assert len(rows) == 36
    assert (rows[-1]["time_utc"], rows[-1]["dst_nt"]) == ("2027-01-10T02:55:00Z", "-30")
    assert lt.read(tmp_path, "protons")[-1]["time_utc"] == "2027-01-10T02:50:00Z"


def test_the_log_only_grows_and_keeps_the_first_version(tmp_path: Path) -> None:
    lt.log_once(tmp_path, _protons(2), _dst([-10, -20]), _at(2), "x")
    before = {p.name: p.read_text() for p in tmp_path.iterdir()}
    lt.log_once(tmp_path, _protons(3), _dst([-10, -80, -30]), _at(3), "x")
    for name, text in before.items():
        assert (tmp_path / name).read_text().startswith(text)
    rows = lt.read(tmp_path, "dst")
    assert [r["dst_nt"] for r in rows[::12]] == ["-10", "-20", "-80", "-30"]
    assert list(lt.dst_feed(rows).value[::12]) == [-10, -20, -30]  # not what was corrected later


def test_missing_values_are_never_taken_for_quiet_ones(tmp_path: Path) -> None:
    line = lt.log_once(tmp_path, _protons(6), _dst([-10, *[None] * 5]), _at(6), "x")
    assert line["dst_nt"] == ""
    assert float(line["open_below_deg"]) == pytest.approx(lt.EXPIRED_DEG, abs=1e-3)


def test_a_prediction_starts_after_its_run_and_expires(tmp_path: Path) -> None:
    line = lt.log_once(tmp_path, _protons(3), _dst([-10, -20, -30]), _at(3), "x")
    assert line["valid_until"] == "2027-01-10T06:00:00Z"
    t = np.array([_at(h) / S for h in (2.9, 3.05, 3.1, 6.0, 6.01)])
    got = lt.edge_committed(lt.read(tmp_path, "rule"), t) - lt.MARGIN_DEG
    now, wide = 65.2 - 30 / 19.11 - 5, lt.EXPIRED_DEG
    np.testing.assert_allclose(got, [wide, wide, now, now, wide], atol=1e-3)


def test_the_live_version_uses_each_value_after_its_time(tmp_path: Path) -> None:
    lt.log_once(tmp_path, _protons(3), _dst([-10, -20, -30]), _at(3), "x")
    t = np.array([_at(h) / S for h in (0.05, 0.5, 1.08, 1.09, 6.0, 6.1)])
    got = lt.edge_live(lt.read(tmp_path, "dst"), t)
    want = [50.2, *(65.2 - x / 19.11 for x in (10, 10, 20, 30)), 50.2]
    np.testing.assert_allclose(got, want)


def test_storms_are_joined_and_only_those_after_the_start_count(tmp_path: Path) -> None:
    lt.log_once(tmp_path, _protons(6, (1, 2)), _dst([-10] * 6), _at(6), "x")
    assert lt.storms(tmp_path) == []  # it began before the log
    p = _protons(6, (1, 2)) + [r for r in _protons(100, (40, 44)) if lt.sw.unix_ns(r["time_tag"])
                               >= _at(6)]  # fmt: skip
    for r in p:
        if _at(60) <= lt.sw.unix_ns(r["time_tag"]) < _at(61):
            r["flux"] = 120.0
    line = lt.log_once(tmp_path, p[: 61 * 12], _dst([-10] * 61), _at(61), "x")
    assert (line["alarm_10"], line["alarm_100"], line["alarm_200"]) == (1, 1, 0)
    assert [s["closed"] for s in lt.storms(tmp_path)] == [False]
    lt.log_once(tmp_path, p, _dst([-10] * 100), _at(100), "x")
    (s,) = lt.storms(tmp_path)
    assert (s["storm"], s["peak_pfu"], s["closed"]) == ("20270111", 120.0, True)
    assert [str(d) for d in lt.days(s)] == ["2027-01-11", "2027-01-12"]


def test_the_marks() -> None:
    def row(rule: str, storm: str, q: float, danger: float, opened: float) -> dict[str, Any]:
        return {"storm": storm, "satellite": "m01", "rule": rule, "limit_pfu": q, "time_s": 1e5,
                "cleared_s": 5e4, "danger_s": danger, "open_s": opened, "danger_all_s": danger,
                "open_all_s": opened, "before_alarm_s": 0.0}  # fmt: skip

    def rows(opened: float) -> list[dict[str, Any]]:
        out = []
        for q in lt.LIMITS:
            few = q == 200.0  # minutes of danger decide nothing
            out += [row("live", "a", q, 160.0 if few else 36000.0, 16.0 if few else opened),
                    row("committed", "a", q, 160.0 if few else 36000.0, 0.0)]  # fmt: skip
        return out

    assert lt.judge(rows(16.0))["marks"] == {"A": True, "S": True, "C (committed)": True}
    assert lt.judge(rows(300.0))["marks"] == {"A": True, "S": False, "C (committed)": True}
    assert lt.judge(rows(400.0))["marks"]["A"] is False
    none = [r | {"danger_s": 0.0, "open_s": 0.0} for r in rows(0.0)]
    assert set(lt.judge(none)["marks"].values()) == {None}  # nothing measured is not a pass


class _Answer(io.BytesIO):
    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _archive(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, last_h: float | None) -> None:
    """NCEI with whole days, but MetOp-03's second day ends at ``last_h`` (None: no file)."""
    rs = importlib.import_module("recent_storms")  # on the path since live_trial was loaded

    def answer(url: str, timeout: float) -> _Answer:
        day = url.split("_")[-2]
        t0 = lt.sw.unix_ns(f"{day[:4]}-{day[4:6]}-{day[6:]}T00:00:00Z") // 10**6
        end = 24.0
        if "m03" in url and day.endswith("12"):
            if last_h is None:
                raise urllib.error.HTTPError(url, 404, "", None, None)  # type: ignore[arg-type]
            end = last_h
        body = io.BytesIO()
        with h5py.File(body, "w") as f:
            f["time"] = t0 + np.arange(0, end * 3600, 2) * 1000
        return _Answer(body.getvalue())

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    monkeypatch.setattr(rs, "DATA", tmp_path / "data")
    monkeypatch.setattr(lt, "PINS", tmp_path / "pins.csv")


@pytest.mark.parametrize("last_h", [2.5, None])
def test_no_storm_is_pinned_before_its_files_are_complete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, last_h: float | None
) -> None:
    # NCEI serves a day's file while it is still being filled, and a pin is never replaced
    storm = {"storm": "20270111", "first_ns": _at(24), "last_ns": _at(50)}
    _archive(monkeypatch, tmp_path, last_h)
    with pytest.raises(SystemExit):
        lt.fetch(storm)
    assert not (tmp_path / "pins.csv").exists()
    _archive(monkeypatch, tmp_path, 24.0)
    assert {k: len(v) for k, v in lt.fetch(storm).items()} == {"m01": 2, "m03": 2}


def test_a_changed_feed_fails_the_job(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # exit 75 means "NOAA is down" and leaves the job green
    monkeypatch.setattr(sys, "argv", ["live_trial.py", "--log", str(tmp_path)])
    renamed = [{"time": r["time_tag"], "dst": r["dst"]} for r in _dst([-10])]
    monkeypatch.setattr(lt.sw, "fetch",
                        lambda path: renamed if path == lt.DST else _protons(1))  # fmt: skip
    with pytest.raises(KeyError):
        lt.main()

    def down(path: str) -> Any:
        raise lt.sw.FeedError("503")

    monkeypatch.setattr(lt.sw, "fetch", down)
    assert lt.main() == lt.sw.NO_DATA


def test_the_job_writes_only_to_its_own_branch() -> None:
    text = (ROOT / ".github/workflows/live-trial.yml").read_text()
    job = yaml.safe_load(text)
    assert job["permissions"] == {"contents": "read"}
    assert job["jobs"]["log"]["permissions"] == {"contents": "write"}
    pushes = [x.strip() for x in text.splitlines() if "git" in x and " push" in x]
    assert pushes == ["git -C trial push origin HEAD:live-trial"]
    assert "force" not in text


def test_the_recorded_rehearsal() -> None:
    path = ROOT / "docs/results/live_trial_rehearsal.csv"
    if not path.exists():
        pytest.skip("not recorded yet")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    with (ROOT / "docs/results/recent_storms_own.csv").open() as f:
        old = {(r["storm"], r["satellite"], float(r["limit_pfu"])): float(r["danger_s"])
               for r in csv.DictReader(f) if r["when"] == "all"}  # fmt: skip
    assert {r["satellite"] for r in rows} == {"m01", "m03"}
    assert len({r["storm"] for r in rows}) == 14
    for r in rows:  # the danger measured is that of DL-229
        want = old[(r["storm"], r["satellite"], float(r["limit_pfu"]))]
        assert math.isclose(float(r["danger_s"]), want, abs_tol=64)
