# What if the magnetic reading fails?

> **Status:** recorded 2026-12-25 from clean commit `0ae6185` (`git_dirty: false`). Design and marks DL-187, one correction DL-188, outcome DL-189. **By the marks set before the run: per-pass protection stays better than the baseline in every case tested. It adds unprotected danger, in the model, only when the reading is an hour or more late or stuck at an old value. Without any reading it adds none.** Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

## Question

Protection only around the dangerous passes ([`PAST_STORMS.md`](PAST_STORMS.md)) places the edge of the danger zone from a magnetic index, SYM-H. Every run so far had that reading right and 10 – 15 min old. What happens when it is late, stuck, missing or wrong?

## Method

The project's own supervisor is replayed on the 49 past storms, as in [`SHUTDOWN_CEILING.md`](SHUTDOWN_CEILING.md), and only the magnetic reading fails. With the right reading the replay has the recorded protected, hazard and unprotected seconds on all 49 storms. No planner runs: science kept is the best assignment for the shutdowns, 0.913 with the right reading, where the full simulation gave 0.910.

**Marks, set before the run, for each case**

- **S:** no spacecraft on any storm has more unprotected danger than with the right reading.
- **M:** the mark of [`POLAR_CHECK.md`](POLAR_CHECK.md), applied to what polar satellites measured on 44 of the storms.
- **W:** the 95 % interval of the science kept, minus the baseline's 0.851, lies above 0.

**Repair tested with it:** the margin grows with the age of the reading, from 5° up to 15 min to 12.3° at 180 min. The steps are the largest moves of the modelled edge on 14 storms studied before these 49.

## Result

M and W hold in every case. The lowest end of any W interval is +0.043.

| Magnetic reading | Science kept | Protected, spacecraft-hours per storm | More unprotected danger (S) | Measured at or above 50 pfu where work is allowed |
|---|---|---|---|---|
| Right, 10 – 15 min old (as recorded) | 0.913 | 76 | none | 176 s |
| 15 min later | 0.913 | 76 | none | 336 s |
| 30 min later | 0.913 | 76 | none | 416 s |
| 60 min later | 0.913 | 76 | 1 storm, at most 50 s | 480 s |
| 120 min later | 0.913 | 76 | 3 storms, at most 40 s | 896 s |
| Hourly means, after the hour | 0.913 | 76 | none | 416 s |
| Hourly means, one hour later still | 0.913 | 76 | 2 storms, at most 30 s | 944 s |
| **No reading at all** | 0.911 | 103 | none | 0 s |
| 25 nT too weak | 0.915 | 74 | none | 432 s |
| 50 nT too weak | 0.916 | 73 | none | 640 s |
| 75 nT too weak | 0.916 | 72 | none | 1008 s |
| 100 nT too weak | 0.917 | 72 | none | 1392 s |
| 150 nT too weak | 0.917 | 71 | none | 2608 s |
| Half of the true value | 0.915 | 73 | none | 384 s |
| 50 nT too strong | 0.911 | 81 | none | 32 s |
| 120 min later, margin widened with age | 0.911 | 91 | none | 0 s |
| Hourly, one hour later, margin widened | 0.911 | 91 | none | 0 s |

The last column is out of 1 150 h measured. The other four cases with the wider margin also pass S, with 0 – 16 s measured. The baseline does not use the reading; it protects for 172 spacecraft-hours per storm.

**Outages of 6 h**, starting at every 10 min of each run; 17,356 of them meet danger:

| During the outage | Outages with more unprotected danger | Worst |
|---|---|---|
| Reading stuck at its last value | 67, on 5 storms | 490 s |
| Reading absent | 0 | – |
| Stuck, with the margin widened by age | 0 | – |

1. **Losing the reading is safe.** The supervisor then assumes the largest shift of the edge. That costs 0.003 of the science here and 36 % more protected time, and still keeps +0.060 [+0.043, +0.076] over the baseline.
2. **An old value that looks current is the failure to guard against.** It is rare (0.4 % of the outages with danger) but the worst case is 490 s. Knowing the age of the reading and widening the margin removes it.
3. **Hourly data is enough by these marks.** That is the kind of reading that the public storm watch uses. One hour later still, it adds at most 30 s on two storms.
4. **Readings that are too weak pass S, but use up the reserve.** Danger measured where work is allowed rises from 176 s to 2 608 s at 150 nT, still within the mark.

**Expected beforehand and wrong:** hourly means, half, and 100 nT or more too weak were expected to fail S. The polar passes cross latitudes at 3.1 – 3.6° per minute, so the 120 s guard is worth another 6 – 7° on top of the margin. The other expectations held.

## Limits

- **The small science cost depends on where the targets are.** No observation of this schedule lies between about 45° and 57° invariant latitude, where a wider margin first takes effect. With targets there, protecting for longer would cost more. Read the protected time as well.
- **S takes the access model as truth.** Only M does not, and it covers 44 storms at about 840 km.
- **The proton flux is assumed to arrive.** A radiation feed that fails is another question.
- **One correction after a first run** (DL-188): the outages had been placed before the storms and showed nothing. They were moved, and everything ran again; the other cases gave the same values. The science of an outage is not computed.
- The option and its margin are not changed on these storms; that would be tuning on the test data.
- One formation of four spacecraft, one seed.

## Reproduce

    uv run python scripts/experiments/magnetic_reading.py --out <dir>     # about 70 min, 1 worker

Files: [`magnetic_reading.csv`](magnetic_reading.csv) (per storm and case), [`magnetic_reading_outages.csv`](magnetic_reading_outages.csv), [`magnetic_reading_measured.csv`](magnetic_reading_measured.csv) (polar satellites), [`magnetic_reading_meta.json`](magnetic_reading_meta.json).
