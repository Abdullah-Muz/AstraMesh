"""The learned edge, trained again after every new storm (DL-276).

    uv run python scripts/live/learn.py --rehearse <out> --cache <dir> --workers 4  # known storms
    uv run python scripts/live/learn.py --state <dir> --begin <out>  # the first state, once
    uv run python scripts/live/learn.py --state <dir> --log <dir>  # learn from storms that are over

Each storm is first judged by the model as it stands, which has not seen it, and only then added to
the training samples; the model is then fitted again on all of them. Inputs, settings and the rule
(chance below 1 %, 3 deg, 60 s) stay those of DL-255. Nothing in the simulator and nothing in the
live trial of DL-234 uses the result: the trial tests a fixed rule, and this is a record beside it.

``.github/workflows/learn.yml`` runs the last command every week and commits to the branch
``learned-model``, which holds:

* ``model.json``: the model as it stands, in the form of ``configs/data/learned_edge.json``;
* ``history.csv``: one line per storm, how the model did on it before it learned from it, beside the
  first model and today's rule; ``files.csv``: what was read, with hashes;
* ``samples/``: the training samples, packed without loss.

A storm is learned from once the live log shows it is over, the days of MetOp-01 and MetOp-03 are
complete in NOAA's archive, and NASA's OMNI holds SYM-H and AE for it, which takes some weeks. Until
then the run changes nothing.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
import edge_model as em
import edge_samples as es
import live_trial as lt
import past_storms_comparison as ps
import recent_storms as rs
import recent_zone as rz
import storm_watch as sw

from astramesh.datasets import omni

Array = np.ndarray
Rows = list[dict[str, Any]]
Samples = tuple[Array, Array]  # inputs, and whether 10 pfu or more was met
OMNI = "https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/"
LEAD_DAYS = 2  # the inputs look back over a day
SYM_SHARE, AE_SHARE = 0.95, 0.5  # records that OMNI must hold before a storm is used
GIVE_UP_DAYS = 60  # after this, days that the archive never completed are used as they are
LESS_TIME = 0.005
JUDGES = ("today", "first", "current")
RESULT = ("loss_first", "loss_current", "danger_h", *(f"open_{j}_s" for j in JUDGES),
          *(f"cleared_{j}" for j in JUDGES))  # fmt: skip
FIELDS = ("version", "storm", "peak_pfu", "learned_utc", "samples", "hot", *RESULT, "model_sha256")


# -- samples on disk --------------------------------------------------------------------------
def pack(path: Path, own: Samples) -> None:
    """The inputs as four planes of bytes each, which compress to a quarter without loss."""
    x, y = own
    planes = x.astype("<f4").T.copy().view(np.uint8).reshape(x.shape[1], len(x), 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, planes=planes.transpose(0, 2, 1), hot=np.packbits(y), n=len(y))


def unpack(path: Path) -> Samples:
    with np.load(path) as f:
        planes, n = f["planes"], int(f["n"])
        x = planes.transpose(0, 2, 1).copy().reshape(len(planes), 4 * n).view("<f4").T
        return np.ascontiguousarray(x), np.unpackbits(f["hot"], count=n).astype(bool)


def joined(parts: Iterable[Samples]) -> Samples:
    xs, ys = zip(*parts, strict=True)
    return np.concatenate(xs), np.concatenate(ys)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# -- judging and learning ---------------------------------------------------------------------
def loss(model: em.Forest, own: Samples) -> float:
    """Mean log loss: small if the model gave what was met a high chance."""
    p = np.clip(model.chance(own[0]), 1e-6, 1 - 1e-6)
    return float(-np.mean(np.where(own[1], np.log(p), np.log(1 - p))))


def counts(sats: list[dict[str, Array]], first: em.Forest, current: em.Forest) -> Rows:
    """Time cleared and danger left open on one storm, by judge and limit."""
    out: Rows = []
    for d in sats:
        shut = em.zone(d)
        for name, model in (("first", first), ("current", current)):
            for r in em.judged(d, shut, model.chance, False):
                if r["rule"] == "learned" or name == "first":
                    judge = name if r["rule"] == "learned" else "today"
                    out.append({"satellite": str(d["satellite"][0]), **r, "rule": judge})
    return out


def line(rows: Rows, own: Samples, first: em.Forest, current: em.Forest) -> dict[str, Any]:
    """What the history holds of a storm, at 10 pfu."""
    out: dict[str, Any] = {"loss_first": round(loss(first, own), 6),
                           "loss_current": round(loss(current, own), 6)}  # fmt: skip
    for j in JUDGES:
        at = [r for r in rows if r["rule"] == j and float(r["limit_pfu"]) == em.HOT_PFU]
        time_s = sum(r["time_s"] for r in at)
        out["danger_h"] = round(sum(r["danger_s"] for r in at) / 3600, 2)
        out[f"open_{j}_s"] = sum(r["open_s"] for r in at)
        out[f"cleared_{j}"] = round(sum(r["cleared_s"] for r in at) / max(time_s, 1.0), 4)
    return out


def learn(parts: Iterable[Samples]) -> em.Forest:
    return em.Forest.of(em.fit(*joined(parts)))


# -- the rehearsal: the 14 storms since July 2023, in order of time ---------------------------
def read_storm(job: tuple[str, str]) -> list[str]:
    """Samples of one storm, by satellite; those of the test of DL-255."""
    storm, out = job
    used, names = rs.check()["used"], []
    for sat, files in rs.files(storm).items():
        if sat in used and (storm, sat) != rz.ENDING:
            d = es.samples(rs.storms()[storm], [rs.DATA / n for n in files], rs.read_own)
            path = Path(out) / "storms" / f"{storm}_{sat}.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, **d)  # type: ignore[arg-type]
            names.append(path.name)
    return names


def of_storm(out: Path, storm: str) -> list[dict[str, Array]]:
    sats = []
    for p in sorted((out / "storms").glob(f"{storm}_*.npz")):
        with np.load(p) as f:
            sats.append({k: f[k] for k in f.files})
    return sats


def version(out: Path, k: int) -> em.Forest:
    return em.frozen() if k == 0 else em.Forest.load(out / f"version{k:02d}.json")


def fit_job(job: tuple[int, str]) -> int:
    """Version k: the 102 old storms and the first k of the new ones."""
    k, folder = job
    out = Path(folder)
    names = ["old", *list(rs.storms())[:k]]
    learn(unpack(out / "samples" / f"{n}.npz") for n in names).save(out / f"version{k:02d}.json")
    return k


def judge_job(job: tuple[int, str]) -> tuple[Rows, dict[str, Any]]:
    """Storm k by the version that has seen only the storms before it."""
    k, folder = job
    out, storm = Path(folder), list(rs.storms())[k]
    first, current = version(out, 0), version(out, k)
    rows = counts(of_storm(out, storm), first, current)
    own = unpack(out / "samples" / f"{storm}.npz")
    return ([{"storm": storm, **r} for r in rows],
            {"version": k, "storm": storm, "samples": len(own[1]), "hot": int(own[1].sum()),
             **line(rows, own, first, current)})  # fmt: skip


def read(rows: Rows, lines: Rows) -> dict[str, Any]:
    """The marks of DL-276."""
    whole = em.merged(rows)
    res = {j: {f"{q:g}": em.share([r for r in whole if (r["rule"], r["limit_pfu"]) == (j, q)])
               for q in em.LIMITS} for j in JUDGES}  # fmt: skip
    later = [r for r in lines if int(r["version"]) > 0]  # the first storm meets the first model
    less = [float(r["loss_current"]) - float(r["loss_first"]) for r in later]
    gain = ps.interval(less)
    return {
        "marks": {
            "A": all(rs.within(s, rs.STRICT) for s in res["current"].values()),
            "B": gain["ci_hi"] < 0,
            "T": res["current"]["10"]["cleared"] >= res["first"]["10"]["cleared"] - LESS_TIME,
        },
        "loss_current_minus_first": gain,
        "storms_better": f"{sum(x < 0 for x in less)} of {len(less)}",
        "result": res,
    }


def same_as_recorded(rows: Rows) -> list[str]:
    """Today's rule and the first model against the test of DL-256."""
    with (ps.ROOT / "docs/results/learned_edge_test.csv").open(newline="") as f:
        old = {(r["storm"], r["satellite"], r["rule"], float(r["limit_pfu"])): r
               for r in csv.DictReader(f)}  # fmt: skip
    bad = []
    for r in (r for r in rows if r["rule"] != "current"):
        name = "learned" if r["rule"] == "first" else "today"
        k = old[r["storm"], r["satellite"], name, float(r["limit_pfu"])]
        bad += [f"{r['storm']} {r['satellite']} {name} {r['limit_pfu']} {c}: {r[c]} not {k[c]}"
                for c in r if c.endswith("_s") and float(k[c]) != float(r[c])]  # fmt: skip
    return bad


def rehearse(out: Path, cache: Path, workers: int) -> None:
    from resumable import provenance, run_jobs

    names, prov = list(rs.storms()), provenance(ps.ROOT, Path(__file__))
    for job, got, _ in run_jobs(read_storm, [(s, str(out)) for s in names], out / "read", workers,
                                prov):  # fmt: skip
        own = joined(em.training(d) for d in of_storm(out, job[0]))
        pack(out / "samples" / f"{job[0]}.npz", own)
        print(job[0], got, len(own[1]), flush=True)
    if not (out / "samples/old.npz").exists():
        pack(out / "samples/old.npz",
             joined(em.training(em.load(cache, s)) for s in sorted(es.old_storms())))  # fmt: skip
    for job, _, _ in run_jobs(fit_job, [(k, str(out)) for k in range(1, len(names) + 1)],
                              out / "fit", max(1, workers // 2), prov):  # fmt: skip
        print("version", job[0], flush=True)
    rows, lines = [], []
    for _, (r, one), _ in run_jobs(judge_job, [(k, str(out)) for k in range(len(names))],
                                   out / "judge", workers, prov):  # fmt: skip
        rows += r
        lines.append(one)
    if bad := same_as_recorded(rows):
        raise SystemExit("\n".join(bad[:20]))
    rows.sort(key=lambda r: (r["storm"], r["satellite"], r["rule"], r["limit_pfu"]))
    lines.sort(key=lambda r: int(r["version"]))
    ps._write(out / "learning_storms.csv", lines)
    em.write(out, "learning_rehearsal", rows, read(rows, lines))


# -- the state on the branch ------------------------------------------------------------------
def history(state: Path) -> Rows:
    path = state / "history.csv"
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def save(path: Path, rows: Rows, fields: Iterable[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, list(fields), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def begin(state: Path, out: Path) -> None:
    """The state after the rehearsal: the newest version and the samples it was fitted on."""
    names = list(rs.storms())
    (state / "samples").mkdir(parents=True, exist_ok=True)
    for n in ("old", *names):
        (state / "samples" / f"{n}.npz").write_bytes((out / "samples" / f"{n}.npz").read_bytes())
    last = out / f"version{len(names):02d}.json"
    (state / "model.json").write_bytes(last.read_bytes())
    save(state / "history.csv", [], FIELDS)
    save(state / "files.csv", [], ("storm", "file", "sha256"))
    page(state)


def page(state: Path) -> None:
    """The branch's README."""
    rows = history(state)
    n = len(list((state / "samples").glob("*.npz"))) - 1 + len(es.old_storms()) - len(rows)
    out = [
        "# The model that learns from new storms",
        "",
        f"Trained on {n + len(rows)} storms so far, {len(rows)} of them learned from by itself. "
        "`model.json` is the model as it stands, and every earlier version is in the history of "
        "this branch.",
        "",
        "Each storm is first judged by the model as it was before, and then learned from. "
        "**Open**: seconds of measured proton danger at 10 pfu in which a payload would have "
        "worked. **Cleared**: share of the storm in which it may work. **Error**: log loss, lower "
        "is better. Nothing uses this model: the simulator and the live trial keep the fixed rule.",
        "",
        "In a rehearsal on 14 known storms this was safe, and **it did not make the model better**."
        " Whether it does on new storms is what this branch will show.",
        "",
        "| Storm | Danger measured | Open: fixed rule, first model, this model "
        "| Cleared: the same | Error: first, this model |",
        "|---|---|---|---|---|",
        *(f"| {r['storm']} | {r['danger_h']} h | " + ", ".join(
            f"{float(r[f'open_{j}_s']):.0f} s" for j in JUDGES) + " | " + ", ".join(
            f"{float(r[f'cleared_{j}']):.1%}" for j in JUDGES)
          + f" | {float(r['loss_first']):.4f}, {float(r['loss_current']):.4f} |" for r in rows),
        *([] if rows else ["| none yet | | | | |"]),
        "",
        "Design, limits and the rehearsal on 14 known storms: "
        "[`LEARNING_MODEL.md`](https://github.com/Abdullah-Muz/AstraMesh/blob/main/docs/results/"
        "LEARNING_MODEL.md).",
    ]  # fmt: skip
    (state / "README.md").write_text("\n".join(out) + "\n")


# -- a new storm ------------------------------------------------------------------------------
class NotYet(Exception):
    """The data of a storm is not complete."""


class Busy(Exception):
    """An archive does not answer. Never taken for a missing file."""


def get(url: str, path: Path) -> Path:
    try:
        with urllib.request.urlopen(url, timeout=180) as r:
            path.write_bytes(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NotYet(f"not in the archive: {url}") from e
        if e.code < 500:
            raise
        raise Busy(f"{e.code} from {url}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise Busy(f"no answer from {url}: {e}") from e
    return path


def indices(start_ns: int, n: int, files: list[Path]) -> dict[str, Array]:
    """Means over 5 min of OMNI's SYM-H and AE, as in the series of the other storms."""
    parts = [omni.read_file(p) for p in files]
    t = np.concatenate([p.t_ns for p in parts])
    k = (t - start_ns) // (300 * sw.S)
    out = {}
    for name in ("sym_h_nt", "ae_nt"):
        v = np.concatenate([p.values[name] for p in parts])
        ok = (k >= 0) & (k < n) & np.isfinite(v)
        many = np.bincount(k[ok], minlength=n)
        out[name] = np.where(many > 0, np.bincount(k[ok], weights=v[ok], minlength=n)
                             / np.maximum(many, 1), np.nan)  # fmt: skip
    return out


def ready(index: dict[str, Array]) -> None:
    for name, least in (("sym_h_nt", SYM_SHARE), ("ae_nt", AE_SHARE)):
        if (have := float(np.isfinite(index[name]).mean())) < least:
            raise NotYet(f"OMNI holds {name} for {have:.0%} of the storm")


def series(protons: Rows, index: dict[str, Array], start_ns: int, path: Path) -> dict[str, str]:
    """The record of a storm in the form that the samples are read with."""
    n = len(index["sym_h_nt"])
    facts = lt.series(protons, start_ns, n // 288, path)
    d = json.loads(path.read_text())
    for k, v in index.items():
        d[k] = [None if math.isnan(x) else float(f"{x:.4g}") for x in v]
    path.write_text(json.dumps(d))
    return facts | {"series_sha256": sha256(path)}


def gather(storm: dict[str, Any], log: Path, tmp: Path, now: dt.datetime
           ) -> tuple[list[dict[str, Array]], Rows]:  # fmt: skip
    """Samples of MetOp-01 and MetOp-03 for a storm, and the files they come from."""
    import polar_later_storms as later

    own = lt.days(storm)
    start = own[0] - dt.timedelta(days=LEAD_DAYS)
    start_ns = sw.unix_ns(f"{start}T00:00:00Z")
    months = sorted({f"{start + dt.timedelta(days=k):%Y%m}" for k in range(len(own) + LEAD_DAYS)})
    files = [get(f"{OMNI}omni_min{m}.asc", tmp / f"omni_min{m}.asc") for m in months]
    index = indices(start_ns, (len(own) + LEAD_DAYS) * 288, files)
    ready(index)
    late = (now.date() - own[-1]).days > GIVE_UP_DAYS
    polar: dict[str, list[Path]] = {}
    for sat in ("metop01", "metop03"):
        for day in own:
            name = f"poes_{sat[0]}{sat[-2:]}_{day:%Y%m%d}_raw.nc"
            try:
                path = get(f"{later.URL}{day:%Y}/{sat}/{name}", tmp / name)
                if lt.ends_early(path) and not late:
                    raise NotYet(f"ends early: {name}")
            except NotYet:
                if not late:
                    raise
                continue
            polar.setdefault(sat, []).append(path)
    if not polar:
        raise NotYet("no satellite file")
    facts = series(lt.read(log, "protons"), index, start_ns, tmp / "series.json")
    sats = [es.samples(facts, paths, rs.read_own) for paths in polar.values()]
    used = [*files, *(p for paths in polar.values() for p in paths)]
    return sats, [{"storm": storm["storm"], "file": p.name, "sha256": sha256(p)} for p in used]


def update(state: Path, log: Path, now: dt.datetime) -> int:
    """Learn from every storm that is over and complete. Returns how many."""
    done = {r["storm"] for r in history(state)}
    many = 0
    for storm in lt.storms(log):
        if storm["storm"] in done or not storm["closed"]:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            try:
                sats, files = gather(storm, log, Path(tmp), now)
            except (NotYet, Busy) as e:
                print(f"::warning::{storm['storm']}: wait, {e}")
                continue
        own = joined(em.training(d) for d in sats)
        first, current = em.frozen(), em.Forest.load(state / "model.json")
        found = line(counts(sats, first, current), own, first, current)
        pack(state / "samples" / f"{storm['storm']}.npz", own)
        learn(unpack(p) for p in sorted((state / "samples").glob("*.npz"))).save(
            state / "model.json")  # fmt: skip
        rows = history(state)
        rows.append({"version": len(rows) + 1, "storm": storm["storm"],
                     "peak_pfu": storm["peak_pfu"], "learned_utc": f"{now:%Y-%m-%dT%H:%MZ}",
                     "samples": len(own[1]), "hot": int(own[1].sum()), **found,
                     "model_sha256": sha256(state / "model.json")})  # fmt: skip
        save(state / "history.csv", rows, FIELDS)
        with (state / "files.csv").open(newline="") as f:
            old = list(csv.DictReader(f))
        save(state / "files.csv", old + files, ("storm", "file", "sha256"))
        page(state)
        print(json.dumps(rows[-1]))
        many += 1
    return many


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--rehearse", type=Path)
    ap.add_argument("--cache", type=Path, help="samples written by edge_samples.py")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--state", type=Path)
    ap.add_argument("--begin", type=Path, help="output of --rehearse")
    ap.add_argument("--log", type=Path, help="the log of the live trial")
    args = ap.parse_args()
    if args.rehearse:
        args.rehearse.mkdir(parents=True, exist_ok=True)
        rehearse(args.rehearse, args.cache, args.workers)
    elif args.state and args.begin:
        begin(args.state, args.begin)
    elif args.state and args.log:
        print(update(args.state, args.log, dt.datetime.now(dt.UTC)), "storms learned from")
    else:
        ap.error("--rehearse, or --state with --begin or --log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
