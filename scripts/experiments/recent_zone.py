"""Is the wider closed zone over the South Atlantic safe on the storms of 2023 - 2026? (DL-253)

The zone of ``wider_zone`` (DL-211) was tested on 58 storms below 100 pfu of 1998 - 2014. On larger
storms it was seen only where it had been chosen. DL-252 gives the gain with it on the 14 storms of
100 pfu or more since July 2023, but the check of these storms against satellites (DL-229) left out
the South Atlantic up to L = 3. Here the test of DL-211 is repeated there. Zone, belt map, margin
and guard are unchanged.

*Files:* the pinned 2-s files of ``recent_storms``, read as there, without the stretches in which
one MetOp's file holds the other's counts (told by a voltage, not by counts), and with channel P9.

*Left out, set beforehand:* NOAA-15, by the comparison of detectors in DL-229; and NOAA-18 in the
storm of 30 May 2025, because its files end in that window and DL-229 found a corrupted value there.
Both are reported apart.

*Check before any recent file is read near the South Atlantic* (``--check``): the storms of May 2013
and January 2014 exist as 16-s text files too. From the 2-s files the danger near the belt must come
within 1 % of the recorded one at 10, 20 and 40 pfu, and what is left open, with the map alone and
with the zone, within 0.1 % of the danger.

*Marks, set before that:*

 S  At 10, 20 and 40 pfu, near the belt, with map and zone: at most 1 % of the measured danger lies
    where work is allowed and at most 5 % on any storm with 1 h of it, every count taken as
    radiation; and at most a tenth of what the map alone leaves. (Mark S of DL-211.)
 T  The same with the stricter standard of DL-224: at most 0.05 %, and 1 % on any such storm.
 D  With ``alarm``, per pass adds at most a tenth of the exposure over the conventional shutdown
    that it adds with the map alone. (Mark D of DL-211.)

A limit at which the map leaves (S) or adds (D) less than 600 s cannot decide the part on a tenth.

    uv run python scripts/experiments/recent_zone.py --out <dir> --check <2-s files of DL-186>
    uv run python scripts/experiments/recent_zone.py --out <dir> --test --workers 5
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import polar_later_storms as later
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import shutdown_ceiling as ceiling
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.evaluation.manifest import git_state

HEIGHT_KM = {**mk.HEIGHT_KM, "m01": 817.0, "m03": 817.0}  # the orbit of MetOp-02
ENDING = ("20250530", "n18")
ZONES = {"map": None, "wider": (wz.OUTER, wz.MARGIN)}
STRICT = rs.STRICT
NEAR_DANGER, NEAR_OPEN = 0.01, 0.001
Array = np.ndarray
Rows = list[dict[str, Any]]


def read(path: Path) -> dict[str, Array]:
    """``recent_storms.read_own`` with P9 added."""
    with h5py.File(path) as f:

        def column(name: str) -> Array:
            return np.asarray(f[name][:], dtype=np.float64)

        t, volts = column("time") / 1e3, column("mep_omni_biase_V")
        d = later.to_16s(
            t, column("minor_frame"), column("lat"), column("lon"), column("mep_IFC_on"),
            {k: column(f"mep_omni_cps_{k}") for k in ("p6", "p7", "p8", "p9")},
        )  # fmt: skip
    keep = ~rs.foreign(d["t"], t, volts, path.name.split("_")[1])
    return {k: v[keep] for k, v in d.items()}


@contextmanager
def with_2s(folder: Path = rs.DATA) -> Iterator[None]:
    """``wider_zone.tracks`` on the 2-s files."""
    with (
        mock.patch.object(mk, "read", read),
        mock.patch.object(mk, "HEIGHT_KM", HEIGHT_KM),
        mock.patch.object(polar, "RAW", folder),
    ):
        yield


# -- old storms, to check the reader ----------------------------------------------------------
def old_files(storm: str, folder: Path) -> list[str]:
    out = []
    for p in wz.pins(later.PINS):
        name = p["file"].rsplit("/", 1)[1]
        if p["storm"] == storm:
            if rs.sha256(folder / name) != p["sha256"]:
                raise SystemExit(f"{name} differs from its pin")
            out.append(name)
    return out


def old_storm(storm: str, folder: Path) -> Rows:
    facts = next(x for x in polar.test_storms() if x["name"] == storm)
    with with_2s(folder):
        tr = wz.tracks(facts, old_files(storm, folder))
    return [{"storm": storm, **r} for r in wz.left_open(tr, ZONES)]


def differences(rows: Rows) -> list[str]:
    """From the text files' record in ``wider_zone_candidates.csv``."""
    name = {"map": "map", "wider": f"{wz.OUTER}|{wz.MARGIN}"}
    old = {(r["storm"], float(r["limit_pfu"]), r["zone"]): r
           for r in rt._table("wider_zone_candidates.csv")}  # fmt: skip
    bad = []
    for r in rows:
        k = old[r["storm"], r["limit_pfu"], name[r["zone"]]]
        danger = float(k["danger_s"])
        more = abs(r["allowed_s"] - float(k["allowed_s"]))
        if abs(r["danger_s"] - danger) > NEAR_DANGER * danger or more > NEAR_OPEN * danger:
            bad.append(f"{r} but recorded {k}")
    return bad


# -- the storms since 2023 --------------------------------------------------------------------
def new_storm(storm: str) -> Rows:
    facts = rs.storms()[storm]
    with rg.with_recent():
        sc = ceiling.scene(storm)
    works = wz.protections(sc, (0,))[0, "baseline"]
    rows: Rows = []
    for sat, names in rs.files(storm).items():
        with with_2s():
            tr = wz.tracks(facts, names)
        both = wz.met(tr, sc, works)
        rows += [{"storm": storm, "satellite": sat, **r,
                  **(both[r["limit_pfu"]] if r["zone"] == "wider" else {})}
                 for r in wz.left_open(tr, ZONES)]  # fmt: skip
    return rows


def one(job: tuple[str, str]) -> Rows:
    """(storm, folder of the 2-s files of an old storm, or nothing)"""
    storm, folder = job
    return old_storm(storm, Path(folder)) if folder else new_storm(storm)


def merged(rows: Rows) -> Rows:
    """One row per storm, limit and zone, summed over the satellites."""
    out: dict[tuple[str, float, str], dict[str, Any]] = {}
    for r in rows:
        key = (r["storm"], float(r["limit_pfu"]), r["zone"])
        own = out.setdefault(key, dict(zip(("storm", "limit_pfu", "zone"), key, strict=True)))
        for k, v in r.items():
            if k.endswith("_s") and v != "":
                own[k] = own.get(k, 0.0) + float(v)
    return list(out.values())


def counted(r: dict[str, Any], used: list[str]) -> bool:
    return r["satellite"] in used and (r["storm"], r["satellite"]) != ENDING


def judge(rows: Rows, used: list[str]) -> dict[str, Any]:
    res = wz.safety(merged([r for r in rows if counted(r, used)]))
    strict = [s["wider"]["share"] <= STRICT[0] and s["wider"]["worst_share"] <= STRICT[1]
              for s in res["S"].values()]  # fmt: skip
    res["marks"]["T"] = wz.verdict(list(strict))
    apart = {
        "noaa15": [r for r in rows if r["satellite"] == "n15"],
        "noaa18_at_its_end": [r for r in rows if (r["storm"], r["satellite"]) == ENDING],
        "everything": rows,
    }
    res["no_marks"] = {}
    for k, x in apart.items():
        found = wz.safety(merged(x))["S"]
        res["no_marks"][k] = {q: {z: v[z] for z in ZONES} for q, v in found.items()}
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", type=Path, metavar="DIR", help="2-s files of two old storms")
    what.add_argument("--test", action="store_true", help="the 14 recent storms, once")
    args = ap.parse_args()
    git, prov = git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    if args.test and prov is None:
        raise SystemExit("the recent storms are read from a clean commit only")
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = (
        [(s, str(args.check)) for s in later.KNOWN]
        if args.check
        else [(s, "") for s in rs.storms()]
    )
    rows: Rows = []
    for job, got, reused in run_jobs(one, jobs, args.out, args.workers, prov):
        rows += got
        print(job[0], "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["storm"], r.get("satellite", ""), r["limit_pfu"], r["zone"]))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}
    name = "recent_zone_check" if args.check else "recent_zone"
    wz.write(args.out / f"{name}.csv", rows)
    if args.check:
        if bad := differences(rows):
            raise SystemExit("\n".join(bad))
        print("the 2-s files give the recorded danger near the belt")
        return
    used = list(rs.check()["used"])
    meta = {"experiment": "The wider zone on recent storms (DL-253)", **head,
            "n_storms": len(jobs), "satellites": used, **judge(rows, used)}  # fmt: skip
    (args.out / f"{name}_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta["marks"]))


if __name__ == "__main__":
    main()
