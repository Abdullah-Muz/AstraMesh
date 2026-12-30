"""Turns agreed in advance, for satellites that have lost contact (after DL-235's result)

The chosen rules of ``online_switching`` need the reports of the peers. Without any contact every
payload acts alone, and all four switch on for the same stretch. Here they fall back on turns fixed
beforehand: the passes from pole to pole are counted from the start of the window, and during an
alarm spacecraft ``j`` is powered only on every fourth one, starting with its own number. The count
follows from the predicted track, so no message is needed. Otherwise a payload acts as before
without peers: ``due`` for few targets, and ``own_keep`` for team coverage.

**After the fact and on the 28 building storms only.** It was tried after the test storms had been
read, it has no mark, and it was not run on a test storm. It refuses them.

    uv run python scripts/experiments/online_switching_fallback.py --out <dir> --workers 3
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import online_switching as on
import past_storms_comparison as ps
from resumable import provenance, run_jobs

POLEWARD_DEG = 50.0  # every pole-to-pole pass reaches this on both sides
CASES = {"science": "due", "team": "own_keep"}


def passes(guard: np.ndarray) -> np.ndarray:
    """By step and spacecraft, the number of the pass, which changes in the middle of each pole."""
    out = np.zeros(guard.shape, dtype=int)
    for j, a, b in on.sb.runs(guard >= POLEWARD_DEG):
        if a > 0:  # a window that begins near a pole begins with pass 0
            out[(a + b) // 2 :, j] += 1
    return out


def fixed_turns(v: Any) -> Any:
    """The same view, in which a payload may be powered during an alarm on its own passes only."""
    steps, n = v.allowed.shape
    own = passes(v.guard[:steps]) % n == np.arange(n)
    ok = ~v.alarm | own
    return replace(v, allowed=v.allowed & ok, use=v.use & ok, _clear={})


def one(storm: str) -> list[dict[str, Any]]:
    if on.is_test(storm):
        raise PermissionError(f"{storm} is a test storm")
    sc = on.scene(storm)
    may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1] for a in ll.ARMS for w in on.WARMUPS_MIN}
    rows = []
    for w in on.WARMUPS_MIN:
        v = on.view(sc, may, w)
        turns = fixed_turns(v)
        for m, rule in CASES.items():
            for b in (on.MARKED[m] // 2, on.MARKED[m]):
                power, ready, count = on.fly(turns, on.RULES[rule], b, 60 * w // sc.step_s)
                if (power & ~v.allowed).any() or (ready & ~v.use).any():
                    raise RuntimeError(f"{storm}: on where today's rule is off")
                got = on.science(ready, v) if m == "science" else int(ready.any(axis=1).sum())
                rows.append({"storm": storm, "warmup_s": 60 * w, "measure": m, "rule": rule,
                             "budget_per_day": b, "kept": got, "switch_ons": count})  # fmt: skip
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    arms, _ = on.recorded()
    res = {}
    for m, w, b in sorted({(r["measure"], int(r["warmup_s"]), int(r["budget_per_day"]))
                           for r in rows}):  # fmt: skip
        mine = [r for r in rows if (r["measure"], int(r["warmup_s"]), int(r["budget_per_day"]))
                == (m, w, b)]  # fmt: skip
        quiet = np.array([arms[r["storm"], "quiet"][m] for r in mine], dtype=float)
        base, full = (np.array([arms[r["storm"], w, a][m] for r in mine]) / quiet for a in ll.ARMS)
        kept = np.array([int(r["kept"]) for r in mine]) / quiet
        res[f"{m}|{w // 60}|{b}"] = {
            "share_of_gain": round(on._ratio(kept - base, full - base), 3),
            "storms_below_baseline": int((kept < base).sum()),
            "switch_ons_per_spacecraft": round(
                float(np.mean([int(r["switch_ons"]) for r in mine])) / 4, 1),
        }  # fmt: skip
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    names = [s for s in sorted([*ps.storms(), *ps.storms(ps.ADDED)]) if not on.is_test(s)]
    rows: list[dict[str, Any]] = []
    for s, got, _ in run_jobs(one, names, args.out, args.workers, prov):
        rows += got
        print(s, flush=True)
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["measure"], r["budget_per_day"]))
    ps._write(args.out / "online_switching_fallback.csv", rows)
    meta = {"experiment": "Fixed turns without contact, building storms (after DL-235)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(names),
            "cases": summarize(rows)}  # fmt: skip
    (args.out / "online_switching_fallback_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
