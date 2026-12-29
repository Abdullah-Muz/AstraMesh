"""Invariant latitude in the full magnetic field, looked up from a grid at one height (DL-224).

``geomagnetic.invariant_latitude_deg`` uses a centred tilted dipole. The paper behind the cutoff's
constants (R08) uses the full IGRF. Here L is computed as in ``radiation_belt``, from the weakest
field on the line through each point of a grid, and cos^2(Lambda) = 1 / L. The storm-time field of
the magnetosphere is not included.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from astramesh.dynamics.radiation_belt import Field, bilinear, geodetic, position_km

Floats = npt.NDArray[np.float64]

#: beyond this shell (invariant latitude 74.5 deg) a value is only a lower bound; the edge for
#: storm protons is never that far poleward
FAR_L = 14.0
LAT0_DEG, DLAT_DEG, DLON_DEG = 20.0, 1.0, 5.0
STEP_KM = 300.0


def latitude(l_shell: Floats) -> Floats:
    """Invariant latitude [deg] of a shell."""
    return np.asarray(np.degrees(np.arccos(np.sqrt(np.clip(1 / l_shell, 0, 1)))))


@dataclass(frozen=True)
class FieldLatitude:
    """Grids by latitude (20 to 90 deg, held constant nearer the equator) and longitude."""

    north: Floats
    south: Floats

    @classmethod
    def build(cls, field: Field, height_km: float) -> FieldLatitude:
        lat = np.arange(LAT0_DEG, 90.0 + DLAT_DEG / 2, DLAT_DEG)
        lon = np.arange(-180.0, 180.0 + DLON_DEG / 2, DLON_DEG)
        la, lo = np.meshgrid(lat, lon, indexing="ij")
        out = []
        for sign in (1.0, -1.0):
            at = position_km(sign * la.ravel(), lo.ravel(), height_km)
            _, ell = field.b_and_l(at, STEP_KM, FAR_L)
            out.append(latitude(ell).reshape(la.shape))
        return cls(*out)

    def at(self, lat_deg: Floats, lon_deg: Floats) -> Floats:
        """Unsigned invariant latitude [deg]."""
        lon = (lon_deg + 180.0) % 360.0 - 180.0
        g = (LAT0_DEG, DLAT_DEG, -180.0, DLON_DEG, np.abs(lat_deg), lon)
        return np.where(lat_deg >= 0, bilinear(self.north, *g), bilinear(self.south, *g))


def track_latitude(field: Field, r_itrs_m: Floats) -> Floats:
    """Along Earth-fixed tracks (..., 3) [m] of nearly circular orbits, at their mean height."""
    lat, lon, height = geodetic(r_itrs_m / 1e3)
    return FieldLatitude.build(field, float(height.mean())).at(lat, lon)
