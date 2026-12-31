"""After the test of the learned edge (DL-255): what it opens to electrons, and a shorter guard.

Without a mark, looked at with the result known. On the 14 storms since July 2023, the satellites of
the test (NOAA-15, and NOAA-18 in its last days, left out):

* ``learned_edge_after.csv``: danger open with today's rule and the learned one, as tested and with
  each guard one sample shorter, so that it is no longer than the simulator's; in all, and while
  SYM-H is -150 nT or less. Beside protons, everything counted, also what looks like electrons.
* ``learned_edge_shells.csv``: where the counts that look like electrons are left open at 10 pfu, by
  shell L of the real field.

On the 102 old storms (``--cache``) the shells alone, with the frozen model.

    uv run python scripts/experiments/edge_model_after.py --out <dir> --workers 4 --cache <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import pairwise, product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_model as em
import edge_samples as es
import past_storms_comparison as ps
import polar_cutoff_check as polar
import real_field_map as rf
import recent_storms as rs
import recent_zone as rz
import wider_zone as wz
from resumable import provenance, run_jobs

SHELLS = (1.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 8.0, 99.0)
Row = dict[str, Any]


def works(d: dict[str, Any], shut: Any, chance: Any, shorter: int) -> dict[str, Any]:
    """The two rules at the usable samples, with the guard ``shorter`` samples less."""
    pick = np.flatnonzero(d["use"])
    free, seen = ~shut[pick], d["seen"][pick]
    less = shorter * polar.SAMPLE_S
    old = em.highest(d, rf.TODAY[2] - less)["dipole"][pick]
    high = em.highest(d, em.CHOSEN.guard_s - less)
    p = em.chances(chance, d, high, pick)
    return {"today": free & (old < seen - rf.TODAY[1]),
            "learned": free & (p < em.CHOSEN.chance)
            & (high["field"][pick] - seen < -em.CHOSEN.cap_deg)}  # fmt: skip


def by_shell(d: dict[str, Any], on: dict[str, Any]) -> list[Row]:
    pick = np.flatnonzero(d["use"])
    ell = 1 / np.cos(np.radians(d["field"][pick].astype(float))) ** 2
    hot = d["electrons"][pick] & (d["pfu"][pick] >= 10)
    return [{"rule": n, "l_from": a, "l_to": b, "electrons_s": wz.seconds(hot & here),
             "open_s": wz.seconds(hot & here & w), "cleared_s": wz.seconds(here & w)}
            for n, w in on.items() for a, b in pairwise(SHELLS)
            for here in [(ell >= a) & (ell < b)]]  # fmt: skip


def one(job: tuple[str, str]) -> dict[str, list[Row]]:
    """(storm, cache of the old storms or nothing)"""
    storm, cache = job
    chance = em.frozen().chance
    if cache:
        d, shut = em.load(Path(cache), storm), np.load(Path(cache) / f"{storm}_zone.npy")
        return {"rows": [], "shells": by_shell(d, works(d, shut, chance, 0))}
    rows: list[Row] = []
    shells: list[Row] = []
    for sat, names in rs.files(storm).items():
        if sat == "n15" or (storm, sat) == rz.ENDING:
            continue
        d = es.samples(rs.storms()[storm], [rs.DATA / n for n in names], rs.read_own)
        shut, pick = em.zone(d), np.flatnonzero(d["use"])
        for shorter in (0, 1):
            on = works(d, shut, chance, shorter)
            for when in ("all", "strong"):
                part = pick if when == "all" else pick[d["sym"][pick] <= rs.STRONG_NT]
                own = on if when == "all" else {n: w[np.isin(pick, part)] for n, w in on.items()}
                rows += [{"storm": storm, "satellite": sat, "guard": ("tested", "shorter")[shorter],
                          "when": when, **r} for r in em.counted(d, part, own)]  # fmt: skip
            if not shorter:
                shells += by_shell(d, on)
    return {"rows": rows, "shells": shells}


def total(rows: list[Row], keys: tuple[str, ...]) -> list[Row]:
    out: dict[tuple[Any, ...], Row] = {}
    for r in rows:
        own = out.setdefault(tuple(r[k] for k in keys), {k: r[k] for k in keys})
        for k, v in r.items():
            if k.endswith("_s"):
                own[k] = own.get(k, 0.0) + v
    return list(out.values())


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True, help="samples written by edge_samples.py")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []
    shells: list[Row] = []
    jobs = [*((s, "") for s in rs.storms()), *((s, str(args.cache)) for s in es.old_storms())]
    prov = provenance(ps.ROOT, Path(__file__))
    for (s, cache), r, _ in run_jobs(one, jobs, args.out, args.workers, prov):
        rows += r["rows"]
        shells += [{"set": "old" if cache else "recent", **x} for x in r["shells"]]
        print(s, flush=True)
    keys = ("guard", "when", "rule", "limit_pfu")
    whole = total(rows, keys)
    whole.sort(key=lambda r: tuple(str(r[k]) for k in keys))
    where = total(shells, ("set", "rule", "l_from", "l_to"))
    where.sort(key=lambda r: (r["set"], r["rule"], r["l_from"]))
    ps._write(args.out / "learned_edge_after.csv", whole)
    ps._write(args.out / "learned_edge_shells.csv", where)
    git = ps.git_state(ps.ROOT)
    share = {f"{g}|{w}|{n}|{q:g}": max(
        (sum(r["open_s"] for r in v) / x for s in rs.storms()
         for v in [[r for r in rows if (r["storm"], r["guard"], r["when"], r["rule"],
                                        r["limit_pfu"]) == (s, g, w, n, q)]]
         if (x := sum(r["danger_s"] for r in v)) >= 3600), default=0.0)
        for g, w, n, q in product(("tested", "shorter"), ("all",), ("today", "learned"), em.LIMITS)
    }  # fmt: skip
    meta = {"experiment": "After the test of the learned edge (DL-255)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "worst_storm_share": share}  # fmt: skip
    (args.out / "learned_edge_after_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for r in whole + where:
        print(r)


if __name__ == "__main__":
    main()
