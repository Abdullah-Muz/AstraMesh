# Literature verification pack

> **Status:** prepared 2026-11-16 for owner verification (DL-132, approved 2026-11-16). **Verified 2026-11-16 (DL-133):** the owner approved every check, V1 – V29 and M1 – M20 ("all approved"); V29 was accepted as worded, without a repeat search. Before that, every literature row in [`LITERATURE_REVIEW.md`](../LITERATURE_REVIEW.md) was an assistant draft that the owner had not verified, carried since DL-049. This pack lists the claims that AstraMesh actually relies on, each with the place in the source to check, so they can be verified without re-reading every paper. It adds no new readings. **Part 4 (added 2026-12-22)** adds checks V30 – V50 and M21 – M43 from new readings (R07, Priorities B–D, and rechecks of P01 and P21). Part 4 is an assistant draft and has not been verified. **Part 5 (added 2026-12-25)** adds checks V51 – V53 and M44 – M45 (R10 and R11), also an unverified draft.

## How to use it

1. Open the source at the location given. Most sources are local PDFs the owner downloaded (`data/literature/`, Git-ignored), and the rest are open links.
2. Compare the source with the **claim as AstraMesh states it**. The quotes and section references come from the per-item reports in this folder.
3. Mark the outcome:
   - **✓** if the source supports the claim as worded;
   - **✗ + correction** if the source says something different;
   - **?** if you cannot tell from the source.

   Edit the Outcome column, or reply with the check IDs (for example "V1–V9 ✓, V12 ✗: …").

**Order of importance:**

- **Part 1** covers numbers and rules built into the simulation code. If one is wrong, results change.
- **Part 2** covers claims made in the released report (§7).
- **Part 3** is the bibliographic metadata, which the spec requires before any row enters `references.bib`.
- **Part 4** (2026-12-22, pending) adds claims and metadata for the items read after v2.0.x.
- **Part 5** (2026-12-25, pending) adds two papers on onboard radiation detection (MEDOS).

The remaining analysis cells in `LITERATURE_REVIEW.md` are not listed here. They stay drafts unless you read the full per-item reports.

## Sources and where to find them

| ID | Short reference | Copy to open |
|---|---|---|
| D01 | NASA, *What is Starling?* (web page, revised 2026-03-19) | https://www.nasa.gov/smallspacecraft/what-is-starling/ |
| D02 | Friesen (NASA), *What is NASA's Distributed Spacecraft Autonomy?* (2025) | https://www.nasa.gov/centers-and-facilities/ames/what-is-nasas-distributed-spacecraft-autonomy/ |
| D10 | Miller et al. 2024, Starling flight results (SSC24-I-06) | https://ntrs.nasa.gov/citations/20240006994 |
| D11 | Adams et al. 2026, DSA extended mission (SSC26-RAII-07) | https://ntrs.nasa.gov/citations/20260005696 |
| P01S | Adams et al. 2024, DSA on Starling 1.0 (SSC24-WV-01) | `data/literature/P01S.pdf` |
| P02 | Zilberstein et al. 2024, ICAPS (conference version of P19) | `data/literature/P02_Zilberstein_2024.pdf` |
| P03 | Song et al. 2023, *Algorithms* 16(2):114 | `data/literature/P03_Song_2023.pdf` |
| P06 | Choi, Brunet, How 2009, *IEEE T-RO* 25(4):912–926 | `data/literature/P06_Choi_2009.pdf` |
| P08 | Olfati-Saber, Fax, Murray 2007, *Proc. IEEE* 95(1) (read as TR06-004) | `data/literature/P08_OlfatiSaber_TR06-004.pdf` |
| P09 | Reid et al. 2026, AAAI SSS 2026 pp. 97–104 | `data/literature/P09_Reid_2026.pdf` |
| P19 | Zilberstein et al. 2025, *JAIR* 82:169–208 | `data/literature/P19_Zilberstein_2025.pdf` |
| P22 | Azadmanesh et al. 2026, *Aerospace* 13(2):176 | `data/literature/P22_Azadmanesh_2026.pdf` |
| R01 | Kang, Ramanathan, Abdu Jyothi 2025, arXiv:2509.19647 | https://arxiv.org/abs/2509.19647 |
| R02 | DeStefano, Goodman, Suggs 2018, NTRS 20180004195 (poster) | https://ntrs.nasa.gov/citations/20180004195 |
| R03 | Owens, Lockwood, Barnard 2020, *Space Weather* 18 | `data/literature/R03.pdf` |
| R04 | Cowlishaw, Riccardi, Arulselvan 2024, *IEEE JSTARS* 17 | https://doi.org/10.1109/JSTARS.2024.3459630 |
| R05 | LaNeve et al. 2025, arXiv:2512.22424 | https://arxiv.org/abs/2512.22424 |
| R06 | Bruno et al. 2015, arXiv:1511.00530 | https://arxiv.org/abs/1511.00530 |
| R08 | Leske, Mewaldt, Stone, von Rosenvinge 2001, *JGR* 106(A12) | `data/literature/R08.pdf` |
| R09 | Smart and Shea 1985, *Handbook of Geophysics and the Space Environment*, ch. 6 | `data/literature/R09.pdf` |

## Part 1: values and rules built into the code

If any of these fails, the affected results would need a design entry and a rerun.

| Check | Source, location | Claim as AstraMesh states it | Where AstraMesh uses it | Outcome |
|---|---|---|---|---|
| V1 | R08 §3.2 | The first-order Dst correction subtracts **Dst / 19.11** (degrees, Dst in nT), i.e. 0.052° per nT. | Storm slope `1 / 19.11` °/nT (`core/config.py` `storm_slope_deg_per_nt`; `forecast/access.py`) | ✓ |
| V2 | R08 §3.2, Fig. 7 | At Dst = 0 the 8–15 MeV/n He (Z2) cutoffs fit a circle of radius **25.85 ± 0.04°** (north) and **25.82 ± 0.04°** (south), i.e. a cutoff near **64.2°** invariant latitude. | Quiet cutoff, first part of 65.2° | ✓ |
| V3 | R08 Fig. 3 (November 1997 panel) | The ~10 MeV proton cutoffs are plotted with a **−1° offset** to overlay the He cutoffs, so ~10 MeV protons are cut off about 1° poleward of the He. **This is AstraMesh's reading of a plotting offset, not a value R08 states.** Please judge whether it is fair. | Quiet cutoff 64.2° + 1° = **65.2°** (`quiet_cutoff_deg`) | ✓ |
| V4 | R08 §4 (with Fig. 5) | No period had Dst below about −150 nT. "Linear extrapolation (which may not be warranted) from Figure 5 suggests that a cutoff suppression of 15° might be associated with a geomagnetic storm with Dst around −300." | 15° cap on the storm-time shift (`max_shift_deg`) | ✓ |
| V5 | R08 §2, Fig. 2 | The cutoff is the invariant latitude (cos²Λ = 1/L) at which the count rate falls to half its mean above 70°, and the transition is sharp (most of the rise within ~3°). | Step access model (`forecast/access.py`); invariant latitude from L (`dynamics/geomagnetic.py`) | ✓ |
| V6 | R06 §4, Figs. 2–4 | Cutoff variations correlate with Kp, Dst and SYM-H at **0.80, 0.78, 0.78**; the cutoff at ~80 MeV moved about 6° equatorward. | SYM-H as the Dst proxy | ✓ |
| V7 | R09 p. 6-12, eq. 6.17 | Vertical Störmer cutoff **P_c = 14.9 cos⁴λ / R² GV**. | RK-02 cross-check (`tests/physics_validation/test_per_spacecraft_risk.py`) | ✓ |
| V8 | R09 p. 6-12, eq. 6.18 and text | **P_c = 16.0 L⁻² GV**, with "a practical limit … within the domain of the L = 4 shell". | RK-02 cross-check (`test_per_spacecraft_risk.py`, L from eq. 6.18); why the quiet cutoff comes from R08, not from a dipole formula; the dipole is labelled a model | ✓ |
| V9 | P06 Table I (p. 917) against [`P06.md`](P06.md) §3(c) | The 17-row conflict-resolution table as transcribed in `P06.md` §3(c) matches the printed table row by row. | B3 Phase 2 (`agents/cbba.py`) | ✓ |
| V10 | P06 Eq. (5) (Sec. IV-B) | Timestamp rule: s_ik = τ_r if g_ik = 1, otherwise max over neighbours m of s_mk. | B3 timestamp update | ✓ |
| V11 | P06 Eq. (6), Sec. IV-B p. 916 | After an outbid, the agent releases the outbid task and every task added after it ("the agent also needs to release all the tasks added after the outbid task"). | B3 bundle release | ✓ |
| V12 | P06 Theorem 1 (p. 919) and Sec. V-C | Convergence assumes a DMG score, synchronised conflict resolution and a static network of diameter D; T_C ≤ N_min·D. Dynamic networks and asynchrony are discussed in prose only. | B3 run in synchronous rounds; REPORT §7 | ✓ |
| V13 | P06 Eqs. (20)–(21) and the whole paper | The paper gives **no local stopping rule**; convergence is defined after the fact. | B3 has no stop rule, labelled an implementation choice (DL-045) | ✓ |

## Part 2: claims in the released report (REPORT §7)

The v2.0.0 [`REPORT.md`](../REPORT.md) §7 marked each of these unverified; a ✓ here let that label be removed for the row (done in v2.0.1).

| Check | Source, location | Claim as AstraMesh states it | Outcome |
|---|---|---|---|
| V14 | D01, "Starling Technology Demonstrations: DSA" | NASA describes DSA as coordinating GPS-signal selection for ionospheric observation "across all Starling spacecraft", by sharing state over the crosslink network; the mission uses four CubeSats. | ✓ |
| V15 | D10 pp. 3, 7; P01S Table 1 | **DSA ran on three spacecraft**: Starling-1 never joined the DSA network (propulsion leak, uplink limit). See discrepancy 1 below. | ✓ |
| V16 | D10 p. 7 (Fig. 7); P01S pp. 4–5 (Fig. 3, Eqs. 1–4) | DSA allocates GPS channels by a MILP that each spacecraft solves from shared rewards at 1 Hz. | ✓ |
| V17 | D10, D11, P01S (search the PDFs for "radiation", "space weather", "safe mode", "health") | None of the three describes a space-weather response, protection modes or health beliefs. D11 p. 5 mentions safe mode only as something the radio duty cycle avoids for battery reasons. | ✓ |
| V18 | D11 p. 2 | The swarm plans and executes without enforced consensus: "This approach prioritizes agility of response over consistency of the swarm's behavior". | ✓ |
| V19 | P06 (whole paper) | No packet-loss, delay or clock model is analysed. | ✓ |
| V20 | P03 §2.3, §3.1 | Links are bidirectional ISLs (intra-plane always on, inter-plane by line of sight); latency and loss are not modelled; clocks are assumed synchronised. | ✓ |
| V21 | P19 §5.3 | No explicit crosslink topology, visibility, latency, bandwidth or loss model; message volume is reported only as a cost. | ✓ |
| V22 | P19 §1, p. 172 | P19 extends the ICAPS 2024 conference paper (P02): "This article extends on a previously published conference paper". | ✓ |
| V23 | P09 pp. 3–5 | No inter-agent communication model (no messages, crosslinks, latency, loss or partitions). Satellites are modelled by a restaurant-waiter analogy, with one permanent agent loss per run. | ✓ |
| V24 | P22 §3.1, §3.4 item 4, Fig. 1A | Star topology (followers talk only to the leader); the consensus logic "assumes instantaneous availability of data from all followers". | ✓ |
| V25 | R01 §3.3 (Figs. 4, 5, 9), §3.4 (Fig. 8) | Altitude change varies strongly between orbital planes of the same inclination. Only 30 of the 236 most affected satellites on 11 May were also among the most affected on 12 May. | ✓ |
| V26 | R02 (poster, method panel) | Launch decisions are framed as P(false go) against P(false no-go) from GOES integral proton flux. | ✓ |
| V27 | R03 §2, Eq. 2, Fig. 1 | Forecast value is given by a cost-loss analysis, V = 100 × (T_F − T_CL) / (T_CL − T_P). A perfect CME arrival-time forecast adds value only for 0.0015 < C/L < 0.0442. | ✓ |
| V28 | R05 p. 19, §6 | One operator avoided safe mode because "the loss of services would outweigh the risk of damage"; operators asked for more accurate, localised warnings. | ✓ |
| V29 | (optional) web search | The 2026-11-10 searches found no paper that coordinates protection modes across a decentralised constellation under per-spacecraft space-weather risk. The report states this as a fact about those searches only; a repeat search would refresh it. | ✓ |

## Part 3: bibliographic metadata

Check the title, authors, year and venue against the publisher or registry record (DOI, NTRS or arXiv). The values below are as recorded in `LITERATURE_REVIEW.md` and the per-item reports.

| Check | ID | Title as recorded | Authors | Venue, year | Outcome |
|---|---|---|---|---|---|
| M1 | P06 | Consensus-Based Decentralized Auctions for Robust Task Allocation | Choi, Brunet, How | *IEEE Trans. Robotics* 25(4):912–926, 2009; doi:10.1109/TRO.2009.2022423 | ✓ |
| M2 | P03 | On-Board Decentralized Observation Planning for LEO Satellite Constellations | Song, Chen, Yang, Zuo, Xu, Chen | *Algorithms* 16(2):114, 2023; doi:10.3390/a16020114 | ✓ |
| M3 | P09 | A Decentralized Framework for Resource-Constrained Task Redistribution | Reid, Reliford, Andy, Smith, Alfred, Phillips | AAAI SSS 2026, pp. 97–104; doi:10.1609/aaaiss.v8i1.42523 (not printed in the PDF) | ✓ |
| M4 | P19 | Decentralized, Decomposition-Based Observation Scheduling for a Large-Scale Satellite Constellation | Zilberstein, Rao, Salis, Chien | *JAIR* 82:169–208, 2025; doi:10.1613/jair.1.16997 | ✓ |
| M5 | P02 | same title as P19 | same authors as P19 | ICAPS 2024; doi:10.1609/icaps.v34i1.31535 | ✓ |
| M6 | P22 | Decoupling Global and Local Faults in Satellite Swarms Using Smart-Freeze Adaptation and Isolation-Priority Logic | Azadmanesh, Georgiev, Kolev, Todorov | *Aerospace* 13(2):176, 2026; doi:10.3390/aerospace13020176 | ✓ |
| M7 | P08 | Consensus and Cooperation in Networked Multi-Agent Systems | Olfati-Saber, Fax, Murray | *Proc. IEEE* 95(1):215–233, 2007; doi:10.1109/JPROC.2006.887293 | ✓ |
| M8 | P01S | Advancing Autonomy in Distributed Space Systems: Results from the Distributed Spacecraft Autonomy Experiment on Starling 1.0 (SSC24-WV-01) | Adams, Iatauro, Kempa, Levinson, Frank, Gridnev, Lassiter | SmallSat 2024; doi:10.26077/kdtp-6540 | ✓ |
| M9 | D10 | Starling CubeSat Swarm Technology Demonstration Flight Results (SSC24-I-06) | Miller, Adams, Alem, Cannon, Grashuis, Hendriks, Hwang, Iatauro, Pires, Kruger, D'Amico | SmallSat 2024; NTRS 20240006994 | ✓ |
| M10 | D11 | Results from NASA's Distributed Spacecraft Autonomy Project's Extended Mission on Starling (SSC26-RAII-07) | Adams, Iatauro, Kempa, Dalal, Gridnev, Ho, Lassiter | SmallSat 2026; NTRS 20260005696 | ✓ |
| M11 | D01 | What is Starling? | NASA (no byline) | NASA web page, revised 2026-03-19 | ✓ |
| M12 | D02 | What is NASA's Distributed Spacecraft Autonomy? | Tara Friesen | NASA web page, 2025-08-05 | ✓ |
| M13 | R01 | A Deep Dive into the Impact of Solar Storms on LEO Satellite Networks | Kang, Ramanathan, Abdu Jyothi | arXiv:2509.19647v1, 2025 (preprint) | ✓ |
| M14 | R02 | The Probability of False Go/No-Go Determined by GOES Proton Flux: Proposed Launch Constraints for Avoiding Damaging Solar Energetic Particle Events | DeStefano, Goodman, Suggs | NTRS 20180004195, 2018 (poster) | ✓ |
| M15 | R03 | The Value of CME Arrival Time Forecasts for Space Weather Mitigation | Owens, Lockwood, Barnard | *Space Weather* 18, e2020SW002507, 2020 (Commentary); doi:10.1029/2020SW002507 | ✓ |
| M16 | R04 | Optimizing Participant Selection for Fault-Tolerant Decision Making in Orbit Using Mixed Integer Linear Programming | Cowlishaw, Riccardi, Arulselvan | *IEEE JSTARS* 17:16961–16969, 2024; doi:10.1109/JSTARS.2024.3459630 | ✓ |
| M17 | R05 | Brace for Impact: A Review of Mitigation Decisions of Critical Infrastructure Operators During the 2024 Solar Maximum | LaNeve, Oughton, Rivera, Wilkerson, Weigel, Thomas, Gaunt | arXiv:2512.22424v1, 2025 (preprint) | ✓ |
| M18 | R06 | PAMELA's measurements of geomagnetic cutoff variations during solar energetic particle events | Bruno et al. (PAMELA collaboration) | arXiv:1511.00530v1, 2015 (preprint) | ✓ |
| M19 | R08 | Observations of geomagnetic cutoff variations during solar energetic particle events and implications for the radiation environment at the Space Station | Leske, Mewaldt, Stone, von Rosenvinge | *JGR* 106(A12):30011–30022, 2001; doi:10.1029/2000JA000212 | ✓ |
| M20 | R09 | Galactic Cosmic Radiation and Solar Energetic Particles (ch. 6) | Smart, Shea | *Handbook of Geophysics and the Space Environment*, ed. Jursa, AFGL, 1985 | ✓ |

## Discrepancies found while preparing this pack

1. **Starling: four CubeSats, but DSA on three** (corrected in v2.0.1, DL-133). Until then, REPORT §7 and `LITERATURE_REVIEW.md` Finding 1 said Starling 1.0 "flew four CubeSats coordinating dual-band GPS ionospheric observations … with distributed onboard planning". That follows D01. However, D10 (pp. 3, 7) and P01S (Table 1) say Starling-1 never joined the DSA network, so the coordination ran on three spacecraft. **Proposed wording:** "flew four CubeSats; its distributed onboard planning of dual-band GPS ionospheric observations ran on three of them". This does not change any result or the no-novelty conclusion. If V15 is confirmed, the fix is a dated correction to the released report.

## After verification

What follows from the outcomes is proposed in DL-132:

- A row whose Part 1 to 3 checks all pass is marked **key claims verified (owner, date)** in `LITERATURE_REVIEW.md`. Its "unverified" label is removed from REPORT §7, and its metadata may enter `references.bib`.
- **Any ✗ in Part 1** gets its own design entry. That entry says which results the value affects and whether they need a rerun.
- **Any ✗ in Parts 2 or 3** is fixed in the per-item report, the review table and REPORT §7, with a dated note.

## Part 4, added 2026-12-22 (literature backlog: R07, Priorities B–D, P01 and P21 rechecks)

> **Status:** assistant draft (Claude), 2026-12-22. **Owner verification pending for every check in this part.** No check here has been verified. Parts 1–3 above are unaffected. Each check comes from a per-item report in this folder, which gives longer quotes. Mark outcomes as in "How to use it" above.

### Sources for Part 4

| ID | Short reference | Copy to open |
|---|---|---|
| R07 | Zilberstein, Chien 2026, arXiv:2601.06188v4 | `data/literature/R07.pdf` · https://arxiv.org/abs/2601.06188 |
| P18 | Kenneally, Piggott, Schaub 2020, *JAIS* 17(9):496–507 | `data/literature/P18.pdf` (author copy) |
| P23 | Vaz Carneiro, Schaub 2024, *Adv. Space Res.* 73(11):5416–5425 | `data/literature/P23.pdf` (author copy) |
| P16 | Sinopoli et al. 2004, *IEEE TAC* 49(9):1453–1464 | `data/literature/P16.pdf` (author copy; page numbers are the copy's) |
| P12 | Andrievsky et al. 2022, *Automation* 3(3):511–544 | `data/literature/P12.pdf` · https://doi.org/10.3390/automation3030026 |
| D03 | Hundman et al. 2018, KDD '18 (read as arXiv:1802.04431v3) | `data/literature/D03.pdf` |
| D04 | Kotowski et al., ESA-ADB, arXiv:2406.17826v2 | `data/literature/D04.pdf` · https://doi.org/10.5281/zenodo.12528696 (data) |
| D05 | Ruszczak et al. 2025, *Sci. Data* 12:710 | `data/literature/D05.pdf` |
| D06 | UCAR COSMIC Program, COSMIC-2 Data Products (DataCite) | https://doi.org/10.5065/t353-c093 · https://www.ucar.edu/terms-of-use/data |
| D07 | NOAA NCEI, Total Electron Content (US-TEC and GloTEC) | https://www.ncei.noaa.gov/products/space-weather/ionospheric-program/total-electron-content |
| P02 | Zilberstein et al. 2024, ICAPS | `data/literature/P02_Zilberstein_2024.pdf` |
| P04 | Ferrari et al. 2025, *Comput. Oper. Res.* 173:106875 | `data/literature/P04.pdf` |
| P07 | Choi, Whitten, How 2010, ACC pp. 3057–3062 | `data/literature/P07.pdf` (MIT DSpace final version) |
| P10 | Niziolek et al. 2026, arXiv:2610.15949v1 (AAS 26-027) | `data/literature/P10.pdf` |
| P01, P05, P11, P13, P14, P15, P17, P20, P21 | records only (closed, blocked or no abstract) | DOI landing pages; see each report |

### Part 4a: claims (V30 – V50)

| Check | Source, location | Claim as the assistant states it | Where it bears | Outcome |
|---|---|---|---|---|
| V30 | R07, p. 16; §5.4.2 p. 26 | R07 has no communication latency or loss model: "all agents synchronously begin the iteration phase" (p. 16), and "communication latencies … [are] beyond the scope of this work" (p. 26). | `LITERATURE_REVIEW.md` Finding 2 | |
| V31 | R07, whole paper; §5.1.3 | R07 has no space-weather, protection-mode, health or failure content; its dynamics are request additions and removals only. It is therefore not a G3 method and does not change the gap statement (V29). | REPORT §7 Gap (V29); Finding 5 | |
| V32 | R07, Tables 3–4 p. 21; §5.4.1 p. 26 | Small instances: D-NSS gap to the optimum 1.867 % (Planet) and 0.142 % (Walker); metareasoning gives "nearly identical utility" with "between 20% and 70% fewer messages" at low volatility. | R07.md only | |
| V33 | R07, Proposition 1 p. 12; p. 30 | Replanning is worth it when the estimated opportunity exceeds the planning cost; the heuristic "is not guaranteed to be optimistic" (p. 13). Deployment on FAME (more than 60 spacecraft) is a stated plan, not a result (p. 30). | R07.md (possible citation for replanning cost) | |
| V34 | P18, §VII p. 502 | "Basilisk uses an Internet Systems Consortium license, which is a permissive software license that simply requires attribution." (This is for the 2020 code; the 2.12.2 licence should be read from the repository.) | `results/BASILISK_COMPARISON.md` (ISC, DL-116) | |
| V35 | P18, §IX p. 506 | HST example: fixed-step RK4 with GGM03 to degree 100, up to 856 m from the SPICE kernel over 100 min; GMAT (RK45) "within 100 m"; the authors attribute the difference to "the less capable fixed time-step RK4 integrator". | P18.md; context for the RK4/RKF78 settings in `BASILISK_COMPARISON.md` | |
| V36 | P18, whole paper | P18 mentions no atmosphere model, MSIS or NRLMSISE-00. The statement "Basilisk's MSIS module is NRLMSISE-00" (`BASILISK_COMPARISON.md`, "This checks the implementation" bullet) is therefore **not supported by P18**; it needs the Basilisk documentation (D09, not reviewed). | `results/BASILISK_COMPARISON.md` | |
| V37 | P16, §I p. 1; Theorem 2 p. 4; p. 5; §VI pp. 7–8 | Results assume independent Bernoulli arrivals; a critical arrival rate λ_c exists (Theorem 2); λ_c = 1 − 1/α² when C is invertible, and 0.36 in the scalar example; "significant delay is equivalent to loss"; correlated losses are named as open. | AstraMesh's i.i.d. 1 % crosslink loss (DL-040) | |
| V38 | P12, p. 513; p. 518 | HCW equations are "linearized with respect to the near-circular reference orbit" (p. 513); closed forms are obtained "in the limiting case of near-circular orbits and close formations (with a distance of less than 1 km)" (p. 518). This is a survey statement, consistent with PA-07 quantifying the CW error at 20 km. | `NUMERICAL_MISSION_DESIGN.md` §B.4.3 | |
| V39 | D06, DataCite rights field; UCAR data terms page | DataCite: "Free access; Subject to UCAR terms and conditions"; UCAR's data terms: CC BY 4.0 unless otherwise stated (read through a summarising fetch tool, so check the exact wording). | REPORT §3 "COSMIC-2 (licence unverified)" (DL-071) | |
| V40 | D07, coverage text and data links | NCEI archives "USTEC (2004-Oct to 2023-Nov)" and "GloTEC (2025-Feb to present)", so neither covers the May 2024 storm. | spec §16; REPORT §3 (DL-071) | |
| V41 | D05, Table 3 p. 7 | The XGBOD, LR, OCSVM, IForest and MO-GAAL rows transcribed in D05.md §3, including MO-GAAL F1 = 0.726. | REPORT §5; `results/GATE_P4.md` (reproduction within 0.025) | |
| V42 | D05, Table 1 p. 5; p. 7 | Stratified random split, 1494 training / 529 test segments: "We performed stratified random sampling to maintain the original percentage of anomalies". | REPORT §5 (time-ordered split finding) | |
| V43 | D03, Table 1 p. 5; Table 2 p. 7; §4.3 p. 7 | 105 anomalies (62 point, 43 contextual); nonparametric thresholding with pruning: precision 87.5 %, recall 80.0 %, F0.5 printed as 0.71 (arithmetically 0.86; see D03.md); the authors say precision is "overly optimistic". | spec §15.2; DS-02 choice | |
| V44 | D04, §5 Data availability p. 35; DataCite record for 10.5281/zenodo.12528696 | "The dataset is publicly available at https://doi.org/10.5281/zenodo.12528696 under CC BY 3.0 IGO license"; DataCite lists rights "CC BY 3.0 IGO". | `DATASET_REGISTRY.md` DS-01 and `results/GATE_P4.md` ("Zenodo record carries none; to confirm") | |
| V45 | P07, §III.B p. 3059 | The CBBA authors restate that the SGA equivalence and the N_min·D bound hold "Provided that the scoring function is DMG, … with a synchronized conflict resolution phase over a static communication network with diameter D", and that the bound "does not depend on the inconsistency in the situational awareness". | consistent with V12 | |
| V46 | P07, §IV.B.2 p. 3061 | A local stop rule exists in the CBBA literature: "over a strongly connected network … CBBA has converged if z_i and y_i has been the same for D communication rounds". V13 (P06 gives no local stop rule) stays true of P06. | V13; DL-045; REPORT §4 B3 row ("no stop rule") | |
| V47 | P10, p. 9; p. 10 | BWCBBA: MILP marginal scores are "not strictly submodular" and are warped (Eq. 8) "to maintain consensus properties"; stop rule: "one iteration without received messages, or until an iteration limit is met". | DL-045 (B3 score is DMG) | |
| V48 | P10, pp. 13–14; Table 1 p. 15 | "Communication is modeled as lossless between line-of-sight neighbors"; utilisation roughly 50 % (centralised) vs. 25 % (decentralised); global score "within 1% of the centralized score (37.5312)"; completeness 0.873 / 0.364 / 0.347 / 0.192. | P10.md only | |
| V49 | P02, p. 5, p. 6, Table 2 p. 7; P19 §5.3 | P02 is the conference version of P19 (same method and constellation). "NSS-Random" means random **initial schedules** in P02 (p. 6) but a random **decomposition** in P19 (§5.3), so results with that label must not be compared across the two papers. | spec §15.1 note; V22 | |
| V50 | P04, p. 4 | The survey excludes onboard autonomous scheduling: "we do not treat this problem in this survey". It therefore neither supports nor challenges the G3 gap. | V29 | |

### Part 4b: metadata (M21 – M43)

| Check | ID | Title as recorded | Authors | Venue, year | Outcome |
|---|---|---|---|---|---|
| M21 | R07 | Scalable Dynamic Distributed Constraint Optimization with Metareasoning and Application to Continual Satellite Operations (v4; v1 of 2026-01-08 had a different title) | Zilberstein, Chien | arXiv:2601.06188v4, 2026 | |
| M22 | P18 | Basilisk: A Flexible, Scalable and Modular Astrodynamics Simulation Framework | Kenneally, Piggott, Schaub | *JAIS* 17(9):496–507, 2020; doi:10.2514/1.I010762 | |
| M23 | P23 | Scalable architecture for rapid setup and execution of multi-satellite simulations | Vaz Carneiro, Schaub | *Adv. Space Res.* 73(11):5416–5425, 2024 (online 2023-11-20); doi:10.1016/j.asr.2023.11.026 | |
| M24 | P16 | Kalman Filtering With Intermittent Observations | Sinopoli, Schenato, Franceschetti, Poolla, Jordan, Sastry | *IEEE TAC* 49(9):1453–1464, 2004; doi:10.1109/TAC.2004.834121 | |
| M25 | P12 | Modeling and Control of Satellite Formations: A Survey | Andrievsky, Popov, Kostin, Fadeeva | *Automation* 3(3):511–544, 2022; doi:10.3390/automation3030026 | |
| M26 | P11 | Terminal Guidance System for Satellite Rendezvous | Clohessy, Wiltshire | *J. Aerospace Sci.* 27(9):653–658, 1960; doi:10.2514/8.8704 | |
| M27 | P13 | Distributed Event-Triggered Model Predictive Control for Spacecraft Swarm | Sun, Wu, Chen | *IEEE TAES* 61(2):3273–3290, **2025** (online 2024-10-24; the spec says 2024); doi:10.1109/TAES.2024.3485601 | |
| M28 | P14 | Computationally efficient distributed model predictive control of satellite swarms | Chen, Wu, Sun | *Adv. Space Res.* 77(2):2183–2202, 2026; doi:10.1016/j.asr.2025.11.014 | |
| M29 | P15 | Event-triggered Distributed Model Predictive Control for Spacecraft Formation with Collision Avoidance | Zhao, Zuo, Shen, Wang | *IFAC-PapersOnLine* 59(20):905–910, 2025; doi:10.1016/j.ifacol.2025.11.268 | |
| M30 | P17 | Adaptive fault-tolerant control with communication delays and its application in spacecraft formation | Li G., Zhou S., Guo S., Meng F. | *J. Chongqing Univ.* 47(4):104–113, 2024; doi:10.11835/j.issn.1000.582X.2024.04.009 (**not in Crossref**; from the journal's record) | |
| M31 | D06 | COSMIC-2 Data Products | UCAR COSMIC Program | Dataset, 2019; doi:10.5065/t353-c093 (DataCite) | |
| M32 | D07 | Total Electron Content (US-TEC and GloTEC) | NOAA NCEI | web page, undated (read 2026-12-22) | |
| M33 | D05 | The OPS-SAT benchmark for detecting anomalies in satellite telemetry | Ruszczak, Kotowski, Evans, Nalepa | *Sci. Data* 12:710, 2025; doi:10.1038/s41597-025-05035-3; data doi:10.5281/zenodo.15108715 is a version of concept 10.5281/zenodo.12588358 | |
| M34 | D03 | Detecting Spacecraft Anomalies Using LSTMs and Nonparametric Dynamic Thresholding | Hundman, Constantinou, Laporte, Colwell, Soderstrom | KDD '18, pp. 387–395, 2018; doi:10.1145/3219819.3219845 | |
| M35 | D04 | European Space Agency Benchmark for Anomaly Detection in Satellite Telemetry | Kotowski, Haskamp, Andrzejewski, Ruszczak, Nalepa, Lakey, Collins, Kolmas, Bartesaghi, Martínez-Heras, De Canio | arXiv:2406.17826 (v1 2024; v2 2025-08-17); no journal version found | |
| M36 | P07 | Decentralized Task Allocation for Heterogeneous Teams with Cooperation Constraints | **Choi**, Whitten, How | ACC 2010, pp. 3057–3062; doi:10.1109/ACC.2010.5530496 | |
| M37 | P10 | Distributed Observation Scheduling and Sensor Fusion for Large Agile Constellations | Niziolek, Draves, Ales, Stevenson, Jones, Frew, Ahmed | arXiv:2610.15949v1, 2026; AAS 26-027 (2026 AAS Rocky Mountain GN&C Conference) | |
| M38 | P02 | (adds to M5) volume and pages | as M5 | *ICAPS* 34(1):716–724, 2024 | |
| M39 | P04 | Satellite Scheduling Problems: A survey of applications in Earth and outer space observation | Ferrari, Cordeau, Delorme, Iori, Orosei | *Comput. Oper. Res.* 173:106875, 2025 (online 2024-10-19); doi:10.1016/j.cor.2024.106875; CC BY | |
| M40 | P05 | Decentralized Satellite Constellation Replanning for Event Observation | Gorr, Aguilar Jaramillo, Gao, Selva, Mehta, Sun, Ravindra, David, Allen | *J. Spacecraft Rockets* 62(4):1170–1188, 2025; doi:10.2514/1.A36143 | |
| M41 | P20 | An Improvement of Contract Net Protocol for Distributed Satellite Collaborative Task Planning | Guo, Wu, Luo, Song | *Int. J. Aerospace Eng.* 2026:5536856; doi:10.1155/ijae/5536856; CC BY 4.0 | |
| M42 | P01 | Advancing autonomy in distributed space systems: insights from on-orbit testing with the Starling 1.0 Mission | Adams, Iatauro, Gridnev, Kempa, Lassiter, Levinson, Frank (NTRS order; Crossref lists them alphabetically after Adams) | 4S 2024, Proc. SPIE 13546, paper 21, published 2025-03-21; doi:10.1117/12.3061017 | |
| M43 | P21 | Decentralized Proof-of-Benefit mission negotiation method for satellite clusters | Ye, Dong (Semantic Scholar: "Qiaoguan Ye") | *Adv. Space Res.* 78(3):2064–2084, August 2026; doi:10.1016/j.asr.2026.05.020 | |

### Part 4c: discrepancies and points for the owner

1. **Basilisk MSIS (V36).** `BASILISK_COMPARISON.md` says "Basilisk's MSIS module is NRLMSISE-00". P18 cannot confirm this, and D09 (Basilisk documentation) has not been reviewed. Nothing was run with Basilisk's MSIS, so no result depends on it; until D09 is read, the sentence is unsourced.
2. **ESA-ADB licence (V44).** The paper and DataCite both give CC BY 3.0 IGO for the Zenodo record. If confirmed, the "confirm the license applies to the data files" caveat in DS-01 and GATE_P4 can be resolved. The data set is unused (DL-062).
3. **COSMIC-2 licence (V39).** If confirmed, REPORT §3's "licence unverified" can name CC BY 4.0 per UCAR's data terms. The data are unused.
4. **P07 authors (M36).** The spec gives no authors. The first author is Han-Lim Choi (the DSpace record and the paper), not Whitten.
5. **P13 year (M27).** The issue year is 2025; the spec gives 2024, which is the online-first year.
6. **P01 is now published (M42)** as SPIE proceedings (doi:10.1117/12.3061017), still closed. P01S remains the citable full-text source.
7. **CBBA stop rule (V46, V47).** V13 is about P06 and remains correct. Two later CBBA papers (P07 by the same authors, and P10) add local stop rules, so AstraMesh should not describe the absence of a stop rule as a gap in the CBBA literature. B3's "no stop rule" is a labelled design choice (DL-045).
8. **P02 vs P19 label clash (V49):** "NSS-Random" means different things in the two papers.
9. **D03 F0.5 (V43):** the printed F0.5 values do not follow from the printed precision and recall.
10. **R07 (V31):** read in full; it is not a G3 method, so the G3 gap statement (V29) stands. This is one more paper read, not a new search.

## Part 5, added 2026-12-25 (MEDOS: R10, R11)

> **Status:** draft, 2026-12-25. **Owner verification pending for every check in this part.** Both sources are open; no local copy is stored.

| Check | Source, location | Claim as drafted | Where it bears | Outcome |
|---|---|---|---|---|
| V51 | R10 (NTRS preprint), pp. 3, 9–11 | MEDOS decides on board, from the spacecraft's own particle counts, that it is in a radiation belt, with a conservative and a risk-tolerant trigger. Use in "a fleet of satellites" is named as a possibility; no coordination method or result is given. | `LITERATURE_REVIEW.md` Finding 10; REPORT §7 if added | |
| V52 | R11, pp. 1, 4 | It ran in flight on one spacecraft, MMS2, in March 2025 for "Three successive orbits" and detected the peak of the radiation belts on all three. Detection sent a notification. | Finding 10; REPORT §7 if added | |
| V53 | R10 and R11, whole papers | Neither treats solar proton events, coordination between spacecraft, or the science lost to protection. The G3 gap statement (V29) therefore stands. | V29; REPORT §7 Gap | |

| Check | ID | Title as recorded | Authors | Venue, year | Outcome |
|---|---|---|---|---|---|
| M44 | R10 | Module for Event-Driven Operations on Spacecraft (MEDOS) | Barrie, Bengtson, Greenlee, Patton, Kinney, Wood, Klar, Bjella, Stone, Yu | *J. Spacecraft Rockets* 63(6):1937–1946, November 2026; doi:10.2514/1.a36420 | |
| M45 | R11 | The Module for Event Driven Operations on Spacecraft (MEDOS) – Initial Flight Results | Barrie, Bengtson, Wood, Bjella, Greenlee, Kinney, Patton, Stone, Piquette, Klar | SpaceOps 2025, Montreal, 26–30 May 2025, ID 602 | |
