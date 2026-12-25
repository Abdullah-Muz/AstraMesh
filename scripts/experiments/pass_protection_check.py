"""Quick check: could a spacecraft switch off only around the dangerous part of each orbit?

The baseline supervisor keeps the payload off from the first dangerous forecast until the storm is
over, also between polar passes. Shorter protection (DL-101) released it between passes but then
decided afresh at each pass, and a forecast just below the limit left it on in real hazard.

*Rule checked here ("per-pass"):* the storm alarm is the baseline's own (its modes outside
NOMINAL and STORM_WATCH, unchanged). While it is on, the payload is off only where the spacecraft's
own track is within ``margin`` degrees of the estimated cutoff or above it, and ``guard`` seconds
before and after. So it is never off when the baseline is on.

No planner is run and nothing is simulated: positions, observation slots and modes come from the
single-spacecraft runs of ``orbit_mix_check.py`` (same ``--runs`` folder), as four spacecraft in
one place with limits 100 / 100 / 50 / 200 pfu. The spacecraft use the latest SYM-H available to
them; the hazard uses the measured flux and the current SYM-H, as in the simulator.

*Measures:* retention over the passes that exist without a storm, *fixed* (each pass has one
holder, equal shares) and *shared* (any spacecraft allowed on may do it); extra unprotected hazard
per spacecraft, with the modelled cutoff and with the true one ``STRESS_DEG`` nearer the equator
than the spacecraft believe.

*Pass mark, fixed before the first run:* GO if with a 5 deg margin and a 120 s guard, on the six
held-out storms, (1) mean shared retention rises by at least 0.05 and (2) the extra unprotected
hazard is 0 s for every spacecraft and storm, with and without the stress. Other settings are for
sensitivity only.

Writes ``pass_protection_check.csv`` and ``pass_protection_check_meta.json`` to ``--out``.

    uv run python scripts/experiments/orbit_mix_check.py --out <runs>    # if not kept
    uv run python scripts/experiments/pass_protection_check.py --runs <runs> --out <dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_comparison import config as heldout_config  # noqa: E402
from heldout_comparison import held_out_storms  # noqa: E402

from astramesh.evaluation.manifest import git_state  # noqa: E402

FORMATION = ("P0", "P0", "P0_50", "P0_200")
LIMIT = {"P0": 100.0, "P0_50": 50.0, "P0_200": 200.0}
MARGINS_DEG = (0.0, 2.0, 3.0, 5.0, 8.0)
GUARDS_S = (0, 120, 300)
PRIMARY = (5.0, 120)
STRESS_DEG = 3.0
STEP_S = 10


def widen(x: np.ndarray, n: int) -> np.ndarray:
    """True within ``n`` ticks of a True."""
    c = np.concatenate([[0], np.cumsum(x)])
    k = np.arange(len(x))
    out: np.ndarray = c[np.minimum(k + n + 1, len(x))] - c[np.maximum(k - n, 0)] > 0
    return out


def storm_inputs(storm: str, r: np.ndarray) -> dict[str, np.ndarray]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.dynamics.geomagnetic import decimal_year, dipole_axis, invariant_latitude_deg
    from astramesh.forecast.access import CutoffModel
    from astramesh.forecast.replay import StormSeries

    cfg = parse_scenario(heldout_config(storm, "static_b0", "baseline", 1))
    assert isinstance(cfg, NominalOperationsScenario)
    assert cfg.environment is not None
    rp = cfg.environment.replay
    assert rp is not None
    assert rp.access is not None
    ser = StormSeries.load(rp.series_file, rp.series_sha256)
    a = rp.access
    cut = CutoffModel(a.quiet_cutoff_deg, a.storm_slope_deg_per_nt, a.max_shift_deg)
    t0 = int(cfg.time.epoch_utc.timestamp()) * 10**9
    t = [t0 + k * STEP_S * 10**9 for k in range(len(r))]
    flux = [ser.truth(x) for x in t]
    return {
        "lam": invariant_latitude_deg(
            r.astype(float), dipole_axis(decimal_year(cfg.time.epoch_utc))
        ),
        "cut_true": np.array([cut.cutoff_deg(ser.sym_h_truth(x)) for x in t]),
        "cut_seen": np.array([cut.cutoff_deg(ser.indices(x)[0]) for x in t]),
        "flux": np.array([-1.0 if f is None else f for f in flux]),
    }  # fmt: skip


def evaluate(craft: list[dict[str, Any]], s: dict[str, np.ndarray], margin: float | None,
             guard_s: int) -> dict[str, Any]:  # fmt: skip
    """``margin`` None: the baseline."""
    on = []
    extra: dict[str, float] = {}
    for c in craft:
        off = ~c["science"]
        if margin is not None:
            near = widen(s["lam"] >= s["cut_seen"] - margin, guard_s // STEP_S)
            for tag, shift in (("extra_s", 0.0), ("extra_stress_s", STRESS_DEG)):
                danger = (s["flux"] >= c["limit"]) & (s["lam"] >= s["cut_true"] - shift)
                danger[-1] = False
                bad = float((danger & off & ~near).sum()) * STEP_S
                extra[tag] = max(extra.get(tag, 0.0), bad)
            off = off & near
        on.append(~off)
    slots = craft[0]["slots"].tolist()
    done = np.array([[bool(o[a:b].all()) for o in on] for _, _, a, b in slots])
    w = np.array([p for _, p, _, _ in slots], dtype=float)
    return {"fixed": float(w @ done.mean(1) / w.sum()), "shared": float(w @ done.any(1) / w.sum()),
            "off_h": float(np.mean([(~o).sum() for o in on])) * STEP_S / 3600,
            "switches": float(np.mean([(np.diff(o.astype(int)) < 0).sum() for o in on])),
            **extra}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    data = {}
    for st in held_out_storms():
        craft = [{**np.load(args.runs / f"{st}_{c}.npz"), "limit": LIMIT[c]} for c in FORMATION]
        data[st] = (craft, storm_inputs(st, craft[0]["r"]))
        for c in craft:  # the rebuilt hazard must be the run's
            d = (data[st][1]["flux"] >= c["limit"]) & (
                data[st][1]["lam"] >= data[st][1]["cut_true"]
            )
            assert float(d[:-1].sum()) * STEP_S == float(c["hazard_s"]), (st, c["limit"])
    base = {st: evaluate(*d, None, 0) for st, d in data.items()}
    print("baseline", {k: round(float(np.mean([b[k] for b in base.values()])), 3)
                       for k in ("fixed", "shared", "off_h", "switches")})  # fmt: skip
    rows = [{"storm": st, "margin_deg": "", "guard_s": "", "arm": "baseline", **b,
             "extra_s": 0.0, "extra_stress_s": 0.0} for st, b in base.items()]  # fmt: skip
    print("margin guard | fixed shared gain off_h switches | worst extra s, stressed")
    for m in MARGINS_DEG:
        for g in GUARDS_S:
            res = {st: evaluate(*d, m, g) for st, d in data.items()}
            rows += [{"storm": st, "margin_deg": m, "guard_s": g, "arm": "per_pass", **r}
                     for st, r in res.items()]  # fmt: skip
            v = {k: float(np.mean([r[k] for r in res.values()])) for k in
                 ("fixed", "shared", "off_h", "switches")}  # fmt: skip
            gain = [res[st]["shared"] - base[st]["shared"] for st in data]
            e, es = (max(r[k] for r in res.values()) for k in ("extra_s", "extra_stress_s"))
            print(f"{m:4.0f} {g:4d} | {v['fixed']:.3f} {v['shared']:.3f} {np.mean(gain):+.3f} "
                  f"{v['off_h']:.1f} {v['switches']:.0f} | {e:.0f} {es:.0f}")  # fmt: skip
            if (m, g) == PRIMARY:
                ok = float(np.mean(gain)) >= 0.05 and e == 0 and es == 0
                print(f"   ^ primary: {'GO' if ok else 'NO-GO'}; per storm "
                      f"{[round(x, 3) for x in gain]}")  # fmt: skip
                verdict = {"go": ok, "mean_gain": round(float(np.mean(gain)), 6),
                           "worst_extra_s": e, "worst_extra_stress_s": es}  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "pass_protection_check.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(x, 6) if isinstance(x, float) else x for k, x in r.items()}
                    for r in rows)  # fmt: skip
    git = git_state(ROOT)
    runs_commit = json.loads((args.runs / "orbit_mix_check_meta.json").read_text())["git_commit"]
    (args.out / "pass_protection_check_meta.json").write_text(json.dumps({
        "experiment": "Per-pass protection quick check (DL-170)", "git_commit": git["commit"],
        "git_dirty": git["dirty"], "single_spacecraft_runs_commit": runs_commit,
        "primary": {"margin_deg": PRIMARY[0], "guard_s": PRIMARY[1], "stress_deg": STRESS_DEG},
        "rule": "mean shared gain >= 0.05 and 0 s extra unprotected hazard", **verdict,
    }, indent=2) + "\n")  # fmt: skip


if __name__ == "__main__":
    main()
