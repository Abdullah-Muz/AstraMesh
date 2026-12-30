"""The gain on the storms since 2023 with the South Atlantic belt and the wider zone (DL-251).

DL-247 measured the gain of per-pass protection on the 14 storms of July 2023 to January 2026
without the radiation belt. Near the belt the rule is only safe with the wider closed zone (DL-212,
DL-249). On the 49 older storms map and zone took the gain from 0.133 to 0.114, and from 0.069 to
0.050 with a restart of 15 min. Neither has been run on any of the 14.

*Replay* (default): ``wider_zone.science`` on the 14 storms with a fifth of the limits (20 / 20 / 10
/ 40 pfu), instant and with 15 min. The belt map is closed for both kinds of protection. ``alarm``
closes the wider zone only to what per pass opens during an alarm; ``always`` closes it for both.
The science is the best that sharing can reach, as a share of a quiet week without the belt.

*Full simulations* (``--full``): B3 + timeout on the four storms simulated in DL-247 (every fourth
by date): the baseline with the map and per pass with ``alarm``. Instant restart only, because the
simulator does not switch a payload off for a warm-up after a crossing of the belt.

*Check before any result is read:* without the belt the replay gives the science of
``recent_gain.csv``. On two old storms it gives the rows of ``restart_times.csv`` and
``wider_zone.csv``, and one simulation repeats its recorded hash and science.

*Marks, fixed before any of these cases was run:*

 G  With ``alarm``, instant and with 15 min: the 95 % interval over the 14 storms of the best
    science per pass minus the baseline's lies above 0 and the mean is at least 0.02 (DL-202).
 Z  The size holds: each of these two means is at least half of the one on the 49 older storms with
    ``alarm`` (0.114 and 0.050).
 C  In each of the eight simulations nothing is observed over the limit of the belt map, nor in the
    wider zone while the alarm holds; the time closed beforehand is the replay's; and the science is
    at most 0.02 of the quiet week below the best and not above it. On each of the four storms per
    pass keeps more than the baseline.

*Reported without a mark:* the map alone, ``always``, and the storms on which per pass keeps less.

    uv run python scripts/experiments/recent_belt.py --out <dir> --check [--full]     # old storms
    uv run python scripts/experiments/recent_belt.py --out <dir> --test --workers 4
    uv run python scripts/experiments/recent_belt.py --out <dir> --test --full --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import product
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import low_limit_belt as st
import lower_limits as ll
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import shutdown_ceiling as ceiling
import wider_zone as wz
import wider_zone_full as wf
from resumable import provenance, run_jobs

FULL_CHECKED = ("20120121", "alarm", "per_pass")
ARMS = ("quiet", *ll.ARMS)
Row = dict[str, Any]


# -- the replay -------------------------------------------------------------------------------
def one(job: tuple[str, bool]) -> list[Row]:
    storm, allowed = job
    if storm in rs.storms() and not allowed:
        raise PermissionError(f"{storm} is a test storm: only with --test")
    with rg.with_recent():
        sc = ceiling.scene(storm)
    with mock.patch.object(ceiling, "scene", return_value=sc):
        rows: list[Row] = wz.science(storm)
    on = wz.protections(sc, wz.WARMUPS)
    tasks, slots = ceiling.fixed_slots(sc)
    prio = [x.priority for x in tasks]
    for (m, a), free in on.items():
        rows.append({"storm": storm, "zone": "none", "warmup_s": 60 * m, "arm": a,
                     "quiet_best": rows[0]["quiet_best"],
                     "best": ceiling.best_utility(slots, free, prio), "closed_h": 0.0})  # fmt: skip
    return rows


def problems(rows: list[Row]) -> list[str]:
    """Differences from what is recorded: without the belt everywhere, with it on old storms."""
    known = {(r["storm"], "none", r["warmup_s"], r["arm"]): r
             for name in ("recent_gain", "restart_times") for r in rt._table(f"{name}.csv")
             if r["divisor"] == str(ll.MAIN)}  # fmt: skip
    known |= {(r["storm"], r["zone"], r["warmup_s"], r["arm"]): r
              for r in rt._table("wider_zone.csv")}  # fmt: skip
    bad = []
    for r in rows:
        key = (r["storm"], r["zone"], str(r["warmup_s"]), r["arm"])
        if key not in known:
            if r["zone"] == "none" or r["storm"] not in rs.storms():
                bad.append(f"{key}: nothing recorded")
            continue
        bad += [f"{key} {k}: {r[k]} but recorded {known[key][k]}"
                for k in ("best", "quiet_best", "closed_h")
                if k in known[key] and str(r[k]) != known[key][k]]  # fmt: skip
    return bad


def gains(rows: list[Row]) -> dict[str, Any]:
    """By use of the zone and restart time [min]: science kept and the gain of per pass."""
    at = {(r["storm"], r["zone"], int(r["warmup_s"]) // 60, r["arm"]):
          int(r["best"]) / int(r["quiet_best"]) for r in rows}  # fmt: skip
    names, res = sorted({r["storm"] for r in rows}), {}
    zones = [z for z in ("none", *wz.USES) if any(r["zone"] == z for r in rows)]
    for z, m in product(zones, wz.WARMUPS):
        usual = "map" if z == "alarm" else z  # it changes per pass alone
        kept = {a: [at.get((s, usual if a != "per_pass" else z, m, a), 1.0) for s in names]
                for a in ARMS}  # fmt: skip
        gain = [y - x for x, y in zip(kept["baseline"], kept["per_pass"], strict=True)]
        res[f"{z}|{m}"] = {
            **{f"kept_{a}": round(float(np.mean(v)), 4) for a, v in kept.items()},
            "gain": ps.interval(gain), "storms_worse": sum(x < 0 for x in gain),
            "by_storm": {s: round(x, 4) for s, x in zip(names, gain, strict=True)},
        }  # fmt: skip
    return res


def marks(new: dict[str, Any], old: dict[str, Any]) -> dict[str, bool]:
    keys = [f"alarm|{m}" for m in wz.WARMUPS]
    return {
        "G": all(new[k]["gain"]["ci_lo"] > 0 and new[k]["gain"]["mean"] >= rt.USEFUL
                 for k in keys),
        "Z": all(new[k]["gain"]["mean"] >= rg.HALF * old[k]["gain"]["mean"] for k in keys),
    }  # fmt: skip


def summarize(rows: list[Row]) -> dict[str, Any]:
    new, old = gains(rows), gains(rt._table("wider_zone.csv"))
    return {"marks": marks(new, old), "recent": new, "past": old}


# -- the simulations --------------------------------------------------------------------------
def full_jobs() -> list[tuple[str, str, str]]:
    return [(s, z, a) for s in sorted(rs.storms())[:: rg.EVERY]
            for z, a in (("map", "baseline"), ("alarm", "per_pass"))]  # fmt: skip


def full_one(job: tuple[str, str, str]) -> Row:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    with rg.with_recent():
        cfg = parse_scenario(wf.config(*job))
    assert isinstance(cfg, NominalOperationsScenario)
    s = run_nominal_operations(
        cfg, RandomStreams(cfg.random.seed), EventLog(), keep_trace=False
    ).summary
    belt, ops = s["radiation_belt"], s["operations"]
    return {"storm": job[0], "zone": job[1], "arm": job[2], "config_hash": cfg.config_hash(),
            "utility": ops["utility"], "duplicates": ops["n_duplicates"],
            "closed_h": round(sum(belt["closed_s"].values()) / 3600, 3),
            "observed_over_limit_s": sum(belt["observed_over_limit_s"].values()),
            "observed_in_alarm_zone_s":
                sum(belt["observed_in_alarm_zone_s"].values()) if job[1] == "alarm" else 0.0,
            }  # fmt: skip


def judged(full: list[Row], rows: list[Row]) -> tuple[list[Row], bool]:
    """Each simulation beside the replay, and mark C."""
    at = {(r["storm"], r["zone"], r["arm"]): r for r in rows if int(r["warmup_s"]) == 0}
    base = {r["storm"]: int(r["utility"]) for r in full if r["arm"] == "baseline"}
    out = []
    for r in full:
        k, known = at[r["storm"], r["zone"], r["arm"]], at[r["storm"], "map", r["arm"]]
        quiet = int(k["quiet_best"])
        gain = "" if r["arm"] == "baseline" else round(
            (int(r["utility"]) - base[r["storm"]]) / quiet, 5)  # fmt: skip
        out.append({**r, "best": int(k["best"]), "quiet_best": quiet,
                    "gap": round((int(k["best"]) - int(r["utility"])) / quiet, 5), "gain": gain,
                    "closed_as_replayed":
                        abs(float(r["closed_h"]) - float(known["closed_h"])) < 0.002,
                    })  # fmt: skip
    return out, all(
        float(r["observed_over_limit_s"]) == 0 == float(r["observed_in_alarm_zone_s"])
        and r["closed_as_replayed"] and 0 <= r["gap"] <= st.LARGEST_GAP
        and (r["gain"] == "" or r["gain"] > 0)
        for r in out
    )  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", action="store_true", help="only old storms, against the tables")
    what.add_argument("--test", action="store_true", help="the 14 recent storms, once")
    ap.add_argument("--full", action="store_true", help="the full simulations, after the replay")
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the recent storms are read from a clean commit only")
    args.out.mkdir(parents=True, exist_ok=True)
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    if args.full:
        best = [] if args.check else rg.table(args.out / "recent_belt.csv")
        full = []
        todo = [FULL_CHECKED] if args.check else full_jobs()
        for job, r, reused in run_jobs(full_one, todo, args.out / "full", args.workers, prov):
            full.append(r)
            print(*job, "(kept)" if reused else "", flush=True)
        if args.check:
            old = next(x for x in rt._table("wider_zone_full.csv")
                       if (x["storm"], x["zone"], x["arm"]) == FULL_CHECKED)  # fmt: skip
            if any(str(full[0][k]) != old[k] for k in ("config_hash", "utility", "closed_h")):
                raise SystemExit(f"{full[0]} but recorded {old}")
            print("the recorded simulation agrees")
            return
        full.sort(key=lambda r: (r["storm"], r["arm"]))
        full, good = judged(full, best)
        ps._write(args.out / "recent_belt_full.csv", full)
        meta = {"experiment": "Full simulations of recent storms with the belt (DL-251)", **head,
                "n_runs": len(full), "C": good}  # fmt: skip
        (args.out / "recent_belt_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(json.dumps(meta))
        return
    names = list(rg.CHECKED) if args.check else sorted(rs.storms())
    rows: list[Row] = []
    bad: list[str] = []
    for (s, _), got, _ in run_jobs(
        one, [(s, args.test) for s in names], args.out / "replay", args.workers, prov
    ):
        new = problems(got)
        rows, bad = rows + got, bad + new
        print(s, new[:3] or "agrees", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences: {bad[:3]}")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["zone"], r["warmup_s"], r["arm"]))
    ps._write(args.out / "recent_belt.csv", rows)
    meta = {"experiment": "Recent storms with the belt and the wider zone (DL-251)", **head,
            "n_storms": len(names), **summarize(rows)}  # fmt: skip
    (args.out / "recent_belt_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
