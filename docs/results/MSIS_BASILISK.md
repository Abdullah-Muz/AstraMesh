# Storm-time density: NRLMSIS 2.0 against Basilisk's NRLMSISE-00

> **Status:** recorded 2026-12-22 from clean commit `19153f7` (`git_dirty: false`; 9 windows of 8 days, 103 680 points). Design DL-146 (9). Closes the storm-time density item left open in [`GATE_P6.md`](GATE_P6.md) and [`BASILISK_COMPARISON.md`](BASILISK_COMPARISON.md). **A model-to-model comparison: no measured density is used, so it does not say which model is right.**

## Setup

- **Points:** every 60 s along a circular 525 km, 97.5° track, over nine recorded storm windows. The track sets where density is sampled; it is not a dynamics result. DL-146 planned sc00's own orbit; the script uses this synthetic track instead (no precession).
- **The windows were chosen for proton storms, not geomagnetic ones:** 76 % of the points fall on days with Ap < 15, and 11 % (three windows) on days with Ap ≥ 50. Windows from 2025 – 2026 are left out because the pinned OMNI2 drivers cover 2023 – 2024.
- **Drivers:** the same OMNI2 hourly drivers (DS-10) for every model.
- **Three comparisons:**
  - **Implementation:** Basilisk's `msisAtmosphere` against pymsis, both NRLMSISE-00. Tolerance stated before the run: median and 95th-percentile absolute relative difference ≤ 1 %.
  - **Model** (reported only): NRLMSIS 2.0 / NRLMSISE-00.
  - **Altitude convention** (reported only): NRLMSIS 2.0 at geodetic WGS 84 height, as AstraMesh runs it, / NRLMSIS 2.0 at the spherical altitude.
- **Spherical altitude:** Basilisk uses \|r\| minus the equatorial radius. The first two comparisons use that convention throughout. It was identified in an unrecorded 40-point probe before the run.
- **Reproduce:** the three commands in the docstring of `scripts/experiments/msis_basilisk.py`.
  - Files: [`msis_basilisk.csv`](msis_basilisk.csv), [`msis_basilisk_meta.json`](msis_basilisk_meta.json).

## Results

**The tolerance held.** Over all points the absolute relative difference between the two NRLMSISE-00 implementations has median 1.0 × 10⁻⁶, 95th percentile 7.8 × 10⁻⁶ and maximum 1.6 × 10⁻⁵.

Ratios are medians with [5th, 95th percentile] over the points of a window. These are ranges over points, not confidence intervals.

| Window | Max daily Ap | Impl. median | Impl. p95 | NRLMSIS 2.0 / NRLMSISE-00 | Geodetic / spherical |
|---|---|---|---|---|---|
| jul18_2023 | 21 | 1.0e-06 | 9.0e-06 | 0.828 [0.820, 0.857] | 0.857 [0.739, 0.998] |
| jul29_2023 | 12 | 1.1e-06 | 9.1e-06 | 0.830 [0.823, 0.852] | 0.854 [0.733, 0.998] |
| jan29_2024 | 7 | 1.1e-06 | 7.9e-06 | 0.937 [0.927, 0.953] | 0.847 [0.720, 0.998] |
| feb2024_tuning | 14 | 1.1e-06 | 7.2e-06 | 0.951 [0.942, 0.970] | 0.855 [0.735, 0.998] |
| mar23_2024 | 68 | 1.0e-06 | 6.7e-06 | 0.974 [0.955, 0.992] | 0.861 [0.753, 0.998] |
| may2024_s11 | 271 | 9.7e-07 | 7.6e-06 | 0.921 [0.873, 0.951] | 0.870 [0.758, 0.998] |
| heldout_20240606 | 29 | 1.0e-06 | 9.3e-06 | 0.861 [0.847, 0.881] | 0.861 [0.739, 0.998] |
| heldout_20241007 | 116 | 1.0e-06 | 5.9e-06 | 0.853 [0.818, 0.874] | 0.871 [0.769, 0.998] |
| heldout_20241025 | 16 | 1.0e-06 | 6.3e-06 | 0.867 [0.846, 0.889] | 0.869 [0.763, 0.998] |
| all | 271 | 1.0e-06 | 7.8e-06 | 0.873 [0.824, 0.976] | 0.861 [0.742, 0.998] |

By daily Ap, all windows pooled:

| Daily Ap | Points | NRLMSIS 2.0 / NRLMSISE-00 | Range |
|---|---|---|---|
| all | 103 680 | 0.873 [0.824, 0.976] | 0.767 – 1.006 |
| Ap<15 | 79 200 | 0.874 [0.824, 0.975] | 0.818 – 1.006 |
| 15<=Ap<50 | 12 960 | 0.871 [0.824, 0.980] | 0.818 – 0.999 |
| Ap>=50 | 11 520 | 0.859 [0.816, 0.967] | 0.767 – 0.981 |

## Reading

- **Basilisk's NRLMSISE-00 and pymsis's agree** far inside the tolerance at every point, storm days included.
- **NRLMSIS 2.0 is usually the thinner atmosphere here:** 13 % lower at the median, and up to 23 % lower at single points. The gap varies more between windows than between Ap classes.
- **The altitude convention matters as much as the model.** Evaluating at geodetic height instead of spherical altitude lowers density by 14 % at the median. The two altitudes are equal at the equator and differ most at the poles, where the Earth's surface is about 21 km closer to its centre. A drag comparison between the two tools must fix this convention first.

## Limits

- One altitude and one inclination. All windows are from 2023 – 2024.
- The Ap classes mix windows, so a class difference is not a pure Ap effect.
- No drag, drift or manoeuvre result was rerun with NRLMSISE-00.
