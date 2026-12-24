"""Quick check before a mixed-orbit study: could spacecraft on other orbits cover the science a
storm takes from the polar ones?

No planner is run. Each spacecraft is simulated alone (B0, seed 1) on the six held-out storms, for
its positions, its observation slots and its supervisor's modes. The rest is counting.

*Goal:* one observation of a region in each fixed slot of ``SLOT_H`` hours (a pass of one orbit
cannot be repeated by another, so the per-pass tasks of the earlier studies do not fit). The value
is the region's priority. A goal exists for a layout if some spacecraft of it can observe it with
no storm. Each goal is given in equal shares to every spacecraft that can observe it:

* static: the holder must do it itself, on any of its passes in the slot;
* reactive: if the holder cannot, another spacecraft may, on a pass that starts after a radio
  contact with the holder since the holder left the science modes;
* any: some spacecraft does it (bound: no assignment, everybody observes everything).

*Layouts* (four spacecraft, 525 km, limit 100 pfu unless named):
line (one polar orbit, same place), line_limits (the same with 100/100/50/200 pfu), planes (four
polar planes 45 deg apart), mix30/mix40/mix50 (two polar planes and two at that inclination).

*Rule, fixed before the first run:* GO if for mix40 with 6 h slots and a 6000 km link, over the
mean of the six storms, reaction (1) recovers at least half of what the static schedule loses and
(2) adds at least 0.05 retention. Other settings are for sensitivity only.

*Added after the first run, to explain its result (not part of the rule):* for the primary
setting, where the value lost by the static schedule goes, and how long a polar spacecraft that
leaves the science modes waits for its next contact with each inclined one. The wait of mix40
turned out to be days, an effect of the starting positions chosen here, so mix40b and mix40c
repeat it with other positions of the inclined pair.

Writes ``orbit_mix_check.csv`` and ``orbit_mix_check_meta.json`` to ``--out``.

    uv run python scripts/experiments/orbit_mix_check.py --out <dir>    # about 7 min, 8 workers
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_comparison import config as heldout_config  # noqa: E402
from heldout_comparison import held_out_storms  # noqa: E402

from astramesh.evaluation.manifest import git_state  # noqa: E402

# name -> (inclination, node, start argument of latitude, limit pfu)
CRAFT: dict[str, tuple[float, float, float, float]] = {
    "P0": (97.5, 0, 0, 100), "P0_50": (97.5, 0, 0, 50), "P0_200": (97.5, 0, 0, 200),
    "P45": (97.5, 45, 90, 100), "P90": (97.5, 90, 180, 100), "P135": (97.5, 135, 270, 100),
    **{f"I{i}_{n}": (float(i), n, u, 100) for i in (30, 40, 50) for n, u in ((0, 90), (180, 270))},
    "I40b_0": (40.0, 0, 0, 100), "I40b_180": (40.0, 180, 180, 100),
    "I40c_90": (40.0, 90, 0, 100), "I40c_270": (40.0, 270, 180, 100),
}  # fmt: skip
LAYOUTS = {
    "line": ("P0", "P0", "P0", "P0"), "line_limits": ("P0", "P0", "P0_50", "P0_200"),
    "planes": ("P0", "P45", "P90", "P135"),
    **{f"mix{i}": ("P0", "P90", f"I{i}_0", f"I{i}_180") for i in (30, 40, 50)},
    "mix40b": ("P0", "P90", "I40b_0", "I40b_180"), "mix40c": ("P0", "P90", "I40c_90", "I40c_270"),
}  # fmt: skip
SLOT_H = (3, 6, 12)
LINK_KM = (6000.0, 2000.0)
PRIMARY = ("mix40", 6, 6000.0)
STEP_S = 10


def simulate(job: tuple[str, str, str]) -> str:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.mission_geometry import geometry_products
    from astramesh.scenarios.nominal_operations import run_nominal_operations
    from astramesh.science.tasks import catalog_from_opportunities, observation_slot

    storm, name, out = job
    path = Path(out) / f"{storm}_{name}.npz"
    if path.exists():
        return f"{path.name} kept"
    t0 = time.perf_counter()
    inc, raan, u0, limit = CRAFT[name]
    raw = heldout_config(storm, "static_b0", "baseline", 1)
    raw["scenario_id"] = f"ORBITMIX_{storm}_{name}"
    raw["reference_orbit"].update(mean_inclination_deg=inc, raan_deg=float(raan),
                                  start_argument_of_latitude_deg=float(u0))  # fmt: skip
    raw["formation"]["n_spacecraft"] = 1
    raw["environment"]["replay"]["radiation_tolerance_pfu"] = limit
    cfg = parse_scenario(raw)
    assert isinstance(cfg, NominalOperationsScenario)
    run = run_nominal_operations(cfg, RandomStreams(1), EventLog())
    geo = geometry_products(cfg, run.formation)
    t = np.asarray(run.formation.trajectory.t_ns, dtype=np.int64) // 10**9
    science = np.ones(len(t), dtype=bool)
    for tr in run.summary["protection"]["transitions"]["sc00"]:
        science[t >= tr["t_s"]] = tr["to"] in ("NOMINAL", "STORM_WATCH")
    slots = []
    for task in catalog_from_opportunities(geo.opportunities):
        for w in task.windows:
            sl = observation_slot(w, 60 // STEP_S, len(t))
            if sl is not None:
                slots.append((int(task.region_id.split("_")[1]), task.priority, *sl))
    st = run.summary["storm"]
    np.savez_compressed(
        path, r=geo.r_itrs[:, 0].astype(np.float32), science=science,
        slots=np.array(slots),
        hazard_s=st["hazard_s"]["sc00"], utility=run.summary["operations"]["utility"],
        config_hash=cfg.config_hash(),
    )  # fmt: skip
    return f"{path.name} {time.perf_counter() - t0:.0f} s"


def contact(a: np.ndarray, b: np.ndarray, link_km: float) -> np.ndarray:
    """Ticks with a clear line of sight above the Earth within the range."""
    d = b - a
    dd = np.maximum((d * d).sum(1), 1e-9)
    s = np.clip(-(a * d).sum(1) / dd, 0.0, 1.0)
    c = a + s[:, None] * d
    out: np.ndarray = (dd <= (link_km * 1e3) ** 2) & ((c * c).sum(1) > 6378137.0**2)
    return out


def evaluate(data: list[Any], slot_h: int, link_km: float) -> dict[str, float]:
    n = len(data)
    per = slot_h * 3600 // STEP_S
    nt = len(data[0]["science"])
    goals: dict[tuple[int, int], dict[int, list[tuple[int, int]]]] = {}
    prio: dict[int, int] = {}
    for j, d in enumerate(data):
        for reg, p, a, b in d["slots"].tolist():
            if a // per == (b - 1) // per:
                goals.setdefault((reg, a // per), {}).setdefault(j, []).append((a, b))
                prio[reg] = p
    # next contact at or after each tick, and the start of the current time out of science
    nxt: dict[tuple[int, int], np.ndarray] = {}
    for i in range(n):
        for j in range(n):
            if i < j:
                c = contact(data[i]["r"].astype(float), data[j]["r"].astype(float), link_km)
                idx = np.where(c, np.arange(nt), nt)
                nxt[i, j] = nxt[j, i] = np.minimum.accumulate(idx[::-1])[::-1]
    since = []
    for d in data:
        s = d["science"]
        last = np.where(s, np.arange(nt), -1)
        since.append(np.maximum.accumulate(last) + 1)
    ok = [[bool(d["science"][a:b].all()) for _, _, a, b in d["slots"].tolist()] for d in data]
    good = [{(a, b) for (_, _, a, b), g in zip(d["slots"].tolist(), o, strict=True) if g}
            for d, o in zip(data, ok, strict=True)]  # fmt: skip
    tot = static = reactive = anyone = 0.0
    lost = dict.fromkeys(("recovered", "too_late", "nobody_free", "nobody_else"), 0.0)
    waits = [int(nxt[j, k][int(since[j][t])]) - int(since[j][t]) for j in range(n) for k in range(n)
             if not data[j]["science"].all() and data[k]["science"].all()
             for t in np.flatnonzero(np.diff(data[j]["science"].astype(int)) < 0) + 1]  # fmt: skip
    for (reg, _), who in goals.items():
        w = prio[reg]
        tot += w
        done = {j: any(x in good[j] for x in xs) for j, xs in who.items()}
        anyone += w * any(done.values())
        for j, xs in who.items():
            share = w / len(who)
            if done[j]:
                static += share
                reactive += share
                continue
            a, b = min(xs)
            bad = a + int(np.flatnonzero(~data[j]["science"][a:b])[0])
            onset = int(since[j][bad])
            free = [(k, y) for k, ys in who.items() if k != j for y in ys if y in good[k]]
            if any(y[0] > nxt[j, k][onset] for k, y in free):
                reactive += share
                lost["recovered"] += share
            elif free:
                lost["too_late"] += share
            else:
                lost["nobody_free" if len(who) > 1 else "nobody_else"] += share
    return {"goal_value": tot, "static": static / tot, "reactive": reactive / tot,
            "any": anyone / tot, **{f"lost_{k}": v / tot for k, v in lost.items()},
            "median_contact_wait_min": round(float(np.median(waits)) * STEP_S / 60, 1)
            if waits else None}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git = git_state(ROOT)
    stamp = {"git_commit": git["commit"], "git_dirty": git["dirty"],
             "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
             }  # fmt: skip
    storms = list(held_out_storms())
    jobs = [(s, c, str(args.out)) for s in storms for c in CRAFT]
    with ProcessPoolExecutor(args.workers) as ex:
        for k, line in enumerate(ex.map(simulate, jobs), 1):
            print(f"{k}/{len(jobs)} {line}", flush=True)
    rows = []
    for s in storms:
        d = {c: dict(np.load(args.out / f"{s}_{c}.npz")) for c in CRAFT}
        for lay, names in LAYOUTS.items():
            for h in SLOT_H:
                for link in LINK_KM:
                    rows.append({"storm": s, "layout": lay, "slot_h": h, "link_km": link,
                                 **evaluate([d[c] for c in names], h, link)})  # fmt: skip
        print(s, {c: (round(float(d[c]["hazard_s"]) / 3600, 1),
                      round(float((~d[c]["science"]).sum()) * STEP_S / 3600, 1)) for c in CRAFT},
              flush=True)  # fmt: skip
    with (args.out / "orbit_mix_check.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows({k: round(v, 6) if isinstance(v, float) else v for k, v in r.items()}
                     for r in rows)  # fmt: skip
    print("layout slot link | value static reactive any | gain recovered(of the mean loss)")
    for lay in LAYOUTS:
        for h in SLOT_H:
            for link in LINK_KM:
                q = [r for r in rows if (r["layout"], r["slot_h"], r["link_km"]) == (lay, h, link)]
                v, st, re, an = (float(np.mean([r[k] for r in q])) for k in
                                 ("goal_value", "static", "reactive", "any"))  # fmt: skip
                rec = (re - st) / (1 - st) if st < 1 else float("nan")
                print(f"{lay:12s} {h:2d} {link:6.0f} | {v:6.0f} {st:.3f} {re:.3f} {an:.3f} | "
                      f"{re - st:+.3f} {rec:.2f}")  # fmt: skip
                if (lay, h, link) == PRIMARY:
                    verdict = "GO" if rec >= 0.5 and re - st >= 0.05 else "NO-GO"
                    print(f"   ^ primary: {verdict}; gain per storm "
                          f"{[round(r['reactive'] - r['static'], 3) for r in q]}")  # fmt: skip
                    primary = {k: round(float(np.mean([r[k] for r in q])), 6) for k in q[0]
                               if k not in ("storm", "layout", "slot_h", "link_km")}  # fmt: skip
                    print("   ", primary)
    single = {f"{s}/{c}": {
        "config_hash": str(np.load(args.out / f"{s}_{c}.npz")["config_hash"]),
        "hazard_s": float(np.load(args.out / f"{s}_{c}.npz")["hazard_s"]),
        "not_science_s": float((~np.load(args.out / f"{s}_{c}.npz")["science"]).sum()) * STEP_S,
    } for s in storms for c in CRAFT}  # fmt: skip
    (args.out / "orbit_mix_check_meta.json").write_text(json.dumps({
        "experiment": "Mixed-orbit quick check (DL-169)", **stamp,
        "storms": storms, "layouts": LAYOUTS, "spacecraft": CRAFT, "primary": PRIMARY,
        "rule": "recovered >= 0.5 of the static loss and gain >= 0.05", "verdict": verdict,
        "primary_means": primary, "single_spacecraft_runs": single}, indent=2) + "\n")  # fmt: skip


if __name__ == "__main__":
    main()
