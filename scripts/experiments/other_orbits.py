"""How fast must a payload restart on other orbits? (DL-204)

``restart_times`` (DL-203) found that per-pass protection is worth having for payloads that restart
within 20 min, with limits near CALIPSO's switch-off flux (20 / 20 / 10 / 40 pfu). That holds for
one orbit, 525 km and 97.5 deg. Here its replay on the 49 past storms is repeated for the orbits in
``ORBITS``: the same inclination class at 400 and 700 km (sun-synchronous), another node, and 82,
70, 60 and 51.6 deg at 525 km. Everything else stays: four spacecraft 20 km apart, the same 16
regions, the same rules. The regions that a spacecraft can observe change with the orbit, so
compare the gains within an orbit, not the science between orbits.

*Full simulations* (``--full``): B3 + timeout with a warm-up of 15 min on two contrasting orbits
(700 km, and 51.6 deg) and the storms of October 2003 and January 2012, both kinds of protection.

*Check before any result is read:* the present orbit gives the rows of ``restart_times``.

*Marks, fixed before the runs.* "Worth having" is the rule of DL-202: the 95 % interval of the gain
over the baseline lies above 0, its mean is at least 0.02, no spacecraft has more unprotected
hazard.

 H  No spacecraft on any orbit and storm has more unprotected hazard per pass than with the
    baseline, at any warm-up.
 N  On each of the near-polar orbits (400 km, 700 km, the other node, 82 deg) per pass is worth
    having at 5 and at 15 min.
 C  In each of the 8 full simulations the science, with duplicates charged, is at most 0.02 of the
    quiet value below the best assignment, and time off and hazard equal the replay's.

*Reported without a mark:* the longest useful warm-up of every orbit; the science that storms cost
there; the typical time between dangerous passes (``gap_s``: half of all clear time lies in
stretches up to this long); and the unprotected time if the true edge of the danger zone lay 3 deg
nearer the equator than the model's, because a spacecraft at lower inclination stays longer near it.

*Expected:* H, N and C are met. Height matters little: the longest useful warm-up stays between 15
and 25 min on all near-polar orbits. It grows towards lower inclination, where some orbits miss the
danger zone altogether, and storms cost less there. At 51.6 deg the loss is so small that no
warm-up, or not even an instant restart, may be worth having.

    uv run python scripts/experiments/other_orbits.py --out <dir>             # replay
    uv run python scripts/experiments/other_orbits.py --out <dir> --full      # 8 simulations
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import past_storms_comparison as ps
import restart_times as rt
from resumable import progress_line, provenance, run_jobs


def _orbit(height_km: float, inclination_deg: float, node_deg: float = 0.0) -> dict[str, float]:
    return {"mean_altitude_km": height_km, "mean_inclination_deg": inclination_deg,
            "raan_deg": node_deg}  # fmt: skip


BASE = "525_97.5"
ORBITS = {
    BASE: _orbit(525, 97.5), "400_97.0": _orbit(400, 97.0), "700_98.2": _orbit(700, 98.2),
    "525_97.5_node90": _orbit(525, 97.5, 90), "525_82": _orbit(525, 82), "525_70": _orbit(525, 70),
    "525_60": _orbit(525, 60), "525_51.6": _orbit(525, 51.6),
}  # fmt: skip
NEAR_POLAR = ("400_97.0", "700_98.2", "525_97.5_node90", "525_82")
WARMUPS_MIN = (0, 5, 10, 15, 20, 25, 30, 45, 60, 90, 120, 180)
FULL = [(o, s, a) for o in ("700_98.2", "525_51.6") for s in ("20031024", "20120121")
        for a in ll.ARMS]  # fmt: skip


def config(orbit: str, storm: str, arm: str) -> dict[str, Any]:
    raw = rt.config(storm, arm)
    raw["scenario_id"] += f"_{orbit}"
    raw["reference_orbit"].update(ORBITS[orbit])
    return raw


def one(job: tuple[str, str]) -> list[dict[str, Any]]:
    orbit, storm = job
    rows = ll.one(storm, (ll.MAIN,), tuple(60 * m for m in WARMUPS_MIN), ORBITS[orbit])
    return [{"orbit": orbit, **r} for r in rows]


def full_one(job: tuple[str, str, str]) -> dict[str, Any]:
    orbit, storm, arm = job
    return {"orbit": orbit, "storm": storm, "divisor": ll.MAIN, "warmup_s": rt.FULL_MIN * 60,
            "arm": arm, **ps.run_config(config(*job), keep_trace=False)}  # fmt: skip


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences of the present orbit from the recorded replay of ``restart_times``."""
    known = {(r["storm"], r["warmup_s"], r["arm"]): r for r in rt._table("restart_times.csv")
             if int(r["divisor"]) == ll.MAIN}  # fmt: skip
    bad = []
    for r in rows:
        old = known.get((r["storm"], str(r["warmup_s"]), r["arm"]))
        if r["orbit"] == BASE and old is not None:
            bad += [f"{r['storm']} {r['warmup_s']} s {r['arm']} {k}: {r[k]} but recorded {v}"
                    for k, v in old.items() if str(r[k]) != v]  # fmt: skip
    return bad


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["orbit"], r["storm"], int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}

    def hours(rs: list[dict[str, Any]], key: str) -> float:
        return round(sum(sum(json.loads(r[key]).values()) for r in rs) / 3600 / len(rs), 2)

    for o in ORBITS:
        by: dict[str, Any] = {}
        for m in WARMUPS_MIN:
            b, p = ([at[o, s, m, a] for s in names] for a in ll.ARMS)
            kept = [[int(r["best"]) / int(r["quiet_best"]) for r in rs] for rs in (b, p)]
            diff = [y - x for x, y in zip(*kept, strict=True)]
            gain: dict[str, Any] = ps.interval(diff) if any(diff) else {"mean": 0.0, "ci_lo": 0.0}
            left = [[json.loads(r["unprotected_hazard_s"]) for r in rs] for rs in (b, p)]
            more = [f"{s} {k}" for s, x, y in zip(names, *left, strict=True)
                    for k, v in y.items() if v > x[k]]  # fmt: skip
            better = bool(gain["ci_lo"] > 0 and not more)
            by[str(m)] = {
                "kept_baseline": round(float(np.mean(kept[0])), 4),
                "kept_per_pass": round(float(np.mean(kept[1])), 4), "gain": gain,
                "storms_better": sum(x > 0 for x in diff),
                "storms_worse": sum(x < 0 for x in diff), "more_unprotected": more,
                "off_h_per_storm": [hours(rs, "protected_s") for rs in (b, p)],
                "unprotected_edge_h_per_storm": [hours(rs, "unprotected_edge_s") for rs in (b, p)],
                "better": better, "useful": bool(better and np.mean(diff) >= rt.USEFUL),
            }  # fmt: skip
        longest = None
        for m in WARMUPS_MIN:
            if not by[str(m)]["useful"]:
                break
            longest = m
        first = [at[o, s, 0, "baseline"] for s in names]
        res[o] = {
            "longest_useful_warmup_min": longest, "danger_h_per_storm": hours(first, "hazard_s"),
            "quiet_best": int(first[0]["quiet_best"]),
            "gap_min": round(float(np.median([int(r["gap_s"]) for r in first])) / 60, 1),
            "by_warmup_min": by,
        }  # fmt: skip
    marks = {
        "H": not any(w["more_unprotected"] for r in res.values()
                     for w in r["by_warmup_min"].values()),
        "N": {o: all(res[o]["by_warmup_min"][str(m)]["useful"] for m in rt.MARKED_MIN)
              for o in NEAR_POLAR},
    }  # fmt: skip
    return {"marks": marks, "by_orbit": res}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--storms", nargs="*")
    ap.add_argument("--check", action="store_true", help="only compare the present orbit")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    rows: list[dict[str, Any]] = []
    if args.full:
        for _, r, reused in run_jobs(full_one, FULL, args.out / "full", args.workers, prov):
            rows.append(r)
            print(progress_line(r, ("orbit", "storm", "arm", "utility", "wall_s"), reused), end="",
                  flush=True)  # fmt: skip
        rows.sort(key=lambda r: (r["orbit"], r["storm"], r["arm"]))
        ps._write(args.out / "other_orbits_full.csv", rows)
        meta = {"experiment": "Full simulations on two other orbits (DL-204)", **head,
                "n_runs": len(rows)}  # fmt: skip
        (args.out / "other_orbits_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return
    names = args.storms or sorted([*ps.storms(), *ps.storms(ps.ADDED)])
    # the present orbit first: a difference stops the batch before any new result
    bad = []
    for group in ([BASE], [] if args.check else [o for o in ORBITS if o != BASE]):
        todo = [(o, s) for o in group for s in names]
        for _, got, reused in run_jobs(one, todo, args.out / "replay", args.workers, prov):
            rows += got
            bad += problems(got)
            print(got[0]["orbit"], got[0]["storm"], "(kept)" if reused else "", flush=True)
        if bad:
            raise SystemExit("\n".join(bad[:5]) + f"\n{len(bad)} differences")
        if group == [BASE]:
            print("the present orbit agrees with the recorded replay", flush=True)
    if args.check:
        return
    order = {o: k for k, o in enumerate(ORBITS)}
    rows.sort(key=lambda r: (order[r["orbit"]], r["storm"], r["warmup_s"], r["arm"]))
    ps._write(args.out / "other_orbits.csv", rows)
    meta = {"experiment": "Restart times on other orbits (DL-204)", **head,
            "n_storms": len(names), "orbits": ORBITS, **summarize(rows)}  # fmt: skip
    (args.out / "other_orbits_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"], indent=2))


if __name__ == "__main__":
    main()
