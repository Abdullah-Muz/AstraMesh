"""Is per-pass protection still worth having on the storms of 2023 - 2026? (DL-246, part A)

Its gain in science was measured on the storms of 1997 - 2017. The 14 storms of 100 pfu or more that
the project has prepared since then (``recent_storms``, DL-228) are the only others.

*What had been run on them before.* Thirteen of the 14 are the storms of the first test (DL-170,
DL-171): full simulations with both kinds of protection, with the original limits and an instant
restart. That case is therefore known: 0.923 with the baseline and 0.953 per pass. Only February
2024 is new to it, and one storm decides nothing, so it has **no mark**. A fifth of the limits
(20 / 20 / 10 / 40 pfu) and a restart of 15 min were never run on any of the 14.

*Replay* (default): ``lower_limits.one`` as in ``restart_times``, on the 14 storms, with the
original limits and a fifth of them, instant and with 15 min. The science is the best that sharing
can reach.

*Full simulations* (``--full``): B3 + timeout. The two missing ones of February 2024 (and its quiet
run) with the original limits, and a fifth of the limits with both restart times on every
fourth storm by date, with both kinds of protection.

*Check before any result is read:* on the 13 known storms, with the original limits and an instant
restart, the replay has the recorded time off, hazard and unprotected time on every spacecraft, and
no recorded run keeps more science than the replay's best.

*Marks, fixed before any of these cases was run:*

 G  With a fifth of the limits per pass is worth having, instant and with 15 min: the 95 % interval
    over the 14 storms of its best science minus the baseline's lies above 0, the mean is at least
    0.02 of the quiet week, and no spacecraft has more unprotected hazard (mark R of DL-202).
 Z  The size holds too: each of these two means is at least half of the one on the 49 older storms
    (0.133 and 0.069).
 W  With the original limits and 15 min per pass is still better: the interval lies above 0 and no
    spacecraft has more unprotected hazard (the rule of DL-183; 0.032 on the older storms).
 C  In each full simulation the science, with duplicates charged, is at most 0.02 of the quiet week
    below the best, and no payload runs in a protected mode.

    uv run python scripts/experiments/recent_gain.py --out <dir> --check [--full]     # old storms
    uv run python scripts/experiments/recent_gain.py --out <dir> --test --workers 4
    uv run python scripts/experiments/recent_gain.py --out <dir> --test --full --workers 4
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import pass_protection_comparison as pp
import past_storms_comparison as ps
import recent_storms as rs
import restart_times as rt
from handover_tuning import EPOCH
from resumable import progress_line, provenance, run_jobs

DIVISORS, WARMUPS_MIN, EVERY = (1, ll.MAIN), (0, 15), 4
NEW = "20240208"  # the only one without a recorded run of both kinds of protection
CHECKED = ("20041105", "20120121")  # old storms on which this script is compared
FULL_CHECKED = [("20120121", ll.MAIN, w, a) for w in WARMUPS_MIN for a in ll.ARMS]
HALF, NEAR = 0.5, 0.02
# the names under which the first test recorded them
NAMES = {
    "20230716": "jul18_2023", "20230727": "jul29_2023", "20240127": "jan29_2024",
    "20240321": "mar23_2024", "20240508": "may_2024",
}  # fmt: skip


def facts() -> dict[str, dict[str, Any]]:
    """The 14 storms with their epoch, as ``past_storms_comparison`` wants them."""
    old, out = pp.storms(), {}
    for name, s in rs.storms().items():
        known = old.get(NAMES.get(name, name))
        if (known is None) != (name == NEW):
            raise RuntimeError(f"{name}: not as described")
        out[name] = {**s, "name": name, "epoch_utc": EPOCH if known is None else known[2]}
    return out


@contextmanager
def with_recent() -> Iterator[None]:
    """The recent storms beside the small ones, for the code that looks a storm up by its name."""
    real, more = ps.storms, facts()

    def storms(path: Path = ps.SELECTION) -> dict[str, dict[str, Any]]:
        return {**real(path), **(more if path == ps.SMALL else {})}

    with mock.patch.object(ps, "storms", storms):
        yield


def one(job: tuple[str, bool]) -> list[dict[str, Any]]:
    storm, allowed = job
    if storm in rs.storms() and not allowed:
        raise PermissionError(f"{storm} is a test storm: only with --test")
    with with_recent():
        rows: list[dict[str, Any]] = ll.one(storm, DIVISORS, tuple(60 * m for m in WARMUPS_MIN))
    return rows


def full_jobs() -> list[tuple[str, int, int, str]]:
    """(storm, divisor, warm-up [min], arm)"""
    return [
        *((NEW, 1, 0, a) for a in ("quiet", *ll.ARMS)),
        *((s, ll.MAIN, w, a) for s in sorted(rs.storms())[::EVERY] for w in WARMUPS_MIN
          for a in ll.ARMS),
    ]  # fmt: skip


def config(job: tuple[str, int, int, str]) -> dict[str, Any]:
    storm, d, w, arm = job
    raw = ps.config((storm, ps.B3, arm)) if d == 1 else ll.config(storm, d, arm)
    if w:
        raw["scenario_id"] += f"_W{w}"
        raw.setdefault("supervisor", {})["payload_warmup_s"] = w * 60.0
    return raw


def full_one(job: tuple[str, int, int, str]) -> dict[str, Any]:
    storm, d, w, arm = job
    with with_recent():
        raw = config(job)
    return {"storm": storm, "divisor": d, "warmup_s": 60 * w, "arm": arm,
            **ps.run_config(raw, keep_trace=False)}  # fmt: skip


def first_test() -> dict[tuple[str, str], dict[str, str]]:
    """The recorded runs of DL-171 under B3 + timeout, by the names used here."""
    here = {v: k for k, v in NAMES.items()}
    return {(here.get(r["storm"], r["storm"]), r["arm"]): r
            for r in rt._table("pass_protection_runs.csv") if r["planner"] == ps.B3}  # fmt: skip


def problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from what is recorded: old storms in ``restart_times``, new ones in DL-171."""
    old = {(r["storm"], r["divisor"], r["warmup_s"], r["arm"]): r
           for r in rt._table("restart_times.csv")}  # fmt: skip
    sims, bad = first_test(), []
    for r in rows:
        key = (r["storm"], str(r["divisor"]), str(r["warmup_s"]), r["arm"])
        if key in old:
            bad += [f"{key} {k}: {r[k]} but recorded {v}" for k, v in old[key].items()
                    if str(r[k]) != v]  # fmt: skip
        elif key[1:3] == ("1", "0") and (r["storm"], r["arm"]) in sims:
            sim = sims[r["storm"], r["arm"]]
            bad += [f"{key} {k}: {r[k]} but simulated {sim[k]}" for k in rt.SECONDS
                    if json.loads(r[k]) != json.loads(sim[k])]  # fmt: skip
            if int(sim["utility"]) > int(r["best"]):
                bad.append(f"{key}: simulated {sim['utility']} above the best {r['best']}")
            if sims[r["storm"], "quiet"]["utility"] != str(r["quiet_best"]):
                bad.append(f"{key}: another quiet week")
    return bad


def by_case(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """By divisor and restart time: science kept, gain and unprotected time."""
    at = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]) // 60, r["arm"]): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for d in DIVISORS:
        for w in WARMUPS_MIN:
            b, p = ([at[s, d, w, a] for s in names] for a in ll.ARMS)
            kept = [[int(r["best"]) / int(r["quiet_best"]) for r in rs_] for rs_ in (b, p)]
            gain = [y - x for x, y in zip(*kept, strict=True)]
            left = [[json.loads(r["unprotected_hazard_s"]) for r in rs_] for rs_ in (b, p)]
            res[f"{d}|{w}"] = {
                "kept_baseline": round(float(np.mean(kept[0])), 4),
                "kept_per_pass": round(float(np.mean(kept[1])), 4),
                "gain": ps.interval(gain), "storms_worse": sum(x < 0 for x in gain),
                "by_storm": {s: round(x, 4) for s, x in zip(names, gain, strict=True)},
                "more_unprotected": [f"{s} {k}" for s, x, y in zip(names, *left, strict=True)
                                     for k, v in y.items() if v > x[k]],
            }  # fmt: skip
    return res


def marks(new: dict[str, Any], old: dict[str, Any]) -> dict[str, bool]:
    low = [f"{ll.MAIN}|{w}" for w in WARMUPS_MIN]

    def better(x: dict[str, Any]) -> bool:
        return bool(x["gain"]["ci_lo"] > 0 and not x["more_unprotected"])

    return {
        "G": all(better(new[k]) and new[k]["gain"]["mean"] >= rt.USEFUL for k in low),
        "Z": all(new[k]["gain"]["mean"] >= HALF * old[k]["gain"]["mean"] for k in low),
        "W": better(new["1|15"]),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    past = [r for r in rt._table("restart_times.csv") if int(r["warmup_s"]) // 60 in WARMUPS_MIN]
    new, old = by_case(rows), by_case(past)
    return {"marks": marks(new, old), "recent": new, "past": old,
            "both": by_case([*rows, *past])}  # fmt: skip


def full_problems(rows: list[dict[str, Any]]) -> list[str]:
    """Differences from the recorded simulations of old storms with a fifth of the limits."""
    old = {(r["storm"], r["warmup_s"], r["arm"]): r for name in ("lower_limits", "restart_times")
           for r in ({"warmup_s": "0", **x} for x in rt._table(f"{name}_full.csv"))}  # fmt: skip
    skip = ("wall_s", "divisor", "warmup_s", "seed")
    return [f"{r['storm']} {r['warmup_s']} {r['arm']} {k}: {r[k]} but recorded {v}" for r in rows
            for k, v in old[r["storm"], str(r["warmup_s"]), r["arm"]].items()
            if k not in skip and str(r[k]) != v]  # fmt: skip


def table(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit("the replay first")
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def summarize_full(full: list[dict[str, Any]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    best = {(r["storm"], int(r["divisor"]), int(r["warmup_s"]), r["arm"]): r for r in rows}
    gaps, inside = {}, 0
    for r in full:
        if r["arm"] == "quiet":
            continue
        key = (r["storm"], int(r["divisor"]), int(r["warmup_s"]), r["arm"])
        x = best[key]
        gaps["|".join(map(str, key))] = round(
            (int(x["best"]) - int(r["utility_dup_charged"])) / int(x["quiet_best"]), 4)  # fmt: skip
        inside += int(r["payload_steps_in_protected_modes"])
    sims = {k: int(v["utility"]) for k, v in first_test().items()}
    sims |= {(r["storm"], r["arm"]): int(r["utility"]) for r in full if int(r["divisor"]) == 1}
    names = sorted({s for s, _ in sims})
    kept = {a: [sims[s, a] / sims[s, "quiet"] for s in names] for a in ll.ARMS}
    return {"below_best": gaps, "payload_steps_in_protected_modes": inside,
            "C": max(gaps.values()) <= NEAR and not inside,
            "simulated_original_limits": {
                "n": len(names), **{a: round(float(np.mean(v)), 4) for a, v in kept.items()},
                "gain": ps.interval([y - x for x, y in zip(*kept.values(), strict=True)])},
            }  # fmt: skip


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
    rows: list[dict[str, Any]] = []
    if args.full:
        best = [] if args.check else table(args.out / "recent_gain.csv")
        jobs_ = FULL_CHECKED if args.check else full_jobs()
        for _, r, reused in run_jobs(full_one, jobs_, args.out / "full", args.workers, prov):
            rows.append(r)
            keys = ("storm", "divisor", "warmup_s", "arm", "wall_s")
            print(progress_line(r, keys, reused), end="", flush=True)
        if args.check:
            if bad := full_problems(rows):
                raise SystemExit(f"{len(bad)} differences: {bad[:3]}")
            print("the recorded simulations agree")
            return
        rows.sort(key=lambda r: (r["storm"], r["divisor"], r["warmup_s"], r["arm"]))
        ps._write(args.out / "recent_gain_full.csv", rows)
        meta = {"experiment": "Full simulations of recent storms (DL-246)", **head,
                "n_runs": len(rows), **summarize_full(rows, best)}  # fmt: skip
        (args.out / "recent_gain_full_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(json.dumps(meta, indent=2))
        return
    names, bad = list(CHECKED) if args.check else sorted(rs.storms()), []
    jobs = [(s, args.test) for s in names]
    for (s, _), got, _ in run_jobs(one, jobs, args.out / "replay", args.workers, prov):
        rows += got
        new = problems(got)
        bad += new
        print(s, new or "agrees", flush=True)
    if bad:
        raise SystemExit(f"{len(bad)} differences: {bad[:3]}")
    if args.check:
        return
    rows.sort(key=lambda r: (r["storm"], r["divisor"], r["warmup_s"], r["arm"]))
    ps._write(args.out / "recent_gain.csv", rows)
    meta = {"experiment": "Per-pass protection on recent storms (DL-246)", **head,
            "n_storms": len(names), **summarize(rows)}  # fmt: skip
    (args.out / "recent_gain_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
