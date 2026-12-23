# IERS data refresh: runbook

> **Status:** prepared 2026-12-22, not executed; the refresh is blocked (step 1) · **Decisions:** [DL-021](DECISION_LOG.md), [DL-134 (A)](DECISION_LOG.md), [DL-136](DECISION_LOG.md), [DL-137](DECISION_LOG.md) · Line numbers refer to commit `4e39642`

AstraMesh takes Earth-orientation and leap-second data only from the locked `astropy-iers-data` package. The locked leap-second table expires on **2027-06-28**. From that date Astropy warns, and `filterwarnings = ["error"]` (`pyproject.toml:97`) turns the warning into test failures. The refresh must be done before then.

| Date | What happens |
|---|---|
| 2027-01-12 | Next check for a usable release (DL-146, `docs/DECISION_LOG.md:154`). IERS Bulletin C 73 is due in early January 2027 (DL-134, `docs/DECISION_LOG.md:142`) |
| 2027-06-28 | The locked leap-second table expires: deadline (DL-021, `docs/DECISION_LOG.md:29`) |
| 2027-10-29 | The locked Earth-orientation table ends; later epochs are refused (`src/astramesh/dynamics/timescales.py:81`) |

A refresh before a release carries a later leap-second expiry would change the data version without moving the deadline, so it is not done (DL-134 (A)).

## 1. Check whether it is unblocked

```
uv run python scripts/data/check_iers_release.py
```

Exit status 0 means the newest PyPI release expires later than the locked one: go on. Exit status 3 means it is still blocked: stop, and note the date and version checked in `docs/ROADMAP.md:81`. The script downloads the wheel to a temporary folder and only reads its data files.

On 2026-12-22 it was **blocked**: the locked 0.2026.11.2.0.34.55 and the newest 0.2026.12.21.0.35.56 both expire on 2027-06-28.

Note the printed table end of the new release; step 3 needs it. If the printed TAI−UTC value has changed, a leap second has been announced: stop and raise it with the owner, because recorded comparisons then need more than this runbook.

## 2. Bump that package only

Start from a clean `main` with CI passing. Before changing anything, run step 5 once and confirm that both reruns match. Any difference found after the bump is then due to the data, not to the machine or to code merged in between.

```
uv lock --upgrade-package "astropy-iers-data==<version from step 1>"
git diff uv.lock        # only the astropy-iers-data entry may change (uv.lock:189-195)
uv sync --locked
```

Use uv 0.13.9, the version CI pins (`.github/workflows/ci.yml:32`), so the lockfile is not rewritten in another format. `astropy` and `pyerfa` must not move.

## 3. Edit the tests and comments that name dates of the old table

| Where | Now | Change to |
|---|---|---|
| `tests/unit/test_timescales.py:74` (`test_time_outside_bundled_iers_table_raises`) | `datetime(2027, 11, 15)` | a date after the new table end |
| `tests/unit/test_timescales.py:82` (`test_earth_fixed_transform_refuses_uncovered_time`) | `datetime(2027, 11, 15)` | the same date |
| `tests/unit/test_timescales.py:70` (comment) | "ends 2027-10-29 for this lock" | the new table end |
| `tests/unit/test_iers_age.py:32` (docstring) | "2026-10-23 for this lock" | the new first predicted day |
| `tests/unit/test_iers_age.py:60` (comment) | "2027-02-20 for this lock" | the new first predicted day + 120 days |

The two test dates are required: the new table will cover 2027-11-15, so both tests would fail. The rest are comments. `test_iers_age.py` computes its dates from the table and needs no other change.

## 4. Run the checks

```
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest
```

Run them locally, not only in CI: nine data-dependent tests skip in CI (`docs/REPORT.md` §9). `tests/unit/test_iers_age.py:48` confirms that the bundled leap-second table, not ERFA's built-in one, is loaded.

The pinned digests are the strongest check. All use the 2025-06-01 epoch, which had final values already in the locked table, so they should **not** change:

| Test file | Pinned values |
|---|---|
| `tests/regression/test_formation_baseline.py` | `:21-22` |
| `tests/regression/test_mission_geometry_baseline.py` | `:20-23` |
| `tests/regression/test_agent_network_baseline.py` | `:19-21` |
| `tests/regression/test_nominal_ops_baseline.py` | `:20`, `:40`, `:63` |
| `tests/regression/test_fault_baselines.py` | `:19`, `:39`, `:61` |

`test_toy_golden.py` and `test_two_body_determinism.py` pin digests too, but use no Earth-orientation data, so they say nothing about the refresh.

**If a digest changes:** do not re-pin it to make the suite pass. Find out which values changed (a revision of already-final IERS values is the only expected cause), record the size of the effect in the decision log, and let the owner decide (DL-134 (A)).

## 5. Rerun two recorded configurations

DL-134 (A) names S00 24 h seed 1 under B3 + timeout, and one held-out storm run under B4. It leaves the storm open; this runbook uses **20260117** (baseline arm, seed 1), the latest epoch among the recorded held-out runs and so the one whose IERS values had least time to settle.

- Recorded rows: `docs/results/fault_comparison.csv` (`S00,cbba_b3_timeout,1`) and `docs/results/heldout_runs.csv` (`20260117,rule_b4,baseline,1`).
- The configurations come from the scripts that recorded them: `scripts/experiments/fault_comparison.py:128` and `scripts/experiments/heldout_comparison.py:117`.
- Do not run those scripts themselves: by default `fault_comparison.py` writes into `docs/results`.

This writes nothing and compares every recorded column except wall time (and `retention`, which needs the whole series):

```
uv run python - <<'PY'
import csv, sys
sys.path.insert(0, "scripts/experiments")
import fault_comparison, heldout_comparison

runs = [
    ("docs/results/fault_comparison.csv", ("scenario", "method", "seed"),
     fault_comparison.run_one(("S00", "cbba_b3_timeout", 1, 24.0))),
    ("docs/results/heldout_runs.csv", ("storm", "planner", "arm", "seed"),
     heldout_comparison.run_one(("20260117", "rule_b4", "baseline", 1))),
]
for path, key, new in runs:
    with open(path, newline="") as f:
        old = next(r for r in csv.DictReader(f) if all(r[k] == str(new[k]) for k in key))
    diff = {k: (old[k], str(v)) for k, v in new.items() if k != "wall_s" and old[k] != str(v)}
    print(path, "identical" if not diff else diff)
PY
```

It takes about 5 min and 0.4 GB. Run on 2026-12-22 with the locked data, both were `identical` (an unrecorded check of this command). Before the bump, both must be `identical` again. After it, `identical` is expected. `config_hash` must match in any case, because the data version is not part of the configuration. Report any other difference as a data-version effect, with its size; never overwrite the recorded results.

## 6. Record it

| Where | Edit |
|---|---|
| `docs/DECISION_LOG.md` | New entry: old and new version, new expiry and table end, digests, both reruns. Set DL-021 (`:29`) to closed, with the new expiry as the next deadline |
| `docs/NUMERICAL_MISSION_DESIGN.md:149` | Keep the recorded data version (the errors on that page were measured with it); add a dated note with the new one. Replace it only if the acceptance checks are rerun |
| `docs/ROADMAP.md:67`, `:81` | Status of maintenance row A and follow-up 1 |
| `CHANGELOG.md` | Entry in the new release |
| This page | Status line, and the dates for the next refresh |

Leave `docs/DECISION_LOG.md:28` (DL-020) and `docs/results/GATE_P6.md:109` as they are: they are historical. Run manifests need no change, since they record the installed version (`src/astramesh/evaluation/manifest.py:28`).

## 7. Release

A patch release, after the owner approves the entry. The v2.0.3 release commit (`2a238c6`) shows the files: `CHANGELOG.md`, `README.md`, `docs/DECISION_LOG.md`, `docs/ROADMAP.md`, `pyproject.toml` and the project's own entry in `uv.lock`. The tag and GitHub release follow a passing CI run (DL-139, `docs/DECISION_LOG.md:147`).
