"""Full simulations with the wider closed zone over the South Atlantic (DL-215).

DL-212 found by replay that the zone leaves almost no measured danger open and what it costs. No
planner had run with it. Here the simulator has it (``environment.radiation_belt.wider_zone``) and
four agents plan with it, on the five storms of the earlier full runs (``low_limit_belt --full``),
B3 + timeout, limits of 20 / 20 / 10 / 40 pfu, no warm-up:

``always``  closed like the belt map and known beforehand, so no planner uses it: baseline and
            per pass.
``alarm``   closed only to what per pass opens during an alarm. The planners are not told of it, as
            they are not told of the poles: per pass only. Its baseline is the recorded run with the
            map alone, which this use does not change.

*Check before a result is read:* one run with the map alone repeats its recorded hash and utility.

*Marks, fixed before the runs:*

 Z  In none of the 15 runs is anything observed in what is closed: ``always``, in map and zone at
    any time; ``alarm``, in the map at any time and in the zone while the alarm holds.
 T  In every run the time closed beforehand is the replay's.
 B  In every run the science is at most 0.02 of the quiet value below the best assignment that the
    replay found, and not above it.
 P  On each of the five storms per pass keeps more than its baseline, with either use.

*Expected:* all four are met. The gap to the best assignment was at most 0.005 with the map alone.
With ``alarm`` it may be a little larger, because tasks planned over the zone are lost there.

*Outcome (DL-216):* all four are met, and the gap with ``alarm`` is no larger.
docs/results/WIDER_ZONE.md.

*What this cannot show:* the zone's safety, which only the satellites test (DL-212).

    uv run python scripts/experiments/wider_zone_full.py --out <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import low_limit_belt as st
import past_storms_comparison as ps
import restart_times as rt
from resumable import provenance, run_jobs

LARGEST_GAP = st.LARGEST_GAP
CHECKED = ("20120121", "map", "per_pass")


def jobs() -> list[tuple[str, str, str]]:
    storms = sorted({s for s, _ in st.full_jobs()})
    uses = (("always", "baseline"), ("always", "per_pass"), ("alarm", "per_pass"))
    return [CHECKED, *((s, z, a) for s in storms for z, a in uses)]


def config(storm: str, zone: str, arm: str) -> dict[str, Any]:
    raw = st.full_config(storm, arm)
    if zone != "map":
        raw["scenario_id"] += f"_{zone}"
        raw["environment"]["radiation_belt"] = {"wider_zone": zone}
    return raw


def one(job: tuple[str, str, str]) -> dict[str, Any]:
    from astramesh.core.config import NominalOperationsScenario, parse_scenario
    from astramesh.core.events import EventLog
    from astramesh.core.rng import RandomStreams
    from astramesh.scenarios.nominal_operations import run_nominal_operations

    cfg = parse_scenario(config(*job))
    assert isinstance(cfg, NominalOperationsScenario)
    s = run_nominal_operations(
        cfg, RandomStreams(cfg.random.seed), EventLog(), keep_trace=False
    ).summary
    belt, ops = s["radiation_belt"], s["operations"]

    def total(k: str) -> float:
        return float(sum(belt.get(k, {}).values()))

    return {"storm": job[0], "zone": job[1], "arm": job[2], "config_hash": cfg.config_hash(),
            "utility": ops["utility"], "duplicates": ops["n_duplicates"],
            "tasks_dropped": belt["tasks_dropped"],
            "closed_h": round(total("closed_s") / 3600, 3),
            "alarm_zone_h": round(total("alarm_zone_s") / 3600, 3),
            "observed_closed_s": total("observed_closed_s"),
            "observed_in_alarm_zone_s": total("observed_in_alarm_zone_s")}  # fmt: skip


def problem(row: dict[str, Any]) -> str | None:
    """The run with the map alone against its recorded row."""
    old = next(r for r in rt._table("low_limit_belt_full.csv")
               if (r["storm"], "map", r["arm"]) == CHECKED)  # fmt: skip
    same = row["config_hash"] == old["config_hash"] and int(row["utility"]) == int(old["utility"])
    return None if same else f"the map alone gives {row}, recorded was {old}"


def judged(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """Each run beside the replay, and the marks."""
    replay = {(r["storm"], r["zone"], r["arm"]): r for r in rt._table("wider_zone.csv")
              if r["warmup_s"] == "0"}  # fmt: skip
    base = {r["storm"]: int(r["utility"]) for r in rt._table("low_limit_belt_full.csv")
            if r["arm"] == "baseline"}  # fmt: skip
    always = {r["storm"]: int(r["utility"]) for r in rows
              if (r["zone"], r["arm"]) == ("always", "baseline")}  # fmt: skip
    out = []
    for r in rows:
        s, z, a = r["storm"], r["zone"], r["arm"]
        k, quiet = replay[s, z, a], int(replay[s, z, a]["quiet_best"])
        known = replay[s, "map" if z == "alarm" else z, a]["closed_h"]  # alarm: only the map
        gain = "" if a == "baseline" else round(
            (int(r["utility"]) - (base if z == "alarm" else always)[s]) / quiet, 5)  # fmt: skip
        out.append({**r, "best": int(k["best"]), "quiet_best": quiet,
                    "gap": round((int(k["best"]) - int(r["utility"])) / quiet, 5), "gain": gain,
                    "closed_as_replayed": abs(float(r["closed_h"]) - float(known)) < 0.002,
                    })  # fmt: skip
    return out, {
        "Z": all(float(r["observed_closed_s"]) == 0 == float(r["observed_in_alarm_zone_s"])
                 for r in out),
        "T": all(r["closed_as_replayed"] for r in out),
        "B": all(0 <= r["gap"] <= LARGEST_GAP for r in out),
        "P": all(r["gain"] > 0 for r in out if r["gain"] != ""),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    rows = []
    for job, r, reused in run_jobs(one, jobs(), args.out, args.workers, prov):
        if job == CHECKED:
            if bad := problem(r):
                raise SystemExit(bad)
        else:
            rows.append(r)
        print(*job, "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["storm"], r["zone"], r["arm"]))
    rows, marks = judged(rows)
    ps._write(args.out / "wider_zone_full.csv", rows)
    meta = {"experiment": "Full simulations with the wider closed zone (DL-215)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_runs": len(rows),
            "marks": marks}  # fmt: skip
    (args.out / "wider_zone_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(marks))


if __name__ == "__main__":
    main()
