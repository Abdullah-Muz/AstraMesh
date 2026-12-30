"""From proton counts to radiation dose behind aluminium (DL-232)

``powered_dose`` (DL-227) counts protons above 16, 35 and 70 MeV. Dose weighs them: a proton that
barely gets through a shield leaves far more energy than a fast one. Here the counts of the POES
and MetOp detectors are turned into dose in silicon behind 2, 5, 10 and 20 mm of aluminium.

*Dose of one proton* (``kernel``): at the centre of a solid sphere, straight on and slowing down
steadily, with the ranges and stopping powers of NIST PSTAR. This is how NIST's SHIELDOSE-2 treats
protons (NISTIR 5477). Nuclear reactions, and so neutrons, are left out.

*Dose of counts* (``fit``): the counts are split into those of protons of about 16-35 MeV, 35-70 MeV
and more (differences of the channels), and each part gets a fixed weight for each thickness, none
below 0. So dose is a sum and can be applied to any counts recorded. The weights have the smallest
largest relative error over 46 made-up spectra (``family``), seen through NOAA's response curves of
these detectors (Cayton and Rodriguez, 2.5 MeV threshold). Protons come evenly from the part of the
sky that the Earth does not cover.

*Seen before the marks were set:* the kernel agrees with SHIELDOSE-2 (as built into SpacePy 0.8.0,
silicon, no nuclear reactions, centre of a sphere) within 7 % on every made-up spectrum and
thickness; the weights reproduce the made-up spectra within 8, 15, 27 and 37 % behind 2, 5, 10 and
20 mm.

*Marks, fixed before the runs,* both on spectra that had no part in the weights:

 R  Published storms: for the event spectra of Koldobskiy et al. (2021), in space and as an orbit
    collects them, the weights give the dose of the kernel within 10, 20, 30 and 40 % behind 2, 5,
    10 and 20 mm, for at least 90 % of the spectra at each thickness.
 G  Another instrument: over the polar caps in the 14 storms of 2023 - 2026 the dose from the counts
    is compared with the dose from the 13 energy bands that GOES-18 measured at the same minutes.
    At each thickness the median ratio over the storms lies between 1/1.5 and 1.5, and at least 80 %
    of the storms lie within a factor of 2. A storm counts if its dose from GOES is at least that
    of the cosmic background in the detectors.

If a mark fails at a thickness, no dose in rad is quoted for it.

*Then, without a mark* (``--dose``): the recorded counts of DL-227 as dose: of a storm, of an
ordinary day in the belt and of a year; and how much of it arrives with the power on, with each kind
of protection. *Known beforehand:* the shares of the counts, so per pass is bound to add little.

    uv run python scripts/experiments/shield_dose.py --fetch
    uv run python scripts/experiments/shield_dose.py --out <dir> --weights | --goes | --dose
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
from resumable import provenance, run_jobs

RAW = ps.ROOT / "data" / "raw"
DEPTHS_MM, AL_G_CM3 = (2.0, 5.0, 10.0, 20.0), 2.70
CHANNELS = ("p6", "p7", "p8")
RAD = 1.602176634e-8  # rad per MeV/g
PROTON_MEV = 938.27209
THRESHOLD_COLUMN = 6  # 2.5 MeV deposited, the detectors' nominal threshold
ALTITUDE_KM, EARTH_KM = 840.0, 6371.0
ENERGY = np.geomspace(10.0, 1000.0, 2401)  # MeV
QUOTED_MM = (10.0, 20.0)  # mark G failed behind 2 and 5 mm: no dose is given there
R_ERROR, R_SHARE = (0.1, 0.2, 0.3, 0.4), 0.9
CAP_DEG, LEFT_OUT = 72.0, "n15"  # as in DL-228, where this satellite failed its check
CONFIG = ps.ROOT / "configs" / "data" / "dose"
PINS, SPECTRA = CONFIG / "files.csv", CONFIG / "storm_spectra.csv"
BOUNDARY = "------------------------7d1a5f3c9e2b4860"  # of the form
PSTAR_URL = "https://physics.nist.gov/cgi-bin/Star/ap_table.pl"
RESPONSE_URL = ("https://data.ngdc.noaa.gov/instruments/solar-space-observing/particle-detectors/"
                "sem/poes/doc/sem2_docs/sem2_omni_response/")  # fmt: skip
Array = np.ndarray


def sky() -> float:
    """Solid angle that the Earth leaves open at the satellites' height [sr]."""
    return 2 * math.pi * (1 + math.sqrt(1 - (EARTH_KM / (EARTH_KM + ALTITUDE_KM)) ** 2))


def rigidity(e: Array) -> Array:
    """[GV]"""
    return np.asarray(np.sqrt(e * (e + 2 * PROTON_MEV)) / 1e3)


# -- one proton ---------------------------------------------------------------------------------
def pstar(material: str) -> tuple[Array, Array, Array]:
    """Energy [MeV], electronic stopping power [MeV cm2/g] and range [g/cm2]."""
    text = re.sub(r"<[^>]*>", " ", (RAW / "DS-19" / f"pstar_{material}.html").read_text())
    rows = [[float(x) for x in ln.split()] for ln in text.splitlines()
            if re.match(r"^\s*\d\.\d+E[+-]\d+(\s+\S+){6}\s*$", ln)]  # fmt: skip
    a = np.array(rows)
    return a[:, 0], a[:, 1], a[:, 4]


def loglog(x: Array, xp: Array, fp: Array) -> Array:
    return np.asarray(np.exp(np.interp(np.log(x), np.log(xp), np.log(fp))))


def kernel(e: Array, depth_mm: float) -> Array:
    """Dose [rad(Si)] behind the shield of one proton/cm2 of each energy, from all sides."""
    ea, _, ra = pstar("al")
    es, ss, _ = pstar("si")
    left = loglog(e, ea, ra) - depth_mm / 10 * AL_G_CM3
    through = left > ra[0]
    out = np.zeros(len(e))
    out[through] = RAD * loglog(loglog(left[through], ra, ea), es, ss)
    return out


# -- the detectors ------------------------------------------------------------------------------
def response(channel: str) -> Array:
    """Counts of a flux of 1 /(cm2 sr) from every open direction [cm2 sr], on ``ENERGY``."""
    total = np.zeros(len(ENERGY))
    below = (sky() - 2 * math.pi) / (2 * math.pi)  # open share of the lower half
    for side, share in (("above", 1.0), ("below", below)):
        a = np.loadtxt(RAW / "DS-18" / f"sem2_omni_{channel}_proton_{side}.txt")
        total += share * np.interp(ENERGY, a[:, 0], a[:, THRESHOLD_COLUMN], left=0.0)
    return total


def integral(y: Array) -> Array:
    return np.asarray(np.trapezoid(y * ENERGY, np.log(ENERGY), axis=-1))


def access(e: Array) -> Array:
    """Share of a polar orbit that protons of this energy reach (Stoermer, centred dipole)."""
    lat = np.degrees(np.arccos(np.minimum(rigidity(e) / 14.5, 1.0) ** 0.25))
    return np.asarray((90.0 - lat) / 90.0)


def family() -> tuple[Array, list[str]]:
    """Made-up spectra by energy: exponential in rigidity (storms), power laws and exponential in
    energy (belt), each as in space and as an orbit collects it."""
    r = rigidity(ENERGY)
    slope = (ENERGY + PROTON_MEV) / r  # dR/dE, up to a constant
    out = {f"rigidity {r0:g} MV": np.exp(-r * 1e3 / r0) * slope
           for r0 in (40, 55, 75, 100, 140, 190, 260, 400)}  # fmt: skip
    out |= {f"power {g:g}": ENERGY**-g for g in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0)}
    out |= {f"energy {e0:g} MeV": np.exp(-ENERGY / e0) for e0 in (15, 25, 40, 70, 120, 200)}
    names = [f"{n}{s}" for s in ("", ", orbit") for n in out]
    f = np.array(list(out.values()))
    return np.concatenate([f, f * access(ENERGY)]), names


def terms(spectra: Array) -> tuple[Array, Array]:
    """Counts by channel and dose by thickness of omnidirectional spectra [1/(cm2 MeV)]."""
    counts = np.array([integral(spectra * response(c)) for c in CHANNELS]).T / sky()
    dose = np.array([integral(spectra * kernel(ENERGY, z)) for z in DEPTHS_MM]).T
    return counts, dose


def bands(counts: Array) -> Array:
    """Counts of the three energy ranges from those of the three channels (last axis)."""
    c = np.asarray(counts, dtype=float)
    return np.stack([c[..., 0] - c[..., 1], c[..., 1] - c[..., 2], c[..., 2]], axis=-1)


def fit(parts: Array, dose: Array) -> tuple[Array, float]:
    """Weights >= 0 with the smallest largest relative error: (weights, that error)."""
    from scipy.optimize import linprog

    a = parts / dose[:, None]
    scale = a.max(axis=0)
    b, one = a / scale, np.ones((len(a), 1))
    res = linprog([0.0] * 3 + [1.0], np.block([[b, -one], [-b, -one]]),
                  np.concatenate([np.ones(len(a)), -np.ones(len(a))]),
                  bounds=[(0, None)] * 4)  # fmt: skip
    if not res.success:
        raise RuntimeError(res.message)
    return np.asarray(res.x[:3] / scale), float(res.x[3])


def weights() -> dict[str, dict[str, Any]]:
    """rad(Si) per count of each energy range, by thickness."""
    spectra, names = family()
    counts, dose = terms(spectra)
    out: dict[str, dict[str, Any]] = {}
    for k, z in enumerate(DEPTHS_MM):
        w, err = fit(bands(counts), dose[:, k])
        ratio = bands(counts) @ w / dose[:, k]
        out[f"{z:g}"] = {"weights": w.tolist(), "largest_error": round(err, 4),
                         "worst": names[int(np.argmax(np.abs(ratio - 1)))]}  # fmt: skip
    return out


def matrix(w: dict[str, dict[str, Any]]) -> Array:
    """The weights as (3 ranges, thicknesses): ``bands(counts) @ matrix`` is dose."""
    return np.array([w[f"{z:g}"]["weights"] for z in DEPTHS_MM]).T


# -- R: published storms ------------------------------------------------------------------------
def event_fluence(e: Array, p: dict[str, str]) -> Array:
    """Integral fluence above e [1/cm2]: the modified Band function of Koldobskiy et al."""
    g1, r1, j2, g2, r2, rb = (float(p[k]) for k in ("g1", "r1", "j2", "g2", "r2", "rb"))
    r, g0 = rigidity(e), g2 - g1
    low = j2 * rb**-g0 * math.exp(g0) * r**-g1 * np.exp(-r / r1)
    return np.asarray(np.where(r < rb, low, j2 * r**-g2 * np.exp(-r / r2)))


def published() -> list[dict[str, Any]]:
    w, out = matrix(weights()), []
    for p in table(SPECTRA):
        f = np.maximum(-np.gradient(event_fluence(ENERGY, p), ENERGY), 0.0)
        for where, s in (("space", f), ("orbit", f * access(ENERGY))):
            counts, dose = terms(s[None])
            ratio = (bands(counts) @ w / dose)[0]
            out.append({"event": p["event"], "date": p["date"], "where": where,
                        **{f"ratio_{z:g}mm": round(float(x), 4)
                           for z, x in zip(DEPTHS_MM, ratio, strict=True)}})  # fmt: skip
    return out


def mark_r(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for z, most in zip(DEPTHS_MM, R_ERROR, strict=True):
        err = np.abs(np.array([float(r[f"ratio_{z:g}mm"]) for r in rows]) - 1)
        share = float((err <= most).mean())
        out[f"{z:g}"] = {
            "allowed_error": most,
            "share_within": round(share, 4),
            "median_error": round(float(np.median(err)), 4),
            "largest_error": round(float(err.max()), 4),
            "met": share >= R_SHARE,
        }
    return out


# -- G: another instrument ----------------------------------------------------------------------
def goes_day(day: dt.date) -> Any:
    """GOES-18 record of a day from the pinned files."""
    from astramesh.datasets import goes
    from astramesh.datasets.sources import require_pinned

    for name in ("DS-07", "DS-08", "DS-11"):
        for f in goes.pinned_files(name):
            if f"_d{day:%Y%m%d}_" in f.name:
                return goes._read_raw(require_pinned(f, RAW))
    return None


def band_dose(lo: Array, hi: Array, j: Array) -> Array:
    """Dose rate [rad/s] by thickness of band fluxes j [1/(cm2 sr s MeV)] over [lo, hi] MeV: a
    straight line between the bands' middles on a log scale, carried on at both ends."""
    mid, ok = np.sqrt(lo * hi), j > 0
    if ok.sum() < 2:
        return np.zeros(len(DEPTHS_MM))
    x, y = np.log(mid[ok]), np.log(j[ok])
    o = np.argsort(x)
    x, y, le = x[o], y[o], np.log(ENERGY)
    ly = np.interp(le, x, y)
    ly = np.where(le > x[-1], y[-1] + (le - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2]), ly)
    ly = np.where(le < x[0], y[0] + (le - x[0]) * (y[1] - y[0]) / (x[1] - x[0]), ly)
    f = sky() * np.exp(ly)
    return np.array([float(integral(f * kernel(ENERGY, z))) for z in DEPTHS_MM])


def one(storm: str) -> list[dict[str, Any]]:
    """Over the caps: the mean dose rate from the counts and from GOES at the same minutes."""
    import polar_cutoff_check as polar
    import powered_dose as pd
    import recent_storms as rec

    from astramesh.forecast.replay import StormSeries

    facts, w = rec.storms()[storm], matrix(weights())
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    t0 = ser.start_ns / 1e9
    first = dt.datetime.fromtimestamp(t0, dt.UTC).date()
    days = [g for k in range(9) if (g := goes_day(first + dt.timedelta(days=k))) is not None]
    at = np.concatenate([g.t_ns for g in days]) / 1e9
    flux = np.concatenate([g.diff for g in days]) * 1e3  # per MeV
    rows = []
    for sat, names in rec.files(storm).items():
        if sat == LEFT_OUT:
            continue
        parts = [rec.read_own(rec.DATA / n) for n in names]
        d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        d = {k: v[np.abs(d["lat"]) <= 90] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        now = np.array([np.nan if (x := ser.truth(int(t * 1e9))) is None else x for t in d["t"]])
        good = polar.usable(d)
        _, electrons = polar.flux(d, lam)
        i = np.clip(np.searchsorted(at, d["t"], "right") - 1, 0, len(at) - 1)
        full = np.isfinite(flux).all(axis=2).any(axis=1)  # a sensor with every band
        cap = good & (lam >= CAP_DEG) & (d["t"] - at[i] < 300) & (d["t"] >= at[i]) & full[i]
        if cap.sum() < 100:
            continue
        net, level = [], []
        for c in CHANNELS:
            fine = good & ~(electrons if c == "p6" else np.zeros(len(lam), dtype=bool))
            b, _ = pd.background(d[c], lam, fine & (now < pd.QUIET_PFU))
            net.append([float(np.where(fine, d[c] - b, 0.0)[cap].mean()),
                        float((d[c] - b)[cap].mean())])  # fmt: skip
            level.append(float(b[cap].mean()))
        a = np.array(net)
        own, every = bands(a[:, 0]) @ w, bands(a[:, 1]) @ w
        cosmic = bands(np.array(level)) @ w
        n = np.bincount(i[cap], minlength=len(at)).astype(float)
        both = []
        for u in range(2):
            use = n * np.isfinite(flux[:, u]).all(axis=1)
            if use.sum() == 0:
                continue
            mean = (use[:, None] * np.nan_to_num(flux[:, u])).sum(axis=0) / use.sum()
            both.append(band_dose(days[0].e_lo[u] / 1e3, days[0].e_hi[u] / 1e3, mean))
        geo = max(both, key=lambda x: float(x[1]))
        for k, z in enumerate(DEPTHS_MM):
            rows.append({"storm": storm, "satellite": sat, "depth_mm": z, "samples": int(cap.sum()),
                         "polar_rad_per_s": f"{own[k]:.5g}", "all_counts_rad_per_s":
                         f"{every[k]:.5g}", "goes_rad_per_s": f"{geo[k]:.5g}",
                         "cosmic_rad_per_s": f"{cosmic[k]:.5g}"})  # fmt: skip
    return rows


def mark_g(rows: list[dict[str, Any]], what: str = "polar_rad_per_s") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for z in DEPTHS_MM:
        ratio = {}
        for s in sorted({r["storm"] for r in rows}):
            mine = [r for r in rows if r["storm"] == s and float(r["depth_mm"]) == z]
            if not mine:
                continue
            n = [int(r["samples"]) for r in mine]
            p, g, c = (float(np.average([float(r[k]) for r in mine], weights=n))
                       for k in (what, "goes_rad_per_s", "cosmic_rad_per_s"))  # fmt: skip
            if g >= c:
                ratio[s] = round(p / g, 3)
        x = np.array(list(ratio.values()))
        mid = float(np.median(x)) if len(x) else math.nan
        near = float(((x >= 0.5) & (x <= 2)).mean()) if len(x) else 0.0
        out[f"{z:g}"] = {"ratio": ratio, "median": round(mid, 3), "within_factor_2": round(near, 3),
                         "met": bool(1 / 1.5 <= mid <= 1.5 and near >= 0.8)}  # fmt: skip
    return out


# -- the recorded counts as dose ----------------------------------------------------------------
KINDS = ("storm_counts", "conventional", "added", "belt_conventional", "belt_added_none",
         "belt_added_alarm")  # fmt: skip


def doses() -> list[dict[str, Any]]:
    """rad(Si) of every satellite and storm of DL-227, by limit and thickness."""
    w, out = matrix(weights()), []
    for kind in ("choose", "large", "small"):
        by: dict[tuple[str, str, str], dict[str, dict[str, str]]] = {}
        for r in table(ps.ROOT / "docs" / "results" / f"powered_dose_{kind}.csv"):
            by.setdefault((r["storm"], r["satellite"], r["limit_pfu"]), {})[r["channel"]] = r
        for (storm, sat, lim), c in by.items():

            def dose(what: str, c: dict[str, dict[str, str]] = c) -> Array:
                return bands(np.array([float(c[x][what]) for x in CHANNELS])) @ w

            v = {k: dose(k) for k in KINDS}
            # each range replaced by the whole channel above it, blocks above the background only
            v["added_generous"] = np.array([float(c[x]["added_upper"]) for x in CHANNELS]) @ w
            quiet = float(c["p8"]["quiet_days"])
            v["belt_day"] = dose("belt_quiet_counts") / quiet if quiet > 0 else np.full(4, np.nan)
            for k, z in enumerate(DEPTHS_MM):
                if z not in QUOTED_MM:
                    continue
                out.append({"set": kind, "storm": storm, "satellite": sat, "limit_pfu": lim,
                            "depth_mm": z, "quiet_days": quiet,
                            **{n: f"{x[k]:.6g}" for n, x in v.items()}})  # fmt: skip
    return out


def read_doses(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for z in QUOTED_MM:
        at = [r for r in rows if float(r["depth_mm"]) == z]
        one_limit = [r for r in at if float(r["limit_pfu"]) == 10.0]
        known = [r for r in one_limit if float(r["quiet_days"]) > 0]
        q = [float(r["quiet_days"]) for r in known]
        day = float(np.average([float(r["belt_day"]) for r in known], weights=q))
        storms: dict[str, list[float]] = {}
        for r in one_limit:
            storms.setdefault(f"{r['set']} {r['storm']}", []).append(float(r["storm_counts"]))
        each = {k: float(np.mean(v)) for k, v in storms.items()}
        large = {k: v for k, v in each.items() if not k.startswith("small")}
        years: dict[str, float] = {}
        for k, v in each.items():
            y = k.split()[1][:4]
            years[y] = years.get(y, 0.0) + v
        top, year = max(large, key=lambda k: large[k]), max(years, key=lambda k: years[k])
        res: dict[str, Any] = {
            "belt_day_rad": day, "large_storm_mean_rad": float(np.mean(list(large.values()))),
            "large_storm_median_rad": float(np.median(list(large.values()))),
            "largest_storm": top.split()[1], "largest_storm_rad": large[top],
            "small_storm_mean_rad": float(np.mean([v for k, v in each.items() if k not in large])),
            "worst_year": year, "worst_year_storms_rad": years[year], "belt_year_rad": 365 * day,
        }  # fmt: skip
        shares: dict[str, Any] = {}
        for kind in ("large", "small"):
            for lim in sorted({float(r["limit_pfu"]) for r in at}):
                mine = [r for r in at if r["set"] == kind and float(r["limit_pfu"]) == lim]
                total = {k: sum(float(r[k]) for r in mine) for k in (*KINDS, "added_generous")}
                shares[f"{kind} {lim:g}"] = {
                    **{k: round(total[k] / total["storm_counts"], 6)
                       for k in ("conventional", "added", "added_generous")},
                    **{f"{k}_rad_per_storm": total[k] / len(mine)
                       for k in ("belt_conventional", "belt_added_none", "belt_added_alarm")},
                }  # fmt: skip
        res = {k: float(f"{v:.4g}") if isinstance(v, float) else v for k, v in res.items()}
        out[f"{z:g}"] = {**res, "shares": shares}
    return out


def events(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Added after the result, no mark: the published spectra as a polar orbit collects them, next
    to the large storms in whose 8 days they began. They cover about one day of an event."""
    open_sky = access(ENERGY) * sky() / (4 * math.pi)
    began = {p["event"]: (dt.datetime.strptime(p["date"], "%d-%b-%Y"), p) for p in table(SPECTRA)}
    out = []
    for s in sorted({r["storm"] for r in rows if r["set"] != "small"}):
        first = dt.datetime.strptime(s, "%Y%m%d")
        mine = {e: p for e, (day, p) in began.items() if 0 <= (day - first).days < 8}
        if not mine:
            continue
        f = sum(np.maximum(-np.gradient(event_fluence(ENERGY, p), ENERGY), 0.0)
                for p in mine.values()) * open_sky  # fmt: skip
        for z in QUOTED_MM:
            own = float(np.mean([float(r["storm_counts"]) for r in rows if r["storm"] == s
                                 and float(r["limit_pfu"]) == 10.0 and r["set"] != "small"
                                 and float(r["depth_mm"]) == z]))  # fmt: skip
            known = float(integral(f * kernel(ENERGY, z)))
            out.append({"storm": s, "events": " ".join(mine), "depth_mm": z,
                        "published_rad": f"{known:.4g}", "counts_rad": f"{own:.4g}",
                        "ratio": f"{own / known:.3f}"})  # fmt: skip
    return out


# -- files --------------------------------------------------------------------------------------
def table(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(ln for ln in f if not ln.startswith("#")))


def content(path: Path) -> bytes:
    """What the pin covers: the file, or of a PSTAR page its numbers alone."""
    if path.suffix == ".html":
        return np.array(pstar(path.stem.removeprefix("pstar_"))).tobytes()
    return path.read_bytes()


def fetch() -> None:
    for name in ("al", "si"):
        body = (
            "".join(
                f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                for k, v in (
                    ("prog", "PSTAR"),
                    ("matno", {"al": "013", "si": "014"}[name]),
                    ("GraphType", "None"),
                    ("ShowDefault", "on"),
                )
            )
            + f"--{BOUNDARY}--\r\n"
        )
        ask = urllib.request.Request(
            PSTAR_URL, body.encode(), {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
        )
        save(RAW / "DS-19" / f"pstar_{name}.html", ask)
    for c in CHANNELS:
        for side in ("above", "below"):
            n = f"sem2_omni_{c}_proton_{side}.txt"
            save(RAW / "DS-18" / n, urllib.request.Request(RESPONSE_URL + n))
    check_pins()


def save(path: Path, ask: urllib.request.Request) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        ask.add_header("User-Agent", "table-download/1.0")  # NIST refuses the default
        with urllib.request.urlopen(ask, timeout=120) as r:
            path.write_bytes(r.read())


def check_pins() -> None:
    for p in table(PINS):
        if hashlib.sha256(content(RAW / p["file"])).hexdigest() != p["sha256"]:
            raise SystemExit(f"{p['file']} differs from its pin")


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--storms", nargs="*")
    for k in ("fetch", "weights", "goes", "dose"):
        ap.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        fetch()
        return 0
    check_pins()
    args.out.mkdir(parents=True, exist_ok=True)
    git = ps.git_state(ps.ROOT)
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}

    def record(name: str, rows: list[dict[str, Any]], result: dict[str, Any]) -> None:
        ps._write(args.out / f"{name}.csv", rows)
        (args.out / f"{name}_meta.json").write_text(
            json.dumps({**head, "result": result}, indent=2) + "\n")  # fmt: skip
        print(name, "written", flush=True)

    if args.weights:
        rows = published()
        record("shield_dose_published", rows, {"weights": weights(), "R": mark_r(rows)})
    if args.goes:
        from recent_storms import storms

        rows = []
        for s, got, _ in run_jobs(one, args.storms or list(storms()), args.out, args.workers,
                                  provenance(ps.ROOT, Path(__file__))):  # fmt: skip
            rows += got
            print(s, len(got), flush=True)
        rows.sort(key=lambda r: (r["storm"], r["satellite"], r["depth_mm"]))
        record("shield_dose_goes", rows, {"G": mark_g(rows), "with_all_counts":
                                          mark_g(rows, "all_counts_rad_per_s")})  # fmt: skip
    if args.dose:
        rows = doses()
        record("shield_dose_storms", rows, read_doses(rows))
        ps._write(args.out / "shield_dose_events.csv", events(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
