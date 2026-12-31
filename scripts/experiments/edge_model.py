"""Can a learned edge of the danger zone let per pass work more, as safely as today? (DL-255)

Today a payload may work where the dipole latitude stays 5 deg below a modelled edge that knows only
SYM-H, with 120 s either side. Of 90 simpler rules none cleared more time on the 102 old storms
without leaving more danger open (DL-228), and one that was allowed a little more failed on storms
it had not seen (DL-225).

*Model.* Gradient boosted trees give the chance that 10 pfu or more of protons are met at a sample,
from its latitude below the modelled edge (real field and dipole), its place, the magnetic local
time and the inputs of ``edge_samples.KNOWN``. The chance may only rise with latitude and with the
flux, and a flux below 10 pfu counts as 10. A payload may work where, at the highest latitude within
``guard`` s either side, the chance is below ``chance`` and the real-field latitude at least ``cap``
deg below the modelled edge. Without inputs it may not. The wider zone (DL-211) and the belt map are
closed for today's rule and for this one alike. ``Forest`` runs the model with numpy alone.

*Choice, on the 102 old storms only* (``--choose``): ten folds, whole storms at a time, storms
within 30 days of each other together. Every storm is judged by a model that has not seen it.

*Test, once* (``--test``): polar satellites on the 14 storms since July 2023, read as in DL-229 and
DL-253 (own MetOp samples, NOAA-15 left out, NOAA-18 left out in its last days). *Science*
(``--science old | recent``): the best that sharing can reach with a fifth of the limits and the
wider zone in alarms, as in ``recent_belt``. On old storms each is run with its fold's model.

Marks, fixed before a satellite file of the 14 storms was read with this model:

 A  Safe: at each of 10, 20, 50, 100 and 200 pfu at most 0.05 % of the measured danger lies where
    the learned rule works, and at most 1 % on any storm with 1 h of it.
 T  It clears at least 3 points more of the satellites' time in storms than today's rule.
 G  The 95 % interval over the 14 storms of the science kept, learned minus today's, lies above 0,
    instant and with 15 min.
 W  Worth having: the mean of that difference is at least 0.02 with an instant restart.

    uv run python scripts/experiments/edge_model.py --cache <dir> --out <dir> --choose --workers 4
    uv run python scripts/experiments/edge_model.py --out <dir> --science old --workers 4
    uv run python scripts/experiments/edge_model.py --out <dir> --test --workers 4
    uv run python scripts/experiments/edge_model.py --out <dir> --science recent --workers 4
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import belt_study as bs
import edge_samples as es
import low_limit_belt as st
import lower_limits as ll
import make_belt_map as mk
import past_storms_comparison as ps
import polar_cutoff_check as polar
import real_field_map as rf
import recent_gain as rg
import recent_storms as rs
import recent_zone as rz
import restart_times as rt
import shutdown_ceiling as ceiling
import wider_zone as wz
from resumable import provenance, run_jobs

from astramesh.dynamics.field_latitude import track_latitude
from astramesh.dynamics.geomagnetic import decimal_year
from astramesh.dynamics.radiation_belt import (
    BeltAtHeight,
    BeltMap,
    Field,
    geodetic,
    track_flux,
    trapped,
    weakest_at_foot,
    widened,
)
from astramesh.dynamics.radiation_belt import coordinates_in_box as coordinates

Array = np.ndarray
FEATURES = ("below_field", "below_dipole", "field", "log_flux_10", "seen", "south", "lon",
            "mlt_sin", "mlt_cos", *(k for k in es.KNOWN if k != "log_flux"))  # fmt: skip
RISING = ("below_field", "below_dipole", "field", "log_flux_10")
GUARDS_S = rf.GUARDS_S
FOLDS, APART_DAYS = 10, 30.0
NEAR = (-30.0, 8.0)  # training samples, degrees from the modelled edge
FLOOR_PFU, HOT_PFU = 10.0, 10.0
SETTINGS = {"max_iter": 250, "learning_rate": 0.06, "max_leaf_nodes": 24, "min_samples_leaf": 300,
            "l2_regularization": 5.0, "early_stopping": False, "random_state": 0}  # fmt: skip
MODEL = ps.ROOT / "configs" / "data" / "learned_edge.json"
MODEL_SHA256 = "df538739e4783eb9cad2fdf2bf86f96a09acb8da65176466e359a155fca4e4ea"
CAPS = (0.0, 2.0, 3.0, 4.0, 5.0)
CHANCES = (0.001, 0.002, 0.005, 0.01, 0.015, 0.02, 0.03)
LIMITS = rs.LIMITS
BELT_PFU = 10.0
MORE_TIME = 0.03


@dataclass(frozen=True)
class Learned:
    chance: float
    cap_deg: float
    guard_s: int


#: chosen on the old storms (DL-255): about half of the danger that today's rule leaves open
CHOSEN = Learned(0.01, 3.0, 60)


def top(t: Array, x: Array, guard_s: float) -> Array:
    """Highest value within the guard time either side; infinite where the track has a gap."""
    out = np.full(len(t), np.inf)
    k = int(guard_s // polar.SAMPLE_S) + 1
    if len(t) > 2 * k:
        whole = t[2 * k :] - t[: -2 * k] < (2 * k + 2) * polar.SAMPLE_S
        high = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1).max(axis=1)
        out[k:-k] = np.where(whole, high, np.inf)
    return out


def by_satellite(d: dict[str, Array]) -> Iterable[Array]:
    for s in dict.fromkeys(d["satellite"].tolist()):
        yield np.flatnonzero(d["satellite"] == s)


def highest(d: dict[str, Array], guard_s: float) -> dict[str, Array]:
    out = {k: np.empty(len(d["t"])) for k in rf.MAPS}
    for i in by_satellite(d):
        for k in rf.MAPS:
            out[k][i] = top(d["t"][i], d[k][i].astype(float), guard_s)
    return out


def table(d: dict[str, Array], lam: dict[str, Array], pick: Array) -> Array:
    """The model's inputs for the samples ``pick``, with these latitudes."""
    x = {k: v[pick] for k, v in d.items() if k not in ("satellite", "use", "electrons")}
    hour = 2 * np.pi * x["mlt"] / 24
    own = {
        "below_field": lam["field"][pick] - x["seen"],
        "below_dipole": lam["dipole"][pick] - x["seen"], "field": lam["field"][pick],
        "log_flux_10": np.maximum(x["log_flux"], np.log10(FLOOR_PFU)),
        "south": (x["lat"] < 0).astype(float), "mlt_sin": np.sin(hour), "mlt_cos": np.cos(hour),
    }  # fmt: skip
    return np.column_stack([own.get(k, x.get(k)) for k in FEATURES]).astype(np.float32)


def groups(names: list[str]) -> dict[str, int]:
    """Fold of each storm; storms close in time share one."""
    days = {s: dt.datetime.strptime(s, "%Y%m%d").toordinal() for s in names}
    out, cluster, last = {}, -1, -1e9
    for s in sorted(names, key=lambda s: days[s]):
        cluster += days[s] - last > APART_DAYS
        last = days[s]
        out[s] = cluster
    order = np.random.default_rng(255).permutation(cluster + 1) % FOLDS
    return {s: int(order[c]) for s, c in out.items()}


def load(folder: Path, storm: str) -> dict[str, Array]:
    with np.load(es.path_of(folder, storm)) as f:
        return {k: f[k] for k in f.files}


def training(d: dict[str, Array]) -> tuple[Array, Array]:
    """Samples near the edge while a storm's protons are there, without electron-like counts."""
    x = d["field"] - d["seen"]
    ok = (d["use"] & ~d["electrons"] & (x > NEAR[0]) & (x < NEAR[1]) & np.isfinite(d["sym"])
          & (d["goes"] >= FLOOR_PFU))  # fmt: skip
    pick = np.flatnonzero(ok)
    return table(d, d, pick), d["pfu"][pick] >= HOT_PFU


# -- the model --------------------------------------------------------------------------------
@dataclass(frozen=True)
class Forest:
    """Trees as flat arrays: the root of each, and for each node its question and where to go."""

    base: float
    root: Array
    feature: Array  # -1: a leaf
    threshold: Array
    left: Array
    right: Array
    value: Array

    @classmethod
    def of(cls, model: Any) -> Forest:
        """From a fitted ``HistGradientBoostingClassifier``."""
        nodes = [p[0].nodes for p in model._predictors]
        start = np.concatenate([[0], np.cumsum([len(n) for n in nodes])])
        n = np.concatenate(nodes)
        shift = np.repeat(start[:-1], [len(x) for x in nodes])
        leaf = n["is_leaf"].astype(bool)
        return cls(float(np.ravel(model._baseline_prediction)[0]), start[:-1].astype(np.int32),
                   np.where(leaf, -1, n["feature_idx"]).astype(np.int16), n["num_threshold"],
                   (n["left"] + shift).astype(np.int32), (n["right"] + shift).astype(np.int32),
                   n["value"])  # fmt: skip

    def save(self, path: Path) -> None:
        d = {k: np.asarray(v) for k, v in vars(self).items()}
        if path.suffix == ".json":
            plain = {"features": FEATURES, **{k: v.tolist() for k, v in d.items()}}
            path.write_text(json.dumps(plain, separators=(",", ":")) + "\n")
        else:
            np.savez_compressed(path, **d)

    @classmethod
    def load(cls, path: Path) -> Forest:
        if path.suffix == ".json":
            d = json.loads(path.read_text())
            if tuple(d.pop("features")) != FEATURES:
                raise ValueError(f"{path}: other inputs than {FEATURES}")
        else:
            with np.load(path) as f:
                d = {k: f[k] for k in f.files}
        return cls(float(d.pop("base")), **{k: np.asarray(v) for k, v in d.items()})

    def chance(self, x: Array) -> Array:
        total = np.full(len(x), self.base)
        row = np.arange(len(x))
        for r in self.root:
            at = np.full(len(x), r)
            while (go := self.feature[at] >= 0).any():
                i, k = row[go], at[go]
                low = x[i, self.feature[k]] <= self.threshold[k]
                at[go] = np.where(low, self.left[k], self.right[k])
            total += self.value[at]
        return np.asarray(1.0 / (1.0 + np.exp(-total)))


def fit(x: Array, y: Array) -> Any:
    from sklearn.ensemble import HistGradientBoostingClassifier

    rising = [int(f in RISING) for f in FEATURES]
    return HistGradientBoostingClassifier(monotonic_cst=rising, **SETTINGS).fit(x, y)


def frozen() -> Forest:
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA256:
        raise SystemExit(f"{MODEL} differs from its pin")
    return Forest.load(MODEL)


def chances(chance: Any, d: dict[str, Array], lam: dict[str, Array], pick: Array) -> Array:
    """At the samples ``pick`` with the highest latitudes ``lam``; 1 where nothing is known, near
    the pole and at gaps, 0 far from the edge."""
    below = lam["field"][pick] - d["seen"][pick]
    known = np.isfinite(d["sym"][pick]) & np.isfinite(d["log_flux"][pick]) & np.isfinite(below)
    out = np.where(known & (below < NEAR[1]), 0.0, 1.0)
    near = np.flatnonzero(known & (below > NEAR[0]) & (below < NEAR[1]))
    if len(near):
        out[near] = chance(table(d, lam, pick[near]))
    return out


# -- the zone and the counts ------------------------------------------------------------------
def zone(d: dict[str, Array]) -> Array:
    """Closed for every rule: the belt map at 10 pfu and the wider zone, 120 s either side."""
    field = Field.load(
        mk.IGRF, decimal_year(dt.datetime.fromtimestamp(float(d["t"].min()), dt.UTC))
    )
    belt, foot = BeltMap.load(mk.OUT), weakest_at_foot(field)
    out, grids = np.zeros(len(d["t"]), dtype=bool), {}
    for i in by_satellite(d):
        height = rz.HEIGHT_KM[str(d["satellite"][i[0]])]
        if height not in grids:
            grids[height] = BeltAtHeight.build(field, height)
        lat, lon = d["lat"][i].astype(float), d["lon"][i].astype(float)
        b, ell = coordinates(grids[height], lat, lon)
        out[i] = wz.closed((grids[height].flux(belt, lat, lon) >= BELT_PFU) | trapped(b, ell, foot))
    return out


def counted(d: dict[str, Array], pick: Array, works: dict[str, Array]) -> list[dict[str, Any]]:
    """Time in storms, cleared time, danger and its open part by rule and limit."""
    pfu, electrons = d["pfu"][pick], d["electrons"][pick]
    storm = np.nan_to_num(d["log_flux"][pick], nan=-9.0) >= np.log10(FLOOR_PFU)
    rows = []
    for (name, w), lim in product(works.items(), LIMITS):
        hot = pfu >= lim
        rows.append({"rule": name, "limit_pfu": lim, "time_s": wz.seconds(storm),
                     "cleared_s": wz.seconds(storm & w), "danger_s": wz.seconds(hot & ~electrons),
                     "open_s": wz.seconds(hot & ~electrons & w), "danger_all_s": wz.seconds(hot),
                     "open_all_s": wz.seconds(hot & w)})  # fmt: skip
    return rows


def judged(d: dict[str, Array], shut: Array, chance: Any, grid: bool) -> list[dict[str, Any]]:
    """Today's rule and the learned one (or, with ``grid``, all its settings) on one storm."""
    pick = np.flatnonzero(d["use"])
    free, seen = ~shut[pick], d["seen"][pick]
    high = {g: highest(d, g) for g in {*GUARDS_S, rf.TODAY[2]}}
    works = {"today": free & (high[rf.TODAY[2]]["dipole"][pick] < seen - rf.TODAY[1])}
    for g in GUARDS_S if grid else (CHOSEN.guard_s,):
        p = chances(chance, d, high[g], pick)
        x = high[g]["field"][pick] - seen
        for c, m in product(CHANCES, CAPS) if grid else ((CHOSEN.chance, CHOSEN.cap_deg),):
            works[f"{c:g}|{m:g}|{g}" if grid else "learned"] = free & (p < c) & (x < -m)
        if grid:
            works |= {f"field|{m / 2:g}|{g}": free & (x < -m / 2) for m in range(4, 19)}
    return counted(d, pick, works)


def share(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return rf.share(rows)


# -- the choice -------------------------------------------------------------------------------
def fold_job(job: tuple[int, str, str]) -> list[dict[str, Any]]:
    k, cache, out = job
    names = sorted(es.old_storms())
    fold = groups(names)
    xs, ys = zip(*(training(load(Path(cache), s)) for s in names if fold[s] != k), strict=True)
    model = Forest.of(fit(np.concatenate(xs), np.concatenate(ys)))
    model.save(Path(out) / f"fold{k}.npz")
    rows = []
    for s in (s for s in names if fold[s] == k):
        d, kept = load(Path(cache), s), Path(cache) / f"{s}_zone.npy"
        if not kept.exists():
            np.save(kept, zone(d))
        rows += [{"fold": k, "storm": s, **r} for r in judged(d, np.load(kept), model.chance, True)]
    return rows


def as_safe(own: list[dict[str, Any]], today: list[dict[str, Any]]) -> bool:
    return all(a["share"] <= b["share"] + 1e-12 and a["worst_share"] <= rs.STRICT[1]
               for a, b in zip(own, today, strict=True))  # fmt: skip


def table_of(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per rule: cleared time, and the danger left open at each limit."""
    at: dict[tuple[str, float], list[dict[str, Any]]] = {}
    for r in rows:
        at.setdefault((r["rule"], float(r["limit_pfu"])), []).append(r)
    rules = list(dict.fromkeys(r["rule"] for r in rows))
    found = {n: [share(at[n, q]) for q in LIMITS] for n in rules}
    return [{"rule": n, "cleared": s[0]["cleared"],
             **{f"open_{q:g}_s": x["open_s"] for q, x in zip(LIMITS, s, strict=True)},
             "worst_share": round(max(x["worst_share"] for x in s), 5),
             "as_safe_as_today": as_safe(s, found["today"])} for n, s in found.items()]  # fmt: skip


def elsewhere(rows: list[dict[str, Any]], usable: Any) -> dict[str, Any]:
    """The setting that clears most and is as safe as today's, chosen without each fold in turn."""
    got, picked = [], []
    for k in sorted({r["fold"] for r in rows}):
        t = [x for x in table_of([r for r in rows if r["fold"] != k])
             if x["as_safe_as_today"] and usable(x["rule"])]  # fmt: skip
        best = max(t, key=lambda x: x["cleared"], default={"rule": "today"})["rule"]
        picked.append(best)
        got += [{**r, "rule": "chosen"} for r in rows if r["fold"] == k and r["rule"] == best]
        got += [r for r in rows if r["fold"] == k and r["rule"] == "today"]
    return {"picked": picked, "result": table_of(got)}


# -- the test ---------------------------------------------------------------------------------
def test_job(job: tuple[str, bool]) -> list[dict[str, Any]]:
    storm, allowed = job
    if not allowed:
        raise PermissionError(f"{storm} is a test storm: only with --test")
    rows, model = [], frozen()
    for sat, names in rs.files(storm).items():
        d = es.samples(rs.storms()[storm], [rs.DATA / n for n in names], rs.read_own)
        rows += [{"storm": storm, "satellite": sat, **r}
                 for r in judged(d, zone(d), model.chance, False)]  # fmt: skip
    return rows


def merged(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: dict[tuple[str, str, float], dict[str, Any]] = {}
    for r in rows:
        key = (r["storm"], r["rule"], float(r["limit_pfu"]))
        own = out.setdefault(key, dict(zip(("storm", "rule", "limit_pfu"), key, strict=True)))
        for k, v in r.items():
            if k.endswith("_s"):
                own[k] = own.get(k, 0.0) + float(v)
    return list(out.values())


def read_test(rows: list[dict[str, Any]], used: list[str]) -> dict[str, Any]:
    def group(r: dict[str, Any]) -> str:
        if r["satellite"] not in used:
            return r["satellite"]
        return "n18_ending" if (r["storm"], r["satellite"]) == rz.ENDING else "main"

    sets = {g: merged([r for r in rows if group(r) == g]) for g in {group(r) for r in rows}}
    res = {g: {n: {f"{q:g}": share([r for r in v if (r["rule"], r["limit_pfu"]) == (n, q)])
                   for q in LIMITS} for n in ("today", "learned")}
           for g, v in sorted(sets.items())}  # fmt: skip
    own, old = res["main"]["learned"], res["main"]["today"]
    return {"marks": {
        "A": all(rs.within(s, rs.STRICT) for s in own.values()),
        "T": own["10"]["cleared"] - old["10"]["cleared"] >= MORE_TIME,
    }, "result": res}  # fmt: skip


# -- the science ------------------------------------------------------------------------------
def on_orbit(sc: Any, model: Forest, field: Field) -> Array:
    """Whether the learned rule lets each spacecraft work, at every step."""
    n = CHOSEN.guard_s // sc.step_s
    t = np.array(sc.t) / 1e9
    lat, lon, _ = geodetic(sc.geo.r_itrs / 1e3)
    tracks = {"dipole": sc.lam, "field": track_latitude(field, sc.geo.r_itrs)}
    inputs = es.known(sc.ser, t)
    out = np.zeros(sc.lam.shape, dtype=bool)
    for j in range(sc.lam.shape[1]):
        high = {k: np.array([v[max(0, i - n) : i + n + 1, j].max() for i in range(len(t))])
                for k, v in tracks.items()}  # fmt: skip
        d = {"lat": lat[:, j], "lon": lon[:, j], "seen": sc.seen, **inputs,
             "mlt": es.local_time(t, lat[:, j], lon[:, j])}  # fmt: skip
        p = chances(model.chance, d, high, np.arange(len(t)))
        out[:, j] = (p < CHOSEN.chance) & (high["field"] - sc.seen < -CHOSEN.cap_deg)
    return out


def science(storm: str, model: Forest) -> list[dict[str, Any]]:
    """As ``wider_zone.science`` with ``alarm``, and the learned rule beside today's."""
    sc = ceiling.scene(storm)
    field = Field.load(mk.IGRF, decimal_year(sc.cfg.time.epoch_utc))
    clear = on_orbit(sc, model, field)
    own = replace(sc, guard=np.where(clear, -999.0, 999.0))  # the rule sees guard < edge - margin
    on = {**wz.protections(sc, wz.WARMUPS),
          **{(m, "learned"): x for (m, a), x in wz.protections(own, wz.WARMUPS).items()
             if a == "per_pass"}}  # fmt: skip
    limits = np.array([sc.rp.tolerance_pfu(j) / ll.MAIN for j in range(sc.lam.shape[1])])
    lat, lon, height = geodetic(sc.geo.r_itrs / 1e3)
    grid = BeltAtHeight.build(field, float(height.mean()))
    wide = trapped(*coordinates(grid, lat, lon), weakest_at_foot(field))
    known = track_flux(BeltMap.load(mk.OUT), field, sc.geo.r_itrs) >= limits
    n = int(bs.GUARD_S) // sc.step_s
    shut = widened(known, n)
    shut_alarm = shut | (widened(known | wide, n) & ~on[0, "baseline"])
    tasks, slots = ceiling.fixed_slots(sc)
    prio = [x.priority for x in tasks]
    quiet = ceiling.best_utility(slots, np.ones(known.shape, dtype=bool), prio)
    danger = np.nan_to_num(sc.flux, nan=-1.0)[:, None] >= limits
    danger = danger & (track_latitude(field, sc.geo.r_itrs) >= sc.true[:, None])
    rows = []
    for (m, a), free in on.items():
        works = free & ~st.held(shut if a == "baseline" else shut_alarm, 60 * m // sc.step_s)
        rows.append({"storm": storm, "warmup_s": 60 * m, "arm": a, "quiet_best": quiet,
                     "best": ceiling.best_utility(slots, works, prio),
                     "works_h": round(float(works[:-1].sum()) * sc.step_s / 3600, 3),
                     "exposed_s": float((works & danger)[:-1].sum()) * sc.step_s})  # fmt: skip
    return rows


def science_job(job: tuple[str, str]) -> list[dict[str, Any]]:
    """(storm, file of the model that has not seen it; empty for the frozen one)"""
    storm, path = job
    with rg.with_recent():
        rows = science(storm, Forest.load(Path(path)) if path else frozen())
    return rows


def differences(rows: list[dict[str, Any]]) -> list[str]:
    """The baseline and today's rule against ``wider_zone.csv`` and ``recent_belt.csv``."""
    zone_of = {"baseline": "map", "per_pass": "alarm"}
    old = {(r["storm"], r["zone"], r["warmup_s"], r["arm"]): r
           for f in ("wider_zone", "recent_belt") for r in rt._table(f"{f}.csv")}  # fmt: skip
    bad = []
    for r in (r for r in rows if r["arm"] in zone_of):
        k = old.get((r["storm"], zone_of[r["arm"]], str(r["warmup_s"]), r["arm"]))
        if k is None or any(str(r[x]) != k[x] for x in ("best", "quiet_best")):
            bad.append(f"{r} but recorded {k}")
    return bad


def read_science(rows: list[dict[str, Any]]) -> dict[str, Any]:
    at = {(r["storm"], r["arm"], int(r["warmup_s"]) // 60): r for r in rows}
    names, res = sorted({r["storm"] for r in rows}), {}
    for m in wz.WARMUPS:
        kept = {a: [int(at[s, a, m]["best"]) / int(at[s, a, m]["quiet_best"]) for s in names]
                for a in ("baseline", "per_pass", "learned")}  # fmt: skip
        more = [y - x for x, y in zip(kept["per_pass"], kept["learned"], strict=True)]
        res[f"{m} min"] = {
            "kept": {a: round(float(np.mean(v)), 4) for a, v in kept.items()},
            "learned_minus_today": ps.interval(more), "storms_worse": sum(x < 0 for x in more),
            "exposed_s": {a: sum(float(at[s, a, m]["exposed_s"]) for s in names) for a in kept},
        }  # fmt: skip
    more = [res[f"{m} min"]["learned_minus_today"] for m in wz.WARMUPS]
    return {"marks": {"G": all(x["ci_lo"] > 0 for x in more),
                      "W": more[0]["mean"] >= rt.USEFUL}, "result": res}  # fmt: skip


# -- runs -------------------------------------------------------------------------------------
def write(out: Path, name: str, rows: list[dict[str, Any]], res: dict[str, Any]) -> None:
    git = ps.git_state(ps.ROOT)
    ps._write(out / f"{name}.csv", rows)
    meta = {"git_commit": git["commit"], "git_dirty": git["dirty"], "chosen": vars(CHOSEN),
            "model_sha256": MODEL_SHA256, **res}  # fmt: skip
    (out / f"{name}_meta.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


def choose(cache: Path, out: Path, workers: int, prov: dict[str, Any] | None) -> None:
    rows: list[dict[str, Any]] = []
    jobs = [(k, str(cache), str(out)) for k in range(FOLDS)]
    for job, r, _ in run_jobs(fold_job, jobs, out, workers, prov):
        rows += r
        print("fold", job[0], flush=True)
    rows.sort(key=lambda r: (r["storm"], r["rule"], r["limit_pfu"]))
    x, y = zip(*(training(load(cache, s)) for s in sorted(es.old_storms())), strict=True)
    model = Forest.of(fit(np.concatenate(x), np.concatenate(y)))
    model.save(out / MODEL.name)
    learned = [r for r in rows if not r["rule"].startswith("field")]
    margins = [r for r in rows if r["rule"].startswith("field") or r["rule"] == "today"]
    res = {
        "samples": int(sum(len(v) for v in y)), "hot": int(sum(v.sum() for v in y)),
        "model_file_sha256": hashlib.sha256((out / MODEL.name).read_bytes()).hexdigest(),
        "chosen_without_the_fold": {
            "learned": elsewhere(learned, lambda n: n != "today"),
            "learned, cap 3 or more":
                elsewhere(learned, lambda n: n != "today" and float(n.split("|")[1]) >= 3),
            "fixed margin, real field": elsewhere(margins, lambda n: n != "today"),
        },
    }  # fmt: skip
    write(out, "learned_edge_choice", table_of(rows), res)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, help="samples written by edge_samples.py")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--storms", nargs="*", help="only these, as a trial of --science old")
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--choose", action="store_true")
    what.add_argument("--test", action="store_true", help="the 14 recent storms, once")
    what.add_argument("--science", choices=("old", "recent"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    prov = provenance(ps.ROOT, Path(__file__))
    recent = args.test or args.science == "recent"
    if recent and (prov is None or not MODEL_SHA256):
        raise SystemExit("the recent storms are read from a clean commit with a frozen model only")
    rows: list[dict[str, Any]] = []
    if args.choose:
        choose(args.cache, args.out, args.workers, prov)
    elif args.test:
        todo = [(s, True) for s in rs.storms()]
        for test, r, _ in run_jobs(test_job, todo, args.out / "test", args.workers, prov):
            rows += r
            print(test[0], flush=True)
        rows.sort(key=lambda r: (r["storm"], r["satellite"], r["rule"], r["limit_pfu"]))
        write(args.out, "learned_edge_test", rows, read_test(rows, rs.check()["used"]))
    else:
        fold = groups(sorted(es.old_storms()))
        names = args.storms or sorted(rs.storms() if recent else rf.SCIENCE)
        # five large storms have no satellite file and so no fold: any model has not seen them
        jobs = [(s, "" if recent else str(args.out / f"fold{fold.get(s, 0)}.npz")) for s in names]
        for job, r, _ in run_jobs(science_job, jobs, args.out / "science", args.workers, prov):
            if bad := differences(r):
                raise SystemExit("\n".join(bad))
            rows += r
            print(job[0], flush=True)
        rows.sort(key=lambda r: (r["storm"], r["warmup_s"], r["arm"]))
        write(args.out, f"learned_edge_science_{args.science}", rows, read_science(rows))


if __name__ == "__main__":
    main()
