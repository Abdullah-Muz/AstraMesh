"""The current value of a recorded run (DL-159).

``rerun_current.py`` reruns the configurations whose recorded row the current code no longer
gives. The recorded files stay as they are; the new rows are kept in
``docs/results/rerun_current/``, in files with the names and columns of the recorded ones.

``rows(name)`` returns a recorded table with every rerun row in place of the row it replaces,
and without the rows that are known to be out of date but were not rerun ("withdrawn"). A
reproduction check that reads its reference through this module compares with the current
value and still stops on any difference: no column is skipped and there is no tolerance. For
a withdrawn row it finds no recorded run, which also stops it. Without the folder, ``rows``
returns the recorded file.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
FOLDER = "rerun_current"
META = "rerun_current_meta.json"
_STORM = ("storm", "planner", "arm", "seed")
_PAIR = ("group", "storm", "arm", "variant", "seed")
KEYS: dict[str, tuple[str, ...]] = {  # recorded table -> the columns that name one row
    "storm_replay.csv": ("variant", "planner", "seed"),
    "per_spacecraft_risk_cases.csv": ("case",),
    "per_spacecraft_risk.csv": ("case", "spacecraft"),
    "handover_runs.csv": ("scenario", "forecast", "planner", "arm", "seed"),
    "handover_tuning.csv": ("arm", "seed"),
    "protection_tuning.csv": ("arm", "seed"),
    "multi_storm_runs.csv": _STORM,
    "protection_runs.csv": _STORM,
    "ablation_runs.csv": _STORM,
    "heldout_runs.csv": _STORM,
    "spread_runs.csv": ("spacing_km", "arm", "seed"),
    "resync_runs.csv": _PAIR,
    "b4_status_runs.csv": _PAIR,
}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def key(name: str, row: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(row[k]) for k in KEYS[name])


def merge(
    name: str,
    recorded: Sequence[dict[str, Any]],
    new: Iterable[dict[str, Any]],
    withdrawn: Iterable[Sequence[str]] = (),
) -> list[dict[str, Any]]:
    """``recorded`` with the ``new`` rows in place of the ones they replace, in the recorded
    order, without the ``withdrawn`` keys. A new row must replace exactly one recorded row of
    the same configuration."""
    by = {key(name, r): r for r in recorded}
    if len(by) != len(recorded):
        raise ValueError(f"{name}: two recorded rows have the same key")
    fresh: dict[tuple[str, ...], dict[str, Any]] = {}
    for r in new:
        k = key(name, r)
        if k not in by or k in fresh:
            raise ValueError(f"{name}: {k} does not replace exactly one recorded row")
        if by[k].get("config_hash") != r.get("config_hash"):
            raise ValueError(f"{name}: {k} has another configuration than the recorded row")
        fresh[k] = r
    out_of_date = {tuple(map(str, k)) for k in withdrawn}
    if out_of_date - set(by) or out_of_date & set(fresh):
        raise ValueError(f"{name}: a withdrawn row is unknown, or was rerun")
    return [fresh.get(k, r) for k, r in by.items() if k not in out_of_date]


def rows(name: str, results: Path | None = None) -> list[dict[str, str]]:
    """The recorded table ``name`` with its current values (see the module docstring)."""
    results = results or RESULTS
    recorded = read(results / name)
    meta_file = results / FOLDER / META
    if not meta_file.is_file():
        return recorded
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    if meta["git_dirty"] is not False or meta["preview"]:
        raise ValueError(f"{meta_file}: not a recorded rerun from a clean tree")
    if name not in meta["recorded_sha256"]:
        return recorded
    if meta["recorded_sha256"][name] != hashlib.sha256((results / name).read_bytes()).hexdigest():
        raise ValueError(f"{name} is not the recorded file that the rerun replaces rows of")
    new = results / FOLDER / name
    return merge(
        name, recorded, read(new) if new.is_file() else [], meta["withdrawn"].get(name, [])
    )
