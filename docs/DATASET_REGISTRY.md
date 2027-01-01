# Dataset Registry

> **Owner:** Abdullah Muzher · **Status:** Phase 4: five bounded datasets downloaded and pinned (DS-02, DS-06, DS-07; forecast training data DS-08, DS-09); Phase 5: DS-10 (MSIS drivers); Phase 6: DS-11, DS-12 (held-out GOES-18 and OMNI series); GloTEC and COSMIC-2 left out of Phase 4 (DL-071) · **Spec:** §8 · **Last updated:** 2026-12-23

## Rules (spec §8.2)

- One record per dataset. A dataset may not be used in an experiment until its record is complete for the fields that experiment depends on.
- **License/terms must be confirmed from the provider before download.** "UNVERIFIED" means not yet checked; do not assume government or open-access data is unrestricted.
- Raw data lives under `data/` (Git-ignored). Record retrieved file names and SHA-256 hashes here; never commit the files.
- Do **not** download the full ESA-ADB (spec §8.1, §8.2): start with a bounded OPS-SAT-AD sample after measured resource sizing.
- **Fetching (DL-063):** every downloaded file is listed in [`configs/data/sources.yaml`](../configs/data/sources.yaml) with its URL, size, the provider's MD5 (where published) and our SHA-256. `uv run python scripts/data/fetch_data.py` downloads into `data/raw/<id>/` and keeps a file only if all its pins match; `--verify-only` re-checks local copies without network. Experiments open files only through `require_pinned`.

## Summary

| ID | Dataset | License / terms | Downloaded | Phase |
|---|---|---|---|---|
| DS-01 | ESA Anomaly Dataset (ESA-ADB) | CC BY 3.0 IGO per the `LICENSE` file in `github.com/esa/anomaly-dataset`; Zenodo record 12528696 carries **no** license field — **confirm the license applies to the data files** | No — sized only (DL-062: 11.6 GB compressed, more than the 14 GB RAM available in WSL once unpacked) | 4 |
| DS-02 | ESA OPS-SAT-AD | CC BY 4.0 (Zenodo metadata) **and** MIT (the record's `LICENSE` file, © 2024 KP Labs); both permit use and require attribution — we meet both | **Yes** (19.5 MB, pinned 2026-11-04) | 4 |
| DS-03 | NOAA GloTEC | UNVERIFIED | No | Left out of Phase 4 (DL-071) |
| DS-04 | CelesTrak GP / OMM | UNVERIFIED | No | 1+ |
| DS-05 | UCAR COSMIC-2 | UNVERIFIED (check data-use / citation policy) | No | Left out of Phase 4 (DL-071) |
| DS-06 | NASA OMNI / SPDF | No restrictions stated; citation (DOI) and acknowledgement requested | **Yes** (May 2024 1-min, 13.4 MB, pinned 2026-11-04) | 4–5 |
| DS-07 | NOAA NCEI GOES-18 SEISS/SGPS L2 | File metadata: "These data may be redistributed and used without restriction." | **Yes** (8–15 May 2024, 5-min, 5.0 MB, pinned 2026-11-04) | 4–5 |
| DS-08 | NOAA NCEI GOES-18 SEISS/SGPS L2 (forecast training) | As DS-07 (same metadata statement in every file) | **Yes** (1 Jan 2023 – 30 Apr 2024, 5-min, 486 files, 293 MB, pinned 2026-11-05) | 4–5 |
| DS-09 | NASA OMNI / SPDF (forecast training) | As DS-06 | **Yes** (Jan 2023 – Apr 2024 1-min, 16 files, 210 MB, pinned 2026-11-05) | 4–5 |
| DS-10 | NASA OMNI2 hourly (F10.7, ap) | As DS-06 | **Yes** (2023 and 2024, 2 files, 5.8 MB, pinned 2026-11-10) | 5 |
| DS-11 | NOAA NCEI GOES-18 SEISS/SGPS L2 (held-out storms) | As DS-07 (same metadata statement in the files) | **Yes** (1 Jun 2024 – 31 Oct 2026, 5-min, 883 files, 419 MB, pinned 2026-11-13) | 6 |
| DS-12 | NASA OMNI / SPDF (held-out storms) | As DS-06 | **Yes** (Jun 2024 – Oct 2026 1-min, 29 files, 381 MB, pinned 2026-11-13) | 6 |

## Record template

```yaml
id: DS-XX
name:
owner_provider:
url:
doi:
version_or_date:
retrieved_utc:              # when downloaded
retrieved_files:            # [{name, sha256, bytes}]
license_terms:              # exact license name + URL, or terms page
license_verified_utc:
citation_required:          # exact citation text if the provider specifies one
sampling_interval:
units:
time_conventions:           # time scale, epoch, cadence
geospatial_conventions:     # frame, grid, coordinate system
missingness_quality_flags:
event_labels:
expected_storage_gb:
expected_ram_gb:
intended_experiment:
leakage_risks:
domain_transfer_caveats:
```

## Records

### DS-01 — ESA Anomaly Dataset (ESA-ADB)

```yaml
id: DS-01
name: ESA Anomaly Dataset
owner_provider: European Space Agency
url: https://github.com/esa/anomaly-dataset ; https://zenodo.org/records/12528696
doi: 10.5281/zenodo.12528696
version_or_date: "1.0 (Zenodo, published 2024-06-25)"
retrieved_utc: null
retrieved_files: null        # Zenodo lists ESA-Mission1.zip (~3.78 GB), ESA-Mission2.zip (~4.10 GB), ESA-Mission3.zip (~3.73 GB) — sizes from Zenodo metadata, not downloaded
license_terms: "CC BY 3.0 IGO per repository LICENSE file; Zenodo record has no license field — UNCONFIRMED for data files"
license_verified_utc: null
expected_storage_gb: ">11.6 compressed (Zenodo metadata); uncompressed size unknown"
intended_experiment: "Phase 4 telemetry anomaly detection (H-C), sampled subset only"
domain_transfer_caveats: "Separate real missions; not AstraMesh's four fictional spacecraft (spec §7.2, §8.2)"
```

### DS-02 — ESA OPS-SAT-AD

```yaml
# Recorded before download (2026-11-03); the measured record below supersedes
# retrieved_utc, license_terms and license_verified_utc.
id: DS-02
name: "OPSSAT-AD - anomaly detection dataset for satellite telemetry"
owner_provider: ESA OPS-SAT / dataset authors (see Zenodo record)
url: https://zenodo.org/records/15108715
doi: 10.5281/zenodo.15108715
version_or_date: "Zenodo publication date 2024-06-24 (no version string in metadata)"
retrieved_utc: null
license_terms: "CC BY 4.0 (Zenodo record metadata)"
license_verified_utc: "2026-11-03 (metadata only; confirm against the record's LICENSE file at download)"
intended_experiment: "Phase 4 initial local anomaly-detection experiments"
leakage_risks: "Use the benchmark's official splits; do not shuffle across time (spec §7.4)"
domain_transfer_caveats: "An anomaly label is not a confirmed failure (spec §8.1)"
```

Measured from the downloaded files (2026-11-04):

```yaml
retrieved_utc: "2026-11-04"
retrieved_files:   # sha256 and sizes pinned in configs/data/sources.yaml; provider md5 matched
  - segments.csv (18 987 091 B): 303 493 rows; columns channel, timestamp, value, label, sampling, anomaly, segment, train
  - dataset.csv (507 550 B): 2 123 segments x 18 engineered features + segment, anomaly, train, channel, sampling
  - LICENSE (1 091 B): MIT License for OPS-SAT Dataset, Copyright (c) 2024 KP Labs
license_terms: "CC BY 4.0 (Zenodo record metadata) and MIT (LICENSE file in the record). Comply with both: cite the dataset and paper (D05), keep the MIT notice with any redistributed copy (no raw OPS-SAT-AD file is redistributed; only derived anomaly probabilities are committed, in `configs/data/opssat_score_sensor.json`, with this citation)."
license_verified_utc: "2026-11-04"
citation_required: "Ruszczak et al., The OPS-SAT benchmark for detecting anomalies in satellite telemetry, Scientific Data (2025), doi:10.1038/s41597-025-05035-3; dataset doi:10.5281/zenodo.15108715"
sampling_interval: "1 s (793 segments) or 5 s (1 330 segments); segment length 8-1 040 samples, median 70"
time_conventions: "ISO 8601 UTC timestamps, 2022-01-04 to 2022-06-02"
event_labels: "`anomaly` (0/1) per segment: 434 anomalous of 2 123 (20.4%). The `label` column is the string 'anomaly' on every row and is NOT the label."
channels: "9 channels CADC0872-CADC0894 (paper: 3 magnetometer, 6 photodiode). CADC0884 has no anomalous segments; CADC0886 and CADC0890 have 11 and 14 segments."
official_split: "train = 1 594 segments (321 anomalous), test = 529 (113 anomalous); stratified random, interleaved in time (train/test alternate 4-234 times per channel)"
leakage_risks: "The official split mixes time: neighbouring segments of the same channel fall on both sides. DL-062: report the official split (comparability) AND a per-channel time-ordered split; the gap is a possible leakage effect."
time_split: "DL-064 (astramesh.datasets.opssat.time_split): per channel, the earliest ceil(0.75 n) segments by first-sample time train. Train 1 596 (258 anomalous, 16 %), test 527 (176 anomalous, 33 %). Every test segment of a channel starts after all its training segments; segments do not overlap. Test anomalies per channel: CADC0872 52/136, CADC0873 56/148, CADC0874 35/48, CADC0884 0/39, CADC0886 1/2, CADC0888 15/63, CADC0890 3/3, CADC0892 6/52, CADC0894 8/36."
cross_validation: "Inside training only: 5 stratified random folds (official split) or 5 contiguous time blocks per channel (time split)."
feature_check: "The published len, duration, mean, var (population), std, kurtosis and skew (SciPy defaults) match values recomputed from segments.csv for all 2 123 segments (tests/integration/test_opssat_data.py)."
derived_files: "configs/data/opssat_score_sensor.json (DL-066): calibrated test-set anomaly probabilities of histogram gradient boosting (seed 0), by true label, for both splits, with the training anomaly rate. 527 + 529 numbers, no telemetry. Committed so CI and the simulation run without the raw data; regenerate with scripts/data/make_score_sensor.py. Attribution as for DS-02."
expected_storage_gb: 0.02
expected_ram_gb: "< 0.5"
```

### DS-06 — NASA OMNI high-resolution 1-min (May 2024)

```yaml
id: DS-06
name: "OMNI high-resolution (HRO) 1-min data, May 2024"
owner_provider: "NASA/GSFC Space Physics Data Facility (OMNIWeb)"
url: https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/omni_min202405.asc
doi: "10.48322/45bb-8792"
version_or_date: "file dated 2025-11-24 on the SPDF server"
retrieved_utc: "2026-11-04"
retrieved_files: "omni_min202405.asc (13 392 000 B; sha256 pinned in configs/data/sources.yaml)"
license_terms: "No restrictions stated; citation and acknowledgement requested (https://omniweb.gsfc.nasa.gov/html/citing.html)"
license_verified_utc: "2026-11-04"
citation_required: "Papitashvili, N. E. and King, J. H. (2020), OMNI 1-min Data [Data set], NASA SPDF, doi:10.48322/45bb-8792 (with access date); acknowledge 'NASA/GSFC's Space Physics Data Facility's OMNIWeb service, and OMNI data'"
sampling_interval: "1 min; 44 640 rows = 31 days x 1 440"
units: "per the HRO format description (HROdocum.html); 46 whitespace-separated fields per row"
time_conventions: "year, day of year, hour, minute (UT); time-shifted to the bow-shock nose"
geospatial_conventions: "IMF Bz in GSM; solar-wind values at the bow-shock nose; AE and SYM/H are global geomagnetic indices (no position)"
missingness_quality_flags: "fill values are runs of 9s (e.g. 9999.99, 99999.9), field-specific"
event_labels: "none"
expected_storage_gb: 0.013
expected_ram_gb: "< 0.1 (four columns are kept)"
intended_experiment: "Phase 4 increment 4: May 2024 storm environment replay (S11)"
partitions: "Test only: the storm week 8-15 May 2024 is held out from all fitting, settings and feature choices (DL-068); training uses DS-09"
leakage_risks: "A forecast at time t may use only rows with time <= t minus the stated data latency"
domain_transfer_caveats: "Solar-wind values at the bow-shock nose and global geomagnetic indices: no position dependence. S11 applies them identically to all four spacecraft (DL-069), so they say nothing about differences in exposure between spacecraft"
```

### DS-07 — GOES-18 SEISS/SGPS L2 5-min averages (8–15 May 2024)

```yaml
id: DS-07
name: "L2 SEISS/SGPS 5-minute Flux Averages, GOES-18"
owner_provider: "NOAA NCEI"
url: https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes18/l2/data/sgps-l2-avg5m/2024/05/
doi: null
version_or_date: "v3-0-2; files created 2024-05-15 to 2024-05-22"
retrieved_utc: "2026-11-04"
retrieved_files: "8 daily netCDF-4 files, 594-643 kB each (sha256 pinned in configs/data/sources.yaml)"
license_terms: "Global attribute in every file: 'These data may be redistributed and used without restriction.'"
license_verified_utc: "2026-11-04"
citation_required: "None specified ('references: TBD'); acknowledge NOAA NCEI and GOES-R SEISS"
sampling_interval: "5 min (288 records per day); 2 sensor units (-X and +X look directions)"
units: "differential proton flux protons/(cm^2 sr keV s) in 13 channels from 1 to 500 MeV; integral flux protons/(cm^2 sr s) for >500 MeV only"
time_conventions: "seconds since 2000-01-01 12:00:00 UTC, start of each 5-min average (astramesh.datasets.goes checks the units string)"
geospatial_conventions: "GOES-18 at geostationary orbit (137.2 deg W); two sensor units looking -X and +X; no position-dependent use (one GEO proxy, DL-068)"
missingness_quality_flags: "per-average counts of valid 1-s samples and of dead-time, out-of-bounds and error DQFs; yaw-flip flag"
event_labels: "none; hazard = derived >= 10 MeV flux at or above the payload tolerance (DL-068)"
expected_storage_gb: 0.005
expected_ram_gb: "< 0.1"
intended_experiment: "Phase 4 increment 4: proton environment for the S11 radiation-risk replay"
partitions: "Test only, as DS-06: never used for fitting or settings"
caveats: "This product has no >10 MeV integral channel; a >=10 MeV flux must be integrated from the differential channels (method to be decided in increment 4). A 2025 NOAA/CIRES presentation reports a 2024 problem with SWPC proton integral fluxes; it concerns a different product but is recorded here. Temperature-corrected and observed fluxes are both provided."
leakage_risks: "Same rule as DS-06"
domain_transfer_caveats: "Geostationary orbit, not the AstraMesh LEO orbit: geomagnetic shielding differs, so GOES flux is an upper-bound proxy, not the dose at AstraMesh"
derived_files: "configs/data/s11_storm_series.json (DL-069): the >= 10 MeV flux of each 5-min record, five 1 h forecasts of its maximum, and OMNI SYM-H and AE (DS-06) on the same grid, 8-15 May 2024; 2 304 rows, about 130 kB. Committed so CI and the simulation run without the raw data; regenerate with scripts/data/make_storm_series.py. Attribution as for DS-06 and DS-07."
```

### DS-08 — GOES-18 SEISS/SGPS L2 5-min averages (Jan 2023 – Apr 2024; forecast training)

```yaml
id: DS-08
name: "L2 SEISS/SGPS 5-minute Flux Averages, GOES-18, 2023-01-01 to 2024-04-30"
owner_provider: "NOAA NCEI"
url: https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes18/l2/data/sgps-l2-avg5m/
doi: null
version_or_date: "v3-0-0 (to 2023-03-29), v3-0-1 and v3-0-2; the channel band edges changed with v3-0-1 and differ between the two sensor units"
retrieved_utc: "2026-11-05"
retrieved_files: "486 daily netCDF-4 files, one per day with no gaps (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-07: 'These data may be redistributed and used without restriction.'"
license_verified_utc: "2026-11-05"
citation_required: "As DS-07"
sampling_interval: "5 min; 139 968 records"
units: "as DS-07"
time_conventions: "as DS-07"
geospatial_conventions: "as DS-07"
event_labels: "as DS-07"
expected_storage_gb: 0.29
expected_ram_gb: "< 0.5 (files are read one at a time)"
missingness_quality_flags: "as DS-07; 0.06 % of records have no valid >= 10 MeV flux under the DL-068 validity rule. v3-0-0 files write the time units without 'UTC' (same epoch; every stamp falls on the 5-min grid)"
intended_experiment: "Phase 4 increment 4: training and calibration of the P-B and P-C radiation forecasts (DL-068). Never used to evaluate them"
partitions: "Everything here is training data; chronological folds inside it for calibration. The test event is the May 2024 storm week (DS-07), which starts 8 days after this period ends"
derived_quantity: ">= 10 MeV integral flux from the differential channels, astramesh.datasets.goes (DL-068): measured band integrals where a band lies wholly above 10 MeV, power laws matched to the neighbouring band averages elsewhere, plus the > 500 MeV channel; larger of the two units. Training period: 32 onsets of >= 100 pfu (78 h above), maximum 1 048 pfu (2024-03-23 18:20 UT)"
caveats: "The derived flux depends on the method: at the 10 May 2024 peak a flat-band sum gives 404 pfu and the DL-068 method 221 pfu, because the spectrum is steep (index about 5) across 10-12 MeV, where only interpolation is possible"
leakage_risks: "Same rule as DS-06; and no record from May 2024 or later may enter training or calibration"
domain_transfer_caveats: "As DS-07"
```

### DS-09 — NASA OMNI 1-min (Jan 2023 – Apr 2024; forecast training)

```yaml
id: DS-09
name: "OMNI high-resolution (HRO) 1-min data, January 2023 - April 2024"
owner_provider: "NASA/GSFC Space Physics Data Facility (OMNIWeb)"
url: https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/
doi: "10.48322/45bb-8792"
version_or_date: "files as served on 2026-11-05"
retrieved_utc: "2026-11-05"
retrieved_files: "16 monthly files omni_min202301.asc ... omni_min202404.asc (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-06"
license_verified_utc: "2026-11-05"
citation_required: "As DS-06"
sampling_interval: "1 min; 699 840 rows, contiguous"
units: "as DS-06; columns used: Bz GSM, flow speed, AE, SYM/H (astramesh.datasets.omni)"
time_conventions: "as DS-06"
geospatial_conventions: "as DS-06"
missingness_quality_flags: "AE and SYM/H complete; Bz GSM 10 % missing; flow speed 29 % missing"
event_labels: "none"
expected_storage_gb: 0.21
expected_ram_gb: "< 0.5"
intended_experiment: "Phase 4 increment 4: forecast features (DL-068)"
partitions: "Training only, as DS-08"
leakage_risks: "As DS-08"
domain_transfer_caveats: "As DS-06"
```

### DS-10 — NASA OMNI2 hourly, 2023–2024 (F10.7 and ap for MSIS)

```yaml
id: DS-10
name: "OMNI2 low-resolution (hourly) data, 2023 and 2024"
owner_provider: "NASA/GSFC Space Physics Data Facility (OMNIWeb)"
url: https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/
doi: "10.48322/1shr-ht18"
version_or_date: "files as served on 2026-11-10 (omni2_2024.dat last modified 2025-12-10)"
retrieved_utc: "2026-11-10"
retrieved_files: "omni2_2023.dat, omni2_2024.dat (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-06"
license_verified_utc: "2026-11-10"
citation_required: "Papitashvili, N. E. and King, J. H. (2020), OMNI Hourly Data [Data set], NASA SPDF, doi:10.48322/1shr-ht18, (with access date); acknowledge 'NASA/GSFC's Space Physics Data Facility's OMNIWeb service, and OMNI data' (https://omniweb.gsfc.nasa.gov/html/citing.html; DOI checked against DataCite and the SPASE record, whose access URL is the low_res_omni directory above, 2026-11-17, DL-140). Until DL-140 this field read 'As DS-06', which pointed to the 1-min data DOI"
sampling_interval: "1 h; 8 760 + 8 784 rows, contiguous; format omni2.text (55 whitespace-separated words)"
units: "columns used: word 50 ap-index [nT] (3-hourly value repeated per hour), word 51 F10.7 [sfu] (daily value repeated per hour)"
time_conventions: "UT; year, day of year, hour"
geospatial_conventions: "none (global indices)"
missingness_quality_flags: "no fill values (999, 999.9) in words 50-51 in either file"
event_labels: "none"
expected_storage_gb: 0.006
expected_ram_gb: "< 0.1"
intended_experiment: "Phase 5 increment 2: storm-time density D2 (NRLMSIS 2.0 inputs: daily F10.7, 81-day average, ap history; DL-084)"
partitions: "Not a learning dataset; inputs only. For the forecast-tuning storm (2024 Q1) and the May 2024 test week the same file supplies the drivers."
leakage_risks: "The 81-day centred F10.7 average uses 40 days after the epoch. The simulator uses this density as truth only (agents never see it), so this is not forecast leakage; it must not be used as an agent input."
domain_transfer_caveats: "Global indices; MSIS is an empirical climatological model with its own uncertainty (DL-084)"
```

### DS-11 — GOES-18 SEISS/SGPS L2 5-min averages (Jun 2024 – Oct 2026; Phase 6 held-out storms)

```yaml
id: DS-11
name: "L2 SEISS/SGPS 5-minute Flux Averages, GOES-18, 2024-06-01 to 2026-10-31"
owner_provider: "NOAA NCEI"
url: https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes18/l2/data/sgps-l2-avg5m/
doi: null
version_or_date: "v3-0-2 to 2026-01-09, v3-0-3 from 2026-01-10 (algorithm version 3.3, dated 2025-09-04). Same variables and channel band edges in both (checked on 2026-01-09 and 2026-01-10). No NOAA release notes for v3-0-3 were found (searched 2026-11-13); the SGPS Full Maturity README says a temperature correction of the L2 averages was to follow, which may be what v3-0-3 contains (not confirmed)"
retrieved_utc: "2026-11-13"
retrieved_files: "883 daily netCDF-4 files, one per day with no gaps and no duplicate versions (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-07: 'These data may be redistributed and used without restriction.' (license attribute of the files, checked on one file of each version)"
license_verified_utc: "2026-11-13"
citation_required: "As DS-07"
sampling_interval: "5 min; 254 304 records"
units: "as DS-07"
time_conventions: "as DS-07"
geospatial_conventions: "as DS-07"
event_labels: "as DS-07"
expected_storage_gb: 0.42
expected_ram_gb: "< 0.5 (files are read one at a time)"
missingness_quality_flags: "as DS-07; 0.57 % of records have no valid >= 10 MeV flux under the DL-068 rule, mostly in August 2026 (12.9 %); every other month 0.04 - 0.5 %. Around the version change (90 days each side): 0.073 % and 0.085 % invalid; median quiet-day flux 0.426 and 0.419 pfu (configs/data/heldout_selection.json)"
intended_experiment: "Phase 6 increment 1: held-out evaluation of the frozen Phase 5 methods (DL-113). The frozen forecasts are applied, never fitted"
partitions: "Test only. Storm windows are chosen by the DL-113 rule; one third are reserved (never run) for a later fair test"
derived_quantity: ">= 10 MeV integral flux as DS-08 (DL-068). 8 episodes >= 100 pfu (48 h merge), 8 qualifying windows: 6 test storms (facts in heldout_selection.json) and 2 reserved, described by start date only"
caveats: "The 19 Jan 2026 test storm peaks at 39 231 pfu, far above the training maximum of 1 048 pfu; P-C cannot forecast above its training range (DL-071)"
leakage_risks: "None for training: the forecasts are frozen from DS-08 / DS-09. Reserved windows must not be inspected beyond their start dates"
domain_transfer_caveats: "As DS-07; v3-0-3 data are a processing version the forecasts never saw"
```

### DS-12 — NASA OMNI 1-min (Jun 2024 – Oct 2026; Phase 6 held-out storms)

```yaml
id: DS-12
name: "OMNI high-resolution (HRO) 1-min data, June 2024 - October 2026"
owner_provider: "NASA/GSFC Space Physics Data Facility (OMNIWeb)"
url: https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/
doi: "10.48322/45bb-8792"
version_or_date: "files as served on 2026-11-13"
retrieved_utc: "2026-11-13"
retrieved_files: "29 monthly files omni_min202406.asc ... omni_min202610.asc (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-06"
license_verified_utc: "2026-11-13"
citation_required: "As DS-06"
sampling_interval: "1 min; 1 271 520 rows, contiguous"
units: "as DS-09"
time_conventions: "as DS-06"
geospatial_conventions: "as DS-06"
missingness_quality_flags: "SYM/H complete; AE complete except October 2026 (19.4 % missing); Bz GSM 3 - 28 % and flow speed 19 - 49 % missing per month (training: 10 % and 29 %). No test storm falls in October 2026"
event_labels: "none"
expected_storage_gb: 0.38
expected_ram_gb: "< 0.5"
intended_experiment: "Phase 6 increment 1: forecast features and the cutoff shift for the held-out storms (DL-113)"
partitions: "Test only, as DS-11"
leakage_risks: "As DS-11"
domain_transfer_caveats: "As DS-06"
```

### DS-13 — GOES-8 to GOES-15 5-min proton averages (months around the storms of 1997 – 2017)

```yaml
id: DS-13
name: "GOES Space Environment Monitor 5-min averages: EPS (GOES-8 to -12) and EPEAD cpflux (GOES-13 to -15)"
owner_provider: "NOAA NCEI"
url: https://www.ncei.noaa.gov/data/goes-space-environment-monitor/access/avg/
doi: null
version_or_date: "files as served on 2026-12-25"
retrieved_utc: "2026-12-25"
retrieved_files: "127 monthly CSV files for 57 months (sha256 pinned in configs/data/sources.yaml); 25 files that would only have been alternatives do not exist"
license_terms: "No licence statement in the archive directory. Work of the US government; NOAA states for its web pages that information is in the public domain unless noted otherwise"
license_verified_utc: "not verified for this archive by name (looked 2026-12-25)"
citation_required: "Acknowledge NOAA NCEI"
sampling_interval: "5 min"
units: "pfu, protons/(cm^2 s sr), >= 10 MeV integral, corrected by the provider"
time_conventions: "UTC start of each average"
missingness_quality_flags: "Negative values are fill; EPEAD records with a non-zero quality flag are dropped. In the 47 windows at most 4.6 % of records are invalid"
derived_quantity: "p3_flux_ic (EPS); the larger valid one of ZPGT10E and ZPGT10W (EPEAD)"
intended_experiment: "Test storms of DL-174 and DL-179"
partitions: "Test only; no fitting"
caveats: "Not the DL-068 integral of GOES-18: other instruments and another derivation, and no overlap in time was compared. GOES-13 and GOES-15 differ by a median factor of 1.09 (5 - 95 %: 0.93 - 1.54) where both read at least 10 pfu"
```

### DS-14 — NASA OMNI 1-min (months around the storms of 1997 – 2017)

```yaml
id: DS-14
name: "OMNI high-resolution (HRO) 1-min data, 57 months in 1997 - 2017"
owner_provider: "NASA/GSFC Space Physics Data Facility (OMNIWeb)"
url: https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/monthly_1min/
doi: "10.48322/45bb-8792"
version_or_date: "files as served on 2026-12-25"
retrieved_utc: "2026-12-25"
retrieved_files: "57 monthly files (sha256 pinned in configs/data/sources.yaml)"
license_terms: "As DS-06"
citation_required: "As DS-06"
sampling_interval: "1 min"
units: "as DS-09"
missingness_quality_flags: "SYM/H and AE complete in all 47 windows"
intended_experiment: "Cutoff shift and disturbance inputs for the test storms of DL-174"
partitions: "Test only"
```

### DS-15 — NOAA POES and MetOp SEM-2 16-s averages (test storms of July 1998 – 2014)

```yaml
id: DS-15
name: "POES / MetOp Space Environment Monitor 2 (TED, MEPED), 16-s averages, text files"
owner_provider: "NOAA NCEI"
url: https://www.ncei.noaa.gov/data/poes-metop-space-environment-monitor/access/l2/v01r00/txt/
doi: null
version_or_date: "v01r00, files as served on 2026-12-25"
retrieved_utc: "2026-12-25"
retrieved_files: "1079 daily files of metop02, noaa15, noaa16, noaa17, noaa18, noaa19 for 44 storms (sha256 pinned in configs/data/past_storms/polar_files.csv)"
license_terms: "No licence statement in the archive directory. Work of the US government, as DS-13"
citation_required: "Acknowledge NOAA NCEI"
sampling_interval: "16 s"
units: "counts/s of the MEPED omnidirectional channels P6 (> 16 MeV), P7 (> 36 MeV), P8 (> 70 MeV)"
missingness_quality_flags: "Negative counts and -999 are fill; calibration pulses of about 264 counts/s in all channels are found and dropped by the script"
intended_experiment: "Check of the cleared region (DL-180)"
partitions: "Test only; the method was developed on other days"
caveats: "P6 and P7 also count electrons of a few MeV (NCEI response functions, Rodriguez and Cayton, 2024). The archive's text files end in 2014. For June 2015, September 2017 and the days used to compare the two forms, the 2-s files of access/l1a/v01r00/ are used, pinned in configs/data/past_storms/polar_files_later.csv (DL-186)"
```

The belt map (DL-190) uses 54 more daily files of noaa15 and noaa16, on days of 2000 – 2005 outside every test window, pinned in `configs/data/belt_map_files.csv`. For it, the 264 counts/s calibration pulses are told from the belt by P9.

### DS-16 — SAMPEX PET protons and orbit, 6 s (16 days of 2000 – 2003)

```yaml
id: DS-16
name: "SAMPEX Proton-Electron Telescope, proton fluxes 19 - 500 MeV, and orbit-attitude data, 6 s"
owner_provider: "NASA SPDF; instrument data from Caltech"
url: https://spdf.gsfc.nasa.gov/pub/data/sampex/combined_cdaweb/
doi: null
version_or_date: "v01 CDF files, as served on 2026-12-25"
retrieved_utc: "2026-12-25"
retrieved_files: "32 daily files: 2000-04-04 to 08, 2002-03-16 to 21, 2003-12-08 to 12 (sha256 in docs/results/belt_sampex_check.json)"
license_terms: "No licence statement in the directory. NASA data, open"
citation_required: "Acknowledge NASA SPDF and the SAMPEX PET team"
sampling_interval: "6 s"
units: "protons / (cm2 s sr MeV) in 15 energy bands; pitch angle, L shell and field"
missingness_quality_flags: "-1e31 is fill; samples with a quality flag are dropped"
intended_experiment: "Check of the belt map at the simulated height (DL-190)"
partitions: "Check only; nothing is fitted to it"
caveats: "One directional telescope; its field of view (about 58 deg) smears the pitch angle"
```

### DS-17 — CALIPSO instrument status log (2006 – 2023)

```yaml
id: DS-17
name: "CALIPSO instrument status summaries: modes, shutdowns and data gaps of the payload"
owner_provider: "NASA Langley Research Center"
url: https://www-calipso.larc.nasa.gov/tools/instrument_status/inst_status-YYYY.php
doi: null
version_or_date: "Internet Archive copies; the original pages returned 404 on 2026-12-26. 2006 - 2016: 2017-04-30; 2017: 20210320190357; 2018: 20210320174905; 2019: 20210320153214; 2020: 20210320030322; 2021: 20220125162144; 2022: 20230802123825; index (2023): 20240521005251"
retrieved_utc: "2026-12-26"
retrieved_files: "18 pages, not stored here"
sha256:
  2006: "402269856d4492a9299a8a96775f12e61e650954338b77c0871d7e791bee8e64"
  2007: "8ac1e31fe1854057ddc64b6f3f83adf34bf2f971ec12da2f460b2d6ad9ee005f"
  2008: "4c515d3ec2f86572c477f9a471aee7d2d50ae3356adafec24900026a106ed1aa"
  2009: "be9d3d4875eac84a890569ca877f997cafefbbd84ec90fcecff4357da3f35cd9"
  2010: "08cae1ebd59f4b14ca83d8922ae51f783e7ba0fb866fb6f7e2063a0279156767"
  2011: "3d38fc34cbf7ac1c335010419a3376a67aff5dc6d8970d1f832ad5f7ea42bad1"
  2012: "a572b767f4e835639140e3deeca71384d72f9c382c4a4ec98fc917e7a72df3a2"
  2013: "a98fe5559f9921828aed3e40230691d1057f84fd5b0d53b71c51bdc409d57741"
  2014: "76f4ceef90527ca2f2a2d9e49afd1f64eedcb240835cd24a2570f0c8ed8888f1"
  2015: "57df73212f6ffdda63e950df16d569c02b98c239e24f7793caf8c45a33ffd84a"
  2016: "e6df1a93150ba2ff3cf209ad2210bca988a668fa9f0fbe2423eec96e264b29d5"
  2017: "6f04ab645d23c7d5d4a5cf198a70ab8d82404ad0618ee0409198711d90ac55b8"
  2018: "e8e7e900ca4c56ee38f285dba43dbcab626099a54898d003a715a3397cfb3954"
  2019: "59898dfb33726fb4018df62a5c39c6d365476f42f12ecef27866cdee7b2dabb0"
  2020: "f88bb003881eb7eb3b23fffdc414618fcb31ca4d5620d916ce5578f3bb3ec062"
  2021: "7305df7b5ac6b0c42f9c6249ccee9a833eccd1feb006077cca85e411c1da054c"
  2022: "e58946c694548d146133b65f1565a41ee3de0af08790d733377f77e7e753d405"
  idx: "4d64f9f05543853d2e8ae2323f1367022b5aec8da4f423206a0c48e9a95b298b"
license_terms: "No licence statement found (only the 2015 page was searched). Work of the US government"
citation_required: "None found; name NASA Langley Research Center"
sampling_interval: "One entry per event, times to the second (UTC)"
missingness_quality_flags: "None; entries are free text"
intended_experiment: "Real shutdowns beside per-pass protection (DL-198)"
partitions: "Description only; nothing is fitted to it"
caveats: "Written by operators for data users. It gives no limit in pfu and no reason for the length of a shutdown"
```

### Magnetic field coefficients

[`igrf14_1995_2030.json`](../configs/data/igrf14_1995_2030.json) holds the IGRF-14 coefficients of 1995 – 2030 from the IAGA V-MOD table `igrf14coeffs.txt` (https://www.ngdc.noaa.gov/IAGA/vmod/coeffs/igrf14coeffs.txt, sha256 `8f8d88403028fc4ee92c4f38d97b46e0a87e2cfc496045b43c9e26c1d6b0903c`), written by `scripts/data/make_belt_map.py --igrf` (DL-190).

### Live feeds of the storm watch (added 2026-12-25)

`scripts/live/storm_watch.py` (DL-172, DL-173) reads two feeds from https://services.swpc.noaa.gov/. On the public page the visitor's browser requests both directly from NOAA (DL-178). They change all the time, so they are not pinned, nothing is stored in the repository, and no study may use them. *(Changed 2026-12-29, DL-234:)* the live trial saves NOAA's own two feeds on the branch `live-trial` and will be scored with them. The Kyoto Dst is still neither stored nor used in a study. The public page shows their values. Terms read on 2026-12-25:

| Feed | Provider | Terms |
|---|---|---|
| `json/goes/primary/integral-protons-7-day.json`: GOES protons ≥ 10 MeV, 5 min | NOAA SWPC, part of the National Weather Service | NWS [disclaimer](https://www.weather.gov/disclaimer): "in the public domain, unless specifically noted otherwise"; do not claim it as your own, imply an endorsement, or change its content and present it as official |
| `products/kyoto-dst.json`: real-time (quicklook) Dst, 1 h | World Data Center for Geomagnetism, Kyoto, passed on by NOAA SWPC | WDC Kyoto [real-time page](https://wdc.kugi.kyoto-u.ac.jp/dst_realtime/index.html): "These data are only for non-commercial purpose", for monitoring, diagnostics and forecasting. [General rules](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html): acknowledge the data suppliers and the WDC; for real-time data, "please contact our staff" "before using those in publications and presentations". Index: doi:10.17593/14515-74000 |
| `json/geospace/geospace_dst_7_day.json`: Dst computed by the Geospace model from the solar wind, 1 min, about 20 min ahead; only for the live trial (added 2026-12-29) | NOAA SWPC, part of the National Weather Service | As the first row |

**Open for the owner:** whether the public page or a talk that shows it counts as a "presentation" is not settled here. One e-mail to the WDC would settle it. The March 2024 replay uses OMNI's SYM-H and not this feed.

### DS-03, DS-04, DS-05

Not yet started. GloTEC and COSMIC-2 are left out of Phase 4 (DL-071, approved 2026-11-09): GloTEC cannot cover May 2024 and the COSMIC-2 licence is unverified. Source URLs are listed in spec §8.1. Specific cautions recorded there:

- **GloTEC:** operational global product begins in 2025 (NCEI archive "2025-Feb to present"); it is an assimilated model product, not ground truth. Not usable as 2024 truth.
- **CelesTrak GP:** general-perturbations elements are not exact inertial truth; prefer OMM over TLE-only. CelesTrak links its own usage policy; read it before any download.
- **COSMIC-2:** multiple processing levels (podTc2 absolute TEC is level 1b; ionPrf electron density is level 2); suggested citation "UCAR COSMIC Program, 2019: COSMIC-2 Data Products, doi:10.5065/T353-C093"; no licence text found on the data page yet. Check dependency with GloTEC (which assimilates it).

### DS-18 — NOAA response curves of the SEM-2 omnidirectional proton detectors

```yaml
id: DS-18
name: "SEM-2 MEPED omnidirectional detector response functions, version 3"
owner_provider: "T. E. Cayton (LANL, retired) and J. Rodriguez (CIRES / NOAA NCEI)"
url: https://data.ngdc.noaa.gov/instruments/solar-space-observing/particle-detectors/sem/poes/doc/sem2_docs/sem2_omni_response/
doi: null
version_or_date: "8 December 2023, updated 5 August 2024"
retrieved_utc: "2026-12-29"
retrieved_files: "6 text files: protons from above and below, channels P6, P7, P8 (sha256 in configs/data/dose/files.csv)"
license_terms: "None stated. The authors' note says that they are shared with the user community"
citation_required: "Rodriguez and Cayton (2024), and NOAA NCEI"
units: "MeV; cm2 sr, for deposited-energy thresholds of 2.0 to 3.0 MeV"
intended_experiment: "Dose from the counts of DS-15 (DL-232)"
partitions: "None: an instrument description"
caveats: "Modelled, not measured. Not in the repository; the script fetches it"
```

### DS-19 — NIST PSTAR stopping powers and ranges of protons

```yaml
id: DS-19
name: "NIST Standard Reference Database 124, PSTAR: aluminium and silicon"
owner_provider: "NIST"
url: https://physics.nist.gov/PhysRefData/Star/Text/PSTAR.html
doi: null
version_or_date: "As served on 2026-12-29, default energies (1 keV - 10 GeV)"
retrieved_utc: "2026-12-29"
retrieved_files: "2 tables (sha256 of their numbers in configs/data/dose/files.csv)"
license_terms: "NIST Standard Reference Data, copyright of the US Secretary of Commerce; not redistributed here"
citation_required: "Berger, Coursey, Zucker and Chang, NIST SRD 124"
units: "MeV; MeV cm2/g; g/cm2"
intended_experiment: "Dose behind aluminium (DL-232)"
partitions: "None: reference data"
caveats: "Not in the repository; the script fetches it"
```

### DS-20 — Published proton cross-sections of memories, an FPGA and small computers

```yaml
id: DS-20
name: "Upsets per proton of eight parts, read from five publications"
owner_provider: "Coronetti et al. (2021, 2023); Noordeh (2014); Davis et al. (2019); Memon et al. (2026)"
url: "see the source column of configs/data/upsets/parts.csv"
doi: "10.1109/TNS.2021.3061209, 10.1109/TNS.2022.3207877; SAND2019-7539C; arXiv 2503.03722v4"
version_or_date: "As served on 2026-12-29"
retrieved_utc: "2026-12-29"
retrieved_files: "5 PDF files, not stored here"
sha256:
  coronetti_2021: "b65794578b9139fa7b929e7f95da09aaa2052a8018df8f66f661f807be0f0887"
  coronetti_2023: "51d5fdee6739c470f902c39b1274908d10c619235b3613a73087a38fa67fe2de"
  noordeh_2014: "4f2e42fbc5d78451f3e8200e3d6f1c98605c6035598d9a6cd0c3d1069faf245f"
  davis_2019: "8dad672554d830c496cf5db85c78b5c38fcf7ee2a06856bacf359e19ff7fc194"
  memon_2026: "ae793de741ddce69e37e96e49e350e0c703111497370bb766e7b59c9c524d5ca"
license_terms: "Papers and reports of their authors; only numbers are kept here, not the files"
citation_required: "Each paper, as in parts.csv"
units: "MeV; cm2 per bit, or per computer"
intended_experiment: "Upsets by single protons (DL-236)"
partitions: "None: reference data"
caveats: "Many points are read off figures, within about 10 %"
```

### DS-21 — Daily bit flips in the recorders of OrbView-2

```yaml
id: DS-21
name: "Solid State Recorder update: upsets of the OrbView-2 (SeaStar) recorders, 2000 - 2001"
owner_provider: "R. Ladbury, NASA Electronic Parts and Packaging Program (2013)"
url: https://nepp.nasa.gov/files/24662/Ladbury_2013_n224_SSR%20Update.pdf
doi: null
version_or_date: "2013, as served on 2026-12-29"
retrieved_utc: "2026-12-29"
retrieved_files: "1 PDF file, not stored here"
sha256: "9449d7a5759a5ca32ed8b98bfca95fa5d32bad09211d2b2615baa7916e9837ba"
license_terms: "Work of the US government; none stated"
citation_required: "Ladbury (2013), NASA NEPP"
units: "bit flips per day in 2 x 512 Mbit"
intended_experiment: "Marks L and D of DL-236"
partitions: "None: a check"
caveats: "Read off figures 11 and 13. The recorders' shield and cross-section are not published, and ions flip bits too"
```

### DS-22 — SAMPEX 6-s particle fluxes of all instruments, with orbit (1997 – 2003)

```yaml
id: DS-22
name: "SAMPEX 6-second fluxes (LICA, HILT, MAST, PET) and orbit-attitude data"
owner_provider: "NASA SPDF; instrument data from Caltech and the SAMPEX team"
url: https://spdf.gsfc.nasa.gov/pub/data/sampex/combined_cdaweb/
doi: null
version_or_date: "v01 CDF files (November 2022), as served on 2026-12-30"
retrieved_utc: "2026-12-30"
retrieved_files: "2 files a day for 200 days (sha256 in configs/data/ions/sampex_files.csv)"
license_terms: "No licence statement in the directory. NASA data, open"
citation_required: "Acknowledge NASA SPDF and the SAMPEX team; description at https://izw1.caltech.edu/sampex/DataCenter/docs/intensities_6sec.html"
sampling_interval: "6 s"
units: "particles / (cm2 s sr MeV/n); energies are those of oxygen for Z >= 6"
missingness_quality_flags: "-1e31 is fill. The flag for a saturated MAST converter is set on whole quiet days from 2001 and is not used"
intended_experiment: "Heavy ions and the per-pass rule (DL-242)"
partitions: "Test: 26 storms. Eight days outside them were opened for the format"
caveats: "MAST gave no data for half of the time or more between 42 and 54 deg on the days looked at. The heavy-ion channels of HILT are empty on every day looked at. A MAST detector failed on 1 March 2000"
```

### DS-23 — Mean ionic charge of solar ions (SAMPEX / MAST, 1992 – 2000)

```yaml
id: DS-23
name: "Mean ionic charge states in large SEP events"
owner_provider: "A. Labrador, Caltech"
url: https://izw1.caltech.edu/sampex/DataCenter/DATA/Qstates/
doi: null
version_or_date: "table of 30 August 2007"
retrieved_utc: "2026-12-30"
retrieved_files: "1 spreadsheet, not stored here"
sha256: "0de07f461a116ae2b0d848ddecf05a6ca05960669a3d7286c657562de0c9b465"
license_terms: "None stated"
citation_required: "The papers named in its rows, see configs/data/ions/charge_states.csv"
units: "elementary charges"
intended_experiment: "Rigidity of ions behind a shield (DL-242)"
partitions: "None: reference data"
caveats: "Seven events; later ones are listed as pending"
```

### DS-24 — ACE SIS hourly fluxes of heavy ions (1997 – 2003)

```yaml
id: DS-24
name: "ACE / SIS level 2, hourly flux of C to Ni in eight energy ranges"
owner_provider: "ACE SIS team, Caltech; served by NASA SPDF"
url: https://spdf.gsfc.nasa.gov/pub/data/ace/sis/level_2_cdaweb/sis_h2/
doi: null
version_or_date: "v07, as served on 2026-12-30"
retrieved_utc: "2026-12-30"
retrieved_files: "one file a day for the 200 days of DS-22 (sha256 in configs/data/ions/sis_files.csv)"
license_terms: "None stated. NASA data, open"
citation_required: "Acknowledge the ACE SIS team and NASA SPDF; read the release notes at https://izw1.caltech.edu/ACE/ASC/DATA/level2/sis/sis_release_notes"
sampling_interval: "1 h"
units: "1 / (cm2 sr s MeV/n)"
missingness_quality_flags: "-1e31 is fill"
intended_experiment: "Check of MAST and amount of solar iron, after the marks of DL-242 were known (DL-243)"
partitions: "None"
caveats: "The release notes list low live times in the largest events; intensities near their peaks are probably low"
```

### DS-25 — SAMPEX PET protons of 19 – 500 MeV, 6 s, from Caltech (1997 – 2003)

```yaml
id: DS-25
name: "6-second proton intensities from SAMPEX / PET in 15 bands, 19 - 500 MeV"
owner_provider: "SAMPEX Data Center, Caltech"
url: https://izw1.caltech.edu/sampex/DataCenter/DATA/PETProtonsAlphas/Protons/
doi: null
version_or_date: "files of 2007-09-30, as served on 2026-12-30"
retrieved_utc: "2026-12-30"
retrieved_files: "4 files a day for the 200 days of DS-22, the 16 days of DS-16 and 44 other days (sha256 in configs/data/low_height/pet_files.csv); orbit and pointing are those of DS-22 and DS-16, and for the 44 days an extract of PSSet_6sec from the same server (place_files.csv)"
license_terms: "None stated"
citation_required: "Acknowledge the SAMPEX Data Center and the PET team; description at https://izw1.caltech.edu/sampex/DataCenter/docs/PETProtonsAlphas.html"
sampling_interval: "6 s"
units: "protons / (cm2 s sr MeV)"
missingness_quality_flags: "-9.9999 where the live time is not valid, about a quarter of the time and most of it where there is little to count. Flag 1: live-time correction of 50 or more; 2: coincidences out of calibration"
intended_experiment: "The per-pass rule and the closed zone at 450 - 680 km (DL-248)"
partitions: "Development: the 16 days of DS-16. Validation: the 44 other days. Test: the 200 days of DS-22"
caveats: "One directional telescope. Over the polar caps it reads about 0.7 of GOES above 19 MeV in 26 storms, 0.55 in two weak events"
```

## Derived files committed to the repository (added 2026-11-16, DL-136)

No raw external file is committed. The files below are derived from registered data and are committed, so each carries its sources' credit lines.

**Credits (registry wording):**
- **OMNI** (DS-06, DS-09, DS-12, DS-14; line 134): "Papitashvili, N. E. and King, J. H. (2020), OMNI 1-min Data [Data set], NASA SPDF, doi:10.48322/45bb-8792 (with access date); acknowledge 'NASA/GSFC's Space Physics Data Facility's OMNIWeb service, and OMNI data'".
- **GOES-8 to GOES-15** (DS-13): "acknowledge NOAA NCEI".
- **GOES-18** (DS-07, DS-08, DS-11; lines 162, 192, 278): "acknowledge NOAA NCEI and GOES-R SEISS".
- **OPS-SAT-AD** (DS-02; line 106): "Ruszczak et al., The OPS-SAT benchmark for detecting anomalies in satellite telemetry, Scientific Data (2025), doi:10.1038/s41597-025-05035-3; dataset doi:10.5281/zenodo.15108715".

| File | Sources | Contains | Produced by | SHA-256 | Credits |
|---|---|---|---|---|---|
| [`s11_storm_series.json`](../configs/data/s11_storm_series.json) | DS-06, DS-07, DS-08, DS-09 | 8 – 15 May 2024: GOES ≥ 10 MeV flux, 1 h forecasts, OMNI SYM-H and AE (5-min) | `scripts/data/make_storm_series.py` (DL-069) | `0a85ddd42028b8d5718da13fa349f6685d3a7bbdd1255475708cc40661c021d4` | OMNI, GOES |
| [`tuning_feb2024_series.json`](../configs/data/tuning_feb2024_series.json) | DS-08, DS-09 | February 2024 tuning storm, same fields | `scripts/data/make_tuning_series.py` (DL-095) | `2854446b8c57e16b4d180646730c6c7e23309762d1b321dabcc1f01654fa982d` | OMNI, GOES |
| [`fold_jul18_2023_series.json`](../configs/data/fold_jul18_2023_series.json) | DS-08, DS-09 | evaluation storm, forecasts fitted before its fold | `scripts/data/make_fold_storm_series.py` (DL-099) | `f359a7da3e879df99bd9f87d5c2efeb91c1cc8601d2141b533e66503b6cd92bb` | OMNI, GOES |
| [`fold_jul29_2023_series.json`](../configs/data/fold_jul29_2023_series.json) | DS-08, DS-09 | as above | as above | `bc7080ec122cff9fe11e84dd1dc3ff74f36adbebb3afc0ebb1c169ee3d5774a5` | OMNI, GOES |
| [`fold_jan29_2024_series.json`](../configs/data/fold_jan29_2024_series.json) | DS-08, DS-09 | as above | as above | `f800a9865cbc7e917da6f329c84e8b0a5ddf0e534dbdbcf37e5e65eeb4a995ed` | OMNI, GOES |
| [`fold_mar23_2024_series.json`](../configs/data/fold_mar23_2024_series.json) | DS-08, DS-09 | as above | as above | `0f63027f661df7e0c3ee3efb814c131b4d6f972dd963631183fc5f7c41a00acc` | OMNI, GOES |
| [`heldout_20240606_series.json`](../configs/data/heldout_20240606_series.json) | DS-08, DS-09, DS-11, DS-12 | held-out storm, 8 days; forecasts fitted on Jan 2023 – Apr 2024 | `scripts/data/make_heldout_series.py` (DL-114) | `5d14f4ba959549d95137c4cfab822c0c2a642129915ecd5c7ac3295c64098774` | OMNI, GOES |
| [`heldout_20241007_series.json`](../configs/data/heldout_20241007_series.json) | as above | as above | as above | `edc75e022a55ba2c25a393a4a08c9dd850dc47a571c3ce7efe0d6dbb25626b9c` | OMNI, GOES |
| [`heldout_20241025_series.json`](../configs/data/heldout_20241025_series.json) | as above | as above | as above | `c6a85d44e5eba8ba163fe2b1babdb8b15d2f074c601e02c83aff85868c11e885` | OMNI, GOES |
| [`heldout_20250330_series.json`](../configs/data/heldout_20250330_series.json) | as above | as above | as above | `c632220e8fda6bc6d369d887b73c17ea52180e2174e20c0e50fa25ccdadc036b` | OMNI, GOES |
| [`heldout_20251109_series.json`](../configs/data/heldout_20251109_series.json) | as above | as above | as above | `68fb89c6eb1f491ee7c52f5fe14606da3f3d04d9a889753b9637cfa4bf4a7f86` | OMNI, GOES |
| [`heldout_20260117_series.json`](../configs/data/heldout_20260117_series.json) | as above | as above | as above | `936ed3de3a460002026c04b8c59a2cf40019727eba986c2e7fcce358242f38aa` | OMNI, GOES |
| [`reserved_20241119_series.json`](../configs/data/reserved_20241119_series.json) | DS-08, DS-09, DS-11, DS-12 | reserved window, 8 days | `scripts/data/make_heldout_series.py --reserved` (DL-123) | `9e9ac3c05107d59f2304bf955c8423a2288f5280a867779d4ca8c85ea8bba5c2` | OMNI, GOES |
| [`reserved_20250530_series.json`](../configs/data/reserved_20250530_series.json) | as above | as above | as above | `f9afd8f932200d2296655379bf7611b2813422b55c050f520846f3ea29cf35b6` | OMNI, GOES |
| [`heldout_selection.json`](../configs/data/heldout_selection.json) | DS-11, DS-12 | storm-selection rule and per-storm facts (peak flux, SYM-H min) | `scripts/data/make_heldout_series.py` (DL-114; rule DL-113) | `dea50ab485a4ad2291bbbf09041c3f404adee63e5e50be7c0e4553cda50b91a9` | OMNI, GOES |
| [`reserved_selection.json`](../configs/data/reserved_selection.json) | DS-11, DS-12 | the two reserved windows | `scripts/data/make_heldout_series.py --reserved` (DL-123) | `dc63b8b635cd1773a4500f09d0dc88c310bd1361229b8dcb217223cddca729ec` | OMNI, GOES |
| [`past_storms/`](../configs/data/past_storms/) (47 series, `selection.json`, `events.json`) | DS-08, DS-09, DS-13, DS-14; NOAA list of solar proton events | test storms of 1997 – 2017, 8 days each; sha256 of every series in `selection.json` | `scripts/data/make_past_storms.py` (DL-174) | `selection.json`: `3c03db0ee92e2d948ff304ff8de240d57273db3b45fb1ec68be786bca816b5e8` | OMNI, GOES |
| [`past_storms/`](../configs/data/past_storms/) (2 series, `selection_added.json`, `events_added.json`) | DS-08, DS-09, DS-13, DS-14 | the two storms of April 2001 that NOAA's list misses | `scripts/data/make_past_storms.py --added` (DL-179) | `selection_added.json`: `52b334027caded4d93c9d6c728fe0d75b65b5b8b999c34761da58fe63dc21d7b` | OMNI, GOES |
| [`small_storms/`](../configs/data/small_storms/) (62 series, `selection.json`, `events.json`) | DS-08, DS-09, DS-13, DS-14 (49 months added to each) | the storms of 1997 – 2017 that peak from 10 to below 100 pfu, 8 days each; sha256 of every series in `selection.json` | `scripts/data/make_small_storms.py` (DL-207) | `selection.json`: `b1ed613dc1c144eb1a74619703e6471622c1e6e216ab56f7bff6fa0b7b68e8b3` | OMNI, GOES |
| [`past_storms/polar_files.csv`](../configs/data/past_storms/polar_files.csv) | DS-15 | names, sizes and sha256 of the polar satellite files | `scripts/experiments/polar_cutoff_check.py --fetch` (DL-180) | `1c1b861ec5462f98b5e0b0cd4a4e24100c3ecd3ba1e5571902adde54d2d76616` | NOAA NCEI |
| [`past_storms_added_runs.csv`](results/past_storms_added_runs.csv), [`past_storms_all_summary.csv`](results/past_storms_all_summary.csv) | as `past_storms/` | the 12 runs of April 2001; summary of all 49 storms | `scripts/experiments/past_storms_comparison.py --added` (DL-182) | `ce03de958b67668717886270878fc185b0ced8fdf786ab844f7ab51d089d1f0a`, `5d44f2501bf09191a33e4c702c903aedd03d0ce17d720af487746f5c1801e9db` | OMNI, GOES |
| [`switching_cost_runs.csv`](results/switching_cost_runs.csv), [`switching_cost_summary.csv`](results/switching_cost_summary.csv) | as `past_storms/` | 294 runs with a warm-up; summary by storm and warm-up | `scripts/experiments/switching_cost.py` (DL-192) | `d9b2df4eb9f255cda93e9d0171c8a4b74e359f8bd370fd8f2055e2ad31ff4d26`, `5739a41199c1dadd5b1ee2fad78fd284eae2cfa1d621fa7731e523881fddacfd` | OMNI, GOES |
| [`yearly_storm_cost.csv`](results/yearly_storm_cost.csv), [`yearly_storm_cost_windows.csv`](results/yearly_storm_cost_windows.csv), [`yearly_storm_coverage.csv`](results/yearly_storm_coverage.csv) | `past_storms/`, DS-13 and the other months read by `make_past_storms.py --scan` | storm cost by year and by window; valid share and storm hours of the GOES record by year | `scripts/experiments/yearly_storm_cost.py` (DL-196) | `76db88acbaa28b0db030fa44c6430ba32d5e89c14a87c111d6169b4e17416ba3`, `0db7711f43ce5cd230fa12b2686a7d8c90dcffecbc286eb1b80268bc16e4bdc7`, `20f4ebe503cfd784e18ff9a19df401323ef7ae751043625aa3cfe6cad5b80a44` | OMNI, GOES |
| [`calipso_shutdowns.csv`](../configs/data/calipso_shutdowns.csv) (events), [`calipso_shutdowns.csv`](results/calipso_shutdowns.csv) (results) | DS-17; DS-08, DS-13, DS-14 and the other GOES months read by `make_past_storms.py --scan` | logged solar shutdowns, copied by hand; hours by event and limit | `scripts/experiments/calipso_shutdowns.py` (DL-198) | `d03cc5ae5042c08c9fd5915a398ca0acc3b06ea257e1e0cacce6d66442f99787`, `c18e39008e5e13d5d6ad3476931a89305049d150d69eced21e51e680cecf3a86` | OMNI, GOES, CALIPSO |
| [`polar_check_storms.csv`](results/polar_check_storms.csv), [`polar_check_crossings.csv`](results/polar_check_crossings.csv) | DS-13, DS-14, DS-15 | measured danger time by storm, limit and margin; every crossing of the measured edge | `scripts/experiments/polar_cutoff_check.py --out` (DL-181) | `f659305212e06ba263080ec4a72e391204a6f13ba05b63183702ffab2ca9fb34`, `dc83598710a3457c879ce20e2c29a2509d6e831d71b2cdbdab7f4b88ccf182d2` | OMNI, NOAA NCEI |
| [`past_storms/polar_files_later.csv`](../configs/data/past_storms/polar_files_later.csv) | DS-15 | names, sizes and sha256 of the 2-s files | `scripts/experiments/polar_later_storms.py --fetch` (DL-186) | `661508d910971a92fcc51ad492ae9192da2e7d6148017ed39fd056124d296663` | NOAA NCEI |
| [`small_storms/polar_files.csv`](../configs/data/small_storms/polar_files.csv) | DS-15 | names, sizes and sha256 of the polar satellite files for 58 storms below 100 pfu | `scripts/experiments/wider_zone.py --fetch` (DL-211) | `0bc535ec6391c59e00720dc972c53c68be88241c222ace177f8cd5b09f824537` | NOAA NCEI |
| [`belt_map_files.csv`](../configs/data/belt_map_files.csv), [`belt_map.json`](../configs/data/belt_map.json) | DS-15 | names, sizes and sha256 of the files; mean flux by L and B | `scripts/data/make_belt_map.py` (DL-190) | `43228d5f37f4a5a51236f1269ead99a72414ed5db9b3c5873790d66b2b6c69e4`, `451069481b4cee4240c33b5d1b3f3bcf22abb9d86f505d1cd7ee91b0a0f8f9cd` | NOAA NCEI |
| [`belt_study_polar.csv`](results/belt_study_polar.csv), [`belt_electrons.csv`](results/belt_electrons.csv) | DS-13, DS-14, DS-15 | measured danger time near the belt, by storm and limit | `scripts/experiments/belt_study.py`, `belt_electrons.py` (DL-191) | `face5e023c95e3813c36742d2d7ba99606dc9817bbe7e57eefc01601e375ec3e`, `a473ddf35141a95f54c001df5975c1ebbfa464adf309909e16f31d08ca13912d` | OMNI, NOAA NCEI |
| [`belt_sampex_check.json`](results/belt_sampex_check.json) | DS-15, DS-16 | comparison of the belt map with SAMPEX | `scripts/experiments/belt_sampex_check.py` (DL-191) | `5a7de071913b32685bedd175f1a103cf6e403f28f37653bed6b01dda0faf49a3` | NOAA NCEI, NASA SPDF |
| [`belt_full_runs.csv`](results/belt_full_runs.csv) | as `past_storms/`, DS-15 | ten full runs with the belt | `scripts/experiments/belt_full_runs.py` (DL-193) | `0fcf7ee2b4c78c87c6f91ecb684f49c023e5f7604a57f435a630c2819115421e` | OMNI, GOES, NOAA NCEI |
| [`polar_later_storms.csv`](results/polar_later_storms.csv), [`polar_later_crossings.csv`](results/polar_later_crossings.csv) | DS-13, DS-14, DS-15 | as `polar_check_*`, for June 2015 and September 2017 | `scripts/experiments/polar_later_storms.py --out` (DL-186) | `3f3f729c9191a0dcf3ad334781c260828bfb3f550bcff51eb3c3b6a79610c563`, `e84874226d61f618e905f125dea8f01239c3c381cef8b6a97bedebc5dafd8444` | OMNI, NOAA NCEI |
| [`fleet_size.csv`](results/fleet_size.csv) | as `past_storms/` | science of the static schedule and of the best assignment, by storm, fleet size, set of limits and protection | `scripts/experiments/fleet_size.py` (DL-194) | `bc190987cd942210c89d637938b539a74054c6c123c0dd1c0cc6f83b9b11358f` | OMNI, GOES |
| [`fleet_size_full.csv`](results/fleet_size_full.csv) | as `past_storms/` | 30 full runs with 8 and 12 spacecraft on five storms | `scripts/experiments/fleet_size.py --full` (DL-199) | `545dcff45b0c521d4b9f9ff750c58b880c28cae1e27f2a02847281fee8f72e58` | OMNI, GOES |
| [`lower_limits.csv`](results/lower_limits.csv), [`lower_limits_full.csv`](results/lower_limits_full.csv) | as `past_storms/` | science, time off and unprotected hazard by storm, limits and protection; ten full runs | `scripts/experiments/lower_limits.py` (DL-201) | `1356741d5db12b82a935f41f175bc98f7e8d23b88ecbd929553a8962489dbe6b`, `035fe3d57b05720027982ff93726bd5202f2bc60bc8e593c030c2305aaac775c` | OMNI, GOES |
| [`restart_times.csv`](results/restart_times.csv), [`restart_times_full.csv`](results/restart_times_full.csv) | as `past_storms/` | science, time off and unprotected hazard by storm, limits, warm-up and protection; ten full runs | `scripts/experiments/restart_times.py` (DL-203) | `62034167e401624ad389cd6056162c6d08e544e8f4f54a274a60198627e3086b`, `d6403655497bc9728cbe5f69fd6c1799ff223ceb2eea62980dda008c5fc6cd5b` | OMNI, GOES |
| [`larger_margin.csv`](results/larger_margin.csv), [`larger_margin_full.csv`](results/larger_margin_full.csv), [`larger_margin_arithmetic.csv`](results/larger_margin_arithmetic.csv), [`larger_margin_storms.csv`](results/larger_margin_storms.csv), [`larger_margin_step.csv`](results/larger_margin_step.csv) | as `past_storms/` | science, time on, time off and unprotected hazard by storm, limits, warm-up and margin; full runs with 10.5°; what each margin leaves open, without a storm; by storm; the guard of DL-243 beside the simulator's | `scripts/experiments/larger_margin.py`, `scripts/experiments/larger_margin_after.py` (DL-245) | `3d631a385062b7349b5a8b522816156dc685bb110202f757c009089f7cd459b1`, `2f8b2cc118fa21a62f4a38f23a81b9cf3e48ac902d705aacfc5fcbebd2ef741e`, `825733b60acac9b7fd96d3cc70f7fa8d194e5b9ce13589ffe425014cfea2a5f6`, `8f521c9796fc35bc2b79c0b83319ca9bb13c5535e3f6dab466ad90ea96d3db6b`, `ecbc62257e129a4cfe346ea30c872deeb29120e5e0960dc42f700f52d4ef753b` | OMNI, GOES, NIST, the sources of DS-23 |
| [`early_warmup.csv`](results/early_warmup.csv), [`early_warmup_full.csv`](results/early_warmup_full.csv) | as `past_storms/` | science, time off, unprotected hazard and time warming up by storm, limits, warm-up and protection; ten full runs | `scripts/experiments/early_warmup.py` (DL-221) | `c1e5c2a1f4f5faee1e4cc0dd9a50c9fd4b7ddb4ef004ddbe3ffecfe6a22e3538`, `b6df01a989488a8dd149b5505d0560f964da5eaf693b869fbb99457e5b04a2f3` | OMNI, GOES |
| [`early_warmup_gaps.json`](results/early_warmup_gaps.json) | as `past_storms/` | length of the clear stretches, when observations begin in them, and how much each rule uses | `scripts/experiments/early_warmup_gaps.py` (DL-221) | `1f84a6f8a2f468a283308a93c69f5f270e7f598e6fee766d94c747ee84cffff9` | OMNI, GOES |
| [`switch_budget.csv`](results/switch_budget.csv), [`switch_budget_full.csv`](results/switch_budget_full.csv) | as `past_storms/` | best science and switch-ons by storm, warm-up, protection and daily limit; switch-ons followed by an observation in five full runs | `scripts/experiments/switch_budget.py` (DL-223) | `425b6ef360c1552a368eb4c91e93b74af1c2c4414da5120bb8e1462c5086c92e`, `56d532213bcf697ba78b53bdb4270638ce79dae8ada84123b73a59e202a630d7` | OMNI, GOES |
| [`real_field_map.csv`](results/real_field_map.csv), [`real_field_map_choice.csv`](results/real_field_map_choice.csv), [`real_field_map_science.csv`](results/real_field_map_science.csv), [`real_field_map_open.csv`](results/real_field_map_open.csv) | as `past_storms/` | danger measured and left open by storm, rule and limit; the choice of margin and guard; science by storm and rule; every sample left open | `scripts/experiments/real_field_map.py`, `real_field_leftover.py` (DL-225) | `3b124b63191688cb9782366df49f45590943da723128bb5dcb721d7937602fc8`, `798723afb0ecfdf672f4b041ca83fbba648298b2d0e8d30d2bd59430f1afd97e`, `4284af8efc9e0ea3bcc3245ff12b23763777c39033d4a2e57d5c529bf264db60`, `ca188e5253efcfe835d9864e94d934abcbcf42c6d37b53eb04dfe922ea08a4d4` | POES and MetOp, OMNI, GOES |
| [`powered_dose_large.csv`](results/powered_dose_large.csv), [`powered_dose_choose.csv`](results/powered_dose_choose.csv), [`powered_dose_small.csv`](results/powered_dose_small.csv) | as `past_storms/` | proton counts by storm, satellite, energy and limit: of the storm, met with the power on, and over the South Atlantic | `scripts/experiments/powered_dose.py` (DL-227) | `95cb91cf20c9ba15283d56389f00ef1564fb614496b7df14574b54a1be666008`, `3375e6e8e9a218e419cf025a60927a4ae86607234617f106b7682bb6f52d32ea`, `b12621ac22c84e3b85387bf930b6f48de7870e9d191e0a1af2dcd852ba7c3dfa` | POES and MetOp, OMNI, GOES |
| [`recent_storms.csv`](results/recent_storms.csv), [`recent_storms_crossings.csv`](results/recent_storms_crossings.csv), [`recent_storms_own.csv`](results/recent_storms_own.csv), [`recent_storms_own_crossings.csv`](results/recent_storms_own_crossings.csv), [`recent_storms_choice.csv`](results/recent_storms_choice.csv), [`recent_storms_swapped.csv`](results/recent_storms_swapped.csv) | DS-07, DS-08, DS-11, DS-12, DS-15 | danger measured and left open by storm, satellite and limit, and every crossing of the edge, as registered and with own counts only; the choice on the old storms; stretches filed under the wrong MetOp | `scripts/experiments/recent_storms.py` (DL-229) | `106a55d16aa1f656705776bcc6d8fe0ec99e3a9dfd89c976c521a49e9082adfd`, `d0c2a400b3082fe960f9a6fafaf246bd3ce117dbc378cf71c2faed92705b593b`, `84a4c378dc14b9be55a19cf096286d4ad43aaea8bf43939583a4b6a8a6530814`, `e94c17ea77400c2f0b889d3d22094f45d2aeeec48cd89aad587a5a22419a7082`, `26916f82d9c866aa6cb9b2b091a06a5d77943e2e46c5f855878730a6983dd586`, `4a173c054b8d6fde547d4f00d2e5c1658a05e92514c14ff5decdaea9d2cddfe1` | POES and MetOp, OMNI, GOES |
| [`always_on.csv`](results/always_on.csv) | DS-07, DS-08, DS-11, DS-12 | observing time, team coverage, daily map and switch-ons of a payload that observes all the time, by storm, limits, warm-up and switch-on budget | `scripts/experiments/always_on.py` (DL-231) | `e1f12bdb1bb80faffa5338b66891b603a500cbc86cb7ad7aed390fb8d935340b` | GOES, OMNI |
| [`shield_dose_published.csv`](results/shield_dose_published.csv), [`shield_dose_goes.csv`](results/shield_dose_goes.csv), [`shield_dose_storms.csv`](results/shield_dose_storms.csv), [`shield_dose_events.csv`](results/shield_dose_events.csv), [`shield_dose_reference.csv`](results/shield_dose_reference.csv) | DS-07, DS-08, DS-11, DS-15, DS-18, DS-19 | dose behind aluminium: error of the weights on published spectra; polar caps against GOES-18; every storm and satellite of DL-227 as rad(Si) behind 10 and 20 mm; published events; made-up spectra through SHIELDOSE-2 | `scripts/experiments/shield_dose.py`, `scripts/experiments/shieldose2_reference.py` (DL-233) | `672d4c13d12a0ab0ea5f26b97d2909a99c6e36b5bf0dfd20d7690bf8d20a6e7b`, `ec19ca859e5adc35586ace63ab1581ab87a9fcd1a258190bd57d32ed65e76085`, `4bb5c73fcd337250805888a041734e17ab67d1b71fc249e69828125223ac1d8c`, `02de2ec2d393ed31ef609c885c536d534eba190ff8bce8ddb11da3d8b3051726`, `8c2ca19f15b41a35413613814ecfb72613216ed240cff3914192bed4bf33c4fa` | NOAA NCEI, NIST, Koldobskiy et al. (2021) |
| [`dose/storm_spectra.csv`](../configs/data/dose/storm_spectra.csv), [`dose/files.csv`](../configs/data/dose/files.csv) | DS-18, DS-19 | parameters of 58 published storm spectra (table 2 of the paper); sha256 of the NOAA and NIST tables | `scripts/experiments/shield_dose.py --fetch` (DL-232) | `8ba8262b94bb8568452bfcf41651ced7154dacc64669cbe85064d439f5546e2a`, `46e399b57ed65dacc37f6b506beee89f4656bee87cc25d55af67e31b4cc2e89e` | Koldobskiy et al. (2021), NOAA NCEI, NIST |
| [`proton_upsets_published.csv`](results/proton_upsets_published.csv), [`proton_upsets_goes.csv`](results/proton_upsets_goes.csv), [`proton_upsets_orbit.csv`](results/proton_upsets_orbit.csv), [`proton_upsets_orbit_counts.csv`](results/proton_upsets_orbit_counts.csv), [`proton_upsets_storms.csv`](results/proton_upsets_storms.csv), [`proton_upsets_days.csv`](results/proton_upsets_days.csv), [`proton_upsets_recount.json`](results/proton_upsets_recount.json) | DS-08, DS-11, DS-15, DS-18, DS-19, DS-20, DS-21 | upsets by single protons: error of the weights on published spectra; polar caps against GOES-18; storm days against the recorders of OrbView-2, and the counts behind them; upsets by storm and limit; upsets on 8 storm days; the second count | `scripts/experiments/proton_upsets.py`, `scripts/experiments/proton_upsets_recount.py` (DL-237) | `86d0902c0c441e910708478b4661b51196a2e63165172440f775da5aa7201b3a`, `8becd9a85293f589dd78c8bb1fe1011fba3b0de67d014d707be2ff6bcd018bc9`, `44f7ed97b2002440fafc35ee79f68ab2c5a0f710dd594ad4bf89f9b4d1d95559`, `7820810a313212f2c30cb08182b66436c74261e35f8dace290bb3a74a6b47c58`, `622ed59b4056e6d7fcc3434b4ab326baf5c837cbb3c5c4817d3cdf2fd5cc0669`, `95255190c807a9127def66bea7037dfd3de3e3875f27f174eca0db71f6358ed7`, `c3ebab1ca3280c26ee9cd86fef10660164f1264e935e4ca9a1458352e2d1d87e` | POES and MetOp, OMNI, GOES, NIST, NOAA NCEI, the sources of DS-20 and DS-21 |
| [`ion_access_derived.csv`](results/ion_access_derived.csv), [`ion_access_cells.csv`](results/ion_access_cells.csv), [`ion_access_edges.csv`](results/ion_access_edges.csv), [`ion_access_recount.csv`](results/ion_access_recount.csv), [`ion_access_profile.csv`](results/ion_access_profile.csv), [`ion_access_hours.csv`](results/ion_access_hours.csv), [`ion_access_iron.csv`](results/ion_access_iron.csv), [`ion_access_keep_out.csv`](results/ion_access_keep_out.csv) | heavy ions and the per-pass rule: energy, rigidity and latitude; counts by storm and cell; edges of helium; the second count; by latitude; MAST beside SIS by hour; solar iron by storm; margin and guard that would keep iron out | `scripts/experiments/ion_access.py`, `scripts/experiments/ion_access_recount.py`, `scripts/experiments/ion_access_after.py` (DL-243) | `e8ae9a8947f2ce9df32f0303b181faca1c702b3f4a3458c7db853c314f179c4e`, `c4db7c1f9248f82569ae7ae29bf85c4ece5054eda89a1d0ea30905237e1198b2`, `8855fda6a2841c24fdb2826f0df3b96021e7992c653111e52a7bf82e0c85f1a8`, `6a41e8d3fcd9e790c1fbbbd80209eaa324206721d066ced6ad5a685b1fc75cf1`, `df8323d8298110ed9e9f572b88eda76223bff03869974934ec8483c5e8892896`, `6e5d49652bad36a4c889c421c61c46334820861b181fe3351bc30b0ebc5907d8`, `c724bd32a35794a2a224c60a9bd984012b2f86820d49107d988d8022f2913330`, `5331502c0accb9caf4d9b903adc2b44114da47a339257dc186fab8e9c66e0af7` | NASA SPDF, SAMPEX, ACE SIS, NOAA (GOES), OMNI, NIST, the sources of DS-23 |
| [`upsets/parts.csv`](../configs/data/upsets/parts.csv), [`upsets/cross_sections.csv`](../configs/data/upsets/cross_sections.csv), [`upsets/seastar_days.csv`](../configs/data/upsets/seastar_days.csv) | DS-20, DS-21 | the eight parts and where they were read; their cross-sections; bit flips of OrbView-2 by day | copied by hand (DL-236) | `d7337b9c65e109d029daab54c80a3f8060a535fdd132a60d1d5f09df20ca78e5`, `2acba6d3076c8be6f334b5ba8872c657cf8ca3ea58b07f4576d796cb10d24981`, `7cdcb5eba66647658819af87e00d365e582d8f8fa171857aadee6e03eeb9954c` | the sources of DS-20 and DS-21 |
| [`online_switching_test.csv`](results/online_switching_test.csv), [`online_switching_build.csv`](results/online_switching_build.csv) | DS-07, DS-08, DS-11, DS-12 | science, observing time, team coverage, switch-ons and unprotected time in danger by storm, warm-up, rule, daily limit and share of reports lost; 21 test and 28 building storms | `scripts/experiments/online_switching.py` (DL-238) | `eb528388114168656033effe71c75010f12f69f5d5a2cfd3fd5e274306451a97`, `69c0a13070376f61cb9daf250980ef2a770c23cf2ea34fe42f5139891696f30c` | GOES, OMNI |
| [`online_switching_hours.csv`](results/online_switching_hours.csv) | DS-07, DS-08, DS-11, DS-12 | hours in which a rule has a payload on and the baseline does not, and the reverse, by storm | `scripts/experiments/online_switching_hours.py` (DL-238) | `0fafd6fdb69118ae5d6b9a7d671a2148c17458a8d5c529985979b067c0977615` | GOES, OMNI |
| [`online_switching_fallback.csv`](results/online_switching_fallback.csv) | DS-07, DS-08, DS-11, DS-12 | fixed turns without contact, 28 building storms | `scripts/experiments/online_switching_fallback.py` (DL-238) | `2d30dd8ca576640a755a1cb71b828d0f0894773879e43bc5b64d6af4b35f2d23` | GOES, OMNI |
| [`online_switching_sim.csv`](results/online_switching_sim.csv) | DS-07, DS-08, DS-11, DS-12 | observations made by the payload that the rule powers, six full simulations of two storms | `scripts/experiments/online_switching_sim.py` (DL-238) | `f17d2eb1e01e86d08a29219b62049328577b700e034cc989e8df0eecd1f9783c` | GOES, OMNI |
| [`recent_gain.csv`](results/recent_gain.csv), [`recent_gain_full.csv`](results/recent_gain_full.csv) | DS-06, DS-07, DS-08, DS-09, DS-11, DS-12 | science, time off and unprotected time in danger by storm, limits, restart time and protection, 14 storms of 2023 – 2026; 19 full simulations | `scripts/experiments/recent_gain.py` (DL-247) | `dc78c344e6f4d580a2e765e7e6fa9f86bbca824a81f8fd3580aa8269f423227b`, `591cde439fcce89607a1e963eda04ea6943de858f634856ae1a60b40d35fb8f8` | GOES, OMNI |
| [`recent_belt.csv`](results/recent_belt.csv), [`recent_belt_full.csv`](results/recent_belt_full.csv) | DS-06, DS-07, DS-08, DS-09, DS-11, DS-12, DS-15 (belt map) | science by storm, closed zone, restart time and protection, 14 storms of 2023 – 2026 with the South Atlantic belt; 8 full simulations | `scripts/experiments/recent_belt.py` (DL-252) | `24e77775ea576e30f8e8de4c17e0c6d9470571c0a7122124eced7601d45b675a`, `22931b013f802471d29ebbce341db3169aceddaf0a9c4c152d34e8c8efed96da` | GOES, OMNI, NOAA POES |
| [`recent_zone.csv`](results/recent_zone.csv), [`recent_zone_shells.csv`](results/recent_zone_shells.csv) | DS-15 (2-s files of `recent_storms/polar_files.csv`), DS-07, DS-08, DS-11, DS-12 | danger near the South Atlantic by storm, satellite, limit and zone, measured and left open; what the map alone leaves open, by shell | `scripts/experiments/recent_zone.py`, `recent_zone_after.py` (DL-254) | `bf554a68bc93be3ba90a11898b3a820de7b550730305874b9a0927dedb597aa7`, `147731e2c8e1bc9d4e0121907cba871bddedcdeeddfd299132520a9dc986536c` | NOAA POES, EUMETSAT MetOp, GOES, OMNI |
| [`learned_edge.json`](../configs/data/learned_edge.json) | DS-15, as `past_storms/` and `small_storms/` | the learned edge: 250 trees as plain numbers | `scripts/experiments/edge_model.py --choose` (DL-255) | `df538739e4783eb9cad2fdf2bf86f96a09acb8da65176466e359a155fca4e4ea` | Own work from NOAA POES, EUMETSAT MetOp, GOES, OMNI |
| [`learned_edge_choice.csv`](results/learned_edge_choice.csv), [`learned_edge_science_old.csv`](results/learned_edge_science_old.csv), [`learned_edge_test.csv`](results/learned_edge_test.csv), [`learned_edge_science_recent.csv`](results/learned_edge_science_recent.csv), [`learned_edge_after.csv`](results/learned_edge_after.csv), [`learned_edge_shells.csv`](results/learned_edge_shells.csv) | DS-15 (text files, and the 2-s files of `recent_storms/polar_files.csv`), DS-07, DS-08, DS-11, DS-12 | the choice of the rule on old storms; science by storm, rule and warm-up; danger measured and left open by storm, satellite, rule and limit; the same with a shorter guard; open electron-like counts by shell | `scripts/experiments/edge_model.py`, `edge_model_after.py` (DL-255, DL-256) | `9a99088836d6772348e2792939e9cd5d9aa9fbf1032e470494cf884e856c6917`, `478918faced4876d50c0c859e1dc41cf9e3273d09a56e00488ad0209ad53f002`, `4cd1df79f99b154a72e307eddebe1893c05e0eb6d9020fd89a3ddbf032cb991a`, `378569f19efac0539fffe9ff7c21dc57d04652ace4b28b3bef667e6be3e821ab`, `be22d59106f5ff7d12ea6f4c50567efcd867d68dd5c1bc0ed50f84a52ba4c839`, `a49d3ca27ccf094a5819d42491091732844c3763e43c835f7dccb550ca3eb62f` | NOAA POES, EUMETSAT MetOp, GOES, OMNI |
| [`learned_edge_inputs.json`](results/learned_edge_inputs.json) | as `learned_edge.json` | how much each input of the learned edge counts: rise of the log loss if it is shuffled, 18 697 readings of 102 storms | `scripts/experiments/edge_inputs.py` (describes DL-255; clean commit `4808d40`) | `82195e11b4ef8e86f9c6c7c2683c6c3f0574c3f6d9ad314b1a2205753271bcf3` | GOES, OMNI, NOAA POES |
| [`switch_repair_test.csv`](results/switch_repair_test.csv), [`switch_repair_build.csv`](results/switch_repair_build.csv) | as `small_storms/` and the 14 series of `recent_gain.csv` | science or team coverage, switch-ons and unprotected time by storm, restart time, rule and daily limit; 76 test storms and 28 building storms | `scripts/experiments/switch_repair.py` (DL-247) | `3a1a129fa86793d016592191243f899f73be47f75e7f36c73876cb6a80cce58b`, `5ca713adb1f7a8d259d07127d2c55a8e05d013f95ed79d19cf431e898e5309f1` | GOES, OMNI |
| [`switch_repair_borrowed.csv`](results/switch_repair_borrowed.csv) | as `switch_repair_test.csv` | days over the budget and switch-ons owed, by storm | `scripts/experiments/switch_repair_borrowed.py` (DL-247) | `caefd6f5cff3509fb6015a316c922acd3e28ec6013ac2c720888a448786a24a5` | GOES, OMNI |
| [`all_together_test.csv`](results/all_together_test.csv), [`all_together_test_full.csv`](results/all_together_test_full.csv), [`all_together_build.csv`](results/all_together_build.csv) | as `recent_belt.csv`; building storms as `switch_repair_build.csv` | science and switch-ons by storm, restart time, protection and daily limit with belt and wider zone, 14 test storms and 28 building storms; 36 full simulations | `scripts/experiments/all_together.py` (DL-258) | `d6cb757ccc81f4c56775badbcf66ec11dd685e4de7c76acbaa32be5f6e93f73c`, `72db2160cf3b1d66d449f6238ed8a09a23a1f144dbc129685715343ced3dbedb`, `2d5d5ab32e203213bc6872db27ef76245bf5445d328ad78e95567b1cc466b7bc` | GOES, OMNI, NOAA POES |
| [`together_always_test.csv`](results/together_always_test.csv), [`together_always_build.csv`](results/together_always_build.csv) | as `switch_repair_test.csv`, DS-15 (belt map) | time on of the team and of all four payloads, switch-ons and unprotected time by storm, restart time, rule and daily limit, without and with the belt map and the wider zone; 14 test storms and 28 building storms | `scripts/experiments/together_always.py` (DL-260) | `b6f97682ce2efb57052de95eace00ca718c0acc07409fed5a20e2d4b5588c356`, `ed5b6bc6679bf3fcb0feed5c516a5e4967a5a9b42768f4a4e48e389650db57f2` | GOES, OMNI, NOAA POES |
| [`together_always_after.csv`](results/together_always_after.csv) | as `together_always_test.csv` | where the rule with 4 switch-ons a day falls behind hindsight, by storm | `scripts/experiments/together_always_after.py` (DL-260) | `aad417efc050a297109d9cafb75d36056174eee2e7b2e39b5c6ff62d89b41fa5` | GOES, OMNI, NOAA POES |
| [`together_faults.csv`](results/together_faults.csv) | as `switch_repair_build.csv`, DS-15 (belt map) | science possible, switch-ons, power and readiness in danger by storm, fault and protection; 13 building storms | `scripts/experiments/together_faults.py` (DL-262) | `95e0a4345959626263b374004ac8575ee1e15f135ff74d829a021b88e1eb966b` | GOES, OMNI, NOAA POES |
| [`together_faults_full.csv`](results/together_faults_full.csv) | as `together_faults.csv` | 11 full simulations beside the replay, two storms | `scripts/experiments/together_faults.py` (DL-262) | `1b0903e085cadf520da496fc1d03071fb1744035ec2719c514880936479a181b` | GOES, OMNI, NOAA POES |
| [`together_faults_after.csv`](results/together_faults_after.csv) | as `together_faults.csv` | power in danger with broken-off restarts counted alike for every protection | `scripts/experiments/together_faults_after.py` (DL-262) | `e823b9fd0e1a7d12d4218f2aa1a88614fe94ac300bfdcae564d97c5b3d963aec` | GOES, OMNI, NOAA POES |
| [`feed_watch_build.csv`](results/feed_watch_build.csv) | as `together_faults.csv` | science possible and power in danger by storm, outage of the feed, protection, wait and form; 8 building storms | `scripts/experiments/feed_watch.py` (DL-264) | `1b0903aa3971ee7dd763e7ca372fbd242889635769274fe863c1e42da04f13b0` | GOES, OMNI, NOAA POES |
| [`feed_watch_test.csv`](results/feed_watch_test.csv) | as `feed_watch_build.csv`, and as the tables of the storms since 2023 | the same for the chosen rule; 35 test storms | `scripts/experiments/feed_watch.py --test` (DL-265) | `565d1003ae3380299708f07f5ae0f52ccf03603590551ad3756b9c7d132ff984` | GOES, OMNI, NOAA POES |
| [`feed_watch_option.csv`](results/feed_watch_option.csv) | as `feed_watch_test.csv` | steps in which the option and the tested rule differ; 43 storms | `scripts/experiments/feed_watch_option.py` (DL-267) | `896e87d686bccc36a3dfaf0ceb99662904ec50d818f55781a397fa37c2c7292a` | GOES, OMNI, NOAA POES |
| [`feed_watch_option_full.csv`](results/feed_watch_option_full.csv) | as `feed_watch_test.csv` | 16 full simulations of two storms, with and without the option | `scripts/experiments/feed_watch_option.py` (DL-267) | `3b881d60be216820be424c02b7a5806e0c2488e4943d5ea6007e067638a5aaf8` | GOES, OMNI, NOAA POES |
| [`feed_default.csv`](results/feed_default.csv) | as `feed_watch_test.csv` | 32 full simulations of two storms with four planners, with and without the default | `scripts/experiments/feed_default.py` (DL-269) | `5431d0fd8c900a59882a54ceb5d750d40f6b1399c172f508ae55613a38bb0e2a` | GOES, OMNI, NOAA POES |
| [`payload_check_test.csv`](results/payload_check_test.csv) | as `all_together_test.csv` | science, switch-ons and power in danger with dead payloads, with and without the check; 35 storms | `scripts/experiments/payload_check.py` (DL-271) | `7d3a988a0249ba997e15387b0217bdcc6b0100633eb36c965bfd08dc4a01044f` | GOES, OMNI, NOAA POES |
| [`payload_check_full.csv`](results/payload_check_full.csv) | as `all_together_test.csv` | 12 full simulations of two storms with dead payloads | `scripts/experiments/payload_check.py` (DL-271) | `07b8c5bbd9e73205e43b6e16a27a4f6dc4c79306d174e7b25344deab186c3f5b` | GOES, OMNI, NOAA POES |
| [`payload_check_build.csv`](results/payload_check_build.csv) | as `all_together_test.csv` | 18 versions of the check on eight building storms | `scripts/experiments/payload_check.py` (DL-271) | `9c755290dde7fc949cdc30c621989ca545cab1cb3d786d4b68e6b94288292244` | GOES, OMNI, NOAA POES |
| [`payload_power_replay.csv`](results/payload_power_replay.csv) | as `all_together_test.csv` | science, switch-ons and power in danger with the option, by dead payloads and feed; 43 storms | `scripts/experiments/payload_power_option.py` (DL-273) | `7ed5d5a4a4a4bcac1d1e533f2299fd53e56bf9c991dd4f50605574ce7e50683e` | GOES, OMNI, NOAA POES |
| [`payload_power_full.csv`](results/payload_power_full.csv) | as `all_together_test.csv` | 16 full simulations of two storms, with the option, built in from outside, and conventional | `scripts/experiments/payload_power_option.py` (DL-273) | `4037e5d3fa2eb5dcda799aa78f2c601c063fab4641dda2012af0aaa718015d8a` | GOES, OMNI, NOAA POES |
| [`ions/sampex_files.csv`](../configs/data/ions/sampex_files.csv), [`ions/charge_states.csv`](../configs/data/ions/charge_states.csv) | DS-22, DS-23 | names, sizes and sha256 of the SAMPEX files; mean charge of solar O and Fe by event | `scripts/experiments/ion_access.py --fetch`; copied by hand (DL-242) | `c8e71b8fca6c9b9ef6d3cabe8bf3ab8a524e243677e1143133911fb66bfe5014`, `82f67ee7c9431ad3ea771502ac9d0e36973c8a5b8204f4fbdf377d57b14eea30` | NASA SPDF, Caltech and the papers named in the file |
| [`low_height/pet_files.csv`](../configs/data/low_height/pet_files.csv), [`low_height/place_files.csv`](../configs/data/low_height/place_files.csv) | DS-25 | names, sizes and sha256 of the PET files and of the extracts of place and pointing | `scripts/experiments/low_height_check.py --fetch` (DL-248) | `7e3417fadb121a29aeb5700837455f2f019e0892b88088544494043b851df556`, `fa6b85462093349289af82b9594d049ce20236a073daef5c4f4e9be45e9670d9` | SAMPEX Data Center, Caltech |
| [`ions/sis_files.csv`](../configs/data/ions/sis_files.csv) | DS-24 | names, sizes and sha256 of the ACE SIS files | `scripts/experiments/ion_access_after.py --fetch` (DL-243) | `8f11aa9e195c4c401ba982d137fd03a815e6cb5f0c4d827559209cad00d44d89` | ACE SIS team, NASA SPDF |
| [`live_trial_rehearsal.csv`](results/live_trial_rehearsal.csv) | DS-07, DS-08, DS-11, DS-06, DS-09, DS-12, 2-s files of DL-228 | rehearsal of the live trial on the 14 storms of DL-229: danger measured and left open, by satellite, version and limit | `scripts/live/live_trial.py --rehearse` (DL-234) | `cac0d8d84a034fe8a9d4197aaf454aaabf7aede7dfea30adb7b82c7819950867` | NOAA NCEI, NASA OMNI |
| [`recent_storms/polar_files.csv`](../configs/data/recent_storms/polar_files.csv) | DS-15 | names, sizes and sha256 of 534 2-s files, 2021 – 2026. **In 13 of them one MetOp holds the counts of the other for a time** (DL-229) | `scripts/experiments/recent_storms.py --fetch` (DL-228) | `c132e6448b9967f2edef338b72add0bea38f40b4d959fbdb1791a8a743b11f6e` | NOAA NCEI |
| [`recent_storms/polar_files_10_mev.csv`](../configs/data/recent_storms/polar_files_10_mev.csv) | DS-15 | names, sizes and sha256 of 60 2-s files of four weak events, 2022 – 2023 | `scripts/experiments/ten_mev_check.py --fetch` (DL-240) | `fb22bcbda2539f8c97dda41f18cb6206b6f67d2db514257088ad65aad3449cc0` | NOAA NCEI |
| [`recent_storms/goes16_files.csv`](../configs/data/recent_storms/goes16_files.csv) | GOES-16 SGPS, 5-min averages | names, sizes and sha256 of 16 daily files, 2021 – 2023, versions 2-0-0 and 3-0-0 | `scripts/experiments/ten_mev_check.py --fetch` (DL-240) | `ce2e9355b6881870bbe2fd4033ab4bd4a9f88e2bcab7e241280e866b5fc0c544` | NOAA NCEI |
| [`ten_mev_validation.csv`](results/ten_mev_validation.csv), [`ten_mev_check.csv`](results/ten_mev_check.csv), [`ten_mev_after.csv`](results/ten_mev_after.csv), [`ten_mev_open.csv`](results/ten_mev_open.csv), [`ten_mev_quiet.csv`](results/ten_mev_quiet.csv) | DS-07, DS-08, DS-11, DS-12, DS-15, GOES-16 SGPS | danger measured at 10 MeV: polar caps against GOES-16 in four weak events; danger measured and left open by storm, satellite, estimate and limit; the same looked at afterwards, with every open sample and those of quiet days | `scripts/experiments/ten_mev_check.py`, `ten_mev_open.py` (DL-241) | `1ebd424d3c0946fc11f33940ffd9757523b039c6568681817cc695976ff92eb7`, `f901a6a3ab9e3267f9fbc609d8b958cd485c45e1268c402077cc9d12ba19aeca`, `c2770b904a0987598fd52a80779d05aeff0e00fe30d8f9715dd41079143a51b0`, `d653e81a3465f6db6a0cf9035b5e0580d54574e98d24d7c627036e99934e4b8b`, `dc6275c9c08dfd50dcb9d0c180cb4693b0784040dbc91fd30b954eec0683b146` | POES and MetOp, OMNI, GOES |
| [`low_height_validation_first.csv`](results/low_height_validation_first.csv), [`low_height_validation.csv`](results/low_height_validation.csv), [`low_height_check.csv`](results/low_height_check.csv) | DS-25, DS-16, DS-22, DS-13, DS-14 | protons at 450 – 690 km: polar caps of SAMPEX against GOES, the first and failed time and the second; danger measured and left open by storm, reading, limit and zone | `scripts/experiments/low_height_check.py` (DL-249) | `6744a3b2783d905dfe57a5073506abfa4f8b78839d37ec4bb8b0642ba9e042e1`, `62a4dda1cc0e9347abd23c8864fb677e263fcb1a8ba948e52890ebe41d721d1f`, `bccac14b7350039a61e2b17659a38dc57fcd2081faea55e417fae0b9ee22aecd` | SAMPEX Data Center, NASA SPDF, NOAA NCEI, OMNI |
| [`low_height_open.csv`](results/low_height_open.csv), [`low_height_height.csv`](results/low_height_height.csv), [`low_height_belt.csv`](results/low_height_belt.csv) | as above | each open sample; danger by height; the belt by day and height beside its map | `scripts/experiments/low_height_after.py` (DL-249) | `44ad7c21fbbe42e30751e53697c8ab79f85cfaa92ace56623329640e87a0d5d3`, `4d65c02fc1fbfe6ff076d5df24fe52e35cf20fc85fa3b942653176bce7ca7fa4`, `270e0419ee2bc57679b6cdcb79a894cd70701eef283eece0364fa952301a085b` | as above |
| [`other_orbits.csv`](results/other_orbits.csv), [`other_orbits_full.csv`](results/other_orbits_full.csv) | as `past_storms/` | science, time off, unprotected hazard and typical clear stretch by orbit, storm, warm-up and protection; eight full runs | `scripts/experiments/other_orbits.py` (DL-205) | `d9cc062c2cf45fec24de2dbab9f762f21392b2695e66d988717137f276ab4674`, `081d719e0ca35109053e15ec53101c18c18b4e83bf9d81b74f9841ada3133d3e` | OMNI, GOES |
| [`small_storms.csv`](results/small_storms.csv), [`small_storms_full.csv`](results/small_storms_full.csv) | `small_storms/` | science, time off and unprotected hazard by storm, warm-up and protection; twelve full runs | `scripts/experiments/small_storms.py` (DL-208) | `56cec6778ffe67f19c80f6477831ebb0fd64e3a58a0d569b26610075c699791c`, `5ffe8f8590851340a0002bca9a2589a184ff441e47c09bbc3e291e9ff5cc605b` | OMNI, GOES |
| [`low_limit_belt.csv`](results/low_limit_belt.csv), [`low_limit_belt_polar.csv`](results/low_limit_belt_polar.csv), [`low_limit_belt_full.csv`](results/low_limit_belt_full.csv) | as `past_storms/`, DS-15 | science with the belt by storm, strength, warm-up and protection; measured danger time by storm, limit and place; ten full runs | `scripts/experiments/low_limit_belt.py` (DL-210) | `68b6aab9cd965bfc5757a70a020cab49e60ba86b188a9be1686d2d69256f8fd4`, `bb5f32234c0ebfa34fcc56a43b20b1ae8f14b805a2a2b8ea0ae1ccfe9dd7940c`, `2c3e2984026c3ca7bc10441c479f20f1be37f4b24dd18a8e45c74530fafbd805` | OMNI, GOES, NOAA NCEI |
| [`belt_leftover.json`](results/belt_leftover.json) | DS-13, DS-14, DS-15 | measured danger time near the belt where work is allowed, by day, shell, channel ratio and longitude, on three storms | `scripts/experiments/belt_leftover.py` (DL-210) | `96196606ec383afa0ca2a0c143ed82da3cdd47e72b77cf71ca2f0c60a4e6abd4` | OMNI, NOAA NCEI |
| [`wider_zone.csv`](results/wider_zone.csv), [`wider_zone_polar.csv`](results/wider_zone_polar.csv), [`wider_zone_candidates.csv`](results/wider_zone_candidates.csv) | as `past_storms/` and `small_storms/`, DS-15 | science by storm, zone, warm-up and protection; measured danger time by storm, limit and zone; the 16 candidates | `scripts/experiments/wider_zone.py` (DL-212) | `b363137e02f5dd68c149fcd5de3b305771a486f8f5217d099fa1a9036e8e4671`, `8b00ec8870134a5d62bf431306347360ba9e5426bb41e2dced1b93e3f16ed52e`, `19dbf156bc97c1a62e3d42b971b2f005af981f4a2b0db99c0dff60711dcd1544` | OMNI, GOES, NOAA NCEI |
| [`wider_zone_full.csv`](results/wider_zone_full.csv) | as `past_storms/`, DS-15 | 15 full runs with the wider zone on five storms | `scripts/experiments/wider_zone_full.py` (DL-216) | `bbe26f7b3dea39806a6c99ad5e4a87684aa6c4bc3cc0a8ad2ab5e2bfcd430838` | OMNI, GOES, NOAA NCEI |
| [`worth_rule.csv`](results/worth_rule.csv), [`worth_rule_runs.csv`](results/worth_rule_runs.csv), [`worth_rule_satellites.csv`](results/worth_rule_satellites.csv) | as `past_storms/` and `small_storms/`, DS-15 | share of storm time saved by orbit and restart; time off by orbit, storm, limit and restart; measured clear stretches by storm and limit | `scripts/experiments/worth_rule.py` (DL-214) | `0aab98f6aabb383fcef99343373a1ace8309ff3b2ffda75c1af669a6c44f770d`, `447cc633025b06c7ae99c8bae873ea55793022acf5e4b07280b2fc2f7d25c830`, `3f0f761b4d67fb7087486cb6baeb4c51b03691b83c7cd07ccbc9a5d8769ff717` | OMNI, GOES, NOAA NCEI |
| [`opssat_score_sensor.json`](../configs/data/opssat_score_sensor.json) | DS-02 | calibrated anomaly probabilities of test segments, by true label | `scripts/data/make_score_sensor.py` (DL-066) | `a7a28cbe22e2bd93a651fb4e7f2da5d14849ca2d65c10933c63fc26833d958de` | OPS-SAT-AD |
| [`demo_trace.json`](results/demo_trace.json) | DS-08, DS-09 (via `fold_mar23_2024_series.json`) | 23 – 24 Mar 2024 trace: measured flux and SYM-H-based cutoff with simulated states | `scripts/experiments/demo_trace.py` (design DL-125; recorded DL-127) | `e813e55323869f0eb15f795378eab0db26641ac71cf9b87bd4cf02b812956ff4` | OMNI, GOES |
| [`demo_trace_current.json`](results/demo_trace_current.json) | as above | as above, at the current code | `scripts/experiments/demo_trace.py` (recorded DL-165) | `2f0e3b95baec350f417162b9844dcee23d9e28688b423cb0b5c467e19c2a678b` | OMNI, GOES |
| [`protection_trace.json`](results/protection_trace.json) | as above | modes of the four spacecraft with both protections at the frame times of `demo_trace_current.json` | `scripts/experiments/protection_trace.py` (DL-217) | `9d78faaaee138d19d9e1daf47d5b23ac3eea3b34793fd188f3c1cad2c5bbea39` | OMNI, GOES |
| [`video_trace.json`](results/video_trace.json) | as `all_together_test_full.csv` | orbit, flux, danger zone, payload states and observations in 13 h of the May 2024 storm, both kinds of protection, with and without a lost spacecraft | `scripts/experiments/video_trace.py` (DL-263) | `57d193059ca507ed2ffc3ebdf360f0e2d60eeb63ab336f133ea011b3184389f4` | GOES, OMNI, NOAA POES |
| [`b4_repair_trace.json`](results/b4_repair_trace.json) | DS-08 (via `s11_storm_series.json`) | 8 – 15 May 2024 trace: measured flux with simulated modes and completed tasks | `scripts/experiments/b4_repair_trace.py` (design DL-162; recorded DL-165) | `2faefaa52a381f856eb76dc53c05335d306f73a148adbacd16ed53b1527c3521` | GOES |
| [`storm_diagnostics.json`](results/storm_diagnostics.json) | DS-08, DS-09 (via the fold series) | protection diagnostics with measured flux at onsets | `scripts/experiments/storm_diagnostics.py` (recorded DL-108) | `ea71a70361d0d61aab2f755826658723a94382a64de1621cf34086b7fd3ebe1a` | OMNI, GOES |
| [`figures/`](figures/README.md) F1, F9, F11; [`media/`](media/README.md) MP4, PNG and GIF | DS-07 – DS-09 | plots, video and animation of measured flux and SYM-H | `scripts/figures/make_figures.py`, `scripts/figures/make_demo.py` (design DL-125, code DL-126, recorded DL-127), `scripts/figures/make_globe.py` | not hashed (not byte-reproducible) | OMNI, GOES |

**Notes:**
- **Map outline, not a dataset of the study:** `scripts/figures/ne_110m_land.json` holds the Natural Earth 1:110m land polygons (v5.1.2, public domain, rounded to 0.01°; the SHA-256 of the source is in the file). The 3D animation and the storm watch page use it.
- **Pictures for the console video, not datasets of the study** (DL-218): NASA Blue Marble Next Generation, March 2004 (`world.topo.bathy.200403.3x5400x2700.jpg`) and NASA Black Marble 2016 (layer `VIIRS_Black_Marble` of NASA GIBS), and four files of the IBM Plex font (SIL Open Font License 1.1). `scripts/figures/make_console.py --fetch` downloads them to `data/raw/console` and checks their SHA-256 hashes, which are in the script. They are not stored here.
- `negative_results.json` holds no measured values, so it is not listed.
- **DS-10** (OMNI2 hourly, F10.7 and ap) has no committed derived file. Its citation is the OMNI Hourly Data DOI (doi:10.48322/1shr-ht18), confirmed 2026-11-17 (DL-140); until then its record said "As DS-06", which pointed to the 1-min data DOI.
- Every row's decision entry and script were checked against `DECISION_LOG.md` and `scripts/` on 2026-11-16 (DL-136).
