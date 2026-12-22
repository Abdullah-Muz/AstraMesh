"""Run an experiment's jobs in a process pool, keeping finished ones across restarts.

A long recorded run can be stopped from outside (memory pressure, a reboot). Each finished
job is saved under ``<out>/partial/``; a restart reuses it only if it was produced by the
same script, git commit and lockfile, from a clean tree both times. A dirty tree neither
saves nor reuses anything, so previews never leak into recorded results.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
from collections.abc import Callable, Hashable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from astramesh.evaluation.manifest import git_state


def provenance(root: Path, script: Path) -> dict[str, Any] | None:
    """What a saved job must match to be reused; None if the tree is not clean."""
    git = git_state(root)
    if git["dirty"] is not False or not git["commit"]:
        return None
    return {
        "commit": git["commit"],
        "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        "lockfile_sha256": hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest(),
    }


def _path(store: Path, job: Hashable) -> Path:
    return store / (hashlib.sha256(repr(job).encode()).hexdigest()[:24] + ".pkl")


def _load(path: Path, job: Hashable, prov: dict[str, Any]) -> Any | None:
    try:
        saved = pickle.loads(path.read_bytes())
    except (OSError, EOFError, pickle.UnpicklingError):
        return None
    if saved["provenance"] != prov or saved["job"] != job:
        return None
    return saved["result"]


def run_jobs[J: Hashable](
    run_one: Callable[[J], Any],
    todo: Sequence[J],
    out: Path,
    workers: int,
    prov: dict[str, Any] | None,
) -> Iterator[tuple[J, Any, bool]]:
    """Yield (job, result, reused) for every job: saved ones first, then as they finish."""
    store = out / "partial"
    missing: list[J] = []
    for job in todo:
        got = None if prov is None else _load(_path(store, job), job, prov)
        if got is None:
            missing.append(job)
        else:
            yield job, got, True
    if not missing:
        return
    store.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(workers) as ex:
        futs = {ex.submit(run_one, j): j for j in missing}
        for fut in as_completed(futs):
            job, res = futs[fut], fut.result()
            if prov is not None:
                path = _path(store, job)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(pickle.dumps({"provenance": prov, "job": job, "result": res}))
                os.replace(tmp, path)
            yield job, res, False


def progress_line(row: dict[str, Any], keys: Sequence[str], reused: bool) -> str:
    return json.dumps({**{k: row[k] for k in keys}, "reused": reused}) + "\n"
