"""The made-up spectra of ``shield_dose`` through NIST's SHIELDOSE-2, as in SpacePy (DL-232).

SpacePy is not a dependency of this project. Run it apart, with the project's Python for the rest:

    uv run python scripts/experiments/shieldose2_reference.py spectra <file.npz>
    uv run --no-project --with spacepy==0.8.0 python \
        scripts/experiments/shieldose2_reference.py shieldose2 <file.npz>
    uv run python scripts/experiments/shieldose2_reference.py compare <file.npz>

The dose is that in silicon at the centre of a solid aluminium sphere, without nuclear reactions.
SHIELDOSE-2 gives half of it.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / "docs" / "results" / "shield_dose_reference.csv"


def main() -> None:
    step, path = sys.argv[1], Path(sys.argv[2])
    if step == "shieldose2":
        import spacepy.irbempy as ib  # type: ignore[import-not-found,unused-ignore]

        z = np.load(path)
        some = np.arange(0, len(z["energy"]), 10)  # it takes at most 301 energies
        dose = []
        for f in z["spectra"]:
            m = ib.Shieldose2()
            m.set_shielding(depths=z["depths"], units="mm")
            m.set_flux(f[some] / f.max(), z["energy"][some], species="p_un")
            m.get_dose(detector=3, nucmeth=1)
            half = np.asarray(m.results["dose_proton_untrapped"])[: len(z["depths"]), 2]
            dose.append(2 * half * f.max())
        np.save(path.with_suffix(".npy"), np.array(dose))
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import shield_dose as sd

    spectra, names = sd.family()
    if step == "spectra":
        np.savez(path, energy=sd.ENERGY, spectra=spectra, depths=np.array(sd.DEPTHS_MM))
        return
    own, ref = sd.terms(spectra)[1], np.load(path.with_suffix(".npy"))
    with OUT.open("w", newline="") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["spectrum", "depth_mm", "shieldose2_rad", "own_rad", "ratio"])
        for i, n in enumerate(names):
            for k, d in enumerate(sd.DEPTHS_MM):
                a, b = ref[i, k], own[i, k]
                wr.writerow([n, f"{d:g}", f"{a:.5g}", f"{b:.5g}", f"{b / a:.4f}"])
    print("largest difference", np.abs(own / ref - 1).max(axis=0).round(4))


if __name__ == "__main__":
    main()
