"""Recorded diagnostics for three unrecorded explanations (DL-146 item 4; DL-124, DL-129).

Each explanation was reported earlier from unrecorded reruns. Here it is stated as
hypotheses before the run, measured from committed code, and reported as confirmed,
refuted or undecided. Storm, planner and seed as recorded: 23 - 24 Mar 2024, B4, seed 1,
the spread setup of ``spread_formation.py`` (crosslink range 6 000 km).

**D1 (N5, DL-129): why trailing spacecraft are protected late.** Runs: the baseline at
20, 2 000 and 5 000 km, and the 20 km formation shifted 5 000 km back along track
(start argument of latitude moved back by 5 000 km of arc). Per spacecraft, around the
storm onset (the first crossing of the lowest tolerance, 50 pfu): the time the measured
flux first reaches its own tolerance (no access), the time its own radiation input first
reaches the protect ratio (forecast with look-ahead access, as the agent receives it), its
first PROTECTIVE entry, its first hazard step, and its unprotected hazard. Hypotheses:
(D1a) at every spacing all four spacecraft enter protection at the same tick; (D1b) each
entry is the tick at which its input first reaches the protect ratio; (D1c) the measured
flux reaches the tolerance 300 - 600 s before that; (D1d) a spacecraft has unprotected
hazard only if it is in access (has hazard) between those two times; (D1e) shifted 5 000
km back, the 20 km formation's leader sc00 has 140 s of unprotected hazard.
Added after an unrecorded preview of this script (2026-12-22), as splits of the same
measurements, not as new hypotheses: D1a is also checked within each tolerance, D1d on the
unprotected runs that start before the spacecraft's protective entry (onset runs), and
every unprotected run is placed before or after that entry (D1f).

**D2 (DL-124 R6): the re-sync's byte rise at 5 000 km.** Runs: B4 and B4 + re-sync,
QUIET and baseline at 5 000 km, and QUIET at 20 km. Per run, STATUS messages and their
bytes with and without the claims field. Hypotheses: (D2a) the STATUS count is the same
with and without the re-sync; (D2b) the whole byte rise is the claims field; (D2c) the
field costs 12 bytes plus 11 per task ID; (D2d) at 5 000 km QUIET a STATUS claims 5.3
tasks on average, against 1.33 at 20 km.

**D3 (DL-124 R3): the re-sync's added duplicates at 2 000 km.** Runs: B4 and B4 +
re-sync, QUIET and baseline at 2 000 km (and the 5 000 km runs of D2). Per duplicate: the
spacecraft that completed the task first, the one that repeated it, and whether the two
had line of sight at any step of either observation. Hypotheses: (D3a) every duplicate the
re-sync adds is a task sc00 completed and sc03 repeated; (D3b) sc00 and sc03 never have
line of sight; (D3c) at 5 000 km the re-sync adds no duplicates.

**Unchanged behaviour.** Every run except the two in ``UNRECORDED`` repeats a recorded run
of ``spread_formation.py`` or ``resync_comparison.py``. Its configuration hash, utility,
completions, duplicates and bytes must equal the recorded ones (the spread runs hold no
bytes, and no duplicates for QUIET). The runs are written first, without verdicts if any
differs, and the script then stops.

Writes ``recorded_diagnostics.json`` and ``recorded_diagnostics_meta.json`` to ``--out``.

    uv run python scripts/experiments/recorded_diagnostics.py --out /tmp/diagnostics
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from negative_results import _hazard, mode_at, mode_mask, runs_of  # noqa: E402
from resumable import provenance, run_jobs  # noqa: E402
from resync_comparison import SYNC, recorded_by_hash, recorded_differences  # noqa: E402
from spread_formation import config as spread_config  # noqa: E402

SHIFT_KM = 5000.0
ALT_KM = 525.0
R_EQ_KM = 6378.137
LOW_TOL = 50.0
Job = tuple[str, float, str, str]  # (name, spacing_km, arm, variant)
JOBS: tuple[Job, ...] = (
    ("d1_20km", 20.0, "baseline", "b4"),
    ("d1_20km_shifted", 20.0, "baseline", "b4"),
    ("d1_2000km", 2000.0, "baseline", "b4"),
    ("d1_5000km", 5000.0, "baseline", "b4"),
    ("d2_5000km_quiet_b4", 5000.0, "quiet", "b4"),
    ("d2_5000km_quiet_resync", 5000.0, "quiet", "b4_resync"),
    ("d2_5000km_baseline_resync", 5000.0, "baseline", "b4_resync"),
    ("d2_20km_quiet_b4", 20.0, "quiet", "b4"),
    ("d2_20km_quiet_resync", 20.0, "quiet", "b4_resync"),
    ("d3_2000km_quiet_b4", 2000.0, "quiet", "b4"),
    ("d3_2000km_quiet_resync", 2000.0, "quiet", "b4_resync"),
    ("d3_2000km_baseline_resync", 2000.0, "baseline", "b4_resync"),
)

RECORDED = ("spread_runs.csv", "resync_runs.csv")
UNRECORDED = ("d1_20km_shifted", "d2_20km_quiet_resync")  # configurations first run here


def shift_deg(km: float = SHIFT_KM) -> float:
    """Argument-of-latitude change for ``km`` of arc at the mean radius."""
    return math.degrees(km / (R_EQ_KM + ALT_KM))


def config(job: Job) -> dict[str, Any]:
    name, km, arm, variant = job
    raw = copy.deepcopy(spread_config(km, arm, 1))
    if name.endswith("_shifted"):
        ro = raw["reference_orbit"]
        ro["start_argument_of_latitude_deg"] = round(
            (float(ro["start_argument_of_latitude_deg"]) - shift_deg()) % 360.0, 6
        )
        raw["scenario_id"] += "_shifted5000km"
    if variant == "b4_resync":
        raw["agents"]["ownership_sync"] = dict(SYNC)
    return raw


def run_one(job: Job) -> dict[str, Any]:
    from astramesh.communications.messages import MessageType
    from astramesh.communications.network import connectivity_graph
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios import kernel as kmod
    from astramesh.scenarios import nominal_operations as nops

    cfg = parse_scenario(config(job))
    assert isinstance(cfg, NominalOperationsScenario)
    cap: dict[str, Any] = {"status": []}
    orig_send, orig_geo, orig_kernel = (
        kmod.AgentKernel.send,
        nops.geometry_products,
        nops.make_kernel,
    )

    def send(self: Any, msg: Any, now: int) -> None:
        if msg.msg_type is MessageType.STATUS:
            cl = msg.payload.get("claims")
            bare = replace(msg, payload={k: v for k, v in msg.payload.items() if k != "claims"})
            cap["status"].append((msg.size_bytes, bare.size_bytes,
                                   len(cl) if isinstance(cl, tuple) else None))  # fmt: skip
        orig_send(self, msg, now)

    def geo(*a: Any, **k: Any) -> Any:
        cap["geo"] = orig_geo(*a, **k)
        return cap["geo"]

    def make_kernel(*a: Any, **k: Any) -> Any:
        cap["kernel"] = orig_kernel(*a, **k)
        return cap["kernel"]

    kmod.AgentKernel.send = send  # type: ignore[method-assign]
    nops.geometry_products, nops.make_kernel = geo, make_kernel
    try:
        t0 = time.perf_counter()
        run = nops.run_nominal_operations(cfg, RandomStreams(cfg.random.seed), EventLog())
        wall = time.perf_counter() - t0
    finally:
        kmod.AgentKernel.send = orig_send  # type: ignore[method-assign]
        nops.geometry_products, nops.make_kernel = orig_geo, orig_kernel
    ids = sorted(run.agents)
    st = cap["status"]
    out: dict[str, Any] = {
        "job": list(job), "config_hash": cfg.config_hash(), "wall_s": round(wall, 1),
        "utility": run.summary["operations"]["utility"],
        "n_completed": run.summary["operations"]["n_completed"],
        "n_duplicates": run.summary["operations"]["n_duplicates"],
        "bytes_sent": run.summary["network"]["bytes_sent"],
        "status_count": len(st), "status_bytes": sum(s[0] for s in st),
        "status_bytes_without_claims": sum(s[1] for s in st),
        "claims_cost_fit": _claims_fit(st),
        "mean_claims_per_status": (float(np.mean([s[2] for s in st if s[2] is not None]))
                                   if any(s[2] is not None for s in st) else None),
    }  # fmt: skip
    k = cap["kernel"]
    seg = sorted(run.segments, key=lambda g: (g.stop_tick, g.spacecraft))
    first: dict[str, Any] = {}
    dups = []
    for g in seg:
        if g.outcome == "completed":
            first[g.task_id] = g
        elif g.outcome == "duplicate":
            f = first[g.task_id]
            ticks = range(min(f.start_tick, g.start_tick), max(f.stop_tick, g.stop_tick))
            los = any(k.y is not None and connectivity_graph(ids, k.y[t, :, :3], k.links)
                      .has_edge(f.spacecraft, g.spacecraft) for t in ticks)  # fmt: skip
            dups.append({"task": g.task_id, "first": f.spacecraft, "repeat": g.spacecraft,
                         "line_of_sight": los})  # fmt: skip
    out["duplicates"] = dups
    sample = range(0, k.y.shape[0], 6)  # every minute
    pairs = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :]]
    hits = dict.fromkeys(pairs, 0)
    for t in sample:
        g = connectivity_graph(ids, k.y[t, :, :3], k.links)
        for a, b in pairs:
            hits[(a, b)] += int(g.has_edge(a, b))
    out["line_of_sight_fraction"] = {f"{a}-{b}": round(n / len(sample), 4)
                                     for (a, b), n in hits.items()}  # fmt: skip
    if cfg.environment is not None:
        out["onset"] = _onset(cfg, run, cap["geo"], ids)
    return out


def _claims_fit(st: list[tuple[int, int, int | None]]) -> dict[str, Any] | None:
    """Least-squares fit of claims-field bytes = a + b * n_claims over the STATUS messages."""
    xs = [(s[2], s[0] - s[1]) for s in st if s[2] is not None]
    if len(xs) < 2 or len({x for x, _ in xs}) < 2:
        return None
    n = np.array([x for x, _ in xs], dtype=float)
    y = np.array([v for _, v in xs], dtype=float)
    b, a = np.polyfit(n, y, 1)
    resid = float(np.max(np.abs(y - (a + b * n))))
    return {"a": round(float(a), 3), "b": round(float(b), 3), "max_abs_residual": resid}


def _onset(cfg: Any, run: Any, geo: Any, ids: list[str]) -> dict[str, Any]:
    from astramesh.agents.supervisor import PROTECTIVE, RECOVERY
    from astramesh.core.clock import seconds_to_ns
    from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
    from astramesh.forecast.access import CutoffModel, forward_window_max
    from astramesh.forecast.replay import StormSeries
    from astramesh.scenarios.nominal_operations import replay_risks

    rp = cfg.environment.replay
    series = StormSeries.load(rp.series_file, rp.series_sha256)
    epoch_ns = int(cfg.time.epoch_utc.timestamp()) * 10**9
    t_ns = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64)
    t_s = t_ns / 1e9
    step = cfg.time.time_step_s
    truth = np.array([np.nan if (f := series.truth(epoch_ns + int(t))) is None else f
                      for t in t_ns])  # fmt: skip
    onset_k = int(np.flatnonzero(np.nan_to_num(truth, nan=-1.0) >= LOW_TOL)[0])
    lo, hi = max(onset_k - 6 * 360, 0), min(onset_k + 12 * 360, len(t_ns) - 1)
    acc = rp.access
    cut = CutoffModel(acc.quiet_cutoff_deg, acc.storm_slope_deg_per_nt, acc.max_shift_deg)
    lam = invariant_latitude_deg(geo.r_itrs, dipole_axis(decimal_year(cfg.time.epoch_utc)))
    track_max = forward_window_max(lam, seconds_to_ns(acc.horizon_s) // seconds_to_ns(step) + 1)
    hz = _hazard(cfg, run, geo)
    tr = run.summary["protection"]["transitions"]
    protect = cfg.supervisor.protect_exposure_ratio
    out: dict[str, Any] = {"onset_s": float(t_s[onset_k])}
    for j, a in enumerate(ids):
        tol = rp.tolerance_pfu(j)
        meas = next((k for k in range(lo, hi) if truth[k] >= tol), None)
        inp = None
        for k in range(lo, hi):
            tu = epoch_ns + int(t_ns[k])
            rad = replay_risks(cfg, series, tu, j)[0]
            if rad is not None and track_max[k, j] < cut.cutoff_deg(series.indices(tu)[0]):
                rad = 0.0
            if rad is not None and rad >= protect:
                inp = k
                break
        ent = next((x["t_s"] for x in tr[a] if x["to"] == PROTECTIVE
                    and t_s[lo] <= x["t_s"] <= t_s[hi]), None)  # fmt: skip
        first_hz = next((k for k in range(lo, hi) if hz[k, j]), None)
        prot = mode_mask(tr[a], t_s, (PROTECTIVE, RECOVERY))
        unp = hz[lo:hi, j] & ~prot[lo:hi]
        between = (meas is not None and inp is not None
                   and bool(hz[min(meas, inp):max(meas, inp), j].any()))  # fmt: skip
        out[a] = {
            "tolerance_pfu": tol,
            "measured_cross_s": None if meas is None else float(t_s[meas]),
            "input_cross_s": None if inp is None else float(t_s[inp]),
            "protective_entry_s": ent,
            "first_hazard_s": None if first_hz is None else float(t_s[first_hz]),
            "unprotected_hazard_s": float(unp.sum()) * step,
            "unprotected_runs": [
                {"start_s": float(t_s[lo + x]), "end_s": float(t_s[lo + y]),
                 "before_entry": ent is None or float(t_s[lo + x]) < ent,
                 "mode_at_start": mode_at(tr[a], float(t_s[lo + x]))}
                for x, y in runs_of(unp)
            ],
            "hazard_between_crossings": between,
        }  # fmt: skip
    return out


def verdicts(res: dict[str, dict[str, Any]]) -> dict[str, Any]:
    v: dict[str, Any] = {}
    d1 = {n: res[n]["onset"] for n in ("d1_20km", "d1_2000km", "d1_5000km", "d1_20km_shifted")}
    ids = sorted(k for k in d1["d1_20km"] if k.startswith("sc"))
    v["D1a_same_entry_tick_all"] = {
        n: len({o[a]["protective_entry_s"] for a in ids}) == 1 for n, o in d1.items()
    }
    v["D1a_same_entry_tick_within_tolerance"] = {
        n: all(len({o[a]["protective_entry_s"] for a in ids
                    if o[a]["tolerance_pfu"] == tol}) == 1
               for tol in {o[a]["tolerance_pfu"] for a in ids})
        for n, o in d1.items()
    }  # fmt: skip
    v["D1b_entry_is_input_cross"] = {
        n: all(o[a]["protective_entry_s"] == o[a]["input_cross_s"] for a in ids)
        for n, o in d1.items()
    }
    v["D1c_input_minus_measured_s"] = {
        n: {a: (None if o[a]["measured_cross_s"] is None or o[a]["input_cross_s"] is None
                else o[a]["input_cross_s"] - o[a]["measured_cross_s"]) for a in ids}
        for n, o in d1.items()
    }  # fmt: skip
    v["D1d_onset_unprotected_only_with_hazard_between"] = {
        n: all(any(r["before_entry"] for r in o[a]["unprotected_runs"])
               <= o[a]["hazard_between_crossings"] for a in ids)
        for n, o in d1.items()
    }  # fmt: skip
    v["D1f_unprotected_s_by_place"] = {
        n: {a: {"onset": sum(r["end_s"] - r["start_s"] for r in o[a]["unprotected_runs"]
                             if r["before_entry"]),
                "after_entry": sum(r["end_s"] - r["start_s"] for r in o[a]["unprotected_runs"]
                                   if not r["before_entry"])} for a in ids}
        for n, o in d1.items()
    }  # fmt: skip
    v["D1e_shifted_sc00_unprotected_s"] = d1["d1_20km_shifted"]["sc00"]["unprotected_hazard_s"]
    q, r = res["d2_5000km_quiet_b4"], res["d2_5000km_quiet_resync"]
    v["D2a_same_status_count"] = q["status_count"] == r["status_count"]
    rise = r["bytes_sent"] - q["bytes_sent"]
    claims = r["status_bytes"] - r["status_bytes_without_claims"]
    v["D2b_rise_equals_claims_bytes"] = {"rise": rise, "claims_bytes": claims,
                                         "equal": rise == claims}  # fmt: skip
    v["D2c_claims_cost_fit"] = r["claims_cost_fit"]
    v["D2d_mean_claims"] = {
        "5000km_quiet": r["mean_claims_per_status"],
        "20km_quiet": res["d2_20km_quiet_resync"]["mean_claims_per_status"],
    }
    added = []
    refs = {"quiet": res["d3_2000km_quiet_b4"], "baseline": res["d1_2000km"]}  # B4 as recorded
    for arm, b in refs.items():
        rs = res[f"d3_2000km_{arm}_resync"]
        base = {(d["task"], d["first"], d["repeat"]) for d in b["duplicates"]}
        added += [d for d in rs["duplicates"] if (d["task"], d["first"], d["repeat"]) not in base]
    v["D3a_added_duplicates_by_pair"] = _count(f"{d['first']}->{d['repeat']}" for d in added)
    v["D3b_sc00_sc03_line_of_sight_fraction"] = res["d3_2000km_quiet_resync"][
        "line_of_sight_fraction"
    ].get("sc00-sc03")
    v["D3c_5000km_duplicates"] = {n: res[n]["n_duplicates"] for n in
                                  ("d2_5000km_quiet_b4", "d2_5000km_quiet_resync",
                                   "d1_5000km", "d2_5000km_baseline_resync")}  # fmt: skip
    return v


def check_recorded(res: dict[str, dict[str, Any]]) -> list[str]:
    """Runs that do not reproduce the recorded run of the same configuration."""
    rec = recorded_by_hash(RECORDED)
    return [x for n, r in res.items() if n not in UNRECORDED
            for x in recorded_differences(n, r, rec)]  # fmt: skip


def _count(items: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for x in items:
        out[x] = out.get(x, 0) + 1
    return out


def main() -> None:
    from astramesh.evaluation.manifest import git_state

    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    prov = provenance(ROOT, Path(__file__))
    done = {
        j: (r, reused) for j, r, reused in run_jobs(run_one, JOBS, args.out, args.workers, prov)
    }
    res = {j[0]: done[j][0] for j in JOBS}
    bad = check_recorded(res)
    v = None if bad else verdicts(res)
    (args.out / "recorded_diagnostics.json").write_text(
        json.dumps({"verdict_inputs": v, "runs": res}, indent=1, default=str) + "\n"
    )
    if bad:
        raise SystemExit("behaviour changed (runs kept, no verdicts):\n" + "\n".join(bad))
    git = git_state(ROOT)
    meta = {"experiment": "Recorded diagnostics D1 - D3 (DL-146 item 4)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
            "n_runs_kept_from_interrupted_attempts": sum(u for _, u in done.values()),
            "shift_deg": shift_deg(), "jobs": [list(j) for j in JOBS],
            "config_hashes": {n: r["config_hash"] for n, r in res.items()},
            "checked_against_recorded": {"files": list(RECORDED),
                                         "runs": len(res) - len(UNRECORDED)},
            "total_wall_s": round(time.perf_counter() - t0, 1)}  # fmt: skip
    (args.out / "recorded_diagnostics_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(v, indent=1, default=str))


if __name__ == "__main__":
    main()
