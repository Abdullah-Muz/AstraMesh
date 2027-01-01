# Research-Gap Matrix

> **Owner:** Abdullah Muzher · **Status:** DRAFT (assistant, 2027-01-01), owner review pending · **Result: no novelty is claimed** · **Spec:** §2, §9.2 · **Last updated:** 2027-01-01

## Purpose

For each closest prior work: what is established, what overlaps with AstraMesh, and which candidate contribution (G1 – G4, spec §9.2) remains defensible. This is the evidence base for the **novelty gate**.

## How far this can be trusted

- **The rule of this page is not fully met.** It asks that every entry cites a row of [LITERATURE_REVIEW.md](LITERATURE_REVIEW.md) with review status `complete`. No row has that status. The entries below marked **verified** rest on rows whose *key claims* the owner verified on 2026-11-16 (DL-133); the other cells of those rows are assistant drafts.
- Entries marked **draft** rest on readings that the owner has not verified. Nothing may be claimed from them.
- P21 (Ye and Dong) is paywalled and P01 has no open full text. P21 is named in the spec as a strong competitor, so its absence alone forbids a claim about negotiation between spacecraft.

## Prior work

| Prior work | Established | Overlap with AstraMesh | What is different here | Basis |
|---|---|---|---|---|
| NASA Starling / DSA (D01, D02, D10, D11, P01S) | Four CubeSats flown; distributed onboard planning of ionospheric observations over crosslinks on three of them | The mission idea, and sharing science work without a central controller | The papers read describe no space-weather response, protection modes or health beliefs | verified |
| CBBA: Choi, Brunet and How 2009 (P06) | Consensus-based auctions, with guarantees for synchronous rounds on a static connected network | It is baseline B3 | Run with delay, loss and partitions, outside what its guarantees cover | verified |
| ICBBA: Song et al. 2023 (P03) | CBBA adapted to satellite observation planning with storage, energy and timing | Same class of problem | It models no latency or loss; AstraMesh does | verified |
| Zilberstein et al. 2025 (P19, with P02 as its earlier version) | Decomposition and local search for large constellations | Same class of problem | It models no availability, delay or loss; AstraMesh has 4 to 12 spacecraft, not hundreds | verified |
| Reid et al. 2026 (P09) | Redistribution of a lost agent's tasks by rules | Precedent for baseline B4 | It assumes global knowledge and instant redistribution, in one run without baselines | verified |
| Azadmanesh et al. 2026 (P22) | Separating leader and follower faults in a swarm | Attribution of faults | It assumes instant communication and does not treat loss of contact against failure | verified |
| Ye and Dong 2026 (P21) | Not known: paywalled, no abstract in any record | Possibly negotiation by utility | Cannot be said | not read |
| Storm impact and decisions (R01, R02, R03, R05) | Impact differs between satellites; forecast value as a cost-loss decision; operators weigh service against hazard | The problem that protection answers | They do not propose a decentralised protection rule | verified |
| Agreement in orbit (R04) | Consensus over intermittent links can take hours | Whether a fleet should agree before it protects itself | Here each spacecraft protects itself without waiting | verified |
| Cutoff measurements (R06, R08, R09) | The edge of the region that protons reach, and its shift in a storm | The model of the danger zone rests on them | Checked here against other polar satellites ([`POLAR_CHECK.md`](results/POLAR_CHECK.md)) | verified |
| MEDOS on MMS (R10, R11) | Radiation belts detected on board in flight in 2025, so that an instrument could be protected | Protection decided on board | One spacecraft, trapped particles and not solar protons, no coordination | draft |
| Detectors switched off around the poles ([`PUBLISHED_RESTART_TIMES.md`](results/PUBLISHED_RESTART_TIMES.md)) | Established practice on every orbit for some high-voltage detectors | **The idea of per-pass protection** | Here used only during proton storms, and compared with a shutdown for the whole storm | draft |
| OPS-SAT anomaly benchmark (D05) | Thirty detectors on real telemetry | Reproduced in part (REPORT §5.3) | None claimed | draft |
| Distributed model predictive control of formations (P13, P14, P15) | Only abstracts or records were read | Formation control | Out of scope: formation keeping here is rule-based | not read in full |

## The four candidate contributions

| Candidate (spec §9.2) | What was tested | Result | Defensible as a contribution? |
|---|---|---|---|
| **G1** Health beliefs that tell a confirmed loss from a radio outage | H2; three health models on fault runs (REPORT §5.3) | **Not supported.** A real loss is noticed sooner, but no model separates an outage from a loss | No |
| **G2** Reconciling plans after a temporary partition | Ownership re-sync of B4 ([`RESYNC_COMPARISON.md`](results/RESYNC_COMPARISON.md)) | Recovers lost tasks on the storms used to build it. On two test storms there was nothing to recover. It adds duplicates where spacecraft cannot hear each other | No: no benefit shown on unseen storms |
| **G3** Coordinating protection across the formation (**the one chosen**, DL-077, DL-078) | Forecast handover and shorter protection, frozen, on six unseen storms (REPORT §5.5) | **No improvement.** The handover changes nothing of note; shorter protection has an interval that includes 0 and adds unprotected hazard on two storms | No. Searches on 2026-11-10 found no paper that does it, which is no proof that none exists |
| **G4** Forecasts inside safety-constrained scheduling | H5; three forecasts (REPORT §5.4, §5.6); a learned edge of the danger zone (§5.41) | **Not supported.** Forecasts prevent hazard, not loss of science. The learned edge adds 0.009 of the science where 0.02 was needed | No |

**Found later, outside G1 – G4:** protection only around the dangerous passes keeps more science than a shutdown for the whole storm, by marks fixed beforehand on 47 storms, and on 14 recent ones (REPORT §5.9, §5.39). It is a result about one simulated mission and **not a new idea** (see the two draft rows above). It is shown for protons only, not for heavy ions (§5.37), and most of the gain is gone if instruments need more than about 20 minutes to restart (§5.19).

## The novelty gate

| Step (spec §9.2) | State |
|---|---|
| Read the closest literature in full | **Not complete:** 8 of 10 Priority A items; P01 and P21 could not be read |
| Reproduce meaningful conventional baselines | Done: B0 – B4, with departures from the published CBBA stated (DL-045) |
| Identify a demonstrable shortcoming | Partly: in our own baselines and in where storm losses come from (REPORT §5.7, §6), not in a published method |
| One algorithmic change and a falsifiable hypothesis | Done for G3 (DL-078) |
| Held-out ablations | Done on six storms (REPORT §5.5) |
| A cautiously bounded novelty claim, if warranted | **Not warranted. None is made** |

**What the project can offer instead:** an open, reproducible simulation with measured storms, negative results told in full, and numbers for when per-pass protection is worth having.

**What would change this page:** the owner completes the reviews ([`VERIFICATION.md`](literature/VERIFICATION.md) Parts 4 and 5), P21 is read, and a new candidate passes marks fixed beforehand on unseen storms.
