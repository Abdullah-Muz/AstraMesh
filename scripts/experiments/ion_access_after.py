# /// script
# dependencies = ["cdflib==1.3.17", "numpy", "scipy", "pydantic", "pyyaml"]
# ///
"""What the outcome of DL-242 looks like closer, all of it done AFTER the marks were known.

    R="uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy --with pydantic \
       --with pyyaml python scripts/experiments/ion_access_after.py"    (with PYTHONPATH=src)
    $R --fetch --sis <dir>                             # ACE / SIS hourly files, 17 MB
    $R --data <dir> --sis <dir> --out docs/results     # after ion_access.py --measure

Nothing here changes a mark. Parts: where the ions were (``profile``), open time without data
(``fill``), whether many protons look like ions (``pileup``: MAST beside the oxygen of another
instrument, SIS on ACE), the rule with latitude in the real field (``real_field``), the amount of
solar iron (``iron``), and the margin or guard that would keep it out (``keep_out``).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ion_access as ia

Array = np.ndarray
SIS_URL = "https://spdf.gsfc.nasa.gov/pub/data/ace/sis/level_2_cdaweb/sis_h2"
#: edges of SIS's channels [MeV per nucleon], from the labels in its files
SIS_FE = ((10.7, 15.8), (15.8, 21.5), (21.5, 26.3), (26.3, 36.3), (36.3, 52.2), (52.2, 70.2),
          (70.2, 117.5), (117.5, 167.7))  # fmt: skip
SIS_PINS = ia.ROOT / "configs/data/ions/sis_files.csv"
#: iron in cosmic rays, CRIS, May 2001 to September 2003 (Lave et al. 2013, table 5)
#: MeV per nucleon, 1e-9 / (cm2 s sr MeV per nucleon), error
CRIS_FE = ((150.4, 21.2, 0.7), (204.1, 23.9, 0.8), (265.0, 26.7, 1.0), (318.1, 27.6, 1.2),
           (366.9, 28.9, 1.4), (412.6, 28.6, 1.6), (455.9, 28.2, 1.7))  # fmt: skip
WALL_MM, ORDINARY_DAYS = 10.0, 8.0


KEYS = ("storm", "kind", "from_deg", "open")


# -- where the ions were, and what was not measured ------------------------------------------
def read_cells(path: Path) -> dict[tuple[str, str, float, int], dict[str, float]]:
    with path.open() as f:
        return {(r["storm"], r["kind"], float(r["from_deg"]), int(r["open"])):
                {k: float(v) for k, v in r.items() if k not in KEYS}
                for r in csv.DictReader(f)}  # fmt: skip


def excess(cells: Any, storm: str, name: str) -> dict[tuple[float, int], dict[str, float]]:
    """Per cell: seconds, samples, mean flux above the quiet level (nan if never measured)."""
    out = {}
    for (s, kind, c, o), v in cells.items():
        if s == storm and kind == "storm":
            q = cells.get((storm, "quiet", c, 0))
            level = q[f"{name}_sum"] / q[f"{name}_n"] if q and q[f"{name}_n"] else 0.0
            n = v[f"{name}_n"]
            out[c, o] = {"seconds": v["seconds"], "n": n, "counts": v[f"{name}_counts"],
                         "flux": v[f"{name}_sum"] / n - level if n else math.nan}  # fmt: skip
    return out


def profile(cells: Any) -> list[dict[str, Any]]:
    """All storms: share of the storm ions and of the time by latitude."""
    storms = sorted({k[0] for k in cells})
    rows = []
    for c in ia.CELLS[:-1]:
        row: dict[str, Any] = {"from_deg": c}
        for o, word in ((1, "open"), (0, "closed")):
            every = [cells[s, "storm", c, o] for s in storms if (s, "storm", c, o) in cells]
            row[f"hours_{word}"] = round(sum(v["seconds"] for v in every) / 3600, 2)
            row[f"hours_{word}_measured"] = round(sum(v["thick_n"] for v in every) * 6 / 3600, 2)
        for name in ("thin", "thick"):
            ex = [excess(cells, s, name) for s in storms]
            whole = sum(np.nansum([v["flux"] * v["seconds"] for v in e.values()]) for e in ex)
            for o, word in ((1, "open"), (0, "closed")):
                part = [e[c, o] for e in ex if (c, o) in e and e[c, o]["n"]]
                total = sum(v["flux"] * v["seconds"] for v in part)
                row[f"{name}_{word}_share"] = float(f"{total / whole:.4g}")
                row[f"{name}_{word}_counts"] = round(sum(v["counts"] for v in part))
        rows.append(row)
    return rows


def fill(cells: Any) -> dict[str, Any]:
    """Open shares if cells without data held what their neighbours did: *same*: mean of the next
    measured open cells on either side; *worst*: the next measured cell nearer to the pole, open or
    closed, where that is more."""
    out: dict[str, Any] = {}
    storms = sorted({k[0] for k in cells})
    for name in ("thin", "thick"):
        whole = opened = 0.0
        add = {"same": 0.0, "worst": 0.0}
        time_open = time_seen = time_blank = 0.0
        for s in storms:
            e = excess(cells, s, name)
            here = sum(v["flux"] * v["seconds"] for v in e.values() if v["n"])
            for (c, o), v in e.items():
                if not o:
                    continue
                time_open += v["seconds"]
                time_seen += v["n"] * ia.STEP_S
                if v["n"]:
                    opened += v["flux"] * v["seconds"] if here > 0 else 0.0
                    continue
                time_blank += v["seconds"]
                if here <= 0:
                    continue
                below = [x["flux"] for (k, p), x in sorted(e.items()) if p and x["n"] and k < c]
                above = [x["flux"] for (k, p), x in sorted(e.items()) if p and x["n"] and k > c]
                near = [*below[-1:], *above[:1]]
                same = float(np.mean(near)) if near else 0.0
                up = [x["flux"] for (k, p), x in sorted(e.items()) if x["n"] and k >= c and not p]
                add["same"] += same * v["seconds"]
                add["worst"] += max(same, up[0] if up else 0.0) * v["seconds"]
            whole += max(here, 0.0)
        out[name] = {"open_hours": time_open / 3600, "share_of_open_time_measured":
                     time_seen / time_open, "share_of_open_time_in_blank_cells": time_blank
                     / time_open, "open_share": opened / whole,
                     **{f"open_share_{k}": (opened + x) / (whole + x)
                        for k, x in add.items()}}  # fmt: skip
    return out


# -- other instruments ------------------------------------------------------------------------
def fetch_sis(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for day in sorted({p[2] for p in ia.plan()}):
        name = f"ac_h2_sis_{day:%Y%m%d}_v07.cdf"
        path = folder / name
        if not path.exists():
            ask = urllib.request.Request(f"{SIS_URL}/{day.year}/{name}",
                                         headers={"User-Agent": "table-download/1.0"})  # fmt: skip
            with urllib.request.urlopen(ask, timeout=120) as r:
                path.write_bytes(r.read())
            time.sleep(1)
        body = path.read_bytes()
        rows.append({"file": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    ia.write(SIS_PINS, rows)


def sis(folder: Path, day: dt.date) -> dict[str, Array]:
    """Hourly flux and counts, and ``depth``: all elements from C to Ni together in each of SIS's
    eight ranges, per MeV per nucleon of *oxygen*, which is how MAST's channels count."""
    import cdflib

    c = cdflib.CDF(folder / f"ac_h2_sis_{day:%Y%m%d}_v07.cdf")
    out = {}
    names = [v[5:] for v in c.cdf_info().zVariables if v.startswith("flux_") and v != "flux_He"]
    width = {}
    for el in names:
        x = np.asarray(c.varget(f"flux_{el}"), dtype=float)
        out[f"flux_{el}"] = np.where(x > -900, x, np.nan)
        label = [str(v).split()[-1].split("-") for v in c.varget(f"label_ebands_flux_{el}")]
        width[el] = np.array([float(b) - float(a) for a, b in label])
        if el == "O":
            out["o_mid"] = np.array([math.sqrt(float(a) * float(b)) for a, b in label])
    x = np.asarray(c.varget("cnt_Fe"), dtype=float)
    out["cnt_Fe"] = np.where(x > -900, x, np.nan)
    out["depth"] = np.sum([out[f"flux_{el}"] * width[el] / width["O"] for el in names], axis=0)
    return out


#: MAST's channels for Z >= 6: name, group, column in the group, middle of its energies for oxygen
MAST = (("o_21", "thin", 0, 21.0), ("o_27", "thin", 1, 26.6), ("o_40", "thin", 2, 40.0),
        ("o_93", "thick", 0, 92.8))  # fmt: skip


def hourly(data: Path, folder: Path) -> list[dict[str, Any]]:
    """Each hour of the storm days: MAST above 70 deg, protons there, and SIS at the same time."""
    rows = []
    for name, kind, day in ia.plan():
        if kind != "storm":
            continue
        d, o = ia.read(data, day), sis(folder, day)
        if d is None or len(o["depth"]) != 24:
            continue
        lam, hour = ia.dipole_lat(d), ((d["t"] % 86400) // 3600).astype(int)
        for h in range(24):
            m = (hour == h) & (lam > 70) & np.isfinite(d["thick_flux"][:, 0])
            if m.sum() < 30 or not np.isfinite(o["depth"][h]).all():
                continue
            rows.append({"storm": name, "day": str(day), "hour": h, "samples": int(m.sum()),
                         "protons_19_27": float(f"{np.nanmean(d['protons_flux'][m, 0]):.4g}"),
                         **{f"mast_{k}": float(f"{d[f'{g}_flux'][m, c].mean():.4g}")
                            for k, g, c, _ in MAST},
                         **{f"sis_{x:.0f}": float(f"{y:.4g}") for x, y in
                            zip(o["o_mid"], o["depth"][h], strict=True)}})  # fmt: skip
    return rows


def pileup(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """MAST over SIS, both averaged over the same hours first (many hours of SIS have no count at
    high energy, and dropping those would raise the ratio), in five steps of proton flux and by
    storm. SIS is read off at MAST's energy along a power law between its ranges, and carried on
    from its last two for the deepest channel. Real ions give about 1 at every proton flux."""
    keys = sorted((k for k in rows[0] if k.startswith("sis_")), key=lambda k: float(k[4:]))
    mids = np.log([float(k[4:]) for k in keys])
    p = np.array([r["protons_19_27"] for r in rows])
    level = np.digitize(p, STEPS)

    def ratio(m: Array) -> dict[str, float]:
        y = np.array([np.mean([rows[i][k] for i in np.flatnonzero(m)]) for k in keys])
        out = {}
        for name, _, _, mid in MAST:
            x = np.mean([rows[i][f"mast_{name}"] for i in np.flatnonzero(m)])
            k = min(int(np.searchsorted(mids, math.log(mid))), len(mids) - 1)
            a, b = np.log(np.maximum(y[[k - 1, k]], 1e-12))
            at = a + (b - a) * (math.log(mid) - mids[k - 1]) / (mids[k] - mids[k - 1])
            out[name] = float(f"{x / math.exp(at):.3g}")
        return out | {"hours": int(m.sum()), "protons": float(f"{p[m].mean():.3g}")}

    storm = np.array([r["storm"] for r in rows])
    return {"by_protons": [{"from": lo} | ratio(level == i) for i, lo in
                           enumerate((0.0, *STEPS)) if (level == i).any()],
            "by_storm": {str(s): ratio(storm == s) for s in np.unique(storm)}}  # fmt: skip


def growth(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """MAST alone, without SIS: the power of the proton flux with which two channels grow, in hours
    above 10 protons per (cm2 s sr MeV). Pairs of protons in one channel would give 2."""
    p = np.array([r["protons_19_27"] for r in rows])
    storm = np.array([r["storm"] for r in rows])

    def power(m: Array, name: str) -> float:
        y = np.array([r[f"mast_{name}"] for r in rows])[m]
        return float(np.polyfit(np.log(p[m]), np.log(np.maximum(y, 1e-6)), 1)[0])

    hot = p > 10
    each = {str(s): {n: round(power(hot & (storm == s), n), 2) for n in ("o_27", "o_93")}
            for s in np.unique(storm) if (hot & (storm == s)).sum() >= 15}  # fmt: skip
    return {"hours": int(hot.sum()), "o_27": power(hot, "o_27"), "o_93": power(hot, "o_93"),
            "storms": each}  # fmt: skip


def without_pileup(meta: Path, by_storm: dict[str, dict[str, float]]) -> dict[str, Any]:
    """The all-storms interval if only as many ions had come near the poles as SIS saw: each
    storm's total divided by MAST over SIS (never below 1), the ions in open time left as they
    are. For *thin* its deepest channel, which holds the most and is the worst, stands for all."""
    done = json.loads(meta.read_text())["result"]["channels"]
    out = {}
    for name, channel in (("thin", "o_40"), ("thick", "o_93")):
        c = done[name]
        real = sum(v["all"] / max(by_storm[k][channel], 1.0) for k, v in c["storms"].items()
                   if v["all"] > 0)  # fmt: skip
        scale = c["total"]["all"] / real
        three = sorted((v["all"] for v in c["storms"].values() if v["all"] > 0), reverse=True)[:4]
        out[name] = {"counted_over_real": scale, "share_of_four_largest_storms":
                     sum(three) / c["total"]["all"],
                     **{k: c["total"][k] * scale for k in ("open", "low", "high")}}  # fmt: skip
    return out


#: steps of the proton flux at 19 to 27 MeV [1 / (cm2 s sr MeV)]
STEPS = (0.1, 1.0, 10.0, 50.0)


# -- the rule in the real field --------------------------------------------------------------
def real_field(data: Path) -> dict[str, Any]:
    """The same tally with the latitude from L in the real field for the rule and the cells."""
    import polar_cutoff_check as polar

    tables: dict[str, list[Any]] = {}
    quiet: dict[dt.date, Any] = {}
    late = {s["name"]: s for s in ia.storms()}
    moment: dict[str, Any] = {}
    for name, kind, day in ia.plan():
        d = ia.read(data, day)
        if d is None:
            continue
        lam = np.degrees(np.arccos(np.sqrt(1 / np.maximum(d["l"], 1.0))))
        ok = ~ia.in_box(d)
        if kind == "quiet":
            quiet[day] = ia.tally(d, ok, np.zeros(len(lam), dtype=bool), lam)
            continue
        s = ia.series(late[name])
        hot = polar.lookup(np.asarray(s.truth_pfu), s, d["t"], 0.0) >= ia.STORM_PFU
        sym = polar.lookup(s.sym_h_nt, s, d["t"], 0.0)
        old = polar.lookup(s.sym_h_nt, s, d["t"], s.latency_ns / 1e9)
        tables.setdefault(name, []).append(
            ia.tally(d, ok & hot, ia.cleared(lam, polar.cutoffs(old), ia.STEP_S), lam))  # fmt: skip
        if day == dt.date(2003, 10, 29):  # the one place where protons and helium came in open time
            m = ok & hot & ia.cleared(ia.dipole_lat(d), polar.cutoffs(old), ia.STEP_S)
            m &= np.nan_to_num(d["protons_flux"][:, 0]) > 1.0
            i = np.flatnonzero(m)
            when = [str(dt.datetime.fromtimestamp(d["t"][k], dt.UTC)) for k in i[[0, -1]]]
            moment = {"samples": len(i), "from_utc": when[0], "to_utc": when[1],
                      "sym_h_nt": [float(sym[i].min()), float(sym[i].max())],
                      "sym_h_ten_minutes_old_nt": [float(old[i].min()), float(old[i].max())],
                      "dipole_deg": float(np.median(ia.dipole_lat(d)[i])),
                      "real_deg": float(np.median(lam[i]))} if len(i) else {}  # fmt: skip
    first = {n: dt.date.fromisoformat(late[n]["window_start_utc"]) for n in tables}
    both = {n: (ia.merge(t), ia.merge(ia.quiet_pool(first[n], quiet))) for n, t in tables.items()}
    res = ia.verdict(both, [ia.LESKE_DEG])["channels"]
    out: dict[str, Any] = {k: {**{j: res[k]["total"][j] for j in ("open", "low", "high")},
                               "all_storms": res[k]["all_storms"], "single_storms":
                               res[k]["single_storms"], "highest_upper_end": max(
                                   res[k]["storms"][s]["high"] for s in res[k]["judged"])}
                           for k in ia.CHANNELS}  # fmt: skip
    return out | {"october_29_2003": moment}


# -- how much iron ----------------------------------------------------------------------------
def cosmic_iron(e: Array, w: float) -> Array:
    """Iron in cosmic rays outside the magnetosphere [1 / (cm2 s sr MeV per nucleon)]: the model of
    Matthiae et al. (2013) with its parameter ``w`` for the activity of the Sun."""
    a, z, c, gamma, alpha = 55.8, 26, 9.32, 2.63, 3.01
    x = np.asarray(e) / 1000
    root = np.sqrt(x * (x + 2 * 0.939))
    r, beta = a / z * root, root / (x + 0.939)
    phi = c * beta**alpha / r**gamma * (r / (r + 0.37 + 0.0003 * w**1.45)) ** (0.02 * w + 4.7)
    return np.asarray(1e-7 * phi * a / z / beta)


def fit_w() -> tuple[float, float]:
    """The ``w`` that fits CRIS's spectrum of 2001 to 2003, and the largest miss."""
    e, y = np.array([r[0] for r in CRIS_FE]), np.array([r[1] * 1e-9 for r in CRIS_FE])
    grid = np.arange(0.0, 200.5, 0.5)
    miss = [float((np.log(cosmic_iron(e, w) / y) ** 2).sum()) for w in grid]
    w = float(grid[int(np.argmin(miss))])
    return w, float(np.abs(cosmic_iron(e, w) / y - 1).max())


def shares(margin: float = ia.MARGIN_DEG, guard: float = ia.GUARD_S) -> Any:
    """For the orbit of ``ion_access.derive`` in a quiet field: the highest open latitude, the open
    time, and the share of all time above a latitude, and above it and open."""
    lam = ia.track()
    k = int(guard // 10) + 1
    is_open = np.zeros(len(lam), dtype=bool)
    top = np.lib.stride_tricks.sliding_window_view(lam, 2 * k + 1).max(axis=1)
    is_open[k:-k] = top < ia.QUIET_EDGE_DEG - margin
    grid = np.arange(0.0, 90.01, 0.1)
    reached = np.array([(lam >= g).mean() for g in grid])
    leaks = np.array([(is_open & (lam >= g)).mean() for g in grid])
    return float(lam[is_open].max()), float(is_open.mean()), grid, reached, leaks


def iron(folder: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Solar iron with more than the energy to pass 10 mm, storm by storm, from SIS's spectrum
    carried on as a power law; per cm2 of a small sphere's cross-section in the orbit."""
    least = ia.through("Fe", WALL_MM)
    w, miss = fit_w()
    _, _, grid, reached, leaks = shares()
    seen = 2 * math.pi * (1 + math.sqrt(1 - (6371.2 / 6896.2) ** 2))  # sky not hidden by the Earth
    e = np.geomspace(least, 100 * least, 4000)
    de = np.gradient(e)
    bare = ia.quiet_edge_deg(ia.rigidity_gv("Fe", e, 26.0))
    ray = cosmic_iron(e, w) * de * seen * 86400 * ORDINARY_DAYS
    ordinary = float((ray * np.interp(bare, grid, reached)).sum())
    ordinary_open = float((ray * np.interp(bare, grid, leaks)).sum())
    mid = np.array([math.sqrt(a * b) for a, b in SIS_FE])
    rows = []
    for name in dict.fromkeys(p[0] for p in ia.plan()):
        days = [d for n, k, d in ia.plan() if (n, k) == (name, "storm")]
        parts = [sis(folder, d) for d in days]
        flux = np.concatenate([p["flux_Fe"] for p in parts])
        count = np.nansum(np.concatenate([p["cnt_Fe"] for p in parts]), axis=0)
        hours = np.isfinite(flux[:, 7]).sum()
        fluence = np.nanmean(flux, axis=0) * len(days) * 86400  # per cm2 sr MeV/n
        fluence -= cosmic_iron(mid, w) * len(days) * 86400
        row: dict[str, Any] = {"storm": name, "days": len(days), "sis_hours": int(hours),
                               "counts_52_70": int(count[5]), "counts_70_118": int(count[6]),
                               "counts_118_168": int(count[7])}  # fmt: skip
        if count[6] >= 10 and min(fluence[5:]) > 0:
            # through the ranges from 52 to 168 MeV per nucleon, each with the weight of its counts
            x, y = np.log(mid[5:]), np.log(fluence[5:])
            slope, start = np.polyfit(x, y, 1, w=np.sqrt(count[5:]))
            row |= {"fluence_70_118": float(f"{fluence[6]:.3g}"),
                    "fluence_118_168": float(f"{fluence[7]:.3g}"),
                    "slope": round(-float(slope), 2)}  # fmt: skip
            join = SIS_FE[-1][1]
            for word, more in (("", 0.0), ("_steeper", 2.0)):  # steeper than fitted above 168
                sun = np.exp(start + slope * np.log(e)) * (e / join) ** -more * de * seen
                row[f"outside{word}"] = float(f"{sun.sum():.3g}")
                for q in (13.7, 20.7):
                    at = ia.quiet_edge_deg(ia.rigidity_gv("Fe", e, q))
                    row[f"in_orbit{word}_q{q}"] = float(
                        f"{(sun * np.interp(at, grid, reached)).sum():.3g}"
                    )
                    row[f"open{word}_q{q}"] = float(
                        f"{(sun * np.interp(at, grid, leaks)).sum():.3g}"
                    )
        rows.append(row)
    keys = list(max(rows, key=len))
    rows = [{k: r.get(k, "") for k in keys} for r in rows]
    return rows, {"least_mev_per_nucleon": least, "w": w, "largest_miss_of_cris": miss,
                  "sky_sr": seen, "cosmic_iron_8_days": ordinary,
                  "cosmic_iron_8_days_in_open_time": ordinary_open}  # fmt: skip


# -- what would keep it out ------------------------------------------------------------------
def keep_out() -> list[dict[str, Any]]:
    least = ia.through("Fe", WALL_MM)
    e = np.geomspace(least, 100 * least, 2000)
    margins = [(m / 2, ia.GUARD_S) for m in range(10, 61)]
    guards = [(ia.MARGIN_DEG, float(g)) for g in range(120, 601, 10)]
    got = {x: shares(*x) for x in margins + guards}
    rows = [{"wanted": "as it is", "charge": "", "by": "", "margin_deg": 5.0, "guard_s": 120.0,
             "highest_open_deg": round(got[5.0, 120.0][0], 1),
             "open_time": round(got[5.0, 120.0][1], 4)}]  # fmt: skip
    for q in ia.charges("Fe"):
        edge = float(ia.quiet_edge_deg(ia.rigidity_gv("Fe", least, q)))
        at = ia.quiet_edge_deg(ia.rigidity_gv("Fe", e, q))

        def part(x: Any, gamma: float, at: Array = at) -> float:
            weight = e ** (1.0 - gamma)
            _, _, grid, reached, leaks = x
            return float((weight * np.interp(at, grid, leaks)).sum()
                         / (weight * np.interp(at, grid, reached)).sum())  # fmt: skip

        for wanted, fits in (
            ("none that just gets through", lambda x, edge=edge: x[0] <= edge),
            ("1 % of all, E^-5", lambda x, part=part: part(x, 5.0) <= 0.01),
            ("1 % of all, E^-3", lambda x, part=part: part(x, 3.0) <= 0.01),
        ):
            for by, choice in (("margin", margins), ("guard", guards)):
                x = next((x for x in choice if fits(got[x])), None)
                row = {"wanted": wanted, "charge": q, "by": by, "margin_deg": "", "guard_s": "",
                       "highest_open_deg": "", "open_time": ""}  # fmt: skip
                if x:
                    row |= {"margin_deg": x[0], "guard_s": x[1],
                            "highest_open_deg": round(got[x][0], 1),
                            "open_time": round(got[x][1], 4)}  # fmt: skip
                rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    for k in ("data", "sis", "out"):
        ap.add_argument(f"--{k}", type=Path)
    a = ap.parse_args()
    if a.fetch:
        fetch_sis(a.sis)
        return 0
    with SIS_PINS.open() as f:
        for r in csv.DictReader(f):
            if hashlib.sha256((a.sis / r["file"]).read_bytes()).hexdigest() != r["sha256"]:
                raise SystemExit(f"{r['file']} differs from its pin")
    cells = read_cells(a.out / "ion_access_cells.csv")
    ia.write(a.out / "ion_access_profile.csv", profile(cells))
    rows = hourly(a.data, a.sis)
    ia.write(a.out / "ion_access_hours.csv", rows)
    table, facts = iron(a.sis)
    ia.write(a.out / "ion_access_iron.csv", table)
    ia.write(a.out / "ion_access_keep_out.csv", keep_out())
    piled = pileup(rows)
    res = {"done": "after the marks were known", "unmeasured": fill(cells), "pileup": piled,
           "growth": growth(rows),
           "without_pileup": without_pileup(a.out / "ion_access_meta.json", piled["by_storm"]),
           "real_field": real_field(a.data), "iron": facts}  # fmt: skip
    ia.save_meta(a.out / "ion_access_after_meta.json", res)
    print(json.dumps(res, indent=1, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
