"""Where was the danger that the belt map alone left open on the recent storms? (DL-254)

Written after the result of ``recent_zone`` was known. It changes no mark. For every storm, the time
at or above 10 pfu near the belt where work is allowed with the map alone, by shell L, with the part
that only electrons can explain (P7 below a tenth of P6), and the part that the wider zone closes.

    uv run python scripts/experiments/recent_zone_after.py --out <dir> --workers 7
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import recent_storms as rs
import recent_zone as rz
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.radiation_belt import trapped
from astramesh.evaluation.manifest import git_state

LIMIT, STEP = 10.0, 0.2


def one(storm: str) -> list[dict[str, Any]]:
    out: dict[float, dict[str, Any]] = {}
    for sat, names in rs.files(storm).items():
        if sat == "n15" or (storm, sat) == rz.ENDING:
            continue
        with rz.with_2s():
            tracks = wz.tracks(rs.storms()[storm], names)
        for x in tracks:
            shut = x["told"] >= LIMIT
            wide = wz.closed(shut | trapped(x["b"], x["ell"], x["foot"], wz.OUTER, wz.MARGIN))
            left = x["box"] & (x["pfu"] >= LIMIT) & x["free"] & ~wz.closed(shut)
            shell = np.floor(x["ell"] / STEP + 1e-9) * STEP
            for ell in np.unique(shell[left]):
                at = left & (shell == ell)
                r = out.setdefault(round(float(ell), 1), dict.fromkeys(
                    ("open_map_s", "electrons_s", "closed_by_zone_s", "max_pfu"), 0.0))  # fmt: skip
                r["open_map_s"] += wz.seconds(at)
                r["electrons_s"] += wz.seconds(at & x["electrons"])
                r["closed_by_zone_s"] += wz.seconds(at & wide)
                r["max_pfu"] = round(max(r["max_pfu"], float(x["pfu"][at].max())), 1)
    return [{"storm": storm, "shell_from": k, **out[k]} for k in sorted(out)]


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    rows: list[dict[str, Any]] = []
    for _, got, _ in run_jobs(one, list(rs.storms()), args.out / "after", args.workers, prov):
        rows += got
    rows.sort(key=lambda r: (r["storm"], r["shell_from"]))
    ps._write(args.out / "recent_zone_shells.csv", rows)
    meta = {"experiment": "Danger left open by the belt map alone, by shell (DL-254)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "limit_pfu": LIMIT,
            "open_map_s": sum(r["open_map_s"] for r in rows)}  # fmt: skip
    (args.out / "recent_zone_shells_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
