# /// script
# dependencies = ["cdflib==1.3.17", "numpy"]
# ///
"""The belt map at 525 km against a satellite that flew there: SAMPEX, 470 - 635 km (DL-190).

    PYTHONPATH=src uv run --no-project --with cdflib==1.3.17 --with numpy \
        python scripts/experiments/belt_sampex_check.py --data <dir> --out <file.json> [--fetch]

The map comes from about 830 km. SAMPEX / PET measured protons of 19 - 500 MeV by direction on 16 of
the same days. Its directional flux is binned by L and by the field where the protons turn back,
B / sin^2(pitch), and averaged over all directions for the B and L of each place at 525 km. The
satellites share no detector and no orbit; only the field model and the days are common.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

import cdflib
import numpy as np

from astramesh.dynamics.radiation_belt import (
    BOX_LAT,
    BOX_LON,
    BeltAtHeight,
    BeltMap,
    Field,
    position_km,
)

ROOT = Path(__file__).resolve().parents[2]
URL = "https://spdf.gsfc.nasa.gov/pub/data/sampex/combined_cdaweb"
DAYS = [*range(20000404, 20000409), *range(20020316, 20020322), *range(20031208, 20031213)]
KINDS = ("pet_proton-alpha-flux-6s", "orbit-attitude_6s")
HEIGHT_KM, YEAR = 525.0, 2003.0
Array = np.ndarray


def name(kind: str, day: int) -> str:
    return f"sampex_{kind}_{day}_v01.cdf"


def load(data: Path) -> dict[str, Array]:
    out: dict[str, list[Array]] = {k: [] for k in ("l", "bm", "j", "height")}
    for day in DAYS:
        c, o = (cdflib.CDF(data / name(k, day)) for k in KINDS)
        t, to = c.varget("Epoch"), o.varget("Epoch")
        i = np.clip(np.searchsorted(to, t), 0, len(to) - 1)
        ok, j = np.abs(to[i] - t) <= 6000, np.zeros(len(t))
        for k in range(1, 5):
            x = c.varget(f"proton{k}_flux")
            ok &= (x > -1e30).all(axis=1) & (c.varget(f"proton{k}_flag") == 0)
            j += (np.where(x > -1e30, x, 0) * 2 * c.varget(f"proton{k}_energy_halfwidth")).sum(1)
        ell, pitch, geo = (o.varget(k)[i] for k in ("L_shell", "Pitch", "GEO_Sphr_Pos"))
        s2 = np.sin(np.radians(pitch)) ** 2
        lon = (geo[:, 1] + 180) % 360 - 180
        ok &= (ell > 1) & (ell < 3) & (s2 > 0.05) & (geo[:, 2] > BOX_LAT[0])
        ok &= (geo[:, 2] < BOX_LAT[1]) & (lon > BOX_LON[0]) & (lon < BOX_LON[1])
        for k, v in (("l", ell), ("bm", o.varget("B_mag")[i] * 1e5 / np.maximum(s2, 0.01)),
                     ("j", j), ("height", o.varget("GEO_Alt")[i])):  # fmt: skip
            out[k].append(np.asarray(v)[ok])
    return {k: np.concatenate(v) for k, v in out.items()}


def average(d: dict[str, Array], b: Array, ell: Array) -> Array:
    """Mean over all directions of the binned directional flux at each (B, L)."""
    dl, db = 0.05, 400.0
    edges = [np.arange(1.0, 3.0 + dl, dl), np.arange(15_000.0, 60_001.0, db)]
    n = np.histogram2d(d["l"], d["bm"], edges)[0]
    s = np.histogram2d(d["l"], d["bm"], edges, weights=d["j"])[0]
    mid = edges[1][:-1] + db / 2
    turn = 1 / (1 - ((np.arange(400) + 0.5) / 400) ** 2)
    out = np.full(len(b), np.nan)
    for k in np.flatnonzero((ell > 1) & (ell < 3)):
        i = min(int((ell[k] - 1) / dl), len(n) - 1)
        has = n[i] >= 3
        if has.sum() >= 3 and b[k] >= mid[has][0] - db / 2:
            out[k] = np.interp(b[k] * turn, mid[has], s[i][has] / n[i][has], right=0).mean()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    a.data.mkdir(parents=True, exist_ok=True)
    sha = {}
    for day in DAYS:
        for kind in KINDS:
            f = a.data / name(kind, day)
            if a.fetch and not f.exists():
                with urllib.request.urlopen(f"{URL}/{kind}/{day // 10000}/{f.name}") as r:
                    f.write_bytes(r.read())
            sha[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
    d = load(a.data)
    lat, lon = (x.ravel() for x in np.meshgrid(np.arange(-60.0, 19), np.arange(-118.0, 57),
                                               indexing="ij"))  # fmt: skip
    field = Field.load(ROOT / "configs/data/igrf14_1995_2030.json", YEAR)
    grid = BeltAtHeight.build(field, HEIGHT_KM)
    told = grid.flux(BeltMap.load(ROOT / "configs/data/belt_map.json"), lat, lon)
    seen = average(d, *grid.coordinates(lat, lon))
    own = np.linalg.norm(field.at(position_km(lat, lon, HEIGHT_KM)), axis=1)
    area, both = np.cos(np.radians(lat)), np.isfinite(seen)

    def git(*x: str) -> str:
        return subprocess.run(["git", *x], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()  # fmt: skip

    res: dict[str, Any] = {
        "experiment": "Belt map against SAMPEX (DL-190)", "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")), "n_samples": len(d["l"]),
        "sampex_height_km": [round(float(f(d["height"])), 1) for f in (np.min, np.max)],
        "largest_field_interpolation_error": round(float(np.max(np.abs(
            grid.coordinates(lat, lon)[0] / own - 1))), 5),
        "peak_pfu": {"map": round(float(told.max()), 1),
                     "sampex": round(float(np.nanmax(seen)), 1)},
        "ratio_sampex_over_map": {}, "area_at_or_above": {}, "files_sha256": sha,
    }  # fmt: skip
    for lo, hi in ((20, 50), (50, 100), (100, 200), (200, 1000)):
        r = (seen / np.maximum(told, 1e-9))[both & (told >= lo) & (told < hi)]
        res["ratio_sampex_over_map"][f"{lo}-{hi}"] = {
            "p10": round(float(np.percentile(r, 10)), 2), "median": round(float(np.median(r)), 2),
            "p90": round(float(np.percentile(r, 90)), 2), "n": len(r)}  # fmt: skip
    for x in (10, 20, 50, 100):
        m, s = told >= x, both & (seen >= x)
        res["area_at_or_above"][str(x)] = {
            "sampex_over_map": round(float(area[s].sum() / area[m].sum()), 3),
            "share_of_sampex_outside_map":
                round(float(area[s & ~m].sum() / area[s].sum()), 4) if s.any() else None,
        }  # fmt: skip
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "files_sha256"}, indent=2))


if __name__ == "__main__":
    main()
