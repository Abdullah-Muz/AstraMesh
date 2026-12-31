"""What the May 2024 video shows, recorded from full simulations (DL-263).

One storm (May 2024, one of the 14 test storms of DL-257), a fifth of the limits, a restart of
15 min and four runs with B3 + timeout and seed 1:

* ``baseline``: the conventional shutdown with the belt map.
* ``together``: per pass with belt map, wider zone and few switch-ons chosen on board (DL-257).
* ``baseline_lost`` and ``together_lost``: the same, but satellite 4 falls silent for good at
  ``LOST_H``. An example to look at, not a test: faults were studied on other storms (DL-262).

The first two must repeat the science of ``docs/results/all_together_test_full.csv`` if that is
there.
Written are the hours of the video only: orbit, flux, danger zone, the areas of the belt, when each
payload has power and is ready, and every observation.

    uv run python scripts/experiments/video_trace.py --out <dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import all_together as at
import lower_limits as ll
import make_belt_map as mk
import online_switching as on
import online_switching_sim as sim
import past_storms_comparison as ps
import recent_gain as rg
import shutdown_ceiling as ceiling
import wider_zone_full as wf
from demo_trace import geocentric_lat_lon
from resumable import provenance, run_jobs

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BeltAtHeight,
    BeltMap,
    Field,
    geodetic,
    track_flux,
    trapped,
    weakest_at_foot,
)
from astramesh.dynamics.radiation_belt import coordinates_in_box as coordinates

STORM, RESTART_MIN = "20240508", 15
START_H, STOP_H = 60.0, 73.0  # hours after the start of the run
LOST, LOST_H = 3, 69.5
FRAME_S, GRID_DEG = 60, 2.0
ARMS = ("baseline", "together", "baseline_lost", "together_lost")
OUT = "video_trace.json"
FULL = ps.ROOT / "docs/results/all_together_test_full.csv"
Array = np.ndarray


def runs(mask: Array, step_s: int) -> list[list[list[float]]]:
    """By spacecraft, the stretches [start, stop) in seconds."""
    out: list[list[list[float]]] = [[] for _ in range(mask.shape[1])]
    for j, a, b in on.sb.runs(mask):
        out[j].append([a * step_s, b * step_s])
    return out


def inside(stretches: list[list[list[float]]]) -> list[list[list[float]]]:
    lo, hi = 3600 * START_H, 3600 * STOP_H
    return [[x for x in own if x[1] > lo and x[0] < hi] for own in stretches]


def silenced(c: at.Case, heard: Array, step: int) -> Array:
    """Satellite ``LOST`` is gone from this step on: no payload, no reports."""
    for of in (c.power, c.ready):
        for mask in of.values():
            mask[step:, LOST] = False
    c.view.allowed[step:, LOST] = False
    out = heard.copy()
    out[step:, :, LOST] = np.minimum(out[step:, :, LOST], step - 1)
    return out


def closed_grid(sc: Any, limit: float) -> dict[str, Any]:
    """On the ground below the orbit: where the belt map and the wider zone are closed."""
    igrf = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    lat = np.arange(-90.0, 90.0 + GRID_DEG / 2, GRID_DEG)
    lon = np.arange(-180.0, 180.0 + GRID_DEG / 2, GRID_DEG)
    la, lo = np.meshgrid(np.radians(lat), np.radians(lon), indexing="ij")
    radius = float(np.linalg.norm(sc.geo.r_itrs[0, 0]))
    r = radius * np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)
    gla, glo, height = geodetic(r / 1e3)
    grid = BeltAtHeight.build(igrf, float(height.mean()))
    zone = trapped(*coordinates(grid, gla, glo), weakest_at_foot(igrf))
    known = track_flux(BeltMap.load(mk.OUT), igrf, r) >= limit
    wide = known | zone
    return {"lat_deg": lat.tolist(), "lon_deg": lon.tolist(),
            "map": known.astype(int).tolist(), "zone": wide.astype(int).tolist()}  # fmt: skip


def run_arm(arm: str) -> dict[str, Any]:
    import astramesh.agents.agent as agent_module
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    rule, lost = arm.split("_")[0], arm.endswith("_lost")
    with rg.with_recent():
        sc = ceiling.scene(STORM)
        raw = wf.config(STORM, *(("map", "baseline") if rule == "baseline"
                                 else ("alarm", "per_pass")))  # fmt: skip
        if lost:
            raw["faults"] = [{
                "fault_id": "F1", "type": "unavailable", "spacecraft": [f"sc{LOST:02d}"],
                "start_s": 3600.0 * LOST_H, "cause": "injected (DL-263)",
                "observability": "effects_only", "consequences": "see DL-263"}]  # fmt: skip
        cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    each, heard = at.cases(sc, STORM)
    c, step = each[RESTART_MIN], sc.step_s
    if lost:
        heard = silenced(c, heard, round(3600 * LOST_H) // step)
    name = rule
    if rule != "baseline":
        at.decide(c, RESTART_MIN, at.CHOSEN, at.BUDGET, heard)
        name = f"{at.CHOSEN}|{at.BUDGET}"
    ready, power, v = c.ready[name], c.power[name], c.view
    events, original = EventLog(), agent_module.Supervisor
    made: Any = sim.powered_supervisor(ready, cfg.time.clock_spec().step_ns)
    agent_module.Supervisor = made
    try:
        run = run_nominal_operations(cfg, RandomStreams(cfg.random.seed), events,
                                     keep_trace=False)  # fmt: skip
    finally:
        agent_module.Supervisor = original
    tasks, _ = on.fixed_slots(sc)
    prio = {t.task_id: t.priority for t in tasks}
    lo, hi = 3600 * START_H, 3600 * STOP_H
    seen = [{"spacecraft": int(g.spacecraft[2:]), "task": g.task_id, "priority": prio[g.task_id],
             "start_s": g.start_tick * step, "stop_s": g.stop_tick * step, "outcome": g.outcome}
            for g in run.segments if lo <= g.start_tick * step < hi]  # fmt: skip
    out: dict[str, Any] = {
        "config_hash": cfg.config_hash(), "utility": run.summary["operations"]["utility"],
        "possible": on.science(ready, v), "quiet": on.science(np.ones_like(ready), v),
        "power_s": inside(runs(power, step)), "ready_s": inside(runs(ready, step)),
        "observations": seen,
        "handed_over": [{"t_s": e.time_ns / 1e9, "to": e.source, "from": e.data.get("from"),
                         "task": e.data.get("task")} for e in events._events
                        if e.kind == "task_taken_over" and lo <= e.time_ns / 1e9 < hi],
    }  # fmt: skip
    if arm != "together":
        return out
    k = np.arange(round(lo) // step, round(hi) // step + 1, FRAME_S // step)
    lat, lon = geocentric_lat_lon(sc.geo.r_itrs[k])
    epoch_ns = int(cfg.time.epoch_utc.timestamp()) * 10**9
    limits = [sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(ready.shape[1])]
    danger = at.in_danger(sc, len(ready))
    out["shared"] = {
        "epoch_utc": cfg.time.epoch_utc.isoformat(), "limits_pfu": limits,
        "altitude_km": cfg.reference_orbit.mean_altitude_km,
        "t_s": (k * step).tolist(),
        "flux_pfu": [None if np.isnan(x) else round(float(x), 2) for x in sc.flux[k]],
        "sym_h_nt": [sc.ser.sym_h_truth(epoch_ns + int(q) * step * 10**9) for q in k],
        "cutoff_deg": np.round(sc.true[k], 3).tolist(),
        "invariant_deg": np.round(sc.lam[k], 3).T.tolist(),
        "lat_deg": np.round(lat, 3).T.tolist(), "lon_deg": np.round(lon, 3).T.tolist(),
        "alarm_s": inside(runs(v.alarm, step)), "danger_s": inside(runs(danger, step)),
        "map_s": inside(runs(v.known[: len(ready)], step)),
        "zone_s": inside(runs(v.wide[: len(ready)], step)),
        "grid": closed_grid(sc, limits[0]),
    }  # fmt: skip
    return out


def exposed(ready: list[list[list[float]]], danger: list[list[list[float]]]) -> list[float]:
    """By spacecraft, the seconds with the payload ready while protons above its limit arrive."""
    return [sum(max(0.0, min(b, d) - max(a, c)) for a, b in own for c, d in bad)
            for own, bad in zip(ready, danger, strict=True)]  # fmt: skip


def check(arms: dict[str, Any]) -> None:
    """Raises if the runs differ where they must not, or from the recorded ones."""
    for rule in ("baseline", "together"):  # the same run until the satellite is lost
        a, b = ([g for g in arms[x]["observations"] if g["stop_s"] <= 3600 * LOST_H]
                for x in (rule, f"{rule}_lost"))  # fmt: skip
        if a != b:
            raise SystemExit(f"{rule}: differs before the satellite is lost")
    if FULL.exists():
        with FULL.open(newline="") as f:
            known = {r["arm"]: r for r in csv.DictReader(f)
                     if r["storm"] == STORM and r["warmup_s"] == str(60 * RESTART_MIN)}  # fmt: skip
        for arm in ("baseline", "together"):
            if (str(arms[arm]["utility"]), arms[arm]["config_hash"]) != (
                    known[arm]["utility"], known[arm]["config_hash"]):  # fmt: skip
                raise SystemExit(f"{arm}: not the recorded simulation")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git = ps.git_state(ps.ROOT)
    prov = provenance(ps.ROOT, Path(__file__))
    done = {arm: r for arm, r, _ in run_jobs(run_arm, ARMS, args.out, args.workers, prov)}
    arms = {a: done[a] for a in ARMS}
    check(arms)
    shared = arms["together"].pop("shared")
    for r in arms.values():
        r["exposed_s"] = exposed(r["ready_s"], shared["danger_s"])
    trace = {
        "description": "Hours of the May 2024 storm for the video: four full simulations.",
        "generated_by": "scripts/experiments/video_trace.py",
        "git_commit": git["commit"], "git_dirty": git["dirty"], "storm": STORM,
        "restart_s": 60 * RESTART_MIN, "rule": at.CHOSEN, "switch_ons_per_day": at.BUDGET,
        "window_s": [3600 * START_H, 3600 * STOP_H], "frame_s": FRAME_S,
        "lost": {"spacecraft": LOST, "t_s": 3600 * LOST_H}, **shared, "arms": arms,
    }  # fmt: skip
    (args.out / OUT).write_text(json.dumps(trace, separators=(",", ":")) + "\n")
    for arm, r in arms.items():
        made = [(g["spacecraft"] + 1, g["priority"], g["outcome"]) for g in r["observations"]]
        print(
            arm,
            "exposed",
            r["exposed_s"],
            r["utility"],
            "of",
            r["possible"],
            "possible, quiet",
            r["quiet"],
            made,
        )


if __name__ == "__main__":
    main()
