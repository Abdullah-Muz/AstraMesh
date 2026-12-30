# From proton counts to radiation dose behind aluminium

> **Status:** recorded 2026-12-29 from clean commits `326fb46` (tests of the method) and `46960c5` (doses) (`git_dirty: false`). Design and marks DL-232, outcome DL-233. **The test on published storm spectra is met at all four thicknesses. The comparison with a second instrument, GOES-18, failed behind 2 and 5 mm of aluminium and is met behind 10 and 20 mm. So doses are given for 10 and 20 mm only.** There, per-pass protection adds at most 0.07 % and 0.11 % of a large storm's dose to what arrives with the power on. A typical large storm brings less dose than one ordinary day in the radiation belt over the South Atlantic at the height of these satellites, about 840 km, but not at the 525 km of the simulated formation (point 3). Owner review pending.
>
> *(Added 2026-12-30:)* what this page says about unprotected radiation holds for **protons**. The per-pass rule is not shown to be safe for heavy ions: solar iron behind 10 mm of aluminium or more reaches latitudes where it is open ([`HEAVY_IONS.md`](HEAVY_IONS.md), DL-243).

## Question

[`POWERED_DOSE.md`](POWERED_DOSE.md) counts the protons that a payload meets while powered. Counts are not dose: a proton that barely gets through a shield leaves far more energy than a fast one. What do those counts mean as dose, and does the case for per-pass protection change?

## Method

- **Dose of one proton:** in silicon at the centre of a solid aluminium sphere of 2, 5, 10 or 20 mm. The proton flies straight and slows down steadily, with the ranges and stopping powers of NIST's PSTAR tables. This is how NIST's standard code SHIELDOSE-2 treats protons ([NISTIR 5477](https://nvlpubs.nist.gov/nistpubs/Legacy/IR/nistir5477.pdf)). Nuclear reactions are left out.
- **Dose of counts:** the detectors of the POES and MetOp satellites count protons above about 16, 35 and 70 MeV. The differences give three ranges of energy, and each range gets one fixed weight for each thickness. The weights were chosen on 46 made-up spectra, seen through NOAA's response curves of these detectors.
- **Checked before the marks were set:** the dose of the made-up spectra agrees with SHIELDOSE-2 itself, as built into the SpacePy package, within 7 % at every thickness ([`shield_dose_reference.csv`](shield_dose_reference.csv)).
- **Marks, on data that had no part in the weights:**
  - **R:** on 58 published storm spectra ([Koldobskiy et al., 2021](https://arxiv.org/abs/2101.10234)), in space and as a polar orbit collects them, the weights are right within 10, 20, 30 and 40 % behind 2, 5, 10 and 20 mm, for at least 90 % of the spectra.
  - **G:** over the polar caps in the 14 storms of 2023 – 2026, the dose from the counts agrees with the dose from the 13 energy bands of GOES-18 at the same minutes: the median ratio within a factor of 1.5, and at least 80 % of the storms within a factor of 2.
  - **If a mark fails at a thickness, no dose is given for it.**

## Does the method work?

| Thickness | R: allowed error | spectra within it | largest error | G: median ratio to GOES-18 | storms within a factor of 2 | |
|---|---|---|---|---|---|---|
| 2 mm | 10 % | 100 % | 9.5 % | **0.23** | 5 of 14 | **G failed** |
| 5 mm | 20 % | 100 % | 15 % | **0.52** | 8 of 14 | **G failed** |
| 10 mm | 30 % | 100 % | 25 % | 0.76 | 13 of 14 | both met |
| 20 mm | 40 % | 100 % | 30 % | 0.76 | 9 of 9 | both met |

**Why G failed, found afterwards.** The earlier studies leave out counts of the lowest channel that look like electrons. The filter also drops real protons when a storm has many slow and few fast ones. With all counts kept, the ratio behind 2 mm is 0.82 with 14 of 14 storms within a factor of 2, which would have met the mark. Behind 5 mm it is 0.64 with 13 of 14, still outside. The doses behind 10 and 20 mm do not use the lowest channel, so the filter cannot affect them.

**What this says about earlier pages.** Counts above 16 MeV in [`POWERED_DOSE.md`](POWERED_DOSE.md) are too low in storms of slow protons. Those above 35 and 70 MeV are not affected. In the safety check of recent storms the filtered counts were looked at apart ([`RECENT_STORMS.md`](RECENT_STORMS.md)).

**A third source (added after the result, no mark).** Published spectra exist for 12 events that began in 11 of the large storms. They cover 14 to 24 hours of an event, while the counts cover 8 days, so the counts should give as much or more. They do, within 15 % at 10 mm and 25 % at 20 mm: the ratio lies between 0.85 and 5.4, and between 0.75 and 3.7. In rad, as a polar orbit would collect them:

| Storm window from | Published, 10 mm | From the counts | Ratio | Published, 20 mm | From the counts | Ratio |
|---|---|---|---|---|---|---|
| 1998-08-23 | 0.20 | 0.61 | 3.09 | 0.08 | 0.18 | 2.26 |
| 2000-07-12 | 35.05 | 76.75 | 2.19 | 12.81 | 19.07 | 1.49 |
| 2001-04-08 | 2.64 | 2.57 | 0.97 | 1.44 | 1.27 | 0.88 |
| 2001-11-02 | 11.66 | 62.92 | 5.39 | 3.62 | 13.24 | 3.65 |
| 2001-12-24 | 1.53 | 1.48 | 0.97 | 0.58 | 0.48 | 0.83 |
| 2002-08-22 | 0.80 | 0.85 | 1.07 | 0.34 | 0.32 | 0.94 |
| 2003-10-24 | 38.90 | 71.37 | 1.83 | 10.48 | 17.29 | 1.65 |
| 2003-10-31 | 2.30 | 3.69 | 1.61 | 0.79 | 0.92 | 1.16 |
| 2005-01-14 | 7.35 | 20.79 | 2.83 | 3.89 | 6.26 | 1.61 |
| 2006-12-11 | 3.39 | 2.87 | 0.85 | 1.56 | 1.17 | 0.75 |
| 2012-05-15 | 0.46 | 0.45 | 0.97 | 0.20 | 0.19 | 0.94 |

## Result

Behind 10 and 20 mm, at the satellites' height of about 840 km, in rad in silicon:

| | 10 mm | 20 mm |
|---|---|---|
| Ordinary day in the South Atlantic belt | 1.7 | 1.3 |
| Large storm (peak of 100 pfu or more), median of 44 | 0.73 | 0.18 |
| Large storm, mean | 8.7 | 2.1 |
| Largest, July 2000 | 77 | 19 |
| Smaller storm, mean of 58 | 0.13 | 0.02 |
| Worst year, 2000: all storms studied | 140 | 36 |
| The same year's ordinary belt days, 365 of them | 640 | 480 |

**What arrives with the power on,** 18 large test storms, as a share of their dose (9.3 and 2.2 rad per storm):

| Limit | 10 mm: conventional | per pass adds, at most | 20 mm: conventional | per pass adds, at most |
|---|---|---|---|---|
| 10 pfu | 0.12 % | 0.067 % | 0.16 % | 0.107 % |
| 20 pfu | 0.27 % | 0.059 % | 0.29 % | 0.091 % |
| 40 pfu | 0.48 % | 0.054 % | 0.55 % | 0.082 % |
| 100 pfu | 1.28 % | 0.046 % | 1.64 % | 0.067 % |
| 200 pfu | 3.09 % | 0.036 % | 3.97 % | 0.048 % |

1. **Counting dose instead of protons changes nothing for per pass on large storms.** It adds less than the conventional shutdown itself lets through, at both thicknesses and every limit. This was bound to follow from the counts.
2. **Over the South Atlantic it still needs the wider closed zone.** Without a zone, per pass at 10 pfu would add 6.0 rad per storm behind 10 mm and 4.5 rad behind 20 mm with the power on. Behind 20 mm that is twice the storm itself. With the wider zone it adds nothing.
3. **Behind 10 mm or more, most large storms are not a matter of total dose.** 28 of the 44 bring less than one ordinary belt day behind 10 mm, and 34 of 44 behind 20 mm. Four storms (July and November 2000, November 2001, October 2003) bring 70 % of the dose of all 44. *(Corrected 2026-12-30, DL-239:)* **this comparison holds for about 840 km only.** At the 525 km of the simulated formation the belt map gives a tenth of the belt's protons, and a published growth with height about a third ([`PROTON_UPSETS.md`](PROTON_UPSETS.md)). A belt day is then about 0.2 to 0.5 rad behind 10 mm, and the median large storm brings as much as about 1 to 4 of them. With the belt map only 13 or 14 of the 44 storms stay below one.
4. **In the worst year the storms add about a fifth** to the belt's dose behind 10 mm, and less than a tenth behind 20 mm.
5. **Small storms** bring little, but the added share is less certain: up to 2.5 % and 4.8 % at 10 pfu, mostly noise, as in [`POWERED_DOSE.md`](POWERED_DOSE.md).

**Expected beforehand:** R met, which holds. G met at 2 to 10 mm and open at 20 mm, which is **wrong**: it failed at the two thin shields and is met at 20 mm.

## What this means for a user

- **Total dose is a weak reason to switch off** for a payload behind 10 mm or more at about 840 km. Switching off keeps no proton out, and the belt brings more in a year than the storms do. The reasons that remain are upsets and noise from single particles while powered, which this page does not measure.
- **Behind a thin shield nothing is claimed here.** Storm protons are mostly slow, so a storm weighs more there.

## Limits

- **A point inside a sphere of one metal.** A real part sits in a box with walls of different thickness, and the thinnest wall counts most.
- **The doses are likely a little low.** Against GOES-18 they are about a quarter lower in the median, which is within the mark but on one side.
- **Accuracy:** a factor of 1.5 for a typical storm and 2 for a single one is what was tested. The weights alone are off by up to 25 and 30 % on real spectra.
- **The belt's dose is rougher than a storm's.** Its protons do not come evenly from all sides as assumed, and no mark tested it. It is for about 840 km; at the formation's 525 km the belt is weaker.
- **No electrons, no neutrons, no heavy ions,** and no single-event effects. Electrons matter behind thin shields.
- **Total dose only.** Whether a part is harmed more while powered depends on the part.
- **Storms studied, not all storms:** the year's sum leaves out events that were not in the set.

## Reproduce

    uv run python scripts/experiments/shield_dose.py --fetch
    uv run python scripts/experiments/shield_dose.py --out <dir> --weights
    uv run python scripts/experiments/shield_dose.py --out <dir> --goes --workers 4
    uv run python scripts/experiments/shield_dose.py --out <dir> --dose

The comparison with SHIELDOSE-2 is in `scripts/experiments/shieldose2_reference.py`. The satellite files are those of DL-228. The tables of NIST and NOAA are fetched and are not in the repository.

Files: [`shield_dose_published.csv`](shield_dose_published.csv) (R), [`shield_dose_goes.csv`](shield_dose_goes.csv) (G), [`shield_dose_storms.csv`](shield_dose_storms.csv) (doses by storm, satellite and limit), [`shield_dose_events.csv`](shield_dose_events.csv), [`shield_dose_reference.csv`](shield_dose_reference.csv), the first three with a `_meta.json`. `tests/unit/test_shield_dose.py` decides the marks again from the tables.
