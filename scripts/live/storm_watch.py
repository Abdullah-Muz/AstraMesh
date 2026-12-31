"""Live storm watch (DL-172): would the simulated spacecraft be protecting themselves now?

    uv run python scripts/live/storm_watch.py --out watch.html          # one page
    uv run python scripts/live/storm_watch.py --serve                   # http://localhost:8765
    uv run python scripts/live/storm_watch.py --replay mar23_2024 --at 2024-03-23T18:00:00Z \\
        --out replay.html
    uv run python scripts/live/storm_watch.py --site <dir>              # the public site

Reads two public NOAA SWPC feeds (GOES >= 10 MeV protons, 5 min; Kyoto quick-look Dst, 1 h),
runs the recorded protection supervisor (``astramesh.agents.supervisor``, default settings) for
the four spacecraft over the last seven days and writes one self-contained HTML page.

It is an illustration, not a study, and differs from the recorded runs:

* the spacecraft do not exist; they move on the study's orbit in closed form (circular, J2
  secular rates, mean sidereal time) from a fixed epoch, so their positions never jump;
* the radiation input is the latest measured flux (P-A), not the 1 h forecast P-B;
* Dst stands in for SYM-H; the live feeds hold no AE, so the nav/comms risk is set to 0. It
  can only cause STORM_WATCH, never protection;
* no battery, fault or peer is simulated: these inputs are always healthy;
* a value is used until it is ``MAX_AGE`` old; after that it counts as missing.

``--site`` writes the public page and one fixed replay, for ``.github/workflows/storm-watch.yml``
(DL-173). The public page loads both feeds itself, in the visitor's browser, and applies the same
rules with ``storm_rules.js`` (DL-178); the state computed here is only its fallback. ``--site``
exits with 75 if NOAA cannot be reached or sends no usable data.

Nothing is sent to NOAA but the request. Every other page needs no network connection to be read.
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.server
import json
import math
import shutil
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import yaml

from astramesh.agents.supervisor import NOMINAL, Supervisor, SupervisorSettings
from astramesh.dynamics.constants import GM_EARTH_M3PS2, J2_EARTH, R_EARTH_EQ_M
from astramesh.dynamics.geomagnetic import (
    IGRF14_DIPOLE_NT,
    IGRF14_SV_2025_NTPYR,
    R_REF_M,
    decimal_year,
    dipole_axis,
    invariant_latitude_deg,
)
from astramesh.forecast.access import CutoffModel, forward_window_max

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("storm_watch.html")
RULES = Path(__file__).with_name("storm_rules.js")
PREVIEW = Path(__file__).with_name("preview.png")
LAND = ROOT / "scripts/figures/ne_110m_land.json"
ORBIT = ROOT / "configs/experiments/nominal_ops_b3_24h.yaml"
BASE = "https://services.swpc.noaa.gov/"
PROTONS, DST = "json/goes/primary/integral-protons-7-day.json", "products/kyoto-dst.json"
S = 10**9
STEP_S = 10
LIMITS_PFU = (100.0, 100.0, 50.0, 200.0)  # the study's radiation tolerances
SPACING_M = 20e3
ORBITAL_TOLERANCE_NT = 250.0
HORIZON_S = 3600
MAX_AGE = {"flux": 3600 * S, "dst": 3 * 3600 * S}
FLUX_LATENCY = 600 * S  # record start -> available (as in the study)
DST_LATENCY = 3600 * S  # the hour must be over
CANDIDATE_PFU = 100.0  # DL-113
STALE_MIN = 15  # the page warns when it is older than this
SITE_REPLAY = ("mar23_2024", "2024-03-23T18:00:00Z", "march-2024.html")
NO_DATA = 75  # exit status: try again later
EPOCH = "2026-12-01T00:00:00Z"  # fixed, so that positions do not depend on when it runs
FloatArray = npt.NDArray[np.float64]
Times = npt.NDArray[np.int64]


class FeedError(Exception):
    """NOAA cannot be reached, or sent something this script cannot read."""


@dataclass(frozen=True)
class Feed:
    """Values with the Unix time [ns] from which each may be used, in time order."""

    available_ns: Times
    value: FloatArray
    max_age_ns: int

    def at(self, t_ns: Times) -> FloatArray:
        """Latest valid value available at each time; NaN when it is too old."""
        ok = np.isfinite(self.value)
        avail, val = self.available_ns[ok], self.value[ok]
        if not len(avail):
            return np.full(len(t_ns), np.nan)
        i = np.searchsorted(avail, t_ns, side="right") - 1
        j = np.maximum(i, 0)
        fresh = (i >= 0) & (t_ns - avail[j] <= self.max_age_ns)
        return np.where(fresh, val[j], np.nan)


def unix_ns(text: str) -> int:
    t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return int((t if t.tzinfo else t.replace(tzinfo=dt.UTC)).timestamp()) * S


def utc(t_ns: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(t_ns // S, dt.UTC)


def iso(t_ns: int) -> str:
    return utc(t_ns).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_protons(records: Any) -> tuple[Feed, int]:
    """>= 10 MeV flux and the satellite of the last record. Bad values become missing."""
    rows = {}
    sat = 0
    for r in records:
        if r["energy"] == ">=10 MeV":
            x = r["flux"]
            good = isinstance(x, int | float) and math.isfinite(x) and x >= 0
            rows[unix_ns(r["time_tag"])] = float(x) if good else math.nan
            sat = int(r["satellite"])
    if not rows:
        raise ValueError("no >= 10 MeV record in the proton feed")
    t = np.array(sorted(rows), dtype=np.int64)
    return Feed(t + FLUX_LATENCY, np.array([rows[int(k)] for k in t]), MAX_AGE["flux"]), sat


def parse_dst(records: Any) -> Feed:
    rows = {}
    for r in records:
        x = r["dst"]
        good = isinstance(x, int | float) and -2000 < x < 1000
        rows[unix_ns(r["time_tag"])] = float(x) if good else math.nan
    if not rows:
        raise ValueError("empty Dst feed")
    t = np.array(sorted(rows), dtype=np.int64)
    return Feed(t + DST_LATENCY, np.array([rows[int(k)] for k in t]), MAX_AGE["dst"])


def fetch(path: str, tries: int = 3) -> Any:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "storm-watch/1.0"})
    for left in range(tries - 1, -1, -1):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read(20_000_000))
        except (OSError, ValueError) as e:  # no connection, an error status or a cut-off answer
            if not left:
                raise FeedError(repr(e)) from e
            time.sleep(5)
    raise AssertionError("unreachable")


def replay(name: str) -> tuple[Feed, Feed]:
    """The same two inputs from a committed storm series (measured flux, SYM-H for Dst)."""
    files = [f for f in (ROOT / "configs/data").glob("*_series.json") if name in f.name]
    if len(files) != 1:
        raise SystemExit(f"--replay {name}: {len(files)} series match")
    d = json.loads(files[0].read_text())
    n = len(d["truth_flux_pfu"])
    t = unix_ns(d["record_start_utc"]) + np.arange(n, dtype=np.int64) * (d["step_s"] * S)
    t += d["latency_s"] * S

    def arr(xs: list[float | None]) -> FloatArray:
        return np.array([math.nan if x is None else x for x in xs], dtype=float)

    return (
        Feed(t, arr(d["truth_flux_pfu"]), MAX_AGE["flux"]),
        Feed(t, arr(d["sym_h_nt"]), MAX_AGE["dst"]),
    )


def orbit() -> dict[str, float]:
    raw = yaml.safe_load(ORBIT.read_text(encoding="utf-8"))["reference_orbit"]
    return {k: float(v) for k, v in raw.items() if isinstance(v, int | float)}


def positions(t_ns: Times, epoch: str = EPOCH) -> FloatArray:
    """Earth-fixed positions (n_t, 4, 3) [m] on the study's reference orbit (model above)."""
    o = orbit()
    a, inc = R_EARTH_EQ_M + o["mean_altitude_km"] * 1e3, math.radians(o["mean_inclination_deg"])
    n = math.sqrt(GM_EARTH_M3PS2 / a**3)
    k = J2_EARTH * (R_EARTH_EQ_M / a) ** 2
    s = (t_ns - unix_ns(epoch)) / S
    raan = math.radians(o["raan_deg"]) - 1.5 * n * k * math.cos(inc) * s
    rate = n * (1 + 0.75 * k * (8 * math.cos(inc) ** 2 - 2))
    lag = np.arange(len(LIMITS_PFU)) * SPACING_M / a
    u = (math.radians(o["start_argument_of_latitude_deg"]) + rate * s)[:, None] - lag
    days = (t_ns / S - 946_728_000.0) / 86_400.0  # since J2000 (UT1 taken as UTC)
    lon = raan - np.radians((280.46061837 + 360.98564736629 * days) % 360.0)
    c, d = np.cos(lon)[:, None], np.sin(lon)[:, None]
    x, y, z = np.cos(u), np.sin(u) * math.cos(inc), np.sin(u) * math.sin(inc)
    out: FloatArray = a * np.stack([x * c - y * d, x * d + y * c, z], axis=-1)
    return out


def lat_lon(r: FloatArray) -> tuple[FloatArray, FloatArray]:
    rho = np.linalg.norm(r, axis=-1)
    return np.degrees(np.arcsin(r[..., 2] / rho)), np.degrees(np.arctan2(r[..., 1], r[..., 0]))


def protect(
    t_ns: Times, flux: FloatArray, dst: FloatArray, r: FloatArray
) -> list[list[tuple[int, str]]]:
    """Per spacecraft: (time, new mode) from the recorded supervisor at its defaults. ``r``
    covers ``t_ns`` and the access horizon after it."""
    n = len(t_ns)
    axis = dipole_axis(decimal_year(utc(int(t_ns[0]))))
    ahead = forward_window_max(invariant_latitude_deg(r, axis), HORIZON_S // STEP_S + 1)[:n]
    model = CutoffModel()
    edge = np.empty(n)
    for x in np.unique(dst[np.isfinite(dst)]):
        edge[dst == x] = model.cutoff_deg(float(x))
    edge[~np.isfinite(dst)] = model.cutoff_deg(None)
    orb = np.maximum(-dst, 0.0) / ORBITAL_TOLERANCE_NT
    out = []
    for j, limit in enumerate(LIMITS_PFU):
        sup = Supervisor(SupervisorSettings())
        rad = np.where(np.isfinite(flux) & (ahead[:, j] < edge), 0.0, flux / limit)
        for i in range(n):
            sup.update(
                int(t_ns[i]),
                battery_fraction=0.9,
                critical_flags=(),
                forecast_enabled=True,
                risks={
                    "radiation": None if math.isnan(rad[i]) else float(rad[i]),
                    "navcomms": 0.0,
                    "orbital": None if math.isnan(orb[i]) else float(orb[i]),
                },
            )
        out.append([(int(t_ns[0]), NOMINAL), *[(h[0], h[2]) for h in sup.history]])
    return out


def zone_boundary(cutoff_deg: float, year: float) -> dict[str, list[list[float]]]:
    """Latitude at the orbit's altitude where the invariant latitude reaches the cutoff, per
    hemisphere, as [longitude, latitude] pairs."""
    a = R_EARTH_EQ_M + orbit()["mean_altitude_km"] * 1e3
    lats = np.radians(np.linspace(0.0, 90.0, 901))
    axis = dipole_axis(year)
    out: dict[str, list[list[float]]] = {}
    for name, sign in (("north", 1.0), ("south", -1.0)):
        line = []
        for lon in range(-180, 181, 4):
            p = math.radians(lon)
            r = np.stack(
                [np.cos(lats) * math.cos(p), np.cos(lats) * math.sin(p), sign * np.sin(lats)],
                axis=-1,
            )
            below = np.nonzero(invariant_latitude_deg(a * r, axis) < cutoff_deg)[0]
            edge = lats[min(int(below[-1]) + 1, len(lats) - 1)] if len(below) else 0.0
            line.append([float(lon), round(sign * float(np.degrees(edge)), 1)])
        out[name] = line
    return out


def build(flux: Feed, dst: Feed, now_ns: int, source: str, replayed: bool) -> dict[str, Any]:
    """Everything the page shows, as plain JSON."""
    t0 = max(int(flux.available_ns[0]), int(dst.available_ns[0]))  # both feeds have begun
    t = np.arange(t0, now_ns + 1, STEP_S * S, dtype=np.int64)
    if len(t) < 2:
        raise ValueError("no data before the requested time")
    f, d = flux.at(t), dst.at(t)
    r = positions(np.arange(t0, now_ns + (HORIZON_S + STEP_S) * S, STEP_S * S, dtype=np.int64))
    modes = protect(t, f, d, r)
    seen = flux.available_ns <= now_ns
    valid = seen & np.isfinite(flux.value)
    last = iso(int(flux.available_ns[valid][-1]) - FLUX_LATENCY) if valid.any() else None
    peak = float(np.max(flux.value[valid])) if valid.any() else None
    lat, lon = lat_lon(r[len(t) - 1 :: 6, 0])
    dst_now = None if math.isnan(d[-1]) else float(d[-1])
    cutoff = CutoffModel().cutoff_deg(dst_now)
    points = zip(flux.available_ns[seen], flux.value[seen], strict=True)
    return {
        "now": iso(now_ns),
        "source": source,
        "stale_min": STALE_MIN,
        "replay": replayed,
        "last_record": last,
        "flux_now": None if math.isnan(f[-1]) else float(f[-1]),
        "dst_now": dst_now,
        "peak": peak,
        "candidate": peak is not None and peak >= CANDIDATE_PFU,
        "limits": list(LIMITS_PFU),
        "modes": [[[a // S, b] for a, b in m] for m in modes],
        "flux": [
            [int(a - FLUX_LATENCY) // S, None if math.isnan(b) else round(float(b), 3)]
            for a, b in points
        ],
        "track": [[round(float(a), 1), round(float(b), 1)] for a, b in zip(lon, lat, strict=True)],
        "zone": zone_boundary(cutoff, decimal_year(utc(now_ns))),
        "land": [p[0] for p in json.loads(LAND.read_text())["polygons"]],
    }


def browser_model() -> dict[str, Any]:
    """Every constant that ``storm_rules.js`` needs, from the code that ``build`` uses."""
    o, cut = orbit(), CutoffModel()
    seconds = {
        k.removesuffix("_ns"): v // S if k.endswith("_ns") else v
        for k, v in asdict(SupervisorSettings()).items()
        if v is not None  # an option that is off (DL-266)
    }
    return {
        "feeds": [BASE + PROTONS, BASE + DST],
        "stale_min": STALE_MIN,
        "step": STEP_S,
        "horizon": HORIZON_S,
        "limits": list(LIMITS_PFU),
        "latency": {"flux": FLUX_LATENCY // S, "dst": DST_LATENCY // S},
        "max_age": {k: v // S for k, v in MAX_AGE.items()},
        "candidate_pfu": CANDIDATE_PFU,
        "orbital_tolerance_nt": ORBITAL_TOLERANCE_NT,
        "supervisor": seconds,
        "cutoff": {
            "quiet": cut.quiet_deg,
            "slope": cut.slope_deg_per_nt,
            "max_shift": cut.max_shift_deg,
        },
        "igrf": {"nt": IGRF14_DIPOLE_NT[2025.0], "per_year": IGRF14_SV_2025_NTPYR},
        "epoch": unix_ns(EPOCH) // S,
        "spacing_m": SPACING_M,
        "orbit": {
            "altitude_km": o["mean_altitude_km"],
            "inclination_deg": o["mean_inclination_deg"],
            "raan_deg": o["raan_deg"],
            "arg_latitude_deg": o["start_argument_of_latitude_deg"],
        },
        "gm": GM_EARTH_M3PS2,
        "j2": J2_EARTH,
        "r_earth": R_EARTH_EQ_M,
        "r_ref": R_REF_M,
    }


def _script(value: Any) -> str:
    """JSON that is safe inside a script element."""
    return json.dumps(value, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")


def page(data: dict[str, Any], refresh_s: int | None, in_browser: bool = False) -> str:
    """The page. With ``in_browser`` it loads the feeds itself and ``data`` is the fallback."""
    meta = f'<meta http-equiv="refresh" content="{refresh_s}">' if refresh_s else ""
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("<!--REFRESH-->", meta).replace("/*DATA*/null", _script(data))
    if in_browser:
        html = html.replace("/*MODEL*/null", _script(browser_model()))
    return html.replace("/*RULES*/", RULES.read_text(encoding="utf-8") if in_browser else "")


def live() -> dict[str, Any]:
    protons, dst = fetch(PROTONS), fetch(DST)
    try:
        flux, sat = parse_protons(protons)
        index = parse_dst(dst)
    except (ValueError, KeyError, TypeError) as e:
        raise FeedError(repr(e)) from e
    return build(flux, index, int(time.time()) * S, f"GOES-{sat}", False)


def site(out: Path) -> None:
    """The public site: the live page and one replay, linked to each other."""
    name, at, file = SITE_REPLAY
    now = live()  # first: without it nothing is written
    past = build(*replay(name), unix_ns(at), "GOES-18", True)
    now["link"] = [file, "See how the satellites reacted to the March 2024 storm"]
    past["link"] = ["./", "See the conditions now"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page(now, None, True), encoding="utf-8")
    (out / file).write_text(page(past, None), encoding="utf-8")
    shutil.copyfile(PREVIEW, out / PREVIEW.name)


def serve(port: int, every_s: int) -> None:
    """Local only (127.0.0.1). A failed update keeps the last page, which shows its age."""
    state: dict[str, Any] = {"at": -math.inf, "html": None}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path not in ("/", "/index.html"):
                self.send_error(404)
                return
            if time.monotonic() - state["at"] >= every_s - 5:
                state["at"] = time.monotonic()
                try:
                    state["html"] = page(live(), every_s)
                except Exception as e:
                    print(f"update failed: {e}", file=sys.stderr, flush=True)
            if state["html"] is None:
                state["at"] = -math.inf
                self.send_error(503, "NOAA data not available, try again shortly")
                return
            body = state["html"].encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            pass

    with http.server.HTTPServer(("127.0.0.1", port), Handler) as srv:
        print(f"Storm watch: http://localhost:{port}  (Ctrl+C stops it)", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("stopped")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--out", type=Path, help="write one page here")
    what.add_argument("--site", type=Path, help="write the public site to this directory")
    what.add_argument("--serve", action="store_true", help="serve the page on this computer")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--replay", help="use a committed storm series, e.g. mar23_2024")
    ap.add_argument("--at", help="with --replay: the time shown as now (UTC, ISO)")
    args = ap.parse_args()
    if bool(args.replay) != bool(args.at) or (args.replay and not args.out):
        ap.error("--replay and --at go together, with --out")
    if args.serve:
        serve(args.port, 300)
        return
    if args.site:
        try:
            site(args.site)
        except FeedError as e:
            print(f"NOAA data not available: {e}", file=sys.stderr)
            sys.exit(NO_DATA)
        return
    data = build(*replay(args.replay), unix_ns(args.at), "GOES-18", True) if args.replay else live()
    args.out.write_text(page(data, None), encoding="utf-8")
    keys = ("now", "last_record", "flux_now", "dst_now", "peak", "candidate")
    print(json.dumps({k: data[k] for k in keys} | {"modes": [m[-1][1] for m in data["modes"]]}))


if __name__ == "__main__":
    main()
