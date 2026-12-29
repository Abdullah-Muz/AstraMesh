"""Which measured danger did the field map's rule leave open? (DL-225, after the result of DL-224)

Every sample of the test sets of ``real_field_map`` that measures 10 pfu or more where the new rule
lets a payload work, with its place, its shell in the real field, the flux at geostationary orbit
and the ratio of the counts above 35 MeV to those above 16 MeV. It describes; it changes no mark.

    uv run python scripts/experiments/real_field_leftover.py --out <dir>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import polar_cutoff_check as polar
import real_field_map as rf

LIMIT_PFU = 10.0


def satellites(files: list[str]) -> Iterator[tuple[str, dict[str, np.ndarray]]]:
    """In the order of ``rf.tracks``."""
    days: dict[str, list[dict[str, np.ndarray]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(polar.read(polar.RAW / f))
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        if len(d["t"]):
            o = np.argsort(d["t"], kind="stable")
            yield sat, {k: v[o] for k, v in d.items()}


def one(job: tuple[str, str]) -> list[dict[str, Any]]:
    kind, storm = job
    files = rf.files_of(kind)[storm]
    facts = (ps.storms(ps.SMALL) if kind == "small" else
             {s["name"]: s for s in polar.test_storms()})[storm]  # fmt: skip
    rows = []
    for x, (sat, d) in zip(rf.tracks(facts, files), satellites(files), strict=True):
        for j in np.flatnonzero(rf.works(x, rf.NEW) & (x["pfu"] >= LIMIT_PFU)):
            lam = float(x["lam"]["field"][j])
            rows.append({
                "set": kind, "storm": storm, "satellite": sat, "t_unix": round(float(d["t"][j])),
                "lat": round(float(d["lat"][j]), 1), "lon": round(float(d["lon"][j]), 1),
                "l_shell": round(1 / np.cos(np.radians(lam)) ** 2, 2),
                "below_edge_deg": round(float(x["seen"][j]) - lam, 1),
                "pfu": round(float(x["pfu"][j]), 1), "goes_pfu": round(float(x["goes"][j]), 2),
                "p7_over_p6": round(float(d["p7"][j] / d["p6"][j]), 3),
                "electrons": int(x["electrons"][j]),
            })  # fmt: skip
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(k, s) for k in rf.TEST_PFU for s in sorted(rf.files_of(k))]
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(args.workers) as ex:
        for r in ex.map(one, jobs):
            rows += r
    rf.write(args.out / "real_field_map_open.csv", rows)
    print(len(rows), "samples")
    return 0


if __name__ == "__main__":
    sys.exit(main())
