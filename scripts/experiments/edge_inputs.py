"""How much each input of the learned edge (DL-255) counts.

A tree model has no weights like a neural network. Here one input at a time is shuffled among
readings, and the rise of the log loss says how much the model needs it. Inputs that say much the
same stand in for each other, so the four groups are shuffled whole as well. On readings of the 102
storms of 1998 to 2014 that the model was trained on, 200 of each storm; it describes the model and
is no test of it.

    uv run python scripts/experiments/edge_inputs.py --cache <dir> --out <dir> --workers 5
"""

from __future__ import annotations

import argparse
import hashlib
import json
from functools import cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import edge_model as em
import numpy as np
import past_storms_comparison as ps

GROUPS = {
    "Magnetic storm": ("sym", "sym_1h", "sym_3h", "sym_min_6h", "sym_min_24h", "ae_1h", "ae_6h"),
    "Protons": ("log_flux_10", "log_flux_3h", "log_flux_max_12h"),
    "Distance to the edge": ("below_field", "below_dipole", "field", "seen"),
    "Place and time": ("south", "lon", "mlt_sin", "mlt_cos"),
}
EACH, SEEDS = 200, (1, 2, 3)


def loss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(np.where(y, np.log(p), np.log(1 - p))))


@cache
def readings(folder: Path) -> tuple[np.ndarray, np.ndarray]:
    xs, ys, rng = [], [], np.random.default_rng(255)
    for path in sorted(folder.glob("*.npz")):
        x, y = em.training(em.load(folder, path.stem))
        i = rng.permutation(len(y))[:EACH]
        xs.append(x[i])
        ys.append(y[i])
    return np.concatenate(xs), np.concatenate(ys)


def shuffled(job: tuple[Path, tuple[str, ...], int]) -> float:
    folder, names, seed = job
    x, y = readings(folder)
    x, order = x.copy(), np.random.default_rng(seed).permutation(len(y))
    for n in names:
        k = em.FEATURES.index(n)
        x[:, k] = x[order, k]
    return loss(em.frozen().chance(x), y)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    parts = [(), *((f,) for f in em.FEATURES), *GROUPS.values()]
    jobs = [(args.cache, p, s) for p in parts for s in SEEDS if p or s == SEEDS[0]]
    with Pool(args.workers) as pool:
        got = pool.map(shuffled, jobs, chunksize=1)
    by: dict[tuple[str, ...], list[float]] = {}
    for (_, p, _), v in zip(jobs, got, strict=True):
        by.setdefault(p, []).append(v)
    base = by.pop(())[0]
    m = em.frozen()
    asks = np.bincount(m.feature[m.feature >= 0], minlength=len(em.FEATURES))
    git = ps.git_state(ps.ROOT)
    _, y = readings(args.cache)
    out: dict[str, Any] = {
        "experiment": "How much each input of the learned edge counts (DL-255)",
        "git_commit": git["commit"], "git_dirty": git["dirty"],
        "model_sha256": hashlib.sha256(em.MODEL.read_bytes()).hexdigest(),
        "readings": len(y), "dangerous": int(y.sum()), "log_loss": round(base, 5),
        "rise": {f: round(float(np.mean(by[(f,)])) - base, 5) for f in em.FEATURES},
        "spread": {f: round(float(np.ptp(by[(f,)])), 5) for f in em.FEATURES},
        "rise_of_group": {g: round(float(np.mean(by[p])) - base, 5) for g, p in GROUPS.items()},
        "questions": dict(zip(em.FEATURES, asks.tolist(), strict=True)),
    }  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "learned_edge_inputs.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
