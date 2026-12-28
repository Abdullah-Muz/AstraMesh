"""What is left near the belt on the three storms that failed mark A of DL-209? Added afterwards.

    uv run python scripts/experiments/belt_leftover.py --out <dir>      # about 2 min

At 10, 20 and 40 pfu the time at or above the limit where work is allowed near the belt is split by
day, by magnetic shell and by P7 / P6, the detector's higher channel over the lower one, both above
background. DL-180 takes a ratio below 0.1 for electrons. As in ``belt_electrons``, the shells
2 <= L < 3.2 are then compared between the longitudes of the belt and all others, with and without
that filter: storm protons would reach a shell at every longitude, trapped particles come this low
only over the South Atlantic.

This describes three storms chosen because they failed. It sets no rule and changes no mark.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_electrons as el
import belt_study as bs
import low_limit_belt as st
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar

from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BOX_LAT,
    BOX_LON,
    BeltAtHeight,
    BeltMap,
    Field,
    widened,
)

STORMS = ("20031031", "20040911", "20050114")
RATIOS = (0.0, 0.05, 0.1, 0.2, 0.4, np.inf)
SHELLS = (1.0, 1.5, 2.0, 2.5, 3.2, np.inf)
Array = np.ndarray


def label(edges: tuple[float, ...], k: int) -> str:
    return f"{edges[k]:g}+" if np.isinf(edges[k + 1]) else f"{edges[k]:g}-{edges[k + 1]:g}"


def split(x: Array, edges: tuple[float, ...], hot: Array) -> dict[str, float]:
    """Seconds of ``hot`` by bin of ``x``; values below the first edge count in the first bin."""
    k = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, len(edges) - 2)
    return {label(edges, i): float((hot & (k == i)).sum()) * polar.SAMPLE_S
            for i in range(len(edges) - 1)}  # fmt: skip


def added(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        out[k] = added(out.get(k, {}), v) if isinstance(v, dict) else out.get(k, 0.0) + v
    return out


def one(storm: dict[str, Any], files: list[str]) -> dict[str, Any]:
    from astramesh.forecast.replay import StormSeries

    ser = StormSeries.load(storm["series_file"], storm["series_sha256"])
    t0 = ser.start_ns / 1e9
    field = Field.load(mk.IGRF, decimal_year(dt.datetime.fromtimestamp(t0, dt.UTC)))
    belt = BeltMap.load(mk.OUT)
    days: dict[str, list[dict[str, Array]]] = {}
    for f in sorted(files):
        days.setdefault(f.split("_")[1], []).append(mk.read(polar.RAW / f))
    res: dict[str, Any] = {}
    for sat, parts in days.items():
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        o = np.argsort(d["t"], kind="stable")
        d = {k: v[o] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        seen = polar.cutoffs(polar.lookup(ser.sym_h_nt, ser, d["t"], ser.latency_ns / 1e9))
        free = polar.cleared(d["t"], lam, seen, polar.MARGIN_DEG)
        told = BeltAtHeight.build(field, mk.HEIGHT_KM[sat]).flux(belt, d["lat"], d["lon"])
        box, pfu = mk.belt_samples(d), mk.upper_flux(d)
        shell = 1 / np.cos(np.radians(lam)) ** 2
        p6, p7 = (np.maximum(d[k] - polar.background(lam), 0.0) for k in ("p6", "p7"))
        ratio = p7 / np.maximum(p6, 1e-9)
        filtered = el.electrons(d, lam, el.RATIOS["dl180"])
        valid = np.min([d[k] for k in ("p6", "p7", "p8", "p9")], axis=0) >= 0
        valid &= ~((d["p6"] > 50) & (d["p9"] > 0.95 * d["p6"]))
        ring = valid & free & (d["lat"] < 0) & (shell >= el.SHELLS[0]) & (shell < el.SHELLS[1])
        near = (d["lon"] > BOX_LON[0]) & (d["lon"] < BOX_LON[1]) & (d["lat"] > BOX_LAT[0])
        day = np.floor((d["t"] - t0) / 86400).astype(int)
        for lim in st.LIMITS_PFU:
            work = free & ~widened(told >= lim, int(bs.GUARD_S // polar.SAMPLE_S) + 1)
            hot = box & (pfu >= lim) & work
            one_sat: dict[str, Any] = {
                "allowed_s": float(hot.sum()) * polar.SAMPLE_S,
                "by_day": {(dt.datetime.fromtimestamp(t0, dt.UTC) + dt.timedelta(int(k))).strftime(
                    "%Y-%m-%d"): float((hot & (day == k)).sum()) * polar.SAMPLE_S
                    for k in range(int(day.min()), int(day.max()) + 1)},
                "by_shell": split(shell, SHELLS, hot), "by_ratio": split(ratio, RATIOS, hot),
                "by_shell_unfiltered_out": split(shell, SHELLS, hot & ~filtered),
            }  # fmt: skip
            for where, m in (("belt_longitudes", near), ("other_longitudes", ~near)):
                in_ring = ring & m & work
                one_sat[f"ring_{where}"] = {
                    "seen_s": float(in_ring.sum()) * polar.SAMPLE_S,
                    "hot_s": float((in_ring & (pfu >= lim)).sum()) * polar.SAMPLE_S,
                    "hot_not_electrons_s":
                        float((in_ring & (pfu >= lim) & ~filtered).sum()) * polar.SAMPLE_S,
                }  # fmt: skip
            res = added(res, {f"{lim:.0f}": one_sat})
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, files = ps.git_state(ps.ROOT), st.pinned_files()
    facts = {s["name"]: s for s in polar.test_storms()}
    res = {s: one(facts[s], files[s]) for s in STORMS}
    meta = {"experiment": "What is left near the belt on three storms (DL-210)",
            "git_commit": git["commit"], "git_dirty": git["dirty"],
            "added_after_the_result_of": "DL-209", "storms": res}  # fmt: skip
    (args.out / "belt_leftover.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
