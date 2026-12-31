"""Should a radiation feed that has gone missing count as an alarm, and how soon? (DL-264)

Today it does not: a reading is used for up to 60 min, and 10 min after that the supervisor goes to
a watch mode in which the payload works on (DL-056). DL-262 found that every kind of protection
then works on in danger if the feed fails before a storm, and tried one repair on the combination.

*The watch:* if a spacecraft has had no new valid proton reading for ``wait_s``, it acts as in an
alarm until the next one comes. It only ever closes: where today's rule is off, it stays off.
``all`` switches the payload off, ``zone`` only near the danger zone, with the edge where it is
taken without a magnetic reading (the widest the storm model knows). After either a restart is
needed.

*Protections:* ``baseline``, the conventional shutdown, with ``all`` or ``zone``; ``per_pass`` and
``together`` (DL-257), with ``zone``. Belt map, wider zone in alarms, a fifth of the limits and a
restart of 15 min for all, as in DL-261.

*Outages,* the whole feed for all four spacecraft: 24 h, from ``STORM_H`` before or after the first
alarm of the storm; and ``CALM_H`` hours long on the first day, before any storm.

*Replay* of supervisor and rule as in ``together_faults``, whose code is used unchanged.

    uv run python scripts/experiments/feed_watch.py --out <dir> --build --workers 7
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import online_switching as on
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import together_faults as tf
from resumable import provenance, run_jobs

from astramesh.agents.supervisor import PROTECTIVE, RECOVERY, SCIENCE_MODES

HOUR = 3600
KINDS = (("baseline", "all"), ("baseline", "zone"), ("per_pass", "zone"), ("together", "zone"))
WAITS_S = (20 * 60, 40 * 60, 70 * 60, 120 * 60)  # 70 min: what DL-262 tried
STORM_H = (-12.0, -2.0, -1.0, 0.0, 6.0)
CALM_H = (2, 6, 24)
CALM_START_H = 12
BUILD = ("19980430", "20000712", "20001107", "20020419", "20040724", "20061205", "20120305",
         "20140105")  # fmt: skip
Row = dict[str, Any]


class Shell(tf.Shell):
    """That of ``together_faults`` with the watch. ``wait`` None: today's supervisor."""

    def __init__(self, board: tf.Board, j: int, settings: Any, last_valid: np.ndarray,
                 wait: int | None, how: str) -> None:  # fmt: skip
        super().__init__(board, j, settings)
        self.last_valid, self.wait, self.how = last_valid, wait, how
        self.cold = -(10**9)  # last step on which the watch held the payload off

    def update(self, now_ns: int, **inputs: Any) -> None:
        b, j, inner, twin = self.board, self.j, self.inner, self.twin
        k = now_ns // b.step_ns
        inner.update(now_ns, **inputs)
        if self.choose is not None or b.arm != "baseline":
            twin.update(now_ns, **inputs)
        if k >= b.tr.steps:
            return
        works = inner.mode in SCIENCE_MODES
        may = works or (b.arm != "baseline" and twin.mode in SCIENCE_MODES)
        may = may and not bool(b.tr.known[k, j])
        ready = works and not bool(b.held[k, j])
        own = inner if self.choose is None else twin
        alarm = (own._alarm or own.mode) in (PROTECTIVE, RECOVERY)
        risks = inputs["risks"]
        if self.wait is not None and k - int(self.last_valid[k]) >= self.wait:
            alarm, risks = True, {}
            if self.how == "all" or b.tr.wide[k, j] or not b.tr.guard[k, j] < b.edge({}):
                may, self.cold = False, k
        ready = ready and may and k - self.cold > b.warmup
        if self.choose is not None:
            c = self.choose
            c.step(k, may, alarm, b.edge(risks), lambda: b.news(j, k))
            ready = ready and c.since is not None and k - c.since >= b.warmup
            b.told[j][k] = (c.since, c.left, alarm)
            b.told[j].pop(k - 20, None)
            may = c.since is not None
        b.power[k, j], b.ready[k, j], b.alarm[k, j] = may, ready, alarm


def last_valid(s: tf.Storm, fault: tf.Fault | None) -> np.ndarray:
    """By step: the last one on which a new valid proton reading was at hand."""
    ser, name = s.sc.ser, s.sc.rp.forecast
    record = [(t - ser.start_ns - ser.latency_ns) // ser.step_ns for t in s.sc.t[: s.tr.steps]]
    got = np.array([ser.forecast(name, t) is not None for t in s.sc.t[: s.tr.steps]])
    if fault is not None:
        at = np.arange(s.tr.steps) * s.sc.step_s
        start = max(s.onset_s + (fault.start or 0), 0)
        got &= ~((at >= start) & (at < s.onset_s + (fault.end or 0)))
    fresh = got & np.diff(np.array([record[0] - 1, *record])).astype(bool)
    back = got & ~np.concatenate(([False], got[:-1]))  # the feed is there again
    steps = np.where(fresh | back, np.arange(s.tr.steps), -1)
    out: np.ndarray = np.maximum(np.maximum.accumulate(steps), 0)
    return out


def replay(s: tf.Storm, arm: str, fault: tf.Fault | None, wait_s: int | None, how: str
           ) -> tf.Board:  # fmt: skip
    valid, plain = last_valid(s, fault), tf.board
    wait = None if wait_s is None else wait_s // s.sc.step_s

    def board(storm: tf.Storm, name: str) -> tf.Board:
        b: tf.Board = plain(storm, name)

        def make(settings: Any) -> Shell:
            b.made.append(Shell(b, len(b.made), settings, valid, wait, how))
            return b.made[-1]  # type: ignore[return-value]

        b.make = make  # type: ignore[method-assign]
        return b

    with mock.patch.object(tf, "board", board):
        out: tf.Board = tf.replay(s, arm, fault)
    return out


def outage(start_h: float, hours: float) -> tf.Fault:
    a = round(start_h * HOUR)
    return tf.Fault("forecast_outage", tf.EVERY, a, a + round(hours * HOUR))


def load(storm: str) -> tf.Storm:
    with mock.patch.object(tf, "building", return_value=[storm]):
        out: tf.Storm = tf.load(storm)
    return out


def one(waits: tuple[int, ...], storm_h: tuple[float, ...], job: str) -> list[Row]:
    rows: list[Row] = []
    with rg.with_recent():
        s = load(job)
        onset_h = s.onset_s / HOUR
        faults: dict[tuple[str, float], tf.Fault | None] = {("none", 0.0): None}
        faults |= {("storm", h): outage(h, 24) for h in storm_h}
        faults |= {("calm", float(n)): outage(CALM_START_H - onset_h, n) for n in CALM_H
                   if CALM_START_H + n + 2 <= onset_h}  # fmt: skip
        for (kind, x), f in faults.items():
            for arm, how in KINDS:
                for w in (None, *waits):
                    if w is None and (kind == "calm" or how == "all"):
                        continue  # nothing changes; the same as with "zone"
                    c = tf.counted(s, f, replay(s, arm, f, w, how))
                    rows.append({"storm": job, "onset_h": round(onset_h, 2), "outage": kind,
                                 "at": x, "arm": arm, "how": "" if w is None else how,
                                 "wait_min": "" if w is None else w // 60,
                                 **c})  # fmt: skip
    return rows


def table(rows: list[Row]) -> dict[str, Any]:
    """Means over storms, by protection and wait, for each outage."""
    at = {(r["storm"], r["outage"], float(r["at"]), r["arm"], r["how"], str(r["wait_min"])): r
          for r in rows}  # fmt: skip
    out: dict[str, Any] = {}
    for kind, x, arm, how, w in dict.fromkeys(k[1:] for k in at):
        mine = [(r, at[s, "none", 0.0, arm, "", ""]) for (s, *k), r in at.items()
                if tuple(k) == (kind, x, arm, how, w)]  # fmt: skip
        more = [int(r["danger_powered_s"]) - int(q["danger_powered_s"]) for r, q in mine]
        lost = [(int(q["possible"]) - int(r["possible"])) / int(r["quiet"]) for r, q in mine]
        out[f"{kind}|{x:g}|{arm}|{how}|{w}"] = {
            "storms": len(mine), "added_danger_s": round(float(np.mean(more)), 1),
            "most_added_danger_s": max(more), "lost": round(float(np.mean(lost)), 5),
            "most_lost": round(max(lost), 5),
            "kept_of_own": round(1 - float(np.sum(lost)) / float(np.sum(
                [int(q["possible"]) / int(q["quiet"]) for _, q in mine])), 4),
        }  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--build", action="store_true", required=True)
    args = ap.parse_args()
    if any(on.is_test(s) or s in rs.storms() for s in BUILD):
        raise PermissionError("a test storm among the building storms")
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []
    work = partial(one, WAITS_S, STORM_H)
    for s, got, reused in run_jobs(work, list(BUILD), args.out / "build", args.workers, prov):
        rows += got
        print(s, "(kept)" if reused else "", flush=True)
    rows.sort(key=lambda r: (r["storm"], r["outage"], r["at"], r["arm"], r["how"],
                             str(r["wait_min"])))  # fmt: skip
    ps._write(args.out / "feed_watch_build.csv", rows)
    meta = {
        "experiment": "A missing radiation feed as an alarm (DL-264), building storms",
        "git_commit": git["commit"],
        "git_dirty": git["dirty"],
        "table": table(rows),
    }
    (args.out / "feed_watch_build_meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
