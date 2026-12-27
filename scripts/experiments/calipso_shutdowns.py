"""CALIPSO's logged shutdowns for solar protons beside per-pass protection (DL-198).

    uv run python scripts/experiments/calipso_shutdowns.py --out <dir> \\
        --goes data/raw/DS-13 <scan>/DS-13 --omni data/raw/DS-14          # minutes, 0.5 GB

CALIPSO was a NASA satellite in low polar orbit. Its public instrument log gives the times at which
the payload was switched off for rising proton flux (``configs/data/calipso_shutdowns.csv``, copied
by hand). For each event of 2006 - 2017 this counts, within the logged time off:

* ``in_region_h``: the satellite is where >= 10 MeV protons reach (access model, DL-091);
* ``flux_h``: the measured GOES flux is at or above the limit;
* ``danger_h``: both at once;
* ``alarm_off_h``: off time of the project's supervisor without per-pass protection, real-time data;
* ``pass_off_h``: the same with per-pass protection (DL-170, recorded margin and guard).

What a rule keeps is the logged time off minus its own off time in the same hours. The orbit is
modelled (circular, sun-synchronous) and averaged over ``PHASES`` starting positions. The method and
the expectations are in ``docs/results/CALIPSO_SHUTDOWNS.md`` and were written before any result.

``<scan>`` is the folder filled by ``scripts/data/make_past_storms.py --scan <scan>``. A month
without SYM-H uses the access model's rule for missing data; ``quiet`` columns use no shift.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import make_past_storms as mk

from astramesh.agents.supervisor import PROTECTIVE, RECOVERY, Supervisor, SupervisorSettings
from astramesh.core.config import PerPassConfig, PositionAccessConfig
from astramesh.datasets import goes, omni
from astramesh.dynamics.constants import GM_EARTH_M3PS2, J2_EARTH, R_EARTH_EQ_M
from astramesh.dynamics.earth_frames import gcrs_to_itrs_matrices, rotate
from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
from astramesh.dynamics.sun import sun_direction_gcrs
from astramesh.evaluation.manifest import git_state
from astramesh.forecast.access import CutoffModel, forward_window_max
from astramesh.forecast.features import (
    FEATURES,
    FLOOR_PFU,
    LATENCY_NS,
    build_grid,
    features,
    target,
)
from astramesh.forecast.models import I_D60, I_LEVEL, PB

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "configs" / "data" / "calipso_shutdowns.csv"
LAST_YEAR = 2017  # no GOES record of the later events in this repository
LIMITS_PFU = (10.0, 50.0, 100.0)
MAIN_PFU = 10.0
PHASES = 8
WARMUPS_MIN = (15, 30)
STEP_S = 10
PAD_S = 36 * 3600  # history before the command; longer than the longest warm-up
TAIL_S = 2 * 3600
ALTITUDE_M, INCLINATION_DEG, NODE_H = 705_000.0, 98.2, 13.5
STRESS_DEG = 3.0
MIN_VALID = 0.95
MISSION_START = "2006-06-07T00:00:00"  # first entry of the log
ACCESS = PositionAccessConfig()
PASS = PerPassConfig()
MAX_AGE_S = 3600.0  # forecast_max_age_s of the recorded runs
Month = tuple[int, int]


def seconds(utc: str) -> int:
    return int(np.datetime64(utc.rstrip("Z"), "s").astype(np.int64))


def read_events(path: Path = EVENTS) -> list[dict[str, str]]:
    with path.open(newline="", encoding="ascii") as f:
        return list(csv.DictReader(f))


def restart_hours(events: list[dict[str, str]]) -> list[float]:
    """From the first step of the final restart to data collection, where the log gives both."""
    return [(seconds(e["end_utc"]) - seconds(e["restart_utc"])) / 3600
            for e in events if e["restart_utc"]]  # fmt: skip


# ---------------------------------------------------------------- orbit


def orbit_gcrs(epoch: dt.datetime, t_s: np.ndarray, phase_rad: np.ndarray) -> np.ndarray:
    """Positions ``(n, phases, 3)`` [m] on a circular orbit with the J2 drift of its node."""
    a, inc = R_EARTH_EQ_M + ALTITUDE_M, np.radians(INCLINATION_DEG)
    n = np.sqrt(GM_EARTH_M3PS2 / a**3)
    k = 1.5 * J2_EARTH * (R_EARTH_EQ_M / a) ** 2 * n
    sun = sun_direction_gcrs(epoch, np.array([0], dtype=np.int64))[0]
    node = np.arctan2(sun[1], sun[0]) + np.radians(15.0 * (NODE_H - 12.0))
    raan = (node - k * np.cos(inc) * t_s)[:, None]
    u = phase_rad[None, :] + (n + k * (3.0 - 4.0 * np.sin(inc) ** 2)) * t_s[:, None]
    x, y = np.cos(u), np.sin(u) * np.cos(inc)
    return a * np.stack(
        [np.cos(raan) * x - np.sin(raan) * y, np.sin(raan) * x + np.cos(raan) * y,
         np.sin(u) * np.sin(inc)], axis=-1)  # fmt: skip


def invariant_latitude(t0: int, n: int) -> np.ndarray:
    """``(n, PHASES)`` invariant latitude [deg] on the time grid from Unix second ``t0``."""
    epoch = dt.datetime.fromtimestamp(t0, dt.UTC)
    axis = dipole_axis(decimal_year(epoch))
    phase = 2 * np.pi * np.arange(PHASES) / PHASES
    out = np.empty((n, PHASES))
    for a in range(0, n, 20_000):  # in pieces, for memory
        t = np.arange(a, min(a + 20_000, n), dtype=np.int64) * STEP_S
        r = orbit_gcrs(epoch, t.astype(float), phase)
        m = gcrs_to_itrs_matrices(epoch, t * 10**9)
        out[a : a + len(t)] = invariant_latitude_deg(rotate(m, r), axis)
    return out


# ---------------------------------------------------------------- measured inputs


@dataclass
class Inputs:
    """Monthly GOES flux and SYM-H on the 5-min grid, read when first needed."""

    goes_dirs: list[Path]
    omni_dirs: list[Path]
    flux_months: dict[Month, tuple[int | None, np.ndarray]] = field(default_factory=dict)
    sym_months: dict[Month, np.ndarray] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # name: sha256

    def _find(self, dirs: list[Path], name: str) -> Path | None:
        return next((d / name for d in dirs if (d / name).exists()), None)

    def _note(self, p: Path) -> None:
        self.files[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()

    @staticmethod
    def bounds(m: Month) -> tuple[int, int]:
        return (seconds(f"{m[0]}-{m[1]:02d}-01"),
                seconds(f"{m[0] + m[1] // 12}-{m[1] % 12 + 1:02d}-01"))  # fmt: skip

    def flux(self, m: Month) -> tuple[int | None, np.ndarray]:
        if m not in self.flux_months:
            lo, hi = self.bounds(m)
            got: tuple[int | None, np.ndarray] = (None, np.full((hi - lo) // 300, np.nan))
            for sat in mk.order(m):
                p = self._find(self.goes_dirs, mk.goes_name(sat, m))
                if p is None:
                    continue
                t, x = mk.read_goes(p)
                k, rest = np.divmod(t // 10**9 - lo, 300)
                ok = (rest == 0) & (k >= 0) & (k < len(got[1]))
                y = np.full(len(got[1]), np.nan)
                y[k[ok]] = x[ok]
                if np.isfinite(y).mean() >= MIN_VALID:
                    got = (sat, y)
                    self._note(p)
                    break
            self.flux_months[m] = got
        return self.flux_months[m]

    def sym_h(self, m: Month) -> np.ndarray:
        if m not in self.sym_months:
            lo, hi = self.bounds(m)
            y = np.full((hi - lo) // 300, np.nan)
            p = self._find(self.omni_dirs, mk.omni_file(m).name)
            if p is not None:
                x = omni.read_file(p).values["sym_h_nt"].reshape(-1, 5)
                c = np.isfinite(x).sum(axis=1)
                y = np.where(c > 0, np.nansum(x, axis=1) / np.maximum(c, 1), np.nan)
                self._note(p)
            self.sym_months[m] = y
        return self.sym_months[m]

    def window(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[int]]:
        """(record starts, flux, SYM-H, satellites) of the whole months that hold [a, b)."""
        m: Month = (dt.datetime.fromtimestamp(a, dt.UTC).year,
                    dt.datetime.fromtimestamp(a, dt.UTC).month)  # fmt: skip
        ts, fs, ss, sats = [], [], [], []
        while (lo := self.bounds(m)[0]) < b:
            sat, f = self.flux(m)
            ts.append(lo + 300 * np.arange(len(f)))
            fs.append(f)
            ss.append(self.sym_h(m))
            sats += [] if sat is None else [sat]
            m = (m[0] + m[1] // 12, m[1] % 12 + 1)
        return np.concatenate(ts), np.concatenate(fs), np.concatenate(ss), sorted(set(sats))


def fit_forecast() -> PB:
    """P-B/q50 as in ``make_past_storms.py``. It uses the flux only, so OMNI is left out."""
    g = goes.load("DS-08")
    none = {k: np.array([]) for k in ("sym_h_nt", "ae_nt", "bz_gsm_nt")}
    grid = build_grid(g, omni.OmniSeries(np.array([], dtype=np.int64), none))
    return PB(0.5).fit(features(grid), target(grid, 3600))


def forecast(flux: np.ndarray, pb: PB) -> np.ndarray:
    """Forecast of the next-hour maximum [pfu] issued with each record. P-B looks at two features
    only; filling just these keeps eleven years of records small in memory."""
    log = np.log10(np.maximum(flux, FLOOR_PFU))
    x = np.full((len(flux), len(FEATURES)), np.nan)
    x[:, I_LEVEL] = log
    x[12:, I_D60] = log[12:] - log[:-12]
    out: np.ndarray = 10.0 ** pb.predict(x)
    return out


# ---------------------------------------------------------------- rules


def alarm(risk: np.ndarray, step_s: int = STEP_S) -> np.ndarray:
    """True while the project's supervisor, without per-pass protection, keeps the payload off.
    ``risk``: forecast over the limit, NaN = no forecast."""
    sup = Supervisor(SupervisorSettings())
    out = np.zeros(len(risk), dtype=bool)
    ns = step_s * 10**9
    for k, x in enumerate(risk.tolist()):
        r = None if x != x else x
        sup.update(k * ns, battery_fraction=1.0, critical_flags=(), forecast_enabled=True,
                   risks={"radiation": r, "navcomms": 0.0, "orbital": 0.0})  # fmt: skip
        out[k] = sup.mode in (PROTECTIVE, RECOVERY)
    return out


def after(off: np.ndarray, steps: int) -> np.ndarray:
    """Off time with a warm-up: also off for ``steps`` after each switch-on (axis 0)."""
    if steps == 0:
        return off
    c = np.concatenate([np.zeros((1, *off.shape[1:]), dtype=np.int64), np.cumsum(off, axis=0)])
    k = np.arange(len(off))
    out: np.ndarray = c[k + 1] - c[np.maximum(k - steps, 0)] > 0
    return out


def near_track(lam: np.ndarray, steps: int) -> np.ndarray:
    """Largest value within ``steps`` before or after (axis 0)."""
    ahead = forward_window_max(lam, steps + 1)
    back = forward_window_max(lam[::-1].copy(), steps + 1)[::-1]
    out: np.ndarray = np.maximum(ahead, back)
    return out


def edges(sym: np.ndarray) -> np.ndarray:
    cut = CutoffModel(ACCESS.quiet_cutoff_deg, ACCESS.storm_slope_deg_per_nt, ACCESS.max_shift_deg)
    return np.array([cut.cutoff_deg(None if x != x else x) for x in sym.tolist()])


def event(e: dict[str, str], data: Inputs, pb: PB, restart_h: float) -> list[dict[str, Any]]:
    """One row per limit: hours, as means over the phases, and the values of each phase."""
    start, end = seconds(e["start_utc"]), seconds(e["end_utc"])
    t0 = (start - PAD_S) // STEP_S * STEP_S
    n = (end + TAIL_S - t0) // STEP_S
    t = t0 + STEP_S * np.arange(n)
    rt, rf, rs, sats = data.window(t0 - 3600, end + TAIL_S)
    now = (t - rt[0]) // 300
    seen = (t - LATENCY_NS // 10**9 - rt[0]) // 300  # the latest record that has arrived
    fc = forecast(rf, pb)[seen]
    lam = invariant_latitude(t0, n)
    has_sym = bool(np.isfinite(rs[now]).mean() > 0.5)
    ahead = forward_window_max(lam, int(ACCESS.horizon_s) // STEP_S + 1)
    guard = near_track(lam, int(PASS.guard_s) // STEP_S)
    inside = (t >= start) & (t < end)
    h = STEP_S / 3600
    before = (rt >= start - 1800) & (rt < start)
    rows: list[dict[str, Any]] = []
    alarms = {x: alarm(fc / x) for x in LIMITS_PFU}
    for name, sym in (("", rs), ("quiet_", np.where(np.isfinite(rs), rs, 0.0))):
        true, est = edges(sym[now])[:, None], edges(sym[seen])[:, None]
        region = lam >= true
        clear = guard < est - PASS.margin_deg
        # the radiation input is zero where the track stays clear for an hour: never on this orbit
        assert not ((ahead < est)[inside]).any()
        for limit in LIMITS_PFU:
            hot = np.nan_to_num(rf[now], nan=-1.0) >= limit
            off_a = np.repeat(alarms[limit][:, None], PHASES, axis=1)
            off_b = off_a & ~clear
            danger = region & hot[:, None]
            near = (lam >= true - STRESS_DEG) & hot[:, None]
            v: dict[str, np.ndarray] = {
                "in_region_h": region, "danger_h": danger,
                "alarm_off_h": off_a, "pass_off_h": off_b,
                "alarm_open_h": danger & ~off_a, "pass_open_h": danger & ~off_b,
                "pass_open_extra_h": near & off_a & ~off_b,
                "alarm_off_restart_h": after(off_a, round(restart_h * 3600) // STEP_S),
            }  # fmt: skip
            for w in WARMUPS_MIN:
                v[f"alarm_off_{w}min_h"] = after(off_a, w * 60 // STEP_S)
                v[f"pass_off_{w}min_h"] = after(off_b, w * 60 // STEP_S)
            hours = {k: x[inside].sum(axis=0) * h for k, x in v.items()}
            if not name:
                rows.append({
                    "start_utc": e["start_utc"], "limit_pfu": limit, "mode": e["mode"],
                    "sym_h": "measured" if has_sym else "missing", "goes": "/".join(map(str, sats)),
                    "off_h": float(inside.sum() * h),
                    "flux_at_command_pfu": float(np.nanmean(rf[before])),
                    "peak_pfu": float(np.nanmax(rf[(rt >= start) & (rt < end)])),
                    "no_flux_h": float(np.isnan(rf[now][inside]).sum() * h),
                    "flux_h": float(hot[inside].sum() * h),
                    "entries": float(starts(off_b[inside]).mean()),
                    "_phase": hours,
                })  # fmt: skip
                rows[-1] |= {k: float(x.mean()) for k, x in hours.items()}
            else:
                row = rows[LIMITS_PFU.index(limit)]
                for k in ("in_region_h", "danger_h", "pass_off_h", "pass_open_h"):
                    row[name + k] = float(hours[k].mean())
    return rows


def starts(off: np.ndarray) -> np.ndarray:
    """Number of times that the payload goes off (axis 0)."""
    out: np.ndarray = (np.diff(off.astype(int), axis=0) > 0).sum(axis=0) + off[0]
    return out


# ---------------------------------------------------------------- totals


def totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Sums over events with the split of the time kept, and the spread over the phases."""
    keys = [k for k, v in rows[0].items() if k.endswith("_h") and isinstance(v, float)]
    s: dict[str, Any] = {k: sum(r[k] for r in rows) for k in keys}
    off = s["off_h"]
    s["kept_a_h"] = off - s["alarm_off_h"]
    s["kept_b_more_h"] = s["alarm_off_h"] - s["pass_off_h"]
    s["kept_a_restart_h"] = off - s["alarm_off_restart_h"]
    for w in WARMUPS_MIN:
        s[f"kept_a_{w}min_h"] = off - s[f"alarm_off_{w}min_h"]
        s[f"kept_b_more_{w}min_h"] = s[f"alarm_off_{w}min_h"] - s[f"pass_off_{w}min_h"]
    out: dict[str, Any] = {k: round(v, 3) for k, v in s.items()}
    out["share_of_time_off"] = {
        k: round(s[k] / off, 4)
        for k in ("flux_h", "in_region_h", "danger_h", "kept_a_h", "kept_b_more_h", "pass_off_h")
    }
    out["phase_min_max_h"] = {
        k: [round(float(f(sum(r["_phase"][k] for r in rows))), 2) for f in (np.min, np.max)]
        for k in ("in_region_h", "danger_h", "pass_off_h", "pass_open_h")
    }
    out["n_events"] = len(rows)
    out["peak_below_limit"] = sum(r["peak_pfu"] < r["limit_pfu"] for r in rows)
    out["switch_offs"] = round(sum(r["entries"] for r in rows), 1)
    return out


def outside(events: list[dict[str, str]], data: Inputs, pb: PB) -> dict[str, Any]:
    """The whole mission to 2017 on the 5-min grid: storm hours while no shutdown is logged."""
    a, b = seconds(MISSION_START), seconds(f"{LAST_YEAR + 1}-01-01")
    m, ts, fs = (2006, 6), [], []
    while (lo := data.bounds(m)[0]) < b:
        f = data.flux(m)[1]
        ts.append(lo + 300 * np.arange(len(f)))
        fs.append(f)
        m = (m[0] + m[1] // 12, m[1] % 12 + 1)
    t, f = np.concatenate(ts), np.concatenate(fs)
    fc = np.concatenate([[np.nan] * 2, forecast(f, pb)[:-2]])  # 10 min late
    use, off = t >= a, np.zeros(len(t), dtype=bool)
    for e in events:
        off |= (t >= seconds(e["start_utc"])) & (t < seconds(e["end_utc"]))
    out: dict[str, Any] = {"valid_share": round(float(np.isfinite(f[use]).mean()), 4)}
    for limit in LIMITS_PFU:
        hot = (np.nan_to_num(f, nan=-1.0) >= limit) & use
        up = alarm(fc / limit, 300) & use
        out[f"{limit:g}"] = {
            "flux_h_in_events": round(float((hot & off).sum()) / 12, 2),
            "flux_h_outside": round(float((hot & ~off).sum()) / 12, 2),
            "alarm_h_outside": round(float((up & ~off).sum()) / 12, 2),
        }  # fmt: skip
        if limit == MAIN_PFU:
            out[f"{limit:g}"]["pass_h_outside"] = round(pass_hours(t, up & ~off, data), 2)
    return out


def pass_hours(t: np.ndarray, up: np.ndarray, data: Inputs) -> float:
    """Off time per pass [h], mean over the phases, while the alarm ``up`` holds (5-min grid)."""
    edge = np.flatnonzero(np.diff(np.concatenate([[False], up, [False]]).astype(int)))
    g, total = int(PASS.guard_s) // STEP_S, 0.0
    for a, b in edge.reshape(-1, 2):
        t0, n = int(t[a]), (b - a) * 300 // STEP_S
        lam = near_track(invariant_latitude(t0 - g * STEP_S, n + 2 * g), g)[g : g + n]
        late = t0 + STEP_S * np.arange(n) - LATENCY_NS // 10**9
        rt, _, sym, _ = data.window(t0 - 3600, t0 + n * STEP_S)
        est = edges(sym[(late - rt[0]) // 300])[:, None]
        total += float((lam >= est - PASS.margin_deg).mean(axis=1).sum()) * STEP_S / 3600
    return total


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--goes", type=Path, nargs="+", required=True)
    ap.add_argument("--omni", type=Path, nargs="+", required=True)
    args = ap.parse_args()
    listed = read_events()
    events = [e for e in listed if int(e["start_utc"][:4]) <= LAST_YEAR]
    later = [e for e in listed if int(e["start_utc"][:4]) > LAST_YEAR]
    restart = float(np.median(restart_hours(events)))
    data, pb = Inputs(args.goes, args.omni), fit_forecast()
    rows = []
    for e in events:
        rows += event(e, data, pb, restart)
        r = rows[-len(LIMITS_PFU)]
        show = ("off_h", "flux_h", "danger_h", "alarm_off_h", "pass_off_h", "pass_open_h")
        print(e["start_utc"], {k: round(r[k], 1) for k in show}, flush=True)
    used = dict(sorted(data.files.items()))
    by = {f"{x:g}": [r for r in rows if r["limit_pfu"] == x] for x in LIMITS_PFU}
    main_rows = by[f"{MAIN_PFU:g}"]
    lost = [(seconds(e["start_utc"]) - seconds(e["lost_from_utc"])) / 3600
            for e in events if e["lost_from_utc"]]  # fmt: skip
    cmd = [r["flux_at_command_pfu"] for r in main_rows]
    git = git_state(ROOT)
    meta = {
        "experiment": "CALIPSO's logged storm shutdowns and per-pass protection (DL-198)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "events_sha256": hashlib.sha256(EVENTS.read_bytes()).hexdigest(),
        "orbit": {"altitude_km": ALTITUDE_M / 1000, "inclination_deg": INCLINATION_DEG,
                  "ascending_node_h": NODE_H, "phases": PHASES, "step_s": STEP_S},
        "rule": {"margin_deg": PASS.margin_deg, "guard_s": PASS.guard_s, "forecast": "P-B/q50",
                 "latency_s": LATENCY_NS // 10**9, "stress_deg": STRESS_DEG},
        "restart_h_from_log": [round(x, 2) for x in restart_hours(events)],
        "restart_h_median": round(restart, 2),
        "lost_before_command": {"n": len(lost), "hours": round(sum(lost), 2)},
        "flux_at_command_pfu": {k: round(float(np.percentile(cmd, q)), 2)
                                for k, q in (("min", 0), ("median", 50), ("max", 100))},
        "events_later": {"n": len(later), "days_off": round(sum(
            seconds(e["end_utc"]) - seconds(e["start_utc"]) for e in later) / 86400, 2)},
        "limits_pfu": {k: totals(v) for k, v in by.items()},
        "main_with_sym_h": totals([r for r in main_rows if r["sym_h"] == "measured"]),
        "main_without_sym_h": totals([r for r in main_rows if r["sym_h"] == "missing"]),
        "outside_events": outside(events, data, pb),
        "input_files_sha256": used,
    }  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "calipso_shutdowns.csv").open("w", newline="") as f:
        cols = [k for k in rows[0] if k != "_phase"]
        w = csv.DictWriter(f, cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows({k: round(x, 3) if isinstance(x, float) else x for k, x in r.items()}
                    for r in rows)  # fmt: skip
    (args.out / "calipso_shutdowns_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps({k: v for k, v in meta.items() if k != "input_files_sha256"}, indent=2))


if __name__ == "__main__":
    main()
