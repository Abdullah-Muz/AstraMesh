"""A second count of the main numbers of DL-237, by another way (nothing from ``proton_upsets``).

No weights: for each storm, day or belt a smooth spectrum of two numbers (height and steepness) is
set so that NOAA's response curves give the recorded counts above 35 and 70 MeV. It is then followed
through the shield and into the part on a grid of the energy *left at the part*. Storms fall off
exponentially in rigidity, the belt in energy. A storm whose count above 70 MeV is negative or less
than a fiftieth of that above 35 MeV has no such spectrum and is left out on both sides.

It also gives what the weights cannot: the share of the upsets by slow protons (less than 20 MeV
left) and how far the storms' upsets would grow with as many slow ones as other methods give in
Coronetti et al. (2021): 4 to 12 times more, or 1 to 6 times for the Cypress memory. After the
fact, without a mark: the comparison with the recorders of OrbView-2 behind thicker shields and
with another change of the belt with height, that of the project's belt map.

    uv run python scripts/experiments/proton_upsets_recount.py <dir with the recorded tables>
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[2]
RAW, INPUT = ROOT / "data" / "raw", ROOT / "configs" / "data" / "upsets"
REST, EARTH, HEIGHT, DENSITY = 938.272, 6371.0, 840.0, 2.70
SLOW_MEV = 20.0
MORE_SLOW = {"low_voltage_65nm": (4, 12), "issi_40nm": (4, 12), "cypress_65nm": (1, 6)}
Array = np.ndarray
E = np.exp(np.linspace(math.log(10), math.log(1000), 4001))
LEFT = np.exp(np.linspace(math.log(0.3), math.log(1000), 6001))


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(x for x in f if x[0] != "#"))


def total(y: Array, x: Array) -> float:
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(x)))


@cache
def aluminium() -> tuple[Array, Array, Array]:
    text = re.sub("<[^>]*>", " ", (RAW / "DS-19" / "pstar_al.html").read_text())
    got = [ln.split() for ln in text.splitlines()
           if re.fullmatch(r"\s*(\d\.\d+E[+-]\d+\s+){6}[\d.]+\s*", ln)]  # fmt: skip
    a = np.array(got, dtype=float)
    return a[:, 0], a[:, 1], a[:, 4]


@cache
def counter(channel: str) -> Array:
    """Counts of one proton/cm2 from all of the open sky."""
    r = EARTH / (EARTH + HEIGHT)
    below = math.sqrt(1 - r * r)
    parts = [np.loadtxt(RAW / "DS-18" / f"sem2_omni_{channel}_proton_{s}.txt") for s in
             ("above", "below")]  # fmt: skip
    up, down = (np.interp(E, p[:, 0], p[:, 6], left=0) for p in parts)
    return np.asarray((up + below * down) / (2 * math.pi * (1 + below)))


def rate(kind: str, e: Array, steep: float) -> Array:
    """Spectrum with height 1: a storm (steep in MV) or the belt (steep in MeV)."""
    if kind == "belt":
        return np.asarray(np.exp(-e / steep))
    mv = np.sqrt(e * (e + 2 * REST))
    return np.asarray(np.exp(-mv / steep) * (e + REST) / mv)


def spectrum(kind: str, p7: float, p8: float) -> tuple[float, float]:
    def off(steep: float) -> float:
        s = rate(kind, E, steep)
        return total(s * counter("p7"), E) / total(s * counter("p8"), E) - p7 / p8

    steep = float(brentq(off, *((8, 900) if kind == "belt" else (25, 3000))))
    return p8 / total(rate(kind, E, steep) * counter("p8"), E), steep


@cache
def chance(part: str) -> Array:
    got = [r for r in rows(INPUT / "cross_sections.csv") if r["part"] == part]
    e, s = (np.array([float(r[k]) for r in got]) for k in ("energy_mev", "cm2"))
    below = next(r["below"] for r in rows(INPUT / "parts.csv") if r["part"] == part)
    y = np.exp(np.interp(np.log(LEFT), np.log(e), np.log(s)))
    y[(e[0] > LEFT) & (below == "zero")] = 0
    return np.asarray(y)


def hits(kind: str, fit: tuple[float, float], part: str, mm: float) -> tuple[float, float]:
    """(upsets, those by slow protons) per bit or computer."""
    height, steep = fit
    ea, stop, reach = aluminium()

    def at(x: Array, xs: Array, ys: Array) -> Array:
        return np.asarray(np.exp(np.interp(np.log(x), np.log(xs), np.log(ys))))

    outside = at(at(LEFT, ea, reach) + mm / 10 * DENSITY, reach, ea)
    y = height * rate(kind, outside, steep) * chance(part)
    y *= at(outside, ea, stop) / at(LEFT, ea, stop) * (outside <= 1000)
    slow = LEFT < SLOW_MEV
    return total(y, LEFT), total(y[slow], LEFT[slow])


def belt_by_height() -> dict[float, float]:
    """Protons of the belt map above 16 MeV on a near-polar orbit, as a share of those at 840 km."""
    from astramesh.dynamics.radiation_belt import BeltAtHeight, BeltMap, Field

    data = ROOT / "configs" / "data"
    belt = BeltMap.load(data / "belt_map.json")
    field = Field.load(data / "igrf14_1995_2030.json", 2001.0)
    u = np.radians(np.arange(0, 360, 0.5))
    lat, lon = np.meshgrid(np.degrees(np.arcsin(np.sin(math.radians(98.5)) * np.sin(u))),
                           np.arange(-180, 180, 0.5), indexing="ij")  # fmt: skip
    got = {h: float(BeltAtHeight.build(field, h).flux(belt, lat, lon).mean())
           for h in (525.0, 705.0, 807.0, 849.0, 840.0)}  # fmt: skip
    return {h: x / got[840.0] for h, x in got.items()}


def main(folder: Path) -> dict[str, Any]:
    size = {r["part"]: float(r["size"]) for r in rows(INPUT / "parts.csv")}
    counts = [r for k in ("choose", "large", "small") for r in
              rows(ROOT / "docs" / "results" / f"powered_dose_{k}.csv")
              if r["limit_pfu"] == "10.0"]  # fmt: skip
    storms: dict[str, dict[str, list[float]]] = {}
    for r in counts:
        if r["set"] != "small":
            storms.setdefault(r["storm"], {}).setdefault(r["channel"], []).append(
                float(r["storm_counts"]))  # fmt: skip
    mean = {s: [float(np.mean(c[k])) for k in ("p7", "p8")] for s, c in storms.items()}
    fits = {s: spectrum("storm", *c) for s, c in mean.items() if c[1] > c[0] / 50}

    def belt(satellite: str | None) -> tuple[float, float]:
        years = ("2000", "2001")
        mine = [r for r in counts if satellite is None
                or (r["satellite"] == satellite and r["storm"][:4] in years)]  # fmt: skip
        day = {}
        for c in ("p7", "p8"):
            at = [r for r in mine if r["channel"] == c]
            day[c] = (sum(float(r["belt_quiet_counts"]) for r in at)
                      / sum(float(r["quiet_days"]) for r in at))  # fmt: skip
        return spectrum("belt", day["p7"], day["p8"])

    out: dict[str, Any] = {
        "belt_e_fold_mev": round(belt(None)[1], 1),
        "cases": {},
        "orbit": {},
        "left_out": sorted(set(mean) - set(fits)),
    }
    recorded = rows(folder / "proton_upsets_storms.csv")
    for part in size:
        for mm in (10.0, 20.0):
            mine = {r["storm"]: float(r["storm_counts"]) for r in recorded
                    if r["part"] == part and float(r["depth_mm"]) == mm and r["storm"] in fits
                    and r["limit_pfu"] == "10.0"}  # fmt: skip
            if not mine:
                continue
            both = {s: hits("storm", f, part, mm) for s, f in fits.items()}
            own = {s: size[part] * b[0] for s, b in both.items()}
            ratio = np.array([own[s] / mine[s] for s in mine])
            slow = [b[1] / b[0] for b in both.values()]
            out["cases"][f"{part} {mm:g}"] = {
                "median_storm": [float(f"{np.median(list(x.values())):.4g}") for x in (own, mine)],
                "july_2000": [float(f"{x['20000712']:.4g}") for x in (own, mine)],
                "ratio_median_min_max": [round(float(x), 3) for x in
                                         (np.median(ratio), ratio.min(), ratio.max())],
                "slow_share_median_min_max": [round(float(f(slow)), 3) for f in
                                              (np.median, min, max)],
                "median_storm_grows_with_more_slow": [
                    round(float(np.median([own[s] * (1 + x * (k - 1)) for s, x in
                                           zip(both, slow, strict=True)])
                                / np.median(list(own.values()))), 2)
                    for k in MORE_SLOW.get(part, ())],
            }  # fmt: skip
    flown = {r["day"]: r for r in rows(INPUT / "seastar_days.csv")}
    days = rows(folder / "proton_upsets_orbit_counts.csv")
    reference = {s: belt(s) for s in ("n15", "n16")}
    share = belt_by_height()
    out["belt_share_of_840_km"] = {f"{h:g}": round(x, 3) for h, x in share.items()}
    for mm in (10.0, 20.0, 30.0, 40.0, 60.0, 80.0):
        ratio, by_map = {}, {}
        for day, f in flown.items():
            extra, usual = float(f["flips"]) - float(f["ordinary"]), 0.8 * float(f["ordinary"])
            if extra < 100:
                continue
            mine = [r for r in days if r["day"] == day]
            high = [float(r["height_km"]) for r in mine]
            each = [hits("storm", spectrum("storm", float(r["p7"]), float(r["p8"])), "esa_monitor",
                         mm)[0] / hits("belt", reference[r["satellite"]], "esa_monitor", mm)[0]
                    for r in mine]  # fmt: skip
            lower = [9.5 ** ((h - 705) / 600) for h in high]
            ratio[day] = float(np.mean(np.multiply(each, lower))) / (extra / usual)
            lower = [share[h] / share[705.0] for h in high]
            by_map[day] = float(np.mean(np.multiply(each, lower))) / (extra / usual)
        x = np.array(list(ratio.values()))
        out["orbit"][f"{mm:g} mm"] = {
            "median": round(float(np.median(x)), 3),
            "within_1.5_of_it": int((np.abs(np.log(x / np.median(x))) <= math.log(1.5)).sum()),
            "median_with_the_belt_map": round(float(np.median(list(by_map.values()))), 3),
            "days": {k: round(v, 2) for k, v in ratio.items()},
        }
    return out


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), indent=1))
