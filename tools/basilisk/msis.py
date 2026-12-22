"""Basilisk NRLMSISE-00 densities at given points (DL-146 item 9).

Runs in the separate Basilisk environment and never imports astramesh. Reads
``<dir>/msis_points.npz`` written by ``scripts/experiments/msis_basilisk.py points``:

* ``window``: window index per point; ``epoch``: per window (year, month, day, h, m, s);
* ``t_s``: seconds since the window's epoch (increasing within a window);
* ``r_m``: planet-fixed positions (n, 3); the planet frame is given as the inertial one
  (identity rotation), so no frame conversion happens here;
* ``sw``: the 23 space-weather inputs per point in Basilisk's order (ap_24_0, ap_3_0,
  ap_3_-3 ... ap_3_-57, f107_1944_0, f107_24_-24);
* ``planet_radius_m``: the radius Basilisk uses for altitude.

Writes ``<dir>/basilisk_msis.npz`` with ``rho`` (kg m^-3) per point.

    uv run --locked --project tools/basilisk python tools/basilisk/msis.py <dir>
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from Basilisk.architecture import messaging
from Basilisk.simulation import msisAtmosphere

N_SW = 23


def densities(t_s: np.ndarray, r_m: np.ndarray, sw: np.ndarray, epoch: np.ndarray,
              radius_m: float) -> np.ndarray:  # fmt: skip
    m = msisAtmosphere.MsisAtmosphere()
    m.ModelTag = "msis"
    m.planetRadius = radius_m
    planet = messaging.SpicePlanetStateMsgPayload()
    planet.PositionVector = [0.0, 0.0, 0.0]
    planet.J20002Pfix = np.eye(3).tolist()
    planet_msg = messaging.SpicePlanetStateMsg().write(planet)
    m.planetPosInMsg.subscribeTo(planet_msg)
    ep = messaging.EpochMsgPayload()
    ep.year, ep.month, ep.day, ep.hours, ep.minutes = (int(x) for x in epoch[:5])
    ep.seconds = float(epoch[5])
    epoch_msg = messaging.EpochMsg().write(ep)
    m.epochInMsg.subscribeTo(epoch_msg)
    sw_msgs = []
    for i in range(N_SW):
        p = messaging.SwDataMsgPayload()
        p.dataValue = float(sw[0, i])
        msg = messaging.SwDataMsg().write(p)
        m.swDataInMsgs[i].subscribeTo(msg)
        sw_msgs.append(msg)
    sc = messaging.SCStatesMsgPayload()
    sc.r_BN_N = r_m[0].tolist()
    sc_msg = messaging.SCStatesMsg().write(sc)
    m.addSpacecraftToModel(sc_msg)
    m.Reset(0)
    out = np.empty(len(t_s))
    for k, t in enumerate(t_s):
        t_ns = round(float(t) * 1e9)
        sc.r_BN_N = r_m[k].tolist()
        sc_msg.write(sc, t_ns)
        for i in range(N_SW):
            p = messaging.SwDataMsgPayload()
            p.dataValue = float(sw[k, i])
            sw_msgs[i].write(p, t_ns)
        m.UpdateState(t_ns)
        out[k] = m.envOutMsgs[0].read().neutralDensity
    return out


def main() -> int:
    folder = Path(sys.argv[1])
    d = np.load(folder / "msis_points.npz")
    rho = np.empty(len(d["t_s"]))
    for w in np.unique(d["window"]):
        sel = np.flatnonzero(d["window"] == w)
        rho[sel] = densities(d["t_s"][sel], d["r_m"][sel], d["sw"][sel], d["epoch"][w],
                             float(d["planet_radius_m"]))  # fmt: skip
    np.savez(folder / "basilisk_msis.npz", rho=rho)
    print(f"{len(rho)} points, {len(np.unique(d['window']))} windows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
