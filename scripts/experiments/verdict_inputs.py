"""Which verdicts of a study rest on given rows of its table (DL-161).

A rerun replaces some rows of a recorded table. A verdict that uses none of them comes out as
recorded whatever the rerun gives, so "unchanged" says nothing about it. ``unused`` finds these
verdicts by trial: it puts invented values into the replaced rows and judges again with the
study's own functions. Two things keep a verdict from seeming unused only because it is far from
its limit: half of the trials also invent the other rows, and every summary row that the
invented values touch gets extreme numbers before it is judged. Nothing invented is written.
"""

from __future__ import annotations

import copy
import functools
import json
import random
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from types import ModuleType
from typing import Any

Row = dict[str, Any]
Judge = Callable[[list[Row]], dict[str, Any]]


def invented(
    rows: Sequence[Row], fixed: Collection[str], rng: random.Random, which: Callable[[Row], bool]
) -> list[Row]:
    """``rows`` with other numbers in the rows ``which`` picks, the ``fixed`` columns apart. A
    column is scaled and shifted alike in all rows, or in all rows of an arm and variant."""
    by_arm = rng.random() < 1 / 3
    drawn: dict[tuple[Any, ...], tuple[float, float]] = {}

    def value(x: Any, at: tuple[Any, ...]) -> Any:
        if at not in drawn:
            drawn[at] = rng.choice((0.0, 0.0, 0.5, 0.9, 1.1, 2.0)), rng.choice((0.0, 0.0, 100.0))
        scale, shift = drawn[at]
        if isinstance(x, bool):
            return (scale < 1) != (rng.random() < 0.01)
        if isinstance(x, (int, float)):
            return type(x)((x * scale + shift) * (1 + rng.random() / 100))
        if isinstance(x, str) and x[:1] == "{":
            return json.dumps({k: value(v, at) for k, v in json.loads(x).items()})
        return x

    out = []
    for r in rows:
        arm = (r.get("arm"), r.get("variant")) if by_arm else ()
        change = which(r)
        out.append({k: value(v, (*arm, k)) if change and k not in fixed else copy.copy(v)
                    for k, v in r.items()})  # fmt: skip
    return out


@contextmanager
def _summary(module: ModuleType | None, use: Callable[[list[Row]], None]) -> Iterator[None]:
    """Hands every summary that ``module.summarize`` returns to ``use`` before it is judged."""
    if module is None:
        yield
        return
    real = module.summarize

    def summarize(*args: Any) -> list[Row]:
        out: list[Row] = real(*args)
        use(out)
        return out

    module.__dict__["summarize"] = summarize
    try:
        yield
    finally:
        module.__dict__["summarize"] = real


def _extreme(before: Sequence[Row], now: Sequence[Row], rng: random.Random) -> None:
    for a, b in zip(before, now, strict=True):
        if a == b:
            continue
        for k, v in b.items():
            if k == "verdict":
                b[k] = f"not {a[k]}"
            elif isinstance(v, (int, float)) and not isinstance(v, bool) and k != "n":
                b[k] = rng.choice((-1e9, 1e9))


def unused(
    judge: Judge, rows: Sequence[Row], fixed: Collection[str], replaced: Callable[[Row], bool],
    module: ModuleType | None = None, trials: int | None = None,
) -> dict[str, int | None]:  # fmt: skip
    """Every verdict of ``judge`` with the first trial that changed it by changing the
    ``replaced`` rows; None if no trial did, so that it uses none of them. ``module`` is the
    study's script if its ``summarize`` returns the rows that are judged."""
    first: dict[str, int | None] = dict.fromkeys(judge(copy.deepcopy(list(rows))))
    done = tried = 0
    for t in range(trials or (300 if module is None else 30)):
        if None not in first.values():
            break
        tried += 1
        rng = random.Random(t)
        start = list(rows) if t % 2 else invented(rows, fixed, rng, lambda r: True)
        before: list[Row] = []
        try:
            with _summary(module, lambda out, b=before: b.extend(copy.deepcopy(out))):  # type: ignore[misc]
                a = judge(copy.deepcopy(start))
            with _summary(module, lambda out, b=before, g=rng: _extreme(b, out, g)):  # type: ignore[misc]
                b = judge(invented(start, fixed, rng, replaced))
        except ZeroDivisionError:  # an invented QUIET utility of 0
            continue
        done += 1
        for k, at in first.items():
            if at is None and a.get(k) != b.get(k):
                first[k] = t
    if done < tried / 2:
        raise ValueError(f"only {done} of {tried} trials could be judged")
    return first


# -- the campaign of rerun_current.py ------------------------------------------------------------
# ``rc`` is that script: it is passed in because it uses this module itself.
def ruled(rc: Any, study: str, verdict: str) -> bool:
    """A verdict that C9 is judged on: of a study with a stated rule; details do not count."""
    return bool(rc.is_verdict(verdict)) and (
        study in rc.RULED or (study == "heldout" and verdict.startswith("all/"))
    )


def flat(rc: Any, verdicts: Row) -> Row:
    out: Row = rc._flat(json.loads(json.dumps(verdicts))) if verdicts else {}
    return out


@functools.cache
def untouched(rc: Any, study: str) -> frozenset[str]:
    """The ruled verdicts of ``study`` that use no row the campaign replaces, so that no rerun
    can test them. Depends on recorded files only."""
    changing = set(rc.out_of_date(study))
    if study in rc.PAIRS:
        name = rc.PAIRS[study][1]
        arms = {k[:3] for k in changing}  # group, storm, arm

        def replaced(r: Row) -> bool:
            return (r["group"], r["storm"], r["arm"]) in arms

        def judge(rows: list[Row]) -> Row:
            return flat(rc, rc.pair_verdicts(study, rows))
    else:
        name = rc.STUDIES[study].file

        def replaced(r: Row) -> bool:
            return rc.cr.key(name, r) in changing

        def judge(rows: list[Row]) -> Row:
            return flat(rc, rc.SUMMARIES[study](rows)[1])

    # these judge the rows that their ``summarize`` returns
    modules = {"handover": rc.hc, "multi_storm": rc.ms, "protection": rc.pc, "heldout": rc.he}
    recorded = rc.typed(rc.cr.read(rc.RESULTS / name))
    fixed = rc.TEXT | {"seed", "n_tasks", "wall_s"}
    first = unused(judge, recorded, fixed, replaced, modules.get(study))
    return frozenset(k for k, at in first.items() if at is None and ruled(rc, study, k))
