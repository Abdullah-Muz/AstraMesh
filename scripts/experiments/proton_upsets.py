"""How many upsets would storm protons cause in a payload, with each kind of protection? (DL-236)

DL-233 found that total dose is a weak reason to switch a payload off behind 10 mm of aluminium or
more. The other harm that protons do is at once: one of them flips a bit or crashes a computer, and
only while the part is powered. This turns the counts of DL-227 into upsets of eight real parts
whose cross-section for protons is published, behind 10 and 20 mm of aluminium.

*One proton* (``kernel``): it slows down in the shield as in ``shield_dose`` and meets the part with
the energy it has left; the part's cross-section at that energy, between the published points on a
log scale, is the chance of an upset per proton/cm2. Three of the parts are small enough to be upset
by the track of a slow proton itself, mostly between 0.6 and 3 MeV; the others only by the pieces of
a silicon nucleus that a fast proton hits. Ions, neutrons and what the shield itself sends out are
left out.

*Counts:* fixed weights for three ranges of energy, found on the same 46 made-up spectra and in the
same way as those of the dose.

*Belt day:* the upsets of an ordinary day in the belt over the South Atlantic at the satellites'
height, about 840 km, the unit of comparison.

Marks, fixed before the runs. A case is one part behind one thickness.

 R  The weights give the upsets of the 58 published storm spectra (in space and as an orbit collects
    them) within 30 % behind 10 mm and 50 % behind 20 mm of the kernel, for at least 90 % of them.
 G  Over the polar caps in the 14 storms of 2023 - 2026 the upsets from the counts agree with those
    from the energy bands of GOES-18: median ratio between 1/1.5 and 1.5, at least 80 % of the
    storms within a factor of 2 (mark G of DL-232).
 L  Level, in orbit: on 7 storm days of 2000 and 2001 the recorders of OrbView-2 counted 147 to 1001
    more bit flips than usual. In days of its ordinary flips in the belt, the counts of NOAA-15 and
    NOAA-16 give the same number within a factor of 2 in the median, at each thickness.
 D  Day by day: after division by that median, at least 5 of the 7 days lie within a factor of 1.5.

A case that fails R or G gets no number of upsets. At a thickness that fails L or D no storm is
compared with the belt.

*Then a rule instead of a mark* (``--upsets``): a storm "matters" for a case if it brings at least
as many upsets as 8 ordinary belt days, so that leaving the payload on at least doubles what it
bears anyway. Protection against proton upsets is worth having *often* if the median large storm
matters, *rarely* if only some do, and *not* if none does.

``--upsets`` reads the recorded marks from ``<dir>`` and stops if one is missing. It writes nothing
for a case that failed R or G, and nothing about the belt at a thickness that failed L or D. The
counts of DL-227 are sums over 8 days, so a storm's worst day cannot be told from them. Upsets by
day exist only for the 8 days of L and D, whose counts ``--orbit`` records; they have no mark.

    uv run python scripts/experiments/proton_upsets.py --out <dir> --weights | --goes
    uv run python scripts/experiments/proton_upsets.py --out <dir> --orbit | --upsets
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import past_storms_comparison as ps
import shield_dose as sd
from resumable import provenance, run_jobs

RUN = {"published": "weights", "goes": "goes", "orbit": "orbit"}
CONFIG = ps.ROOT / "configs" / "data" / "upsets"
RESULTS = ps.ROOT / "docs" / "results"
DEPTHS_MM = (10.0, 20.0)
R_ERROR, R_SHARE = {10.0: 0.3, 20.0: 0.5}, 0.9
SLICES = 400  # of each step of energy: a slow proton at the part is a narrow range outside
ORBIT_PART = "esa_monitor"  # shape only; the recorders' own cross-section is not published
LEAST_FLIPS = 100.0  # above the ordinary day, for a day to count in L and D
BELT_SHARE = 0.8  # "more than 80 %" of the recorders' ordinary flips are in the South Atlantic
# Flips at 1300 km are 8 to 11 times those at 700 km (CRUX on APEX, same report): 9.5 in 600 km
FLIGHT_KM, GROWTH_KM = 705.0, 600.0 / math.log(9.5)
LEVEL, SPREAD, DAYS_WITHIN = 2.0, 1.5, 5
WINDOW_DAYS = 8.0
Array = np.ndarray


# -- parts --------------------------------------------------------------------------------------
@cache
def parts() -> dict[str, dict[str, str]]:
    return {r["part"]: r for r in sd.table(CONFIG / "parts.csv")}


@cache
def cases() -> tuple[tuple[str, float], ...]:
    return tuple((p, z) for p in parts() for z in DEPTHS_MM)


def cross_section(part: str, e: Array) -> Array:
    """[cm2] of a bit, or of a whole computer, for protons that meet the part with energy e."""
    rows = [r for r in sd.table(CONFIG / "cross_sections.csv") if r["part"] == part]
    x, y = (np.array([float(r[k]) for r in rows]) for k in ("energy_mev", "cm2"))
    s = sd.loglog(np.maximum(e, 1e-6), x, y)
    return np.where((e < x[0]) & (parts()[part]["below"] == "zero"), 0.0, s)


@cache
def left_over(depth_mm: float) -> tuple[Array, Array]:
    """Energy left behind the shield [MeV] on ``SLICES`` points in every step of ``sd.ENERGY``, and
    whether the proton comes through."""
    step = math.log(sd.ENERGY[1] / sd.ENERGY[0])
    offset = (np.arange(SLICES) + 0.5) / SLICES - 0.5
    e = sd.ENERGY[:, None] * np.exp(step * offset)
    ea, _, ra = sd.pstar("al")
    left = sd.loglog(e, ea, ra) - depth_mm / 10 * sd.AL_G_CM3
    through = left > ra[0]
    return sd.loglog(np.where(through, left, ra[0]), ra, ea), through


@cache
def kernel(part: str, depth_mm: float) -> Array:
    """Upsets per bit (or computer) of one proton/cm2 of each energy of ``sd.ENERGY``."""
    e, through = left_over(depth_mm)
    return np.asarray(np.where(through, cross_section(part, e), 0.0).mean(axis=1))


@contextmanager
def as_cases() -> Iterator[None]:
    """``shield_dose`` with upsets of the cases, numbered from 0, for the dose by thickness."""
    old = sd.DEPTHS_MM, sd.kernel
    sd.DEPTHS_MM = tuple(float(i) for i in range(len(cases())))
    sd.kernel = lambda e, i: kernel(*cases()[int(i)])
    try:
        yield
    finally:
        sd.DEPTHS_MM, sd.kernel = old


def label(i: float) -> dict[str, Any]:
    part, z = cases()[int(i)]
    return {"part": part, "depth_mm": z}


@cache
def matrix() -> tuple[Array, tuple[float, ...], tuple[str, ...]]:
    """Weights as (3 ranges, cases), and the largest error on the made-up spectra with its place."""
    with as_cases():
        w = sd.weights()
        m = sd.matrix(w)
    return m, tuple(v["largest_error"] for v in w.values()), tuple(v["worst"] for v in w.values())


# -- R: published storms ------------------------------------------------------------------------
def published() -> list[dict[str, Any]]:
    with as_cases():
        rows = sd.published()
    n = len(cases())
    return [{"event": r["event"], "date": r["date"], "where": r["where"], **label(i),
             "ratio": r[f"ratio_{i}mm"]} for i in range(n) for r in rows]  # fmt: skip


def mark_r(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for part, z in cases():
        mine = [r for r in rows if r["part"] == part and float(r["depth_mm"]) == z]
        err = np.abs(np.array([float(r["ratio"]) for r in mine]) - 1)
        share = float((err <= R_ERROR[z]).mean())
        out[f"{part} {z:g}"] = {
            "allowed_error": R_ERROR[z],
            "share_within": round(share, 4),
            "largest_error": round(float(err.max()), 4),
            "met": share >= R_SHARE,
        }
    return out


# -- G: another instrument ----------------------------------------------------------------------
def over_caps(storm: str) -> list[dict[str, Any]]:
    with as_cases():
        rows = sd.one(storm)
    return [{k.replace("rad", "upsets"): v for k, v in {**r, **label(r["depth_mm"])}.items()}
            for r in rows]  # fmt: skip


def mark_g(rows: list[dict[str, Any]]) -> dict[str, Any]:
    number = {c: float(i) for i, c in enumerate(cases())}
    back = [{**{k.replace("upsets", "rad"): v for k, v in r.items()},
             "depth_mm": number[r["part"], float(r["depth_mm"])]} for r in rows]  # fmt: skip
    with as_cases():
        got = sd.mark_g(back)
    return {f"{p} {z:g}": got[f"{i}"] for i, (p, z) in enumerate(cases())}


# -- L and D: the recorders of OrbView-2 --------------------------------------------------------
def lower(height_km: float) -> float:
    """What a belt day at the satellite's height is worth in belt days at 705 km."""
    return math.exp((height_km - FLIGHT_KM) / GROWTH_KM)


def daily(storm: str) -> list[dict[str, Any]]:
    """Net counts of storm protons by satellite, channel and day, scaled to 24 hours."""
    import make_belt_map as mk
    import polar_cutoff_check as polar
    import powered_dose as pd
    import real_field_map as rf

    from astramesh.forecast.replay import StormSeries

    kind = "choose" if int(storm[:4]) % 2 == 0 else "large"
    facts = {s["name"]: s for s in polar.test_storms()}[storm]
    ser = StormSeries.load(facts["series_file"], facts["series_sha256"])
    t0, files = ser.start_ns / 1e9, rf.files_of(kind)[storm]
    rows = []
    for sat in sorted({f.split("_")[1] for f in files}):
        read = [polar.read(polar.RAW / f) for f in sorted(files) if f.split("_")[1] == sat]
        d = {k: np.concatenate([p[k] for p in read]) for k in read[0]}
        d = {k: v[np.abs(d["lat"]) <= 90] for k, v in d.items()}
        lam = polar.invariant_lat(d, t0)
        good = polar.usable({**d, "lon": np.full(len(lam), 180.0)})
        away = polar.usable(d)
        now = np.array([np.nan if (x := ser.truth(int(t * 1e9))) is None else x for t in d["t"]])
        _, electrons = polar.flux(d, lam)
        day = np.floor(d["t"] / 86400).astype(int)
        for w in (r for r in sd.table(CONFIG / "seastar_days.csv") if r["storm"] == storm):
            on = day == (dt.date.fromisoformat(w["day"]) - dt.date(1970, 1, 1)).days
            hours = float((on & good).sum()) * polar.SAMPLE_S / 3600
            net = {}
            for c in sd.CHANNELS:
                fine = away & ~(electrons if c == "p6" else np.zeros(len(lam), dtype=bool))
                level, _ = pd.background(d[c], lam, fine & (now < pd.QUIET_PFU))
                net[c] = float(((d[c] - level) * polar.SAMPLE_S)[on & fine].sum())
            rows.append({"day": w["day"], "storm": storm, "satellite": sat,
                         "hours": round(hours, 2), "height_km": mk.HEIGHT_KM[sat],
                         **{c: round(v * 24 / hours, 1) for c, v in net.items()}})  # fmt: skip
    return rows


def recorded() -> list[dict[str, str]]:
    """The counts of DL-227, one limit after the other."""
    return [r for k in ("choose", "large", "small")
            for r in sd.table(RESULTS / f"powered_dose_{k}.csv")]  # fmt: skip


def belt_day(rows: list[dict[str, str]], satellite: str | None = None,
             years: tuple[str, ...] | None = None) -> Array:  # fmt: skip
    """Counts of the three channels on an ordinary day in the belt."""
    out = []
    for c in sd.CHANNELS:
        mine = [r for r in rows if r["channel"] == c and float(r["limit_pfu"]) == 10.0
                and satellite in (None, r["satellite"])
                and (years is None or r["storm"][:4] in years)]  # fmt: skip
        total, days = (sum(float(r[k]) for r in mine) for k in ("belt_quiet_counts", "quiet_days"))
        out.append(total / days)
    return np.array(out)


def orbit(days: list[dict[str, Any]], counts: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Storm flips of the recorders on each day, in days of their ordinary flips in the belt."""
    m, out = matrix()[0], []
    flown = {r["day"]: r for r in sd.table(CONFIG / "seastar_days.csv")}
    for z in DEPTHS_MM:
        w = m[:, cases().index((ORBIT_PART, z))]
        for day, f in flown.items():
            each = []
            for r in (r for r in days if r["day"] == day):
                usual = belt_day(counts, r["satellite"], ("2000", "2001"))
                own = sd.bands(np.array([float(r[c]) for c in sd.CHANNELS])) @ w
                each.append(own / (sd.bands(usual) @ w) * lower(float(r["height_km"])))
            extra = float(f["flips"]) - float(f["ordinary"])
            seen = extra / (BELT_SHARE * float(f["ordinary"]))
            model = float(np.mean(each))
            out.append({"day": day, "depth_mm": z, "satellites": len(each), "extra_flips": extra,
                        "flown_belt_days": round(seen, 3), "counts_belt_days": round(model, 3),
                        "ratio": round(model / seen, 3)})  # fmt: skip
    return out


def mark_orbit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for z in DEPTHS_MM:
        mine = [r for r in rows if float(r["depth_mm"]) == z]
        x = np.array([float(r["ratio"]) for r in mine if float(r["extra_flips"]) >= LEAST_FLIPS])
        mid = float(np.median(x))
        near = int(((x / mid <= SPREAD) & (x / mid >= 1 / SPREAD)).sum()) if mid > 0 else 0
        out[f"{z:g}"] = {"days": len(x), "median_ratio": round(mid, 3), "days_within": near,
                         "L": bool(1 / LEVEL <= mid <= LEVEL),
                         "D": near >= DAYS_WITHIN}  # fmt: skip
    return out


# -- what the marks allow -----------------------------------------------------------------------
def allowed(out: Path) -> tuple[set[tuple[str, float]], set[float]]:
    """(cases that met R and G, thicknesses that met L and D), from the recorded results. The marks
    are decided again from the tables and must be those that were recorded."""
    marks = {}
    for name, key, decide in (("published", "R", mark_r), ("goes", "G", mark_g),
                              ("orbit", "marks", mark_orbit)):  # fmt: skip
        table, meta = (out / f"proton_upsets_{name}{end}" for end in (".csv", "_meta.json"))
        if not (table.exists() and meta.exists()):
            raise SystemExit(f"no recorded result for --{RUN[name]}: run it first")
        marks[key] = json.loads(meta.read_text())["result"][key]
        if marks[key] != json.loads(json.dumps(decide(sd.table(table)))):
            raise SystemExit(f"{table.name} and {meta.name} do not agree")
    ok = {(p, z) for p, z in cases() if all(marks[k][f"{p} {z:g}"]["met"] for k in "RG")}
    belt = {z for z in DEPTHS_MM if all(marks["marks"][f"{z:g}"][k] for k in "LD")}
    return ok, belt


# -- upsets of the recorded storms --------------------------------------------------------------
KINDS = ("storm_counts", "conventional", "added", "added_upper", "belt_conventional",
         "belt_added_none", "belt_added_alarm")  # fmt: skip


def upsets(counts: list[dict[str, str]], ok: set[tuple[str, float]],
           belt: set[float]) -> list[dict[str, Any]]:  # fmt: skip
    """Upsets of the whole part in every storm of DL-227, mean of the satellites, by limit: for the
    cases in ``ok``, and with those of the belt for the thicknesses in ``belt``."""
    m = matrix()[0]
    by: dict[tuple[str, str, str], dict[str, dict[str, dict[str, str]]]] = {}
    for r in counts:
        key = (r["set"], r["storm"], r["limit_pfu"])
        by.setdefault(key, {}).setdefault(r["satellite"], {})[r["channel"]] = r
    usual, out = sd.bands(belt_day(counts)) @ m, []
    for (kind, storm, lim), sats in by.items():
        v: dict[str, Array] = {}
        for k in KINDS:
            c = np.array([[float(s[x][k]) for x in sd.CHANNELS] for s in sats.values()])
            # an upper value of each channel is not a sum: it takes the channel for the range
            v[k] = ((c if k == "added_upper" else sd.bands(c)) @ m).mean(axis=0)
        for i, (part, z) in enumerate(cases()):
            if (part, z) not in ok:
                continue
            size = float(parts()[part]["size"])
            row = {"belt_day": usual[i], **{k: x[i] for k, x in v.items()}}
            out.append({"set": kind, "storm": storm, "limit_pfu": lim, "part": part, "depth_mm": z,
                        **{k: f"{x * size:.5g}" if z in belt or not k.startswith("belt") else ""
                           for k, x in row.items()}})  # fmt: skip
    return out


def day_upsets(days: list[dict[str, Any]], ok: set[tuple[str, float]]) -> list[dict[str, Any]]:
    """Upsets of storm protons on each day of L and D, mean of the satellites. Not worst days."""
    m, out = matrix()[0], []
    for day in sorted({r["day"] for r in days}):
        mine = [r for r in days if r["day"] == day]
        c = np.array([[float(r[k]) for k in sd.CHANNELS] for r in mine])
        x = (sd.bands(c) @ m).mean(axis=0)
        out += [{"day": day, "part": p, "depth_mm": z,
                 "upsets": f"{x[i] * float(parts()[p]['size']):.5g}"}
                for i, (p, z) in enumerate(cases()) if (p, z) in ok]  # fmt: skip
    return out


def read_upsets(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for part, z in cases():
        at = [r for r in rows if r["part"] == part and float(r["depth_mm"]) == z
              and float(r["limit_pfu"]) == 10.0]  # fmt: skip
        if not at:
            continue
        big = {r["storm"]: float(r["storm_counts"]) for r in at if r["set"] != "small"}
        x, top = np.array(list(big.values())), max(big, key=lambda k: big[k])
        odd = [r for r in at if r["set"] == "large"]
        kinds = [k for k in KINDS if odd and odd[0][k] != ""]
        mean = {k: float(np.mean([float(r[k]) for r in odd])) for k in kinds}
        res: dict[str, Any] = {
            "counts": parts()[part]["counts"], "large_storms": len(big),
            "median_storm_upsets": float(f"{np.median(x):.4g}"),
            "largest_storm": top, "largest_storm_upsets": float(f"{big[top]:.4g}"),
            "upsets_per_test_storm_at_10_pfu": {k: float(f"{v:.4g}") for k, v in mean.items()},
        }  # fmt: skip
        if at[0]["belt_day"] != "":
            day = float(at[0]["belt_day"])
            many = int((x / day >= WINDOW_DAYS).sum())
            res |= {
                "belt_day_upsets": day,
                "median_storm_belt_days": round(float(np.median(x)) / day, 3),
                "largest_storm_belt_days": round(big[top] / day, 2), "storms_that_matter": many,
                "worth": ("often" if np.median(x) / day >= WINDOW_DAYS
                          else "rarely" if many else "not"),
            }  # fmt: skip
        out[f"{part} {z:g}"] = res
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=2)
    for k in ("weights", "goes", "orbit", "upsets"):
        ap.add_argument(f"--{k}", action="store_true")
    args = ap.parse_args()
    sd.check_pins()
    args.out.mkdir(parents=True, exist_ok=True)
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    head = {"git_commit": git["commit"], "git_dirty": git["dirty"]}

    def record(name: str, rows: list[dict[str, Any]], result: dict[str, Any]) -> None:
        ps._write(args.out / f"{name}.csv", rows)
        (args.out / f"{name}_meta.json").write_text(
            json.dumps({**head, "result": result}, indent=2) + "\n")  # fmt: skip
        print(json.dumps(result, indent=1), name, "written", flush=True)

    if args.weights:
        m, err, worst = matrix()
        w = {f"{p} {z:g}": {"weights": m[:, i].tolist(), "largest_error": err[i], "worst": worst[i]}
             for i, (p, z) in enumerate(cases())}  # fmt: skip
        rows = published()
        record("proton_upsets_published", rows, {"weights": w, "R": mark_r(rows)})
    if args.goes:
        from recent_storms import storms

        rows = []
        for s, got, _ in run_jobs(over_caps, list(storms()), args.out, args.workers, prov):
            rows += got
            print(s, len(got), flush=True)
        rows.sort(key=lambda r: (r["storm"], r["satellite"], r["part"], r["depth_mm"]))
        record("proton_upsets_goes", rows, {"G": mark_g(rows)})
    if args.orbit:
        todo = sorted({r["storm"] for r in sd.table(CONFIG / "seastar_days.csv")})
        days: list[dict[str, Any]] = []
        for _, got, _ in run_jobs(daily, todo, args.out, args.workers, prov):
            days += got
        days.sort(key=lambda r: (r["day"], r["satellite"]))
        ps._write(args.out / "proton_upsets_orbit_counts.csv", days)
        rows = orbit(days, recorded())
        record("proton_upsets_orbit", rows, {"marks": mark_orbit(rows)})
    if args.upsets:
        ok, belt = allowed(args.out)
        print("met R and G:", sorted(ok), "met L and D:", sorted(belt), flush=True)
        if not ok:
            print("no case has a number of upsets")
            return 0
        rows = upsets(recorded(), ok, belt)
        record("proton_upsets_storms", rows, read_upsets(rows))
        by_day = day_upsets(sd.table(args.out / "proton_upsets_orbit_counts.csv"), ok)
        ps._write(args.out / "proton_upsets_days.csv", by_day)
    return 0


if __name__ == "__main__":
    sys.exit(main())
