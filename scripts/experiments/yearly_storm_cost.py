"""Working days lost to radiation storms in each year of 1997 - 2017 (DL-196).

    uv run python scripts/experiments/yearly_storm_cost.py --out <dir>
    uv run python scripts/experiments/yearly_storm_cost.py --out <dir> --goes <dir> [<dir>]
    uv run python scripts/experiments/yearly_storm_cost.py --overlaps   # 4 min, 0.3 GB

No simulation: the recorded B3 + timeout runs of the 49 storm windows are summed by year. The
definitions are in ``docs/results/YEARLY_STORM_COST.md`` and were written before any total. In
short: science days lost are (1 - science / science without the storm) x window length; off days
are a satellite's time in protection. Hours that two windows share count once, for the earlier
window: the later one is reduced by the share of its danger that lies in them.

``--goes`` first writes ``yearly_storm_coverage.csv`` from the 5-min GOES files in these folders
(DS-13 and the 197 other months that ``make_past_storms.py --scan`` fetches); else the recorded
table is read. ``--overlaps`` prints the off time in shared hours from the replayed supervisor of
``shutdown_ceiling.py``, beside the part that the rule above removes.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import past_storms_comparison as ps
from switching_cost import recorded

YEARS = range(1997, 2018)
ARMS = ("baseline", "per_pass")
LIMITS_PFU = (100.0, 100.0, 50.0, 200.0)  # sc00 to sc03, as in the recorded runs
DAY_S, WINDOW_S = 86400, 8 * 86400
RUN_S = 690600  # the simulated part of a window: from 00:10 of its first day
THIRD = len(YEARS) // 3
MIN_VALID = 0.95
COVERAGE = ps.ROOT / "docs" / "results" / "yearly_storm_coverage.csv"


def seconds(utc: str) -> int:
    return int(np.datetime64(utc.rstrip("Z"), "s").astype(np.int64))


def shared_part(t: np.ndarray, flux: np.ndarray, end_before: int,
                limits: tuple[float, ...] = LIMITS_PFU) -> tuple[list[float], float]:  # fmt: skip
    """Share of the danger of a window before ``end_before``: per satellite and for all four."""
    hot = np.nan_to_num(flux, nan=-1.0)[:, None] >= np.array(limits)
    both, whole = hot[t < end_before].sum(axis=0), hot.sum(axis=0)
    each = [float(b / w) if w else 0.0 for b, w in zip(both, whole, strict=True)]
    return each, float(both.sum() / whole.sum()) if whole.sum() else 0.0


def windows(facts: dict[str, dict[str, Any]], limits: tuple[float, ...] = LIMITS_PFU
            ) -> list[dict[str, Any]]:  # fmt: skip
    """Every window by date, with the hours it shares with the one before."""
    out: list[dict[str, Any]] = []
    end = 0
    for name, s in sorted(facts.items()):
        doc = json.loads((ps.ROOT / s["series_file"]).read_text())
        flux = np.array(doc["truth_flux_pfu"], dtype=float)
        t = seconds(doc["record_start_utc"]) + doc["step_s"] * np.arange(len(flux))
        start = seconds(s["window_start_utc"])
        each, total = shared_part(t, flux, end, limits)
        out.append({
            "storm": name, "storm_start": s["window_start_utc"], "year": int(name[:4]),
            "shared_days": max(0, end - start) / DAY_S,
            "share_each": each, "share": total,
            "hours_ge100": float((flux[t >= end] >= 100).sum()) * doc["step_s"] / 3600,
            "ends_next_year": np.datetime64(start + WINDOW_S - 1, "s").astype(object).year
            > int(name[:4]),
        })  # fmt: skip
        end = max(end, start + WINDOW_S)
    return out


def cost(w: dict[str, Any], runs: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    """Days of one window, as recorded (``raw``) and with the shared hours counted once."""
    quiet = runs[(w["storm"], "quiet")]["utility"]
    out = {k: w[k] for k in ("storm", "year", "shared_days", "share", "hours_ge100")}
    for arm in ARMS:
        r = runs[(w["storm"], arm)]
        raw = (1 - r["utility"] / quiet) * RUN_S / DAY_S
        off = [v / DAY_S for _, v in sorted(json.loads(r["protected_s"]).items())]
        out[f"lost_{arm}_raw"] = raw
        out[f"lost_{arm}"] = raw * (1 - w["share"])
        out[f"lost_{arm}_low"] = raw - min(max(raw, 0.0), w["shared_days"])
        for j, (v, s) in enumerate(zip(off, w["share_each"], strict=True)):
            out[f"off_{arm}_sc{j:02d}"] = v * (1 - s)
    return out


def by_year(per: list[dict[str, Any]], coverage: dict[int, dict[str, float]]
            ) -> list[dict[str, Any]]:  # fmt: skip
    out = []
    for y in YEARS:
        mine = [r for r in per if r["year"] == y]

        def total(key: str, mine: list[dict[str, Any]] = mine) -> float:
            return float(sum(r[key] for r in mine))

        row: dict[str, Any] = {"year": y, "windows": len(mine), "hours_ge100": total("hours_ge100")}
        for arm in ARMS:
            for tail in ("", "_low", "_raw"):
                row[f"lost_{arm}{tail}"] = total(f"lost_{arm}{tail}")
        row["won_back"] = row["lost_baseline"] - row["lost_per_pass"]
        for arm in ARMS:
            off = [total(f"off_{arm}_sc{j:02d}") for j in range(len(LIMITS_PFU))]
            row |= {f"off_{arm}_mean": float(np.mean(off)), f"off_{arm}_min": min(off),
                    f"off_{arm}_max": max(off)}  # fmt: skip
        out.append(row | coverage[y] | {"complete": coverage[y]["valid"] >= MIN_VALID})
    ranked = sorted(out, key=lambda r: (r["hours_ge100"], r["year"]))
    for i, r in enumerate(ranked):
        r["group"] = "quiet" if i < THIRD else "active" if i >= len(out) - THIRD else "middle"
    return out


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(rows), (10_000, len(rows)))
    res: dict[str, Any] = {
        "years_without_a_window": [r["year"] for r in rows if r["windows"] == 0],
        "partial_years": [r["year"] for r in rows if not r["complete"]],
        "active_years": [r["year"] for r in rows if r["group"] == "active"],
        "quiet_years": [r["year"] for r in rows if r["group"] == "quiet"],
    }
    keys = [f"lost_{a}{t}" for a in ARMS for t in ("", "_low", "_raw")]
    for key in [*keys, "won_back", *(f"off_{a}_mean" for a in ARMS)]:
        x = np.array([r[key] for r in rows])
        lo, hi = np.percentile(x[pick].mean(axis=1), [2.5, 97.5])
        groups = {g: float(np.median([r[key] for r in rows if r["group"] == g]))
                  for g in ("quiet", "active")}  # fmt: skip
        res[key] = {
            "total": round(float(x.sum()), 3), "mean_year": round(float(x.mean()), 3),
            "ci_lo": round(float(lo), 3), "ci_hi": round(float(hi), 3),
            "median_year": round(float(np.median(x)), 3),
            "worst_year": rows[int(x.argmax())]["year"], "worst": round(float(x.max()), 3),
            **{f"median_{g}_year": round(v, 3) for g, v in groups.items()},
        }  # fmt: skip
    res["share_won_back"] = round(res["won_back"]["total"] / res["lost_baseline"]["total"], 4)
    return res


def goes_coverage(folders: list[Path]) -> list[dict[str, Any]]:
    """Valid share of the 5-min records of each year, and hours over 50 and 100 pfu, also
    outside the windows. Per month: the first satellite with enough valid records."""
    import make_past_storms as mk

    starts = [seconds(s["window_start_utc"]) for s in facts().values()]
    out = []
    for y in YEARS:
        n = valid = 0
        hours = dict.fromkeys(("ge50", "ge100", "ge50_outside", "ge100_outside"), 0.0)
        for m in range(1, 13):
            size = seconds(f"{y + m // 12}-{m % 12 + 1:02d}-01") - seconds(f"{y}-{m:02d}-01")
            size //= 300
            n += size
            for sat in mk.order((y, m)):
                name = mk.goes_name(sat, (y, m))
                path = next((d / name for d in folders if (d / name).exists()), None)
                if path is None:
                    continue
                t, flux = mk.read_goes(path)
                if np.isfinite(flux).sum() < MIN_VALID * size:
                    continue
                valid += int(np.isfinite(flux).sum())
                inside = np.zeros(len(t), dtype=bool)
                for a in starts:
                    inside |= (t // 10**9 >= a) & (t // 10**9 < a + WINDOW_S)
                for pfu in (50, 100):
                    hot = np.nan_to_num(flux, nan=-1.0) >= pfu
                    hours[f"ge{pfu}"] += hot.sum() / 12
                    hours[f"ge{pfu}_outside"] += (hot & ~inside).sum() / 12
                break
        out.append({"year": y, "valid": round(valid / n, 4),
                    **{f"goes_h_{k}": round(float(v), 2) for k, v in hours.items()}})  # fmt: skip
    return out


def shared_off_days(w: dict[str, Any], runs: dict[tuple[str, str], dict[str, Any]]
                    ) -> dict[str, list[float]]:  # fmt: skip
    """Off days of each satellite in the shared hours, by replay of the supervisor alone. It must
    give the recorded off time of the whole window."""
    import shutdown_ceiling as sc

    from astramesh.scenarios.nominal_operations import replay_risks

    s = sc.scene(w["storm"])
    steps, names = len(s.t) - 1, ("radiation", "navcomms", "orbital")
    end = (seconds(w["storm_start"]) + w["shared_days"] * DAY_S) * 1e9
    early = np.array(s.t[:steps]) < end
    issued = [s.ser.issued_ns(t) for t in s.t]
    out: dict[str, list[float]] = {arm: [] for arm in ARMS}
    for j in range(len(LIMITS_PFU)):
        risks: list[dict[str, float | None]] = []
        for k in range(steps):
            risk = dict(zip(names, replay_risks(s.cfg, s.ser, s.t[k], j), strict=True))
            if risk["radiation"] is not None and s.ahead[k, j] < s.seen[k]:
                risk["radiation"] = 0.0
            made, age = issued[k], s.rp.forecast_max_age_s
            old = made is not None and age is not None and s.t[k] - made > age * 1e9
            risks.append(dict.fromkeys(names) if old else risk)
        clear = s.guard[:, j] < s.seen - s.pp.margin_deg
        for arm in ARMS:
            off = ~sc.replay(s.cfg, arm == "per_pass", risks, clear)
            known = json.loads(runs[(w["storm"], arm)]["protected_s"])[f"sc{j:02d}"]
            if float(off.sum()) * s.step_s != known:
                raise SystemExit(f"{w['storm']} {arm} sc{j:02d}: replay differs from the record")
            out[arm].append(round(float((off & early).sum()) * s.step_s / DAY_S, 3))
    return out


def print_overlaps() -> None:
    runs = {(r["storm"], r["arm"]): r for r in recorded()}
    total = {(arm, k): 0.0 for arm in ARMS for k in ("replayed", "removed")}
    for w in windows(facts()):
        if not w["shared_days"]:
            continue
        exact = shared_off_days(w, runs)
        for arm in ARMS:
            known = json.loads(runs[(w["storm"], arm)]["protected_s"])
            gone = [
                round(known[f"sc{j:02d}"] * s / DAY_S, 3) for j, s in enumerate(w["share_each"])
            ]
            total[(arm, "replayed")] += float(np.mean(exact[arm]))
            total[(arm, "removed")] += float(np.mean(gone))
            print(w["storm"], arm, "replayed", exact[arm], "removed", gone, flush=True)
    print({f"{arm} {k}": round(v, 3) for (arm, k), v in total.items()})


def facts() -> dict[str, dict[str, Any]]:
    return {**ps.storms(), **ps.storms(ps.ADDED)}


def read_coverage(path: Path = COVERAGE) -> dict[int, dict[str, float]]:
    with path.open(newline="") as f:
        return {int(r.pop("year")): {k: float(v) for k, v in r.items()} for r in csv.DictReader(f)}


def study(coverage: dict[int, dict[str, float]]
          ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:  # fmt: skip
    runs = {(r["storm"], r["arm"]): r for r in recorded()}
    ws = windows(facts())
    per = [cost(w, runs) for w in ws]
    rows = by_year(per, coverage)
    late = [w["storm"] for w in ws if w["ends_next_year"]]
    return per, rows, {"windows_into_next_year": late, **summarize(rows)}


def rounded(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows]


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--goes", type=Path, nargs="+", metavar="FOLDER")
    ap.add_argument("--overlaps", action="store_true", help="only check the shared hours")
    args = ap.parse_args()
    if args.overlaps:
        print_overlaps()
        return
    if args.out is None:
        ap.error("--out is needed")
    git = ps.git_state(ps.ROOT)
    args.out.mkdir(parents=True, exist_ok=True)
    source = COVERAGE
    if args.goes:
        source = args.out / COVERAGE.name
        ps._write(source, goes_coverage(args.goes))
    per, rows, res = study(read_coverage(source))
    ps._write(args.out / "yearly_storm_cost_windows.csv", rounded(per))
    ps._write(args.out / "yearly_storm_cost.csv", rounded(rows))
    meta = {"experiment": "Working days lost to radiation storms by year (DL-196)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "planner": ps.B3,
            "n_windows": len(per), "n_years": len(rows), "run_s": RUN_S, **res}  # fmt: skip
    (args.out / "yearly_storm_cost_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
